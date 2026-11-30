"""
Text-to-speech for Bolt.

Engines:
  "sapi"  - built-in Windows voices (David, Zira). Instant, offline, nothing to install.
  "piper" - Piper neural TTS (natural, still fast) if you download piper.exe + a voice model.

The audio is rendered to a WAV, optionally given a robot effect, and played with winsound,
so it can be interrupted and Bolt's mouth can move for exactly as long as he talks.
"""
from kinds import is_robot
import os
import queue
import re
import subprocess
import tempfile
import threading
import time
import wave
from xml.sax.saxutils import escape

try:
    import numpy as np
except ImportError:
    np = None
try:
    import winsound
except ImportError:
    winsound = None

NO_WINDOW = 0x08000000
EMOJI = re.compile("[\U00010000-\U0010FFFF☀-➿⬀-⯿️]")
URL = re.compile(r"https?://\S+")


def clean(text, limit=600):
    text = URL.sub("a link", text)
    text = EMOJI.sub("", text)
    text = re.sub(r"[*_#`>~|]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        cut = text[:limit]
        text = cut[:cut.rfind(".") + 1] or cut
    return text


def list_sapi_voices():
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    v = win32com.client.Dispatch("SAPI.SpVoice")
    return [v.GetVoices().Item(i).GetDescription() for i in range(v.GetVoices().Count)]


def robotize(path, amount):
    """Ring-modulate + a short metallic comb echo. amount 0..1."""
    if np is None or amount <= 0:
        return
    with wave.open(path, "rb") as w:
        params = w.getparams()
        raw = w.readframes(w.getnframes())
    if params.sampwidth != 2:
        return
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    sr = params.framerate
    t = np.arange(len(x)) / sr
    ring = x * np.sin(2 * np.pi * 55 * t)                  # buzzy robot tone
    y = x * (1 - 0.6 * amount) + ring * (0.9 * amount)
    d = int(sr * 0.006)                                    # 6 ms comb = tin-can resonance
    if d < len(y):
        y[d:] += y[:-d] * 0.45 * amount
    peak = np.max(np.abs(y)) or 1.0
    y = np.clip(y / peak * 0.9, -1, 1)
    with wave.open(path, "wb") as w:
        w.setparams(params)
        w.writeframes((y * 32767).astype(np.int16).tobytes())


class Voice:
    def __init__(self, cfg, on_start=None):
        self.cfg = cfg
        self.on_start = on_start            # called with (duration_seconds) when audio starts
        self.q = queue.Queue()
        self.dir = tempfile.mkdtemp(prefix="bolt_tts_")
        self.n = 0
        self.gen = 0
        self.busy = False                   # has something to say, or is saying it
        threading.Thread(target=self._worker, daemon=True).start()

    def update(self, cfg):
        self.cfg = cfg

    def say(self, text, interrupt=True):
        text = clean(text)
        if not text or not self.cfg.get("voice_on", True) or self.cfg.get("muted"):
            return
        if interrupt:
            self.stop()
        self.q.put((self.gen, text))
        self.busy = True

    def stop(self):
        self.gen += 1
        try:
            while True:
                self.q.get_nowait()
        except queue.Empty:
            pass
        if winsound:
            winsound.PlaySound(None, 0)

    # ------------------------------------------------------------------ worker thread
    def _worker(self):
        try:
            import pythoncom
            pythoncom.CoInitialize()
        except Exception:
            pass
        while True:
            if self.q.empty():
                self.busy = False
            gen, text = self.q.get()
            if gen != self.gen:
                continue
            self.busy = True
            try:
                self.n = (self.n + 1) % 4
                path = os.path.join(self.dir, f"say{self.n}.wav")
                if self.cfg.get("voice_engine") == "piper":
                    self._piper(text, path)
                else:
                    self._sapi(text, path)
                if is_robot(self.cfg.get("look")):                    # animals talk in the plain voice, no robot effect
                    robotize(path, float(self.cfg.get("voice_robot", 0.5)))
                if gen != self.gen:
                    continue
                with wave.open(path, "rb") as w:
                    dur = w.getnframes() / float(w.getframerate())
                if self.on_start:
                    self.on_start(dur)
                if winsound:
                    winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
                end = time.time() + dur
                while time.time() < end and gen == self.gen:  # wait so queued lines don't overlap
                    time.sleep(0.05)
            except Exception as e:
                print("voice error:", e)

    def _sapi(self, text, path):
        import win32com.client
        voice = win32com.client.Dispatch("SAPI.SpVoice")
        want = (self.cfg.get("voice_name") or "").lower()
        if want:
            voices = voice.GetVoices()
            for i in range(voices.Count):
                if want in voices.Item(i).GetDescription().lower():
                    voice.Voice = voices.Item(i)
                    break
        fmt = win32com.client.Dispatch("SAPI.SpAudioFormat")
        fmt.Type = 22  # 22 kHz 16-bit mono
        stream = win32com.client.Dispatch("SAPI.SpFileStream")
        stream.Format = fmt
        stream.Open(path, 3, False)
        voice.AudioOutputStream = stream
        voice.Rate = int(self.cfg.get("voice_rate", 1))
        voice.Volume = int(self.cfg.get("voice_volume", 100))
        pitch = int(self.cfg.get("voice_pitch", 4))
        voice.Speak(f'<pitch absmiddle="{pitch}">{escape(text)}</pitch>', 8)  # 8 = XML
        stream.Close()

    def _piper(self, text, path):
        exe = self.cfg.get("piper_exe") or "piper"
        model = self.cfg.get("piper_model") or ""
        subprocess.run([exe, "--model", model, "--output_file", path], input=text.encode("utf-8"),
                       capture_output=True, timeout=30, creationflags=NO_WINDOW, check=True)
