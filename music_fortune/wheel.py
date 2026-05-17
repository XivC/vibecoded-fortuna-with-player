"""Fortune wheel widget with smooth spinning animation."""
from __future__ import annotations

import math
import random

from PyQt6.QtCore import QPointF, QRect, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)
from PyQt6.QtWidgets import QWidget

from .models import Song

# Vibrant palette for wheel sectors
SECTOR_COLORS: list[str] = [
    "#E63946", "#2196F3", "#4CAF50", "#FF9800", "#9C27B0",
    "#00BCD4", "#F44336", "#3F51B5", "#009688", "#FF5722",
    "#8E24AA", "#039BE5", "#43A047", "#FB8C00", "#E53935",
    "#1E88E5", "#00897B", "#7B1FA2",
]

SPIN_DURATION_MS = 7_000   # 7 seconds total spin time
TIMER_INTERVAL_MS = 16     # ~60 fps


class WheelWidget(QWidget):
    """Custom spinning fortune wheel.

    Coordinate conventions used internally:
    - *wheel-coords*: degrees clockwise from 12-o'clock, origin fixed to wheel face.
    - *screen-coords*: degrees clockwise from 3-o'clock (standard Qt/screen math
      with y-axis pointing down).

    Relationship:
        screen_angle = wheel_coords + wheel_rotation - 90
    where ``wheel_rotation`` is the total CW rotation applied to the wheel so far.
    """

    spin_finished = pyqtSignal(int)  # emits winning entry index

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.entries: list[tuple[str, float]] = []  # (name, weight)

        self.wheel_rotation: float = 0.0   # degrees CW, accumulated
        self.is_spinning: bool = False
        self.winning_index: int = -1

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)
        self._spin_start: float = 0.0
        self._spin_total: float = 0.0
        self._elapsed: int = 0

        self.setMinimumSize(460, 460)

    # ------------------------------------------------------------------ public

    def set_entries(self, songs: list[Song]) -> None:
        """Rebuild wheel sectors from song list."""
        self.entries = [(s.name, s.weight) for s in songs]
        self.wheel_rotation = 0.0
        self.update()

    def start_spin(self) -> bool:
        """Begin spin animation. Returns False if already spinning or not enough entries."""
        if self.is_spinning or len(self.entries) < 2:
            return False

        # ---- pick winner by weight ----------------------------------------
        total = sum(w for _, w in self.entries)
        threshold = random.uniform(0, total)
        acc = 0.0
        self.winning_index = len(self.entries) - 1
        for i, (_, w) in enumerate(self.entries):
            acc += w
            if threshold <= acc:
                self.winning_index = i
                break

        # ---- compute target rotation --------------------------------------
        # winning_mid_wc: midpoint of winning sector in wheel-coords (CW from top)
        total_w = sum(w for _, w in self.entries)
        offset = sum(
            (w / total_w) * 360.0
            for _, w in self.entries[: self.winning_index]
        )
        winning_span = (self.entries[self.winning_index][1] / total_w) * 360.0
        winning_mid_wc = offset + winning_span / 2.0

        # Pointer is at 12-o'clock (0° in wheel-coords after applying rotation).
        # Condition: (winning_mid_wc + wheel_rotation) ≡ 0  (mod 360)
        # => target wheel_rotation = (360 - winning_mid_wc) % 360
        target_rot = (360.0 - winning_mid_wc) % 360.0

        current_mod = self.wheel_rotation % 360.0
        delta = (target_rot - current_mod) % 360.0
        if delta < 45.0:      # ensure wheel actually spins visibly
            delta += 360.0

        extra = random.randint(6, 10) * 360.0
        self._spin_start = self.wheel_rotation
        self._spin_total = extra + delta
        self._elapsed = 0
        self.is_spinning = True
        self._timer.start(TIMER_INTERVAL_MS)
        return True

    # ----------------------------------------------------------------- private

    def _step(self) -> None:
        self._elapsed += TIMER_INTERVAL_MS
        t = min(self._elapsed / SPIN_DURATION_MS, 1.0)
        ease = 1.0 - (1.0 - t) ** 3   # cubic ease-out

        self.wheel_rotation = self._spin_start + ease * self._spin_total
        self.update()

        if t >= 1.0:
            self._timer.stop()
            self.is_spinning = False
            self.spin_finished.emit(self.winning_index)

    # ------------------------------------------------------------------ paint

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        W, H = self.width(), self.height()
        diam = min(W, H) - 90
        r = diam / 2.0
        cx, cy = W / 2.0, H / 2.0

        p.fillRect(0, 0, W, H, QColor("#0f0f1a"))

        if len(self.entries) < 2:
            self._paint_empty(p, cx, cy, r)
        else:
            self._paint_sectors(p, cx, cy, r)
            self._paint_center(p, cx, cy)

        self._paint_pointer(p, cx, cy, r)

    def _paint_sectors(self, p: QPainter, cx: float, cy: float, r: float) -> None:
        total_w = sum(w for _, w in self.entries)

        # sector-0 starts at: screen_angle = wheel_rotation - 90  (CW from right)
        start_screen = self.wheel_rotation - 90.0

        for i, (name, weight) in enumerate(self.entries):
            span = (weight / total_w) * 360.0

            # --- sector path via arcTo ---------------------------------------
            # QPainterPath.arcTo(rect, startAngle, sweepAngle):
            #   angles in degrees, 0 = right, positive = CCW (Qt convention).
            # Our start_screen is CW-positive, so Qt startAngle = -start_screen.
            # Sweep is CW (negative in Qt).
            path = QPainterPath()
            path.moveTo(cx, cy)
            path.arcTo(cx - r, cy - r, 2 * r, 2 * r, -start_screen, -span)
            path.closeSubpath()

            color = QColor(SECTOR_COLORS[i % len(SECTOR_COLORS)])
            p.setBrush(QBrush(color))
            p.setPen(QPen(QColor("#000000"), 1.0))
            p.drawPath(path)

            # --- label -------------------------------------------------------
            mid_screen = start_screen + span / 2.0
            mid_rad = math.radians(mid_screen)   # standard trig (x right, y down)
            text_r = r * 0.62
            tx = cx + text_r * math.cos(mid_rad)
            ty = cy + text_r * math.sin(mid_rad)

            # Orient text radially outward; flip 180° for left-half sectors so
            # the text is never upside-down.
            angle_mod = mid_screen % 360.0
            text_rot = mid_screen + (180.0 if 90.0 < angle_mod < 270.0 else 0.0)

            font_size = max(7, min(12, int(160 / max(len(self.entries), 1))))
            font = QFont("Segoe UI", font_size)
            font.setBold(True)
            p.setFont(font)
            fm = p.fontMetrics()

            max_chars = max(5, int(r * 0.42 / max(font_size * 0.58, 1)))
            disp = name if len(name) <= max_chars else name[: max_chars - 1] + "…"
            tw = fm.horizontalAdvance(disp)

            p.save()
            p.translate(tx, ty)
            p.rotate(text_rot)
            p.setPen(QPen(Qt.GlobalColor.white))
            p.drawText(-tw // 2, fm.height() // 4, disp)
            p.restore()

            start_screen += span

    def _paint_center(self, p: QPainter, cx: float, cy: float) -> None:
        p.setBrush(QBrush(QColor("#1a1a2e")))
        p.setPen(QPen(QColor("#ffffff"), 2))
        p.drawEllipse(QPointF(cx, cy), 30, 30)

        p.setPen(QPen(QColor("#FFD700")))
        p.setFont(QFont("Segoe UI", 20))
        p.drawText(
            QRect(int(cx - 15), int(cy - 15), 30, 30),
            Qt.AlignmentFlag.AlignCenter,
            "♪",
        )

    def _paint_pointer(self, p: QPainter, cx: float, cy: float, r: float) -> None:
        """Golden triangle pointer at 12-o'clock."""
        tip_y = cy - r + 14
        base_y = cy - r - 24
        hw = 16

        poly = QPolygonF([
            QPointF(cx, tip_y),
            QPointF(cx - hw, base_y),
            QPointF(cx + hw, base_y),
        ])
        p.setBrush(QBrush(QColor("#FFD700")))
        p.setPen(QPen(QColor("#B8860B"), 2))
        p.drawPolygon(poly)

    def _paint_empty(self, p: QPainter, cx: float, cy: float, r: float) -> None:
        p.setBrush(QBrush(QColor("#1a1a2e")))
        p.setPen(QPen(QColor("#2d2d5e"), 3))
        p.drawEllipse(QPointF(cx, cy), r, r)

        p.setPen(QPen(QColor("#555588")))
        p.setFont(QFont("Segoe UI", 13))
        p.drawText(
            QRect(int(cx - 160), int(cy - 20), 320, 40),
            Qt.AlignmentFlag.AlignCenter,
            "Добавьте минимум 2 песни",
        )
