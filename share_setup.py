"""'Share setup to phone': a QR code the Bolt Android app scans to copy this PC's setup.

What's shared: name, look, personality, AI server + models, voice pitch/speed, and your reminders.
Never shared: API keys, the Home Assistant token, the email password.
"""
import io
import json
import time

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout


# Windows voices that are female (anything else is treated as male on the phone)
FEMALE_VOICES = ("zira", "hazel", "susan", "eva", "aria", "jenny", "michelle", "sonia", "libby", "catherine",
                 "heera", "linda", "clara", "natasha", "emma", "ava", "sara")


def build_payload(cfg, reminders, include_reminders=True):
    p = {
        "bolt": 1,
        "name": cfg.get("name", "Bolt"),
        "look": cfg.get("look", {}),
        "personality": cfg.get("personality", ""),
        "provider": "ollama" if cfg.get("provider", "ollama") == "ollama" else cfg.get("provider"),
        "ollama_url": cfg.get("ollama_url", ""),
        "ollama_model": cfg.get("ollama_model", ""),
        "conversation_model": cfg.get("conversation_model", ""),
        "voice_pitch": cfg.get("voice_pitch", 4),
        "voice_rate": cfg.get("voice_rate", 1),
        "voice_female": any(n in str(cfg.get("voice_name", "")).lower() for n in FEMALE_VOICES),
        "voice_robot": cfg.get("voice_robot", 0.5),
        "voice_on": cfg.get("voice_on", True),
        "catch_chance": cfg.get("catch_chance", 0.5),
        "snooze_minutes": cfg.get("snooze_minutes", 10),
    }
    if include_reminders:
        now = time.time()
        p["reminders"] = [{"due": int(r["due"]), "text": r["text"][:80], **({"repeat": r["repeat"]} if r.get("repeat") else {})}
                          for r in reminders if r.get("repeat") or r["due"] > now][:20]
    return json.dumps(p, separators=(",", ":"), ensure_ascii=False)


def qr_pixmap(text, box=6):
    import qrcode
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_L, box_size=box, border=3)
    qr.add_data(text.encode("utf-8"))
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    pm = QPixmap()
    pm.loadFromData(buf.getvalue(), "PNG")
    return pm


class ShareSetupDialog(QDialog):
    def __init__(self, cfg, reminders, parent=None):
        super().__init__(parent)
        self.cfg, self.reminders = cfg, reminders
        self.setWindowTitle("Share setup to phone")
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        self.setStyleSheet("QDialog{background:#1e222b;color:#e6e6e6} QLabel{color:#cfd6e4} QCheckBox{color:#e6e6e6}"
                           "QPushButton{background:#3a4150;color:#fff;border:none;border-radius:4px;padding:6px 12px}")
        lay = QVBoxLayout(self)
        intro = QLabel(f"Open the <b>Bolt</b> app on your phone and tap <b>Scan setup from PC</b>.<br>"
                       f"Copies {cfg.get('name', 'Bolt')}'s name, look, personality, AI server and voice."
                       "<br><span style='color:#8f98a8'>API keys, the Home Assistant token and the email password "
                       "are never included.</span>")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.rem = QCheckBox(f"Include my reminders ({len(reminders)})")
        self.rem.setChecked(True)
        self.rem.toggled.connect(self.refresh)
        lay.addWidget(self.rem)
        self.qr = QLabel(alignment=Qt.AlignCenter)
        self.qr.setStyleSheet("background:white;border-radius:6px")
        lay.addWidget(self.qr)
        self.note = QLabel("")
        self.note.setStyleSheet("color:#8f98a8")
        lay.addWidget(self.note)
        row = QHBoxLayout()
        row.addStretch(1)
        close = QPushButton("Done")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        lay.addLayout(row)
        self.refresh()

    def refresh(self):
        data = build_payload(self.cfg, self.reminders, self.rem.isChecked())
        try:
            pm = qr_pixmap(data, 6 if len(data) < 900 else 4)
        except Exception as e:               # too big for one QR: drop reminders
            if self.rem.isChecked():
                self.rem.setChecked(False)
                self.note.setText("Too much to fit, so reminders were left out.")
                return
            self.note.setText(f"Couldn't make the QR code: {e}")
            return
        self.qr.setPixmap(pm)
        self.note.setText(f"{len(data)} bytes. The phone must be on the same Wi-Fi to reach your AI server "
                          f"({self.cfg.get('ollama_url', '')}).")
        self.adjustSize()
