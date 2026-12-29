"""AI6-only request latency budget. Never changes AI5 or DANIA behavior.

The budget limits optional in-request recovery and audit waits; expired audits fail CLOSED,
and no model answer is presented as verified without a completed source audit.
"""
import os
import time
from contextlib import contextmanager
from contextvars import ContextVar

_DEADLINE = ContextVar("ai6_response_deadline", default=None)


@contextmanager
def turn_budget(seconds=None):
    """Bind a private deadline to one authenticated AI6 /chat request."""
    if seconds is None:
        try:
            seconds = float(os.getenv("AI6_TURN_BUDGET_SECONDS", "240"))
        except (TypeError, ValueError):
            seconds = 240
    # Configurable but bounded; prevent accidental zero or endless retries.
    seconds = max(90.0, min(360.0, float(seconds)))
    token = _DEADLINE.set(time.monotonic() + seconds)
    try:
        yield
    finally:
        _DEADLINE.reset(token)


def active():
    return _DEADLINE.get() is not None


def remaining():
    deadline = _DEADLINE.get()
    return None if deadline is None else max(0.0, deadline - time.monotonic())


def has_time(seconds):
    left = remaining()
    return left is None or left >= seconds


def request_timeout(default, reserve=0):
    """Network read timeout bounded by remaining time and next-stage reserve."""
    left = remaining()
    return float(default) if left is None else max(0.0, min(float(default), left - reserve))
