"""Shared cooldown policy for a publisher that explicitly rejects a request."""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import re


REFUSALS = (403, 412, 429)
MARKED_STATUS = re.compile(
    r"(?<![a-z0-9])(?:HTTP(?:/[\d.]+)?(?:\s*error)?|status(?:[_ ]code)?|状态码)"
    r"\s*[:=_-]?\s*(403|412|429)(?!\d)", re.I)
STATUS_REASON = re.compile(
    r"(?<!\d)(403|412|429)\s+(?:client error|forbidden|precondition failed|too many requests)\b", re.I)


def refusal_status(detail) -> int | None:
    """Identify explicit HTTP refusals in live exceptions or saved collector details."""
    if isinstance(detail, int):
        return detail if detail in REFUSALS else None
    if isinstance(detail, BaseException):
        response = getattr(detail, "response", None)
        for code in (getattr(detail, "status", None), getattr(detail, "code", None),
                     getattr(response, "status_code", None)):
            if code in REFUSALS:
                return code
    text = str(detail or "").strip()
    match = MARKED_STATUS.search(text) or STATUS_REASON.search(text)
    if match:
        return int(match[1])
    return int(text) if text in ("403", "412", "429") else None


def retry_after_deadline(value, now=None) -> datetime | None:
    """Translate an HTTP Retry-After into an absolute UTC deadline."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    text = str(value or "").strip()
    if not text:
        return None
    if text.isascii() and text.isdigit():
        digits = text.lstrip("0") or "0"
        last = datetime.max.replace(tzinfo=timezone.utc, microsecond=0)
        if len(digits) > 12:
            return last
        try:
            due = now + timedelta(seconds=int(digits))
            if due.microsecond and int(digits):
                due += timedelta(microseconds=1000000 - due.microsecond)
        except OverflowError:
            return last
    else:
        try:
            due = parsedate_to_datetime(text)
            due = (due if due.tzinfo else due.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
        except (TypeError, ValueError, OverflowError):
            return None
    return due if due > now else None


class PublisherRefusal(ValueError):
    def __init__(self, status, retry_after=None, now=None):
        super().__init__(f"网站响应 HTTP {status}")
        self.status = status
        self.retry_after_until = retry_after_deadline(retry_after, now)


def refusal_delay_seconds(attempts: int) -> int:
    """Back off one day per consecutive refusal, up to three days."""
    return min(3, max(1, attempts)) * 86400
