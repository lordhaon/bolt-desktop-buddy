"""Bolt's menu: one window with a page for everything (right-click → Menu…). The pages call the same code as chat and voice."""
import os
import re
import tempfile
import threading
import time
from datetime import datetime

from PySide6.QtCore import QByteArray, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QShortcut
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QAbstractButton, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QInputDialog,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QProgressBar, QPushButton, QScrollArea, QSpinBox,
                               QStackedWidget, QStyle, QStyledItemDelegate, QTextEdit, QVBoxLayout, QWidget)

import habits_core
import notes as notelib
import pet_core
import themes
from focus_mode import mins_text, xp_for
from reminders import describe_repeat, next_due, parse_when
from tricks import TRICK_NAMES

STYLE = """
QDialog { background:#1e222b; color:#e6e6e6; }
QWidget#page, QWidget#inner, QScrollArea, QStackedWidget { background:transparent; border:none; }
QLabel { color:#cfd6e4; }
QLabel#title { color:#e6edf3; font-size:20px; font-weight:bold; }
QLabel#h { color:#6ec6ff; font-weight:bold; font-size:13px; }
QLabel#help { color:#8f98a8; }
QLabel#big { color:#e6edf3; font-size:26px; font-weight:bold; }
QLineEdit, QTextEdit, QListWidget, QComboBox, QSpinBox { background:#2a2f3a; color:#e6e6e6; border:1px solid #3d4452; border-radius:5px; padding:5px; }
QComboBox QAbstractItemView { background:#2a2f3a; color:#e6e6e6; selection-background-color:#3a4f6a; }
QListWidget::item { padding:6px; border-radius:4px; }
QListWidget::item:selected { background:#3a4f6a; color:#ffffff; }
QWidget#navcol { background:#161e28; border:1px solid #2b3a4a; border-radius:10px; }
QListWidget#nav { background:transparent; border:none; font-size:14px; padding:0; outline:none; }
QLineEdit#find { background:#0f1720; padding:7px 10px; border-radius:7px; }
QFrame#card { background:#161e28; border:1px solid #2b3a4a; border-radius:10px; }
QFrame#line { background:#2b3a4a; border:none; min-height:1px; max-height:1px; }
QLabel#cardh { color:#e6edf3; font-weight:bold; font-size:14px; }
QLabel#rowt { color:#e6edf3; font-size:13px; }
QSpinBox { padding:5px 2px 5px 8px; }
QSpinBox::up-button, QSpinBox::down-button { background:#3a4150; border:none; width:18px; }
QSpinBox::up-button:hover, QSpinBox::down-button:hover { background:#4a5366; }
QSpinBox::up-arrow { width:0; height:0; border-left:4px solid #3a4150; border-right:4px solid #3a4150; border-bottom:5px solid #e6e6e6; }
QSpinBox::down-arrow { width:0; height:0; border-left:4px solid #3a4150; border-right:4px solid #3a4150; border-top:5px solid #e6e6e6; }
QCheckBox { color:#e6e6e6; spacing:8px; }
QPushButton { background:#3a4150; color:#fff; border:none; border-radius:5px; padding:7px 12px; }
QPushButton:hover { background:#4a5366; }
QPushButton:disabled { color:#777; background:#2a2f3a; }
QPushButton:checked { background:#1f4a6e; border:1px solid #6ec6ff; }
QPushButton#go { background:#2f7d4f; }
QPushButton#go:hover { background:#3a9a61; }
QCheckBox::indicator, QListWidget::indicator { width:15px; height:15px; border:1px solid #8f98a8; border-radius:4px; background:#0f1720; }
QCheckBox::indicator:checked, QListWidget::indicator:checked { background:#2f7d4f; border-color:#3a9a61; image:url(TICK); }
QScrollBar:vertical { background:transparent; width:10px; margin:0; }
QScrollBar::handle:vertical { background:#4a5366; border-radius:4px; min-height:24px; }
QScrollBar::add-line, QScrollBar::sub-line { height:0; width:0; }
QScrollBar::add-page, QScrollBar::sub-page { background:transparent; }
QProgressBar { background:#2a2f3a; border:1px solid #3d4452; border-radius:6px; height:14px; text-align:center; color:#e6e6e6; }
QProgressBar::chunk { background:#2f7d4f; border-radius:5px; }
"""


def tick():
    """Where the check mark's picture is (stylesheets can only use a file)."""
    path = os.path.join(tempfile.gettempdir(), "bolt_tick.png")
    pm = QPixmap(30, 30)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#ffffff"), 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolyline([QPointF(7, 16), QPointF(13, 22), QPointF(23, 9)])
    p.end()
    pm.save(path)
    return path.replace("\\", "/")


def button(text, fn, go=False, tip=""):
    b = QPushButton(text)
    b.setAutoDefault(False)
    if go:
        b.setObjectName("go")
    if tip:
        b.setToolTip(tip)
    b.clicked.connect(lambda _=False: fn())
    return b


def row(*items):
    lay = QHBoxLayout()
    for w in items:
        if w is None:
            lay.addStretch(1)
        elif isinstance(w, tuple):
            lay.addWidget(w[0], w[1])
        else:
            lay.addWidget(w)
    return lay


def label(text="", name="", wrap=True):
    lb = QLabel(text)
    lb.setObjectName(name)
    lb.setWordWrap(wrap)
    return lb


class Page(QWidget):
    TITLE = ICON = HELP = ""
    SKILL = None                    # the skill this page is for, if any
    TICKS = False                   # refresh every second while it's showing
    SHOW_ICON = False               # plugin pages keep theirs in the title

    def __init__(self, win):
        super().__init__()
        self.setObjectName("page")
        self.win, self.bot = win, win.bot
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(14, 6, 10, 6)
        self.lay.setSpacing(9)
        self.lay.addWidget(label(f"{self.ICON}  {self.TITLE}" if self.SHOW_ICON else self.TITLE, "title"))
        if self.HELP:
            self.lay.addWidget(label(self.HELP, "help"))
        self.build()

    def build(self):
        pass

    def refresh(self):
        pass

    def skill(self):
        """(module, ctx) of this page's skill."""
        from skills import SkillContext
        sk = next((s for s in self.bot.skill_mgr.skills if s.key == self.SKILL), None)
        return (sk.module, SkillContext(self.bot.skill_mgr, sk, auto=True)) if sk else (None, None)


def yes(parent, text):
    return QMessageBox.question(parent, "Are you sure?", text) == QMessageBox.Yes


# line icons for the sidebar (the same set as the quick wheel)
ICONS = {
    "Home": "M3 11l9-7 9 7v9h-6v-6H9v6H3z", "Reminders": "M6 16v-5a6 6 0 0 1 12 0v5l2 2H4zM10 21h4",
    "Notes": "M5 3h10l4 4v14H5zM14 3v5h5M8 13h8M8 17h6", "To-dos": "M4 5h16v14H4zM8 12l3 3 5-6",
    "Focus timer": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z", "Habits": "M4 12l5 5L20 6",
    "Calendar": "M4 6h16v14H4zM4 10h16M8 3v5M16 3v5", "Routines": "M5 6h10M5 12h14M5 18h8M18 15l3 3-3 3",
    "Shortcuts": "M3 7h7l2 2h9v10H3z", "Scripts": "M8 8l-4 4 4 4M16 8l4 4-4 4", "Clipboard": "M8 4h8v3H8zM6 5H5v16h14V5h-1",
    "Look and voice": "M12 3a9 9 0 1 0 0 18c1.2 0 2-1 1.4-2.2-.6-1.2.2-2.8 1.6-2.8H18a3 3 0 0 0 3-3c0-5-4-10-9-10z",
    "Skills": "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM16.5 13v7M13 16.5h7",
    "Memories": "M9 18h6M10 21h4M12 3a6 6 0 0 0-4 10.5V16h8v-2.5A6 6 0 0 0 12 3z",
    "Play": "M6 9h12a4 4 0 0 1 0 8l-3-2H9l-3 2a4 4 0 0 1 0-8zM8 12v2M7 13h2",
    "Friends & phone": "M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM3 20a6 6 0 0 1 12 0M16 5a3 3 0 0 1 0 6M21 20a6 6 0 0 0-4-5.6",
    "Settings": "M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2",
}
_svgs = {}


def line_icon(key, color):
    k = (key, color)
    if k not in _svgs:
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
               f'stroke-linecap="round" stroke-linejoin="round"><path d="{ICONS[key]}"/></svg>')
        _svgs[k] = QSvgRenderer(QByteArray(svg.encode()))
    return _svgs[k]


def tc(hex_):
    """A colour in the current theme."""
    return QColor(themes.recolor(hex_, themes.name()))


class Switch(QAbstractButton):
    """An on/off switch (a checkbox, drawn as a pill)."""

    def __init__(self, text="", checked=False):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(checked)
        self.setAccessibleName(text)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_Hover)

    def sizeHint(self):
        return QSize(46, 26)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        r = QRectF(1, 1, 44, 24)
        if self.hasFocus():
            p.setPen(QPen(tc("#6ec6ff"), 2))
        else:
            p.setPen(Qt.NoPen)
        p.setBrush(tc("#3a9a61" if on else "#4a5366") if self.underMouse() else tc("#2f7d4f" if on else "#3d4452"))
        p.drawRoundedRect(r, 12, 12)
        p.setPen(Qt.NoPen)
        p.setBrush(tc("#f2f6fa"))
        p.drawEllipse(QPointF(33 if on else 13, 13), 9, 9)


def card(title=""):
    """A rounded panel with a heading; returns (frame, its layout)."""
    f = QFrame()
    f.setObjectName("card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(16, 12, 16, 10)
    lay.setSpacing(0)
    if title:
        h = label(title, "cardh")
        h.setContentsMargins(0, 0, 0, 6)
        lay.addWidget(h)
    return f, lay


def hline():
    f = QFrame()
    f.setObjectName("line")
    return f


def setting(lay, text, about, widget):
    """One row of a card: what it is (and a line about it) on the left, its switch or control on the right."""
    lay.addWidget(hline())
    w = QWidget()
    r = QHBoxLayout(w)
    r.setContentsMargins(0, 8, 0, 8)
    words = QVBoxLayout()
    words.setSpacing(1)
    words.addWidget(label(text, "rowt"))
    if about:
        words.addWidget(label(about, "help"))
    r.addLayout(words, 1)
    if isinstance(widget, (list, tuple)):
        for x in widget:
            r.addWidget(x)
    else:
        r.addWidget(widget)
    lay.addWidget(w)
    return widget


class NavDelegate(QStyledItemDelegate):
    """The sidebar: group headings, then pages with a line icon and a count on the right."""
    HEAD, PAGE, ACTION = 1, 2, 3

    def __init__(self, win):
        super().__init__(win)
        self.win = win

    def sizeHint(self, opt, idx):
        return QSize(180, 28 if idx.data(Qt.UserRole + 1) == self.HEAD else 34)

    def paint(self, p, opt, idx):
        kind, text = idx.data(Qt.UserRole + 1), idx.data(Qt.DisplayRole)
        r = opt.rect
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        f = opt.font
        if kind == self.HEAD:
            f.setPixelSize(12)
            f.setBold(True)
            p.setFont(f)
            p.setPen(tc("#8f98a8"))
            p.drawText(r.adjusted(12, 8, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, text)
            p.restore()
            return
        sel, hover = opt.state & QStyle.State_Selected, opt.state & QStyle.State_MouseOver
        box = QRectF(r.adjusted(2, 1, -2, -1))
        if sel or hover:
            path = QPainterPath()
            path.addRoundedRect(box, 7, 7)
            p.fillPath(path, tc("#1f4a6e") if sel else tc("#2a2f3a"))
            if sel:
                p.setPen(QPen(tc("#3a8fd1"), 1))
                p.drawPath(path)
        ink = tc("#f2f6fa") if sel else tc("#cfd6e4")
        key = idx.data(Qt.UserRole)
        if key in ICONS:
            line_icon(key, ink.name()).render(p, QRectF(r.left() + 12, r.center().y() - 8, 17, 17))
        else:
            p.setPen(ink)
            p.drawText(QRectF(r.left() + 10, r.top(), 22, r.height()), Qt.AlignCenter, idx.data(Qt.UserRole + 2) or "")
        f.setPixelSize(14)
        f.setBold(bool(sel))
        p.setFont(f)
        p.setPen(ink)
        p.drawText(r.adjusted(40, 0, -44, 0), Qt.AlignLeft | Qt.AlignVCenter, text)
        badge = self.win.badges.get(key)
        if badge:
            f.setPixelSize(12)
            f.setBold(False)
            p.setFont(f)
            p.setPen(tc("#8f98a8"))
            p.drawText(r.adjusted(0, 0, -12, 0), Qt.AlignRight | Qt.AlignVCenter, str(badge))
        p.restore()


# ------------------------------------------------------------ home
class HomePage(Page):
    TITLE, ICON, TICKS = "Home", "🏠", True

    def build(self):
        self.level = label(name="big")
        self.bar = QProgressBar()
        self.coins = label()
        for w in (self.level, self.bar, self.coins):
            self.lay.addWidget(w)
        self.lay.addWidget(label("Hats", "h"))
        grid = QGridLayout()
        self.hats = {}
        for i, (key, name, emoji, price) in enumerate([("", "No hat", "🚫", 0)] + pet_core.HATS):
            b = button("", lambda k=key: (self.bot.choose_hat(k), self.refresh()))
            b.setCheckable(True)
            self.hats[key] = (b, name, emoji, price)
            grid.addWidget(b, i // 4, i % 4)
        self.lay.addLayout(grid)
        self.lay.addWidget(label("You earn XP by clicking him, chatting, throwing him, tricks, to-dos, reminders, focus sessions and habits. "
                                 "It's shared with your phone if you share the bot.", "help"))
        self.lay.addWidget(label("Quick", "h"))
        self.lay.addLayout(row(button("💬 Chat", self.win.then(self.bot.toggle_chat), True), button("🎙 Listen now", self.win.then(self.bot.listen_now)),
                               button("📍 Come here", self.win.then(self.bot.come_here)), button("🚀 Open an app…", self.win.then(self.bot.open_app_dialog)), None))
        self.today = label()
        self.lay.addWidget(self.today)
        self.lay.addStretch(1)

    def refresh(self):
        level, into, need, coins = self.bot.pet_status()
        self.level.setText(f"Level {level}")
        self.bar.setMaximum(need)
        self.bar.setValue(into)
        self.bar.setFormat(f"{into} of {need} XP")
        self.coins.setText(f"🪙 {coins} coins")
        worn = self.bot.pet_hat()
        for key, (b, name, emoji, price) in self.hats.items():
            mine = not key or key in self.bot.pet["own"]
            b.setText(f"{emoji} {name}" + ("" if mine else f"\n{price} coins"))
            b.setEnabled(mine or coins >= price)
            b.setChecked(key == worn)
        bits = []
        f = self.bot.focus
        if f:
            bits.append(f"🎯 {'Focusing' if f['phase'] == 'focus' else 'On a break'}: {mins_text(self.bot.focus_left())} left")
        n = len(self.bot.reminders)
        if n:
            r = min(self.bot.reminders, key=lambda r: r["due"])
            bits.append(f"⏰ Next reminder: {r['text']}, {datetime.fromtimestamp(r['due']):%a %I:%M %p}")
        self.today.setText("\n".join(bits))


# ------------------------------------------------------------ reminders
class RemindersPage(Page):
    TITLE, ICON, HELP, TICKS = "Reminders", "⏰", "You can also just say it: \"remind me to call Mom at 5 pm\".", True
    REPEATS = [("Just once", None), ("Every day", "daily"), ("Weekdays", "weekdays"), ("Every week", "weekly")]

    def build(self):
        self.list = QListWidget()
        self.lay.addWidget(self.list, 1)
        self.lay.addLayout(row(None, button("Delete", self.delete)))
        self.lay.addWidget(label("New reminder", "h"))
        self.what = QLineEdit(placeholderText="Remind me to…")
        self.when = QLineEdit(placeholderText="When? 10m, 3:30pm, tomorrow 9am")
        self.repeat = QComboBox()
        self.repeat.addItems([n for n, _ in self.REPEATS])
        self.lay.addWidget(self.what)
        self.lay.addLayout(row((self.when, 1), self.repeat, button("Add", self.add, True)))
        for w in (self.what, self.when):
            w.returnPressed.connect(self.add)
        self.note = label(name="help")
        self.lay.addWidget(self.note)
        self.shown = None

    def refresh(self):
        rem = sorted(self.bot.reminders, key=lambda r: r["due"])
        key = [(r["due"], r["text"], r.get("repeat")) for r in rem]
        if key == self.shown:
            return
        self.shown = key
        self.list.clear()
        for r in rem:
            d = datetime.fromtimestamp(r["due"])
            it = QListWidgetItem(f"{d:%a %b %d, %I:%M %p}   {r['text']}" + (f"   🔁 {describe_repeat(r['repeat'])}" if r.get("repeat") else ""))
            it.setData(Qt.UserRole, (r["due"], r["text"]))
            self.list.addItem(it)
        if not rem:
            it = QListWidgetItem("No reminders yet.")
            it.setFlags(Qt.NoItemFlags)
            self.list.addItem(it)

    def add(self):
        what, when = self.what.text().strip(), self.when.text().strip()
        due = parse_when(when) if when else None
        if not what or not due:
            return self.note.setText("What should I remind you of?" if not what else "I don't understand that time. Try 10m, 1h30m, 3:30pm or tomorrow 9am.")
        rep = self.REPEATS[self.repeat.currentIndex()][1]
        rep = f"weekly:{due.weekday()}" if rep == "weekly" else rep
        if rep == "weekdays" and due.weekday() > 4:
            due = next_due(due, rep, datetime.now())
        self.bot.add_reminder_at(due, what, rep)
        self.what.clear()
        self.when.clear()
        self.note.setText("")
        self.refresh()

    def delete(self):
        it = self.list.currentItem()
        k = it.data(Qt.UserRole) if it else None
        if k:
            self.bot.reminders = [r for r in self.bot.reminders if (r["due"], r["text"]) != tuple(k)]
            self.bot.save_reminders()
            self.refresh()


# ------------------------------------------------------------ focus
class FocusPage(Page):
    TITLE, ICON, TICKS = "Focus timer", "🎯", True
    HELP = "He sits quietly and holds back notifications and email until you're done. Reminders and friends still come through."

    def build(self):
        self.status = label(name="big")
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.sub = label()
        for w in (self.status, self.bar, self.sub):
            self.lay.addWidget(w)
        self.pause = button("Pause", self._pause)
        self.skip = button("Skip the break", lambda: self.do(self.bot.skip_break))
        self.stop = button("Stop", lambda: self.do(self.bot.stop_focus))
        self.lay.addLayout(row(self.pause, self.skip, self.stop, None))
        self.lay.addWidget(label("Start one", "h"))
        self.lay.addLayout(row(*[button(f"{m} min", lambda m=m, b=b: self.do(lambda: self.bot.start_focus(m, b))) for m, b in ((15, 5), (25, 5), (50, 10))],
                               button("4 × 25 min", lambda: self.do(lambda: self.bot.start_focus(25, 5, 4))), None))
        self.mins, self.brk, self.rounds = QSpinBox(minimum=1, maximum=240, value=25), QSpinBox(minimum=0, maximum=60, value=5), QSpinBox(minimum=1, maximum=8, value=1)
        self.what = QLineEdit(placeholderText="On what? (optional)")
        grid = QGridLayout()
        for i, (t, w) in enumerate((("Minutes", self.mins), ("Break", self.brk), ("Rounds", self.rounds))):
            grid.addWidget(label(t), 0, i)
            grid.addWidget(w, 1, i)
        grid.addWidget(label("Working on"), 0, 3)
        grid.addWidget(self.what, 1, 3)
        grid.setColumnStretch(3, 1)
        self.lay.addLayout(grid)
        self.lay.addLayout(row(button("Start focusing", lambda: self.do(lambda: self.bot.start_focus(
            self.mins.value(), self.brk.value(), self.rounds.value(), self.what.text().strip()[:60])), True), None))
        self.note, self.stats = label(), label(name="help")
        self.lay.addWidget(self.note)
        self.lay.addWidget(self.stats)
        self.lay.addStretch(1)

    def do(self, fn):
        self.note.setText(fn())
        self.refresh()

    def _pause(self):
        self.do(self.bot.resume_focus if self.bot.focus and self.bot.focus["left"] is not None else self.bot.pause_focus)

    def refresh(self):
        f = self.bot.focus
        for w in (self.pause, self.stop):
            w.setEnabled(bool(f))
        self.skip.setVisible(bool(f and f["phase"] == "break"))
        self.bar.setVisible(bool(f))
        if f:
            left = self.bot.focus_left()
            total = max(1, (f["mins"] if f["phase"] == "focus" else f["brk"]) * 60)
            self.status.setText(f"{int(left) // 60}:{int(left) % 60:02d}")
            self.bar.setMaximum(int(total))
            self.bar.setValue(int(max(0, total - left)))
            self.pause.setText("Resume" if f["left"] is not None else "Pause")
            self.sub.setText(("Paused. " if f["left"] is not None else "") + ("Focusing" + (f" on {f['what']}" if f["what"] else "") if f["phase"] == "focus" else "On a break")
                             + (f", round {f['round']} of {f['rounds']}" if f["rounds"] > 1 else ""))
        else:
            self.status.setText("Ready")
            self.sub.setText(f"Finishing {self.mins.value()} minutes earns {xp_for(self.mins.value())} XP." if xp_for(self.mins.value()) else "Sessions of 5 minutes or more earn XP.")
        self.stats.setText(self.bot.focus_stats() + "   " + self.bot.focus_stats(True))


# ------------------------------------------------------------ habits
class HabitsPage(Page):
    TITLE, ICON, SKILL, TICKS = "Habits", "✅", "habits", True
    HELP = ("Say \"I drank water\" or press +1. Each one earns XP, and reaching the goal earns more. "
            "Below them: things Bolt has seen you do often on this PC, to make into routines.")

    def build(self):
        self.area = QScrollArea(widgetResizable=True)
        self.lay.addWidget(self.area, 1)
        self.lay.addWidget(label("New habit", "h"))
        self.name = QLineEdit(placeholderText="Name, like water or piano practice")
        self.goal = QSpinBox(minimum=1, maximum=50, value=1)
        self.per = QComboBox()
        self.per.addItems(["a day", "a week"])
        self.lay.addLayout(row((self.name, 1), self.goal, label("times", wrap=False), self.per, button("Add", self.add, True)))
        self.name.returnPressed.connect(self.add)
        self.lay.addLayout(row(*[button(f"{habits_core.emoji(n)} {n}", lambda n=n, g=g: self.add(n, g)) for n, g, _ in habits_core.READY[:5]], None))
        self.note = label()
        self.lay.addWidget(self.note)
        self.shown = None
        self._ideas_at = None
        self._ideas = []

    def habits(self):
        import skills
        return habits_core.Habits(skills.DATA_DIR / "habits.json")

    def ideas(self):
        """Routine ideas, worked out again only when something new was seen (refresh runs every second)."""
        w = getattr(self.bot, "habit_watch", None)
        if w is None or not self.bot.cfg.get("habit_watch"):
            return []
        at = (len(w.data["ev"]), len(w.data["no"]))
        if at != self._ideas_at:
            self._ideas_at, self._ideas = at, w.suggestions()[:5]
        return self._ideas

    def refresh(self, force=False):
        with habits_core._lock:
            hs = self.habits()
        b = self.bot
        log = getattr(b, "day_log", None)
        streak = log.streak() if log else 0
        today = log.bits() if log else []
        on = bool(b.cfg.get("habit_watch"))
        ideas = self.ideas()
        seen = b.habit_watch.count() if on and hasattr(b, "habit_watch") else (0, 0)
        key = [hs.line(k) for k in hs.h] + [streak, today, on, [s["key"] for s in ideas], seen]
        if key == self.shown and not force:
            return
        self.shown = key
        inner = QWidget()
        inner.setObjectName("inner")
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 6, 0)

        # your streak and today
        if log:
            import day_log
            nxt = next((n for n in sorted(day_log.MILESTONES) if n > streak), None)
            top = (f"🔥 <b>{streak} day{'s' * (streak != 1)} in a row</b>" + (f"  ·  {nxt - streak} more for a bonus" if nxt else "")
                   if streak else "🔥 No streak yet: a focus session, a reminder ticked off, a habit or a note starts one.")
            lay.addWidget(label(top, "rowt"))
            lay.addWidget(label("Today: " + (day_log.join(today) if today else "nothing ticked off yet") + ".", "help"))
            lay.addWidget(hline())

        lay.addWidget(label("Your habits", "h"))
        for k, h in hs.h.items():
            bar = QProgressBar()
            bar.setMaximum(h["goal"])
            bar.setValue(min(h["goal"], hs.count(k)))
            bar.setTextVisible(False)
            bar.setFixedWidth(110)
            s = hs.streak(k)
            unit = "day" if h["per"] == "day" else "week"
            text = label(f"{habits_core.emoji(k)} <b>{k}</b>  {hs.count(k)}/{h['goal']} {'today' if unit == 'day' else 'this week'}" + (f"  🔥 {s} {unit}{'s' * (s != 1)}" if s else ""), wrap=False)
            lay.addLayout(row((text, 1), bar, button("+1", lambda k=k: self.log(k, 1), True), button("−1", lambda k=k: self.log(k, -1)),
                              button("Goal…", lambda k=k, h=h: self.set_goal(k, h)), button("✕", lambda k=k: self.drop(k), tip="Stop tracking")))
        if not hs.h:
            lay.addWidget(label("Nothing tracked yet. Add one below.", "help"))

        # the ones Bolt spotted on this PC
        if hasattr(b, "habit_watch"):
            lay.addSpacing(10)
            lay.addWidget(label("Habits Bolt spotted", "h"))
            sw = setting(lay, "Spot things I do often", "Which apps you open and when, to suggest routines. "
                         "Only on this PC: app names and times, never titles or anything you type", Switch("Spot things I do often", on))
            sw.toggled.connect(self.spotting)
            if on:
                for s in ideas:
                    t = label(s["text"])
                    lay.addLayout(row((t, 1), button("Make it", lambda s=s: self.make(s), True),
                                      button("Not this", lambda s=s: (b.no_habit(s), self.refresh(True)))))
                if not ideas:
                    lay.addWidget(label(f"No routine ideas yet: I've seen {seen[0]} app{'s' * (seen[0] != 1)} opened over {seen[1]} "
                                        f"day{'s' * (seen[1] != 1)}. Give it a few days.", "help"))
                lay.addLayout(row(None, button("Forget what you've seen", self.forget)))
            else:
                lay.addWidget(label("Turn it on and after a few days I'll suggest routines, like opening Spotify at 9 on weekdays.", "help"))
        lay.addStretch(1)
        self.area.setWidget(inner)
        self.win.reskin()

    def spotting(self, on):
        self.bot.cfg["habit_watch"] = bool(on)
        self.bot.skill_mgr.save_config(self.bot.cfg)
        self.note.setText("👀 Watching for things you do often." if on else "Stopped. \"Forget what you've seen\" wipes it too.")
        QTimer.singleShot(0, lambda: self.refresh(True))

    def make(self, s):
        try:
            name = self.bot.make_habit_routine(s)
            self.note.setText(f"✅ Made a routine called \"{name}\". Change it on the Routines page.")
        except Exception as e:
            self.note.setText(f"I couldn't make it: {e}")
        self.refresh(True)

    def forget(self):
        if yes(self, "Forget which apps I've seen you open, and your time in each?"):
            self.bot.habit_watch.forget()
            self.note.setText("🧹 Forgotten.")
            self.refresh(True)

    def change(self, fn):
        with habits_core._lock:
            hs = self.habits()
            r = fn(hs)
            hs.save()
        self.refresh()
        return r

    def log(self, k, n):
        r = self.change(lambda hs: hs.log(k, n) if k in hs.h else None)
        if r:
            self.bot.add_xp(r[1], wait=2)
            self.note.setText((f"{k.capitalize()}: goal reached! " if r[2] else "") + (f"+{r[1]} XP" if r[1] else ""))

    def add(self, name=None, goal=None):
        n, g = name or self.name.text(), goal or self.goal.value()
        if not n.strip():
            return self.note.setText("Give it a name first.")
        k = self.change(lambda hs: hs.add(n, g, "day" if name or self.per.currentIndex() == 0 else "week") if not name or name not in hs.h else name)
        self.note.setText(f"Tracking {k}. Say \"log {k}\" or press +1." if k else "Use a short name (and 40 habits at most).")
        if k and not name:
            self.name.clear()

    def set_goal(self, k, h):
        n, ok = QInputDialog.getInt(self, "Goal", f"How many times a {h['per']} for {k}?", h["goal"], 1, 50)
        if ok:
            self.change(lambda hs: hs.add(k, n, h["per"]) if k in hs.h else None)

    def drop(self, k):
        if yes(self, f"Stop tracking {k}? Its history goes too."):
            self.change(lambda hs: hs.h.pop(k, None))


# ------------------------------------------------------------ routines
class RoutinesPage(Page):
    TITLE, ICON, SKILL = "Routines", "📋", "routines"
    HELP = ("Several things in one go. Say the routine's name to run it, or let it start by itself. "
            "A step is anything you'd ask him to do, or an action: a program, Home Assistant, a website, a webhook…")
    QUICK = ["what's the date", "what's the weather", "will it rain tomorrow", "today's reminders", "tomorrow's reminders", "to-do list",
             "shopping list", "my habits", "what's on my calendar today", "check my clipboard", "lock my pc", "turn off the lights", "set the volume to 30", "pause the music", "dance", "wait 5 seconds",
             "focus for 25 minutes"]

    def build(self):
        self.QUICK = [q for q in self.QUICK if q != "check my clipboard"]
        self.names = QListWidget()
        self.names.currentTextChanged.connect(lambda _: self.fill_steps())
        self.steps = QListWidget()
        left, right = QVBoxLayout(), QVBoxLayout()
        left.addWidget(label("Routines", "h"))
        left.addWidget(self.names, 1)
        left.addLayout(row(button("New…", self.new, True), button("▶ Run", self.run)))
        left.addLayout(row(button("Delete / reset", self.delete)))
        self.head = label("Steps", "h")
        right.addWidget(self.head)
        right.addWidget(self.steps, 1)
        right.addLayout(row(button("▲", lambda: self.move(-1)), button("▼", lambda: self.move(1)), button("Remove step", self.remove), None))
        self.step = QComboBox(editable=True)
        self.step.setInsertPolicy(QComboBox.NoInsert)
        self.step.lineEdit().setPlaceholderText("Pick a step, or type anything you'd ask him")
        self.step.lineEdit().returnPressed.connect(self.add)
        right.addLayout(row((self.step, 1), button("Add step", self.add, True),
                            button("+ Action…", self.add_action, tip="Run a program, Home Assistant, open a website, a webhook…")))
        self.steps.itemDoubleClicked.connect(lambda _: self.edit_action())
        right.addWidget(label("Starts by itself", "h"))
        self.trigs = QListWidget()
        self.trigs.setMaximumHeight(96)
        self.trigs.itemDoubleClicked.connect(lambda _: self.edit_trigger())
        right.addWidget(self.trigs)
        right.addLayout(row(button("+ Trigger…", self.add_trigger), button("Change…", self.edit_trigger),
                            button("Remove", self.remove_trigger), None))
        self.allow = QCheckBox("Allow programs, Home Assistant changes and webhooks when it starts by itself or from my phone")
        self.allow.setToolTip("Off: those steps only run when you start the routine here (and said yes to them once).")
        self.allow.clicked.connect(self.set_allow)
        right.addWidget(self.allow)
        box = QHBoxLayout()
        box.addLayout(left, 2)
        box.addLayout(right, 3)
        self.lay.addLayout(box, 1)
        self.auto_on = QCheckBox("Let routines start by themselves (times, unlocking the PC, my phone, plugins…)")
        self.auto_on.setChecked(bool(self.bot.cfg.get("routine_triggers_on", True)))
        self.auto_on.clicked.connect(self.set_auto_on)
        self.lay.addWidget(self.auto_on)
        self.note = label()
        self.lay.addWidget(self.note)

    def data(self):
        mod, ctx = self.skill()
        return mod.load(ctx) if mod else {}

    def save(self, data):
        mod, ctx = self.skill()
        mod._save(ctx, data)

    def refresh(self, pick=None):
        pick = pick or (self.names.currentItem().text() if self.names.currentItem() else None)
        data = self.data()
        self.names.blockSignals(True)
        self.names.clear()
        self.names.addItems(list(data))
        self.names.setCurrentRow(max(0, list(data).index(pick)) if pick in data else 0)
        self.names.blockSignals(False)
        self.step.clear()
        stuff = []
        page = self.win.pages.get("Shortcuts")
        if page:
            stuff = [f"open {k}" for k in page.data()]
        page = self.win.pages.get("Scripts")
        if page and page.skill()[0]:
            stuff = [f"run {k}" for k in page.data()] + stuff
        self.step.addItems(self.QUICK + stuff + [f"open {a['name']}" for a in self.bot.apps])
        self.step.setCurrentIndex(-1)
        self.fill_steps()

    def current(self):
        it = self.names.currentItem()
        return it.text() if it else None

    def fill_steps(self):
        import routine_actions
        import routine_triggers
        k = self.current()
        self.head.setText(f"Steps of \"{k}\"" if k else "Steps")
        self.steps.clear()
        self.steps.addItems([routine_actions.label(x) for x in self.data().get(k, [])])
        mod, ctx = self.skill()
        meta = routine_triggers.of(ctx.data_dir, k) if (k and ctx) else {"auto": False, "triggers": []}
        self.trigs.clear()
        self.trigs.addItems([routine_triggers.describe(t, self._phone_name) for t in meta["triggers"]] or [])
        if not meta["triggers"]:
            self.trigs.addItem("Only when you ask (say its name or press ▶ Run)")
        self.allow.setEnabled(bool(k))
        self.allow.setChecked(bool(meta["auto"]))

    def _phone_name(self, fid):
        return self.bot.link.display(fid)

    # ---- actions
    def add_action(self, old=None, at=None):
        from routine_dialogs import ActionDialog
        import routine_actions
        k = self.current()
        mod, _ = self.skill()
        if not k:
            return self.note.setText("Make a routine first, with New…")
        if old is None and len(self.data().get(k, [])) >= mod.MAX_STEPS:
            return self.note.setText(f"That's the most steps a routine can have ({mod.MAX_STEPS}).")
        ents = []
        ha = getattr(self.bot, "ha", None)
        if ha and ha.ready() and ha._states:
            ents = [x["entity_id"] for x in ha._states if isinstance(x, dict) and x.get("entity_id")]
        d = ActionDialog(self, old, routines=[n for n in self.data() if n != k], entities=ents,
                         plugin_actions=routine_actions.plugin_actions(self.bot.skill_mgr))
        if not d.exec() or not d.result_value:
            return
        v = d.result_value
        if at is None:
            self.change(lambda s: s.append(v), self.steps.count())
        else:
            self.change(lambda s: s.__setitem__(at, v), at)
        if routine_actions.gated(v) and not v.get("ok"):
            self.note.setText("Added. It changes things, so he'll ask you the first time it runs.")
        if ha and ha.ready() and not ha._states:
            threading.Thread(target=lambda: ha.states(), daemon=True).start()    # for the entity list next time

    def edit_action(self):
        i, k = self.steps.currentRow(), self.current()
        steps = self.data().get(k, [])
        if 0 <= i < len(steps) and isinstance(steps[i], dict):
            self.add_action(steps[i], i)

    # ---- triggers
    def _meta(self):
        import routine_triggers
        mod, ctx = self.skill()
        return routine_triggers, ctx.data_dir

    def add_trigger(self, at=None):
        from routine_dialogs import TriggerDialog
        rt, folder = self._meta()
        k = self.current()
        if not k:
            return self.note.setText("Make a routine first, with New…")
        ts = rt.of(folder, k)["triggers"]
        if at is None and len(ts) >= rt.MAX_TRIGGERS:
            return self.note.setText(f"That's the most a routine can have ({rt.MAX_TRIGGERS}).")
        phones = [(fid, self.bot.link.display(fid)) for fid, f in self.bot.link.friends.items() if f.get("share")]
        events = []
        for sk in list(self.bot.skill_mgr.plugins.running.values()):
            had = getattr(sk.module, "EVENTS", None)
            for name, text in (had.items() if isinstance(had, dict) else []):
                events.append((f"{sk.key}:{name}", str(text)[:60]))
        d = TriggerDialog(self, ts[at] if at is not None else None, phones=phones, events=events)
        if not d.exec() or not d.result_value:
            return
        if at is None:
            ts.append(d.result_value)
        else:
            ts[at] = d.result_value
        rt.put(folder, k, triggers=ts)
        self.fill_steps()
        if not self.bot.cfg.get("routine_triggers_on", True):
            self.note.setText("Saved. Routines starting by themselves is off: tick it below to let them.")

    def edit_trigger(self):
        rt, folder = self._meta()
        i = self.trigs.currentRow()
        if 0 <= i < len(rt.of(folder, self.current())["triggers"]):
            self.add_trigger(i)

    def remove_trigger(self):
        rt, folder = self._meta()
        k, i = self.current(), self.trigs.currentRow()
        ts = rt.of(folder, k)["triggers"]
        if 0 <= i < len(ts):
            ts.pop(i)
            rt.put(folder, k, triggers=ts)
            self.fill_steps()

    def set_allow(self, on):
        rt, folder = self._meta()
        k = self.current()
        if not k:
            return
        if on and not yes(self, f"Let \"{k}\" run programs, Home Assistant changes, POST webhooks and plugin actions when it starts by "
                                "itself or from your phone? (Each one still needs a yes from you the first time.)"):
            return self.allow.setChecked(False)
        rt.put(folder, k, auto=on)

    def set_auto_on(self, on):
        self.bot.cfg["routine_triggers_on"] = bool(on)
        self.bot.skill_mgr.save_config(self.bot.cfg)

    def change(self, fn, pick=None):
        k, data = self.current(), self.data()
        if k not in data:
            return
        fn(data[k])
        self.save(data)
        self.fill_steps()
        if pick is not None:
            self.steps.setCurrentRow(pick)

    def add(self):
        t = self.step.currentText().strip()
        if not t:
            return
        mod, _ = self.skill()
        if len(self.data().get(self.current(), [])) >= mod.MAX_STEPS:
            return self.note.setText(f"That's the most steps a routine can have ({mod.MAX_STEPS}).")
        self.change(lambda s: s.append(t[:200]), self.steps.count())
        self.step.setCurrentIndex(-1)
        self.step.clearEditText()

    def remove(self):
        i = self.steps.currentRow()
        if i >= 0:
            self.change(lambda s: s.pop(i), min(i, self.steps.count() - 2))

    def move(self, by):
        i = self.steps.currentRow()
        if i >= 0 and 0 <= i + by < self.steps.count():
            self.change(lambda s: s.insert(i + by, s.pop(i)), i + by)

    def new(self):
        name, ok = QInputDialog.getText(self, "New routine", "What will you say to run it? (like \"movie time\")")
        mod, _ = self.skill()
        n = mod.norm(name) if ok else ""
        if not n:
            return
        data = self.data()
        if len(n) > 40 or n in data:
            return self.note.setText("That name is too long." if len(n) > 40 else f"You already have {n}.")
        data[n] = []
        self.save(data)
        self.refresh(n)
        self.note.setText(f"Made \"{n}\". Now add its steps.")

    def delete(self):
        k = self.current()
        mod, _ = self.skill()
        if not k:
            return
        ready = k in mod.READY_MADE
        if not yes(self, f"Put {k} back to how it started?" if ready else f"Delete the routine {k}?"):
            return
        data = self.data()
        data.pop(k, None)
        if ready:
            data[k] = list(mod.READY_MADE[k])
        self.save(data)
        import routine_triggers
        routine_triggers.forget(self.skill()[1].data_dir, k)
        self.refresh(k if ready else None)

    def run(self):
        import routine_actions
        k = self.current()
        mod, ctx = self.skill()
        if not k or not mod:
            return
        new = mod.pending(k, self.data(), ctx)
        if new and not yes(self, f"{k} will do this for the first time (or it's changed since):\n\n"
                                 + "\n".join(routine_actions.label(s) for s in new) + "\n\nGo ahead?"):
            return
        if new:
            mod.approve_all(k, ctx)

        def work():
            try:
                r = mod.run_steps(k, mod.load(ctx), ctx, how="pc")
            except Exception as e:
                r = f"That didn't work: {e}"
            self.bot.skill_mgr.plugins.action(skill=self.SKILL, text=f"run {k}", reply=str(r or ""), source="menu")
            self.win.answered.emit(self.note.setText, str(r or "Done."))
        threading.Thread(target=work, daemon=True).start()
        self.note.setText("Running…")


# ------------------------------------------------------------ shortcuts
class ShortcutsPage(Page):
    TITLE, ICON, SKILL = "Shortcuts", "📂", "my_stuff"
    HELP = "Open my stuff: your own names for apps, websites, folders and files. Say \"open work mode\", or just \"work mode\"."

    def build(self):
        self.names = QListWidget()
        self.names.currentTextChanged.connect(lambda _: self.fill_items())
        self.items = QListWidget()
        left, right = QVBoxLayout(), QVBoxLayout()
        left.addWidget(label("Names", "h"))
        left.addWidget(self.names, 1)
        left.addLayout(row(button("New…", self.new, True), button("▶ Open", self.open)))
        left.addLayout(row(button("Delete", self.delete)))
        self.head = label("Opens", "h")
        right.addWidget(self.head)
        right.addWidget(self.items, 1)
        right.addLayout(row(button("+ App…", self.add_app), button("+ Website…", self.add_site), button("+ File…", lambda: self.add_path(True)),
                            button("+ Folder…", lambda: self.add_path(False)), None, button("Remove", self.remove)))
        box = QHBoxLayout()
        box.addLayout(left, 2)
        box.addLayout(right, 3)
        self.lay.addLayout(box, 1)
        self.note = label()
        self.lay.addWidget(self.note)

    data, save = RoutinesPage.data, RoutinesPage.save

    current = RoutinesPage.current

    def refresh(self, pick=None):
        pick = pick or self.current()
        data = self.data()
        self.names.blockSignals(True)
        self.names.clear()
        self.names.addItems(list(data))
        self.names.setCurrentRow(list(data).index(pick) if pick in data else 0)
        self.names.blockSignals(False)
        self.fill_items()

    def fill_items(self):
        k = self.current()
        self.head.setText(f"\"{k}\" opens" if k else "Make a name first")
        self.items.clear()
        icons = {"app": "🚀", "url": "🌐", "path": "📁", "name": "📌"}
        for x in self.data().get(k, []):
            it = QListWidgetItem(f"{icons.get(x.get('kind'), '')}  {x.get('v', '')}")
            it.setToolTip(str(x.get("v", "")))
            self.items.addItem(it)

    def new(self):
        name, ok = QInputDialog.getText(self, "New shortcut", "What will you call it? (like \"work mode\" or \"game folder\")")
        mod, _ = self.skill()
        n = mod.norm(name) if ok else ""
        if not n:
            return
        data = self.data()
        if len(n) > 40 or n in data:
            return self.note.setText("That name is too long." if len(n) > 40 else f"You already have {n}.")
        data[n] = []
        self.save(data)
        self.refresh(n)
        self.note.setText(f"Now add what \"{n}\" opens.")

    def put(self, *xs):
        k, data = self.current(), self.data()
        mod, _ = self.skill()
        if k not in data:
            return self.note.setText("Make a name first, with New…")
        data[k] = (data[k] + [x for x in xs if x not in data[k]])[:mod.MAX]
        self.save(data)
        self.fill_items()
        self.note.setText("")

    def add_app(self):
        if self.current() is None:
            return self.note.setText("Make a name first, with New…")
        apps = [a["name"] for a in self.bot.apps]
        if not apps:
            return self.note.setText("I'm still reading your Start menu. Try again in a moment.")
        name, ok = QInputDialog.getItem(self, "Add an app", "Which app? (type to search)", apps, 0, True)
        if not ok or not name.strip():
            return
        import apps as applib
        app = next((a for a in self.bot.apps if a["name"] == name), None) or applib.find_app(name, self.bot.apps)
        self.put({"kind": "app", "v": app["name"]}) if app else self.note.setText(f"I couldn't find {name}.")

    def add_site(self):
        if self.current() is None:
            return self.note.setText("Make a name first, with New…")
        url, ok = QInputDialog.getText(self, "Add a website", "Address, like github.com")
        mod, _ = self.skill()
        url = url.strip()
        if not ok or not url:
            return
        if not re.match(r"^https?://", url, re.I):
            url = "https://" + url
        self.put({"kind": "url", "v": url}) if mod.URL.match(url) and "." in url else self.note.setText("That doesn't look like a web address.")

    def add_path(self, file):
        if self.current() is None:
            return self.note.setText("Make a name first, with New…")
        paths = QFileDialog.getOpenFileNames(self, "Add files")[0] if file else [QFileDialog.getExistingDirectory(self, "Add a folder")]
        self.put(*[{"kind": "path", "v": os.path.normpath(p)} for p in paths if p])

    def remove(self):
        k, i, data = self.current(), self.items.currentRow(), self.data()
        if k in data and 0 <= i < len(data[k]):
            data[k].pop(i)
            self.save(data)
            self.fill_items()

    def delete(self):
        k = self.current()
        if k and yes(self, f"Delete the shortcut {k}? (What it opens isn't touched.)"):
            data = self.data()
            data.pop(k, None)
            self.save(data)
            self.refresh()

    def open(self):
        k = self.current()
        if k:
            self.win.ask(self.SKILL, f"open {k}", self.note.setText)


# ------------------------------------------------------------ scripts
class ScriptsPage(Page):
    TITLE, ICON, SKILL = "Scripts", "📜", "scripts"
    HELP = ("Your own scripts (.bat, .cmd or .ps1), run by name: \"run backup\". Only ones you add here can run. "
            "Add ones you trust: a script can do anything you can do on this PC.")

    def build(self):
        self.names = QListWidget()
        self.names.currentTextChanged.connect(lambda _: self.fill())
        self.lay.addWidget(self.names, 1)
        self.about = label()
        self.lay.addWidget(self.about)
        self.ask_first = QCheckBox("Ask me before running it (routines never ask)")
        self.ask_first.clicked.connect(lambda on: self.set_flag("ask", on))
        self.lay.addWidget(self.ask_first)
        self.phone = QCheckBox("📱 Routines on my phone may run it")
        self.phone.setToolTip("For a phone you've ticked \"Let it start things here\" for in Bot friends.")
        self.phone.clicked.connect(lambda on: self.set_flag("phone", on))
        self.lay.addWidget(self.phone)
        self.lay.addLayout(row(button("Add a script…", self.new, True), button("▶ Run", self.run), button("Add to a routine…", self.to_routine), button("Its folder", self.folder), None, button("Remove", self.drop)))
        self.note = label()
        self.lay.addWidget(self.note)

    def data(self):
        mod, ctx = self.skill()
        return mod.load(ctx)

    def current(self):
        it = self.names.currentItem()
        return it.text() if it else None

    def refresh(self, pick=None):
        pick, data = pick or self.current(), self.data()
        self.names.blockSignals(True)
        self.names.clear()
        self.names.addItems(list(data))
        self.names.setCurrentRow(list(data).index(pick) if pick in data else 0)
        self.names.blockSignals(False)
        self.fill()

    def fill(self):
        mod, _ = self.skill()
        s = self.data().get(self.current())
        self.ask_first.setEnabled(bool(s))
        self.ask_first.setChecked(bool(s and s.get("ask", True)))
        self.phone.setEnabled(bool(s))
        self.phone.setChecked(bool(s and s.get("phone")))
        if not s:
            return self.about.setText("No scripts yet.")
        bad = mod.problem(s["path"])
        self.about.setText(s["path"] + (f"\n⚠ {bad}" if bad else "\n⚠ It has changed since you added it. He'll ask before running it." if mod.changed(s) else ""))

    def new(self):
        path = QFileDialog.getOpenFileName(self, "Add a script", "", "Scripts (*.bat *.cmd *.ps1)")[0]
        if not path:
            return
        mod, ctx = self.skill()
        name, ok = QInputDialog.getText(self, "Its name", "What will you call it? (like \"backup\")",
                                        text=mod.norm(os.path.splitext(os.path.basename(path))[0].replace("_", " ")))
        if not ok:
            return
        bad = mod.add(ctx, name, path)
        self.refresh(None if bad else re.sub(r"\s+script$", "", mod.norm(name)))
        self.note.setText(bad or f"Added. Say \"run {self.current()}\".")

    def set_flag(self, key, on):
        mod, ctx = self.skill()
        k, data = self.current(), self.data()
        if k in data:
            data[k][key] = bool(on)
            mod._save(ctx, data)

    def to_routine(self):
        k, page = self.current(), self.win.pages["Routines"]
        mod, _ = page.skill()
        if not k or not mod:
            return
        data = page.data()
        name, ok = QInputDialog.getItem(self, "Add to a routine", f"Which routine should run {k}?", list(data), 0, False)
        if not ok or name not in data:
            return
        if len(data[name]) >= mod.MAX_STEPS:
            return self.note.setText(f"That's the most steps a routine can have ({mod.MAX_STEPS}).")
        data[name].append(f"run {k}")
        page.save(data)
        self.note.setText(f"\"{name}\" runs {k} now.")

    def run(self):
        mod, ctx = self.skill()
        k = self.current()
        s = self.data().get(k)
        if not s:
            return
        new = not mod.problem(s["path"]) and mod.changed(s)
        if not new or yes(self, f"{k} has changed since you last said it was okay. Run it anyway?"):
            self.note.setText(mod.start(k, ctx, okay=new))
            self.fill()

    def folder(self):
        s = self.data().get(self.current())
        if s and os.path.isdir(os.path.dirname(s["path"])):
            os.startfile(os.path.dirname(s["path"]))

    def drop(self):
        mod, ctx = self.skill()
        k, data = self.current(), self.data()
        if k in data and yes(self, f"Remove {k} from this list? (The file isn't touched.)"):
            data.pop(k)
            mod._save(ctx, data)
            self.refresh()


# ------------------------------------------------------------ calendar
class CalendarPage(Page):
    TITLE, ICON, SKILL, TICKS = "Calendar", "📅", "calendar", True
    HELP = ("Ask \"what's next today?\", and he'll tell you before a meeting. He only reads it. Paste your calendar's private link:\n"
            "Google: calendar.google.com → Settings → your calendar → Integrate calendar → Secret address in iCal format.\n"
            "Outlook: Settings → Calendar → Shared calendars → Publish a calendar → the ICS link.\n"
            "Treat the link like a password. It's kept in Windows Credential Manager and never shown again.")

    def build(self):
        self.name = QLineEdit(placeholderText="Name, like Work")
        self.name.setMaximumWidth(160)
        self.link = QLineEdit(placeholderText="Paste the link here")
        self.link.setEchoMode(QLineEdit.Password)
        self.link.returnPressed.connect(self.add)
        self.lay.addLayout(row(self.name, (self.link, 1), button("Add", self.add, True)))
        self.list = QListWidget()
        self.list.setMaximumHeight(110)
        self.lay.addWidget(self.list)
        self.before = QSpinBox(minimum=0, maximum=60, suffix=" minutes before (0 = don't)")
        self.before.setValue(self.bot.calendar_minutes())
        self.before.valueChanged.connect(self.bot.set_calendar_minutes)
        self.lay.addLayout(row(label("Tell me about meetings", wrap=False), self.before, None, button("Check now", self.check), button("Remove", self.drop)))
        self.lay.addWidget(label("Coming up", "h"))
        self.ahead = QListWidget()
        self.lay.addWidget(self.ahead, 1)
        self.note = label()
        self.lay.addWidget(self.note)
        self.was = None

    def refresh(self):
        cals = [(c["id"], c.get("name") or "Calendar", self.bot.cal_status.get(c["id"], "checking…")) for c in self.bot.calendars()]
        now, ahead = time.time(), []
        for e in list(self.bot.cal_ahead):
            if e["end"] > now or e["start"] > now:
                d = datetime.fromtimestamp(e["start"])
                at = "all day" if e["all"] else d.strftime("%I:%M %p").lstrip("0")
                ahead.append(f"{d:%a} {d.day} {d:%b}, {at}:  {e['title']}" + (f"  ({e['where'][:60]})" if e["where"] else ""))
        if (cals, ahead) == self.was:
            return
        self.was, pick = (cals, ahead), self.list.currentRow()
        self.list.clear()
        for cid, name, status in cals:
            it = QListWidgetItem(f"{name}   {status}")
            it.setData(Qt.UserRole, cid)
            self.list.addItem(it)
        self.list.setCurrentRow(min(max(0, pick), self.list.count() - 1))
        self.ahead.clear()
        self.ahead.addItems(ahead[:60] or (["Nothing in the next 7 days."] if cals else []))

    def add(self):
        if not self.link.text().strip():
            return self.note.setText("Paste the link first.")
        bad = self.bot.add_calendar(self.name.text(), self.link.text())
        self.note.setText(bad or "Added. Having a look at it now…")
        if not bad:
            self.link.clear()
            self.name.clear()
        self.refresh()

    def check(self):
        self.note.setText("")
        self.bot.refresh_calendars()

    def drop(self):
        it = self.list.currentItem()
        if it and yes(self, "Remove this calendar? Its link is deleted from this PC. (The calendar itself isn't touched.)"):
            self.bot.remove_calendar(it.data(Qt.UserRole))
            self.refresh()


# ------------------------------------------------------------ clipboard
class ClipboardPage(Page):
    TITLE, ICON, SKILL = "Clipboard", "📎", "clipboard"
    HELP = "Copy some text anywhere, then press a button. Rewritten text goes back on your clipboard, ready to paste."
    ASK = [("Summarize", "summarize what I copied"), ("Explain", "explain what I copied"), ("Read it", "read my clipboard"), ("Count words", "how many words did I copy")]
    EDIT = [("Fix spelling", "fix the spelling of what I copied"), ("Shorten", "shorten what I copied"), ("Friendlier", "make what I copied more friendly"),
            ("More formal", "make what I copied more formal"), ("Bullet list", "turn what I copied into bullet points"), ("Write a reply", "reply to what I copied"),
            ("ALL CAPS", "make what I copied all caps"), ("lower case", "make what I copied lower case")]

    def build(self):
        self.lay.addWidget(label("Ask about it", "h"))
        self.lay.addLayout(row(*[button(n, lambda t=t: self.go(t)) for n, t in self.ASK], None))
        self.lay.addWidget(label("Change it", "h"))
        grid = QGridLayout()
        for i, (n, t) in enumerate(self.EDIT):
            grid.addWidget(button(n, lambda t=t: self.go(t)), i // 4, i % 4)
        self.lay.addLayout(grid)
        self.lang = QComboBox(editable=True)
        self.lang.addItems(["Spanish", "French", "German", "Italian", "Portuguese", "Japanese", "Korean", "Chinese", "English"])
        self.own = QLineEdit(placeholderText="Or say what to do with it, like: make it sound excited")
        self.own.returnPressed.connect(self.custom)
        self.lay.addLayout(row(label("Translate to", wrap=False), self.lang, button("Translate", lambda: self.go(f"translate what I copied to {self.lang.currentText().strip()[:30]}")), None))
        self.lay.addLayout(row((self.own, 1), button("Do it", self.custom, True)))
        self.out = QTextEdit(readOnly=True)
        self.lay.addWidget(self.out, 1)
        self.lay.addLayout(row(button("↩ Undo", lambda: self.go("undo the clipboard")), button("Clear clipboard", lambda: self.go("clear my clipboard")), None))

    def custom(self):
        t = self.own.text().strip().rstrip(".!?")
        if t:
            t = re.sub(r"\b(?:it|this|that)\b", "what I copied", t, count=1, flags=re.I)
            self.go((t if "what I copied" in t else f"{t} what I copied")[:190])

    def go(self, text):
        self.out.setPlainText("Working on it…")
        self.win.ask(self.SKILL, text, self.out.setPlainText)


# ------------------------------------------------------------ skills
class SkillsPage(Page):
    TITLE, ICON = "Skills", "🧩"
    HELP = ("What he can do besides chat, and the plugins you've added (marked 🧩). Untick one to turn it off; it saves at once. "
            "Plugins are kept in your own folder, so updating Bolt leaves them alone.")

    def build(self):
        self.list = QListWidget()
        self.list.currentItemChanged.connect(lambda *_: self.show_skill())
        self.list.itemChanged.connect(self.toggled)
        self.name, self.about = label(name="title"), label()
        self.phone = QCheckBox("📱 Also works from my phone")
        self.phone.setToolTip("For a phone you've ticked \"Let it use my skills\" for in Bot friends.")
        self.phone.clicked.connect(self.set_phone)
        self.page_btn = button("Open its page", self.open_page, True)
        self.examples = QListWidget()
        self.examples.setWordWrap(True)
        self.examples.itemClicked.connect(lambda it: self.try_it(it.text()) if it.data(Qt.UserRole) else None)
        right = QVBoxLayout()
        right.addWidget(self.name)
        right.addWidget(self.about)
        right.addWidget(self.phone)
        self.set_btn = button("⚙ Settings…", self.open_settings, True)
        right.addLayout(row(self.page_btn, self.set_btn, None))
        self.say_head = label("Things to say", "h")
        right.addWidget(self.say_head)
        right.addWidget(self.examples, 1)
        right.addWidget(label("Click one to put it in the chat box. Nothing happens until you press Enter.", "help"))
        box = QHBoxLayout()
        box.addWidget(self.list, 2)
        box.addLayout(right, 3)
        self.lay.addLayout(box, 1)
        self.lay.addLayout(row(button("Add a plugin…", self.add_plugin, True), button("Open folder", self.open_folder), None))
        self.lay.addLayout(row(button("Reload skills", self.reload), button("Copy guide for an AI", self.copy_guide, tip="Paste it to Grok, ChatGPT or Claude so it knows how to write a plugin for Bolt."), None))
        self.note = label("Want an AI to make one? Press Copy guide for an AI, paste it there, and say what you want. Then Add a plugin…", "help")
        self.lay.addWidget(self.note)

    def key(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def sk(self):
        return next((s for s in self.bot.skill_mgr.skills if s.key == self.key()), None)

    def refresh(self):
        pick, mgr = self.key(), self.bot.skill_mgr
        self.list.blockSignals(True)
        self.list.clear()
        for s in sorted(mgr.skills, key=lambda s: s.name.lower()):
            it = QListWidgetItem(("🧩 " if s.mine else "") + s.name)
            it.setData(Qt.UserRole, s.key)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if mgr.enabled(s) else Qt.Unchecked)
            self.list.addItem(it)
        for key in mgr.errors:
            it = QListWidgetItem(f"⚠ {key}.py didn't load")
            it.setData(Qt.UserRole, key)
            self.list.addItem(it)
        keys = [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]
        self.list.setCurrentRow(keys.index(pick) if pick in keys else 0)
        self.list.blockSignals(False)
        self.show_skill()

    def my_page(self):
        for sk, title, area in self.win.plugin_pages:
            if sk.key == self.key():
                return title
        return next((p.TITLE for p in self.win.pages.values() if p.SKILL and p.SKILL == self.key()), "Focus timer" if self.key() == "focus" else None)

    def show_skill(self):
        s, key = self.sk(), self.key()
        self.examples.clear()
        for w in (self.phone, self.say_head, self.examples):
            w.setVisible(bool(s))
        self.page_btn.setVisible(bool(s and self.my_page()))
        self.set_btn.setVisible(bool(s and s.settings))
        if not s:
            self.name.setText(f"{key}.py" if key else "")
            return self.about.setText(self.bot.skill_mgr.errors.get(key, ""))
        self.name.setText(s.name)
        extra = " · ".join(x for x in (f"version {s.module.VERSION}" if getattr(s.module, "VERSION", "") else "",
                                       f"by {s.module.AUTHOR}" if getattr(s.module, "AUTHOR", "") else "") if x)
        bad = self.bot.skill_mgr.plugins.trouble.get(key)
        self.about.setText(s.description + (f"\n{extra}" if extra else "") + (f"\n⚠ {bad}" if bad else ""))
        self.phone.setChecked(key in self.bot.phone_skills())
        for e in s.examples:
            it = QListWidgetItem(e)
            it.setData(Qt.UserRole, True)
            self.examples.addItem(it)

    def toggled(self, it):
        on = it.checkState() == Qt.Checked
        self.bot.set_skill(it.data(Qt.UserRole), on)
        self.note.setText(f"{it.text()} is {'on' if on else 'off'}.")

    def set_phone(self, on):
        if self.key():
            self.bot.set_phone_skill(self.key(), on)
            s = self.sk()
            self.note.setText(f"{s.name} {'works' if on else 'does not work'} from your phone now."
                              + (" It's under Plugins there (long-press him)." if on and s.mine else ""))

    def open_page(self):
        if self.my_page():
            self.win.open_at(self.my_page())

    def try_it(self, text):
        def go():
            chat = self.bot.chat
            if not chat.isVisible():
                self.bot.toggle_chat()
            chat.input.setText(text)
            chat.activateWindow()
            chat.input.setFocus()
        self.win.then(go)()

    def reload(self):
        n = self.bot.skill_mgr.load()
        self.win.sync_plugins()
        QTimer.singleShot(1500, self.win.sync_plugins)       # once they've started
        self.refresh()
        bad = len(self.bot.skill_mgr.errors)
        self.note.setText(f"{n} skills loaded." + (f" {bad} didn't load." if bad else ""))

    def open_settings(self):
        from connections import STYLE as CSTYLE
        from plugin_settings import SettingsWindow
        from skills import SkillContext
        s = self.sk()
        if not s:
            return
        try:
            self.dlg = SettingsWindow(s, SkillContext(self.bot.skill_mgr, s, auto=True), CSTYLE)
        except Exception as e:
            return self.note.setText(f"Its settings didn't work: {e}")
        themes.skin(self.dlg)
        self.dlg.accepted.connect(lambda: self.note.setText("Settings saved."))
        themes.bring_to_front(self.dlg)

    def add_plugin(self):
        import plugins
        from skills import SKILLS_DIR
        path = QFileDialog.getOpenFileName(self, "Add a plugin", "", "Plugins (*.py *.zip)")[0]
        if not path:
            return
        name, bad = plugins.inspect(path)
        if bad:
            return self.note.setText(bad)
        old = (SKILLS_DIR / f"{name}.py").exists() or (SKILLS_DIR / name).exists()
        if not yes(self, f"{'Replace' if old else 'Add'} the plugin {name}?\n\nA plugin is a program: it can do anything you can do on this PC, "
                         "including reading your files and Bolt's saved passwords. Only add ones you trust." + ("\n\nThe one it replaces is kept as a backup." if old else "")):
            return
        try:
            plugins.install(path, SKILLS_DIR)
        except (ValueError, OSError) as e:
            return self.note.setText(f"I couldn't add it: {e}")
        self.reload()
        err = self.bot.skill_mgr.errors.get(name)
        self.note.setText(f"Added {name}, but it didn't load: {err}" if err else f"Added {name}.")
        s = next((x for x in self.bot.skill_mgr.skills if x.key == name), None)
        if s and callable(getattr(s.module, "phone_page", None)) and name not in self.bot.phone_skills() \
                and yes(self, f"{s.name} has a page for your phone. Let your paired phone use it?"):
            self.bot.set_phone_skill(name, True)
            self.refresh()
            self.note.setText(f"Added {name}. It'll be on your phone in a few minutes (long-press him, Plugins).")

    def copy_guide(self):
        from PySide6.QtGui import QGuiApplication
        from paths import APP_DIR
        try:
            QGuiApplication.clipboard().setText((APP_DIR / "PLUGINS.md").read_text(encoding="utf-8"))
            self.note.setText("Copied. Paste it to your AI, then tell it what you want the plugin to do.")
        except OSError:
            self.note.setText("I couldn't find the guide.")

    def open_folder(self):
        """Your skills folder, with the example skill copied in so you have something to start from."""
        import shutil
        from skills import BUILTIN_SKILLS_DIR, SKILLS_DIR
        SKILLS_DIR.mkdir(parents=True, exist_ok=True)
        ex = SKILLS_DIR / "_example_skill.py"
        if not ex.exists() and (BUILTIN_SKILLS_DIR / "_example_skill.py").exists():
            shutil.copy(BUILTIN_SKILLS_DIR / "_example_skill.py", ex)
        from paths import APP_DIR
        if SKILLS_DIR != BUILTIN_SKILLS_DIR and (APP_DIR / "PLUGINS.md").exists():
            shutil.copy(APP_DIR / "PLUGINS.md", SKILLS_DIR / "_PLUGINS.md")
        os.startfile(SKILLS_DIR)


# ------------------------------------------------------------ play
class PlayPage(Page):
    TITLE, ICON = "Play", "🎪"

    def build(self):
        bot, then = self.bot, self.win.then
        groups = [("Tricks", [("Surprise me", lambda: bot.do_trick("random")), ("Show off", lambda: bot.do_trick("showoff"))]
                   + [(n, lambda k=k: bot.do_trick(k)) for k, n in TRICK_NAMES.items()]),
                  ("Hop to another screen", [("Surprise me", bot.hop_screen), ("Fly", lambda: bot.hop_screen("fly")), ("Jump", lambda: bot.hop_screen("jump")), ("Portal", lambda: bot.hop_screen("portal"))]),
                  ("Silly", [("Zap the mouse pointer", lambda: bot.start_scare("laser")), ("Jump scare", lambda: bot.start_scare("jump")), ("Faint", lambda: bot.start_scare("faint")),
                             ("Random conversation", bot.start_conversation)])]
        for title, items in groups:
            self.lay.addWidget(label(title, "h"))
            grid = QGridLayout()
            for i, (n, fn) in enumerate(items):
                grid.addWidget(button(n, then(fn)), i // 4, i % 4)
            self.lay.addLayout(grid)
        self.lay.addStretch(1)


# ------------------------------------------------------------ friends and settings
class FriendsPage(Page):
    TITLE, ICON, TICKS = "Friends & phone", "🤝", True

    def build(self):
        self.area = QVBoxLayout()
        self.lay.addLayout(self.area)
        self.shown = None
        for text, fn, about in (("Bot friends…", self.bot.open_friends, "Pair with bots and phones, message them, and choose what your own phone may do."),
                                ("Send files to a friend…", self.bot.send_files_dialog, "You can also drop files on him."),
                                ("Share setup to phone (QR)…", self.bot.share_to_phone, "Copies his name, look, AI and voice to the phone app.")):
            self.lay.addLayout(row(button(text, fn), (label(about, "help"), 1)))
        self.lay.addStretch(1)

    def refresh(self):
        link, rows = self.bot.link, []
        for k, f in link.friends.items():
            text = f"{'🟢' if link.is_online(k) else '⚪'}  {link.display(k)}" + (f" ({f['host']})" if f.get("host") else "")
            text += "   ⚠ the pairing doesn't match any more" if k in link.stale else "   📱 shares this bot" if f.get("share") else ""
            rows.append((k, text))
        if rows == self.shown:
            return
        self.shown = rows
        while self.area.count():
            w = self.area.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        for k, text in rows:
            w = QWidget()
            w.setObjectName("inner")
            lay = row((label(text), 1), button("Pair again", lambda k=k: self.pair(k), k in link.stale, "Only needed if you two can't talk. What you set for them stays."))
            lay.setContentsMargins(0, 0, 0, 0)
            w.setLayout(lay)
            self.area.addWidget(w)
        if not rows:
            self.area.addWidget(label("No friends yet."))
        self.win.reskin()

    def pair(self, fid):
        link = self.bot.link
        near, f = link.nearby.get(fid) or {}, link.friends.get(fid) or {}
        ip = near.get("ip") or f.get("ip")
        if ip:
            self.bot.start_pair(ip, near.get("port") or f.get("port"))


class ActionLog(QDialog):
    """Menu → Settings → Safety → What he's done (safety.py)."""

    def __init__(self, parent):
        super().__init__(parent)
        import safety
        self.setWindowTitle("What he's done")
        self.resize(640, 460)
        lay = QVBoxLayout(self)
        self.list = QListWidget()
        lay.addWidget(self.list)
        lay.addLayout(row(button("Clear", lambda: (safety.clear_log(), self.fill())), None, button("Close", self.accept, True)))
        self.fill()

    def fill(self):
        import safety
        from datetime import datetime
        self.list.clear()
        items = safety.recent(500)
        for a in items:
            when = datetime.fromtimestamp(a.get("at", 0)).strftime("%a %d %b %H:%M")
            src = f" ({a['source']})" if a.get("source") else ""
            self.list.addItem(f"{when}  ·  {a.get('kind', '')}{src}: {a.get('what', '')}")
        if not items:
            self.list.addItem("Nothing yet.")


class SettingsPage(Page):
    TITLE, ICON = "Settings", "⚙️"
    HELP = "Changes save as you make them."

    def build(self):
        bot = self.bot
        left = right = self.lay               # one column: it fits any window width, and scrolls

        talk, lay = card("Talking and listening")
        self.link(lay, bot.voice_action, "Talk out loud", "He says his answers and reminders")
        self.link(lay, bot.listen_action, None, "The microphone is only used on this PC")
        self.link(lay, bot.mute_action, "Sounds and chatter", "Dings, beeps and things he says by himself", flip=True)
        self.keep = QComboBox()
        for key, text in (("asks", "when he asks"), ("always", "after every answer"), ("never", "never")):
            self.keep.addItem(text, key)
        self.keep.setCurrentIndex(max(0, self.keep.findData(bot.cfg.get("keep_listening", "asks"))))
        self.keep.activated.connect(lambda _: self.set_keep("keep_listening", self.keep.currentData()))
        self.keep_secs = QSpinBox()
        self.keep_secs.setRange(4, 30)
        self.keep_secs.setSuffix(" s")
        self.keep_secs.setValue(int(bot.cfg.get("keep_listening_secs", 12) or 12))
        self.keep_secs.valueChanged.connect(lambda v: self.set_keep("keep_listening_secs", v))
        setting(lay, "Keep listening", "After you talk to him", [self.keep, self.keep_secs])
        self.mic = QComboBox()
        self.mic.setMinimumWidth(240)
        self.mic.activated.connect(lambda _: self.set_mic(self.mic.currentData()))
        self.mic_bar = QProgressBar()
        self.mic_bar.setRange(0, 100)
        self.mic_bar.setTextVisible(False)
        self.mic_bar.setFixedHeight(10)
        self.mic_note = label(name="help")
        self.mic_note.setWordWrap(True)
        setting(lay, "Microphone", "Talk and watch the bar move. If it doesn't, pick another mic.", [self.mic])
        lay.addWidget(self.mic_bar)
        lay.addWidget(self.mic_note)
        self.mic_timer = QTimer(self, interval=80, timeout=self.show_level)
        self.vid = setting(lay, "Only answer my voice", "Voice ID: not the TV, a video or someone else",
                           Switch("Only answer my voice", bool(bot.listener.voice_on)))
        self.vid.toggled.connect(self.set_vid)
        self.vid_strict = QComboBox()
        for key, text in (("relaxed", "relaxed"), ("normal", "normal"), ("strict", "strict")):
            self.vid_strict.addItem(text, key)
        self.vid_strict.setCurrentIndex(max(0, self.vid_strict.findData(bot.cfg.get("voice_id_strict", "normal"))))
        self.vid_strict.activated.connect(lambda _: bot.set_voice_id_strict(self.vid_strict.currentData()))
        self.vid_learn = button("Learn my voice", bot.learn_voice, True, "Read three short sentences out loud")
        self.vid_forget = button("Forget my voice", self.forget_vid, tip="Delete your voiceprint from this PC")
        self.vid_note = label(name="help")
        setting(lay, "How strict", "Strict: fewer strangers get through. Relaxed: if he misses you sometimes.", [self.vid_strict])
        lay.addLayout(row(self.vid_learn, self.vid_forget, None))
        lay.addWidget(self.vid_note)
        bot._voice_id_page = self.show_vid
        self.show_vid()
        left.addWidget(talk)

        safe, lay = card("Safety")
        self.redact = setting(lay, "Hide secrets from AIs online", "Card numbers, codes, passwords and keys are swapped for "
                              "\"[hidden]\" before your words go to an AI on the internet",
                              Switch("Hide secrets from AIs online", bool(bot.cfg.get("safety_redact", True))))
        self.redact.toggled.connect(lambda on: self.set_keep("safety_redact", bool(on)))
        setting(lay, "What he's done", "Every skill, routine, email, Telegram or Discord message and pilot click, newest first",
                button("Show…", lambda: ActionLog(self).exec()))
        lay.addWidget(label("He asks \"yes?\" before anything that sends, buys, deletes or shuts down.", "help"))
        left.addWidget(safe)

        more, lay = card("More settings")
        for text, fn, about in (("Connections…", bot.open_connections, "Home Assistant and email"),
                                ("Setup…", bot.run_setup, "AI, voice models, start with Windows"),
                                ("Open config.json", bot.open_config, "Everything else, for tinkerers"),
                                ("Reload config", bot.reload_config, "After editing config.json")):
            setting(lay, text.rstrip("…"), about, button(text, fn))
        more_card = more

        screen, lay = card("On your screen")
        self.effects = setting(lay, "Pixel effects", "Confetti, sparkles, hearts", Switch("Pixel effects", bool(bot.cfg.get("effects", True))))
        self.effects.toggled.connect(lambda on: self.set_keep("effects", bool(on)))
        self.wheel = setting(lay, "Quick wheel", "Right-click him for it (Shift+right-click: the full list)",
                             Switch("Quick wheel", bool(bot.cfg.get("quick_wheel", True))))
        self.wheel.toggled.connect(lambda on: self.set_keep("quick_wheel", bool(on)))
        self.link(lay, bot.notify_action, "Pass on notifications", "He reads you Windows alerts")
        setting(lay, "Ignore notifications from", "Apps he shouldn't pass on", button("Choose…", bot.ignore_apps_dialog))
        right.addWidget(screen)

        day, lay = card("Your day")
        for key, text, about, d in (("buddy_moods", "Moods", "Good mornings, sleepy late at night, stretch breaks, a low-battery worry", True),
                                    ("day_summary", "Evening recap", "A look back at your day at 9 pm (or ask \"what did I do today?\")", True)):
            sw = setting(lay, text, about, Switch(text, bool(bot.cfg.get(key, d))))
            sw.toggled.connect(lambda on, k=key: self.set_keep(k, bool(on)))
        lay.addWidget(label("Spotting things you do often (to suggest routines) is on the Habits page.", "help"))
        right.addWidget(day)

        look, lay = card("Theme and look")
        grid = QGridLayout()
        grid.setSpacing(6)
        self.themes = {}
        for i, (key, text) in enumerate(themes.CHOICES.items()):
            b = button(text, lambda k=key: (bot.set_theme_choice(k), self.refresh()))
            b.setCheckable(True)
            self.themes[key] = b
            grid.addWidget(b, i // 3, i % 3)
        lay.addLayout(grid)
        lay.addSpacing(8)
        lay.addLayout(row(button("Change his look, name and voice…", bot.open_customize, True), None))
        right.addWidget(look)
        self.lay.addWidget(more_card)
        self.lay.addStretch(1)
        self.lay.addWidget(hline())
        self.version = label(name="help")
        self.lay.addLayout(row((self.version, 1), button("Check for updates", lambda: bot.updater.check(manual=True))))

    def link(self, lay, action, text, about, flip=False):
        """A switch that is one of the bot's menu actions (so the two always agree). flip: on means the action is off."""
        sw = setting(lay, text or action.text(), about, Switch(text or action.text(), action.isChecked() != flip))
        sw.toggled.connect(lambda on: action.setChecked(on != flip))
        action.toggled.connect(lambda on: sw.setChecked(on != flip))
        return sw

    def set_keep(self, key, v):
        self.bot.cfg[key] = v
        self.bot.skill_mgr.save_config(self.bot.cfg)

    def set_vid(self, on):
        self.bot.set_voice_id(bool(on))
        self.show_vid()

    def forget_vid(self):
        if QMessageBox.question(self, "Forget my voice", "Delete your voiceprint? He'll answer anyone who says his name "
                                "again, until you teach him your voice.") == QMessageBox.Yes:
            self.bot.forget_voice()

    def show_vid(self):
        state, text = self.bot.voice_id_state()
        self.vid.blockSignals(True)
        self.vid.setChecked(state == "on")
        self.vid.blockSignals(False)
        self.vid.setEnabled(state != "learning")
        self.vid_learn.setEnabled(state != "learning")
        self.vid_learn.setText("Learn it again" if state in ("on", "off") else "Learn my voice")
        self.vid_forget.setVisible(state in ("on", "off"))
        self.vid_strict.setEnabled(state == "on")
        self.vid_note.setText(text)

    def fill_mics(self):
        import listen
        try:
            names = [n for n in listen.list_mics() if "sound mapper" not in n.lower()]
        except Exception:
            names = []
        want = self.bot.cfg.get("mic_device", "")
        self.mic.clear()
        self.mic.addItem("Windows default", "")
        for n in names:
            self.mic.addItem(n, n)
        if want and self.mic.findData(want) < 0:
            self.mic.addItem(f"{want} (not plugged in: using the default)", want)
        self.mic.setCurrentIndex(max(0, self.mic.findData(want)))

    def set_mic(self, name):
        self.bot.cfg["mic_device"] = name or ""
        self.bot.skill_mgr.save_config(self.bot.cfg)
        self.bot.restart_listener()

    def show_level(self):
        ls = self.bot.listener
        on = bool(self.bot.cfg.get("listen", True)) and ls.thread is not None and ls.thread.is_alive()
        self.mic_bar.setValue(int(100 * min(1.0, ls.live_level * 3)) if on else 0)
        self.mic_note.setText(f"Hearing: {ls.device}" if on and ls.device else
                              "Listening is off: turn it on above." if not self.bot.cfg.get("listen", True) else
                              "The microphone isn't open yet." if not on else "")

    def showEvent(self, e):
        super().showEvent(e)
        self.fill_mics()
        self.mic_timer.start()

    def hideEvent(self, e):
        self.mic_timer.stop()
        super().hideEvent(e)

    def refresh(self):
        from version import VERSION
        u = self.bot.update_info
        import fx
        self.version.setText(f"Version {VERSION}" + (f". Version {u['version']} is waiting: press Check for updates." if u else "")
                             + f" · {fx.CREDIT}: github.com/patch-gg/pixelfx")
        want = self.bot.cfg.get("theme", "auto")
        for key, b in self.themes.items():
            b.setChecked(key == want)



# ------------------------------------------------------------ notes
class NotesPage(Page):
    TITLE, ICON = "Notes", "📝"
    HELP = "Say \"take a note: …\" or \"make notes on photosynthesis\". With sharing on they're on your phone too."

    def build(self):
        self.find = QLineEdit(placeholderText="Find a note…")
        self.find.textChanged.connect(lambda _: self.fill())
        self.lay.addLayout(row((self.find, 1), button("Open notepad", self.pad), button("New note", self.new, True)))
        body = QHBoxLayout()
        self.list = QListWidget()
        self.list.setFixedWidth(250)
        self.list.setWordWrap(True)
        self.list.currentItemChanged.connect(lambda it, _: self.open(it.data(Qt.UserRole) if it else None))
        body.addWidget(self.list)
        right = QVBoxLayout()
        self.edit = QTextEdit()
        self.edit.setAcceptRichText(False)
        self.edit.setPlaceholderText("Title on the first line, then anything you like…")
        self.edit.textChanged.connect(self.typed)
        right.addWidget(self.edit, 1)
        self.state = label(name="help")
        self.del_btn = button("Delete", self.delete)
        self.save_btn = button("Save", self.save, True)
        right.addLayout(row((self.state, 1), self.del_btn, self.save_btn))
        body.addLayout(right, 1)
        self.lay.addLayout(body, 1)
        self.undo_bar, lay = card()
        self.undo_text = label(wrap=False)
        lay.addLayout(row((self.undo_text, 1), button("Undo", self.undo)))
        self.undo_bar.hide()
        self.lay.addWidget(self.undo_bar)
        self.undo_timer = QTimer(self, singleShot=True, interval=10_000, timeout=self.undo_bar.hide)
        self.cur, self.start, self.gone = None, "", None
        self.setMinimumHeight(440)

    def pad(self):
        """The flip-through notepad, on the note shown here."""
        if self.dirty():
            self.save(quiet=True)
        self.win.hide()
        self.bot.show_notepad(self.cur)

    def dirty(self):
        return notelib.clean(self.edit.toPlainText()) != notelib.clean(self.start)

    def refresh(self):
        if not self.dirty():
            self.fill()

    def fill(self):
        q = self.find.text().strip()
        try:
            notes = notelib.find(q) if q else notelib.everything()
        except Exception as e:
            notes = []
            self.state.setText(f"Your notes couldn't be read: {e}")
        self.list.blockSignals(True)
        self.list.clear()
        keep = None
        for n in notes:
            when = datetime.fromtimestamp(n.get("u", 0) / 1000)
            it = QListWidgetItem(f"{notelib.title(n)}\n{when:%a %b %d, %I:%M %p}")
            it.setData(Qt.UserRole, n["id"])
            self.list.addItem(it)
            if n["id"] == self.cur:
                keep = it
        self.list.blockSignals(False)
        if keep is not None:
            self.list.setCurrentItem(keep)
        elif self.cur is not None and self.cur not in [n["id"] for n in notes] and not q:
            self.open(None)
        elif self.cur is None and notes and not self.dirty():
            self.list.setCurrentRow(0)
        self.del_btn.setEnabled(self.cur is not None)
        if not notes:
            self.state.setText("No notes match." if q else f"No notes yet. Type one here, or ask {self.bot.cfg['name']}.")

    def open(self, nid):
        if self.dirty() and nid != self.cur:
            self.save(quiet=True)
        note = next((n for n in notelib.everything() if n["id"] == nid), None) if nid else None
        self.cur = note["id"] if note else None
        self.start = note["text"] if note else ""
        self.edit.blockSignals(True)
        self.edit.setPlainText(self.start)
        self.edit.blockSignals(False)
        self.del_btn.setEnabled(self.cur is not None)
        self.state.setText(f"Changed {datetime.fromtimestamp(note['u'] / 1000):%a %b %d, %I:%M %p}" if note else "A new note")
        self.save_btn.setEnabled(False)

    def typed(self):
        self.save_btn.setEnabled(self.dirty())
        if self.dirty():
            self.state.setText("Not saved yet")

    def new(self):
        if self.dirty():
            self.save(quiet=True)
        self.list.blockSignals(True)
        self.list.setCurrentRow(-1)
        self.list.blockSignals(False)
        self.open(None)
        self.edit.setFocus()

    def save(self, quiet=False):
        text = notelib.clean(self.edit.toPlainText())
        try:
            if self.cur and text:
                notelib.update(self.cur, text)
            elif self.cur:
                return self.delete()
            elif text:
                self.cur = notelib.add(text)["id"]
        except Exception as e:
            return self.state.setText(f"That didn't save: {e}")
        self.start = text
        self.save_btn.setEnabled(False)
        if not quiet:
            self.state.setText("Saved")
            self.fill()

    def delete(self):
        if not self.cur:
            return self.open(None)
        text = notelib.clean(self.start) or notelib.clean(self.edit.toPlainText())
        try:
            notelib.delete(self.cur)
        except Exception as e:
            return self.state.setText(f"That didn't delete: {e}")
        self.gone = text
        self.cur, self.start = None, ""
        self.undo_text.setText(f"Deleted “{notelib.title({'text': text})}”" + (" here and on your phone" if text else ""))
        self.undo_bar.show()
        self.undo_timer.start()
        self.edit.clear()
        self.fill()

    def undo(self):
        self.undo_bar.hide()
        if self.gone:
            self.cur = notelib.add(self.gone)["id"]
            self.gone = None
            self.start = ""
            self.fill()


# ------------------------------------------------------------ memories
class MemoriesPage(Page):
    TITLE, ICON = "Memories", "🧠"
    HELP = ("Things he remembers about you, and uses when you chat. Say \"remember that my dog is called Max\", or let him pick "
            "things up on his own. With sharing on, your other devices know them too.")

    def build(self):
        self.add_box = QLineEdit(placeholderText="Something for him to remember…  (my favourite colour is green)")
        self.add_box.returnPressed.connect(self.add)
        self.lay.addLayout(row((self.add_box, 1), button("Remember", self.add, True)))
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.setSelectionMode(QListWidget.ExtendedSelection)
        self.list.itemSelectionChanged.connect(lambda: self.forget_btn.setEnabled(bool(self.list.selectedItems())))
        self.lay.addWidget(self.list, 1)
        self.learn = QCheckBox("Learn about me on his own (after a few messages he notes anything worth keeping)")
        self.learn.clicked.connect(self.set_learn)
        self.count = label(name="help")
        self.forget_btn = button("Forget", self.forget)
        self.lay.addLayout(row((self.count, 1), button("Forget all", self.forget_all), self.forget_btn))
        self.lay.addWidget(self.learn)
        self.bot._memories_page = lambda: self.isVisible() and self.fill()
        self.setMinimumHeight(420)

    def refresh(self):
        self.learn.setChecked(bool(self.bot.cfg.get("learn_on_own", True)))
        self.fill()

    def fill(self):
        import sync_core
        mems = sync_core.memories(self.bot.sync_state)
        self.list.clear()
        for m in reversed(mems):
            it = QListWidgetItem(("✨ " if m["s"] == "auto" else "🧠 ") + m["t"])
            it.setToolTip("He worked this out from a chat" if m["s"] == "auto" else "You told him")
            it.setData(Qt.UserRole, m["id"])
            self.list.addItem(it)
        self.count.setText(f"{len(mems)} memories  ·  🧠 you told him  ·  ✨ he picked up" if mems else
                           f"{self.bot.cfg['name']} doesn't remember anything about you yet.")
        self.forget_btn.setEnabled(False)

    def add(self):
        import chats
        import sync_core
        text = self.add_box.text().strip()
        if text and sync_core.remember(self.bot.sync_state, text, chats.now_ms(), "you"):
            self.bot.memories_saved()
        self.add_box.clear()
        self.fill()

    def forget(self):
        import chats
        import sync_core
        for it in self.list.selectedItems():
            sync_core.forget(self.bot.sync_state, it.data(Qt.UserRole), chats.now_ms())
        self.bot.memories_saved()
        self.fill()

    def forget_all(self):
        import chats
        import sync_core
        mems = sync_core.memories(self.bot.sync_state)
        if not mems or not yes(self, f"Forget all {len(mems)} memories? This can't be undone, and your other devices forget them too."):
            return
        for m in mems:
            sync_core.forget(self.bot.sync_state, m["id"], chats.now_ms())
        self.bot.memories_saved()
        self.fill()

    def set_learn(self, on):
        self.bot.cfg["learn_on_own"] = bool(on)
        self.bot.skill_mgr.save_config(self.bot.cfg)


class TodosPage(Page):
    TITLE, ICON = "To-dos", "✅"
    HELP = ("Tick things off and he levels up: ⚡ quick +10 XP, 🔧 normal +20, 💪 big +35, 🏔️ huge +70. A to-do pays once, "
            "and only after it's been on the list a couple of minutes. Shared with your phone if you share the bot.")

    def build(self):
        import sync_core
        self.level = label(name="big")
        self.bar = QProgressBar()
        self.lay.addWidget(self.level)
        self.lay.addWidget(self.bar)
        self.add_box = QLineEdit(placeholderText="Something to get done…  (call the plumber)")
        self.add_box.returnPressed.connect(self.add)
        self.size = QComboBox()
        for z in sync_core.SIZES:
            self.size.addItem(f"{sync_core.SIZE_ICONS[z]} {z.title()}  +{sync_core.SIZES[z]} XP", z)
        self.size.setCurrentIndex(1)
        self.lay.addLayout(row((self.add_box, 1), self.size, button("Add", self.add, True)))
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.itemChanged.connect(self.ticked)
        self.list.itemSelectionChanged.connect(self.picked)
        self.lay.addWidget(self.list, 1)
        self.count = label(name="help")
        self.resize_box = QComboBox()
        self.resize_box.addItem("Change size…", "")
        for z in sync_core.SIZES:
            self.resize_box.addItem(f"{sync_core.SIZE_ICONS[z]} {z.title()}", z)
        self.resize_box.activated.connect(self.resize)
        self.remove_btn = button("Remove", self.remove)
        self.lay.addLayout(row((self.count, 1), self.resize_box, self.remove_btn))
        self.bot._todos_page = lambda: self.isVisible() and self.fill()
        self.setMinimumHeight(460)

    def refresh(self):
        self.fill()

    def fill(self):
        import sync_core
        import todos
        level, into, need, coins = self.bot.pet_status()
        n, xp, open_ = self.bot.todo_summary()
        self.level.setText(f"⭐ Level {level}")
        self.bar.setRange(0, need)
        self.bar.setValue(into)
        self.bar.setFormat(f"{into} / {need} XP to level {level + 1}")
        self.list.blockSignals(True)
        self.list.clear()
        for t in sync_core.todos(self.bot.sync_state):
            z = t["z"]
            it = QListWidgetItem(f"{sync_core.SIZE_ICONS[z]}  {t['t']}" + ("" if t["d"] else f"   +{sync_core.SIZES[z]} XP"))
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if t["d"] else Qt.Unchecked)
            if t["d"]:
                f = it.font()
                f.setStrikeOut(True)
                it.setFont(f)
                it.setForeground(QColor("#8a93a3"))
            it.setToolTip(todos.size_line(z) + ("  ·  done" if t["d"] else "  ·  tick it when it's done"))
            it.setData(Qt.UserRole, t["id"])
            self.list.addItem(it)
        self.list.blockSignals(False)
        self.count.setText((f"{len(open_)} to do" if open_ else "All done! 🎉" if n else "Nothing on the list yet.") +
                           (f"  ·  {n} done today, +{xp} XP" if n else ""))
        self.picked()

    def picked(self):
        sel = bool(self.list.selectedItems())
        self.remove_btn.setEnabled(sel)
        self.resize_box.setEnabled(sel)

    def add(self):
        text = self.add_box.text().strip()
        if text:
            if not self.bot.add_todo(text, self.size.currentData()):
                self.bot.say(f"\"{text}\" is already on your list.", 4)
        self.add_box.clear()
        self.fill()

    def ticked(self, it):
        import sync_core
        import todos
        k = it.data(Qt.UserRole)
        if it.checkState() == Qt.Checked:
            said = self.bot.tick_todo(k)
            if said:
                self.bot.say(said, 6)
        elif sync_core.untick_todo(self.bot.sync_state, k, todos.now_ms()):
            self.bot.todos_saved()
        QTimer.singleShot(0, self.fill)

    def resize(self, i):
        import sync_core
        import todos
        z = self.resize_box.itemData(i)
        self.resize_box.setCurrentIndex(0)
        if not z:
            return
        for it in self.list.selectedItems():
            sync_core.size_todo(self.bot.sync_state, it.data(Qt.UserRole), z, todos.now_ms())
        self.bot.todos_saved()
        self.fill()

    def remove(self):
        import sync_core
        import todos
        for it in self.list.selectedItems():
            sync_core.remove_todo(self.bot.sync_state, it.data(Qt.UserRole), todos.now_ms())
        self.bot.todos_saved()
        self.fill()


PAGES = [HomePage, RemindersPage, TodosPage, NotesPage, FocusPage, HabitsPage, RoutinesPage, ShortcutsPage, ScriptsPage, CalendarPage, ClipboardPage, SkillsPage,
         MemoriesPage, PlayPage, FriendsPage, SettingsPage]
LOOK = "Look and voice"               # not a page: it opens Customize
GROUPS = [("", ["Home"]), ("Every day", ["Reminders", "To-dos", "Notes", "Focus timer", "Habits", "Calendar"]),
          ("Do things", ["Routines", "Shortcuts", "Scripts", "Clipboard"]), ("Bolt", [LOOK, "Skills", "Memories", "Play", "Friends & phone", "Settings"])]
WORDS = {LOOK: "customize name colour color robot animal hat voice pitch speed personality theme", "Settings": "theme mute sound voice listen effects wheel"}


class PluginPage(Page):
    """A page a plugin makes: its make_page(ctx) returns a QWidget, and refresh_page(ctx) (if it has one) runs when it's shown."""
    SHOW_ICON = True

    def __init__(self, win, sk, title, icon):
        self.sk, self.TITLE, self.ICON = sk, title, icon
        super().__init__(win)

    def ctx(self):
        from skills import SkillContext
        return SkillContext(self.bot.skill_mgr, self.sk, auto=True)

    def build(self):
        try:
            w = self.sk.module.make_page(self.ctx())
            if not isinstance(w, QWidget):
                raise TypeError("make_page should return a QWidget")
            self.lay.addWidget(w, 1)
        except Exception as e:
            self.bot.skill_mgr.plugins.broke(self.sk.key, f"its page failed: {type(e).__name__}: {e}")
            lb = label(f"This page didn't work: {type(e).__name__}: {e}")
            lb.setTextFormat(Qt.PlainText)
            self.lay.addWidget(lb)
            self.lay.addStretch(1)

    def refresh(self):
        fn = getattr(self.sk.module, "refresh_page", None)
        if callable(fn):
            try:
                fn(self.ctx())
            except Exception as e:
                self.bot.skill_mgr.plugins.broke(self.sk.key, f"refresh_page failed: {type(e).__name__}: {e}")


class BoltMenu(QDialog):
    answered = Signal(object, str)

    def __init__(self, bot):
        super().__init__()
        self.bot = bot
        self.setWindowTitle(f"{bot.cfg['name']}'s menu")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setStyleSheet(STYLE.replace("url(TICK)", f"url({tick()})"))
        self.resize(900, 640)
        self.setMinimumSize(760, 520)
        self.answered.connect(lambda fn, text: fn(text))
        lay = QHBoxLayout(self)
        side = QWidget()
        side.setObjectName("navcol")
        side.setAttribute(Qt.WA_StyledBackground)
        side.setFixedWidth(220)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(8, 10, 8, 8)
        sl.setSpacing(6)
        self.find = QLineEdit(placeholderText="Find a page or setting")
        self.find.setObjectName("find")
        self.find.setToolTip("Ctrl+K")
        self.find.textChanged.connect(self._filter)
        self.find.returnPressed.connect(self._first)
        sl.addWidget(self.find)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setMouseTracking(True)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav.setItemDelegate(NavDelegate(self))
        sl.addWidget(self.nav, 1)
        QShortcut(QKeySequence("Ctrl+K"), self, lambda: (self.find.setFocus(), self.find.selectAll()))
        self.badges = {}
        self.stack = QStackedWidget()
        self.pages = {}
        for cls in PAGES:
            page = self.pages[cls.TITLE] = cls(self)
            area = QScrollArea(widgetResizable=True)
            area.setWidget(page)
            self.stack.addWidget(area)
        for head, keys in GROUPS:
            if head:
                self._head(head)
            for key in keys:
                self._row(key, NavDelegate.ACTION if key == LOOK else NavDelegate.PAGE)
        lay.addWidget(side)
        lay.addWidget(self.stack, 1)
        self.plugin_pages = []
        self.last_row = 0
        self.nav.currentRowChanged.connect(self._go)
        self.timer = QTimer(self, interval=1000, timeout=self._tick)
        self.ticks = 0
        self.nav.setCurrentRow(0)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        themes.backdrop(p, self.rect())

    # ---------------------------------------------------------------- the sidebar
    def _head(self, text):
        it = QListWidgetItem(text)
        it.setFlags(Qt.NoItemFlags)
        it.setData(Qt.UserRole + 1, NavDelegate.HEAD)
        self.nav.addItem(it)
        return it

    def _row(self, key, kind=NavDelegate.PAGE, emoji=""):
        it = QListWidgetItem(key.strip())
        it.setData(Qt.UserRole, key)
        it.setData(Qt.UserRole + 1, kind)
        it.setData(Qt.UserRole + 2, emoji)
        self.nav.addItem(it)
        return it

    def _nav_row(self, key):
        return next((i for i in range(self.nav.count()) if self.nav.item(i).data(Qt.UserRole) == key), -1)

    def _words(self, key):
        """What a page is about, for the find box: its title, help and every label and button on it."""
        page = self.pages.get(key)
        bits = [key, WORDS.get(key, "")]
        if page is not None:
            bits.append(page.HELP)
            bits += [w.text() for w in page.findChildren(QLabel)] + [w.text() for w in page.findChildren(QAbstractButton)]
            bits += [w.accessibleName() for w in page.findChildren(Switch)]
        return " ".join(bits).lower()

    def _filter(self, text):
        want = [w for w in re.findall(r"\w+", text.lower())]
        head = None
        shown_in_group = False
        for i in range(self.nav.count()):
            it = self.nav.item(i)
            if it.data(Qt.UserRole + 1) == NavDelegate.HEAD:
                if head is not None:
                    head.setHidden(bool(want) and not shown_in_group)
                head, shown_in_group = it, False
                continue
            words = self._words(it.data(Qt.UserRole)) if want else ""
            hit = all(w in words for w in want)
            it.setHidden(not hit)
            shown_in_group = shown_in_group or hit
        if head is not None:
            head.setHidden(bool(want) and not shown_in_group)

    def _first(self):
        for i in range(self.nav.count()):
            it = self.nav.item(i)
            if not it.isHidden() and it.data(Qt.UserRole + 1) != NavDelegate.HEAD:
                self.nav.setCurrentRow(i)
                self.nav.setFocus()
                return

    def _badges(self):
        try:
            n = len(notelib.everything())
        except Exception:
            n = 0
        self.badges = {"Reminders": len(self.bot.reminders) or "", "Notes": n or ""}
        self.nav.viewport().update()

    def page(self):
        return list(self.pages.values())[max(0, self.stack.currentIndex())]

    def _go(self, i):
        it = self.nav.item(i) if i >= 0 else None
        if it is None:
            return
        kind, key = it.data(Qt.UserRole + 1), it.data(Qt.UserRole)
        if kind == NavDelegate.ACTION:                     # Look and voice: Customize, and stay where you were
            self.nav.blockSignals(True)
            self.nav.setCurrentRow(self.last_row)
            self.nav.blockSignals(False)
            return QTimer.singleShot(0, self.bot.open_customize)
        if kind != NavDelegate.PAGE or key not in self.pages:
            return
        self.last_row = i
        self.stack.setCurrentIndex(list(self.pages).index(key))
        p = self.page()
        p.setEnabled(not p.SKILL or p.skill()[0] is not None)
        if p.isEnabled():
            p.refresh()

    def _tick(self):
        if not self.isVisible():
            return self.timer.stop()
        self.ticks += 1
        if self.ticks % 5 == 0:
            self._badges()
        p = self.page()
        if p.TICKS and p.isEnabled():
            p.refresh()

    def sync_plugins(self):
        """The pages plugins add come after Bolt's own, under Plugins."""
        want = self.bot.skill_mgr.plugins.pages()
        if [(s, t) for s, t, _ in want] == [(s, t) for s, t, _, _ in self.plugin_pages]:
            return
        cur = self.nav.currentItem()
        cur_key = cur.data(Qt.UserRole) if cur else None
        self.nav.blockSignals(True)
        for _, _, area, key in self.plugin_pages:
            self.stack.removeWidget(area)
            r = self._nav_row(key)
            if r >= 0:
                self.nav.takeItem(r)
            self.pages.pop(key, None)
            area.deleteLater()
        for i in reversed(range(self.nav.count())):
            if self.nav.item(i).data(Qt.UserRole + 1) == NavDelegate.HEAD and self.nav.item(i).text() == "Plugins":
                self.nav.takeItem(i)
        self.plugin_pages = []
        if want:
            self._head("Plugins")
        for sk, title, icon in want:
            name = title
            while name in self.pages or name == LOOK:
                name += " "
            page = self.pages[name] = PluginPage(self, sk, title, icon)
            area = QScrollArea(widgetResizable=True)
            area.setWidget(page)
            self.stack.addWidget(area)
            self._row(name, NavDelegate.PAGE, icon)
            self.plugin_pages.append((sk, title, area, name))
        r = self._nav_row(cur_key) if cur_key in self.pages else -1
        self.nav.setCurrentRow(r if r >= 0 else 0)
        self.last_row = self.nav.currentRow()
        self.nav.blockSignals(False)
        themes.skin(self)
        key = self.nav.currentItem().data(Qt.UserRole)
        self.stack.setCurrentIndex(list(self.pages).index(key) if key in self.pages else 0)

    def open_at(self, title=None):
        self.sync_plugins()
        want = (title or "").strip().lower()
        if want and LOOK.lower().startswith(want):
            return self.bot.open_customize()
        hit = next((t for t in self.pages if want and t.lower().startswith(want)), None)
        if hit is not None:
            self.nav.setCurrentRow(self._nav_row(hit))
        self._go(self.nav.currentRow())
        self._badges()
        self.timer.start()
        themes.bring_to_front(self)

    def reskin(self):
        themes.skin(self)

    def then(self, fn):
        """Out of the way first, so you can see him do it."""
        def go():
            self.hide()
            QTimer.singleShot(150, fn)
        return go

    def ask(self, key, text, done):
        """Have a skill answer, off this thread."""
        from skills import SkillContext
        sk = next((s for s in self.bot.skill_mgr.skills if s.key == key), None)
        if not sk:
            return done("That skill isn't loaded.")

        def work():
            started = time.time()
            try:
                r = sk.module.run(text, sk.pattern.search(text), SkillContext(self.bot.skill_mgr, sk, auto=True))
            except Exception as e:
                print("menu:", text, e)
                r = f"That didn't work: {e}"
            if time.time() - started < 0.05:
                time.sleep(0.05)
            self.bot.skill_mgr.did(sk, text, r, "menu")
            self.answered.emit(done, str(r or "Hmm, I'm not sure what to do with that."))
        threading.Thread(target=work, daemon=True).start()
