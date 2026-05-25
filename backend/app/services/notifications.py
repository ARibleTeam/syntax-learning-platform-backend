import uuid

from fastapi import HTTPException, status
from sqlalchemy import func as sa_func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import Notification
from app.models.user import User
from app.schemas.notification import NotificationItem, NotificationsResponse


class NotificationService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_notifications(self, user: User, limit: int, offset: int) -> NotificationsResponse:
        total_q = await self.db.execute(
            select(sa_func.count())
            .select_from(Notification)
            .where(Notification.user_id == user.id)
        )
        total = total_q.scalar() or 0

        result = await self.db.execute(
            select(Notification)
            .where(Notification.user_id == user.id)
            .order_by(Notification.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        items = result.scalars().all()

        unread_q = await self.db.execute(
            select(sa_func.count())
            .select_from(Notification)
            .where(Notification.user_id == user.id, Notification.read.is_(False))
        )
        unread_count = unread_q.scalar() or 0

        return NotificationsResponse(
            notifications=[
                NotificationItem(
                    id=str(n.id),
                    title=n.title,
                    message=n.message,
                    type=n.type,
                    read=n.read,
                    createdAt=n.created_at.isoformat(),
                )
                for n in items
            ],
            unreadCount=unread_count,
            total=total,
        )

    async def mark_notification_read(self, user: User, notification_id: str) -> dict:
        try:
            nid = uuid.UUID(notification_id)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid notification id")

        result = await self.db.execute(
            select(Notification).where(
                Notification.id == nid,
                Notification.user_id == user.id,
            )
        )
        notification = result.scalar_one_or_none()
        if not notification:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")

        notification.read = True
        await self.db.commit()
        return {"ok": True}

    async def mark_all_notifications_read(self, user: User) -> dict:
        result = await self.db.execute(
            select(Notification).where(
                Notification.user_id == user.id,
                Notification.read.is_(False),
            )
        )
        for notification in result.scalars().all():
            notification.read = True
        await self.db.commit()
        return {"ok": True}
