"""Skills window: turn skills on/off, see what to say, reload after adding your own."""
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QVBoxLayout)

from skills import SKILLS_DIR

STYLE = """
QDialog { background:#1e222b; color:#e6e6e6; }
QLabel { color:#cfd6e4; }
QCheckBox { color:#e6e6e6; }
QListWidget { background:#2a2f3a; color:#e6e6e6; border:1px solid #3d4452; border-radius:4px; padding:4px; }
QListWidget::item { padding:6px 4px; border-bottom:1px solid #333a47; }
QPushButton { background:#3a4150; color:#fff; border:none; border-radius:4px; padding:6px 12px; }
QPushButton:hover { background:#4a5366; }
QPushButton#save { background:#2f7d4f; }
"""


class SkillsWindow(QDialog):
    saved = Signal(list)          # keys of disabled skills

    def __init__(self, manager, disabled, parent=None, phone=None):
        super().__init__(parent)
        self.mgr = manager
        self.setWindowTitle("Skills")
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        self.setStyleSheet(STYLE)
        self.resize(520, 560)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Untick a skill to turn it off. Just say or type the examples. "
                             "Anything no skill handles goes to the chat AI."))
        self.list = QListWidget()
        self.list.setWordWrap(True)
        lay.addWidget(self.list, 1)
        self.disabled = set(disabled)
        self.phone = set(phone or ())
        self.phone_box = QCheckBox("📱 The picked skill also works from my phone")
        self.phone_box.setToolTip("For a phone you've ticked \"Let it use my skills\" for in Bot friends.")
        self.phone_box.clicked.connect(self._phone)
        self.list.currentItemChanged.connect(lambda *_: self._picked())
        lay.addWidget(self.phone_box)
        self.fill()
        self._picked()
        row = QHBoxLayout()
        folder = QPushButton("Open skills folder")
        folder.clicked.connect(self._open_folder)
        reload_ = QPushButton("Reload")
        reload_.clicked.connect(self.reload)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Save", objectName="save")
        save.clicked.connect(self.save)
        for b in (folder, reload_):
            row.addWidget(b)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(save)
        lay.addLayout(row)
        hint = QLabel("Make your own: copy <b>_example_skill.py</b> in the skills folder, edit it, then click Reload.")
        hint.setStyleSheet("color:#8f98a8")
        hint.setWordWrap(True)
        lay.addWidget(hint)

    def fill(self):
        self.list.clear()
        for sk in sorted(self.mgr.skills, key=lambda s: s.name.lower()):
            ex = " · ".join(f"“{e}”" for e in sk.examples[:3])
            it = QListWidgetItem(f"{sk.name}\n{sk.description}\n{ex}")
            it.setData(Qt.UserRole, sk.key)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked if sk.key in self.disabled else Qt.Checked)
            it.setToolTip("\n".join(sk.examples))
            self.list.addItem(it)
        for key, err in self.mgr.errors.items():
            it = QListWidgetItem(f"⚠ {key}.py didn't load\n{err}")
            it.setForeground(Qt.red)
            it.setFlags(Qt.ItemIsEnabled)
            self.list.addItem(it)

    def _key(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _picked(self):
        self.phone_box.setEnabled(bool(self._key()))
        self.phone_box.setChecked(self._key() in self.phone)

    def _phone(self, on):
        if self._key():
            (self.phone.add if on else self.phone.discard)(self._key())

    def _collect(self):
        for i in range(self.list.count()):
            it = self.list.item(i)
            key = it.data(Qt.UserRole)
            if key:
                (self.disabled.discard if it.checkState() == Qt.Checked else self.disabled.add)(key)

    def reload(self):
        self._collect()
        self.mgr.load()
        self.fill()

    def save(self):
        self._collect()
        self.saved.emit(sorted(self.disabled))
        self.accept()

    def _open_folder(self):
        """Your skills folder, with the example skill copied in so you have something to start from."""
        import shutil
        from skills import BUILTIN_SKILLS_DIR
        SKILLS_DIR.mkdir(parents=True, exist_ok=True)
        ex = SKILLS_DIR / "_example_skill.py"
        if not ex.exists() and (BUILTIN_SKILLS_DIR / "_example_skill.py").exists():
            shutil.copy(BUILTIN_SKILLS_DIR / "_example_skill.py", ex)
        os.startfile(SKILLS_DIR)
