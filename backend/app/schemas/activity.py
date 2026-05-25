from pydantic import BaseModel


class CalendarResponse(BaseModel):
    month: str
    year: int
    monthNumber: int
    activeDays: list[int]
    today: int
    daysInMonth: int


class DailyTaskItemResponse(BaseModel):
    taskId: str
    taskTitle: str
    topicId: str
    topicTitle: str


class DailyTaskResponse(BaseModel):
    tasks: list[DailyTaskItemResponse]
    available: bool
