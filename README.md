# 🎵 Music forTune

Fortune-wheel randomiser for song selection. Spin the wheel, win a track, hear it play.

## Requirements

| Tool | Notes |
|------|-------|
| **Python 3.12+** | |
| **uv** | package manager |
| **FFmpeg** | Needed for YouTube audio conversion to MP3. Download from <https://ffmpeg.org/download.html> and add to `PATH`. Without FFmpeg the app still runs — audio may not play for YouTube links. |

## Quick start

```powershell
# 1. Install dependencies and create virtual env
uv sync

# 2. Run the app
uv run music-fortune
```

Or without installing as a script:

```powershell
uv run python -m music_fortune.main
```

## Usage

1. **Add songs** — type a song name in the left field and an optional YouTube URL (or any direct audio URL) in the right field, then click **＋ Добавить** or press Enter.
2. **Adjust weights** — each row has a *Вес* (weight) spinner (1–100). Higher weight = higher probability of being selected.
3. **Set output count** — change *Количество выходных песен* to spin the wheel multiple times per session (winners are removed from the pool on each spin).
4. Press **▶ СТАРТ** — the wheel spins for 7 seconds, stops at the winner, then after 1 second reveals the name and starts playing the audio.

## Supported audio sources

- **YouTube** URLs (`youtube.com/watch?v=…`, `youtu.be/…`) — requires FFmpeg in `PATH`.
- **Direct audio URLs** pointing to `.mp3`, `.ogg`, `.wav`, `.flac` files.

## Project structure

```
fortune/
├── pyproject.toml
├── README.md
└── music_fortune/
    ├── __init__.py
    ├── main.py        # MainWindow, UI, entry point
    ├── wheel.py       # WheelWidget (custom QPainter animation)
    ├── player.py      # AudioPlayer (yt-dlp + pygame)
    └── models.py      # Song dataclass
```
