"""Voice ID (voice_id.py, listen.py, voice_id_mixin.py), no sound card needed:
- the listener ignores a "Hey Bolt" (or a reply) in a voice that isn't yours, answers yours, and answers anyone when it's off
- "Learn my voice": three sentences, retries, and a voiceprint saved; "forget my voice", "voice ID off"
- with the real model (if it's downloaded, or BOLT_VOICE_MODEL points at it): two Windows voices told apart.
Run: python tests/voice_id_test.py"""
import os, sys, tempfile, time, types
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from pathlib import Path
import numpy as np
from PySide6.QtCore import QCoreApplication
app = QCoreApplication([])
import listen, voice_id, voice_id_mixin

bad = []


def check(what, ok):
    print(("ok   " if ok else "FAIL ") + what)
    ok or bad.append(what)


def wait(cond, secs=6):
    end = time.time() + secs
    while time.time() < end and not cond():
        app.processEvents(); time.sleep(0.01)
    app.processEvents()
    return cond()


# ------------------------------------------------------------------ a pretend mic, Vosk and voice
YOU, OTHER, QUIET = 3000, 3200, 40
queue = []


def say(level, n):
    queue.extend([level] * n)


class Stream:
    def read(self, n, exception_on_overflow=False):
        time.sleep(0.001)
        v = queue.pop(0) if queue else QUIET
        return np.full(n, v, np.int16).tobytes()

    def stop_stream(self): pass
    def close(self): pass


class PA:
    def get_device_count(self): return 1
    def get_device_info_by_index(self, i): return {"name": "Mic", "maxInputChannels": 1, "hostApi": 0}
    def get_default_input_device_info(self): return self.get_device_info_by_index(0)
    def open(self, **kw): return Stream()
    def terminate(self): pass


class Rec:
    """Hears "hey bolt" in any burst of 3+ loud chunks, when it goes quiet."""
    def __init__(self, *a): self.loud = 0
    def SetWords(self, on): pass
    def AcceptWaveform(self, c):
        if np.frombuffer(c, np.int16)[0] > 1000:
            self.loud += 1
            return False
        hit, self.loud = self.loud >= 3, 0
        return hit
    def Result(self):
        return '{"result": [{"word": "hey", "conf": 1.0}, {"word": "bolt", "conf": 1.0}]}'
    def FinalResult(self):
        return '{"text": "what time is it"}'


sys.modules["pyaudio"] = types.SimpleNamespace(PyAudio=PA, paInt16=8)
sys.modules["vosk"] = types.SimpleNamespace(Model=lambda p: object(), SetLogLevel=lambda n: None, KaldiRecognizer=Rec)
sys.modules["faster_whisper"] = types.SimpleNamespace(WhisperModel=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("none")))
listen.VOSK_MODEL = type("P", (), {"exists": lambda self: True, "__str__": lambda self: "x"})()
listen.mic_signature = lambda: ("Mic",)


class FakeVoice:
    learned = True

    def score(self, pcm):
        a = np.frombuffer(pcm, np.int16)
        loud = a[a > 1000]
        if loud.size < 1600 * 5:
            return None                                   # too short to tell
        return 0.8 if loud.mean() < (YOU + OTHER) / 2 else 0.1


got = {"woke": [], "heard": [], "stranger": [], "grabbed": []}
ls = listen.Listener("Bolt")
for k in got:
    getattr(ls, k).connect(got[k].append)
ls.voice, ls.voice_on = FakeVoice(), True
ls.start()
wait(lambda: ls.device == "Mic")


def clear():
    for v in got.values():
        v.clear()


def scene(wake_voice, command_voice):
    clear()
    say(QUIET, 5); say(wake_voice, 8); say(QUIET, 2); say(command_voice, 10); say(QUIET, 14)
    wait(lambda: not queue and (got["heard"] or got["stranger"]), 8)
    wait(lambda: False, 0.3)


scene(YOU, YOU)
check("your voice: he wakes and hears you", got["woke"] == ["hey bolt"] and got["heard"] == ["what time is it"])
scene(OTHER, OTHER)
check("someone else's \"Hey Bolt\": ignored", got["woke"] == [] and got["heard"] == [] and len(got["stranger"]) >= 1)

clear()
say(QUIET, 3); say(YOU, 3); say(QUIET, 2); say(OTHER, 10); say(QUIET, 14)      # a short wake (can't tell) and a stranger
wait(lambda: not queue and got["heard"], 8)
check("too short to tell at the wake word: the command is checked with it", got["woke"] == ["hey bolt"] and got["heard"] == [""])

ls.voice_on = False
scene(OTHER, OTHER)
check("voice ID off: he answers anyone", got["woke"] == ["hey bolt"] and got["heard"] == ["what time is it"])
ls.voice_on = True

clear()
ls.follow_up(4)
wait(lambda: got["woke"], 2)
say(QUIET, 3); say(OTHER, 10); say(QUIET, 12); say(YOU, 10); say(QUIET, 12)
wait(lambda: got["heard"], 8)
check("waiting for your answer: someone else talking doesn't count, you do",
      got["heard"] == ["what time is it"] and len(got["stranger"]) == 1)

clear()
ls.grab(3)
say(QUIET, 2); say(YOU, 12); say(QUIET, 12)
check("grab: what you say next comes back as audio", wait(lambda: got["grabbed"], 6) and len(got["grabbed"][0]) > 12 * 3200)
clear()
ls.grab(0.5)
check("grab: nothing said: empty", wait(lambda: got["grabbed"], 4) and got["grabbed"] == [b""])
ls.stop()

# ------------------------------------------------------------------ learning, on a pretend bot
tmp = Path(tempfile.mkdtemp())


class FakeID(voice_id.VoiceID):
    def embed(self, pcm):
        if len(pcm) < 1000:
            return None
        v = np.zeros(256, np.float32); v[0] = 1; v[1] = pcm[0] / 255
        return v / np.linalg.norm(v)


class Grabber:
    def __init__(self):
        self.grabs, self.voice, self.voice_on, self.voice_strict = 0, None, False, 0.35
        self.stranger = types.SimpleNamespace(connect=lambda f: None)
        self.grabbed = types.SimpleNamespace(connect=lambda f: None)
        self.thread = None
    def grab(self, secs): self.grabs += 1
    def stop(self): pass


class B(voice_id_mixin.VoiceIDMixin):
    def __init__(self):
        self.cfg, self.said = {"name": "Bolt", "listen": True}, []
        self.listener = Grabber()
        self.skill_mgr = types.SimpleNamespace(save_config=lambda c: None)
    def say(self, t, secs=8, voice=True): self.said.append(t)
    def effect(self, *a): pass


voice_id.model_ready = lambda: True
b = B()
b.init_voice_id(tmp / "voiceprint.json")
b.voiceid = FakeID(tmp / "voiceprint.json")
b.listener.voice = b.voiceid
b._vid_warm = lambda: None
check("not learned: off", b.voice_id_state()[0] == "not learned" and not b.listener.voice_on)
check("\"forget my voice\" before learning", "nothing to forget" in b.voice_id_command("forget my voice"))
check("\"learn my voice\" starts it", b.voice_id_command("learn my voice") == "" and b.listener.grabs == 1
      and "1/3" in b.said[-1] and voice_id.SENTENCES[0] in b.said[-1])
b._vid_grabbed(b"")
check("nothing heard: that one again", b.listener.grabs == 2 and "1/3" in b.said[-1])
b._vid_grabbed(b"\x10" * 32000)
b._vid_grabbed(b"\x12" * 32000)
check("on to the third", "3/3" in b.said[-1] and voice_id.SENTENCES[2] in b.said[-1])
b._vid_grabbed(b"\x11" * 32000)
check("learned: saved and on", (tmp / "voiceprint.json").exists() and b.listener.voice_on and b.cfg["voice_id"]
      and b.voice_id_state()[0] == "on" and "only answer you" in b.said[-1])
check("loads again from the file", voice_id.VoiceID(tmp / "voiceprint.json").learned)
check("\"voice ID off\"", "off" in b.voice_id_command("voice ID off") and not b.listener.voice_on and b.voice_id_state()[0] == "off")
check("\"only listen to me\"", "on" in b.voice_id_command("only listen to me") and b.listener.voice_on)
check("\"listen to everyone\"", b.voice_id_command("listen to everyone") and not b.listener.voice_on)
check("\"turn on voice ID\"", b.voice_id_command("turn on voice ID") and b.listener.voice_on)
b.set_voice_id_strict("strict")
check("strictness", b.listener.voice_strict == voice_id.STRICTNESS["strict"])
check("other things aren't voice ID", b.voice_id_command("forget that my dog is called Max") is None
      and b.voice_id_command("what's my voice like") is None)
check("\"forget my voice\"", "deleted" in b.voice_id_command("forget my voice") and not (tmp / "voiceprint.json").exists()
      and not b.listener.voice_on and b.voice_id_state()[0] == "not learned")

b.learn_voice()
for _ in range(3):
    b._vid_grabbed(b"")
check("three misses: stops and says to check the mic", b._vid_learn is None and "Microphone" in b.said[-1])


class Odd(FakeID):
    def embed(self, pcm):
        v = np.zeros(256, np.float32); v[pcm[0] % 3] = 1
        return v


b.voiceid = Odd(tmp / "voiceprint.json")
b.learn_voice()
for c in (b"\x00", b"\x01", b"\x02"):
    b._vid_grabbed(c * 32000)
check("three different voices: not saved", not b.voiceid.learned and "same voice" in b.said[-1])

# ------------------------------------------------------------------ the real model, if it's here
model = Path(os.environ.get("BOLT_VOICE_MODEL", voice_id.MODEL))
if model.exists():
    import wave
    import win32com.client as w
    lines = voice_id.SENTENCES + ["Hey Bolt, can you play some music?", "Remind me about the dentist tomorrow morning."]
    sp = w.Dispatch("SAPI.SpVoice")
    clips = []
    for vi, tok in enumerate(list(sp.GetVoices())[:2]):
        sp.Voice = tok
        for li, text in enumerate(lines):
            fs, fmt = w.Dispatch("SAPI.SpFileStream"), w.Dispatch("SAPI.SpAudioFormat")
            fmt.Type = 18                                          # 16 kHz 16-bit mono
            fs.Format = fmt
            p = str(tmp / f"{vi}_{li}.wav")
            fs.Open(p, 3); sp.AudioOutputStream = fs; sp.Speak(text); fs.Close()
            with wave.open(p) as f:
                clips.append((vi, li, f.readframes(f.getnframes())))
    real = voice_id.VoiceID(tmp / "real.json", model_path=model)
    real.save([real.embed(c) for v, l, c in clips if v == 0 and l < 3])
    t = voice_id.STRICTNESS["normal"]
    mine = [real.score(c) for v, l, c in clips if v == 0 and l >= 3]
    theirs = [real.score(c) for v, l, c in clips if v == 1]
    print("   same voice", [round(s, 2) for s in mine], "other voice", [round(s, 2) for s in theirs])
    check("real model: the learned voice passes", all(s >= t for s in mine))
    check("real model: the other voice doesn't", all(s < t for s in theirs))
else:
    print("skip real-model check (no model at", model, ")")

print("all good" if not bad else f"{len(bad)} FAILED")
os._exit(1 if bad else 0)
