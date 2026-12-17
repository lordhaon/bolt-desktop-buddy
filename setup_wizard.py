"""First-run setup: meet your buddy → pick a brain (AI) → extras → done (your buddy drops in through a portal).
Also opens again from the right-click menu → Menu → Settings → Setup…"""
import concurrent.futures
import json
import socket
import threading
import urllib.request
import winreg

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QProgressBar, QPushButton, QRadioButton, QStackedWidget, QVBoxLayout,
                               QWidget)

import themes
from customize import CustomizeWindow, Preview
from paths import launch_command, quoted

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

STYLE = """
QDialog#wizard { background:#161e28; }
QLabel { color:#cfe9ff; font:10pt 'Segoe UI'; }
QLabel#title { color:#6ec6ff; font:600 18pt 'Segoe UI'; }
QLabel#sub { color:#8b9bb0; font:10pt 'Segoe UI'; }
QLabel#steps { color:#8b9bb0; font:9pt 'Segoe UI'; }
QLabel#ok { color:#7dffb0; }
QLabel#bad { color:#ff9e7a; }
QRadioButton, QCheckBox { color:#e6edf3; font:11pt 'Segoe UI'; spacing:8px; }
QLineEdit, QComboBox { background:#0f1720; color:#e6edf3; border:1px solid #2b3a4a; border-radius:6px; padding:6px;
    font:10pt 'Segoe UI'; }
QPushButton { background:#0f1720; color:#e6edf3; border:1px solid #2b3a4a; border-radius:6px; padding:7px 14px;
    font:10pt 'Segoe UI'; }
QPushButton:hover { border-color:#6ec6ff; }
QPushButton:disabled { color:#5b6b7d; }
QPushButton#next { background:#2f7d4f; border-color:#7dffb0; font-weight:600; }
QProgressBar { background:#0f1720; border:1px solid #2b3a4a; border-radius:6px; height:14px; text-align:center;
    color:#e6edf3; }
QProgressBar::chunk { background:#6ec6ff; border-radius:5px; }
"""

PROVIDERS = [("ollama", "🦙  Ollama: free, runs on this PC or another computer at home"),
             ("openai", "🟢  OpenAI (ChatGPT): needs an API key"),
             ("anthropic", "🟠  Claude (Anthropic): needs an API key"),
             ("none", "💤  No AI for now (reminders, tricks, skills and friends still work)")]
STEPS = ["Welcome", "Your buddy", "Brain", "Extras", "Done"]


def start_with_windows():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, "Bolt")
            return True
    except OSError:
        return False


def set_start_with_windows(on):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, "Bolt", 0, winreg.REG_SZ, quoted(launch_command()))
        else:
            try:
                winreg.DeleteValue(k, "Bolt")
            except OSError:
                pass


def ollama_models(url, timeout=2.5):
    with urllib.request.urlopen(url.rstrip("/") + "/api/tags", timeout=timeout) as r:
        return [m["name"] for m in json.load(r).get("models", [])]


def find_ollama():
    """This PC first, then every computer on your home network(s). Returns [(url, [models])]."""
    hosts = ["127.0.0.1"]
    try:
        from botlink import local_addrs
        for a in local_addrs():
            if a.startswith("100."):                      # Tailscale: too big to scan, add by hand
                continue
            base = a.rsplit(".", 1)[0]
            hosts += [f"{base}.{i}" for i in range(1, 255) if f"{base}.{i}" != a]
    except Exception:
        pass

    def probe(h):
        try:
            socket.create_connection((h, 11434), timeout=0.35).close()
        except OSError:
            return None
        url = "http://localhost:11434" if h == "127.0.0.1" else f"http://{h}:11434"
        try:
            return url, ollama_models(url)
        except Exception:
            return None
    with concurrent.futures.ThreadPoolExecutor(96) as ex:
        return [r for r in ex.map(probe, hosts) if r]


class _Relay(QObject):
    found = Signal(list)
    tested = Signal(bool, str)
    progress = Signal(float, str)
    downloaded = Signal(bool, str)
    ai_progress = Signal(float, str)
    ai_done = Signal(bool, str, str)


class SetupWizard(QDialog):
    def __init__(self, cfg, draw_robot, parts, palettes, grid, voices, part_filter, test_ai=None, test_voice=None,
                 get_secret=None, set_secret=None, first_run=True):
        super().__init__(None, Qt.Window)
        self.setObjectName("wizard")
        self.setStyleSheet(STYLE)
        self.setWindowTitle("Set up your desktop buddy")
        self.cfg, self.first_run = dict(cfg), first_run
        self.test_ai, self.get_secret, self.set_secret = test_ai, get_secret or (lambda k: ""), set_secret
        self.relay = _Relay()
        self.relay.found.connect(self._found)
        self.relay.tested.connect(self._tested)
        self.relay.progress.connect(self._dl_progress)
        self.relay.downloaded.connect(self._dl_done)
        self.relay.ai_progress.connect(lambda f, t: self._say_test(True, t))
        self.relay.ai_done.connect(self._ai_done)
        self.cancel_ai = threading.Event()
        self.cancel_dl = threading.Event()
        self.downloading = False
        self.result_cfg = None

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        self.steps = QLabel(objectName="steps")
        root.addWidget(self.steps)
        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        nav = QHBoxLayout()
        self.back = QPushButton("Back")
        self.back.clicked.connect(lambda: self._go(self.stack.currentIndex() - 1))
        self.next = QPushButton("Next", objectName="next")
        self.next.clicked.connect(self._next)
        nav.addWidget(self.back)
        nav.addStretch(1)
        nav.addWidget(self.next)
        root.addLayout(nav)

        self._page_welcome(draw_robot, grid)
        self.custom = CustomizeWindow(cfg, draw_robot, parts, palettes, grid, voices, part_filter)
        self._page_buddy()
        if test_voice:
            self.custom.test_voice.connect(test_voice)
        self._page_brain()
        self._page_extras()
        self._page_done(draw_robot, grid)
        self.theme_timer = QTimer(self, interval=300, timeout=self._follow_theme)
        self.theme_timer.start()
        self._theme = None
        self._go(0)
        self.resize(860, 640)

    # ------------------------------------------------------------ pages
    def _title(self, lay, title, sub=None):
        t = QLabel(title, objectName="title")
        t.setWordWrap(True)
        lay.addWidget(t)
        if sub:
            s = QLabel(sub, objectName="sub")
            s.setWordWrap(True)
            lay.addWidget(s)

    def _page_welcome(self, draw_robot, grid):
        w = QWidget()
        lay = QHBoxLayout(w)
        self.hello_preview = Preview(draw_robot, *grid)
        self.hello_preview.look = self.cfg.get("look") or {}
        lay.addWidget(self.hello_preview, 1)
        col = QVBoxLayout()
        col.addStretch(1)
        self._title(col, "Hi! Let's set up your desktop buddy" if self.first_run else "Setup")
        t = QLabel("Your buddy lives on your taskbar: chats with you, reminds you of things, passes on notifications, "
                   "does tricks, and can swap files and messages with friends' buddies.\n\n"
                   "This takes about a minute:\n"
                   "   1.  Make your buddy (robot or animal, colours, name, voice)\n"
                   "   2.  Pick a brain for chatting (or skip it)\n"
                   "   3.  Choose a few extras")
        t.setWordWrap(True)
        col.addWidget(t)
        col.addStretch(2)
        lay.addLayout(col, 2)
        self.stack.addWidget(w)

    def _page_buddy(self):
        c = self.custom
        c.setParent(None)
        c.setWindowFlags(Qt.Widget)
        for b in c.findChildren(QPushButton):
            if b.text() in ("Save", "Cancel"):
                b.hide()
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        self._title(lay, "Make your buddy", "Pick a robot or an animal, colours, a name and a voice. You can change all of this "
                                            "later: right-click your buddy → Menu → Settings → Customize…")
        lay.addWidget(c, 1)
        self.stack.addWidget(w)

    def _page_brain(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self._title(lay, "Pick a brain", "This is what your buddy uses to chat. Everything else works without it.")
        self.prov = QButtonGroup(self)
        for key, label in PROVIDERS:
            r = QRadioButton(label)
            r.setProperty("key", key)
            self.prov.addButton(r)
            lay.addWidget(r)
        self.prov.buttonClicked.connect(self._prov_changed)
        self.prov_panels = QStackedWidget()
        lay.addWidget(self.prov_panels)

        # Ollama
        p = QWidget()
        pl = QVBoxLayout(p)
        row = QHBoxLayout()
        row.addWidget(QLabel("Address"))
        self.o_url = QLineEdit(self.cfg.get("ollama_url") or "http://localhost:11434")
        row.addWidget(self.o_url, 1)
        self.o_find = QPushButton("🔍  Find Ollama")
        self.o_find.clicked.connect(self._find)
        row.addWidget(self.o_find)
        pl.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("Model"))
        self.o_model = QComboBox(editable=True)
        self.o_model.setCurrentText(self.cfg.get("ollama_model") or "qwen2.5:3b")
        row.addWidget(self.o_model, 1)
        pl.addLayout(row)
        import ollama_install
        model, size = ollama_install.pick_model()
        self.o_install = QPushButton(f"⬇  Install a free AI on this PC ({model}, {size})")
        self.o_install.setToolTip("Downloads Ollama from ollama.com, checks it's signed by Ollama, installs it just for you "
                                  "and downloads an AI model sized for this PC. Everything you say stays on this PC.")
        self.o_install.clicked.connect(self._install_ai)
        pl.addWidget(self.o_install)
        tip = QLabel("No Ollama yet? The button above does it all, or install it yourself from "
                     "<a style='color:#6ec6ff' href='https://ollama.com'>ollama.com</a> and click Find Ollama.")
        tip.setOpenExternalLinks(True)
        tip.setWordWrap(True)
        tip.setObjectName("sub")
        pl.addWidget(tip)
        self.prov_panels.addWidget(p)

        # OpenAI / Claude
        self.keys = {}
        for prov, model_key, default, models, link in (
                ("openai", "openai_model", "gpt-4o-mini", ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini"],
                 "https://platform.openai.com/api-keys"),
                ("anthropic", "anthropic_model", "claude-haiku-5-5",
                 ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"], "https://console.anthropic.com/settings/keys")):
            p = QWidget()
            pl = QVBoxLayout(p)
            row = QHBoxLayout()
            row.addWidget(QLabel("API key"))
            key = QLineEdit(placeholderText="paste your key here")
            key.setEchoMode(QLineEdit.Password)
            if self.cfg.get(f"{prov}_key") or self.get_secret(f"{prov}_key"):
                key.setPlaceholderText("saved (leave empty to keep it)")
            row.addWidget(key, 1)
            pl.addLayout(row)
            row = QHBoxLayout()
            row.addWidget(QLabel("Model"))
            model = QComboBox(editable=True)
            model.addItems(models)
            model.setCurrentText(self.cfg.get(model_key) or default)
            row.addWidget(model, 1)
            pl.addLayout(row)
            tip = QLabel(f"Get a key at <a style='color:#6ec6ff' href='{link}'>{link.split('/')[2]}</a>. "
                         "It's stored in Windows Credential Manager, not in a file. Using it is billed by the provider.")
            tip.setOpenExternalLinks(True)
            tip.setWordWrap(True)
            tip.setObjectName("sub")
            pl.addWidget(tip)
            self.keys[prov] = (key, model, model_key)
            self.prov_panels.addWidget(p)
        p = QWidget()
        QVBoxLayout(p).addWidget(QLabel("No problem. You can pick one later: right-click your buddy → Menu → Settings → Setup…"))
        self.prov_panels.addWidget(p)

        row = QHBoxLayout()
        self.test_btn = QPushButton("⚡  Test it")
        self.test_btn.clicked.connect(self._test)
        self.test_msg = QLabel()
        self.test_msg.setWordWrap(True)
        row.addWidget(self.test_btn)
        row.addWidget(self.test_msg, 1)
        lay.addLayout(row)
        lay.addStretch(1)
        want = self.cfg.get("provider", "ollama")
        for b in self.prov.buttons():
            b.setChecked(b.property("key") == want)
        self._prov_changed()
        self.stack.addWidget(w)

    def _page_extras(self):
        from listen import models_ready
        from modeldl import APPROX_MB
        w = QWidget()
        lay = QVBoxLayout(w)
        self._title(lay, "Extras", "All optional, and all can be changed later: right-click your buddy → Menu.")
        self.x_listen = QCheckBox()
        self.listen_note = QLabel(objectName="sub")
        self.listen_note.setWordWrap(True)
        self.listen_note.setText("Already downloaded." if models_ready() else
                                 f"Downloads two offline speech models (about {APPROX_MB} MB) from alphacephei.com and "
                                 "huggingface.co. What you say stays on this PC.")
        self.x_notes = QCheckBox("🔔  Pass on Windows notifications (pop-ups from your apps)")
        self.x_menu = QCheckBox()
        self.x_link = QCheckBox("🤝  Bot friends: find buddies on your network, swap files and messages")
        self.x_start = QCheckBox("🚀  Start with Windows")
        self.x_listen.setChecked(bool(self.cfg.get("listen", True)) and (models_ready() or self.first_run))
        self.x_notes.setChecked(bool(self.cfg.get("notifications", True)))
        self.x_menu.setChecked(bool(self.cfg.get("explorer_menu", True)))
        self.x_link.setChecked(bool(self.cfg.get("link_enabled", True)))
        self.x_start.setChecked(start_with_windows() or self.first_run)
        lay.addWidget(self.x_listen)
        lay.addWidget(self.listen_note)
        for cb in (self.x_notes, self.x_menu, self.x_link, self.x_start):
            lay.addSpacing(6)
            lay.addWidget(cb)
        lay.addStretch(1)
        self.stack.addWidget(w)

    def _page_done(self, draw_robot, grid):
        w = QWidget()
        lay = QHBoxLayout(w)
        self.done_preview = Preview(draw_robot, *grid)
        lay.addWidget(self.done_preview, 1)
        col = QVBoxLayout()
        col.addStretch(1)
        self.done_title = QLabel(objectName="title")
        col.addWidget(self.done_title)
        self.done_text = QLabel()
        self.done_text.setWordWrap(True)
        col.addWidget(self.done_text)
        self.dl_bar = QProgressBar(maximum=1000)
        self.dl_label = QLabel(objectName="sub")
        self.dl_skip = QPushButton("Skip the voice models for now")
        self.dl_skip.clicked.connect(self._skip_download)
        for x in (self.dl_bar, self.dl_label, self.dl_skip):
            col.addWidget(x)
            x.hide()
        col.addStretch(2)
        lay.addLayout(col, 2)
        self.stack.addWidget(w)

    # ------------------------------------------------------------ navigation
    def _go(self, i):
        i = max(0, min(i, self.stack.count() - 1))
        self.stack.setCurrentIndex(i)
        self.back.setVisible(i > 0)
        self.next.setText("Finish" if i == self.stack.count() - 1 else ("Let's go!" if i == 0 else "Next"))
        self.steps.setText("   ›   ".join(f"<b style='color:#6ec6ff'>{s}</b>" if k == i else s for k, s in enumerate(STEPS)))
        name = self.custom.values()["name"]
        self.x_listen.setText(f"🎙  Listen for \"Hey {name}\" (wake word)")
        self.x_menu.setText(f"📦  Right-click a file → Send with {name}")
        if i == self.stack.count() - 1:
            self._enter_done()

    def _next(self):
        i = self.stack.currentIndex()
        if i == 2 and not self._brain_ok():
            return
        if i == self.stack.count() - 1:
            return self._finish()
        self._go(i + 1)

    def _follow_theme(self):
        t = self.custom.resolved_theme()
        look = self.custom.look()
        for pv in (self.hello_preview, self.done_preview):
            pv.look, pv.theme = look, t
        if t != self._theme:
            self._theme = t
            themes.skin(self, t)

    # ------------------------------------------------------------ brain
    def provider(self):
        b = self.prov.checkedButton()
        return b.property("key") if b else "none"

    def _prov_changed(self, *_):
        idx = [k for k, _ in PROVIDERS].index(self.provider())
        self.prov_panels.setCurrentIndex(idx)
        self.test_btn.setVisible(self.provider() != "none")
        self.test_msg.setText("")

    def _brain_values(self):
        prov = self.provider()
        out = {"provider": prov}
        if prov == "ollama":
            out.update(ollama_url=self.o_url.text().strip() or "http://localhost:11434",
                       ollama_model=self.o_model.currentText().strip() or "qwen2.5:3b")
        elif prov in self.keys:
            key, model, model_key = self.keys[prov]
            out[model_key] = model.currentText().strip()
            out["_key"] = key.text().strip().replace(" ", "")
        return out

    def _brain_ok(self):
        v = self._brain_values()
        if v["provider"] in self.keys and not v["_key"] and not (self.cfg.get(f"{v['provider']}_key")
                                                                 or self.get_secret(f"{v['provider']}_key")):
            self.test_msg.setObjectName("bad")
            self.test_msg.setText("Paste your API key first (or pick another option).")
            self.test_msg.setStyleSheet(self.test_msg.styleSheet())
            return False
        return True

    def _install_ai(self):
        import ollama_install
        if self.o_install.text().startswith("✋"):
            self.cancel_ai.set()
            return
        model, size = ollama_install.pick_model()
        if QMessageBox.question(self, "Install a free AI", f"Install Ollama and the {model} model ({size}) on this PC?\n\n"
                                "Ollama comes from ollama.com and is only run if Windows confirms it's signed by Ollama. "
                                "It installs for you only (no admin). The AI then runs on this PC, so nothing you "
                                "ask it leaves your computer.") != QMessageBox.Yes:
            return
        self.cancel_ai.clear()
        self.o_install.setText("✋  Stop installing")

        def work():
            try:
                url, m = ollama_install.install(lambda f, t: self.relay.ai_progress.emit(f, f"{int(f * 100)}%  {t}"),
                                                self.cancel_ai, model)
                self.relay.ai_done.emit(True, url, m)
            except ollama_install.Cancelled:
                self.relay.ai_done.emit(False, "", "Stopped. Press the button again to carry on where it left off.")
            except Exception as e:
                self.relay.ai_done.emit(False, "", f"Couldn't install the AI: {e}")
        threading.Thread(target=work, daemon=True).start()

    def _ai_done(self, ok, url, text):
        import ollama_install
        model, size = ollama_install.pick_model()
        self.o_install.setText(f"⬇  Install a free AI on this PC ({model}, {size})")
        if not ok:
            return self._say_test(False, text)
        self.o_url.setText(url)
        self.o_model.clear()
        self.o_model.addItems(ollama_install.models(url) or [text])
        self.o_model.setCurrentText(text)
        self._say_test(True, f"🎉 Your AI is ready: {text}, running on this PC. Press Next.")

    def _find(self):
        self.o_find.setEnabled(False)
        self.o_find.setText("Looking…")
        threading.Thread(target=lambda: self.relay.found.emit(find_ollama()), daemon=True).start()

    def _found(self, hits):
        self.o_find.setEnabled(True)
        self.o_find.setText("🔍  Find Ollama")
        if not hits:
            self._say_test(False, "Couldn't find Ollama on this PC or your network. Is it installed and running?")
            return
        url, models = hits[0]
        self.o_url.setText(url)
        cur = self.o_model.currentText()
        self.o_model.clear()
        self.o_model.addItems(models)
        if cur in models:
            self.o_model.setCurrentText(cur)
        where = "this PC" if "localhost" in url else url.split("//")[1].split(":")[0]
        extra = f" (also found: {', '.join(h[0] for h in hits[1:3])})" if len(hits) > 1 else ""
        if models:
            self._say_test(True, f"Found Ollama on {where} with {len(models)} model{'s' * (len(models) != 1)}.{extra}")
        else:
            self._say_test(False, f"Found Ollama on {where}, but it has no models yet. Run: ollama pull qwen2.5:3b")

    def _test(self):
        if not self.test_ai or not self._brain_ok():
            return
        v = self._brain_values()
        trial = {**self.cfg, **{k: x for k, x in v.items() if not k.startswith("_")}}
        if v.get("_key"):
            trial[f"{v['provider']}_key"] = v["_key"]
        self.test_btn.setEnabled(False)
        self.test_msg.setText("Asking…")

        def work():
            try:
                self.relay.tested.emit(True, "It works! It said: " + self.test_ai(trial)[:120])
            except Exception as e:
                self.relay.tested.emit(False, f"That didn't work: {e}")
        threading.Thread(target=work, daemon=True).start()

    def _tested(self, ok, msg):
        self.test_btn.setEnabled(True)
        self._say_test(ok, msg)

    def _say_test(self, ok, msg):
        self.test_msg.setText(msg)
        self.test_msg.setStyleSheet("color:#7dffb0;" if ok else "color:#ff9e7a;")

    # ------------------------------------------------------------ done
    def _enter_done(self):
        from listen import models_ready
        name = self.custom.values()["name"]
        if self.x_listen.isChecked() and not models_ready() and not self.downloading:
            self.done_title.setText("Almost there…")
            self.done_text.setText(f"Getting the voice models so {name} can hear \"Hey {name}\".")
            for x in (self.dl_bar, self.dl_label, self.dl_skip):
                x.show()
            self.next.setEnabled(False)
            self.downloading = True
            self.cancel_dl.clear()

            def work():
                import modeldl
                try:
                    modeldl.download_all(lambda f, t: self.relay.progress.emit(f, t), self.cancel_dl)
                    self.relay.downloaded.emit(True, "")
                except modeldl.Cancelled:
                    modeldl.remove_partial()
                    self.relay.downloaded.emit(False, "skipped")
                except Exception as e:
                    modeldl.remove_partial()
                    self.relay.downloaded.emit(False, str(e))
            threading.Thread(target=work, daemon=True).start()
        elif not self.downloading:
            self._show_ready()

    def _dl_progress(self, frac, text):
        self.dl_bar.setValue(int(frac * 1000))
        self.dl_label.setText(text)

    def _skip_download(self):
        self.cancel_dl.set()
        self.dl_skip.setEnabled(False)

    def _dl_done(self, ok, err):
        self.downloading = False
        self.next.setEnabled(True)
        self.dl_skip.hide()
        if not ok:
            self.x_listen.setChecked(False)
            self.dl_label.setText("Skipped. Turn on listening later from the right-click menu → Menu → Settings → Setup…" if err == "skipped"
                                  else f"The download didn't work ({err}). You can try again later from Setup….")
        self._show_ready(keep_dl=True)

    def _show_ready(self, keep_dl=False):
        name = self.custom.values()["name"]
        self.done_title.setText("All set!" if self.first_run else "Ready")
        bits = [f"Click Finish and watch your taskbar: {name} is about to drop in."]
        if self.x_listen.isChecked():
            bits.append(f"Say \"Hey {name}\" to talk to them.")
        bits.append(f"Click {name} to chat. Right-click for everything else.")
        self.done_text.setText("\n\n".join(bits))
        if not keep_dl:
            for x in (self.dl_bar, self.dl_label, self.dl_skip):
                x.hide()

    def _finish(self):
        vals = dict(self.custom.values())
        brain = self._brain_values()
        key = brain.pop("_key", "")
        if key and self.set_secret:
            self.set_secret(f"{brain['provider']}_key", key)
            vals[f"{brain['provider']}_key"] = ""          # keep it out of config.json
        vals.update(brain)
        vals.update(listen=self.x_listen.isChecked(), notifications=self.x_notes.isChecked(),
                    explorer_menu=self.x_menu.isChecked(), link_enabled=self.x_link.isChecked(), setup_done=True)
        try:
            set_start_with_windows(self.x_start.isChecked())
        except OSError as e:
            print("start with windows:", e)
        self.result_cfg = vals
        self.accept()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:                     # don't skip the whole setup by bumping Esc
            return self.close()
        super().keyPressEvent(e)

    def closeEvent(self, e):
        if self.downloading:
            self.cancel_dl.set()
        if self.result_cfg is None and self.first_run:
            r = QMessageBox.question(self, "Skip setup?", "Skip setup and start with the default buddy?\n"
                                     "(You can run it again any time: right-click → Menu → Settings → Setup…)")
            if r != QMessageBox.Yes:
                return e.ignore()
        e.accept()


def big_font(w, pt):
    f = QFont(w.font())
    f.setPointSize(pt)
    w.setFont(f)
