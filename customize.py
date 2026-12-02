"""
"Customize" window: name, personality, look (animal + colour; robot parts for the robot) and voice,
with a live animated preview. bot.py passes in its drawing function and part lists.
"""
import math
import random

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter
import themes
from kinds import is_robot
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea, QSlider,
                               QVBoxLayout, QWidget)

STYLE = """
QWidget#root { background:#161e28; }
QLabel { color:#cfe9ff; font:10pt 'Segoe UI'; }
QLabel[section="true"] { color:#6ec6ff; font:600 11pt 'Segoe UI'; padding-top:6px; }
QLineEdit, QPlainTextEdit, QComboBox { background:#0f1720; color:#e6edf3; border:1px solid #2b3a4a;
    border-radius:6px; padding:5px; font:10pt 'Segoe UI'; }
QPushButton { background:#0f1720; color:#e6edf3; border:1px solid #2b3a4a; border-radius:6px;
    padding:6px 10px; font:10pt 'Segoe UI'; }
QPushButton:hover { border-color:#6ec6ff; }
QPushButton:checked { background:#1f4a6e; border:2px solid #6ec6ff; }
QPushButton#save { background:#2f7d4f; border-color:#7dffb0; font-weight:600; }
QCheckBox { color:#cfe9ff; font:10pt 'Segoe UI'; }
QSlider::groove:horizontal { height:6px; background:#2b3a4a; border-radius:3px; }
QSlider::handle:horizontal { width:14px; margin:-5px 0; background:#6ec6ff; border-radius:7px; }
"""

PART_TITLES = {"animal": "Buddy", "head": "Head", "body": "Body", "legs": "Legs", "antenna": "Antenna", "color": "Color"}


class Preview(QWidget):
    """Animated preview: walks, waves, idles, then flutters up on tiny wings."""

    def __init__(self, draw_robot, grid_w, grid_h):
        super().__init__()
        self.draw_robot, self.gw, self.gh = draw_robot, grid_w, grid_h
        self.look = {}
        self.theme = "tech"
        self.flies = themes.make_flies(8)
        self.t = 0
        self.setMinimumSize(230, 280)
        QTimer(self, interval=33, timeout=self._tick).start()

    def _tick(self):
        self.t += 1
        themes.drift(self.flies, self.t)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        themes.paint_panel(p, self.rect(), self.theme, self.t, self.flies, radius=12, floor=False)
        s = max(4, min(self.width() // (self.gw + 6), self.height() // (self.gh + 10)))
        phase = self.t % 300
        pose = {"t": self.t, "legs": 1, "arms": "down", "by": 0}
        hover = 0
        if phase < 100:                                   # walk
            f = (self.t // 6) % 4
            pose.update(legs=f, by=1 if f in (0, 2) else 0)
        elif phase < 160:                                 # wave
            pose.update(arms="wave" if (self.t // 6) % 2 else "wave2", eyes="happy")
        elif phase < 220:                                 # idle + blink
            pose.update(by=1 if (self.t // 30) % 2 else 0, blink=phase % 50 < 4)
        else:                                             # flutter up
            pose.update(flame=2, arms="up")
            hover = int((1 + math.sin(self.t * 0.15)) * s * 1.5) + s * 2
        x = (self.width() - self.gw * s) // 2
        floor = self.height() - 4 * s
        p.fillRect(16, floor + 1, self.width() - 32, 3, QColor(themes.recolor("#2b3a4a", self.theme)))
        p.translate(x, floor - self.gh * s - hover)
        self.draw_robot(p, s, pose, self.look)


class CustomizeWindow(QWidget):
    saved = Signal(dict)
    test_voice = Signal(dict)

    def __init__(self, cfg, draw_robot, parts, palettes, grid, voices, part_filter=None):
        super().__init__(None, Qt.Window | Qt.WindowStaysOnTopHint)
        self.setObjectName("root")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setStyleSheet(STYLE)
        self.setWindowTitle("Customize your buddy")
        self.parts, self.palettes = parts, palettes
        self.part_filter = part_filter or {}
        self.groups = {}
        self.row_labels = {}
        self.button_cells = {}

        root = QHBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(16)

        left = QVBoxLayout()
        self.preview = Preview(draw_robot, *grid)
        left.addWidget(self.preview, 1)
        rnd = QPushButton("🎲  Surprise me")
        rnd.clicked.connect(self.randomize)
        left.addWidget(rnd)
        root.addLayout(left, 1)

        form = QVBoxLayout()
        form.setSpacing(6)
        form.setContentsMargins(0, 0, 8, 0)
        host = QWidget()
        host.setObjectName("form")
        host.setLayout(form)
        area = QScrollArea(widgetResizable=True)          # scrolls on a small screen instead of squeezing
        area.setFrameShape(QScrollArea.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setStyleSheet("QScrollArea, QWidget#form { background:transparent; } QScrollBar:vertical { background:transparent; width:10px; margin:0; }"
                           "QScrollBar::handle:vertical { background:#4a5366; border-radius:4px; min-height:24px; }"
                           "QScrollBar::add-line, QScrollBar::sub-line { height:0; } QScrollBar::add-page, QScrollBar::sub-page { background:transparent; }")
        area.setWidget(host)
        right = QVBoxLayout()
        right.addWidget(area, 1)
        root.addLayout(right, 2)

        form.addWidget(self._section("Name"))
        self.name = QLineEdit()
        self.name.setMaxLength(24)
        form.addWidget(self.name)
        form.addWidget(QLabel("Personality"))
        self.personality = QPlainTextEdit()
        self.personality.setFixedHeight(60)
        form.addWidget(self.personality)

        form.addWidget(self._section("Look"))
        grid_l = QGridLayout()
        grid_l.setHorizontalSpacing(6)
        grid_l.setVerticalSpacing(6)
        for row, (part, options) in enumerate(parts.items()):
            lab = QLabel(PART_TITLES.get(part, part.title()))
            self.row_labels[part] = lab
            grid_l.addWidget(lab, row, 0)
            group = QButtonGroup(self)
            group.setExclusive(True)
            sub = None
            if part == "animal":                        # lots of buddies: wrap them, five to a row
                sub = QGridLayout()
                sub.setSpacing(6)
                grid_l.addLayout(sub, row, 1, 1, 4)
            for col, (key, label) in enumerate(options.items()):
                b = QPushButton(label)
                b.setCheckable(True)
                b.setProperty("key", key)
                if part == "color":
                    b.setProperty("bolt_noskin", True)      # keep the true colour swatch in every theme
                    pal = palettes[key]
                    b.setStyleSheet(f"QPushButton{{border-left:14px solid {pal['body']};}}"
                                    f"QPushButton:checked{{border-left:14px solid {pal['body']};}}")
                group.addButton(b)
                self.button_cells.setdefault(part, []).append(b)
                if part == "color" and "animal" in palettes.get(key, {}):   # one animal's colours at a time
                    col = sum(1 for k in list(options)[:list(options).index(key)]
                              if palettes.get(k, {}).get("animal") == palettes[key]["animal"])
                if sub is not None:
                    sub.addWidget(b, col // 5, col % 5)
                else:
                    grid_l.addWidget(b, row, col + 1)
            group.buttonClicked.connect(self._refresh_preview)
            self.groups[part] = group
        form.addLayout(grid_l)

        form.addWidget(self._section("Theme"))
        trow = QGridLayout()
        self.theme_group = QButtonGroup(self)
        for i, (key, label) in enumerate(themes.CHOICES.items()):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setProperty("key", key)
            self.theme_group.addButton(b)
            trow.addWidget(b, i // 3, i % 3)
        self.theme_group.buttonClicked.connect(self._refresh_preview)
        form.addLayout(trow)
        hint = QLabel("Panels, menus, cards and portals. Match buddy: tech for robots, enchanted forest for animals.")
        hint.setStyleSheet("color:#8b9bb0;font:9pt 'Segoe UI';")
        hint.setWordWrap(True)
        form.addWidget(hint)

        form.addWidget(self._section("Voice"))
        self.voice_on = QCheckBox("Talk out loud")
        form.addWidget(self.voice_on)
        vrow = QHBoxLayout()
        vrow.addWidget(QLabel("Voice"))
        self.voice_name = QComboBox()
        for v in voices:
            short = v.replace("Microsoft ", "").split(" - ")[0].replace(" Desktop", "")
            self.voice_name.addItem(short, short.split()[0])
        vrow.addWidget(self.voice_name, 1)
        form.addLayout(vrow)
        sliders = QGridLayout()
        self.pitch = self._slider(-10, 10)
        self.rate = self._slider(-10, 10)
        self.robot = self._slider(0, 100)
        for r, (label, sl, lo, hi) in enumerate((("Pitch", self.pitch, "low", "high"),
                                                 ("Speed", self.rate, "slow", "fast"),
                                                 ("Robot effect", self.robot, "none", "tin can"))):
            row = [QLabel(label), QLabel(lo), sl, QLabel(hi)]
            for c, w in enumerate(row):
                sliders.addWidget(w, r, c)
        self.effect_row = row                    # only robots have a voice effect; animals use the plain voice
        form.addLayout(sliders)
        test = QPushButton("🔊  Test voice")
        test.clicked.connect(lambda: self.test_voice.emit(self.values()))
        form.addWidget(test)

        form.addStretch(1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.close)
        save = QPushButton("Save")
        save.setObjectName("save")
        save.clicked.connect(self._save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        right.addLayout(buttons)

        self.load(cfg)
        area.setMinimumWidth(host.minimumSizeHint().width() + 12)
        self.resize(max(780, self.minimumSizeHint().width()), min(host.sizeHint().height() + 80, QGuiApplication.primaryScreen().availableGeometry().height() - 60))

    # ------------------------------------------------------------------ helpers
    def _section(self, text):
        lab = QLabel(text)
        lab.setProperty("section", True)
        return lab

    def _slider(self, lo, hi):
        sl = QSlider(Qt.Horizontal)
        sl.setRange(lo, hi)
        return sl

    def load(self, cfg):
        self.name.setText(cfg.get("name", "Bolt"))
        self.personality.setPlainText(cfg.get("personality", ""))
        look = cfg.get("look") or {}
        for part, group in self.groups.items():
            want = look.get(part) or next(iter(self.parts[part]))
            for b in group.buttons():
                b.setChecked(b.property("key") == want)
        want = cfg.get("theme", "auto")
        for b in self.theme_group.buttons():
            b.setChecked(b.property("key") == want)
        self.voice_on.setChecked(bool(cfg.get("voice_on", True)))
        i = self.voice_name.findData((cfg.get("voice_name") or "David").split()[0].title())
        self.voice_name.setCurrentIndex(max(0, i))
        self.pitch.setValue(int(cfg.get("voice_pitch", 4)))
        self.rate.setValue(int(cfg.get("voice_rate", 1)))
        self.robot.setValue(int(float(cfg.get("voice_robot", 0.5)) * 100))
        self._refresh_preview()

    def look(self):
        out = {}
        for part, group in self.groups.items():
            b = group.checkedButton()
            out[part] = b.property("key") if b else next(iter(self.parts[part]))
        return out

    def values(self):
        return {
            "name": self.name.text().strip() or "Bolt",
            "personality": self.personality.toPlainText().strip(),
            "look": self.look(),
            "theme": self.theme_choice(),
            "voice_on": self.voice_on.isChecked(),
            "voice_name": self.voice_name.currentData() or "David",
            "voice_pitch": self.pitch.value(),
            "voice_rate": self.rate.value(),
            "voice_robot": round(self.robot.value() / 100, 2),
        }

    def theme_choice(self):
        b = self.theme_group.checkedButton()
        return b.property("key") if b else "auto"

    def resolved_theme(self):
        return themes.resolve(self.theme_choice(), not is_robot(self.look()), self.look().get("animal"))

    def randomize(self):
        if "animal" in self.groups:
            random.choice(self.groups["animal"].buttons()).setChecked(True)
            self._apply_filter()
        for part, group in self.groups.items():
            if part != "animal":
                shown = [b for b in group.buttons() if not b.isHidden()]
                if shown:
                    random.choice(shown).setChecked(True)
        self._refresh_preview()

    def _apply_filter(self):
        """Show only the colours (and parts) that fit the chosen animal."""
        if not self.part_filter or "animal" not in self.groups:
            return
        b = self.groups["animal"].checkedButton()
        animal = b.property("key") if b else next(iter(self.part_filter))
        for w in self.effect_row:
            w.setVisible(is_robot({"animal": animal}))
        allowed = self.part_filter.get(animal, {})
        for part, keys in allowed.items():
            group = self.groups.get(part)
            if not group:
                continue
            for btn in group.buttons():
                btn.setVisible(btn.property("key") in keys)
            self.row_labels[part].setVisible(bool(keys))
            cur = group.checkedButton()
            if keys and (cur is None or cur.property("key") not in keys):
                for btn in group.buttons():
                    if btn.property("key") == keys[0]:
                        btn.setChecked(True)

    def _refresh_preview(self, *_):
        self._apply_filter()
        self.preview.look = self.look()
        self.preview.theme = self.resolved_theme()
        themes.skin(self, self.preview.theme)          # the window itself previews the theme too
        for d in self.findChildren(themes.Decor):
            d.update()
        self.preview.update()

    def _save(self):
        self.saved.emit(self.values())
        self.close()
