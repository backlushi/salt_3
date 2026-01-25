from apscheduler.schedulers.asyncio import AsyncIOScheduler
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
import logging

logger = logging.getLogger(__name__)

class NotificationService:
    def __init__(self, db_session: Session = None):
        self.scheduler = AsyncIOScheduler()
        self.db_session = db_session

    async def start(self):
        self.scheduler.start()
        logger.debug("Scheduler started")

    async def shutdown(self):
        self.scheduler.shutdown()
        logger.debug("Scheduler shut down")

    async def schedule_notification(self, recipe_id: str, user_id: str, db: Session):
        """Создает запись в БД для scheduled_notifications"""
        from core.db.notification_model import ScheduledNotification

        notification_time = datetime.now() + timedelta(hours=3)

        # Создаем запись в БД
        notification = ScheduledNotification(
            user_id=user_id,
            recipe_id=recipe_id,
            scheduled_at=notification_time,
            message=f"Вы приготовили рецепт?",
            is_sent=False
        )
        db.add(notification)
        db.commit()

        # Планируем отправку уведомления
        self.scheduler.add_job(
            self._send_notification,
            'date',
            run_date=notification_time,
            args=[recipe_id, user_id, notification.id, db]
        )

        logger.debug(f"Notification scheduled for {notification_time} (recipe_id={recipe_id}, user_id={user_id})")

    async def _send_notification(self, recipe_id: str, user_id: str, notification_id: int, db: Session):
        """Отправляет push-уведомление и обновляет статус в БД"""
        from core.db.notification_model import ScheduledNotification

        print(f"Push notification for user {user_id}: Did you cook recipe {recipe_id}?")
        # TODO: Добавить вызов Firebase/APNs API для отправки реального уведомления

        # Обновляем статус в БД
        notification = db.query(ScheduledNotification).filter(ScheduledNotification.id == notification_id).first()
        if notification:
            notification.is_sent = True
            db.commit()
            logger.debug(f"Notification marked as sent (id={notification_id})")

    async def confirm_consumption(self, recipe_id: str, user_id: str, confirmed: bool, db: Session):
        """Обновляет статус подтверждения в consumption_history"""
        from core.db.consumption_history_model import ConsumptionHistory

        # Находим последнюю запись для этого рецепта и пользователя
        history_entry = db.query(ConsumptionHistory).filter(
            ConsumptionHistory.recipe_id == recipe_id,
            ConsumptionHistory.user_id == user_id,
            ConsumptionHistory.status == "in_cooking"
        ).order_by(ConsumptionHistory.consumed_at.desc()).first()

        if history_entry:
            history_entry.status = "confirmed" if confirmed else "cancelled"
            db.commit()
            logger.debug(f"Consumption confirmed={confirmed} for recipe_id={recipe_id}, user_id={user_id}")