"""The listener with a pretend mic (no sound card needed): it tells you when the mic sends pure silence, comes back after
the mic is unplugged, switches when you pick another mic, and follows Windows to a newly plugged-in default.
Run: python tests/mic_test.py"""
import os, sys, time, types
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QCoreApplication
app = QCoreApplication([])
import listen

world = {"devices": ["Laptop Mic"], "default": 0, "silent": False, "unplug": False, "opened": []}


class Stream:
    def __init__(self, name):
        self.name = name

    def read(self, n, exception_on_overflow=False):
        time.sleep(0.002)
        if world["unplug"] and self.name == "USB Headset":
            raise OSError("[Errno -9999] Unanticipated host error")
        if world["silent"]:
            return b"\0" * (2 * n)
        return (b"\x10\x02" * n)

    def stop_stream(self): pass
    def close(self): pass


class PA:
    def __init__(self):
        self.devs = [{"name": d, "maxInputChannels": 1, "hostApi": 0} for d in world["devices"]]

    def get_device_count(self): return len(self.devs)
    def get_device_info_by_index(self, i): return self.devs[i]
    def get_default_input_device_info(self):
        if not self.devs:
            raise OSError("[Errno -9996] Invalid input device (no default output device)")
        return self.devs[world["default"]]

    def open(self, input_device_index=None, **kw):
        name = self.devs[input_device_index if input_device_index is not None else world["default"]]["name"]
        world["opened"].append(name)
        return Stream(name)

    def terminate(self): pass


sys.modules["pyaudio"] = types.SimpleNamespace(PyAudio=PA, paInt16=8)


class Rec:
    def __init__(self, *a): pass
    def SetWords(self, on): pass
    def AcceptWaveform(self, c): return False


sys.modules["vosk"] = types.SimpleNamespace(Model=lambda p: object(), SetLogLevel=lambda n: None, KaldiRecognizer=Rec)
sys.modules["faster_whisper"] = types.SimpleNamespace(WhisperModel=lambda *a, **k: None)
listen.VOSK_MODEL = type("P", (), {"exists": lambda self: True, "__str__": lambda self: "x"})()
listen.mic_signature = lambda: (tuple(world["devices"]), world["default"])

bad = []


def check(what, ok):
    print(("ok   " if ok else "FAIL ") + what)
    ok or bad.append(what)


got = {"ready": [], "using": [], "trouble": []}
ls = listen.Listener("Bolt")
ls.ready.connect(got["ready"].append)
ls.using.connect(got["using"].append)
ls.trouble.connect(got["trouble"].append)


def wait(cond, secs=6):
    end = time.time() + secs
    while time.time() < end and not cond():
        app.processEvents(); time.sleep(0.01)
    app.processEvents()
    return cond()


ls.start()
check("starts on the Windows default", wait(lambda: got["ready"] == [""] and ls.device == "Laptop Mic"))
check("and shows how loud it is", wait(lambda: ls.live_level > 0))

world["silent"] = True
check("pure silence: he says so", wait(lambda: got["trouble"] == ["silent"]))
world["silent"] = False

world["devices"].append("USB Headset"); world["default"] = 1
check("a headset plugged in as the new default: he switches", wait(lambda: ls.device == "USB Headset" and got["using"][-1:] == ["USB Headset"]))

world["unplug"] = True; world["devices"].remove("USB Headset"); world["default"] = 0
check("unplugged: back on the laptop mic", wait(lambda: ls.device == "Laptop Mic" and ls.thread.is_alive()))
world["unplug"] = False

world["devices"].append("USB Headset")
ls.reopen("headset")
check("picked by name in Settings: switches without stopping", wait(lambda: ls.device == "USB Headset"))
ls.reopen("")
check("and back to the default", wait(lambda: ls.device == "Laptop Mic"))

ls.stop()
check("stops", wait(lambda: not ls.thread.is_alive()))

world.update(devices=[], default=0, opened=[])
got["ready"].clear()
ls2 = listen.Listener("Bolt")
ls2.ready.connect(got["ready"].append)
ls2.using.connect(got["using"].append)
ls2.start()
check("no mic at all: he says so once", wait(lambda: len(got["ready"]) == 1 and "can't find a microphone" in got["ready"][0]))
world["devices"].append("USB Headset")
check("then plugged in: he starts hearing", wait(lambda: ls2.device == "USB Headset", 8))
ls2.stop()
print("all good" if not bad else f"{len(bad)} FAILED")
os._exit(1 if bad else 0)
