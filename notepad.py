"""The notepad: your notes as pages of a lined paper pad that pops up beside Bolt. Flip with the arrows (or Alt+Left/Right,
Ctrl+PgUp/PgDn), write on any page to add to it, + for a new page. It saves as you type, and it's the same notes as
the Notes page and your phone (notes.py). Page 1 is your oldest note; it opens on the newest, or the one you asked for."""
from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen, QTextOption
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMenu, QMessageBox, QPushButton, QTextEdit, QVBoxLayout, QWidget

import notes as notelib
import themes

PAPER, LINE, MARGIN, INK = "#fdf8e4", "#b9d3ee", "#f0a3a3", "#23314a"


class Paper(QTextEdit):
    """A text box drawn as ruled paper, its lines in step with the text."""

    def __init__(self):
        super().__init__()
        self.setAcceptRichText(False)
        self.setFrameShape(QTextEdit.NoFrame)
        self.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        f = QFont("Segoe Print")
        f.setPixelSize(15)
        self.setFont(f)
        self.setViewportMargins(34, 0, 6, 0)            # left of the red margin line stays clear
        self.document().setDocumentMargin(6)
        self.setStyleSheet(f"QTextEdit{{background:transparent;color:{INK};border:none;selection-background-color:#ffe08a;"
                           f"selection-color:{INK};}}")
        self.setProperty("bolt_noskin", True)            # paper is paper in every theme
        self.verticalScrollBar().valueChanged.connect(lambda _: self.parent() and self.parent().update())

    def keyPressEvent(self, e):
        pad = self.window()
        if isinstance(pad, NotePad) and pad.page_key(e):
            return
        super().keyPressEvent(e)

    def line_step(self):
        return QFontMetrics(self.font()).lineSpacing()


class Sheet(QWidget):
    """The page itself: paper, ruled lines and margin behind the Paper text box."""

    def __init__(self, pad):
        super().__init__()
        self.pad = pad
        self.edit = Paper()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 14, 0, 0)
        lay.addWidget(self.edit)
        self.setAttribute(Qt.WA_StyledBackground, False)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor("#d8ccaa"), 1))
        p.setBrush(QColor(PAPER))
        p.drawRoundedRect(r, 6, 6)
        e = self.edit
        step = e.line_step()
        top = 14 + e.document().documentMargin() + step - e.verticalScrollBar().value() + 3
        p.setPen(QPen(QColor(LINE), 1))
        y = top
        while y < self.height() - 4:
            if y > 10:
                p.drawLine(8, int(y), self.width() - 8, int(y))
            y += step
        p.setPen(QPen(QColor(MARGIN), 1.5))
        p.drawLine(30, 6, 30, self.height() - 6)
        # holes for the rings
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#cbbf9d"))
        for i in range(7):
            p.drawEllipse(QRectF(24 + i * (self.width() - 48) / 6 - 4, 4, 8, 8))


class NotePad(QWidget):
    def __init__(self, bot):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.bot = bot
        self.resize(340, 440)
        self.pages = []          # notes, oldest first
        self.i = 0
        self.cur = None          # this page's note id (None: a new page not saved yet)
        self.start = ""
        self.drag = None
        self.seen = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)
        top = QHBoxLayout()
        self.title = QLabel("📒 Notepad")
        self.title.setStyleSheet("color:#e6edf3;font-weight:600;font-size:14px;")
        top.addWidget(self.title)
        self.with_ = QLabel("")                  # who this page is shared with
        self.with_.setStyleSheet("color:#7dffb0;font-size:12px;")
        top.addWidget(self.with_)
        top.addStretch(1)
        self.saved = QLabel("")
        self.saved.setStyleSheet("color:#8f98a8;font-size:12px;")
        top.addWidget(self.saved)
        self.share = self._btn("👥", self._share_menu, "Share this page with a bot friend")
        top.addWidget(self.share)
        close = self._btn("×", self.close_pad, "Close (Esc)")
        close.setStyleSheet(close.styleSheet() + "QPushButton{font-size:18px;}")
        top.addWidget(close)
        lay.addLayout(top)
        self.sheet = Sheet(self)
        self.edit = self.sheet.edit
        self.edit.textChanged.connect(self._typed)
        lay.addWidget(self.sheet, 1)
        bottom = QHBoxLayout()
        self.prev = self._btn("◀", lambda: self.flip(-1), "Previous page (Alt+Left)")
        self.next = self._btn("▶", lambda: self.flip(1), "Next page (Alt+Right)")
        self.where = QLabel("")
        self.where.setAlignment(Qt.AlignCenter)
        self.where.setStyleSheet("color:#cfd6e4;font-size:13px;")
        bottom.addWidget(self.prev)
        bottom.addWidget(self.where, 1)
        bottom.addWidget(self.next)
        bottom.addSpacing(8)
        bottom.addWidget(self._btn("＋", self.new_page, "New page (Ctrl+N)"))
        self.bin = self._btn("🗑", self.delete_page, "Tear out this page")
        bottom.addWidget(self.bin)
        lay.addLayout(bottom)
        self.save_timer = QTimer(self, singleShot=True, interval=700, timeout=self.save)
        self.watch = QTimer(self, interval=3000, timeout=self._outside)
        self.ambient = themes.Ambient(self, 10)
        themes.track(self, decor=False)

    def _btn(self, text, fn, tip):
        b = QPushButton(text)
        b.setToolTip(tip)
        b.setAccessibleName(tip)
        b.setCursor(Qt.PointingHandCursor)
        b.setFixedSize(36, 32)
        b.setStyleSheet("QPushButton{color:#e6edf3;background:#2a2f3a;border:1px solid #3d4452;border-radius:7px;font-size:14px;}"
                        "QPushButton:hover{background:#3a4150;border-color:#6ec6ff;}QPushButton:disabled{color:#4a5366;}")
        b.clicked.connect(lambda _=False: fn())
        return b

    # ---------------------------------------------------------------- pages
    def load(self):
        try:
            self.pages = sorted(notelib.everything(), key=lambda n: n.get("c", 0))
        except Exception as e:
            self.pages = []
            self.saved.setText(f"Can't read notes: {e}")
        self.seen = [(n["id"], n["u"]) for n in self.pages]

    def show_page(self, i, animate=0):
        """Page i (len(pages) = a fresh blank page)."""
        if animate:
            self._turn(animate)
        self.i = max(0, min(i, len(self.pages)))
        n = self.pages[self.i] if self.i < len(self.pages) else None
        self.cur, self.start = (n["id"], n["text"]) if n else (None, "")
        self.edit.blockSignals(True)
        self.edit.setPlainText(self.start)
        self.edit.blockSignals(False)
        self.edit.moveCursor(self.edit.textCursor().MoveOperation.End)
        total = len(self.pages) + (1 if n is None else 0)
        self.where.setText(f"Page {self.i + 1} of {max(1, total)}" + ("" if n else "  ·  new"))
        self.prev.setEnabled(self.i > 0)
        self.next.setEnabled(self.i < len(self.pages) - 1)
        self.bin.setEnabled(n is not None or bool(self.edit.toPlainText()))
        self.saved.setText("")
        self._shared()
        self.sheet.update()

    # ---------------------------------------------------------------- sharing with bot friends (page_share.py)
    def _shared(self):
        pages = getattr(self.bot, "pages", None)
        who = pages.who(self.cur) if pages is not None and self.cur else ""
        self.with_.setText(f"👥 {who}" if who else "")
        self.with_.setToolTip(f"Shared with {who}: you can both write on it" if who else "")

    def _share_menu(self):
        pages = getattr(self.bot, "pages", None)
        if pages is None:
            return
        if self.cur is None:
            self.save()
        if self.cur is None:
            return self.saved.setText("Write something first")
        friends = pages.friends()
        m = QMenu(self)
        themes.skin(m)
        if not friends:
            a = m.addAction("No bot friends yet: pair with one in Menu → Bot friends")
            a.setEnabled(False)
        on = set(pages.shared_with(self.cur))
        for fid, name in sorted(friends.items(), key=lambda kv: kv[1].lower()):
            a = m.addAction(("✓ " if fid in on else "") + f"{name}" + ("" if self.bot.link.is_online(fid) else "  (away)"))
            a.triggered.connect(lambda _=False, f=fid: self._toggle_share(f))
        if on:
            m.addSeparator()
            m.addAction("Stop sharing with everyone").triggered.connect(lambda: self._toggle_share(None))
        m.exec(self.share.mapToGlobal(self.share.rect().bottomLeft()))

    def _toggle_share(self, fid):
        import threading
        pages = self.bot.pages
        if fid is None or fid in pages.shared_with(self.cur):
            pages.unshare(self.cur, fid)
            self.saved.setText("Stopped sharing")
        else:
            pages.share(self.cur, fid)
            threading.Thread(target=pages.tick, daemon=True).start()
            self.saved.setText(f"Shared with {self.bot.link.display(fid)}")
        self._shared()

    def _turn(self, way):
        """The page lifts up and away (forward) or drops back in (back), like a top-bound pad."""
        shot = QLabel(self)
        shot.setPixmap(self.sheet.grab())
        shot.setScaledContents(True)
        g = self.sheet.geometry()
        shot.setGeometry(g)
        shot.show()
        a = QPropertyAnimation(shot, b"geometry", self)
        a.setDuration(180)
        a.setEasingCurve(QEasingCurve.InCubic)
        a.setStartValue(g)
        a.setEndValue(QRect(g.x(), g.y() - (g.height() // 3 if way > 0 else -g.height() // 3), g.width(), max(1, g.height() // 8)))
        a.finished.connect(shot.deleteLater)
        a.start()

    def flip(self, way):
        self.save()
        if self.cur is None and not self.edit.toPlainText().strip() and way > 0:
            return
        j = self.i + way
        if 0 <= j <= len(self.pages) - (0 if self.cur is None else 1):
            self.show_page(j, way)

    def new_page(self):
        self.save()
        self.show_page(len(self.pages), 1)
        self.edit.setFocus()

    def delete_page(self):
        if self.cur is None:
            return self.show_page(max(0, len(self.pages) - 1)) if self.pages else self.edit.clear()
        if QMessageBox.question(self, "Tear out this page?", f"Delete “{notelib.title({'text': self.start})}”? It goes from your phone too.") \
                != QMessageBox.Yes:
            return
        notelib.delete(self.cur)
        self.load()
        self.show_page(min(self.i, max(0, len(self.pages) - 1)), -1)

    def _typed(self):
        self.saved.setText("…")
        self.bin.setEnabled(True)
        self.save_timer.start()

    def save(self):
        self.save_timer.stop()
        text = notelib.clean(self.edit.toPlainText())
        if text == notelib.clean(self.start):
            return
        try:
            if self.cur:
                if text:
                    notelib.update(self.cur, text)
                else:                                   # rubbed out completely: keep the page till you tear it out
                    return
            elif text:
                self.cur = notelib.add(text)["id"]
        except Exception as e:
            return self.saved.setText(f"Not saved: {e}")
        self.start = text
        self.load()
        self.i = next((k for k, n in enumerate(self.pages) if n["id"] == self.cur), self.i)
        self.where.setText(f"Page {self.i + 1} of {len(self.pages)}")
        self.prev.setEnabled(self.i > 0)
        self.next.setEnabled(self.i < len(self.pages) - 1)
        self.saved.setText("Saved")

    def _outside(self):
        """Notes changed somewhere else (your phone, the Notes page, Bolt): follow along unless you're mid-sentence."""
        if not self.isVisible():
            return self.watch.stop()
        try:
            now = [(n["id"], n["u"]) for n in sorted(notelib.everything(), key=lambda n: n.get("c", 0))]
        except Exception:
            return
        if now == self.seen or self.save_timer.isActive():
            return
        keep = self.cur
        self.load()
        if keep and keep not in [n["id"] for n in self.pages]:
            return self.show_page(min(self.i, len(self.pages)))
        if notelib.clean(self.edit.toPlainText()) == notelib.clean(self.start):
            j = next((k for k, n in enumerate(self.pages) if n["id"] == keep), len(self.pages))
            pos = self.edit.textCursor().position()
            self.show_page(j)
            c = self.edit.textCursor()
            c.setPosition(min(pos, len(self.edit.toPlainText())))
            self.edit.setTextCursor(c)

    # ---------------------------------------------------------------- showing it
    def open_at(self, nid=None, new=False, near=None):
        """Show the pad: on note nid, a new page, or the newest page."""
        if self.isVisible():
            self.save()
        self.load()
        if new:
            i = len(self.pages)
        elif nid:
            i = next((k for k, n in enumerate(self.pages) if n["id"] == nid), len(self.pages) - 1)
        else:
            i = len(self.pages) - 1 if self.pages else 0
        if not self.isVisible() and near is not None:
            self._place(near)
        self.show_page(i)
        self.show()
        self.raise_()
        self.activateWindow()
        self.edit.setFocus()
        self.watch.start()

    def _place(self, who):
        area = (who.screen()).availableGeometry()
        g = who.geometry()
        x = g.right() + 8 if g.center().x() < area.center().x() else g.left() - self.width() - 8
        x = max(area.left() + 8, min(x, area.right() - self.width() - 8))
        y = max(area.top() + 8, min(g.bottom() - self.height(), area.bottom() - self.height() - 8))
        self.move(x, y)

    def close_pad(self):
        self.save()
        self.watch.stop()
        self.hide()

    # ---------------------------------------------------------------- keys, dragging, frame
    def page_key(self, e):
        """Esc closes; Alt+Left/Right and Ctrl+PgUp/PgDn flip; Ctrl+N is a new page. True if it was one of those."""
        k, m = e.key(), e.modifiers()
        alt, ctrl = bool(m & Qt.AltModifier), bool(m & Qt.ControlModifier)
        if k == Qt.Key_Escape:
            self.close_pad()
        elif (alt and k == Qt.Key_Left) or (ctrl and k == Qt.Key_PageUp):
            self.flip(-1)
        elif (alt and k == Qt.Key_Right) or (ctrl and k == Qt.Key_PageDown):
            self.flip(1)
        elif ctrl and k == Qt.Key_N:
            self.new_page()
        else:
            return False
        return True

    def keyPressEvent(self, e):
        if not self.page_key(e):
            super().keyPressEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and e.position().y() < 40:
            self.drag = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e):
        if self.drag is not None:
            self.move(e.globalPosition().toPoint() - self.drag)

    def mouseReleaseEvent(self, e):
        self.drag = None

    def wheelEvent(self, e):
        if e.position().y() > self.height() - 50:       # over the page arrows: flip
            self.flip(-1 if e.angleDelta().y() > 0 else 1)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        themes.paint_panel(p, self.rect(), t=self.ambient.t, flies=self.ambient.flies, radius=12, floor=False, fill_alpha=245)
        # the rings binding the pages
        g = self.sheet.geometry()
        p.setPen(QPen(QColor("#9aa3b2"), 3))
        p.setBrush(Qt.NoBrush)
        for i in range(7):
            x = g.left() + 24 + i * (g.width() - 48) / 6
            p.drawArc(QRectF(x - 6, g.top() - 9, 12, 20), 0, 180 * 16)

