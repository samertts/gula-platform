from __future__ import annotations

from email.mime.text import MIMEText
from unittest.mock import MagicMock

import pytest
from app.notifications.service import NotificationService

from shared.notifications.sender import NotificationMessage, NotificationSender
from shared.notifications.template import (
    NotificationTemplate,
    content_type_for_channel,
    register_template,
    render_template,
)

ATTACK_NAME = '"><script>alert(1)</script>'
CLINICAL_VALUE = "K+ < 3.5 & 4.0"


def test_html_channel_escapes_interpolated_values():
    rendered = render_template(
        "critical_alert",
        "email",
        {
            "patient_name": ATTACK_NAME,
            "test_name": "Potassium",
            "value": CLINICAL_VALUE,
            "ref_range": "3.5-5.0",
        },
    )
    assert rendered is not None
    assert "<script>" not in rendered["body"]
    assert "&lt;script&gt;" in rendered["body"]
    assert "&quot;&gt;" in rendered["body"]
    assert "&lt; 3.5" in rendered["body"]
    assert rendered["content_type"] == "html"


def test_html_attribute_breakout_is_escaped():
    register_template(
        NotificationTemplate(
            id="wave04_attr_context",
            channels={"email": {"body": '<a href="{url}">link</a>'}},
        )
    )
    rendered = render_template(
        "wave04_attr_context",
        "email",
        {"url": 'x" onmouseover="alert(1)'},
    )
    assert rendered is not None
    assert 'onmouseover="alert(1)' not in rendered["body"]
    assert "&quot;" in rendered["body"]


def test_plain_channels_preserve_literal_clinical_and_legal_characters():
    rendered = render_template(
        "critical_alert",
        "sms",
        {
            "patient_name": "SYN-PATIENT",
            "test_name": "Potassium",
            "value": CLINICAL_VALUE,
            "ref_range": "3.5-5.0",
        },
    )
    assert rendered is not None
    assert CLINICAL_VALUE in rendered["body"]
    assert "&lt;" not in rendered["body"]
    assert rendered["content_type"] == "plain"
    assert content_type_for_channel("push") == "plain"


def test_markdown_channel_escapes_only_its_own_syntax():
    register_template(
        NotificationTemplate(
            id="wave04_markdown_context",
            channels={"telegram": {"body": "{payload}"}},
        )
    )
    rendered = render_template(
        "wave04_markdown_context",
        "telegram",
        {"payload": "*critical* [link]"},
    )
    assert rendered is not None
    assert "\\*critical\\*" in rendered["body"]
    assert "\\[link\\]" in rendered["body"]
    assert rendered["content_type"] == "plain"


def test_attribute_traversal_in_template_field_is_rejected():
    register_template(
        NotificationTemplate(
            id="wave04_traversal",
            channels={"email": {"body": "{name.__class__}"}},
        )
    )
    with pytest.raises(ValueError, match="Unsupported template field"):
        render_template("wave04_traversal", "email", {"name": "SYN"})


def test_sender_uses_explicit_content_type_without_body_sniffing(monkeypatch):
    subtypes: list[str] = []

    class RecordingMIMEText(MIMEText):
        def __init__(self, payload: str, subtype: str):
            subtypes.append(subtype)
            super().__init__(payload, subtype)

    monkeypatch.setattr("shared.notifications.sender.MIMEText", RecordingMIMEText)
    monkeypatch.setattr("shared.notifications.sender.smtplib.SMTP", MagicMock())
    sender = NotificationSender(
        smtp_host="smtp.example.invalid",
        smtp_from="noreply@example.invalid",
    )

    assert (
        sender.send_email("to@example.invalid", "S", "<html><body>safe text</body></html>") is True
    )
    assert (
        sender.send_email(
            "to@example.invalid",
            "S",
            "<html><body>safe text</body></html>",
            content_type="html",
        )
        is True
    )
    assert subtypes == ["plain", "html"]


def test_sender_rejects_unknown_content_type():
    sender = NotificationSender()
    with pytest.raises(ValueError, match="content_type"):
        sender.send_email("to@example.invalid", "S", "body", content_type="text/html")


class _RecordingSender:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def send_email(self, to, subject, body, content_type="plain"):
        self.calls.append(
            {
                "to": to,
                "subject": subject,
                "body": body,
                "content_type": content_type,
            }
        )
        return True


def test_service_propagates_explicit_and_template_content_types(monkeypatch):
    fake = _RecordingSender()
    monkeypatch.setattr("app.notifications.service.get_sender", lambda: fake)
    service = NotificationService()

    service.send(
        "email",
        "to@example.invalid",
        body="<html>attacker text</html>",
        content_type="plain",
    )
    service.send_template(
        "critical_alert",
        "email",
        "to@example.invalid",
        {
            "patient_name": ATTACK_NAME,
            "test_name": "Potassium",
            "value": CLINICAL_VALUE,
            "ref_range": "3.5-5.0",
        },
    )

    assert fake.calls[0]["content_type"] == "plain"
    assert fake.calls[0]["body"] == "<html>attacker text</html>"
    assert fake.calls[1]["content_type"] == "html"
    assert "<script>" not in str(fake.calls[1]["body"])
    assert "&lt;script&gt;" in str(fake.calls[1]["body"])


def test_structured_message_content_type_reaches_sender(monkeypatch):
    fake = _RecordingSender()
    monkeypatch.setattr("app.notifications.service.get_sender", lambda: fake)
    message = NotificationMessage(
        to="to@example.invalid",
        subject="S",
        body="literal <legal> text",
        content_type="plain",
    )
    result = NotificationService().send_from_message(message)

    assert result.success is True
    assert fake.calls[0]["content_type"] == "plain"
    assert fake.calls[0]["body"] == "literal <legal> text"
