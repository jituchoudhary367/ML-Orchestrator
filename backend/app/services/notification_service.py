"""
Notification Service — in-app, Slack webhook, and email (SES) delivery.
Phase 3: Emits notification.created events via the Outbox pattern.
"""
import json
import logging
from typing import Optional

from sqlalchemy.orm import Session

from config import settings
from app.events.schemas import DomainEvent
from app.events.types import EventType
from app.events.outbox import emit_event

logger = logging.getLogger(__name__)


class NotificationService:
    def __init__(self, db: Session):
        self.db = db

    def send_in_app(
        self,
        user_id: str,
        notification_type: str,
        title: str,
        message: str,
        link: Optional[str] = None,
    ):
        """Create a persistent in-app notification and emit real-time event."""
        try:
            from app.database.models.notification import Notification, NotificationType
            n = Notification(
                user_id=user_id,
                type=notification_type,
                title=title,
                message=message,
                link=link,
            )
            self.db.add(n)
            # Emit real-time event alongside DB insert (same transaction)
            emit_event(
                self.db,
                DomainEvent.create(
                    event_type=EventType.NOTIFICATION_CREATED,
                    entity_id=n.id,
                    user_id=user_id,
                    payload={
                        "notification_id": n.id,
                        "user_id": user_id,
                        "type": notification_type,
                        "title": title,
                        "message": message,
                        "link": link,
                        "read": False,
                    },
                ),
            )
            self.db.commit()
        except Exception as e:
            logger.warning(f"In-app notification failed: {e}")

    def send_slack(self, message: str, webhook_url: Optional[str] = None):
        """Post message to a Slack incoming webhook."""
        url = webhook_url or settings.SLACK_WEBHOOK_URL
        if not url:
            return
        try:
            import urllib.request
            payload = json.dumps({"text": message}).encode()
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=5)
        except Exception as e:
            logger.warning(f"Slack notification failed: {e}")

    def send_email(self, to: str, subject: str, html_body: str):
        """Send transactional email via AWS SES."""
        if not settings.SES_FROM_EMAIL:
            logger.debug("SES not configured — skipping email")
            return
        try:
            import boto3
            client = boto3.client(
                "ses",
                region_name=settings.SES_REGION or "us-east-1",
            )
            client.send_email(
                Source=settings.SES_FROM_EMAIL,
                Destination={"ToAddresses": [to]},
                Message={
                    "Subject": {"Data": subject},
                    "Body": {"Html": {"Data": html_body}},
                },
            )
        except Exception as e:
            logger.warning(f"SES email failed: {e}")

    def dispatch_alert(
        self,
        project_id: str,
        metric_name: str,
        metric_value: float,
        alert_type: str,
        message: str,
    ):
        """
        Check AlertRules for the project and dispatch notifications
        to all configured channels whose threshold is breached.
        """
        try:
            from app.database.models.notification import AlertRule, NotificationType
            from app.database.models.user import User

            rules = (
                self.db.query(AlertRule)
                .filter(
                    AlertRule.project_id == project_id,
                    AlertRule.metric_name == metric_name,
                    AlertRule.enabled == True,
                )
                .all()
            )

            for rule in rules:
                threshold = float(rule.threshold)
                breached = (
                    (rule.direction == "above" and metric_value > threshold) or
                    (rule.direction == "below" and metric_value < threshold)
                )
                if not breached:
                    continue

                channels = json.loads(rule.channels)
                title = f"Alert: {rule.name}"
                full_message = (
                    f"{message}\n"
                    f"Metric: {metric_name} = {metric_value:.4f} "
                    f"(threshold: {rule.direction} {threshold})"
                )

                # In-app
                if channels.get("in_app"):
                    self.send_in_app(
                        user_id=rule.user_id,
                        notification_type=NotificationType.drift_detected,
                        title=title,
                        message=full_message,
                        link=f"/projects/{project_id}/monitoring",
                    )

                # Slack
                if channels.get("slack") and settings.SLACK_WEBHOOK_URL:
                    self.send_slack(f"*{title}* — {full_message}")

                # Email
                if channels.get("email"):
                    user = self.db.query(User).filter(User.id == rule.user_id).first()
                    if user:
                        self.send_email(
                            to=user.email,
                            subject=title,
                            html_body=f"<p>{full_message}</p>",
                        )
        except Exception as e:
            logger.error(f"Alert dispatch failed: {e}")

    def notify_pipeline_event(
        self,
        project_id: str,
        event_type: str,
        title: str,
        message: str,
        user_ids: list[str],
    ):
        """Convenience method to notify multiple users about a pipeline event."""
        for user_id in user_ids:
            self.send_in_app(
                user_id=user_id,
                notification_type=event_type,
                title=title,
                message=message,
                link=f"/projects/{project_id}",
            )
