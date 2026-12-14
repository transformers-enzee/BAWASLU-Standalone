"""Bounded per-process cache for the bundled INACTIVE registry review snapshot.

Not an authorization layer, active registry selector or assessment-result cache.
Only exact bundled, non-personal draft bytes may enter this cache. A caller must
authorize any officer-facing read before calling it. No shared database mutation.
"""
import json
import threading
import time
from .assessment_registry_snapshot_20261207 import (
    SNAPSHOT_VERSION, STATUS, build_review_snapshot, canonical_json, digest_text,
    read_review_snapshot,
)

class DraftRegistryCache:
    """One pinned immutable snapshot, with TTL and explicit local invalidation.

    The loader runs under the lock to coalesce concurrent cold loads. Its caller
    must use a bounded database connection/query timeout. No stale-on-error,
    negative caching, or arbitrary database records. Per-process metrics are
    payload-byte estimates, not Supabase billing measurements.
    """
    def __init__(self, *, ttl_seconds=300, clock=time.monotonic):
        if type(ttl_seconds) is not int or not 1 <= ttl_seconds <= 3600:
            raise ValueError("TTL must be 1–3600 seconds")
        self._clock=clock
        self._ttl=ttl_seconds
        self._lock=threading.RLock()
        self._expected=digest_text(canonical_json(build_review_snapshot()))
        self._payload=None
        self._expires=0.0
        self._hits=0
        self._loads=0
        self._errors=0
        self._estimated_avoided_bytes=0

    @property
    def identity(self):
        return (SNAPSHOT_VERSION,self._expected)

    def read(self, *, version, digest, loader):
        if (version,digest)!=self.identity:
            raise ValueError("Unrecognized pinned draft version or digest")
        with self._lock:
            if self._payload is not None and self._clock()<self._expires:
                self._hits+=1
                self._estimated_avoided_bytes+=len(self._payload)
                return json.loads(self._payload)
            self._payload=None
            self._expires=0.0
            self._loads+=1
            try:
                value=loader()
                if value is None:
                    raise LookupError("Pinned draft unavailable")
                if not isinstance(value,dict) or value.get("version")!=version or value.get("status")!=STATUS or value.get("active") is not False:
                    raise ValueError("Inactive draft snapshot required")
                serialized=canonical_json(value)
                if digest_text(serialized)!=digest:
                    raise ValueError("Pinned snapshot integrity failure")
                payload=serialized.encode("utf-8")
                if len(payload)>2*1024*1024:
                    raise ValueError("Snapshot exceeds cache limit")
                self._payload=payload
                self._expires=self._clock()+self._ttl
                return json.loads(payload)
            except Exception:
                self._errors+=1
                raise

    def invalidate(self):
        with self._lock:
            self._payload=None
            self._expires=0.0

    def statistics(self):
        with self._lock:
            return {"hits":self._hits,"loader_attempts":self._loads,"loader_errors":self._errors,
                    "estimated_payload_bytes_avoided":self._estimated_avoided_bytes,
                    "cached_payload_bytes":len(self._payload or b""),
                    "ttl_seconds":self._ttl,"scope":"PINNED_DRAFT_ONLY"}

def read_pinned_review(cache, *, connection, table, version, digest):
    """Reuse a caller-authorized, explicitly provisioned draft DB snapshot."""
    return cache.read(version=version,digest=digest,
        loader=lambda:read_review_snapshot(connection,table,version))

def read_bundled_review(cache):
    """Read the bundled review seed locally; no Supabase request is necessary."""
    version,digest=cache.identity
    return cache.read(version=version,digest=digest,loader=build_review_snapshot)
