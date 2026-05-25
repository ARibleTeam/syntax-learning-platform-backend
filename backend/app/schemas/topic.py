from pydantic import BaseModel


class TheorySectionResponse(BaseModel):
    title: str
    content: str


class TopicResponse(BaseModel):
    id: str
    title: str
    subtitle: str
    progress: int
    total: int
    status: str
    color: str
    difficulty: str | None = None
    codeSnippet: str | None = None
    # расширенное описание, что именно будет изучено
    longDescription: str | None = None
    theorySections: list[TheorySectionResponse] | None = None
    solvedCount: int | None = None
    errorCount: int | None = None


class TopicListResponse(BaseModel):
    topics: list[TopicResponse]
    total: int
