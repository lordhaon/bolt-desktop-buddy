"""Voice ID on the bot: learning your voice, turning it on and off, and what he says about it (voice_id.py does the work).

Say "learn my voice" (or Menu → Settings → Microphone → Learn my voice) and read the three sentences he shows you. After that
he only answers your voice. "forget my voice" deletes the voiceprint, "voice ID off/on" pauses it. The strictness is in
Settings too ("voice_id_strict": relaxed, normal or strict).
"""
import re
import threading
import time

from PySide6.QtCore import QObject, Signal

import voice_id

LEARN = re.compile(r"^(?:please\s+)?(?:learn|remember|record|train\s+on|re-?learn)\s+my\s+voice\W*$|^voice\s+id\s+setup\W*$", re.I)
FORGET = re.compile(r"^(?:please\s+)?(?:forget|delete|remove|erase)\s+my\s+voice(?:\s*print)?\W*$", re.I)
TOGGLE = re.compile(r"^(?:turn\s+)?(?:voice\s+id|only\s+(?:answer|listen\s+to)\s+me)\s+(on|off)\W*$"
                    r"|^turn\s+(on|off)\s+(?:voice\s+id|only\s+(?:answering|listening\s+to)\s+me)\W*$"
                    r"|^(?:(listen|answer)\s+to\s+everyone|(only)\s+(?:listen\s+to|answer)\s+me)\W*$", re.I)


class _Main(QObject):
    """Runs a function on the main thread from a worker."""
    run = Signal(object)

    def __init__(self):
        super().__init__()
        self.run.connect(lambda f: f())


class VoiceIDMixin:
    """Needs the listener (self.listener) first."""

    def init_voice_id(self, path):
        self.voiceid = voice_id.VoiceID(path)
        self._vid_main = _Main()
        self._vid_learn = None            # while learning: {"i": sentence, "prints": [...], "tries": n}
        self.vid_status = ""              # what the Settings page shows while learning
        self.vid_last_stranger = None     # (when, score) of the last voice he ignored
        self.vid_ignored = 0
        self.listener.voice = self.voiceid
        self.listener.stranger.connect(self._vid_stranger)
        self.listener.grabbed.connect(self._vid_grabbed)
        self.apply_voice_id()

    def apply_voice_id(self):
        on = bool(self.cfg.get("voice_id", False)) and self.voiceid.learned and voice_id.model_ready()
        self.listener.voice_on = on
        self.listener.voice_strict = voice_id.STRICTNESS.get(self.cfg.get("voice_id_strict", "normal"), 0.35)
        if on:                                            # load the model now, not on your first "Hey Bolt"
            threading.Thread(target=self._vid_warm, daemon=True).start()
        self._vid_changed()

    def _vid_warm(self):
        try:
            self.voiceid._session()
        except Exception as e:
            print("voice ID model:", e)

    def _vid_changed(self):
        page = getattr(self, "_voice_id_page", None)
        if page is not None:
            page()

    def voice_id_state(self):
        """("off" | "on" | "not learned" | "learning", a line for Settings)."""
        if self._vid_learn is not None:
            return "learning", self.vid_status
        if not self.voiceid.learned:
            return "not learned", "He answers anyone who says his name. Teach him your voice and he'll answer only you."
        if not self.listener.voice_on:
            return "off", "Your voice is learned, but voice ID is off: he answers anyone."
        seen = ""
        if self.vid_last_stranger:
            ago = int(time.time() - self.vid_last_stranger[0])
            when = "just now" if ago < 60 else f"{ago // 60} min ago" if ago < 3600 else f"{ago // 3600} h ago"
            seen = f" Ignored {self.vid_ignored} other voice{'s' if self.vid_ignored != 1 else ''} (last {when})."
        return "on", "He only answers your voice. Your voiceprint stays on this PC." + seen

    def set_voice_id(self, on):
        if on and not self.voiceid.learned:
            return self.learn_voice()
        self.cfg["voice_id"] = bool(on)
        self.skill_mgr.save_config(self.cfg)
        self.apply_voice_id()

    def set_voice_id_strict(self, key):
        self.cfg["voice_id_strict"] = key if key in voice_id.STRICTNESS else "normal"
        self.skill_mgr.save_config(self.cfg)
        self.apply_voice_id()

    def forget_voice(self):
        self.voiceid.forget()
        self.cfg["voice_id"] = False
        self.skill_mgr.save_config(self.cfg)
        self.apply_voice_id()

    # ------------------------------------------------------------ learning
    def learn_voice(self):
        """Start learning your voice: fetch the model if needed, then three sentences to read."""
        if self._vid_learn is not None:
            return "I'm already learning your voice: read the sentence I showed you."
        self._vid_learn = {"i": 0, "prints": [], "tries": 0, "was_off": not (self.listener.thread and self.listener.thread.is_alive())}
        if not voice_id.model_ready():
            self._vid_status("Getting the voice ID model (about 27 MB, once)…")
            threading.Thread(target=self._vid_download, daemon=True).start()
            return "First I need my voice ID model (about 27 MB, just once). Hang on…"
        self._vid_next()
        return None

    def _vid_status(self, text, bubble=True):
        self.vid_status = text
        if bubble:
            self.say(text, 12, voice=False)
        self._vid_changed()

    def _vid_download(self):
        last = [0.0]

        def prog(frac, text):
            if time.time() - last[0] > 0.5 or frac >= 1:
                last[0] = time.time()
                self._vid_main.run.emit(lambda: self._vid_status(text, bubble=False))
        try:
            voice_id.download(prog)
        except Exception as e:
            msg = f"I couldn't get the voice ID model: {e}"
            return self._vid_main.run.emit(lambda: self._vid_stop(msg))
        self._vid_main.run.emit(self._vid_next)

    def _vid_next(self):
        st = self._vid_learn
        if st is None:
            return
        if st["i"] >= len(voice_id.SENTENCES):
            return self._vid_finish()
        threading.Thread(target=self._vid_warm, daemon=True).start()
        n = st["i"] + 1
        self._vid_status(f"🎙️ Voice ID {n}/{len(voice_id.SENTENCES)}: read this out loud now.\n\n"
                         f"“{voice_id.SENTENCES[st['i']]}”")
        self.listener.grab(8.0)

    def _vid_grabbed(self, pcm):
        st = self._vid_learn
        if st is None:
            return
        try:
            e = self.voiceid.embed(pcm) if pcm else None
        except Exception as ex:
            return self._vid_stop(f"Voice ID didn't work: {ex}")
        if e is None:
            st["tries"] += 1
            if st["tries"] >= 3:
                return self._vid_stop("I couldn't hear you clearly. Check your mic in Menu → Settings → Microphone (the bar "
                                      "should move when you talk), then say \"learn my voice\" again.")
            self.say("I didn't catch enough of that. Let's try that one again, a bit louder.", 4, voice=False)
            return self._vid_next()
        st["prints"].append(e)
        st["i"] += 1
        st["tries"] = 0
        self._vid_next()

    def _vid_finish(self):
        st, self._vid_learn = self._vid_learn, None
        prints = st["prints"]
        # all three should be the same person: a big mismatch means someone else talked over one of them
        sims = [float(a @ b) for i, a in enumerate(prints) for b in prints[i + 1:]]
        if sims and min(sims) < 0.2:
            return self._vid_stop("Those didn't all sound like the same voice (was someone else talking?). Say \"learn my "
                                  "voice\" to try again somewhere quieter.")
        self.voiceid.save(prints)
        self.cfg["voice_id"] = True
        self.skill_mgr.save_config(self.cfg)
        self.vid_status = ""
        self.apply_voice_id()
        if st.get("was_off") and not self.cfg.get("listen", True):
            self.listener.stop()
        self.effect("sparkle")
        self.say(f"🔐 Got it! I know your voice now, so I'll only answer you, not the TV or anyone else. Say \"Hey "
                 f"{self.cfg.get('name', 'Bolt')}\" to try it.", 8)

    def _vid_stop(self, msg):
        st, self._vid_learn = self._vid_learn, None
        self.vid_status = ""
        if st and st.get("was_off") and not self.cfg.get("listen", True):
            self.listener.stop()
        self._vid_changed()
        self.say(msg, 10, voice=False)

    def _vid_stranger(self, score):
        self.vid_ignored += 1
        self.vid_last_stranger = (time.time(), score)
        print(f"voice ID: ignored a voice that isn't yours (match {score:.2f})")
        self._vid_changed()

    # ------------------------------------------------------------ what you say
    def voice_id_command(self, text):
        t = text.strip()
        if LEARN.match(t):
            return self.learn_voice() or ""
        if FORGET.match(t):
            if not self.voiceid.learned:
                return "I haven't learned your voice, so there's nothing to forget."
            self.forget_voice()
            return "🗑️ I've deleted your voiceprint. I'll answer anyone who says my name again."
        m = TOGGLE.match(t)
        if m:
            word = (m.group(1) or m.group(2) or "").lower()
            on = word == "on" or bool(m.group(4))
            if on and not self.voiceid.learned:
                return self.learn_voice() or ""
            self.set_voice_id(on)
            return "🔐 Voice ID is on: I'll only answer you." if on else "🔓 Voice ID is off: I'll answer anyone."
        return None
