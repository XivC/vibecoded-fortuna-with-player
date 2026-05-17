"""Audio player with YouTube support via yt-dlp + pygame."""
from __future__ import annotations

import os
import tempfile
import threading
from typing import Callable

import pygame
import yt_dlp

_TMP_PREFIX = os.path.join(tempfile.gettempdir(), "music_fortune_audio")


class AudioPlayer:
    """Thread-safe audio player.

    Workflow:
    1. Call ``preload(url)`` early (e.g., when the wheel starts spinning) to
       begin downloading in the background.
    2. Call ``play(url)`` when you want the audio to start.  If the download
       is still in progress, playback begins automatically once it finishes.
    """

    def __init__(self, on_error: Callable[[str], None] | None = None) -> None:
        pygame.mixer.pre_init(frequency=44100, size=-16, channels=2, buffer=4096)
        pygame.mixer.init()

        self._on_error = on_error or (lambda msg: print(f"[AudioPlayer] {msg}"))
        self._lock = threading.Lock()
        self._ready_path: str | None = None
        self._is_downloading = False
        self._play_when_ready = False
        self._current_url: str | None = None

    # ------------------------------------------------------------------ public

    def preload(self, url: str) -> None:
        """Start downloading ``url`` in the background without playing yet."""
        if not url:
            return
        with self._lock:
            self._ready_path = None
            self._is_downloading = True
            self._play_when_ready = False
            self._current_url = url
        threading.Thread(
            target=self._download_worker, args=(url, False), daemon=True
        ).start()

    def play(self, url: str) -> None:
        """Play ``url``.  Uses already-downloaded data if preload() was called."""
        if not url:
            return

        with self._lock:
            same_url = url == self._current_url
            if same_url and self._ready_path:
                # Download already finished → play immediately
                path = self._ready_path
            elif same_url and self._is_downloading:
                # Download in progress → play when ready
                self._play_when_ready = True
                return
            else:
                # New URL or no preload → start fresh
                self._ready_path = None
                self._is_downloading = True
                self._play_when_ready = True
                self._current_url = url
                threading.Thread(
                    target=self._download_worker, args=(url, True), daemon=True
                ).start()
                return

        self._play_file(path)

    def stop(self) -> None:
        pygame.mixer.music.stop()

    def cleanup(self) -> None:
        try:
            pygame.mixer.quit()
        except Exception:
            pass

    # ----------------------------------------------------------------- workers

    def _download_worker(self, url: str, play_after: bool) -> None:
        path = self._fetch_audio(url)
        with self._lock:
            self._ready_path = path
            self._is_downloading = False
            should_play = play_after or self._play_when_ready
            self._play_when_ready = False

        if should_play and path:
            self._play_file(path)

    def _fetch_audio(self, url: str) -> str | None:
        """Download audio to a temp mp3 file.  Returns filepath or None."""
        out_tpl = _TMP_PREFIX + ".%(ext)s"

        # First attempt: use FFmpeg postprocessor to convert to mp3
        opts_ffmpeg: dict = {
            "format": "bestaudio/best",
            "outtmpl": out_tpl,
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "128",
            }],
            "quiet": True,
            "no_warnings": True,
            "overwrites": True,
        }
        try:
            with yt_dlp.YoutubeDL(opts_ffmpeg) as ydl:
                ydl.download([url])
            path = _TMP_PREFIX + ".mp3"
            if os.path.exists(path):
                return path
        except Exception:
            pass  # ffmpeg not available — fall back below

        # Second attempt: best native format (no ffmpeg conversion)
        opts_native: dict = {
            "format": "bestaudio[ext=mp3]/bestaudio[ext=m4a]/bestaudio",
            "outtmpl": out_tpl,
            "quiet": True,
            "no_warnings": True,
            "overwrites": True,
        }
        try:
            with yt_dlp.YoutubeDL(opts_native) as ydl:
                info = ydl.extract_info(url, download=True)
            ext = (info or {}).get("ext", "mp3")
            path = _TMP_PREFIX + f".{ext}"
            if os.path.exists(path):
                return path
        except Exception as exc:
            self._on_error(f"Не удалось загрузить аудио: {exc}")

        return None

    def _play_file(self, filepath: str) -> None:
        try:
            pygame.mixer.music.stop()
            pygame.mixer.music.load(filepath)
            pygame.mixer.music.play()
        except Exception as exc:
            self._on_error(f"Ошибка воспроизведения: {exc}")
