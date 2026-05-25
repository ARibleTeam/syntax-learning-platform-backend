from pydantic import BaseModel


class ReviewItemOut(BaseModel):
    id: str
    topicId: str
    topic: str
    priority: str
    reason: str
    questionCount: int
    currentIndex: int


class ReviewsResponse(BaseModel):
    reviews: list[ReviewItemOut]
    total: int
