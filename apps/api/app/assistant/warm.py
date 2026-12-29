"""Prepare what the first question needs while the student is still typing it."""

from __future__ import annotations

import json
import logging
import threading
import time

from app.assistant import money, search
from app.assistant.engine import FAMILIES
from app.db.session import SessionLocal
from app.discovery import store

logger = logging.getLogger("scholarai")
_lock = threading.Lock()
_done = False
CALLS = list(dict.fromkeys(k for f in FAMILIES.values() for v in f for k in v["kb"]))


def start():
    """Runs after the page was opened. A failure only means a slower first answer. The indexes are
    loaded once per process; the daily exchange rates are looked up again when they have expired,
    because their service can make the free server wait for eight seconds."""
    global _done
    if not _lock.acquire(blocking=False):
        return
    started = time.monotonic()
    try:
        with SessionLocal() as db:
            if _done:
                money.rate(db, "EUR", "USD")
                return
            store.rows(db)
            for key in CALLS:
                search.index_of(db, key)
            money.rate(db, "EUR", "USD")
            search.search(db, "Can I work part time?", "part-time employment", CALLS[:1])
        _done = True
        event = {"event": "assistant_warm", "ms": round((time.monotonic() - started) * 1000)}
        logger.info(json.dumps(event))
    except Exception as exc:
        logger.warning(json.dumps({"event": "assistant_warm_failed", "error": type(exc).__name__}))
    finally:
        _lock.release()
