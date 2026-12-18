"""Small, scoped, bounded Candidate Intelligence metrics cache.

Avoids repeated full saved-post scans when officers reopen the dashboard.
Every caller is authorized against the current DB before reaching this cache.
Failures are never cached. Concurrent identical reads collapse into one scan.
No evidence is persisted to browser storage or shared across principals.
"""
import copy
import hashlib
import json
import threading
import time
from collections import OrderedDict

TTL_SECONDS=120
MAX_ENTRIES=64
_lock=threading.RLock()
_items=OrderedDict()
_inflight={}
_generation=0

def invalidate():
    global _generation
    with _lock:
        _generation+=1
        _items.clear()
        for generation,event in _inflight.values():
            event.set()
        _inflight.clear()

def read(principal, query, loader, force=False):
    if force:
        invalidate()
    identity=json.dumps([principal,query],sort_keys=True,default=str,ensure_ascii=True)
    key=hashlib.sha256(identity.encode('utf-8')).hexdigest()
    while True:
        now=time.monotonic()
        with _lock:
            saved=_items.get(key)
            if saved and saved[0]>now and saved[2]==_generation:
                _items.move_to_end(key)
                return copy.deepcopy(saved[1])
            if saved:_items.pop(key,None)
            generation=_generation
            pending=_inflight.get(key)
            leader=pending is None or pending[0]!=generation
            if leader:
                event=threading.Event()
                _inflight[key]=(generation,event)
            else:
                event=pending[1]
        if not leader:
            if not event.wait(timeout=60):
                raise TimeoutError('Candidate metrics read is busy; retry')
            continue
        try:
            value=loader()
            with _lock:
                if generation==_generation:
                    _items[key]=(time.monotonic()+TTL_SECONDS,copy.deepcopy(value),generation)
                    _items.move_to_end(key)
                    while len(_items)>MAX_ENTRIES:
                        _items.popitem(last=False)
            return value
        finally:
            with _lock:
                if _inflight.get(key)==(generation,event):
                    _inflight.pop(key,None)
                    event.set()

def statistics():
    with _lock:return {'entries':len(_items),'ttl_seconds':TTL_SECONDS}
