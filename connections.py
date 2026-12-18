"""Connections window: Home Assistant + email settings, with Test buttons.

Tokens and passwords go to Windows Credential Manager (secrets_store), never into config.json.
"""
import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QScrollArea, QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from homeassist import HomeAssistant
from mailcheck import PRESETS, MailChecker
from plugin_settings import SettingsForm
from secrets_store import get_secret, set_secret

STYLE = """
QDialog, QWidget#tab { background:#1e222b; color:#e6e6e6; }
QLabel { color:#cfd6e4; }
QLabel#help { color:#8f98a8; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit { background:#2a2f3a; color:#e6e6e6; border:1px solid #3d4452;
    border-radius:4px; padding:4px; }
QCheckBox { color:#e6e6e6; }
QTabWidget::pane { border:1px solid #3d4452; }
QTabBar::tab { background:#2a2f3a; color:#cfd6e4; padding:6px 14px; }
QScrollArea { border:none; background:#1e222b; }
QTabBar::tab:selected { background:#3a4150; color:#fff; }
QPushButton { background:#3a4150; color:#fff; border:none; border-radius:4px; padding:6px 12px; }
QPushButton:hover { background:#4a5366; }
QPushButton#save { background:#2f7d4f; }
"""

HA_HELP = (
    "In Home Assistant: click your profile (bottom left) → Security → Long-lived access tokens → Create token.<br>"
    "To make Bolt talk from an automation, add an action <b>Event: fire</b> with type <code>bolt_say</code> "
    "and data <code>text: Washer is done!</code> (add <code>ai: true</code> to let him rephrase it).")
MAIL_HELP = (
    "Gmail, Yahoo, iCloud and AOL need an <b>app password</b> (made in your account's security settings), "
    "not your normal password. Gmail: myaccount.google.com/apppasswords.<br>"
    "Outlook.com / Hotmail accounts usually block password logins over IMAP (Microsoft requires OAuth), "
    "so they may not work. Bolt only reads: he never marks mail as read, moves or deletes it.")


TG_HELP = (
    "1. In Telegram, message <b>@BotFather</b>, send <b>/newbot</b>, pick a name, and copy the token it gives you.<br>"
    "2. Paste it above, tick the box and Save.<br>3. Send your new bot the code. Anyone else who finds your bot is "
    "ignored. Text and voice notes both work, and I ask \"yes?\" before anything risky. Messages go through Telegram's "
    "servers, like any Telegram chat. The token stays in Windows Credential Manager.")


DC_HELP = (
    "1. At <b>discord.com/developers/applications</b> press <b>New Application</b>, name it, open <b>Bot</b>, press "
    "<b>Reset Token</b> and copy it.<br>2. Paste it above, tick the box, press <b>Test token</b>, then <b>Add to my server</b> "
    "and pick a server you're in.<br>3. Save. In Discord, click your bot in that server's member list, <b>Message</b>, and "
    "send it the code. Only you can talk to me; servers and anyone else are ignored. Text and voice messages both work. "
    "Messages go through Discord's servers, like any DM. The token stays in Windows Credential Manager.")


class _Relay(QObject):
    result = Signal(object, bool, str)


class ConnectionsWindow(QDialog):
    saved = Signal(dict)

    def __init__(self, cfg, parent=None, plugins=(), telegram=None, discord=None):
        super().__init__(parent)
        self.setWindowTitle("Connections")
        self.setStyleSheet(STYLE)
        self.resize(520, 470)
        self.relay = _Relay()
        self.relay.result.connect(lambda label, ok, msg: (label.setText(("✅ " if ok else "❌ ") + msg),
                                                         label.setStyleSheet(f"color:{'#7dffb0' if ok else '#ff8a8a'}")))
        tabs = QTabWidget()
        tabs.addTab(self._ha_tab(cfg), "Home Assistant")
        tabs.addTab(self._mail_tab(cfg), "Email")
        self.tg = telegram
        if telegram is not None:
            tabs.addTab(self._tg_tab(cfg, telegram), "Telegram")
        self.dc = discord
        if discord is not None:
            tabs.addTab(self._dc_tab(cfg, discord), "Discord")
        self.tabs, self.forms = tabs, []
        for sk, ctx in plugins:                        # the ones with settings
            try:
                form = SettingsForm(sk, ctx)
            except Exception as e:
                print(f"plugin {sk.key}: its settings didn't work:", e)
                continue
            area = QScrollArea(widgetResizable=True)
            area.setWidget(form)
            tabs.addTab(area, sk.name[:20])
            self.forms.append((form, area))
        lay = QVBoxLayout(self)
        lay.addWidget(tabs, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Save", objectName="save")
        save.clicked.connect(self.save)
        row.addWidget(cancel)
        row.addWidget(save)
        lay.addLayout(row)

    # ------------------------------------------------------------ tabs
    def _secret_field(self, name):
        f = QLineEdit(echoMode=QLineEdit.Password)
        has = bool(get_secret(name))
        f.setPlaceholderText("saved (leave blank to keep)" if has else "")
        return f

    def _tg_tab(self, cfg, info):
        w = QWidget(objectName="tab")
        form = QFormLayout(w)
        self.tg_on = QCheckBox("Talk to me on Telegram")
        self.tg_on.setChecked(bool(cfg.get("telegram_enabled")))
        self.tg_token = self._secret_field("telegram_token")
        self.tg_result = QLabel(info.get("status") or "")
        self.tg_result.setWordWrap(True)
        test = QPushButton("Test token")
        test.clicked.connect(self.test_tg)
        if info.get("paired"):
            where = QLabel(f"✅ Linked to {info['paired']}'s chat. Only that chat can talk to me.")
            unpair = QPushButton("Unlink")
            unpair.clicked.connect(lambda: (info["unpair"](), where.setText("Unlinked. Save, then send the new code to your bot.")))
        else:
            where = QLabel(f"Then send your bot this code from your Telegram: <b>/start {info['code']}</b><br>"
                           "That chat becomes the only one I listen to.")
            unpair = None
        where.setWordWrap(True)
        help_ = QLabel(TG_HELP, objectName="help")
        help_.setWordWrap(True)
        form.addRow(self.tg_on)
        form.addRow("Bot token", self.tg_token)
        form.addRow(test, self.tg_result)
        form.addRow(where)
        if unpair:
            form.addRow(unpair)
        form.addRow(help_)
        return w

    def _dc_tab(self, cfg, info):
        w = QWidget(objectName="tab")
        form = QFormLayout(w)
        self.dc_on = QCheckBox("Talk to me on Discord")
        self.dc_on.setChecked(bool(cfg.get("discord_enabled")))
        self.dc_token = self._secret_field("discord_token")
        self.dc_result = QLabel(info.get("status") or "")
        self.dc_result.setWordWrap(True)
        test = QPushButton("Test token")
        test.clicked.connect(self.test_dc)
        self.dc_invite = QPushButton("Add to my server")
        self.dc_invite.setEnabled(bool(info["invite"]()))
        self.relay.result.connect(lambda label, ok, msg: label is self.dc_result and self.dc_invite.setEnabled(bool(info["invite"]())))
        self.dc_invite.clicked.connect(lambda: info["invite"]() and __import__("webbrowser").open(info["invite"]()))
        if info.get("paired"):
            where = QLabel(f"✅ Linked to {info['paired']}. Only they can talk to me.")
            unpair = QPushButton("Unlink")
            unpair.clicked.connect(lambda: (info["unpair"](), where.setText("Unlinked. Save, then send the new code to your bot.")))
        else:
            where = QLabel(f"Then send your bot this code in a Discord DM: <b>{info['code']}</b><br>"
                           "That account becomes the only one I listen to.")
            unpair = None
        where.setWordWrap(True)
        help_ = QLabel(DC_HELP, objectName="help")
        help_.setWordWrap(True)
        form.addRow(self.dc_on)
        form.addRow("Bot token", self.dc_token)
        form.addRow(test, self.dc_result)
        form.addRow(self.dc_invite)
        form.addRow(where)
        if unpair:
            form.addRow(unpair)
        form.addRow(help_)
        return w

    def test_dc(self):
        token = self.dc_token.text().strip() or get_secret("discord_token")
        if not token:
            return self.relay.result.emit(self.dc_result, False, "Paste your bot's token from the Developer Portal first.")
        self._run(self.dc_result, lambda: self.dc["test"](token))

    def test_tg(self):
        token = self.tg_token.text().strip() or get_secret("telegram_token")
        if not token:
            return self.relay.result.emit(self.tg_result, False, "Paste the token from @BotFather first.")
        self._run(self.tg_result, lambda: self.tg["test"](token))

    def _ha_tab(self, cfg):
        w = QWidget(objectName="tab")
        form = QFormLayout(w)
        self.ha_on = QCheckBox("Connect to Home Assistant")
        self.ha_on.setChecked(bool(cfg.get("ha_enabled")))
        self.ha_url = QLineEdit(cfg.get("ha_url", ""), placeholderText="http://homeassistant.local:8123")
        self.ha_token = self._secret_field("ha_token")
        self.ha_events = QCheckBox("Let Home Assistant make me talk (bolt_say event)")
        self.ha_events.setChecked(bool(cfg.get("ha_events", True)))
        self.ha_unlock = QCheckBox("Allow unlocking doors / opening garage doors by voice or chat")
        self.ha_unlock.setChecked(bool(cfg.get("ha_allow_unlock", False)))
        self.ha_result = QLabel("")
        self.ha_result.setWordWrap(True)
        test = QPushButton("Test connection")
        test.clicked.connect(self.test_ha)
        help_ = QLabel(HA_HELP, objectName="help")
        help_.setWordWrap(True)
        form.addRow(self.ha_on)
        form.addRow("URL", self.ha_url)
        form.addRow("Access token", self.ha_token)
        form.addRow(self.ha_events)
        form.addRow(self.ha_unlock)
        form.addRow(test, self.ha_result)
        form.addRow(help_)
        return w

    def _mail_tab(self, cfg):
        w = QWidget(objectName="tab")
        form = QFormLayout(w)
        self.mail_on = QCheckBox("Check my email")
        self.mail_on.setChecked(bool(cfg.get("email_enabled")))
        self.mail_preset = QComboBox()
        self.mail_preset.addItems(PRESETS)
        self.mail_server = QLineEdit(cfg.get("email_server", ""), placeholderText="imap.gmail.com")
        self.mail_port = QSpinBox(minimum=1, maximum=65535, value=int(cfg.get("email_port", 993)))
        cur = next((k for k, (srv, _) in PRESETS.items() if srv and srv == cfg.get("email_server")), "Custom")
        self.mail_preset.setCurrentText(cur if cfg.get("email_server") else "Gmail")
        if not cfg.get("email_server"):
            self.mail_server.setText(PRESETS["Gmail"][0])
        self.mail_preset.currentTextChanged.connect(self._preset)
        self.mail_user = QLineEdit(cfg.get("email_user", ""), placeholderText="you@gmail.com")
        self.mail_pass = self._secret_field("email_password")
        self.mail_mins = QDoubleSpinBox(minimum=0.5, maximum=240, value=float(cfg.get("email_minutes", 5)), suffix=" min")
        self.mail_announce = QCheckBox("Tell me when new mail arrives")
        self.mail_announce.setChecked(bool(cfg.get("email_announce", True)))
        self.mail_result = QLabel("")
        self.mail_result.setWordWrap(True)
        test = QPushButton("Test login")
        test.clicked.connect(self.test_mail)
        help_ = QLabel(MAIL_HELP, objectName="help")
        help_.setWordWrap(True)
        form.addRow(self.mail_on)
        form.addRow("Provider", self.mail_preset)
        form.addRow("IMAP server", self.mail_server)
        form.addRow("Port", self.mail_port)
        form.addRow("Email address", self.mail_user)
        form.addRow("App password", self.mail_pass)
        form.addRow("Check every", self.mail_mins)
        form.addRow(self.mail_announce)
        form.addRow(test, self.mail_result)
        form.addRow(help_)
        return w

    def _preset(self, name):
        srv, port = PRESETS.get(name, ("", 993))
        if srv:
            self.mail_server.setText(srv)
            self.mail_port.setValue(port)

    # ------------------------------------------------------------ tests (off the UI thread)
    def _run(self, label, fn):
        label.setText("Testing…")
        label.setStyleSheet("color:#cfd6e4")

        def work():
            try:
                ok, msg = fn()
            except Exception as e:
                ok, msg = False, str(e)
            self.relay.result.emit(label, ok, msg)
        threading.Thread(target=work, daemon=True).start()

    def test_ha(self):
        ha = HomeAssistant()
        ha.url = self.ha_url.text().strip().rstrip("/")
        ha.token = self.ha_token.text().strip() or get_secret("ha_token")
        self._run(self.ha_result, ha.test)

    def test_mail(self):
        mc = MailChecker()
        mc.server, mc.port = self.mail_server.text().strip(), self.mail_port.value()
        mc.user = self.mail_user.text().strip()
        mc.password = self.mail_pass.text().replace(" ", "") or get_secret("email_password")
        if not mc.password:
            return self.relay.result.emit(self.mail_result, False, "Paste your app password first.")
        self._run(self.mail_result, mc.test)

    # ------------------------------------------------------------ save
    def save(self):
        for form, area in self.forms:
            if form.save():
                return self.tabs.setCurrentWidget(area)
        if self.ha_token.text().strip():
            set_secret("ha_token", self.ha_token.text().strip())
        if self.mail_pass.text():
            set_secret("email_password", self.mail_pass.text().replace(" ", ""))   # app passwords are shown with spaces
        extra = {}
        if self.tg is not None:
            if self.tg_token.text().strip():
                set_secret("telegram_token", self.tg_token.text().strip())
            extra["telegram_enabled"] = self.tg_on.isChecked()
        if self.dc is not None:
            if self.dc_token.text().strip():
                set_secret("discord_token", self.dc_token.text().strip())
            extra["discord_enabled"] = self.dc_on.isChecked()
        self.saved.emit({
            "ha_enabled": self.ha_on.isChecked(),
            "ha_url": self.ha_url.text().strip().rstrip("/"),
            "ha_events": self.ha_events.isChecked(),
            "ha_allow_unlock": self.ha_unlock.isChecked(),
            "email_enabled": self.mail_on.isChecked(),
            "email_server": self.mail_server.text().strip(),
            "email_port": self.mail_port.value(),
            "email_user": self.mail_user.text().strip(),
            "email_minutes": self.mail_mins.value(),
            "email_announce": self.mail_announce.isChecked(),
            **extra,
        })
        self.accept()
