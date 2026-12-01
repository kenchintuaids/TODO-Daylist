"""The small server Daybook's Notes page talks to. It only listens on this computer (127.0.0.1).

    python server.py

Endpoints
    GET  /health    which model is loaded, how many training examples are saved
    POST /pointers  {"notes": "..."}                      -> {"pointers": [...], "mode": "..."}
    POST /pairs     {"notes": "...", "pointers": [...]}   -> saves one training example
    POST /reload    load the newest trained model without restarting
"""
import hashlib
import inspect
import json
import os
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.middleware.cors import CORSMiddleware

from engine import Pointerizer

HERE = Path(__file__).resolve().parent
PAIRS_FILE = Path(os.environ.get("NOTES_PAIRS_FILE", HERE / "data" / "pairs.jsonl"))
PORT = int(os.environ.get("NOTES_PORT", "8765"))
# Only these websites may talk to the server. Add yours with NOTES_ALLOWED_ORIGINS="https://a.app,https://b.app"
ALLOWED_ORIGINS = [o.strip() for o in os.environ.get(
    "NOTES_ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,https://todo-daylist.vercel.app",
).split(",") if o.strip()]
ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
READY_TO_TRAIN = 30

app = FastAPI(title="Daybook notes model", docs_url=None, redoc_url=None)
engine = Pointerizer()
engine_lock = threading.Lock()   # one generation at a time
file_lock = threading.Lock()

cors = dict(allow_origins=ALLOWED_ORIGINS, allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["content-type"], max_age=600)
# Chrome asks "may this public website reach a server on localhost?" before the real request.
# Newer Starlette answers that itself when allow_private_network is on; older versions are covered by guard() below.
if "allow_private_network" in inspect.signature(CORSMiddleware.__init__).parameters:
    cors["allow_private_network"] = True
app.add_middleware(CORSMiddleware, **cors)


@app.middleware("http")
async def guard(request: Request, call_next):
    """Outermost layer: refuse unknown websites and odd Host headers."""
    if request.headers.get("host", "") not in ALLOWED_HOSTS:   # blocks DNS-rebinding tricks
        return JSONResponse({"detail": "Bad host."}, status_code=400)
    origin = request.headers.get("origin")
    if origin is not None and origin not in ALLOWED_ORIGINS:
        return JSONResponse({"detail": "This website is not allowed to use the notes model."}, status_code=403)
    response = await call_next(request)
    if origin is not None and request.headers.get("access-control-request-private-network"):
        response.headers["Access-Control-Allow-Private-Network"] = "true"
    return response


class NotesIn(BaseModel):
    notes: str = Field(min_length=1, max_length=20000)


class PairIn(BaseModel):
    notes: str = Field(min_length=20, max_length=20000)
    pointers: list[str] = Field(min_length=1, max_length=40)


def _read_pairs():
    if not PAIRS_FILE.exists():
        return []
    rows = []
    for line in PAIRS_FILE.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    return rows


def _key(notes):
    return hashlib.sha1(" ".join(notes.split()).lower().encode("utf-8")).hexdigest()


@app.get("/health")
def health():
    count = len(_read_pairs())
    return {"ok": True, **engine.info(), "pairs": count, "ready_to_train": count >= READY_TO_TRAIN, "train_at": READY_TO_TRAIN}


@app.post("/pointers")
def make_pointers(body: NotesIn):
    with engine_lock:
        points = engine.pointers(body.notes)
    return {"pointers": points, "mode": engine.mode}


@app.post("/pairs")
def save_pair(body: PairIn):
    pointers = [" ".join(p.split())[:400] for p in body.pointers if p.strip()]
    if not pointers:
        raise HTTPException(422, "No pointers to save.")
    row = {"notes": body.notes.strip(), "pointers": pointers, "saved": time.strftime("%Y-%m-%d %H:%M:%S")}
    with file_lock:
        rows = [r for r in _read_pairs() if _key(r.get("notes", "")) != _key(row["notes"])]  # same minutes saved again = replace
        rows.append(row)
        PAIRS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = PAIRS_FILE.with_suffix(".tmp")
        tmp.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        tmp.replace(PAIRS_FILE)
    return {"pairs": len(rows), "ready_to_train": len(rows) >= READY_TO_TRAIN}


@app.post("/reload")
def reload_model():
    with engine_lock:
        engine.load()
    return engine.info()


if __name__ == "__main__":
    import uvicorn
    print(f"Notes model: mode '{engine.mode}' on {engine.device}" + (f"\n  {engine.error}" if engine.error else ""))
    print(f"Listening on http://127.0.0.1:{PORT}  (this computer only). Allowed sites: {', '.join(ALLOWED_ORIGINS)}")
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
