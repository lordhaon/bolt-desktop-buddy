"""Install a free AI on this PC: Ollama (ollama.com) and a model picked for this PC's memory. Setup → "Install a free AI".

1. Ollama already running here? Skip to 4.
2. Download OllamaSetup.exe from Ollama's own link, and check Windows says it's signed by Ollama before running it.
3. Run it silently (it installs for you only, no admin), and wait for it to start.
4. Download the model through Ollama ("pull"), with progress.
Nothing here runs without you pressing the button. Every step can be cancelled.
"""
import json
import os
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import psutil

SETUP_URL = "https://ollama.com/download/OllamaSetup.exe"
LOCAL = "http://localhost:11434"
MODELS = [(8, "qwen3.5:0.8b", "about 1 GB"), (16, "qwen3.5:2b", "about 3 GB"), (10 ** 6, "qwen3.5:4b", "about 3.5 GB")]
NO_WINDOW = 0x08000000


class Cancelled(Exception):
    pass


def pick_model():
    """(model, size) for this PC: smaller with less memory, so replies stay quick."""
    gb = psutil.virtual_memory().total / 1024 ** 3
    for limit, name, size in MODELS:
        if gb < limit:
            return name, size
    return MODELS[-1][1], MODELS[-1][2]


def running(url=LOCAL, timeout=1.5):
    try:
        with urllib.request.urlopen(url + "/api/version", timeout=timeout) as r:
            return bool(json.load(r).get("version"))
    except Exception:
        return False


def models(url=LOCAL):
    try:
        with urllib.request.urlopen(url + "/api/tags", timeout=3) as r:
            return [m["name"] for m in json.load(r).get("models", [])]
    except Exception:
        return []


def installed_exe():
    for p in (Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama app.exe",
              Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe",
              Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Ollama" / "ollama app.exe"):
        if p.exists():
            return p
    return None


def signed_by_ollama(path):
    """Windows checks the file's digital signature: valid, and the signer is Ollama."""
    ps = ("$s = Get-AuthenticodeSignature -LiteralPath $env:BOLT_FILE; "
          "Write-Output ($s.Status.ToString() + '|' + $s.SignerCertificate.Subject)")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, text=True,
                             timeout=60, env={**os.environ, "BOLT_FILE": str(path)}, creationflags=NO_WINDOW).stdout.strip()
    except Exception:
        return False
    status, _, subject = out.partition("|")
    return status == "Valid" and "ollama" in subject.lower()


def _download(url, dest, progress, cancel):
    import modeldl
    modeldl._fetch(url, dest, lambda got, total: progress(got, total), cancel)


def install(progress, cancel=None, model=None):
    """progress(fraction 0..1, text). Returns (url, model). Raises with a plain-English message if a step fails."""
    def check():
        if cancel is not None and cancel.is_set():
            raise Cancelled()

    if not running():
        exe = installed_exe()
        if exe is None:
            tmp = Path(tempfile.mkdtemp(prefix="bolt-ollama-"))
            setup = tmp / "OllamaSetup.exe"
            try:
                _download(SETUP_URL, setup, lambda got, total: progress(
                    0.45 * (got / total if total else 0),
                    f"Downloading Ollama: {got / 1e6:.0f}" + (f" of {total / 1e6:.0f} MB" if total else " MB")), cancel)
                check()
                progress(0.46, "Checking Ollama's signature…")
                if not signed_by_ollama(setup):
                    raise RuntimeError("the Ollama download isn't signed by Ollama, so I didn't run it")
                progress(0.47, "Installing Ollama (this takes a minute)…")
                r = subprocess.run([str(setup), "/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES", "/SP-"], timeout=900,
                                   creationflags=NO_WINDOW)
                if r.returncode != 0:
                    raise RuntimeError(f"the Ollama installer stopped (code {r.returncode})")
            finally:
                try:
                    setup.unlink()
                    tmp.rmdir()
                except OSError:
                    pass
            exe = installed_exe()
        progress(0.5, "Starting Ollama…")
        if exe is not None and not running():
            subprocess.Popen([str(exe)], creationflags=NO_WINDOW, close_fds=True, cwd=str(exe.parent))
        end = time.time() + 90
        while not running():
            check()
            if time.time() > end:
                raise RuntimeError("Ollama didn't start. Open it from the Start menu, then try again")
            time.sleep(1)
    check()
    model = model or pick_model()[0]
    if model not in models():
        pull(model, lambda f, t: progress(0.5 + 0.5 * f, t), cancel)
    progress(1.0, f"Your AI is ready: {model}, running on this PC.")
    return LOCAL, model


def pull(model, progress, cancel=None):
    """Download a model through Ollama. progress(fraction, text)."""
    req = urllib.request.Request(LOCAL + "/api/pull", data=json.dumps({"model": model, "stream": True}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        for line in r:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            if not line.strip():
                continue
            d = json.loads(line)
            if d.get("error"):
                raise RuntimeError(f"Ollama couldn't download {model}: {d['error']}")
            total, done = d.get("total") or 0, d.get("completed") or 0
            if total:
                progress(done / total, f"Downloading the AI ({model}): {done / 1e9:.1f} of {total / 1e9:.1f} GB")
            elif d.get("status"):
                progress(0.0 if "pulling manifest" in d["status"] else 0.99, f"{model}: {d['status']}")
            if d.get("status") == "success":
                return
