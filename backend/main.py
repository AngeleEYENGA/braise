"""
Braise — backend
-----------------
This server NEVER sees a decryption key and NEVER sees plaintext.
Every file arrives already encrypted (AES-256-GCM) in the browser.
The server only stores:
  - an opaque encrypted blob
  - the IV used to encrypt it
  - an expiry timestamp
  - a view counter / max_views limit

The decryption key lives only in the URL fragment (the part after #),
which browsers never send to the server. Whoever holds the full link
holds the key; the server holds nothing useful on its own.
"""

import os
import sqlite3
import time
import contextlib
import secrets as pysecrets
from pathlib import Path

from fastapi import FastAPI, UploadFile, Form, File, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
BLOB_DIR = DATA_DIR / "blobs"
DB_PATH = DATA_DIR / "braise.db"
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "500"))
CLEANUP_INTERVAL_SEC = int(os.environ.get("CLEANUP_INTERVAL_SEC", "600"))
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

BLOB_DIR.mkdir(parents=True, exist_ok=True)


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS secrets (
            id TEXT PRIMARY KEY,
            iv TEXT NOT NULL,
            blob_path TEXT NOT NULL,
            expire_at INTEGER NOT NULL,
            max_views INTEGER NOT NULL,
            views INTEGER NOT NULL DEFAULT 0,
            created_at INTEGER NOT NULL
        )
        """
    )
    return conn


app = FastAPI(title="Braise")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _delete_row(conn: sqlite3.Connection, row_id: str, blob_path: str) -> None:
    with contextlib.suppress(FileNotFoundError):
        Path(blob_path).unlink()
    conn.execute("DELETE FROM secrets WHERE id = ?", (row_id,))
    conn.commit()


def _cleanup_expired() -> None:
    conn = get_db()
    now = int(time.time())
    rows = conn.execute(
        "SELECT id, blob_path FROM secrets WHERE expire_at < ?", (now,)
    ).fetchall()
    for row_id, blob_path in rows:
        _delete_row(conn, row_id, blob_path)
    conn.close()


async def _cleanup_loop() -> None:
    import asyncio

    while True:
        try:
            _cleanup_expired()
        except Exception:
            pass
        await asyncio.sleep(CLEANUP_INTERVAL_SEC)


@app.on_event("startup")
async def startup() -> None:
    import asyncio

    get_db().close()
    asyncio.create_task(_cleanup_loop())


@app.post("/api/upload")
async def upload(
    file: UploadFile = File(...),
    iv: str = Form(...),
    ttl: int = Form(...),
    max_views: int = Form(1),
):
    contents = await file.read()
    size_mb = len(contents) / (1024 * 1024)
    if size_mb > MAX_UPLOAD_MB:
        raise HTTPException(413, f"File too large (max {MAX_UPLOAD_MB} MB)")
    if not (1 <= max_views <= 50):
        raise HTTPException(400, "max_views must be between 1 and 50")
    if not (60 <= ttl <= 60 * 60 * 24 * 30):
        raise HTTPException(400, "ttl must be between 1 minute and 30 days")

    secret_id = pysecrets.token_urlsafe(16)
    blob_path = BLOB_DIR / f"{secret_id}.bin"
    blob_path.write_bytes(contents)

    conn = get_db()
    conn.execute(
        "INSERT INTO secrets (id, iv, blob_path, expire_at, max_views, views, created_at) "
        "VALUES (?,?,?,?,?,0,?)",
        (secret_id, iv, str(blob_path), int(time.time()) + ttl, max_views, int(time.time())),
    )
    conn.commit()
    conn.close()
    return {"id": secret_id}


@app.get("/api/meta/{secret_id}")
async def meta(secret_id: str):
    """Check whether a link is still alive, WITHOUT consuming a view.
    Kept separate from /api/secret so link-preview bots (email, Slack, etc.)
    can't accidentally burn a one-time link just by fetching it."""
    conn = get_db()
    row = conn.execute(
        "SELECT expire_at, max_views, views FROM secrets WHERE id = ?", (secret_id,)
    ).fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "Not found or already consumed")
    expire_at, max_views, views = row
    if expire_at < time.time():
        blob_path = BLOB_DIR / f"{secret_id}.bin"
        _delete_row(conn, secret_id, str(blob_path))
        conn.close()
        raise HTTPException(404, "Expired")
    conn.close()
    return {
        "exists": True,
        "views_left": max_views - views,
        "expires_in": max(0, expire_at - int(time.time())),
    }


@app.get("/api/secret/{secret_id}")
async def get_secret(secret_id: str):
    """Consumes one view. Returns the opaque ciphertext with the IV in a header."""
    conn = get_db()
    row = conn.execute(
        "SELECT iv, blob_path, expire_at, max_views, views FROM secrets WHERE id = ?",
        (secret_id,),
    ).fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "Not found or already consumed")
    iv, blob_path, expire_at, max_views, views = row
    if expire_at < time.time():
        _delete_row(conn, secret_id, blob_path)
        conn.close()
        raise HTTPException(404, "Expired")

    data = Path(blob_path).read_bytes()
    views += 1
    if views >= max_views:
        _delete_row(conn, secret_id, blob_path)
    else:
        conn.execute("UPDATE secrets SET views = ? WHERE id = ?", (views, secret_id))
        conn.commit()
    conn.close()

    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={"X-IV": iv, "X-Views-Left": str(max(0, max_views - views))},
    )


# --- Frontend (static single-page app) ---
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
async def index():
    return FileResponse(str(FRONTEND_DIR / "index.html"))


@app.get("/s/{secret_id}")
async def view_secret_page(secret_id: str):
    return FileResponse(str(FRONTEND_DIR / "index.html"))
