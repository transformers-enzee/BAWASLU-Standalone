"""DANIA's statistical WWW request budget. Never applies to AI-5 or KD.

A fixed worker pool bounds concurrent slow public I/O; completed results are
returned without waiting for a stalled peer. Late results are not persisted.
"""
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
import logging
import time

LOG=logging.getLogger(__name__)
_DEADLINE=ContextVar('dania_statistical_research_deadline',default=None)
_POOL=ThreadPoolExecutor(max_workers=4,thread_name_prefix='dania-statistical-io')
_MODEL_POOL=ThreadPoolExecutor(max_workers=2,thread_name_prefix='dania-statistical-model')
RESEARCH_SECONDS=42
REQUEST_SECONDS=85


def active():return _DEADLINE.get() is not None


def remaining(default=120):
    end=_DEADLINE.get()
    return default if end is None else max(0,min(default,end-time.monotonic()))


def request_remaining(cfg,default=120):
    end=cfg.get('_statistical_deadline')
    return default if end is None else max(0,min(default,end-time.monotonic()))


@contextmanager
def limit(seconds):
    current=_DEADLINE.get();end=time.monotonic()+max(0,seconds)
    token=_DEADLINE.set(min(current,end) if current is not None else end)
    try:yield
    finally:_DEADLINE.reset(token)


def ordered(items,fn,fallback,seconds,stage,*,pool=None):
    """Bound a statistical parallel phase, retaining every completed result."""
    items=list(items)
    if not items:return []
    if not active():
        with ThreadPoolExecutor(max_workers=4) as pool:return list(pool.map(fn,items))
    duration=remaining(seconds)
    if duration<0.1:return [fallback(x) for x in items]
    with limit(duration):
        futures=[]
        for item in items:
            ctx=copy_context()
            def invoke(x=item):
                # Cancelled/queued work must not start a new HTTP request after
                # the phase expires, even under simultaneous officer queries.
                if remaining()<0.1:return fallback(x)
                return fn(x)
            futures.append((pool or _POOL).submit(ctx.run,invoke))
        done,_=wait(futures,timeout=remaining())
        results=[]
        for item,future in zip(items,futures):
            if future in done:
                try:results.append(future.result());continue
                except Exception as exc:LOG.warning('DANIA statistical %s worker failed: %s',stage,type(exc).__name__)
            else:future.cancel()
            results.append(fallback(item))
        if len(done)<len(futures):LOG.info('DANIA statistical %s budget exhausted (%d/%d completed)',stage,len(done),len(futures))
        return results


def model_call(cfg,fn,args,default):
    """Reserve delivery time; stalled WWW synthesis is isolated from reading."""
    if not cfg.get('_statistical_deadline'):return fn(*args)
    available=max(0,request_remaining(cfg)-5)
    if available<0.2:return default
    with limit(available):
        return ordered([args],lambda a:fn(*a),lambda _:default,available,'synthesis',pool=_MODEL_POOL)[0]
