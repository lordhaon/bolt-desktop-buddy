"""Voice ID: Bolt answers only your voice, not the TV, a video, a coworker or his own speakers.

You read three short sentences once (Menu → Settings → Microphone → "Learn my voice"). A small offline speaker model
(WeSpeaker ResNet34, ~26 MB, from the sherpa-onnx model releases) turns each into a "voiceprint": 256 numbers that
describe how a voice sounds, not what it says. That's all that's kept (voiceprint.json in Bolt's data folder), and it
never leaves this PC. After that, a "Hey Bolt" (and what follows it) only counts when it sounds like you.

The model wants Kaldi-style 80-band log-mel filterbanks of 16 kHz audio at int16 scale, with each band's mean taken off
("global-mean"), which fbank() below makes with numpy.
"""
import hashlib
import json
import os
import threading

import numpy as np

from paths import MODELS_DIR

MODEL = MODELS_DIR / "voice-id" / "wespeaker_en_voxceleb_resnet34_LM.onnx"
MODEL_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/"
             "wespeaker_en_voxceleb_resnet34_LM.onnx")
MODEL_SHA256 = "ce2c5db3fb2c438f1d58de35577c951bc27ea0d41ef74968de4a480a1a59e39b"
MODEL_MB = 27
RATE = 16000
MIN_SECS = 0.6            # less speech than this can't be told apart: let it through
SENTENCES = [
    "What's the weather like today, and do I need a coat?",
    "Remind me to call the plumber at four o'clock.",
    "I'm going to read this so you know my voice.",
]
# How strict: the lowest match (cosine similarity to your voiceprint) that counts as you. Same-person scores are usually
# 0.5 to 0.8 and other people's 0 to 0.3 with this model; a short "Hey Bolt" scores a bit lower than a full sentence.
STRICTNESS = {"relaxed": 0.25, "normal": 0.35, "strict": 0.45}


def model_ready():
    return MODEL.exists()


def download(progress, cancel=None):
    """Fetch the speaker model (checked against its SHA-256). progress(fraction, text)."""
    import modeldl
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    part = MODEL.with_suffix(".dl")

    def prog(got, total):
        progress(got / total if total else 0, f"Voice ID model: {got / 1e6:.0f} of {(total or MODEL_MB * 1e6) / 1e6:.0f} MB")
    modeldl._fetch(MODEL_URL, part, prog, cancel)
    h = hashlib.sha256()
    with open(part, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    if h.hexdigest() != MODEL_SHA256:
        os.remove(part)
        raise RuntimeError("the voice ID model didn't download properly (it doesn't match). Try again.")
    os.replace(part, MODEL)
    progress(1.0, "Voice ID model ready!")


# ------------------------------------------------------------------ features
def _mel_banks(n_fft=512, bins=80, low=20.0, high=RATE / 2):
    mel = lambda f: 1127.0 * np.log(1.0 + f / 700.0)
    lo, hi = mel(low), mel(high)
    centers = lo + (hi - lo) * np.arange(bins + 2) / (bins + 1)
    freqs = mel(np.arange(n_fft // 2) * RATE / n_fft)          # Kaldi leaves out the Nyquist bin
    banks = np.zeros((bins, n_fft // 2 + 1), np.float32)
    for m in range(bins):
        left, c, right = centers[m], centers[m + 1], centers[m + 2]
        up = (freqs - left) / (c - left)
        down = (right - freqs) / (right - c)
        banks[m, :n_fft // 2] = np.maximum(0.0, np.minimum(up, down))
    return banks


_BANKS = None
_WINDOW = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(400) / 399)) ** 0.85       # Kaldi's "povey" window


def fbank(samples):
    """80 log-mel bands every 10 ms of int16-scale 16 kHz audio: (frames, 80), with each band's mean taken off."""
    global _BANKS
    if _BANKS is None:
        _BANKS = _mel_banks()
    x = np.asarray(samples, np.float32)
    if x.size < 400:
        return np.zeros((0, 80), np.float32)
    n = 1 + (x.size - 400) // 160
    idx = np.arange(400)[None, :] + 160 * np.arange(n)[:, None]
    frames = x[idx]
    frames = frames - frames.mean(axis=1, keepdims=True)                       # DC offset
    frames = np.concatenate([frames[:, :1] * (1 - 0.97), frames[:, 1:] - 0.97 * frames[:, :-1]], axis=1)
    frames = frames * _WINDOW
    power = np.abs(np.fft.rfft(frames, 512)) ** 2
    feats = np.log(np.maximum(power @ _BANKS.T, np.finfo(np.float32).eps))
    return (feats - feats.mean(axis=0, keepdims=True)).astype(np.float32)


def speech_only(pcm16):
    """The loud parts of the audio (10 ms frames above a level set from this clip), so pauses and room noise
    don't water the voiceprint down. int16 numpy array in and out."""
    a = np.asarray(pcm16, np.float32)
    n = a.size // 160
    if n == 0:
        return pcm16[:0]
    fr = a[:n * 160].reshape(n, 160)
    lv = np.sqrt((fr * fr).mean(axis=1))
    floor = np.percentile(lv, 20)
    keep = lv > max(floor * 2.5, 120.0)
    keep = np.convolve(keep.astype(float), np.ones(7), "same") > 0             # a little either side of each word
    return np.asarray(pcm16)[:n * 160].reshape(n, 160)[keep].reshape(-1)


# ------------------------------------------------------------------ the model
class VoiceID:
    """Loads the model when first needed. Thread-safe."""

    def __init__(self, path=None, model_path=None):
        self.path = path                         # voiceprint.json
        self.model_path = model_path or MODEL
        self._sess = None
        self._lock = threading.Lock()
        self.print = None                        # your voiceprint (256 numbers, unit length), or None
        self.samples = 0
        self.load()

    # ---- the voiceprint
    def load(self):
        self.print, self.samples = None, 0
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            v = np.asarray(d["print"], np.float32)
            if v.shape == (256,) and np.isfinite(v).all() and np.linalg.norm(v) > 0:
                self.print, self.samples = v / np.linalg.norm(v), int(d.get("samples", 0))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass

    @property
    def learned(self):
        return self.print is not None

    def save(self, prints):
        """Your voiceprint from a few recordings' embeddings."""
        v = np.mean([p / np.linalg.norm(p) for p in prints], axis=0)
        v = v / np.linalg.norm(v)
        tmp = self.path.with_suffix(".tmp")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps({"print": [round(float(x), 6) for x in v], "samples": len(prints)}), encoding="utf-8")
        os.replace(tmp, self.path)
        self.print, self.samples = v.astype(np.float32), len(prints)

    def forget(self):
        try:
            self.path.unlink()
        except OSError:
            pass
        self.print, self.samples = None, 0

    # ---- embeddings
    def _session(self):
        if self._sess is None:
            import onnxruntime as ort
            o = ort.SessionOptions()
            o.intra_op_num_threads, o.inter_op_num_threads = 2, 1
            o.log_severity_level = 3
            self._sess = ort.InferenceSession(str(self.model_path), o, providers=["CPUExecutionProvider"])
        return self._sess

    def embed(self, pcm):
        """256-number voiceprint of 16 kHz int16 audio (bytes or array), or None if there's too little speech in it."""
        a = np.frombuffer(pcm, np.int16) if isinstance(pcm, (bytes, bytearray)) else np.asarray(pcm, np.int16)
        a = speech_only(a)
        if a.size < MIN_SECS * RATE:
            return None
        feats = fbank(a.astype(np.float32))
        with self._lock:
            out = self._session().run(None, {"feats": feats[None]})[0][0]
        n = np.linalg.norm(out)
        return out / n if n > 0 else None

    def score(self, pcm):
        """How much it sounds like you, -1..1, or None if it can't tell (no voiceprint, too short, no model)."""
        if self.print is None:
            return None
        try:
            e = self.embed(pcm)
        except Exception as ex:
            print("voice ID failed:", ex)
            return None
        return None if e is None else float(np.dot(e, self.print))

    def is_you(self, pcm, threshold):
        """True/False, or None when it can't tell (then Bolt lets it through rather than going deaf)."""
        s = self.score(pcm)
        return None if s is None else s >= threshold
