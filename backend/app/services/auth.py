import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import RefreshToken, User
from app.schemas.auth import (
    LoginRequest,
    MessageResponse,
    RefreshTokenRequest,
    RegisterRequest,
    TokenResponse,
)
from app.utils.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def _create_tokens(self, user: User) -> TokenResponse:
        access = create_access_token(str(user.id))
        refresh, expires = create_refresh_token(str(user.id))

        rt = RefreshToken(user_id=user.id, token=refresh, expires_at=expires)
        self.db.add(rt)
        await self.db.flush()

        return TokenResponse(token=access, refreshToken=refresh)

    async def login(self, body: LoginRequest) -> TokenResponse:
        result = await self.db.execute(select(User).where(User.email == body.email))
        user = result.scalar_one_or_none()

        if user is None or not verify_password(body.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
            )

        return await self._create_tokens(user)

    async def register(self, body: RegisterRequest) -> TokenResponse:
        existing = await self.db.execute(select(User).where(User.email == body.email))
        if existing.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already registered",
            )

        user = User(
            name=f"{body.firstName} {body.lastName}",
            email=body.email,
            password_hash=hash_password(body.password),
        )
        self.db.add(user)
        await self.db.flush()

        return await self._create_tokens(user)

    async def logout(self, user: User) -> MessageResponse:
        await self.db.execute(delete(RefreshToken).where(RefreshToken.user_id == user.id))
        return MessageResponse(message="Вы успешно вышли из системы.")

    async def refresh(self, body: RefreshTokenRequest) -> TokenResponse:
        payload = decode_token(body.refreshToken)
        if payload is None or payload.get("type") != "refresh":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token",
            )

        user_id = payload.get("sub")
        result = await self.db.execute(
            select(RefreshToken).where(
                RefreshToken.token == body.refreshToken,
                RefreshToken.user_id == uuid.UUID(user_id),
            )
        )
        stored = result.scalar_one_or_none()
        if stored is None or stored.expires_at.replace(tzinfo=timezone.utc) < datetime.now(
            timezone.utc
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token expired or revoked",
            )

        await self.db.delete(stored)

        user_result = await self.db.execute(select(User).where(User.id == uuid.UUID(user_id)))
        user = user_result.scalar_one_or_none()
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found",
            )

        return await self._create_tokens(user)
