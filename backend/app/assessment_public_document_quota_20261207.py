"""Bounded configuration for fixed fictional benchmark request accounting only.

Unset settings preserve the previous limits. Invalid settings fail closed.
Changing ceilings never clears receipts or permits duplicate request digests.
No effect on actual captured documents, provider limits or production workers.
"""
import os
import re

PAIR_DAILY="BAWASLU_DEV1_SYNTHETIC_PAIR_DAILY_LIMIT"
PAIR_TOTAL="BAWASLU_DEV1_SYNTHETIC_PAIR_TOTAL_LIMIT"
PHASE2_TOTAL="BAWASLU_DEV1_SYNTHETIC_PHASE2_TOTAL_LIMIT"

def _limit(key,default,maximum):
    raw=os.getenv(key)
    if raw is None:return default
    if not re.fullmatch(r"[0-9]{1,2}",raw):return None
    n=int(raw)
    return n if n<=maximum else None

def pair_limits():
    daily=_limit(PAIR_DAILY,1,10)
    total=_limit(PAIR_TOTAL,2,50)
    valid=daily is not None and total is not None
    return {"valid":valid,"daily":daily if valid else 0,"total":total if valid else 0}

def phase2_limits():
    total=_limit(PHASE2_TOTAL,1,50)
    return {"valid":total is not None,"total":0 if total is None else total}
