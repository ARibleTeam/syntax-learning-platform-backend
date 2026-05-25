from dataclasses import dataclass


BASE_NEXT_LEVEL_XP = 2000
LEVEL_MULTIPLIER = 1.5


@dataclass(slots=True)
class LevelState:
    level: int
    xp: int
    next_level_xp: int


def level_state_from_total_xp(total_xp: int) -> LevelState:
    xp_left = max(0, int(total_xp))
    level = 1
    next_level = BASE_NEXT_LEVEL_XP
    while xp_left >= next_level:
        xp_left -= next_level
        level += 1
        next_level = int(next_level * LEVEL_MULTIPLIER)
    return LevelState(level=level, xp=xp_left, next_level_xp=next_level)


def total_xp_from_level_state(level: int, xp: int) -> int:
    safe_level = max(1, int(level))
    safe_xp = max(0, int(xp))
    total = 0
    next_level = BASE_NEXT_LEVEL_XP
    for _ in range(1, safe_level):
        total += next_level
        next_level = int(next_level * LEVEL_MULTIPLIER)
    return total + safe_xp
