"""Wake word + speech-to-text, all offline.

Vosk listens all the time for "hey <name>" / "okay <name>" using a tiny grammar (cheap on CPU).
After the wake word we record until you stop talking, then Whisper (faster-whisper, base.en)
turns it into text. With voice ID on (voice_id.py), a wake phrase or a reply only counts if it sounds like you.
"""
import json
import math
import os
import re
import struct
import threading
import time
import wave

import numpy as np
from PySide6.QtCore import QObject, Signal

from paths import MODELS_DIR
VOSK_MODEL = MODELS_DIR / "vosk-model-small-en-us-0.15"
WHISPER_ROOT = MODELS_DIR / "whisper"                       # Hugging Face cache layout (older downloads)
WHISPER_DIR = MODELS_DIR / "faster-whisper-base.en"        # plain folder (what the setup wizard downloads)


def models_ready():
    return VOSK_MODEL.exists()
RATE = 16000
CHUNK = 1600                # 0.1 s
WAKE_PREFIXES = ("hey", "okay", "hi")       # "ok" is treated as "okay"

os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_OFFLINE", "1")          # models are already in ./models
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")


def find_mic(pa, want=""):
    """Index of the input device whose name contains `want` (None = Windows default)."""
    if not want:
        return None
    for i in range(pa.get_device_count()):
        d = pa.get_device_info_by_index(i)
        if d.get("maxInputChannels", 0) > 0 and want.lower() in d["name"].lower():
            return i
    return None


def mic_signature():
    """What Windows has for microphones right now: their names and which is the default. From winmm, which (unlike
    PortAudio's list, read once when it starts) sees a headset plugged in or a new default straight away. None if unknown."""
    try:
        import ctypes
        from ctypes import wintypes

        class Caps(ctypes.Structure):
            _fields_ = [("wMid", wintypes.WORD), ("wPid", wintypes.WORD), ("vDriverVersion", wintypes.UINT),
                        ("szPname", wintypes.WCHAR * 32), ("dwFormats", wintypes.DWORD), ("wChannels", wintypes.WORD),
                        ("wReserved1", wintypes.WORD)]
        winmm = ctypes.windll.winmm
        names = []
        for i in range(winmm.waveInGetNumDevs()):
            c = Caps()
            if winmm.waveInGetDevCapsW(i, ctypes.byref(c), ctypes.sizeof(c)) == 0:
                names.append(c.szPname)
        dev, flags = wintypes.DWORD(), wintypes.DWORD()
        preferred = dev.value if winmm.waveInMessage(wintypes.HANDLE(-1), 0x2015, ctypes.byref(dev), ctypes.byref(flags)) == 0 else -1
        return tuple(names), preferred                     # 0x2015: DRVM_MAPPER_PREFERRED_GET on WAVE_MAPPER
    except Exception:
        return None


def list_mics():
    import pyaudio
    pa = pyaudio.PyAudio()
    try:
        names = []
        for i in range(pa.get_device_count()):
            d = pa.get_device_info_by_index(i)
            if d.get("maxInputChannels", 0) > 0 and d.get("hostApi") == 0 and d["name"] not in names:
                names.append(d["name"])
        return names
    finally:
        pa.terminate()


def rms(chunk):
    a = np.frombuffer(chunk, dtype=np.int16).astype(np.float32)
    return float(np.sqrt(np.mean(a * a))) if a.size else 0.0


def make_chime(path, notes, dur=0.11, vol=0.35):
    """Little sine 'bloop' WAV: a rising pair for listening, falling for done."""
    sr = 22050
    frames = []
    for f in notes:
        n = int(sr * dur)
        for i in range(n):
            env = min(1.0, i / (sr * 0.01)) * (1 - i / n) ** 1.5
            v = math.sin(2 * math.pi * f * i / sr) + 0.3 * math.sin(4 * math.pi * f * i / sr)
            frames.append(struct.pack("<h", int(v * env * vol * 32767 / 1.3)))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(b"".join(frames))


DONE = re.compile(r"(?:(?:no|nope|okay|ok|great|cool|alright|all right|yeah)[\s,.!]+)*(?:thanks?(?:\s+(?:you|a lot|so much))?|no thanks|that'?s (?:all|it|everything)"
                  r"|(?:good)?bye(?:[\s-]bye)?|i'?m (?:good|done)|nothing(?:\s+else)?|never ?mind)(?:[\s,.!]+(?:thanks?(?:\s+you)?|bye|bolt))*[\s.!]*", re.I)


def is_question(text):
    """Is he asking you something? (The last sentence that isn't just an emoji or an aside in brackets.)"""
    t = re.sub(r"\([^)]*\)\s*$", "", text.strip()).strip()
    t = re.sub(r"[^\w?!.,'’\"”)]+$", "", t).rstrip("\"”’')")
    return t.endswith("?") or bool(re.search(r"\?[^.!?]{0,60}[.!]?$", t)) or "(yes or no)" in text


FOLLOW = "follow-up"         # woke: not the wake phrase, waiting for an answer


class Listener(QObject):
    ready = Signal(str)          # "" when ready, else an error message
    woke = Signal(str)           # the wake phrase heard
    level = Signal(float)        # 0..1 mic level while recording
    thinking = Signal()          # recording finished, transcribing
    heard = Signal(str)          # what you said ("" = nothing)
    using = Signal(str)          # the mic he switched to, after it changed (a headset plugged in, a new default)
    trouble = Signal(str)        # "silent": the mic sends nothing at all (blocked in Windows privacy, or muted)
    stranger = Signal(float)     # voice ID: someone (or something) that isn't you said it, with how like you it sounded
    grabbed = Signal(bytes)      # the audio asked for with grab() (b"" if you didn't say anything)

    def __init__(self, name="Bolt", mic="", sensitivity=0.6, is_busy=None):
        super().__init__()
        self.name = name
        self.mic = mic
        self.sensitivity = sensitivity
        self.is_busy = is_busy or (lambda: False)
        self.enabled = True
        self._force = False
        self._follow = 0.0       # how long to wait for an answer to what he just said (0 = not)
        self._grammar_dirty = False
        self._stop = threading.Event()
        self.thread = None
        self.whisper = None
        self.device = ""             # the mic that's open
        self.live_level = 0.0        # 0..1, how loud the mic is right now (Settings shows it)
        self._reopen = False
        self.hotwords = ""           # names Whisper should expect: your apps and sites (hotwords.py)
        self.voice = None            # voice_id.VoiceID: only answer you, once it has learned your voice
        self.voice_on = False
        self.voice_strict = 0.35
        self._grab = 0.0             # grab(): record this long for "Learn my voice", instead of listening for him

    # ---- control
    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self._stop.clear()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def stop(self):
        self._stop.set()

    def reopen(self, mic):
        """Switch to another mic ("" = the Windows default) without stopping: the running loop opens it next."""
        self.mic = mic
        self._reopen = True
        if not (self.thread and self.thread.is_alive()):
            self.start()

    def listen_now(self):
        """Skip the wake word (menu 'Listen now' / push to talk)."""
        self._force = True

    def grab(self, secs=8.0):
        """Record what you say next (for learning your voice) and hand it over with `grabbed`, without answering it."""
        self._grab = float(secs)
        if not (self.thread and self.thread.is_alive()):
            self.start()

    def _not_you(self, pcm):
        """Voice ID says it wasn't you. (Off, not learned yet, or too short to tell: it's let through.)"""
        v = self.voice
        if not (self.voice_on and v is not None and v.learned):
            return False
        s = v.score(pcm)
        if s is None or s >= self.voice_strict:
            return False
        self.stranger.emit(s)
        return True

    def follow_up(self, secs):
        """He just said something: listen for your answer for a while, without the wake word. Quiet if there isn't one."""
        self._follow = float(secs)

    def without_wake(self, text):
        """What you said, without a "hey Bolt" you didn't need."""
        pre = "|".join(WAKE_PREFIXES + ("ok",))
        return re.sub(rf"^\W*(?:{pre})[\s,]+{re.escape(self.name)}\b[\s,.!]*", "", text.strip(), flags=re.I).strip()

    def set_name(self, name):
        self.name = name
        self._grammar_dirty = True

    # ---- worker
    def _grammar(self):
        words = " ".join(w for w in self.name.lower().replace("-", " ").split() if w.isalpha())
        phrases = [f"{p} {words}" for p in WAKE_PREFIXES]
        # decoys soak up similar-sounding chatter so it doesn't get forced into the wake phrase
        decoys = ["hey", "okay", "hi", "hello", "yeah", "the", "a", "and", "what", "how", "about", words]
        return json.dumps(phrases + decoys + ["[unk]"])

    def _make_rec(self, model):
        from vosk import KaldiRecognizer
        rec = KaldiRecognizer(model, RATE, self._grammar())
        rec.SetWords(True)
        self._grammar_dirty = False
        return rec

    def _load_whisper(self):
        try:
            from faster_whisper import WhisperModel
            if (WHISPER_DIR / "model.bin").exists():
                self.whisper = WhisperModel(str(WHISPER_DIR), device="cpu", compute_type="int8", cpu_threads=4)
            else:
                self.whisper = WhisperModel("base.en", device="cpu", compute_type="int8",
                                            download_root=str(WHISPER_ROOT), local_files_only=True,
                                            cpu_threads=4)
        except Exception as e:
            print("whisper unavailable, falling back to vosk:", e)
            self.whisper = None

    def _wake_hit(self, result):
        """Wake phrase in a Vosk result, with every word confident enough."""
        words = result.get("result") or []
        text = ["okay" if w["word"] == "ok" else w["word"] for w in words]
        name = [w for w in self.name.lower().replace("-", " ").split() if w.isalpha()]
        if not name:
            return None
        for i in range(len(text) - len(name)):
            if text[i] in WAKE_PREFIXES and text[i + 1:i + 1 + len(name)] == name:
                conf = min(1.0 if text[i] == "okay" else words[i]["conf"],      # ok/okay split their score
                           *(w["conf"] for w in words[i + 1:i + 1 + len(name)]))
                if conf >= self.sensitivity:
                    more = len(text) > i + 1 + len(name)          # kept talking: "hey bolt what time is it"
                    return " ".join(text[i:i + 1 + len(name)]), more
        return None

    def _open(self):
        """(PyAudio, stream, the mic's name). A fresh PyAudio each time, so it sees mics plugged in since."""
        import pyaudio
        pa = pyaudio.PyAudio()
        try:
            idx = find_mic(pa, self.mic)
            info = pa.get_device_info_by_index(idx) if idx is not None else pa.get_default_input_device_info()
            stream = pa.open(format=pyaudio.paInt16, channels=1, rate=RATE, input=True,
                             frames_per_buffer=CHUNK, input_device_index=idx)
        except Exception as e:
            pa.terminate()
            if "-9996" in str(e) or "Invalid device" in str(e) or "no default" in str(e).lower():
                raise RuntimeError("I can't find a microphone. Plug one in, or pick yours in Menu → Settings.") from e
            raise
        return pa, stream, info.get("name", "")

    def _wait(self, secs, sig):
        """Up to secs, sooner if you stop him or the mics change."""
        end = time.time() + secs
        while time.time() < end and not self._stop.is_set():
            time.sleep(0.25)
            if sig is not None and mic_signature() != sig:
                return

    def _run(self):
        try:
            from vosk import Model, SetLogLevel
            SetLogLevel(-1)
            if not VOSK_MODEL.exists():
                raise RuntimeError("the voice models aren't downloaded yet (right-click me → Menu → Settings → Setup…)")
            model = Model(str(VOSK_MODEL))
            self._vosk_model = model
        except Exception as e:
            self.ready.emit(f"Speech didn't start: {e}")
            return
        threading.Thread(target=self._load_whisper, daemon=True).start()
        first, told, last = True, False, ""
        while not self._stop.is_set():
            sig = mic_signature()
            try:
                pa, stream, name = self._open()
            except Exception as e:
                if not told:                                # say it once, then keep trying quietly
                    self.ready.emit(f"Speech didn't start: {e}")
                    told = True
                self._wait(5, sig)
                continue
            self.device = name
            if first:
                self.ready.emit("")
            elif name != last:
                self.using.emit(name)
            elif told:
                self.using.emit(name)                       # back after it failed
            first, told, last = False, False, name
            try:
                self._listen(stream, model, sig)
            except Exception as e:                          # unplugged, or the device went away
                print("mic stopped:", e)
                self._wait(1, None)
            finally:
                try:
                    stream.stop_stream()
                    stream.close()
                except Exception:
                    pass
                pa.terminate()
                self.live_level = 0.0

    def _listen(self, stream, model, sig):
        """Until you stop him, or the mics change (then he opens the right one again)."""
        rec = self._make_rec(model)
        noise = 200.0
        utt = []                 # audio of the phrase Vosk is currently working on
        n, zeros, warned = 0, 0, False
        while not self._stop.is_set():
            chunk = stream.read(CHUNK, exception_on_overflow=False)
            n += 1
            if self._reopen or (n % 30 == 0 and mic_signature() != sig):
                self._reopen = False
                return
            if not any(chunk):
                zeros += 1
                if zeros == 80 and not warned:              # 8 s of pure nothing: no real mic is that quiet
                    warned = True
                    self.trouble.emit("silent")
            else:
                zeros = 0
            level = rms(chunk)
            self.live_level = min(1.0, level / 3000)
            if self._grammar_dirty:
                rec = self._make_rec(model)
            if self._grab:
                secs, self._grab = self._grab, 0.0
                frames, started = self._capture(stream, max(noise, 150.0), time.time() + secs, False, limit=12)
                self.grabbed.emit(b"".join(frames) if started else b"")
                rec, utt = self._make_rec(model), []
                continue
            follow, self._follow = self._follow, 0.0
            if follow and not self._force and self.enabled and not self.is_busy():
                self.woke.emit(FOLLOW)
                self._record(stream, noise, follow)
                rec = self._make_rec(model)
                utt = []
                continue
            if self._force:
                self._force = False
                self.woke.emit("")
                self._record(stream, noise)
                rec = self._make_rec(model)
                continue
            if not self.enabled or self.is_busy():
                if utt:
                    rec = self._make_rec(model)   # forget half-heard audio (e.g. his own voice)
                    utt = []
                continue
            noise = noise * 0.98 + min(level, noise * 3) * 0.02     # background loudness
            utt.append(chunk)
            if rec.AcceptWaveform(chunk):
                hit = self._wake_hit(json.loads(rec.Result()))
                said = b"".join(utt)
                utt = []
                if hit and self._not_you(said):
                    hit = None                                  # not your voice: the TV, a video, someone else
                    rec = self._make_rec(model)
                if hit:
                    phrase, more = hit
                    self.woke.emit(phrase)
                    text = self._after_name(self._transcribe(said)) if more else ""
                    if text:
                        self.thinking.emit()
                        self.heard.emit(text)
                    else:
                        self._record(stream, noise, wake=said)
                    rec = self._make_rec(model)
            elif len(utt) > 150:
                utt = utt[-150:]                                # never keep more than 15 s

    def _record(self, stream, noise, follow=0.0, wake=None):
        """Record until you've stopped talking, then transcribe. With follow: wait that long for you to start, and shrug off
        noises that weren't words (or someone else's voice). wake: the "Hey Bolt" audio before it, checked along with it
        by voice ID (None and no follow: you pressed Listen now, so it's you)."""
        until = time.time() + (follow or 6)
        while True:
            frames, started = self._capture(stream, noise, until, bool(follow))
            if not started:
                self.thinking.emit()
                return self.heard.emit("")
            if not follow:
                self.thinking.emit()
            pcm = b"".join(frames)
            if (follow or wake is not None) and self._not_you((wake or b"") + pcm):
                if follow and not self._stop.is_set() and time.time() < until:
                    continue                                    # someone else talking: keep waiting for you
                if follow:
                    self.thinking.emit()
                return self.heard.emit("")
            text = self._transcribe(pcm)
            if text or not follow or self._stop.is_set() or time.time() > until:
                if follow:
                    self.thinking.emit()
                return self.heard.emit(text)

    def _capture(self, stream, noise, until, follow, limit=15):
        """Audio until you've stopped talking (or `limit` seconds), and whether you started before `until`."""
        thresh = max(noise * 2.8, 350.0)
        frames, started, quiet, t0 = [], False, 0, 0.0
        while not self._stop.is_set():
            chunk = stream.read(CHUNK, exception_on_overflow=False)
            frames.append(chunk)
            lv = rms(chunk)
            self.live_level = min(1.0, lv / 3000)
            self.level.emit(min(1.0, lv / (thresh * 4)))
            if lv > thresh:
                if not started:
                    started, t0 = True, time.time()
                quiet = 0
            else:
                quiet += 1
            if not started and follow:
                if not self.enabled or self._force or self.is_busy():      # he's talking again, or you pressed Listen now
                    return frames, False
                del frames[:-5]                                          # a bit of what came just before you spoke
            if (not started and time.time() > until) or (started and (quiet >= 9 or time.time() - t0 > limit)):
                break
        return frames, started

    def _after_name(self, text):
        """'Hey Bolt, what time is it?' -> 'what time is it?'"""
        low = text.lower()
        for w in self.name.lower().split()[-1:]:
            k = low.find(w)
            if k >= 0:
                return text[k + len(w):].lstrip(" ,.!?-").strip()
        return ""

    def _transcribe(self, pcm):
        audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        if self.whisper is None:
            from vosk import KaldiRecognizer
            r = KaldiRecognizer(self._vosk_model, RATE)
            r.AcceptWaveform(pcm)
            return json.loads(r.FinalResult()).get("text", "").strip()
        try:
            segs, _ = self.whisper.transcribe(audio, language="en", beam_size=1, vad_filter=False,
                                              condition_on_previous_text=False, without_timestamps=True,
                                              hotwords=self.hotwords or None)
            text = " ".join(s.text.strip() for s in segs if s.no_speech_prob < 0.7).strip()
        except Exception as e:
            print("transcribe failed:", e)
            return ""
        if text.lower().strip(" .!") in ("", "you", "thank you", "thanks for watching", "bye"):
            return ""          # Whisper's favourite hallucinations on near-silence
        return text
