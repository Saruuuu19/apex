from datetime import UTC, datetime


def utc_now() -> datetime:
    """Naive UTC, the project-wide convention for DateTime() columns."""
    return datetime.now(UTC).replace(tzinfo=None)
