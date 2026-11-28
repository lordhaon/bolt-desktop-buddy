"""Updates: look at the newest GitHub release, offer it, download BoltSetup.exe (checked against GitHub's
SHA-256), and run it quietly. The installer starts the new version, which drops in through the portal."""
import hashlib
import json
import os
import re
import ssl
import subprocess
import tempfile
import threading
import urllib.request

from PySide6.QtCore import QObject, Signal

from paths import FROZEN
from version import REPO, VERSION
from visitor import DeliveryCard

API = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET = "BoltSetup.exe"
UPDATE_DIR = os.path.join(tempfile.gettempdir(), "BoltUpdate")
UA = {"User-Agent": "Bolt-desktop-buddy-updater", "Accept": "application/vnd.github+json"}


def vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3]) or (0,)


def newer(a, b=None):
    return vtuple(a) > vtuple(b or VERSION)


def _ctx():
    try:
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        return ssl.create_default_context()


def latest_release():
    """{version, notes, page, url, size, sha256} for the newest release, or None if it has no installer."""
    with urllib.request.urlopen(urllib.request.Request(API, headers=UA), context=_ctx(), timeout=15) as r:
        rel = json.load(r)
    asset = next((a for a in rel.get("assets", []) if a.get("name") == ASSET), None)
    if rel.get("draft") or rel.get("prerelease") or not asset:
        return None
    digest = asset.get("digest") or ""
    return {"version": rel["tag_name"].lstrip("vV"), "notes": rel.get("body") or "", "page": rel.get("html_url", ""),
            "url": asset["browser_download_url"], "size": int(asset.get("size") or 0),
            "sha256": digest.split(":", 1)[1].lower() if digest.startswith("sha256:") else ""}


def short_notes(md, limit=260):
    """The "What's new" section of the release notes (or the opening paragraph), without markdown clutter."""
    m = re.search(r"^#+\s*what'?s new\s*$(.*?)(?=^#|\Z)", md, re.I | re.M | re.S)
    part = m.group(1) if m else md.strip().split("\n\n")[0]
    lines = [re.sub(r"[*_`#>]", "", ln).strip() for ln in part.splitlines()]
    text = "\n".join(ln for ln in lines if ln)
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


class Updater(QObject):
    found = Signal(dict, bool)        # release info, asked by hand?
    up_to_date = Signal(bool)         # asked by hand?
    check_failed = Signal(str, bool)
    progress = Signal(float)
    downloaded = Signal(str)          # path of the verified installer
    download_failed = Signal(str)

    def __init__(self):
        super().__init__()
        self.busy = False
        self.cancel = threading.Event()

    def check(self, manual=False):
        def work():
            try:
                info = latest_release()
                if info and newer(info["version"]):
                    self.found.emit(info, manual)
                else:
                    self.up_to_date.emit(manual)
            except Exception as e:
                self.check_failed.emit(str(e), manual)
        threading.Thread(target=work, daemon=True).start()

    def download(self, info):
        if self.busy:
            return
        self.busy = True
        self.cancel.clear()

        def work():
            os.makedirs(UPDATE_DIR, exist_ok=True)
            dest = os.path.join(UPDATE_DIR, f"BoltSetup-{info['version']}.exe")
            part = dest + ".part"
            try:
                h = hashlib.sha256()
                req = urllib.request.Request(info["url"], headers={"User-Agent": UA["User-Agent"]})
                with urllib.request.urlopen(req, context=_ctx(), timeout=60) as r, open(part, "wb") as out:
                    total = int(r.headers.get("Content-Length") or info["size"] or 0)
                    got = 0
                    while True:
                        if self.cancel.is_set():
                            raise RuntimeError("cancelled")
                        chunk = r.read(1 << 17)
                        if not chunk:
                            break
                        out.write(chunk)
                        h.update(chunk)
                        got += len(chunk)
                        if total:
                            self.progress.emit(got / total)
                if info["size"] and got != info["size"]:
                    raise RuntimeError("the download was incomplete")
                if info["sha256"] and h.hexdigest() != info["sha256"]:
                    raise RuntimeError("the download doesn't match GitHub's checksum")
                os.replace(part, dest)
                self.downloaded.emit(dest)
            except Exception as e:
                try:
                    os.remove(part)
                except OSError:
                    pass
                self.download_failed.emit(str(e))
            finally:
                self.busy = False
        threading.Thread(target=work, daemon=True).start()


def run_installer(path):
    """Quiet install over the top; the installer closes this copy and starts the new one (with --updated)."""
    subprocess.Popen([path, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/update=1"], close_fds=True)


def clean_old():
    """Remove installers from earlier updates."""
    try:
        for f in os.listdir(UPDATE_DIR):
            os.remove(os.path.join(UPDATE_DIR, f))
    except OSError:
        pass


class UpdateCard(DeliveryCard):
    def offer(self, info, name):
        self.title.setText(f"⬆ {name} {info['version']} is out!")
        self.body.setText(f"You have {VERSION}.\n\n{short_notes(info['notes'])}".strip())
        self.warn.hide()
        self.bar.hide()
        if FROZEN:
            self._set_buttons([("Skip this one", "", self.skip.emit), ("Later", "", self.closed.emit),
                               ("Update now", "yes", lambda: self.answered.emit(True))])
        else:                                # running from source: point at GitHub instead of installing
            self.body.setText(self.body.text() + "\n\nYou're running from source: git pull to update.")
            self._set_buttons([("Later", "", self.closed.emit),
                               ("Open on GitHub", "yes", lambda: os.startfile(info["page"]))])
        self.adjustSize()

    def downloading(self, info):
        self.title.setText(f"⬇ Getting {info['version']}…")
        self.body.setText(f"{info['size'] / 1e6:.0f} MB from GitHub")
        self.bar.show()
        self.bar.setValue(0)
        self._set_buttons([("Cancel", "", lambda: self.answered.emit(False))])
        self.adjustSize()

    def installing(self, info, name):
        self.title.setText(f"🔧 Installing {info['version']}")
        self.body.setText(f"{name} will pop back out of the portal in a moment.")
        self.bar.hide()
        self._set_buttons([])
        self.adjustSize()

    skip = Signal()
