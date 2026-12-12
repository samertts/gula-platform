import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from shared.circuit_breaker import CircuitBreaker, CircuitState
from shared.notifications.sender import NotificationMessage, get_sender
from shared.notifications.template import content_type_for_channel, render_template

logger = logging.getLogger("gula.notifications")


@dataclass
class NotificationResult:
    success: bool
    channel: str
    recipient: str
    error: str | None = None
    audit_log_id: int | None = None


class NotificationService:
    def __init__(self) -> None:
        self._circuit_breaker = CircuitBreaker(
            name="notification",
            failure_threshold=10,
            recovery_timeout=30,
        )

    def _run_with_circuit(self, fn: Callable[[], bool]) -> tuple[bool, str | None]:
        if self._circuit_breaker.state == CircuitState.OPEN:
            return False, "Circuit breaker open"

        def guarded() -> bool:
            result = fn()
            if not result:
                raise RuntimeError("Delivery failed")
            return True

        try:
            self._circuit_breaker.call(guarded)
            return True, None
        except Exception as exc:
            return False, str(exc)

    def send(
        self,
        channel: str,
        to: str,
        subject: str = "",
        body: str = "",
        template_id: str = "",
        template_data: dict[str, Any] | None = None,
        priority: str = "normal",
        content_type: str | None = None,
    ) -> NotificationResult:
        rendered_content_type: str | None = None
        if template_id:
            rendered = render_template(template_id, channel, template_data)
            if rendered:
                subject = rendered.get("subject", subject)
                body = rendered.get("body", body)
                rendered_content_type = rendered.get("content_type")

        # Explicit caller choice wins; otherwise the template/channel decides.
        effective_content_type = (
            content_type or rendered_content_type or content_type_for_channel(channel)
        )
        sender = get_sender()
        if channel == "email":

            def deliver() -> bool:
                return sender.send_email(
                    to,
                    subject,
                    body,
                    content_type=effective_content_type,
                )
        elif channel == "sms":

            def deliver() -> bool:
                return sender.send_sms(to, body)
        elif channel == "whatsapp":

            def deliver() -> bool:
                return sender.send_whatsapp(to, body)
        elif channel == "push":

            def deliver() -> bool:
                return sender.send_push(to, subject, body, template_data)
        elif channel == "ntfy":
            ntfy_data = template_data or {}

            def deliver() -> bool:
                return sender.send_ntfy(
                    body,
                    title=subject or "GULA alert",
                    topic=to,
                    priority=str(ntfy_data.get("priority", priority)),
                    tags=str(ntfy_data.get("tags", "")),
                )
        else:
            return NotificationResult(
                success=False,
                channel=channel,
                recipient=to,
                error=f"Unknown channel: {channel}",
            )

        success, error = self._run_with_circuit(deliver)
        if success:
            return NotificationResult(success=True, channel=channel, recipient=to)
        logger.error("[NOTIFICATION] %s delivery failed to %s: %s", channel, to, error)
        return NotificationResult(
            success=False,
            channel=channel,
            recipient=to,
            error=error,
        )

    def send_from_message(self, message: NotificationMessage) -> NotificationResult:
        """Propagate an explicit content_type from a structured message."""
        return self.send(
            "email",
            message.to,
            subject=message.subject,
            body=message.body,
            template_id=message.template_id,
            template_data=message.template_data or None,
            priority=message.priority,
            content_type=message.content_type or None,
        )

    def send_email(
        self,
        to: str,
        subject: str,
        body: str,
        content_type: str = "plain",
    ) -> NotificationResult:
        return self.send(
            "email",
            to,
            subject=subject,
            body=body,
            content_type=content_type,
        )

    def send_sms(self, to: str, body: str) -> NotificationResult:
        return self.send("sms", to, body=body)

    def send_push(
        self,
        token: str,
        title: str,
        body: str,
        data: dict[str, Any] | None = None,
    ) -> NotificationResult:
        return self.send("push", token, subject=title, body=body, template_data=data)

    def send_whatsapp(self, to: str, body: str) -> NotificationResult:
        return self.send("whatsapp", to, body=body)

    def send_ntfy(
        self,
        topic: str,
        title: str,
        body: str,
        priority: str = "normal",
        tags: str = "",
    ) -> NotificationResult:
        return self.send(
            "ntfy",
            topic,
            subject=title,
            body=body,
            priority=priority,
            template_data={"priority": priority, "tags": tags},
        )

    def send_telegram(self, bot_token: str, chat_id: str, message: str) -> NotificationResult:
        from .telegram import send_telegram

        success, error = self._run_with_circuit(lambda: send_telegram(bot_token, chat_id, message))
        return NotificationResult(
            success=success,
            channel="telegram",
            recipient=chat_id,
            error=error,
        )

    def send_template(
        self,
        template_id: str,
        channel: str,
        to: str,
        data: dict[str, Any] | None = None,
    ) -> NotificationResult:
        rendered = render_template(template_id, channel, data)
        if rendered is None:
            return NotificationResult(
                success=False,
                channel=channel,
                recipient=to,
                error=f"Template not found: {template_id}",
            )
        return self.send(
            channel,
            to,
            subject=rendered.get("subject", ""),
            body=rendered.get("body", ""),
            content_type=rendered.get("content_type"),
        )


_service: NotificationService | None = None


def get_service() -> NotificationService:
    global _service
    if _service is None:
        _service = NotificationService()
    return _service


__all__ = [
    "NotificationResult",
    "NotificationService",
    "get_service",
]
