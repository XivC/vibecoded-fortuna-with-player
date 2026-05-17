"""FastAPI web server for Music forTune."""
from __future__ import annotations

import asyncio
import hashlib
import os
import urllib.request
import uuid
from pathlib import Path
from typing import Any

import anyio
import uvicorn
import yt_dlp
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"
PROJECT_ROOT = BASE_DIR.parent.resolve()

# Каталог для скачанных аудиофайлов (кэш). Переопределяется через MUSIC_FORTUNE_DATA_DIR.
_data_env = (os.environ.get("MUSIC_FORTUNE_DATA_DIR") or "").strip()
_CACHE_DIR = (
    Path(_data_env).expanduser().resolve()
    if _data_env
    else (PROJECT_ROOT / "data")
)
_CACHE_DIR.mkdir(parents=True, exist_ok=True)

# Runtime maps (rebuilt on startup by scanning disk)
_url_to_path: dict[str, str] = {}          # url  → local file path
_cache_jobs:  dict[str, dict[str, Any]] = {}  # job_id → progress dict
_download_locks: dict[str, asyncio.Lock] = {}  # md5 key → one download at a time

_EXT_MIME = {
    "m4a":  "audio/mp4",
    "mp4":  "audio/mp4",
    "webm": "audio/webm",
    "mp3":  "audio/mpeg",
    "opus": "audio/ogg",
}

app = FastAPI(title="Music forTune")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ── helpers ────────────────────────────────────────────────────────────────


def _url_key(url: str) -> str:
    return hashlib.md5(url.encode()).hexdigest()


def _lock_for_key(key: str) -> asyncio.Lock:
    """Exactly one concurrent download per cache key (same URL hash)."""
    lock = _download_locks.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _download_locks[key] = lock
    return lock


def _is_ready_audio_file(path: Path) -> bool:
    """Reject incomplete yt-dlp temp files (*.part) so nothing locks them during rename."""
    if not path.is_file():
        return False
    if path.stat().st_size <= 0:
        return False
    suf = path.suffix.lower()
    name = path.name.lower()
    if suf == ".part" or name.endswith(".part"):
        return False
    return True


def _find_cached(url: str) -> str | None:
    """Return local path if this URL has a finished download on disk."""
    if url in _url_to_path:
        p = Path(_url_to_path[url])
        if _is_ready_audio_file(p):
            return str(p.resolve())
        del _url_to_path[url]

    key = _url_key(url)

    # Prefer known extensions (avoids matching "hash.m4a.part" from hash.*)
    for ext in _EXT_MIME:
        candidate = _CACHE_DIR / f"{key}.{ext}"
        if _is_ready_audio_file(candidate):
            resolved = str(candidate.resolve())
            _url_to_path[url] = resolved
            return resolved

    for candidate in _CACHE_DIR.glob(f"{key}.*"):
        if not _is_ready_audio_file(candidate):
            continue
        resolved = str(candidate.resolve())
        _url_to_path[url] = resolved
        return resolved

    return None


async def _download_one(url: str, job_id: str, idx: int) -> None:
    """Download `url` to cache dir and update job progress."""
    job = _cache_jobs[job_id]
    job["items"][idx]["status"] = "downloading"

    key = _url_key(url)
    lock = _lock_for_key(key)

    async with lock:
        cached = _find_cached(url)
        if cached:
            _url_to_path[url] = cached
            job["items"][idx]["status"] = "done"
            job["done"] += 1
            return

        out_tpl = str(_CACHE_DIR / f"{key}.%(ext)s")

        def _dl() -> str:
            opts: dict = {
                "format": "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio",
                "outtmpl": out_tpl,
                "quiet": True,
                "no_warnings": True,
                "overwrites": True,
            }
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
                ext: str = info.get("ext", "webm")
            return str(_CACHE_DIR / f"{key}.{ext}")

        try:
            path = await anyio.to_thread.run_sync(_dl)
            p = Path(path)
            if not _is_ready_audio_file(p):
                raise RuntimeError(f"Download finished but file missing or incomplete: {path}")
            _url_to_path[url] = str(p.resolve())
            job["items"][idx]["status"] = "done"
        except Exception as exc:  # noqa: BLE001
            job["items"][idx]["status"] = "error"
            job["items"][idx]["error"] = str(exc)[:160]
            job["errors"] += 1

    job["done"] += 1


# ── pages ──────────────────────────────────────────────────────────────────


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


# ── cache endpoints ────────────────────────────────────────────────────────


@app.post("/api/cache/start")
async def cache_start(request: Request) -> dict:
    """Start background downloads for a list of URLs.  Returns a job_id."""
    body = await request.json()
    urls: list[str] = [u.strip() for u in body.get("urls", []) if u.strip()]

    if not urls:
        return {"error": "no urls"}

    job_id = str(uuid.uuid4())
    _cache_jobs[job_id] = {
        "total":  len(urls),
        "done":   0,
        "errors": 0,
        "items":  [{"url": u, "status": "pending", "error": ""} for u in urls],
    }

    async def _run_all() -> None:
        sem = asyncio.Semaphore(3)   # max 3 concurrent downloads

        async def _bounded(url: str, idx: int) -> None:
            async with sem:
                await _download_one(url, job_id, idx)

        await asyncio.gather(*[_bounded(u, i) for i, u in enumerate(urls)])

    asyncio.create_task(_run_all())
    return {"job_id": job_id}


@app.get("/api/cache/status")
async def cache_status(job_id: str) -> dict:
    """Poll download progress for a job started with /api/cache/start."""
    job = _cache_jobs.get(job_id)
    if not job:
        return {"error": "not found"}
    return {
        "total":  job["total"],
        "done":   job["done"],
        "errors": job["errors"],
        "items": [
            {"url": it["url"], "status": it["status"], "error": it.get("error", "")}
            for it in job["items"]
        ],
    }


# ── audio proxy / serve ────────────────────────────────────────────────────


@app.get("/api/audio", response_model=None)
async def audio_proxy(url: str) -> FileResponse | StreamingResponse | JSONResponse:
    """Serve audio for `url`.

    If the URL was pre-downloaded via /api/cache/start, the local file is
    served directly (fast, supports range requests / seeking).
    Otherwise the stream is extracted on-the-fly with yt-dlp and proxied.
    """
    # ── fast path: serve cached file ──────────────────────────────────────
    cached = _find_cached(url)
    if cached:
        ext = Path(cached).suffix.lstrip(".")
        return FileResponse(
            cached,
            media_type=_EXT_MIME.get(ext, "audio/webm"),
        )

    # ── slow path: extract stream URL and proxy ────────────────────────────
    def _extract() -> tuple[str, str, dict]:
        opts: dict = {
            "format": "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio",
            "quiet": True,
            "no_warnings": True,
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
        return info["url"], info.get("ext", "webm"), info.get("http_headers", {})

    try:
        stream_url, ext, yt_headers = await anyio.to_thread.run_sync(_extract)
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"error": str(exc)}, status_code=422)

    def _stream():
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
            ),
        }
        headers.update(yt_headers)
        req = urllib.request.Request(stream_url, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as resp:
            while chunk := resp.read(65_536):
                yield chunk

    return StreamingResponse(_stream(), media_type=_EXT_MIME.get(ext, "audio/webm"))


# ── entry point ────────────────────────────────────────────────────────────


def main() -> None:
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("\nMusic forTune  ->  http://127.0.0.1:8000\n")
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")


if __name__ == "__main__":
    main()
