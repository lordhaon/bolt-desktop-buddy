"""Downloads the two offline speech models used for "Hey <name>": Vosk (wake word) and Whisper base.en (what you say)."""
import os
import shutil
import ssl
import urllib.request
import zipfile

from paths import MODELS_DIR

VOSK_URL = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
WHISPER_URL = "https://huggingface.co/Systran/faster-whisper-base.en/resolve/main/"
WHISPER_FILES = ["config.json", "tokenizer.json", "vocabulary.txt", "model.bin"]
APPROX_MB = 185


class Cancelled(Exception):
    pass


def _ctx():
    try:
        import truststore                       # use Windows' certificate store (OpenSSL's can be stale)
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        return ssl.create_default_context()


def _fetch(url, dest, progress, cancel):
    """Download url → dest (via .part), calling progress(bytes_this_file, total_this_file)."""
    part = str(dest) + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": "Bolt-desktop-buddy"})
    with urllib.request.urlopen(req, context=_ctx(), timeout=60) as r, open(part, "wb") as out:
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        while True:
            if cancel and cancel.is_set():
                raise Cancelled()
            chunk = r.read(1 << 16)
            if not chunk:
                break
            out.write(chunk)
            got += len(chunk)
            progress(got, total)
    os.replace(part, dest)


def download_all(progress, cancel=None):
    """progress(fraction 0..1, text). Skips anything already there. Raises on failure."""
    from listen import VOSK_MODEL, WHISPER_DIR
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    steps = []
    if not VOSK_MODEL.exists():
        steps.append(("vosk", VOSK_URL, MODELS_DIR / "vosk.zip", 40))
    WHISPER_DIR.mkdir(parents=True, exist_ok=True)
    for f in WHISPER_FILES:
        if not (WHISPER_DIR / f).exists():
            steps.append(("whisper", WHISPER_URL + f, WHISPER_DIR / f, 140 if f == "model.bin" else 1))
    weight = sum(s[3] for s in steps) or 1
    done = 0.0
    for kind, url, dest, w in steps:
        label = "Wake-word model" if kind == "vosk" else "Speech-to-text model"

        def prog(got, total, done=done, w=w, label=label):
            frac = got / total if total else 0
            progress((done + w * frac) / weight, f"{label}: {got / 1e6:.0f} of {total / 1e6:.0f} MB" if total
                     else f"{label}: {got / 1e6:.0f} MB")
        _fetch(url, dest, prog, cancel)
        if kind == "vosk":
            progress((done + w) / weight, "Unpacking the wake-word model…")
            with zipfile.ZipFile(dest) as z:
                for name in z.namelist():                      # stay inside the models folder
                    if name.startswith(("/", "\\")) or ".." in name.replace("\\", "/").split("/"):
                        raise RuntimeError("unexpected file in the download")
                z.extractall(MODELS_DIR)
            os.remove(dest)
        done += w
    progress(1.0, "Voice models ready!")


def remove_partial():
    from listen import WHISPER_DIR
    for p in list(MODELS_DIR.glob("*.part")) + list(WHISPER_DIR.glob("*.part")) + [MODELS_DIR / "vosk.zip"]:
        try:
            os.remove(p)
        except OSError:
            pass
    if WHISPER_DIR.exists() and not any(WHISPER_DIR.iterdir()):
        shutil.rmtree(WHISPER_DIR, ignore_errors=True)
