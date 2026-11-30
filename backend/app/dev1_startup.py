"""Developer 1 startup diagnostics; no shared runtime or DB mutation."""
import faulthandler
import os
import time

def main():
    started=time.monotonic()
    def mark(message):
        print(f"[dev1-startup] {time.monotonic()-started:.2f}s {message}",flush=True)
    mark("Python entrypoint reached")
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
        mark("ASGI import complete; starting Uvicorn")
    finally:
        faulthandler.cancel_dump_traceback_later()
    # Keep the existing full ASGI application; health must come from its real route.
    # A slow import is diagnosed, not hidden behind an artificial healthy proxy.
    uvicorn.run(app,host="0.0.0.0",port=port,workers=1)

if __name__=="__main__":
    main()
