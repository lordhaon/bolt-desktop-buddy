"""The two boxes on the Routines page (bolt_menu.py): when a routine starts by itself (TriggerDialog), and an action
that isn't a sentence (ActionDialog: a program, Home Assistant, a webhook, ...). They only make dicts;
routine_triggers.py and routine_actions.py check and do them."""
import json
import os

from PySide6.QtCore import QTime
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QSpinBox, QTextEdit, QTimeEdit, QVBoxLayout, QWidget)

import routine_actions as actions
import routine_triggers as triggers


def _mins(te):
    t = te.time()
    return t.hour() * 60 + t.minute()


def _time(m):
    return QTime(int(m) // 60 % 24, int(m) % 60)


class _Box(QDialog):
    def __init__(self, parent, title):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(460)
        if parent is not None and parent.window() is not None:
            self.setStyleSheet(parent.window().styleSheet())
        self.lay = QVBoxLayout(self)
        self.kind = QComboBox()
        self.lay.addWidget(self.kind)
        self.form = QFormLayout()
        self.lay.addLayout(self.form)
        self.rows = {}
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setObjectName("help")
        self.lay.addWidget(self.note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        self.lay.addWidget(bb)
        self.result_value = None

    def add_row(self, key, text, w):
        lb = QLabel(text)
        self.form.addRow(lb, w)
        self.rows[key] = (lb, w)
        return w

    def show_rows(self, keys):
        for k, (lb, w) in self.rows.items():
            lb.setVisible(k in keys)
            w.setVisible(k in keys)
        self.adjustSize()

    def _ok(self):
        v, bad = self.value()
        if bad:
            return self.note.setText("⚠ " + bad)
        self.result_value = v
        self.accept()


# ------------------------------------------------------------ when it starts
class TriggerDialog(_Box):
    ROWS = {"time": ("at", "days"), "every": ("every", "days", "window"), "startup": ("days", "window"), "unlock": ("days", "window"),
            "lock": ("days", "window"), "wake": ("days", "window"), "idle": ("mins", "days", "window"), "back": ("mins", "days", "window"),
            "phone_on": ("phone", "days", "window"), "phone_off": ("phone", "days", "window"), "event": ("event", "days", "window")}
    HELP = {"time": "If the PC is off or asleep then, it runs when it's back (within an hour or so), once.",
            "every": "Counted from the start of its hours (or midnight). Only the last missed one catches up.",
            "startup": "About 10 seconds after Bolt starts (also after a restart or an update).",
            "unlock": "When you sign back in at the lock screen.", "lock": "When you press Win+L or the PC locks itself.",
            "wake": "When the PC comes back from sleep or hibernate.",
            "idle": "No mouse or keyboard for this long. Once each time you're away.",
            "back": "The first mouse or keyboard after being away at least this long.",
            "phone_on": "Your phone checks in about every 20 seconds while sharing is on (Friends → This is my own device).",
            "phone_off": "About 5 minutes after your phone stops checking in (out of Wi-Fi, off, or the app is closed).",
            "event": "A plugin says when (ctx.fire). Pick one it offers, or type plugin:name."}

    def __init__(self, parent, t=None, phones=(), events=()):
        super().__init__(parent, "When should it start?")
        self.t = dict(t or {})
        for k, text in triggers.KINDS.items():
            self.kind.addItem(text, k)
        self.at = self.add_row("at", "At", QTimeEdit(displayFormat="h:mm AP"))
        dw = QWidget()
        dl = QHBoxLayout(dw)
        dl.setContentsMargins(0, 0, 0, 0)
        self.days = []
        for d in triggers.DAYS:
            c = QCheckBox(d[:2])
            dl.addWidget(c)
            self.days.append(c)
        self.add_row("days", "Days", dw)
        ew = QWidget()
        el = QHBoxLayout(ew)
        el.setContentsMargins(0, 0, 0, 0)
        self.every = QSpinBox(minimum=1, maximum=1440)
        self.unit = QComboBox()
        self.unit.addItems(["minutes", "hours"])
        el.addWidget(self.every)
        el.addWidget(self.unit)
        self.add_row("every", "Every", ew)
        ww = QWidget()
        wl = QHBoxLayout(ww)
        wl.setContentsMargins(0, 0, 0, 0)
        self.window = QCheckBox("Only from")
        self.w_from, self.w_to = QTimeEdit(displayFormat="h:mm AP"), QTimeEdit(displayFormat="h:mm AP")
        for w in (self.window, self.w_from, QLabel("to"), self.w_to):
            wl.addWidget(w)
        self.add_row("window", "Hours", ww)
        self.mins = self.add_row("mins", "Away for (minutes)", QSpinBox(minimum=1, maximum=720))
        self.phone = self.add_row("phone", "Which", QComboBox())
        self.phone.addItem("Any of my own devices", "")
        for fid, name in phones:
            self.phone.addItem(name, fid)
        self.event = self.add_row("event", "Event", QComboBox(editable=True))
        for ev, text in events:
            self.event.addItem(f"{ev}  ({text})" if text else ev, ev)
        self.event.lineEdit().setPlaceholderText("plugin:name, like my_plugin:dm")
        self.quiet = QCheckBox("Quietly: show it, don't say it out loud")
        self.on = QCheckBox("On")
        self.lay.insertWidget(2, self.quiet)
        self.lay.insertWidget(3, self.on)
        self.kind.currentIndexChanged.connect(self._kind)
        self._fill()

    def _fill(self):
        t = self.t
        i = self.kind.findData(t.get("kind", "time"))
        self.kind.setCurrentIndex(max(0, i))
        self.at.setTime(_time(t.get("at", 450)))
        for c, b in zip(self.days, t.get("days", "1111111")):
            c.setChecked(b == "1")
        e = int(t.get("every", 60))
        self.unit.setCurrentIndex(1 if e % 60 == 0 else 0)
        self.every.setValue(e // 60 if e % 60 == 0 else e)
        fr, to = t.get("from", 0), t.get("to", 0)
        self.window.setChecked(fr != to)
        self.w_from.setTime(_time(fr if fr != to else 480))
        self.w_to.setTime(_time(to if fr != to else 1020))
        self.mins.setValue(int(t.get("mins", 10)))
        self.phone.setCurrentIndex(max(0, self.phone.findData(t.get("phone", ""))))
        ev = t.get("event", "")
        j = self.event.findData(ev)
        if j >= 0:
            self.event.setCurrentIndex(j)
        else:
            self.event.setEditText(ev)
        self.quiet.setChecked(bool(t.get("quiet")))
        self.on.setChecked(bool(t.get("on", True)))
        self._kind()

    def _kind(self):
        k = self.kind.currentData()
        self.show_rows(self.ROWS.get(k, ()))
        self.note.setText(self.HELP.get(k, ""))

    def value(self):
        k = self.kind.currentData()
        days = "".join("1" if c.isChecked() else "0" for c in self.days)
        if "1" not in days:
            return None, "Pick at least one day."
        t = {"id": self.t.get("id"), "kind": k, "days": days, "quiet": self.quiet.isChecked(), "on": self.on.isChecked()}
        if self.window.isChecked() and "window" in self.ROWS[k]:
            t["from"], t["to"] = _mins(self.w_from), _mins(self.w_to)
            if t["from"] == t["to"]:
                return None, "The hours start and end at the same time."
        if k == "time":
            t["at"] = _mins(self.at)
        elif k == "every":
            t["every"] = self.every.value() * (60 if self.unit.currentIndex() == 1 else 1)
            if t["every"] < 5:
                return None, "Every 5 minutes at the most often."
        elif k in ("idle", "back"):
            t["mins"] = self.mins.value()
        elif k in ("phone_on", "phone_off"):
            t["phone"] = self.phone.currentData() or ""
        elif k == "event":
            text = self.event.currentText().strip()
            j = self.event.findText(text)
            t["event"] = ((self.event.itemData(j) if j >= 0 else None) or text.split()[0]) if text else ""
            if not triggers.EVENT_NAME.match(t["event"]):
                return None, "An event looks like plugin:name, like my_plugin:dm."
        same = {x: self.t.get(x) for x in t} == t and self.t.get("since")
        if same:
            t["since"] = self.t["since"]          # unchanged: keep what's been run
        out = triggers.clean_trigger(t)
        return (out, None) if out else (None, "That doesn't look right.")


# ------------------------------------------------------------ what it does
class ActionDialog(_Box):
    ROWS = {"program": ("path", "args", "cwd", "timeout", "say_p"), "ha_call": ("service", "entity", "data"),
            "ha_scene": ("entity",), "ha_state": ("entity",), "open": ("target",), "webhook": ("method", "url", "body", "say_w"),
            "say": ("text", "aloud"), "routine": ("routine",), "wait": ("secs",), "plugin": ("value",)}
    HELP = {"program": "A .ps1, .bat, .cmd, .exe, .py or .pyw you pick. It runs hidden; he waits for it (up to the time limit). "
                       "The first time, and whenever the file changes, he asks before running it.",
            "ha_call": "Any Home Assistant service, like light.turn_on, with entities (comma between) and extra data as JSON, "
                       "like {\"brightness_pct\": 40}. Uses Menu → Connections… for the address and token.",
            "ha_scene": "A scene, script or automation, like scene.movie_time.", "ha_state": "He says how it is, like \"The porch light is on.\"",
            "open": "A web address (http or https), a file or a folder. Not programs.",
            "webhook": "GET just asks; POST sends the body (JSON if it is JSON) and counts as changing something.",
            "say": "Out loud and in the bubble, or only in the chat.", "routine": "Up to 3 deep.", "wait": "Up to 10 minutes.",
            "plugin": ""}
    CHANGES = "Changes things: asked about the first time, and only runs by itself or from the phone if you tick Allow for this routine."

    def __init__(self, parent, s=None, routines=(), entities=(), plugin_actions=None):
        super().__init__(parent, "Add an action" if not s else "Change the action")
        self.s = dict(s or {})
        self.pa = plugin_actions or {}
        for k in actions.KINDS:
            if k != "plugin":
                self.kind.addItem(actions.TITLES[k], (k, None))
        for (key, name), (sk, a) in sorted(self.pa.items()):
            self.kind.addItem(f"🧩 {sk.name}: {a.get('label') or name}", ("plugin", (key, name)))
        pw = QWidget()
        pl = QHBoxLayout(pw)
        pl.setContentsMargins(0, 0, 0, 0)
        self.path = QLineEdit(readOnly=True)
        pl.addWidget(self.path, 1)
        b = QPushButton("Pick…")
        b.clicked.connect(self._pick)
        pl.addWidget(b)
        self.add_row("path", "File", pw)
        self.args = self.add_row("args", "Arguments", QLineEdit(placeholderText="optional, like --quick \"D:\\Backups\""))
        cw = QWidget()
        cl = QHBoxLayout(cw)
        cl.setContentsMargins(0, 0, 0, 0)
        self.cwd = QLineEdit(readOnly=True, placeholderText="its own folder")
        cl.addWidget(self.cwd, 1)
        b2 = QPushButton("Pick…")
        b2.clicked.connect(self._pick_cwd)
        cl.addWidget(b2)
        b3 = QPushButton("Clear")
        b3.clicked.connect(self.cwd.clear)
        cl.addWidget(b3)
        self.add_row("cwd", "Working folder", cw)
        self.timeout = self.add_row("timeout", "Stop it after (seconds)", QSpinBox(minimum=1, maximum=3600))
        self.say_p = self.add_row("say_p", "Then", QComboBox())
        for v, t in (("output", "Say what it printed"), ("code", "Say if it worked (its exit code)"), ("nothing", "Say nothing unless it fails")):
            self.say_p.addItem(t, v)
        self.service = self.add_row("service", "Service", QComboBox(editable=True))
        self.service.addItems(["light.turn_on", "light.turn_off", "light.toggle", "switch.turn_on", "switch.turn_off", "fan.turn_on",
                               "fan.turn_off", "climate.set_temperature", "media_player.media_pause", "media_player.volume_set",
                               "input_boolean.toggle", "notify.notify", "homeassistant.toggle"])
        self.entity = self.add_row("entity", "Entity", QComboBox(editable=True))
        self.entity.addItems(sorted(entities))
        self.entity.lineEdit().setPlaceholderText("like light.kitchen")
        self.data = self.add_row("data", "Data (JSON)", QLineEdit(placeholderText="optional, like {\"brightness_pct\": 40}"))
        tw = QWidget()
        tl = QHBoxLayout(tw)
        tl.setContentsMargins(0, 0, 0, 0)
        self.target = QLineEdit(placeholderText="https://… or a file or folder")
        tl.addWidget(self.target, 1)
        for text, file in (("File…", True), ("Folder…", False)):
            bb = QPushButton(text)
            bb.clicked.connect(lambda _=False, f=file: self._pick_target(f))
            tl.addWidget(bb)
        self.add_row("target", "Open", tw)
        self.method = self.add_row("method", "Method", QComboBox())
        self.method.addItems(["GET", "POST"])
        self.url = self.add_row("url", "Address", QLineEdit(placeholderText="https://…"))
        self.body = self.add_row("body", "Body", QTextEdit())
        self.body.setFixedHeight(70)
        self.say_w = self.add_row("say_w", "Then", QComboBox())
        for v, t in (("status", "Say if it worked"), ("body", "Say what it answered"), ("nothing", "Say nothing unless it fails")):
            self.say_w.addItem(t, v)
        self.text = self.add_row("text", "Text", QLineEdit())
        self.aloud = self.add_row("aloud", "", QCheckBox("Out loud (else only in the chat)"))
        self.routine = self.add_row("routine", "Routine", QComboBox())
        self.routine.addItems(list(routines))
        self.secs = self.add_row("secs", "Seconds", QSpinBox(minimum=1, maximum=actions.MAX_WAIT))
        self.value_edit = self.add_row("value", "Value", QLineEdit())
        self.kind.currentIndexChanged.connect(self._kind)
        self._fill()

    def _pick(self):
        p = QFileDialog.getOpenFileName(self, "Pick a program or script", os.path.dirname(self.path.text()),
                                        "Programs and scripts (*.ps1 *.bat *.cmd *.exe *.py *.pyw)")[0]
        if p:
            self.path.setText(os.path.normpath(p))

    def _pick_cwd(self):
        p = QFileDialog.getExistingDirectory(self, "Working folder")
        if p:
            self.cwd.setText(os.path.normpath(p))

    def _pick_target(self, file):
        p = QFileDialog.getOpenFileName(self, "Pick a file")[0] if file else QFileDialog.getExistingDirectory(self, "Pick a folder")
        if p:
            self.target.setText(os.path.normpath(p))

    def _fill(self):
        s = self.s
        k = s.get("do", "program")
        want = ("plugin", (s.get("plugin"), s.get("action"))) if k == "plugin" else (k, None)
        i = next((i for i in range(self.kind.count()) if self.kind.itemData(i) == want), 0)
        self.kind.setCurrentIndex(i)
        self.path.setText(s.get("path", ""))
        self.args.setText(s.get("args", ""))
        self.cwd.setText(s.get("cwd", ""))
        self.timeout.setValue(int(s.get("timeout", 60)))
        self.say_p.setCurrentIndex(max(0, self.say_p.findData(s.get("say", "output"))))
        self.service.setEditText(s.get("service", "light.turn_on"))
        self.entity.setEditText(s.get("entity", ""))
        self.data.setText(json.dumps(s["data"]) if s.get("data") else "")
        self.target.setText(s.get("target", ""))
        self.method.setCurrentText(s.get("method", "GET"))
        self.url.setText(s.get("url", ""))
        self.body.setPlainText(s.get("body", ""))
        self.say_w.setCurrentIndex(max(0, self.say_w.findData(s.get("say", "status"))))
        self.text.setText(s.get("text", ""))
        self.aloud.setChecked(bool(s.get("aloud", True)))
        if s.get("name"):
            self.routine.setCurrentText(s["name"])
        self.secs.setValue(int(s.get("secs", 5)))
        self.value_edit.setText(s.get("value", ""))
        self._kind()

    def _kind(self):
        k, pk = self.kind.currentData()
        rows = list(self.ROWS.get(k, ()))
        if k == "plugin":
            a = self.pa.get(pk, (None, {}))[1]
            if not a.get("ask"):
                rows = []
            self.rows["value"][0].setText(str(a.get("ask") or "Value"))
        self.show_rows(rows)
        if k == "plugin":
            a = self.pa.get(pk, (None, {}))[1]
            help_ = str(a.get("help") or "") + (" " + self.CHANGES if a.get("changes", True) else "")
        else:
            gated = actions.gated({"do": k, "method": self.method.currentText()})
            help_ = self.HELP.get(k, "") + ("\n" + self.CHANGES if gated or k == "webhook" else "")
        self.note.setText(help_.strip())

    def value(self):
        k, pk = self.kind.currentData()
        s = {"do": k}
        if k == "program":
            s.update(path=self.path.text().strip(), args=self.args.text().strip(), cwd=self.cwd.text().strip(),
                     timeout=self.timeout.value(), say=self.say_p.currentData())
            if not s["path"]:
                return None, "Pick the file."
            bad = actions.program_problem(s)
            if bad:
                return None, bad
        elif k == "ha_call":
            s.update(service=self.service.currentText().strip(), entity=self.entity.currentText().strip(), data=self.data.text().strip())
        elif k in ("ha_scene", "ha_state"):
            s["entity"] = self.entity.currentText().strip()
        elif k == "open":
            s["target"] = self.target.text().strip()
            bad = actions.open_problem(s["target"]) if s["target"] else "Type a web address or pick a file or folder."
            if bad:
                return None, bad
        elif k == "webhook":
            s.update(method=self.method.currentText(), url=self.url.text().strip(), body=self.body.toPlainText().strip(),
                     say=self.say_w.currentData())
        elif k == "say":
            s.update(text=self.text.text().strip(), aloud=self.aloud.isChecked())
        elif k == "routine":
            s["name"] = self.routine.currentText().strip()
        elif k == "wait":
            s["secs"] = self.secs.value()
        elif k == "plugin":
            s.update(plugin=pk[0], action=pk[1], value=self.value_edit.text().strip())
        out = actions.clean(s)
        if not out:
            return None, {"ha_call": "The service looks like light.turn_on, entities like light.kitchen, and data has to be JSON.",
                          "ha_scene": "Pick a scene., script. or automation. entity.", "ha_state": "An entity looks like light.kitchen.",
                          "webhook": "The address has to start with http:// or https://.", "say": "Type what to say.",
                          "routine": "Pick a routine."}.get(k, "That doesn't look right.")
        old = actions.clean(self.s) if self.s else None
        if old and old.get("ok") and {x: v for x, v in old.items() if x != "ok"} == out:
            out["ok"] = old["ok"]                # not changed: still said yes to
        return out, None
