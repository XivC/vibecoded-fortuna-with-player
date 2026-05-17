"""Music forTune — main window and application entry point."""
from __future__ import annotations

import html
import sys
from typing import cast

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer, QUrl
from PyQt6.QtGui import QColor, QFont, QIcon, QPalette, QDesktopServices
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QGraphicsOpacityEffect,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .models import Song
from .player import AudioPlayer
from .wheel import WheelWidget


def _is_youtube_url(url: str) -> bool:
    if not url:
        return False
    u = url.lower()
    return "youtube.com" in u or "youtu.be" in u


def _result_line_rich_html(display: str, url: str) -> str:
    """Строка результата: ссылка при http(s), иначе экранированный текст."""
    safe = html.escape(display)
    u = (url or "").strip()
    if not u:
        return safe
    low = u.lower()
    if not (low.startswith("http://") or low.startswith("https://")):
        return safe
    href = html.escape(u, quote=True)
    return (
        f'<a style="color:#FFD700;text-decoration:none;" href="{href}">{safe}</a>'
    )


def _batch_results_rich_html(songs: list[Song]) -> str:
    parts: list[str] = []
    for i, s in enumerate(songs):
        display = s.name if len(songs) == 1 else f"{i + 1}. {s.name}"
        parts.append(_result_line_rich_html(display, s.url))
    return "<br>".join(parts)


# ---------------------------------------------------------------------------
# Stylesheet
# ---------------------------------------------------------------------------

STYLE = """
QMainWindow, QWidget {
    background-color: #0f0f1a;
    color: #e0e0ff;
    font-family: 'Segoe UI', sans-serif;
    font-size: 13px;
}

QGroupBox {
    border: 1px solid #2d2d5e;
    border-radius: 8px;
    margin-top: 12px;
    padding: 10px 8px 8px 8px;
    font-size: 12px;
    color: #8888bb;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    top: -1px;
    padding: 0 6px;
    color: #8888bb;
}

QLineEdit {
    background-color: #1a1a2e;
    border: 1px solid #2d2d5e;
    border-radius: 6px;
    padding: 6px 10px;
    color: #e0e0ff;
    selection-background-color: #3d3d8f;
}
QLineEdit:focus {
    border: 1px solid #5555cc;
}

QSpinBox {
    background-color: #1a1a2e;
    border: 1px solid #2d2d5e;
    border-radius: 6px;
    padding: 4px 8px;
    color: #e0e0ff;
    min-width: 60px;
}
QSpinBox::up-button, QSpinBox::down-button {
    width: 18px;
    border: none;
    background: #2d2d5e;
    border-radius: 3px;
}
QSpinBox::up-arrow  { image: none; }
QSpinBox::down-arrow { image: none; }

QPushButton {
    background-color: #2d2d5e;
    border: 1px solid #3d3d8f;
    border-radius: 6px;
    padding: 6px 14px;
    color: #e0e0ff;
}
QPushButton:hover  { background-color: #3d3d8f; border-color: #5555cc; }
QPushButton:pressed { background-color: #1a1a4e; }
QPushButton:disabled { color: #444466; border-color: #222244; }

QPushButton#btn_add {
    background-color: #1a3a1a;
    border-color: #2a6a2a;
    color: #88ee88;
}
QPushButton#btn_add:hover { background-color: #2a4a2a; border-color: #44aa44; }

QPushButton#btn_start {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #6c3fd6, stop:1 #4a2aaa);
    border: none;
    border-radius: 10px;
    color: #ffffff;
    font-size: 18px;
    font-weight: bold;
    padding: 14px 0;
    min-height: 52px;
}
QPushButton#btn_start:hover  { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #8050ee, stop:1 #6040cc); }
QPushButton#btn_start:pressed { background: #3a1a88; }
QPushButton#btn_start:disabled { background: #222244; color: #444466; }

QPushButton#btn_delete {
    background-color: #3a1a1a;
    border-color: #6a2a2a;
    color: #ee8888;
    padding: 3px 8px;
    font-size: 11px;
    min-width: 28px;
    max-width: 28px;
}
QPushButton#btn_delete:hover { background-color: #4a2a2a; border-color: #aa4444; }

QScrollArea { border: none; background-color: transparent; }
QScrollBar:vertical {
    background: #1a1a2e;
    width: 8px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #3d3d8f;
    border-radius: 4px;
    min-height: 20px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }

QSplitter::handle { background: #2d2d5e; width: 2px; }
"""


# ---------------------------------------------------------------------------
# Song row widget
# ---------------------------------------------------------------------------

class SongRow(QWidget):
    """A row in the song list: name | url | playback | weight | delete."""

    def __init__(
        self,
        song: Song,
        index: int,
        on_delete: "Callable[[int], None]",
        on_weight_change: "Callable[[int, float], None]",
        on_playback_change: "Callable[[int, bool], None]",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.index = index

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(6)

        # Colour indicator
        dot = QLabel("●")
        from .wheel import SECTOR_COLORS
        color = SECTOR_COLORS[index % len(SECTOR_COLORS)]
        dot.setStyleSheet(f"color: {color}; font-size: 14px;")
        dot.setFixedWidth(16)
        layout.addWidget(dot)

        # Song name (truncated)
        lbl_name = QLabel(song.name)
        lbl_name.setToolTip(song.name)
        lbl_name.setMinimumWidth(60)
        lbl_name.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        lbl_name.setStyleSheet("color: #ccccff;")
        layout.addWidget(lbl_name, 2)

        # URL (truncated)
        lbl_url = QLabel(song.url or "—")
        lbl_url.setToolTip(song.url or "нет URL")
        lbl_url.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        lbl_url.setStyleSheet("color: #666699; font-size: 11px;")
        layout.addWidget(lbl_url, 2)

        self.combo_pb = QComboBox()
        self.combo_pb.addItems(["Скачивание", "YouTube"])
        self.combo_pb.setToolTip(
            "Скачивание: проигрывание через yt-dlp.\n"
            "YouTube: открыть в браузере (в веб-интерфейсе — встроенный плеер).",
        )
        self.combo_pb.setFixedWidth(118)
        self.combo_pb.blockSignals(True)
        self.combo_pb.setCurrentIndex(1 if song.use_embed else 0)
        self.combo_pb.blockSignals(False)
        self.combo_pb.currentIndexChanged.connect(
            lambda idx: on_playback_change(index, idx == 1)
        )
        layout.addWidget(self.combo_pb)

        # Weight spinbox
        lbl_w = QLabel("Вес:")
        lbl_w.setStyleSheet("color: #888899; font-size: 11px;")
        layout.addWidget(lbl_w)

        spin = QSpinBox()
        spin.setRange(1, 100)
        spin.setValue(int(song.weight))
        spin.setFixedWidth(62)
        spin.valueChanged.connect(lambda v: on_weight_change(index, float(v)))
        layout.addWidget(spin)

        # Delete button
        btn_del = QPushButton("✕")
        btn_del.setObjectName("btn_delete")
        btn_del.setFixedSize(28, 28)
        btn_del.clicked.connect(lambda: on_delete(index))
        layout.addWidget(btn_del)


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.songs: list[Song] = []
        self._spin_queue: list[Song] = []   # songs left to spin in current batch
        self._batch_results: list[Song] = []
        self._spin_count = 1
        self._spinning = False

        self.player = AudioPlayer(on_error=self._on_audio_error)
        self._setup_ui()
        self._refresh_song_list()

    # ------------------------------------------------------------------ setup

    def _setup_ui(self) -> None:
        self.setWindowTitle("Music forTune ♪")
        self.setMinimumSize(960, 620)
        self.setStyleSheet(STYLE)

        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # ── title bar ──────────────────────────────────────────────────────
        title_bar = QWidget()
        title_bar.setFixedHeight(52)
        title_bar.setStyleSheet(
            "background: qlineargradient(x1:0, y1:0, x2:1, y2:0,"
            " stop:0 #1a0a3a, stop:1 #0a1a3a);"
        )
        tb_layout = QHBoxLayout(title_bar)
        tb_layout.setContentsMargins(20, 0, 20, 0)

        lbl_title = QLabel("🎵  Music  <span style='color:#FFD700'>for</span>Tune")
        lbl_title.setStyleSheet(
            "color: #ffffff; font-size: 20px; font-weight: bold;"
        )
        tb_layout.addWidget(lbl_title)
        tb_layout.addStretch()
        root_layout.addWidget(title_bar)

        # ── main splitter ──────────────────────────────────────────────────
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(2)
        root_layout.addWidget(splitter, 1)

        # LEFT: wheel + result
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(12, 12, 6, 12)
        left_layout.setSpacing(8)

        self.wheel = WheelWidget()
        left_layout.addWidget(self.wheel, 1)

        # Result display
        self.result_frame = QFrame()
        self.result_frame.setStyleSheet(
            "background: #12122a; border-radius: 10px; border: 1px solid #2d2d5e;"
        )
        self.result_frame.setFixedHeight(80)
        rf_layout = QVBoxLayout(self.result_frame)
        rf_layout.setContentsMargins(12, 6, 12, 6)

        self.result_label = QLabel("")
        self.result_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.result_label.setWordWrap(True)
        self.result_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextBrowserInteraction,
        )
        self.result_label.setOpenExternalLinks(True)
        self.result_label.setTextFormat(Qt.TextFormat.RichText)
        self.result_label.setStyleSheet(
            "color: #FFD700; font-size: 22px; font-weight: bold;"
            " background: transparent; border: none;"
        )
        rf_layout.addWidget(self.result_label)

        # Opacity animation for result fade-in
        self._result_opacity = QGraphicsOpacityEffect(self.result_label)
        self._result_opacity.setOpacity(0)
        self.result_label.setGraphicsEffect(self._result_opacity)
        self._result_anim = QPropertyAnimation(self._result_opacity, b"opacity", self)
        self._result_anim.setDuration(600)
        self._result_anim.setEasingCurve(QEasingCurve.Type.InOutQuad)

        left_layout.addWidget(self.result_frame)
        splitter.addWidget(left_widget)

        # RIGHT: controls panel inside scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(320)
        scroll.setMaximumWidth(440)

        controls = QWidget()
        controls.setStyleSheet("background-color: #0d0d1f;")
        ctrl_layout = QVBoxLayout(controls)
        ctrl_layout.setContentsMargins(12, 14, 12, 14)
        ctrl_layout.setSpacing(12)
        scroll.setWidget(controls)
        splitter.addWidget(scroll)

        splitter.setSizes([640, 360])

        # ── add song group ─────────────────────────────────────────────────
        grp_add = QGroupBox("Добавить песню")
        grp_add_layout = QVBoxLayout(grp_add)
        grp_add_layout.setSpacing(6)

        # Header labels
        hdr = QHBoxLayout()
        hdr.addWidget(QLabel("Название"), 3)
        hdr.addSpacing(6)
        hdr.addWidget(QLabel("URL (YouTube или прямая ссылка)"), 4)
        grp_add_layout.addLayout(hdr)

        # Input row
        inp_row = QHBoxLayout()
        self.inp_name = QLineEdit()
        self.inp_name.setPlaceholderText("Название песни")
        self.inp_url = QLineEdit()
        self.inp_url.setPlaceholderText("https://youtube.com/watch?v=…")
        inp_row.addWidget(self.inp_name, 3)
        inp_row.addSpacing(6)
        inp_row.addWidget(self.inp_url, 4)
        grp_add_layout.addLayout(inp_row)

        self.btn_add = QPushButton("＋  Добавить")
        self.btn_add.setObjectName("btn_add")
        self.btn_add.clicked.connect(self._add_song)
        self.inp_name.returnPressed.connect(self._add_song)
        self.inp_url.returnPressed.connect(self._add_song)
        grp_add_layout.addWidget(self.btn_add)
        ctrl_layout.addWidget(grp_add)

        # ── song list group ────────────────────────────────────────────────
        grp_list = QGroupBox("Список песен")
        self.list_layout = QVBoxLayout(grp_list)
        self.list_layout.setSpacing(4)
        self.list_layout.setContentsMargins(6, 8, 6, 8)

        self.lbl_empty = QLabel("Список пуст")
        self.lbl_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_empty.setStyleSheet("color: #444466; padding: 12px;")
        self.list_layout.addWidget(self.lbl_empty)
        ctrl_layout.addWidget(grp_list)

        # ── settings group ─────────────────────────────────────────────────
        grp_cfg = QGroupBox("Параметры спиннера")
        cfg_layout = QVBoxLayout(grp_cfg)
        cfg_layout.setSpacing(6)

        out_row = QHBoxLayout()
        out_row.addWidget(QLabel("Количество выходных песен:"))
        out_row.addStretch()
        self.spin_out = QSpinBox()
        self.spin_out.setRange(1, 20)
        self.spin_out.setValue(1)
        self.spin_out.valueChanged.connect(self._on_out_count_changed)
        out_row.addWidget(self.spin_out)
        cfg_layout.addLayout(out_row)

        self.lbl_out_hint = QLabel("Колесо прокрутится 1 раз")
        self.lbl_out_hint.setStyleSheet("color: #555577; font-size: 11px;")
        cfg_layout.addWidget(self.lbl_out_hint)
        ctrl_layout.addWidget(grp_cfg)

        # ── status label ───────────────────────────────────────────────────
        self.lbl_status = QLabel("")
        self.lbl_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_status.setStyleSheet("color: #555577; font-size: 11px;")
        ctrl_layout.addWidget(self.lbl_status)

        # ── start button ───────────────────────────────────────────────────
        self.btn_start = QPushButton("▶  СТАРТ")
        self.btn_start.setObjectName("btn_start")
        self.btn_start.clicked.connect(self._on_start)
        ctrl_layout.addWidget(self.btn_start)

        ctrl_layout.addStretch()

        # ── wheel signal ───────────────────────────────────────────────────
        self.wheel.spin_finished.connect(self._on_spin_finished)

    # ---------------------------------------------------------------- actions

    def _add_song(self) -> None:
        name = self.inp_name.text().strip()
        url = self.inp_url.text().strip()
        if not name:
            self._flash_input(self.inp_name)
            return

        self.songs.append(Song(name=name, url=url, weight=1.0))
        self.inp_name.clear()
        self.inp_url.clear()
        self.inp_name.setFocus()
        self._refresh_song_list()

    def _delete_song(self, index: int) -> None:
        if 0 <= index < len(self.songs):
            del self.songs[index]
            self._refresh_song_list()

    def _update_weight(self, index: int, value: float) -> None:
        if 0 <= index < len(self.songs):
            self.songs[index].weight = value

    def _update_playback(self, index: int, use_embed: bool) -> None:
        if 0 <= index < len(self.songs):
            self.songs[index].use_embed = use_embed

    def _on_out_count_changed(self, value: int) -> None:
        self._spin_count = value
        word = _plural_spin(value)
        self.lbl_out_hint.setText(f"Колесо прокрутится {value} {word}")

    def _on_start(self) -> None:
        if self._spinning:
            return
        if len(self.songs) < 2:
            QMessageBox.warning(
                self, "Недостаточно песен",
                "Добавьте минимум 2 песни, чтобы запустить рандомайзер.",
            )
            return

        count = min(self._spin_count, len(self.songs))
        self._spin_queue = list(self.songs)
        self._batch_results = []
        self._spinning = True
        self.btn_start.setEnabled(False)
        self.result_label.setText("")
        self._result_opacity.setOpacity(0)
        self._set_status(f"Вращение… (1 из {count})")
        self._do_next_spin(count, spin_number=1)

    def _do_next_spin(self, total: int, spin_number: int) -> None:
        if spin_number > total or not self._spin_queue:
            QTimer.singleShot(300, self._show_final_results)
            return

        # Update wheel with remaining songs in queue
        self.wheel.set_entries(self._spin_queue)

        # Preload audio for later (we don't know winner yet, so start after wheel stops)
        self._pending_total = total
        self._pending_spin_number = spin_number
        self.wheel.start_spin()

    def _on_spin_finished(self, index: int) -> None:
        winner: Song = self._spin_queue[index]
        self._batch_results.append(winner)
        self._spin_queue.pop(index)

        # Start audio preload / browser path (skip preload for embedded YouTube)
        if winner.url and not (winner.use_embed and _is_youtube_url(winner.url)):
            self.player.preload(winner.url)

        total = self._pending_total
        spin_number = self._pending_spin_number

        # After 1 second: reveal winner name + play audio
        def _reveal() -> None:
            self._show_winner(winner, spin_number, total)
            if not winner.url:
                return
            if winner.use_embed and _is_youtube_url(winner.url):
                QDesktopServices.openUrl(QUrl(winner.url))
            else:
                self.player.play(winner.url)

        QTimer.singleShot(1000, _reveal)

        # Schedule next spin (2.5 s gap lets the winner be seen)
        if spin_number < total and self._spin_queue:
            next_num = spin_number + 1
            self._set_status(f"Вращение… ({next_num} из {total})")

            def _next() -> None:
                self._do_next_spin(total, next_num)

            QTimer.singleShot(2500, _next)
        else:
            QTimer.singleShot(2500, self._show_final_results)

    def _show_winner(self, song: Song, spin_number: int, total: int) -> None:
        if total == 1:
            display = song.name
        else:
            display = f"{spin_number}. {song.name}"
        self.result_label.setText(_result_line_rich_html(display, song.url))
        self._animate_result_in()
        self._set_status(f"Победитель {spin_number}/{total}: {song.name}")

    def _show_final_results(self) -> None:
        self._spinning = False
        self.btn_start.setEnabled(True)

        if not self._batch_results:
            return

        self.result_label.setText(_batch_results_rich_html(self._batch_results))
        self._animate_result_in()

        names = ", ".join(s.name for s in self._batch_results)
        self._set_status(f"Готово! Выбрано: {names}")

        # Restore full song list on wheel
        self.wheel.set_entries(self.songs)

    # ---------------------------------------------------------------- helpers

    def _refresh_song_list(self) -> None:
        # Remove old rows
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not self.songs:
            lbl = QLabel("Список пуст")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setStyleSheet("color: #444466; padding: 12px;")
            self.list_layout.addWidget(lbl)
        else:
            for i, song in enumerate(self.songs):
                row = SongRow(
                    song, i,
                    on_delete=self._delete_song,
                    on_weight_change=self._update_weight,
                    on_playback_change=self._update_playback,
                )
                # separator line
                sep = QFrame()
                sep.setFrameShape(QFrame.Shape.HLine)
                sep.setStyleSheet("color: #1a1a3a;")
                if i > 0:
                    self.list_layout.addWidget(sep)
                self.list_layout.addWidget(row)

        # Clamp output count to available songs
        max_out = max(1, len(self.songs))
        self.spin_out.setMaximum(max_out)
        self._spin_count = min(self._spin_count, max_out)

        # Update wheel
        self.wheel.set_entries(self.songs)

    def _animate_result_in(self) -> None:
        self._result_anim.stop()
        self._result_anim.setStartValue(0.0)
        self._result_anim.setEndValue(1.0)
        self._result_anim.start()

    def _set_status(self, text: str) -> None:
        self.lbl_status.setText(text)

    def _on_audio_error(self, msg: str) -> None:
        self._set_status(f"⚠ {msg}")

    @staticmethod
    def _flash_input(widget: QLineEdit) -> None:
        original = widget.styleSheet()
        widget.setStyleSheet(original + "border: 1px solid #cc4444;")
        QTimer.singleShot(600, lambda: widget.setStyleSheet(original))

    def closeEvent(self, event) -> None:  # noqa: N802
        self.player.cleanup()
        super().closeEvent(event)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _plural_spin(n: int) -> str:
    """Russian plural for 'раз' / 'раза'."""
    if 11 <= (n % 100) <= 19:
        return "раз"
    r = n % 10
    if r == 1:
        return "раз"
    if 2 <= r <= 4:
        return "раза"
    return "раз"


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("Music forTune")

    # Force dark palette so native widgets match stylesheet
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#0f0f1a"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#e0e0ff"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#1a1a2e"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#e0e0ff"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#2d2d5e"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#e0e0ff"))
    app.setPalette(palette)

    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
