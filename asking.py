"""Your own phone asking this PC for things over the bot link: to use a skill, or to find a file and hand it over.

Both are off until you tick them for a device in the friends list, and only a device you share the bot with can have them.
  POST /ask    sealed {text}   -> {handled, say?, files?: [{token, name, folder, size, when, private}]}
  POST /fetch  sealed {token}  -> the file, in sealed frames like an upload
A file can only be fetched with a token from a search result, by the device that asked, within 10 minutes, unchanged.
It can find and hand over, nothing else. What was handed over is listed in file_requests.json.
"""
import json
import os
import secrets
import threading
import time

import filefind
from paths import APP_DIR, DATA_DIR

SAFE_SKILLS = ["calculator", "clock", "focus", "fun", "habits", "lists", "routines", "system", "timer", "weather"]    # the rest act on the PC itself
TOKEN_SECS = 600
LOG_KEEP = 200


class AskingMixin:
    def init_asking(self, link, log_path):
        self._ask_log_path, self._ask_tokens, self._ask_busy = log_path, {}, threading.Lock()
        self._ask_tokens_lock = threading.Lock()
        link.ask_handler = self.answer_ask
        link.fetch_handler = self.file_for
        link.fetched.connect(self.on_fetched)

    def _may(self, fid, what):
        f = self.link.friends.get(fid) or {}
        return bool(f.get("share") and f.get(what))

    def set_may(self, fid, what, on):
        f = self.link.friends.get(fid)
        if f and what in ("skills", "files"):
            if on and f.get("share"):
                f[what] = True
            else:
                f.pop(what, None)
            self.link.save_friends()

    def phone_skills(self):
        v = self.cfg.get("phone_skills")
        return list(SAFE_SKILLS) if v is None else list(v)

    def request_folders(self):
        own = [p for p in (self.cfg.get("file_request_folders") or []) if os.path.isdir(p)]
        return {os.path.basename(p.rstrip("\\/")).lower() or p: p for p in own} if own else filefind.usual_folders()

    def _off_limits(self):
        return [str(APP_DIR), str(DATA_DIR)]

    # ------------------------------------------------------------ on the link's thread
    def answer_ask(self, fid, obj):
        text = str(obj.get("text") or "")[:300]
        if not (self._may(fid, "skills") or self._may(fid, "files")):
            return {"handled": False}
        q = filefind.parse(text)
        if q is not None:
            if not self._may(fid, "files"):
                return {"handled": True, "say": "File requests are off for this phone. Turn them on at the PC: Bot friends, pick this phone."}
            return self._find(fid, q)
        if not self._may(fid, "skills"):
            return {"handled": False}
        allowed = set(self.phone_skills())
        from skills import SkillContext
        for sk, m in self.skill_mgr.candidates(text):
            if sk.key not in allowed:        # don't let a looser skill answer instead ("lock my pc" isn't asking how it's doing)
                return {"handled": True, "say": f"My {sk.name} skill is off for phones. You can turn it on at the PC: right-click me, Menu, Settings, Skills."}
            try:
                r = sk.module.run(text, m, SkillContext(self.skill_mgr, sk, phone=True))
            except Exception as e:
                print("skill for phone failed:", sk.key, e)
                r = f"My {sk.name} skill hiccuped."
            if r:
                return {"handled": True, "say": str(r)[:1500]}
        return {"handled": False}

    def _find(self, fid, q):
        if q.get("vague"):
            return {"handled": True, "say": "What should I look for? Give me part of its name, its type, or when you got it."}
        if not self._ask_busy.acquire(blocking=False):
            return {"handled": True, "say": "I'm already looking for something. Try again in a moment."}
        try:
            found, late = filefind.search(q, self.request_folders(), self._off_limits())
        finally:
            self._ask_busy.release()
        if not found:
            return {"handled": True, "say": "I couldn't find that on the PC" + (" in time. Try part of its name." if late else ".")}
        now, files = time.time(), []
        with self._ask_tokens_lock:
            self._ask_tokens = {k: v for k, v in self._ask_tokens.items() if now - v["at"] < TOKEN_SECS}
            for x in found:
                token = secrets.token_hex(12)
                st = os.stat(x["path"])
                self._ask_tokens[token] = {"fid": fid, "path": x["path"], "size": st.st_size, "mtime": st.st_mtime_ns, "at": now}
                files.append({"token": token, "name": x["name"], "folder": x["folder"], "size": st.st_size,
                              "when": int(x["when"]), "private": x["private"], "too_big": st.st_size > filefind.MAX_SIZE})
        n = len(files)
        return {"handled": True, "say": "Is this the one?" if n == 1 else f"I found {n}. Which one?", "files": files}

    def file_for(self, fid, token):
        """The open file behind a token (path, file object, size), or a reason why not (a string)."""
        if not self._may(fid, "files"):
            return "file requests are off"
        with self._ask_tokens_lock:
            t = self._ask_tokens.get(str(token))
        if not t or t["fid"] != fid or time.time() - t["at"] > TOKEN_SECS:
            return "that was too long ago. Ask for it again"
        if t["size"] > filefind.MAX_SIZE:
            return "that file is too big (limit 4 GB)"
        if not filefind.inside(t["path"], self.request_folders().values(), self._off_limits()):
            return "that file isn't in an allowed folder any more"
        try:
            fh = open(t["path"], "rb")
        except OSError:
            return "I couldn't open that file"
        st = os.fstat(fh.fileno())
        if st.st_size != t["size"] or st.st_mtime_ns != t["mtime"]:
            fh.close()
            return "that file has changed. Ask for it again"
        return t["path"], fh, st.st_size

    # ------------------------------------------------------------ on the GUI thread
    def on_fetched(self, d):
        who = self.link.display(d["fid"])
        name = os.path.basename(d["path"])
        log = self.request_log()
        log.append({"t": int(time.time()), "to": who, "path": d["path"], "size": d["size"], "ok": d["ok"]})
        try:
            tmp = self._ask_log_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(log[-LOG_KEEP:], indent=1), encoding="utf-8")
            os.replace(tmp, self._ask_log_path)
        except OSError as e:
            print("couldn't save the file request list:", e)
        line = f"📱 {who} asked for {name}. " + ("Sent!" if d["ok"] else "It didn't get through.")
        self.chat.note(line)
        self.say(line, 8, voice=False)

    def request_log(self):
        try:
            v = json.loads(self._ask_log_path.read_text(encoding="utf-8"))
            return v if isinstance(v, list) else []
        except Exception:
            return []
