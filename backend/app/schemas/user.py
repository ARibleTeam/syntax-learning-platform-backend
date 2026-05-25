from pydantic import BaseModel


# --- /api/user/me & PUT /api/user/profile ---

class UserProfileData(BaseModel):
    id: str
    name: str
    email: str
    level: int
    xp: int
    nextLevelXp: int
    daysOnPlatform: int


class UserMeResponse(BaseModel):
    user: UserProfileData


class UpdateProfileRequest(BaseModel):
    name: str | None = None


# --- /api/user/stats ---

class DifficultyStatItem(BaseModel):
    solved: int
    total: int


class UserStatsData(BaseModel):
    totalSolved: int
    totalQuestions: int
    totalErrors: int
    successRate: int
    difficultyStats: dict[str, DifficultyStatItem]


class UserStatsResponse(BaseModel):
    stats: UserStatsData


# --- /api/user/activity/weekly ---

class WeeklyActivityDay(BaseModel):
    day: str
    value: int
    isToday: bool


class WeeklyActivityResponse(BaseModel):
    activities: list[WeeklyActivityDay]


# --- /api/user/activity/heatmap ---

class HeatmapDay(BaseModel):
    date: str
    level: int
    success: int
    error: int


class HeatmapResponse(BaseModel):
    activities: list[HeatmapDay]
    period: str


# --- /api/user/topics/stats ---

class TopicStatItem(BaseModel):
    topicId: str
    topicTitle: str
    topicColor: str
    progress: int
    total: int
    solvedCount: int
    errorCount: int


class TopicStatsResponse(BaseModel):
    topicStats: list[TopicStatItem]


# --- /api/user/streak ---

class StreakResponse(BaseModel):
    streakDays: int
    lastActivityDate: str | None


# --- /api/user/achievements ---

class AchievementItem(BaseModel):
    id: str
    title: str
    description: str
    iconUrl: str
    unlocked: bool


class AchievementsResponse(BaseModel):
    achievements: list[AchievementItem]
    total: int


