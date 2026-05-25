from pydantic import BaseModel


class NotificationItem(BaseModel):
    id: str
    title: str
    message: str
    type: str
    read: bool
    createdAt: str


class NotificationsResponse(BaseModel):
    notifications: list[NotificationItem]
    unreadCount: int
    total: int
