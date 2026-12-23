"""Approximate incident dates for the C2 context contract. No provider or database IO.

C1 accepted only a full date (an ISO day or "D Month YYYY"), so a post that says
"sejak September 2023" could not carry its date at all: the date was dropped, and the
event reference went with it. C2 keeps the precision the post actually states.

A value is only ever a verbatim span of the post. This module never derives a day the
post does not state, and ``establishes_date`` is False for every approximate precision,
so nothing downstream can read a month or a year as the moment an event happened.
"""
import re
from datetime import date

MONTHS = {name: index for index, name in enumerate(
    ("januari", "februari", "maret", "april", "mei", "juni", "juli", "agustus",
     "september", "oktober", "november", "desember"), 1)}

PRECISION_DAY = "DAY"
PRECISION_MONTH = "MONTH"
PRECISION_YEAR = "YEAR"

# Uncertainty words a post puts before a date. Kept verbatim: "minimal sejak" is not
# the same claim as "sejak", and neither is a statement of when the event happened.
QUALIFIERS = ("paling lambat sejak", "minimal sejak", "paling sedikit sejak",
              "sejak minimal", "sejak sekitar", "kira-kira sejak", "sekitar",
              "kira-kira", "sekira", "minimal", "paling lambat", "sejak", "pada", "di")


def _norm(text):
    return " ".join(str(text or "").split())


def uncertainty_before(quote, value):
    """The verbatim uncertainty words between the start of the quote and the value."""
    q, v = _norm(quote), _norm(value)
    if not v or v not in q:
        return None
    head = q[:q.index(v)].strip(" ,;:-")
    lowered = head.casefold()
    for token in QUALIFIERS:
        if lowered.endswith(token):
            return head[-len(token):]
    return None


def parse_precision(value, quote):
    """(precision, iso, establishes_date) for a verbatim date span.

    Raises ValueError for anything that is not an exact day, a month with a year, or a
    year alone. An unparseable span is reported with its value, never guessed, padded or
    truncated to a precision the post did not state.
    """
    v = _norm(value)
    if not v or v not in _norm(quote):
        raise ValueError("date value must be a verbatim span of its quote: %r" % value)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        try:
            day = date.fromisoformat(v)
        except ValueError:
            raise ValueError("date is not a real calendar day: %r" % value)
        return PRECISION_DAY, day.isoformat(), True
    match = re.fullmatch(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", v)
    if match and match.group(2).casefold() in MONTHS:
        try:
            day = date(int(match.group(3)), MONTHS[match.group(2).casefold()],
                       int(match.group(1)))
        except ValueError:
            raise ValueError("date is not a real calendar day: %r" % value)
        return PRECISION_DAY, day.isoformat(), True
    match = re.fullmatch(r"([A-Za-z]+)\s+(\d{4})", v)
    if match and match.group(1).casefold() in MONTHS:
        return (PRECISION_MONTH,
                "%04d-%02d" % (int(match.group(2)), MONTHS[match.group(1).casefold()]),
                False)
    match = re.fullmatch(r"(\d{4})", v)
    if match and 1900 <= int(match.group(1)) <= 2100:
        return PRECISION_YEAR, "%04d" % int(match.group(1)), False
    raise ValueError("date value is not an exact day, a month and year, or a year: %r"
                     % value)
