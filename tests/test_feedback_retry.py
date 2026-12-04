"""Retry schedule for stored feedback: pure logic, no database."""

from datetime import UTC, datetime, timedelta

from lockin_api.services.feedback_service import (
    MAX_ATTEMPTS,
    RETRY_DELAYS_H,
    retry_delay,
    schedule_retry,
)
from lockin_api.storage.models import FeedbackRecord

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)


def _row() -> FeedbackRecord:
    return FeedbackRecord(status="pending", attempts=0)


def test_delays_grow_then_give_up():
    delays = [retry_delay(n) for n in range(1, MAX_ATTEMPTS + 1)]
    assert delays[:-1] == [timedelta(hours=h) for h in RETRY_DELAYS_H]
    assert delays[-1] is None
    assert delays == sorted(d for d in delays if d) + [None]


def test_failure_schedules_next_try():
    rec = _row()
    schedule_retry(rec, "geocoder unavailable", NOW)
    assert (rec.status, rec.attempts) == ("pending", 1)
    assert rec.next_attempt_at == NOW + timedelta(hours=RETRY_DELAYS_H[0])
    assert rec.last_error == "geocoder unavailable"


def test_last_failure_marks_failed():
    rec = _row()
    for _ in range(MAX_ATTEMPTS):
        schedule_retry(rec, "boom", NOW)
    assert (rec.status, rec.attempts) == ("failed", MAX_ATTEMPTS)


def test_error_label_is_truncated():
    rec = _row()
    schedule_retry(rec, "x" * 500, NOW)
    assert len(rec.last_error) == 100
