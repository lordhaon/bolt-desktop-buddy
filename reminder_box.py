"""The pop-up reminder card that Bolt flies over to and stands on."""
import html
from datetime import datetime

from PySide6.QtCore import QPoint, QPropertyAnimation, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

import themes


class ReminderBox(QWidget):
    done = Signal()
    snooze = Signal(int)          # minutes
    moved = Signal()

    def __init__(self, snooze_minutes=10):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.items = []
        self.drag_from = None
        self.setFixedWidth(380)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 26)
        lay.setSpacing(8)
        head = QHBoxLayout()
        self.title = QLabel("⏰  Reminder")
        self.title.setStyleSheet("color:#ffd84a;font:700 13pt 'Segoe UI';")
        self.clock = QLabel()
        self.clock.setStyleSheet("color:#8b9bb0;font:9pt 'Segoe UI';")
        head.addWidget(self.title)
        head.addStretch()
        head.addWidget(self.clock)
        lay.addLayout(head)

        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.RichText)
        self.text.setStyleSheet("color:#f2f6fa;font:12pt 'Segoe UI';")
        lay.addWidget(self.text)

        btns = QHBoxLayout()
        btns.addStretch()
        sn = QPushButton(f"Snooze {snooze_minutes} min")
        sn.setCursor(Qt.PointingHandCursor)
        sn.setStyleSheet("QPushButton{background:#0f1720;color:#cfe9ff;border:1px solid #3a8fd1;border-radius:8px;"
                         "padding:7px 14px;font:10pt 'Segoe UI';}QPushButton:hover{background:#1b2a3a;}")
        sn.clicked.connect(lambda: self._finish(lambda: self.snooze.emit(snooze_minutes)))
        ok = QPushButton("Done  ✓")
        ok.setCursor(Qt.PointingHandCursor)
        ok.setStyleSheet("QPushButton{background:#2f7d4f;color:white;border:1px solid #7dffb0;border-radius:8px;"
                         "padding:7px 18px;font:600 10pt 'Segoe UI';}QPushButton:hover{background:#3a9a61;}")
        ok.clicked.connect(lambda: self._finish(self.done.emit))
        btns.addWidget(sn)
        btns.addWidget(ok)
        lay.addLayout(btns)
        self.anim = None
        self.ambient = themes.Ambient(self, 10)
        themes.track(self, decor=False)

    def add(self, text, note=""):
        self.items.append((text, note))
        rows = []
        for t, n in self.items:
            row = f"• {html.escape(t)}" if len(self.items) > 1 else html.escape(t)
            if n:
                row += f"<br><span style='color:#8b9bb0;font-size:9pt'>{html.escape(n)}</span>"
            rows.append(row)
        self.text.setText("<br>".join(rows))
        self.clock.setText(f"{datetime.now():%I:%M %p}".lstrip("0"))
        self.adjustSize()

    def pop_up(self, area):
        self.adjustSize()
        x = area.center().x() - self.width() // 2
        y = area.center().y() - self.height() // 2 - 40
        self.move(x, y)
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.anim = QPropertyAnimation(self, b"windowOpacity")
        self.anim.setDuration(250)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.start()

    def _finish(self, then):
        self.items = []
        self.anim = QPropertyAnimation(self, b"windowOpacity")
        self.anim.setDuration(180)
        self.anim.setStartValue(self.windowOpacity())
        self.anim.setEndValue(0.0)
        self.anim.finished.connect(self.hide)
        self.anim.start()
        then()

    # drag the card around; Bolt rides along
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.drag_from = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e):
        if self.drag_from is not None:
            self.move(e.globalPosition().toPoint() - self.drag_from)
            self.moved.emit()

    def mouseReleaseEvent(self, e):
        self.drag_from = None

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(2, 2, -2, -2)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 70))
        p.drawRoundedRect(r.translated(QPoint(0, 3)), 14, 14)       # soft shadow
        themes.paint_panel(p, r.adjusted(-1, -1, 1, 1), t=self.ambient.t, flies=self.ambient.flies,
                           border="#ffd84a", fill_alpha=250)
