from pydantic import BaseModel


class ReviewItemResponse(BaseModel):
    id: str
    topic: str
    priority: str
    reason: str


class DailyActivityResponse(BaseModel):
    day: str
    value: int
    isToday: bool


class DashboardResponse(BaseModel):
    reviewItems: list[ReviewItemResponse]
    weeklyActivity: list[DailyActivityResponse]
