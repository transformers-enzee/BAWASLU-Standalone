"""Developer 1 startup diagnostics; no shared runtime or DB mutation."""
import faulthandler
import os
import time

def start_approved_account_worker():
    """Explicit Dev1-only recurring account worker; no migration or seed path."""
    from .watchlist_auto import approved_worker_configured,run_due_cycle
    if not approved_worker_configured():return False
    import logging,threading
    def cycle():
        while approved_worker_configured():
            try:run_due_cycle(approved_only=True)
            except Exception:logging.getLogger(__name__).exception('Approved account worker cycle failed')
            time.sleep(60)
    threading.Thread(target=cycle,name='dev1-approved-account-worker',daemon=True).start()
    return True

def register_approved_account_worker(app):
    # Match the existing ASGI startup registration used in app.main.
    # FastAPI no longer exposes app.add_event_handler in this runtime.
    app.on_event('startup')(start_approved_account_worker)

def main():
    started=time.monotonic()
    def mark(message):
        print(f"[dev1-startup] {time.monotonic()-started:.2f}s {message}",flush=True)
    mark("Python entrypoint reached")
    os.environ.setdefault("PGCONNECT_TIMEOUT","10")
    # Only the personal Dev1 entrypoint enables the optional QA budget controls.
    os.environ.setdefault("BAWASLU_DEV1_QA_CREDIT_OPTIONS","1")
    db_url=os.getenv("DATABASE_URL","")
    mark("Database dialect: "+("PostgreSQL" if db_url.startswith("postgresql") else "SQLite" if db_url.startswith("sqlite") or not db_url else "other"))
    if os.getenv("BAWASLU_STARTUP_READ_ONLY","1").strip().lower() not in ("1","true","yes"):
        raise SystemExit("Developer image requires read-only startup; initialize isolated DB separately")
    if os.getenv("BAWASLU_GATE1_QA_BOOTSTRAP","").strip().upper()=="YES":
        raise SystemExit("Developer image does not permit startup bootstrap")
    os.environ["BAWASLU_STARTUP_READ_ONLY"]="1"
    port=int(os.getenv("PORT","8000"))
    if not 1<=port<=65535:
        raise SystemExit("Invalid PORT")
    faulthandler.enable()
    faulthandler.dump_traceback_later(30,repeat=True)
    try:
        mark("Importing uvicorn")
        import uvicorn
        mark("Importing BAWASLU ASGI application")
        from .main import app
        register_approved_account_worker(app)
        mark("ASGI import complete; starting Uvicorn")
    finally:
        faulthandler.cancel_dump_traceback_later()
    # Keep the existing full ASGI application; health must come from its real route.
    # A slow import is diagnosed, not hidden behind an artificial healthy proxy.
    # Local diagnostics only. These do not manufacture a health response or
    # establish database readiness; the actual ASGI route must respond.
    import http.client
    import threading
    def probe():
        for delay in (5,15,30,60):
            time.sleep(delay)
            conn=http.client.HTTPConnection("127.0.0.1",port,timeout=3)
            try:
                conn.request("GET","/api/health")
                response=conn.getresponse()
                response.read()
                mark(f"Local HTTP health probe: {response.status}")
            except Exception as exc:
                mark(f"Local HTTP health probe failed: {type(exc).__name__}")
            finally:
                conn.close()
    threading.Thread(target=probe,name="dev1-local-health-diagnostic",daemon=True).start()
    uvicorn.run(app,host="0.0.0.0",port=port,workers=1)

if __name__=="__main__":
    main()
