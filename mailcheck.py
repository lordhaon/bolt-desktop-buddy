"""Email over IMAP: announce new mail, and tell you what's unread when you ask.

Read-only: it never marks anything as read, moves or deletes mail (it uses EXAMINE and BODY.PEEK).
"""
import email
import email.header
import email.utils
import imaplib
import json
import re
import threading

from PySide6.QtCore import QObject, QTimer, Signal

from paths import DATA_DIR
STATE_PATH = DATA_DIR / "email_state.json"

PRESETS = {   # name -> (server, port)
    "Gmail": ("imap.gmail.com", 993),
    "Outlook / Hotmail": ("outlook.office365.com", 993),
    "Yahoo": ("imap.mail.yahoo.com", 993),
    "iCloud": ("imap.mail.me.com", 993),
    "AOL": ("imap.aol.com", 993),
    "Custom": ("", 993),
}

INTENT = re.compile(r"\b(?:check|read|any|got|have i got|do i have|how many|new|unread|latest)\b.*\b(?:e-?mails?|mail|inbox)\b"
                    r"|\b(?:e-?mails?|inbox)\b.*\b(?:check|new|unread)\b|^/?e-?mail$", re.I)


def decode(s):
    out = []
    for part, enc in email.header.decode_header(s or ""):
        if isinstance(part, bytes):
            try:
                part = part.decode(enc or "utf-8", "replace")
            except LookupError:
                part = part.decode("utf-8", "replace")
        out.append(part)
    return " ".join("".join(out).split())


def sender_name(from_header):
    name, addr = email.utils.parseaddr(decode(from_header))
    return name.strip('" ') or addr


class MailChecker(QObject):
    new_mail = Signal(list)          # [(from, subject)] that arrived since last check
    summary = Signal(int, list)      # unread count, [(from, subject)] newest first (answer to "check my email")
    failed = Signal(str)

    def __init__(self):
        super().__init__()
        self.server, self.port, self.user, self.password, self.folder = "", 993, "", "", "INBOX"
        self.timer = QTimer(self, timeout=lambda: self.check(False))
        self._lock = threading.Lock()

    def configure(self, server, port, user, password, minutes, folder="INBOX"):
        self.server, self.port, self.user, self.password = server.strip(), int(port or 993), user.strip(), password
        self.folder = folder or "INBOX"
        self.timer.stop()
        if self.ready() and minutes and float(minutes) > 0:
            self.timer.start(int(float(minutes) * 60_000))
            QTimer.singleShot(5000, lambda: self.check(False))      # set the baseline soon after start

    def ready(self):
        return bool(self.server and self.user and self.password)

    def stop(self):
        self.timer.stop()

    # ------------------------------------------------------------ IMAP
    def _connect(self):
        m = imaplib.IMAP4_SSL(self.server, self.port, timeout=15)
        m.login(self.user, self.password)
        typ, _ = m.select(f'"{self.folder}"', readonly=True)
        if typ != "OK":
            raise RuntimeError(f"no folder {self.folder}")
        return m

    def _headers(self, m, uids):
        out = []
        if not uids:
            return out
        typ, data = m.uid("fetch", ",".join(uids), "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])")
        for item in data or []:
            if isinstance(item, tuple):
                msg = email.message_from_bytes(item[1])
                out.append((sender_name(msg.get("From")), decode(msg.get("Subject")) or "(no subject)"))
        return out

    def test(self):
        try:
            m = self._connect()
            typ, data = m.uid("search", None, "UNSEEN")
            n = len(data[0].split()) if data and data[0] else 0
            m.logout()
            return True, f"Connected. {n} unread in {self.folder}."
        except imaplib.IMAP4.error as e:
            msg = str(e)
            if "application-specific password" in msg.lower():
                return False, ("Gmail wants an app password, and this looks like your normal password. "
                               "Make one at myaccount.google.com/apppasswords and paste the 16 letters.")
            if "AUTHENTICATIONFAILED" in msg.upper() or "invalid credentials" in msg.lower():
                return False, ("Login refused: the address or app password is wrong. Check the full email address, "
                               "and if it still fails, make a new app password and paste it again.")
            return False, f"Login failed: {msg}"
        except Exception as e:
            return False, f"Can't connect: {e}"

    def check(self, report=True):
        """report=True: someone asked, so emit summary. Always emits new_mail for genuinely new messages."""
        if not self.ready():
            if report:
                self.failed.emit("Email isn't set up yet. Right-click me → Menu → Settings → Connections…")
            return
        threading.Thread(target=self._check, args=(report,), daemon=True).start()

    def _check(self, report):
        if not self._lock.acquire(blocking=False):
            return
        try:
            m = self._connect()
            uidv = (m.untagged_responses.get("UIDVALIDITY") or [b"0"])[0]
            uidv = uidv.decode() if isinstance(uidv, bytes) else str(uidv)
            typ, data = m.uid("search", None, "ALL")
            all_uids = [int(u) for u in (data[0].split() if data and data[0] else [])]
            top = max(all_uids, default=0)
            state = self._load()
            key = f"{self.user}@{self.server}/{self.folder}"
            prev = state.get(key)
            if prev and prev.get("uidvalidity") == uidv:
                fresh = [str(u) for u in all_uids if u > prev.get("last_uid", top)]
            else:
                fresh = []                              # first run: don't announce your whole inbox
            if fresh:
                typ, d2 = m.uid("search", None, "UNSEEN")
                unseen = set(d2[0].split()) if d2 and d2[0] else set()
                fresh = [u for u in fresh if u.encode() in unseen]   # already read on your phone? skip it
                if fresh:
                    self.new_mail.emit(self._headers(m, fresh[-5:]))
            state[key] = {"uidvalidity": uidv, "last_uid": top}
            self._save(state)
            if report:
                typ, d3 = m.uid("search", None, "UNSEEN")
                unseen = d3[0].split() if d3 and d3[0] else []
                latest = [u.decode() for u in unseen[-5:]]
                self.summary.emit(len(unseen), list(reversed(self._headers(m, latest))))
            m.logout()
        except Exception as e:
            if report:
                if "AUTHENTICATIONFAILED" in str(e).upper() or "credentials" in str(e).lower():
                    self.failed.emit("Your email login was refused. Most providers need an app password; "
                                     "right-click me → Menu → Settings → Connections… to update it.")
                else:
                    self.failed.emit(f"I couldn't check your email: {e}")
            else:
                print("email check failed:", e)
        finally:
            self._lock.release()

    def _load(self):
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save(self, state):
        try:
            tmp = STATE_PATH.with_suffix(".tmp")
            tmp.write_text(json.dumps(state, indent=1), encoding="utf-8")
            tmp.replace(STATE_PATH)
        except Exception as e:
            print("email state:", e)
