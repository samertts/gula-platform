from __future__ import annotations

import html
import logging
import re
import string
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger("gula.notifications.template")

# Escaping is a property of the destination channel, never of the value text.
# Plain channels keep clinical and legal characters byte-for-byte literal.
_HTML_CHANNELS = frozenset({"email"})
_MARKDOWN_CHANNELS = frozenset({"telegram"})
_FIELD_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_MARKDOWN_SPECIALS = "\\`*_{}[]()#+-!|>.~"


def content_type_for_channel(channel: str) -> str:
    """Explicit MIME subtype for a channel; no body sniffing anywhere."""
    return "html" if channel in _HTML_CHANNELS else "plain"


def _escape_html(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _escape_markdown(value: Any) -> str:
    escaped = str(value).replace("\\", "\\\\")
    for char in _MARKDOWN_SPECIALS:
        escaped = escaped.replace(char, f"\\{char}")
    return escaped


def _escape_plain(value: Any) -> str:
    return str(value)


def _escape_for_channel(channel: str):
    if channel in _HTML_CHANNELS:
        return _escape_html
    if channel in _MARKDOWN_CHANNELS:
        return _escape_markdown
    return _escape_plain


def _safe_format(template_text: str, data: dict[str, Any], escape) -> str:
    """Interpolate only simple allowlisted fields, escaped for the channel."""
    formatter = string.Formatter()
    for _, field_name, format_spec, conversion in formatter.parse(template_text):
        if field_name is None:
            continue
        if not _FIELD_NAME_RE.fullmatch(field_name):
            raise ValueError("Unsupported template field access")
        if conversion not in (None, "s"):
            raise ValueError("Unsupported template conversion")
        if any(char in (format_spec or "") for char in ".[(:"):
            raise ValueError("Unsupported template format specifier")
    safe_data = {key: escape(value) for key, value in data.items()}
    return template_text.format_map(safe_data)


@dataclass
class NotificationTemplate:
    id: str
    channels: dict[str, dict[str, str]] = field(default_factory=dict)
    default_channel: str = "email"

    def render(self, channel: str, data: dict[str, Any] | None = None) -> dict[str, str]:
        data = data or {}
        channel_config = self.channels.get(channel, self.channels.get(self.default_channel, {}))
        # Subjects remain literal text on every channel; only interpolated
        # body values are formatted for the destination renderer.
        subject = _safe_format(channel_config.get("subject", ""), data, _escape_plain)
        body = _safe_format(
            channel_config.get("body", ""),
            data,
            _escape_for_channel(channel),
        )
        return {
            "subject": subject,
            "body": body,
            "content_type": content_type_for_channel(channel),
        }


_BUILTIN_TEMPLATES: dict[str, NotificationTemplate] = {
    "welcome_email": NotificationTemplate(
        id="welcome_email",
        channels={
            "email": {
                "subject": "Welcome to GULA Platform",
                "body": "Hello {name},\n\nWelcome to GULA Platform.\n\nBest regards,\nGULA Team",
            }
        },
    ),
    "password_reset": NotificationTemplate(
        id="password_reset",
        channels={
            "email": {
                "subject": "Password Reset",
                "body": "Hello {name},\n\nUse this code to reset your password: {code}\n\nBest regards,\nGULA Team",
            },
            "sms": {"subject": "", "body": "Your GULA password reset code: {code}"},
        },
    ),
    "test_result_ready": NotificationTemplate(
        id="test_result_ready",
        channels={
            "email": {
                "subject": "Your Test Results Are Ready",
                "body": "Hello {name},\n\nYour test results for {test_name} are now available.\n\nBest regards,\nGULA Team",
            },
            "sms": {"subject": "", "body": "Your GULA test results for {test_name} are ready."},
            "push": {
                "subject": "Test Results Ready",
                "body": "Your {test_name} results are now available.",
            },
        },
    ),
    "critical_alert": NotificationTemplate(
        id="critical_alert",
        channels={
            "email": {
                "subject": "CRITICAL ALERT: {patient_name}",
                "body": "CRITICAL ALERT\n\nPatient: {patient_name}\nTest: {test_name}\nValue: {value}\nReference Range: {ref_range}\n\nAction Required Immediately.\n\nGULA Platform",
            },
            "sms": {"subject": "", "body": "CRITICAL: {patient_name} - {test_name}: {value}"},
            "push": {
                "subject": "Critical Alert",
                "body": "Critical value for {patient_name}: {test_name} = {value}",
            },
            "telegram": {
                "subject": "",
                "body": "CRITICAL ALERT\nPatient: {patient_name}\nTest: {test_name}\nValue: {value}\nRef: {ref_range}",
            },
        },
    ),
}


def get_template(template_id: str) -> NotificationTemplate | None:
    return _BUILTIN_TEMPLATES.get(template_id)


def register_template(template: NotificationTemplate) -> None:
    _BUILTIN_TEMPLATES[template.id] = template


def render_template(
    template_id: str, channel: str, data: dict[str, Any] | None = None
) -> dict[str, str] | None:
    template = get_template(template_id)
    if template is None:
        logger.warning("Template not found: %s", template_id)
        return None
    return template.render(channel, data)


__all__ = [
    "NotificationTemplate",
    "content_type_for_channel",
    "get_template",
    "register_template",
    "render_template",
]
