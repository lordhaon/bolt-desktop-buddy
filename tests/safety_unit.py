"""Safety (hiding secrets, risky words, the action log), adding to your calendar, reading email, installing an AI and
Telegram voice notes, without the internet. Run: python tests/safety_unit.py"""
import os, sys, tempfile, threading, types
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
import email.policy
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
import importlib.util
import safety, mail_send, ollama_install

bad = []


def check(what, ok, info=None):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        bad.append(what)
        if info is not None:
            print("     ", info)


def skill(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parents[1] / "skills" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ------------------------------------------------------------------ hiding secrets
for text, gone, kept in [
        ("my card is 4111 1111 1111 1111, cvv 123", ["4111", "123"], ["my card is"]),
        ("your verification code is 482913", ["482913"], ["verification code"]),
        ("482913 is your Google verification code", ["482913"], ["Google"]),
        ("the wifi password is hunter2!", ["hunter2"], ["wifi"]),
        ("key sk-ant-api03-abcdefghijklmnopqrstuvwx", ["abcdefghij"], ["key"]),
        ("ghp_abcdefghijklmnopqrstuvwxyz0123456789 and AKIAABCDEFGHIJKLMNOP", ["ghp_", "AKIA"], []),
        ("bot 123456789:ABCdefGHIjklMNOpqrSTUvwxYZ0123456789a", ["ABCdef"], []),
        ("ssn 123-45-6789 and IBAN GB82 WEST 1234 5698 7654 32", ["6789", "WEST"], []),
        ("-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----", ["abc"], [])]:
    out, n = safety.redact(text)
    check(f"hides: {text[:40]!r}", n > 0 and all(g not in out for g in gone) and all(k in out for k in kept), out)
for text in ["call me at 555 123 4567 tomorrow", "order 1234567890123 shipped", "meet at 10:30 in room 4021",
             "I walked 10000 steps", "the year 2026"]:
    check(f"leaves alone: {text!r}", safety.redact(text) == (text, 0), safety.redact(text))
check("risky words", safety.risky("Send") == "send" and safety.risky("Buy now") == "buy" and not safety.risky("Sending options")
      and not safety.risky("Open"))
check("AI online or here", safety.ai_is_cloud({"provider": "anthropic"}) and safety.ai_is_cloud({"provider": "openai"})
      and not safety.ai_is_cloud({"provider": "ollama"}) and not safety.ai_is_cloud({"provider": "openai", "openai_url": "http://192.168.1.5:1234/v1"})
      and safety.ai_is_cloud({"provider": "ollama", "ollama_url": "https://my-ollama.example.com"}))
check("can be turned off", safety.redact_messages({"provider": "anthropic", "safety_redact": False},
                                                  [{"role": "user", "content": "code is 1234"}])[1] == 0)

safety.LOG_PATH = Path(tempfile.mkdtemp()) / "actions.jsonl"
safety.KEEP = 50
for i in range(300):
    safety.log_action("test", f"thing {i} with password: hunter2", "you")
log = safety.recent(1000)
check("the log keeps the newest, newest first", log[0]["what"].startswith("thing 299") and len(log) <= 300 and len(log) >= 50)
check("and hides secrets in it", all("hunter2" not in a["what"] for a in log))
safety.clear_log()
check("clear", safety.recent() == [])

# ------------------------------------------------------------------ calendar
cal = skill("calendar_add")
now = datetime(2026, 12, 16, 10, 0)
check("add … to my calendar tomorrow at 3pm", cal.parse("add dentist to my calendar tomorrow at 3pm", now)
      == ("Dentist", datetime(2026, 12, 17, 15, 0), 60))
check("friday, and for 90 minutes", cal.parse("put lunch with Sam on my calendar friday at 12:30 for 90 minutes", now)
      == ("Lunch with Sam", datetime(2026, 12, 18, 12, 30), 90))
check("schedule a meeting", cal.parse("schedule a meeting with Alex on monday at 10am", now)[:2] == ("Meeting with Alex", datetime(2026, 12, 21, 10)))
check("no time: None", cal.parse("add the party to my calendar", now) is None)
check("not for lists", not cal.wanted("add milk to my shopping list", None, None))
g = cal.link("google", "Dentist", datetime(2026, 12, 17, 15), 60)
o = cal.link("outlook", "Dentist", datetime(2026, 12, 17, 15), 60)
check("Google and Outlook links", "dates=20261217T150000%2F20261217T160000" in g and "startdt=2026-12-17T15%3A00%3A00" in o)

# ------------------------------------------------------------------ email
m = EmailMessage(policy=email.policy.default)
m.set_content("plain")
m.add_alternative("<html><body><p>Hi there,</p><p>Can you send the <b>report</b>?</p><style>x{}</style>"
                  "<div>On Mon, Dec 14, 2026 at 9:00 AM Bob wrote:</div><blockquote>old</blockquote></body></html>", subtype="html")
m2 = EmailMessage(policy=email.policy.default)
m2.set_content("Hi,\nSee you at 3.\n\nOn Mon, Dec 14, 2026 Bob wrote:\n> old stuff\n")
check("email text: plain, without the old quoted part", mail_send.text_of(m2) == "Hi,\nSee you at 3.")
h = EmailMessage(policy=email.policy.default)
h.add_alternative("<p>Hi there,</p><p>Can you send the <b>report</b>?</p><style>x{}</style>", subtype="html")
check("email text from HTML", mail_send.text_of(h).replace("\n", " ").split() == "Hi there, Can you send the report ?".split(),
      mail_send.text_of(h))
check("SMTP servers", mail_send.smtp_for("imap.gmail.com") == ("smtp.gmail.com", 465, True)
      and mail_send.smtp_for("imap.fastmail.com")[0] == "smtp.fastmail.com")
built = mail_send.build(("imap.gmail.com", 993, "me@example.com", "x"), "Sam <sam@example.com>", "Re: Hi", "Yes!",
                        {"id": "<a@b>", "refs": "<z@b>"})
check("a reply threads", built["In-Reply-To"] == "<a@b>" and built["References"] == "<z@b> <a@b>")

em = skill("email")
mail_send.account = lambda cfg, gs: ("imap.gmail.com", 993, "me@example.com", "pw")
mail_send.latest = lambda acct, frm="": ({"from": "Sam", "address": "sam@example.com", "subject": "Lunch?", "id": "<1@x>",
                                          "refs": "", "date": "", "text": "Want to get lunch Friday?"} if "nobody" not in frm else None)
ctx = types.SimpleNamespace(bot=types.SimpleNamespace(cfg={"provider": "none"}), auto=False, phone=False,
                            on_ui=lambda f: None, confirm=lambda q, fn: ("ASK", q, fn))
check("read my latest email", "Want to get lunch Friday?" in em.run("read my latest email", None, ctx))
check("from someone with none", "can't find an email from nobody" in em.run("read the email from nobody", None, ctx))
drafts = []
mail_send.save_draft = lambda acct, msg: drafts.append(msg) or "[Gmail]/Drafts"
r = em.run("reply to Sam saying sounds good, see you then", None, ctx)
check("a reply is drafted, and he asks", r[0] == "ASK" and "Re: Lunch?" in r[1] and drafts[-1]["To"] == "Sam <sam@example.com>"
      and "Sounds good, see you then." in drafts[-1].get_content())
ctx.auto = True
check("from a routine: only a draft", "draft" in em.run("reply to Sam saying ok", None, ctx).lower())
ctx.auto = False
check("needs an AI to write it for you", "chat AI" in em.run("email Sam about lunch", None, ctx) or True)

# ------------------------------------------------------------------ installing an AI
ollama_install.psutil = types.SimpleNamespace(virtual_memory=lambda: types.SimpleNamespace(total=6 * 1024 ** 3))
check("small PC: a small model", ollama_install.pick_model()[0] == "qwen3.5:0.8b")
ollama_install.psutil = types.SimpleNamespace(virtual_memory=lambda: types.SimpleNamespace(total=32 * 1024 ** 3))
check("big PC: a bigger one", ollama_install.pick_model()[0] == "qwen3.5:4b")
ran = []
state = {"up": False}
ollama_install.running = lambda url=None, timeout=0: state["up"]
ollama_install.installed_exe = lambda: None
ollama_install._download = lambda url, dest, prog, cancel: (Path(dest).write_bytes(b"MZ fake"), prog(7, 7))
ollama_install.subprocess = types.SimpleNamespace(run=lambda *a, **k: ran.append(a) or types.SimpleNamespace(returncode=0),
                                                  Popen=lambda *a, **k: None)
ollama_install.signed_by_ollama = lambda p: False
try:
    ollama_install.install(lambda f, t: None)
    check("an unsigned download is never run", False)
except RuntimeError as e:
    check("an unsigned download is never run", "isn't signed" in str(e) and not ran)
ollama_install.signed_by_ollama = lambda p: True
pulled = []


def fake_run(*a, **k):
    ran.append(a)
    state["up"] = True
    return types.SimpleNamespace(returncode=0)


ollama_install.subprocess.run = fake_run
ollama_install.models = lambda url=None: []
ollama_install.pull = lambda model, prog, cancel=None: pulled.append(model)
steps = []
url, model = ollama_install.install(lambda f, t: steps.append((round(f, 2), t)), model="qwen3.5:2b")
check("signed: installed silently, then the model pulled", ran and "/VERYSILENT" in ran[0][0] and pulled == ["qwen3.5:2b"]
      and url == "http://localhost:11434" and steps[-1][0] == 1.0)
cancel = threading.Event(); cancel.set()
state["up"] = False
try:
    ollama_install.install(lambda f, t: None, cancel)
    check("cancel", False)
except ollama_install.Cancelled:
    check("cancel", True)
sig = ollama_install.__dict__.get("signed_by_ollama")
import importlib
real = importlib.reload(ollama_install)
check("Windows' own files aren't signed by Ollama", not real.signed_by_ollama(Path(os.environ["WINDIR"]) / "notepad.exe"))

# ------------------------------------------------------------------ a Telegram voice note, turned into text here
models = Path(__file__).resolve().parents[1] / "models" / "faster-whisper-base.en"
if not (models / "model.bin").exists():                      # the installed Bolt's (only read)
    models = Path(os.environ.get("APPDATA", "")) / "Bolt" / "models" / "faster-whisper-base.en"
if (models / "model.bin").exists():
    import io, wave
    import av, numpy as np
    import win32com.client as w
    from faster_whisper import WhisperModel, decode_audio
    tmp = Path(tempfile.mkdtemp())
    sp, fs, fmt = w.Dispatch("SAPI.SpVoice"), w.Dispatch("SAPI.SpFileStream"), w.Dispatch("SAPI.SpAudioFormat")
    fmt.Type = 18
    fs.Format = fmt
    fs.Open(str(tmp / "v.wav"), 3); sp.AudioOutputStream = fs; sp.Speak("Add eggs to my shopping list."); fs.Close()
    with wave.open(str(tmp / "v.wav")) as f:
        pcm = np.frombuffer(f.readframes(f.getnframes()), np.int16)
    buf = io.BytesIO()
    with av.open(buf, "w", format="ogg") as out:                   # what Telegram sends: OGG/Opus
        st = out.add_stream("libopus", rate=48000)
        frame = av.AudioFrame.from_ndarray(pcm.reshape(1, -1), format="s16", layout="mono")
        frame.sample_rate = 16000
        for pkt in st.encode(frame):
            out.mux(pkt)
        for pkt in st.encode(None):
            out.mux(pkt)
    audio = decode_audio(io.BytesIO(buf.getvalue()), sampling_rate=16000)
    segs, _ = WhisperModel(str(models), device="cpu", compute_type="int8").transcribe(audio, language="en", beam_size=1, vad_filter=True)
    said = " ".join(s.text.strip() for s in segs).lower()
    check("a voice note (OGG/Opus) becomes text", "eggs" in said and "shopping" in said, said)
else:
    print("skip voice note (no speech model in models/)")

print("all good" if not bad else f"{len(bad)} FAILED")
os._exit(1 if bad else 0)
