
import sys
from datetime import datetime

if sys.version_info >= (3, 11):  # noqa: UP036 — Python <3.11 compat
    from datetime import UTC
    from enum import StrEnum
else:
    UTC = UTC
    from enum import Enum
    class StrEnum(str, Enum):  # noqa: UP042 — Python <3.11 compat
        pass

def to_utc_datetime(value: datetime) -> datetime:
    """Normalize SQLite-naive and timezone-aware timestamps to UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


__all__ = ["UTC", "StrEnum", "to_utc_datetime"]
