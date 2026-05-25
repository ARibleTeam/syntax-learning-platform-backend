import logging
import uuid
from collections.abc import Awaitable, Callable
from datetime import date, datetime, timedelta

from pydantic import BaseModel
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.config import get_settings

logger = logging.getLogger(__name__)

_redis_client: Redis | None = None


def _get_redis_client() -> Redis:
    global _redis_client
    if _redis_client is None:
        settings = get_settings()
        _redis_client = Redis.from_url(settings.REDIS_URL, decode_responses=True)
    return _redis_client


async def get_cached_model(key: str, model_cls: type[BaseModel]) -> BaseModel | None:
    try:
        payload = await _get_redis_client().get(key)
        if not payload:
            logger.info("cache miss key=%s", key)
            return None
        logger.info("cache hit key=%s", key)
        return model_cls.model_validate_json(payload)
    except (RedisError, ValueError, TypeError) as exc:
        logger.warning("Cache read failed for key=%s: %s", key, exc)
        return None


async def set_cached_model(key: str, value: BaseModel, ttl_seconds: int) -> None:
    try:
        await _get_redis_client().setex(key, ttl_seconds, value.model_dump_json())
        logger.info("cache set key=%s ttl=%ss", key, ttl_seconds)
    except RedisError as exc:
        logger.warning("Cache write failed for key=%s: %s", key, exc)


async def get_or_set_model(
    key: str,
    model_cls: type[BaseModel],
    ttl_seconds: int,
    loader: Callable[[], Awaitable[BaseModel]],
) -> BaseModel:
    cached = await get_cached_model(key, model_cls)
    if cached is not None:
        return cached

    fresh = await loader()
    await set_cached_model(key, fresh, ttl_seconds)
    return fresh


def user_cache_key(user_id: uuid.UUID, scope: str, **params: object) -> str:
    key = f"cache:v1:user:{user_id}:{scope}"
    if not params:
        return key
    tail = ":".join(f"{k}={params[k]}" for k in sorted(params.keys()))
    return f"{key}:{tail}"


def daily_tasks_cache_key(day: date) -> str:
    return f"cache:v1:daily_tasks:{day.isoformat()}"


def seconds_until_next_local_midnight(now: datetime | None = None) -> int:
    local_now = now or datetime.now().astimezone()
    next_midnight = datetime.combine(
        local_now.date() + timedelta(days=1),
        datetime.min.time(),
        tzinfo=local_now.tzinfo,
    )
    ttl = int((next_midnight - local_now).total_seconds())
    # Never return non-positive TTL in edge cases (clock skew or DST transitions).
    return max(ttl, 60)


async def invalidate_user_cache(user_id: uuid.UUID) -> None:
    prefix = f"cache:v1:user:{user_id}:"
    try:
        redis = _get_redis_client()
        cursor = 0
        keys_to_delete: list[str] = []
        while True:
            cursor, keys = await redis.scan(cursor=cursor, match=f"{prefix}*", count=200)
            if keys:
                keys_to_delete.extend(keys)
            if cursor == 0:
                break

        if keys_to_delete:
            await redis.delete(*keys_to_delete)
        logger.info("cache invalidate user=%s keys=%s", user_id, len(keys_to_delete))
    except RedisError as exc:
        logger.warning("Cache invalidation failed for user=%s: %s", user_id, exc)
    except Exception as exc:  # pragma: no cover - defensive fallback
        logger.warning("Unexpected cache invalidation error for user=%s: %s", user_id, exc)


async def invalidate_user_scopes(user_id: uuid.UUID, scopes: list[str]) -> None:
    if not scopes:
        return

    try:
        redis = _get_redis_client()
        keys_to_delete: list[str] = []
        for scope in scopes:
            prefix = user_cache_key(user_id, scope)
            cursor = 0
            while True:
                cursor, keys = await redis.scan(cursor=cursor, match=f"{prefix}*", count=200)
                if keys:
                    keys_to_delete.extend(keys)
                if cursor == 0:
                    break

        if keys_to_delete:
            await redis.delete(*keys_to_delete)
        logger.info("cache invalidate user=%s scopes=%s keys=%s", user_id, ",".join(scopes), len(keys_to_delete))
    except RedisError as exc:
        logger.warning("Scoped cache invalidation failed for user=%s scopes=%s: %s", user_id, scopes, exc)
    except Exception as exc:  # pragma: no cover - defensive fallback
        logger.warning("Unexpected scoped cache invalidation error for user=%s: %s", user_id, exc)
