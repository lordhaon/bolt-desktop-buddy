"""Your own phone asking this PC for things over the bot link: to use a skill, or to find a file and hand it over.

Both are off until you tick them for a device in the friends list, and only a device you share the bot with can have them.
  POST /ask    sealed {text}   -> {handled, say?, files?: [{token, name, folder, size, when, private}]}
  POST /fetch  sealed {token}  -> the file, in sealed frames like an upload
  POST /run    sealed {list}   -> {ok, routines, shortcuts, apps, scripts}: the names of what it may start here
               sealed {id, name, why, do: [{k: routine | shortcut | app | script, n: name}]} -> {ok, missing?}
  POST /plugin sealed {op: list}       -> {ok, items: [{key, name, icon, about, examples, hash, offline}]}: your plugins ticked for phones
               sealed {op: page, key}  -> {ok, html, hash}: its page for the phone (phone_page in PLUGINS.md)
               sealed {op: call, key, name, data} -> {ok, result}: that page asking the plugin for something
Starting things has its own tick. Only names that already exist on this PC can be started: a phone can't send commands or make new ones.
Scripts need a tick of their own as well, one by one (Menu, Scripts).
A file can only be fetched with a token from a search result, by the device that asked, within 10 minutes, unchanged.
It can find and hand over, nothing else. What was handed over is listed in file_requests.json.
"""
import hashlib
import json
import os
import secrets
import threading
import time

import apps as applib
import filefind
from paths import APP_DIR, DATA_DIR

SAFE_SKILLS = ["calculator", "calendar", "clock", "focus", "fun", "habits", "lists", "routines", "system", "timer", "weather"]    # the rest act on the PC itself
TOKEN_SECS = 600
LOG_KEEP = 200
MAX_DO = 15
MAX_PAGE = 900 << 10


class AskingMixin:
    def init_asking(self, link, log_path):
        self._ask_log_path, self._ask_tokens, self._ask_busy = log_path, {}, threading.Lock()
        self._ask_tokens_lock = threading.Lock()
        self._run_lock, self._run_seen = threading.Lock(), {}
        link.ask_handler = self.answer_ask
        link.run_handler = self.answer_run
        link.plugin_handler = self.answer_plugin
        link.fetch_handler = self.file_for
        link.fetched.connect(self.on_fetched)

    def _may(self, fid, what):
        f = self.link.friends.get(fid) or {}
        return bool(f.get("share") and f.get(what))

    def set_may(self, fid, what, on):
        f = self.link.friends.get(fid)
        if f and what in ("skills", "files", "run"):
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
        a = self.skill_mgr.answer(text, fid)
        if a and a[0].key in allowed:
            try:
                r = str(a[1]() or "Done.")
                self.skill_mgr.did(a[0], a[2], r, "phone")
                return {"handled": True, "say": r[:1500]}
            except Exception as e:
                print("skill for phone failed:", a[0].key, e)
                return {"handled": True, "say": f"My {a[0].name} skill hiccuped."}
        for sk, m in self.skill_mgr.candidates(text):
            if sk.key not in allowed:        # don't let a looser skill answer instead ("lock my pc" isn't asking how it's doing)
                return {"handled": True, "say": f"My {sk.name} skill is off for phones. You can turn it on at the PC: right-click me, Menu, Skills."}
            try:
                r = sk.module.run(text, m, SkillContext(self.skill_mgr, sk, phone=True, who=fid, text=text))
            except Exception as e:
                print("skill for phone failed:", sk.key, e)
                r = f"My {sk.name} skill hiccuped."
            if r:
                self.skill_mgr.did(sk, text, r, "phone")
                return {"handled": True, "say": str(r)[:1500]}
        return {"handled": False}

    def _phone_page(self, sk, fid):
        """A plugin's page for the phone: (html, its hash), or ("", "")."""
        from skills import SkillContext
        fn = getattr(sk.module, "phone_page", None)
        if not callable(fn):
            return "", ""
        try:
            html = fn(SkillContext(self.skill_mgr, sk, phone=True, who=fid))
            if not isinstance(html, str) or len(html.encode("utf-8")) > MAX_PAGE:
                raise ValueError("phone_page should return HTML of at most 900 KB")
        except Exception as e:
            self.skill_mgr.plugins.broke(sk.key, f"phone_page failed: {type(e).__name__}: {e}")
            return "", ""
        return html, hashlib.sha256(html.encode("utf-8")).hexdigest()[:16]

    def answer_plugin(self, fid, obj):
        """Your plugins on your phone. Only ones you ticked for phones."""
        if not self._may(fid, "skills"):
            return {"ok": False, "error": "off"}
        allowed = set(self.phone_skills())
        mine = {s.key: s for s in self.skill_mgr.skills if s.mine and s.key in allowed and self.skill_mgr.enabled(s)}
        op = obj.get("op")
        if op == "list":
            items = []
            for key, s in list(mine.items())[:40]:
                html, h = self._phone_page(s, fid)
                items.append({"key": key, "name": str(getattr(s.module, "PAGE", "") or s.name)[:40], "icon": str(getattr(s.module, "ICON", "🧩"))[:4],
                              "about": str(s.description)[:300], "examples": [str(e)[:120] for e in s.examples[:8]], "hash": h,
                              "offline": bool(getattr(s.module, "PHONE_OFFLINE", False)),
                              "kind": str(getattr(s.module, "PHONE_KIND", "") or "other")[:20]})      # "game": under 🎮 Games
            return {"ok": True, "items": items}
        s = mine.get(str(obj.get("key")))
        if not s:
            return {"ok": False, "error": "That plugin is off for phones."}
        if op == "page":
            html, h = self._phone_page(s, fid)
            return {"ok": True, "html": html, "hash": h} if html else {"ok": False, "error": "It has no page for the phone."}
        if op == "call":
            from skills import SkillContext
            fn = getattr(s.module, "phone_call", None)
            if not callable(fn):
                return {"ok": False, "error": "It doesn't answer its page."}
            try:
                r = fn(str(obj.get("name"))[:60], obj.get("data"), SkillContext(self.skill_mgr, s, phone=True, who=fid))
                if len(json.dumps(r)) > MAX_PAGE:
                    raise ValueError("that's too much to send")
                return {"ok": True, "result": r}
            except Exception as e:
                self.skill_mgr.plugins.broke(s.key, f"phone_call failed: {type(e).__name__}: {e}")
                return {"ok": False, "error": f"{type(e).__name__}: {e}"[:300]}
        return {"ok": False, "error": "unknown"}

    def _mine(self, key):
        """One of my skills, if it's on: (its module, a context for it)."""
        from skills import SkillContext
        sk = next((s for s in self.skill_mgr.skills if s.key == key and self.skill_mgr.enabled(s)), None)
        return (sk.module, SkillContext(self.skill_mgr, sk, auto=True)) if sk else (None, None)

    def startable(self):
        """What a phone may start here, by name: {"routine" | "shortcut" | "app" | "script": {name: how}}."""
        out = {"routine": {}, "shortcut": {}, "app": {a["name"]: a for a in list(self.apps or [])}, "script": {}}
        for kind, key in (("routine", "routines"), ("shortcut", "my_stuff")):
            mod, ctx = self._mine(key)
            if mod:
                out[kind] = {k: v for k, v in mod.load(ctx).items() if v}
        mod, ctx = self._mine("scripts")
        if mod:
            out["script"] = {k: v for k, v in mod.load(ctx).items() if v.get("phone")}
        return out

    def answer_run(self, fid, obj):
        if not self._may(fid, "run"):
            return {"ok": False, "error": "off"}
        have = self.startable()
        if obj.get("list"):
            return {"ok": True, "routines": list(have["routine"])[:100], "shortcuts": list(have["shortcut"])[:100],
                    "apps": sorted(have["app"], key=str.lower)[:600], "scripts": list(have["script"])[:100]}
        do = [(str(x.get("k")), str(x.get("n"))) for x in (obj.get("do") or [])[:MAX_DO] if isinstance(x, dict)]
        found = [(k, n) for k, n in do if n in have.get(k, {})]
        missing = [n[:60] for k, n in do if n not in have.get(k, {})]
        rid, now = (fid, str(obj.get("id"))[:40]), time.time()
        with self._run_lock:
            self._run_seen = {k: t for k, t in self._run_seen.items() if now - t < 3600}
            again = rid in self._run_seen
            self._run_seen[rid] = now
        if found and not again:          # asked twice means our first answer got lost on the way
            name, why = " ".join(str(obj.get("name") or "").split())[:40], " ".join(str(obj.get("why") or "").split())[:80]
            threading.Thread(target=self._start_things, args=(fid, name, why, found), daemon=True).start()
        return {"ok": True, "missing": missing}

    def _start_things(self, fid, name, why, do):
        opened, said = [], []
        for kind, n in do:
            try:
                if kind == "app":
                    applib.launch(next(a for a in self.apps if a["name"] == n))
                    opened.append(n)
                elif kind == "shortcut":
                    mod, ctx = self._mine("my_stuff")
                    ok, bad = mod.launch(n, ctx, mod.load(ctx))
                    opened += ok
                    said += [f"I couldn't open {b}." for b in bad]
                elif kind == "script":
                    mod, ctx = self._mine("scripts")
                    said.append(mod.run_auto(n, ctx))
                else:
                    mod, ctx = self._mine("routines")
                    said.append(mod.run_steps(n, mod.load(ctx), ctx, how="phone"))
            except Exception as e:
                print("couldn't start for the phone:", kind, n, e)
                said.append(f"{n} didn't work.")
                continue
            self.skill_mgr.plugins.action(kind="run", what=kind, name=n, source="phone")
        who = self.link.display(fid)
        head = f"📱 {who}: {name}" + (f" ({why})" if why else "") + "."
        if opened:
            head += " Opened " + ", ".join(opened) + "."
        text = "\n".join([head] + said)

        def tell():
            if not self.chat.isVisible():
                self.chat.add(self.cfg["name"], text)
            self.say(text, 8, voice=False)
            if said:
                self.speak(" ".join(said))
        self.skill_mgr.ui.emit(tell)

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
