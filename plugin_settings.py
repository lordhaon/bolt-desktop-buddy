"""A plugin's SETTINGS as a form (see PLUGINS.md): a tab in Connections, and a window from the Skills page."""
import threading

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QPushButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget)
from PySide6.QtCore import Qt

import plugins


class _Relay(QObject):
    result = Signal(bool, str)


class SettingsForm(QWidget):
    def __init__(self, skill, ctx):
        super().__init__()
        self.setObjectName("tab")
        self.skill, self.ctx, self.fields = skill, ctx, []
        self.relay = _Relay()
        self.relay.result.connect(self._show)
        form = QFormLayout(self)
        for s in skill.settings:
            v = plugins.value(ctx, s)
            kind = s["type"]
            if kind in ("text", "multiline") and isinstance(v, (list, tuple)):
                v = ", ".join(map(str, v))
            elif kind in ("text", "multiline") and isinstance(v, dict):
                v = ", ".join(f"{a}={b}" if b else str(a) for a, b in v.items())
            if kind == "note":
                lb = QLabel(str(s["label"]))
                lb.setTextFormat(Qt.PlainText)
                lb.setObjectName("help")
                lb.setWordWrap(True)
                form.addRow(lb)
                continue
            if kind == "check":
                w = QCheckBox(str(s["label"]))
                w.setChecked(bool(v))
                form.addRow(w)
            elif kind == "number":
                whole = all(isinstance(x, int) for x in (s.get("default", 0), s.get("step", 1)))
                w = QSpinBox() if whole else QDoubleSpinBox()
                w.setRange(s.get("min", 0), s.get("max", 100000))
                w.setSingleStep(s.get("step", 1))
                w.setSuffix(str(s.get("suffix", "")))
                try:
                    w.setValue(int(v) if whole else float(v))
                except (TypeError, ValueError):
                    pass
                form.addRow(str(s["label"]), w)
            elif kind == "choice":
                w = QComboBox()
                w.addItems([str(c) for c in s.get("choices", [])])
                w.setCurrentText(str(v or ""))
                form.addRow(str(s["label"]), w)
            elif kind == "multiline":
                w = QPlainTextEdit(str(v or ""))
                w.setMaximumHeight(90)
                form.addRow(str(s["label"]), w)
            else:
                w = QLineEdit("" if kind == "secret" else str(v if v is not None else ""))
                w.setPlaceholderText(str(s.get("placeholder", "")))
                if kind == "secret":
                    w.setEchoMode(QLineEdit.Password)
                    if v:
                        w.setPlaceholderText("saved (leave blank to keep)")
                form.addRow(str(s["label"]), w)
            if s.get("help"):
                w.setToolTip(str(s["help"]))
            self.fields.append((s, w))
        self.result = QLabel("")
        self.result.setTextFormat(Qt.PlainText)
        self.result.setWordWrap(True)
        if callable(getattr(skill.module, "test_settings", None)):
            b = QPushButton("Test")
            b.setAutoDefault(False)
            b.clicked.connect(self.test)
            form.addRow(b, self.result)
        else:
            form.addRow(self.result)

    def values(self):
        out = {}
        for s, w in self.fields:
            out[s["key"]] = (w.isChecked() if isinstance(w, QCheckBox) else w.value() if isinstance(w, (QSpinBox, QDoubleSpinBox))
                             else w.currentText() if isinstance(w, QComboBox) else w.toPlainText().strip() if isinstance(w, QPlainTextEdit)
                             else w.text().strip())
        return out

    def save(self):
        """What went wrong, or None."""
        vals = self.values()
        check = getattr(self.skill.module, "check_settings", None)
        if callable(check):
            try:
                bad = check(dict(vals), self.ctx)
            except Exception as e:
                bad = f"{type(e).__name__}: {e}"
            if bad:
                self._show(False, str(bad))
                return str(bad)
        try:
            for s, w in self.fields:
                plugins.store(self.ctx, s, vals[s["key"]])
                if s["type"] == "secret":
                    w.clear()
        except Exception as e:
            print("couldn't save plugin settings:", type(e).__name__)
            self._show(False, "Windows wouldn't save that.")
            return "Windows wouldn't save that."
        self.ctx.save()
        fn = getattr(self.skill.module, "on_settings", None)
        if callable(fn):
            def go():
                try:
                    fn(self.ctx)
                except Exception as e:
                    print(f"plugin {self.skill.key}: on_settings failed:", e)
            threading.Thread(target=go, daemon=True).start()
        return None

    def test(self):
        vals = self.values()
        for s, _ in self.fields:
            if s["type"] == "secret" and not vals[s["key"]]:
                from secrets_store import get_secret
                vals[s["key"]] = get_secret(s["secret"])
        self._show(None, "Testing…")

        def work():
            try:
                ok, msg = self.skill.module.test_settings(vals, self.ctx)
            except Exception as e:
                ok, msg = False, f"{type(e).__name__}: {e}"
            try:
                self.relay.result.emit(bool(ok), str(msg)[:500])
            except RuntimeError:
                pass                                   # the window's gone
        threading.Thread(target=work, daemon=True).start()

    def _show(self, ok, msg):
        self.result.setText(("" if ok is None else "✅ " if ok else "❌ ") + msg)
        self.result.setStyleSheet(f"color:{'#cfd6e4' if ok is None else '#7dffb0' if ok else '#ff8a8a'}")


class SettingsWindow(QDialog):
    def __init__(self, skill, ctx, style):
        super().__init__()
        self.setWindowTitle(f"{skill.name} settings")
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        self.setStyleSheet(style)
        self.resize(480, 420)
        self.form = SettingsForm(skill, ctx)
        area = QScrollArea(widgetResizable=True)
        area.setWidget(self.form)
        lay = QVBoxLayout(self)
        lay.addWidget(area, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        for text, fn, name in (("Cancel", self.reject, ""), ("Save", self.save, "save")):
            b = QPushButton(text, objectName=name)
            b.setAutoDefault(False)
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)

    def save(self):
        if not self.form.save():
            self.accept()
