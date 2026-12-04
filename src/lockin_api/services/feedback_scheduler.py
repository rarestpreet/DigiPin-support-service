"""The scheduler for slow work: one background thread that polls the feedback table.

There is no in-memory queue. A `pending` row in `feedback_records` is the outbox entry, so a
restart loses nothing and does not re-fill anything. Every `poll_minutes` the thread claims due
rows, processes them (see feedback_service), and then runs the retention purge. The first poll
comes shortly after start, in case the server sleeps and restarts often.
"""

from __future__ import annotations

import logging
import threading

from lockin_api.providers.base import Geocoder
from lockin_api.services import feedback_service, retention

logger = logging.getLogger("lockin_api.feedback")
STARTUP_DELAY_S = 60.0
BATCH = 100


class FeedbackScheduler:
    def __init__(
        self,
        db,
        geocoder: Geocoder,
        poll_minutes: int,
        feedback_days: int,
        place_days: int,
        note_days: int,
    ) -> None:
        self._db, self._geocoder = db, geocoder
        self._poll_s = poll_minutes * 60.0
        self._days = (feedback_days, place_days, note_days)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="feedback-scheduler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def run_once(self) -> int:
        """One poll: process every due row. Returns how many rows were handled."""
        handled = 0
        while not self._stop.is_set():
            ids = feedback_service.claim_due(self._db, BATCH)
            if not ids:
                break
            for record_id in ids:
                try:
                    feedback_service.process_record(self._db, self._geocoder, record_id)
                except Exception as exc:  # one bad record must not stop the others
                    logger.exception("could not process a feedback record")
                    try:
                        feedback_service.record_error(self._db, record_id, type(exc).__name__)
                    except Exception:
                        logger.exception("could not record the failure")  # lease still holds
                handled += 1
        return handled

    def _run(self) -> None:
        wait = STARTUP_DELAY_S
        while not self._stop.wait(wait):
            wait = self._poll_s
            try:
                self.run_once()
            except Exception:
                logger.exception("feedback poll failed")
            try:
                retention.purge(self._db, *self._days)
            except Exception:
                logger.exception("retention purge failed")
