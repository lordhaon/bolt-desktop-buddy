"""Bot Link: find nearby bots, pair with them as friends, and send files bot-to-bot.

Protocol (plain enough for the phone app to implement too):
  * Discovery: every 5 s a UDP beacon (JSON) goes to port 5006 on each local network's broadcast address,
    and directly to each friend's last known address (so Tailscale / other subnets work).
      {"bolt": 1, "id": ..., "name": ..., "host": ..., "port": 5007}
  * HTTP on TCP port 5007.
      POST /hi              plain -> {id, name, host, pub, port}   (public info, so the asker can show the code)
      POST /pair            plain JSON {id, name, host, pub, look, port}  -> waits for the user's OK on this side
                            Both sides show a 6-digit code derived from both public keys (compare them!).
      POST /ask             sealed {ts, n, text}  -> {handled, say?, files?}    only for your own devices (asking.py)
      POST /fetch           sealed {ts, n, token} -> the file it found, as frames with AAD "fetch|token|n|final"
      POST /offer           sealed {ts, n, files:[{name,size}]}            -> waits for accept / decline
      POST /upload/<token>/<i>   body = frames: [4-byte big-endian length][12-byte nonce + AES-GCM ciphertext]
      POST /hello           sealed {ts, n, text}       (a direct message between friends, up to 1000 characters)
      POST /sync            sealed {ts, n, rev, state?}  -> {ok, rev, state?}   only for your own devices (sync_core.py)
      POST /page            sealed {page: {id, text, c, u}, gone?} -> {ok}        a shared notepad page (page_share.py)
    Every sealed request may also carry "addrs": the sender's own IPv4 addresses (LAN, Tailscale/VPN...). Friends
    remember them, so once paired you can still reach each other from another network over a VPN.
    "sealed" = 12-byte nonce + AES-GCM(key, json), header X-Bolt-Id: <sender id>, AAD = the request path.
    key = HKDF-SHA256(X25519(my_private, friend_public), info="bolt-link-v1|" + sorted ids).
"""
import base64
import hashlib
import json
import os
import re
import secrets
import socket
import struct
import threading
import time
import uuid
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from PySide6.QtCore import QObject, Signal

from kinds import THEMES, is_robot

UDP_PORT = 5006
TCP_PORT = 5007
CHUNK = 1 << 20                     # 1 MiB plaintext per frame
RISKY = {".exe", ".msi", ".bat", ".cmd", ".com", ".scr", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf",
         ".wsh", ".hta", ".lnk", ".reg", ".jar", ".dll", ".cpl", ".msc", ".pif", ".appx", ".msix", ".apk", ".url",
         ".iso", ".img", ".vhd", ".vhdx", ".docm", ".xlsm", ".pptm"}


def b64(b):
    return base64.b64encode(b).decode()


def unb64(s):
    return base64.b64decode(s)


def pair_code(pub_a, pub_b):
    """6 digits both sides compute from the two public keys (a man-in-the-middle would change it)."""
    h = hashlib.sha256(b"".join(sorted([unb64(pub_a), unb64(pub_b)]))).digest()
    return f"{int.from_bytes(h[:4], 'big') % 1_000_000:06d}"


def safe_name(name):
    name = os.path.basename(str(name).replace("\\", "/"))
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .") or "file"
    stem, ext = os.path.splitext(name)
    if stem.upper() in {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(10)} | {f"LPT{i}" for i in range(10)}:
        stem = "_" + stem
    return (stem[:120] + ext[:20]) or "file"


def unique_path(folder, name):
    p = folder / name
    stem, ext = os.path.splitext(name)
    i = 2
    while p.exists() or p.with_name(p.name + ".part").exists():
        p = folder / f"{stem} ({i}){ext}"
        i += 1
    return p


def mark_downloaded(path, host=""):
    """Mark-of-the-Web so Windows/SmartScreen treat it like a download from the internet."""
    try:
        with open(str(path) + ":Zone.Identifier", "w") as f:
            f.write(f"[ZoneTransfer]\nZoneId=3\nReferrerUrl=bolt-link://{host}\n")
    except OSError:
        pass


def broadcast_addresses():
    out = {"255.255.255.255"}
    try:
        import ipaddress
        import psutil
        for addrs in psutil.net_if_addrs().values():
            for a in addrs:
                if a.family == socket.AF_INET and a.netmask and not a.address.startswith(("127.", "169.254.")):
                    net = ipaddress.IPv4Network(f"{a.address}/{a.netmask}", strict=False)
                    if net.prefixlen < 31:
                        out.add(str(net.broadcast_address))
    except Exception:
        pass
    return out


def local_addrs():
    """This PC's IPv4 addresses (LAN, Wi-Fi, Tailscale/VPN), so friends can find us from other networks."""
    out = []
    try:
        import psutil
        for addrs in psutil.net_if_addrs().values():
            for a in addrs:
                if a.family == socket.AF_INET and not a.address.startswith(("127.", "169.254.")) \
                        and a.address not in out:
                    out.append(a.address)
    except Exception:
        pass
    return out[:12]


def clean_addrs(v):
    import ipaddress
    out = []
    for a in (v if isinstance(v, list) else [])[:12]:
        try:
            ip = ipaddress.IPv4Address(str(a))
        except ValueError:
            continue
        if not (ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified) and str(ip) not in out:
            out.append(str(ip))
    return out


class LinkError(Exception):
    pass


class BotLink(QObject):
    nearby_changed = Signal()
    pair_request = Signal(dict)          # incoming: {token, id, name, host, code}; answer with decide_pair()
    pair_done = Signal(bool, str, dict)  # outgoing pairing finished: ok, message, friend
    offer = Signal(dict)                 # incoming files: {token, fid, name, files, total, risky, auto}
    progress = Signal(str, float)        # token, 0..1 (receiving)
    received = Signal(dict)              # {token, fid, name, paths}
    receive_failed = Signal(str, str)    # token, message
    send_status = Signal(str, str, float, str)   # job id, state(waiting/sending/done/declined/failed), fraction, msg
    hello = Signal(str, str)             # friend name, text
    message = Signal(str, str, str)      # friend id, friend's display name (nickname if set), text
    friends_changed = Signal()
    mismatch = Signal(str)               # friend id: their messages can't be read any more, so pair again
    fetched = Signal(dict)               # one of your own devices got a file: {fid, path, size, ok}
    sync_request = Signal(dict)          # one of your own devices: {token, fid, obj}; answer with decide(token, reply)

    def __init__(self, cfg, save_cfg, get_secret, set_secret, port=None, udp_port=None, inbox=None):
        super().__init__()
        self.cfg, self.save_cfg = cfg, save_cfg
        self.port = int(port or cfg.get("link_port", TCP_PORT))
        self.udp_port = int(udp_port or UDP_PORT)
        self.inbox = Path(inbox or cfg.get("link_inbox") or (Path.home() / "Downloads" / "Bolt Inbox"))
        if not cfg.get("link_id"):
            cfg["link_id"] = uuid.uuid4().hex
            save_cfg(cfg)
        self.id = cfg["link_id"]
        self.key_error = ""
        raw = ""
        for wait in (0, 0.5, 1.5):
            time.sleep(wait)
            try:
                raw = get_secret("link_key")
                self.key_error = ""
                break
            except Exception as e:
                self.key_error = str(e) or type(e).__name__
        if self.key_error:                 # can't read it: never replace it, every friend's pairing depends on it
            self.priv = X25519PrivateKey.generate()
        elif raw:
            self.priv = X25519PrivateKey.from_private_bytes(unb64(raw))
        else:
            self.priv = X25519PrivateKey.generate()
            set_secret("link_key", b64(self.priv.private_bytes(serialization.Encoding.Raw,
                                                               serialization.PrivateFormat.Raw,
                                                               serialization.NoEncryption())))
        self.pub = b64(self.priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))
        self._keys = {}                  # friend id -> derived AES key (memory only)
        self.nearby = {}                 # id -> {name, host, ip, port, seen}
        self.online = {}                 # friend id -> last seen time
        self.stale = set()               # friends whose pairing doesn't match any more
        self._waits = {}                 # token -> {"event", "answer", ...}
        self._uploads = {}               # token -> incoming transfer
        self._seen_nonces = {}
        self._stop = threading.Event()
        self._pair_busy = False
        self.server = None
        self.ask_handler = self.fetch_handler = self.run_handler = self.plugin_handler = None      # set by asking.py
        self.page_handler = None                # set by page_share.py (via bot.py)

    # ------------------------------------------------------------ identity / friends
    @property
    def name(self):
        return self.cfg.get("name", "Bolt")

    @property
    def host(self):
        return socket.gethostname()

    def me(self):
        return {"id": self.id, "name": self.name, "host": self.host, "pub": self.pub, "port": self.port,
                "look": self.cfg.get("look") or {}, "theme": self.my_theme(), "addrs": local_addrs()}

    @property
    def friends(self):
        return self.cfg.setdefault("friends", {})

    def save_friends(self):
        self.save_cfg(self.cfg)
        self.friends_changed.emit()

    def key_for(self, fid):
        f = self.friends.get(fid)
        if not f:
            raise LinkError("not a friend")
        if fid not in self._keys:
            shared = self.priv.exchange(X25519PublicKey.from_public_bytes(unb64(f["pub"])))
            info = ("bolt-link-v1|" + "|".join(sorted([self.id, fid]))).encode()
            self._keys[fid] = HKDF(hashes.SHA256(), 32, None, info).derive(shared)
        return self._keys[fid]

    def display(self, fid):
        """What you call this friend: your nickname for them, else the name their bot goes by."""
        f = self.friends.get(fid) or {}
        return f.get("nick") or f.get("name") or "Bot"

    def set_nick(self, fid, nick):
        f = self.friends.get(fid)
        if not f:
            return
        nick = " ".join(str(nick or "").split())[:40]
        if nick and nick != f.get("name"):
            f["nick"] = nick
        else:
            f.pop("nick", None)
        self.save_friends()

    def remove_friend(self, fid):
        self.friends.pop(fid, None)
        self._keys.pop(fid, None)
        self.online.pop(fid, None)
        self.stale.discard(fid)
        self.save_friends()

    def _kept(self, fid, pub):
        """Pairing again with the very same device (same key): what you set for it stays. Otherwise start clean."""
        old = self.friends.get(fid) or {}
        keep = {k: old[k] for k in ("nick", "auto_accept", "share", "skills", "files", "run") if k in old} if old.get("pub") == pub else {}
        self._keys.pop(fid, None)
        self.stale.discard(fid)
        return {"auto_accept": False, **keep}

    def _still_friends(self, fid):
        """Does the pairing really work, or does the other side have an old key for us (or none)?"""
        try:
            self._call(fid, "/ping", {}, timeout=8)
        except LinkError as e:
            return str(e) == "unknown"         # they could read it, they just don't know that request
        except Exception:
            return False
        return True

    def is_online(self, fid):
        return time.time() - self.online.get(fid, 0) < 20

    # ------------------------------------------------------------ crypto helpers
    @staticmethod
    def seal(key, data, aad):
        n = os.urandom(12)
        return n + AESGCM(key).encrypt(n, data, aad)

    @staticmethod
    def open_(key, blob, aad):
        return AESGCM(key).decrypt(blob[:12], blob[12:], aad)

    def _fresh(self, obj):
        """Reject replays: timestamp within 2 minutes and nonce never seen."""
        now = time.time()
        self._seen_nonces = {k: v for k, v in self._seen_nonces.items() if now - v < 300}
        if abs(now - float(obj.get("ts", 0))) > 120 or obj.get("n") in self._seen_nonces:
            raise LinkError("stale or replayed request")
        self._seen_nonces[obj.get("n")] = now

    # ------------------------------------------------------------ start / stop
    def start(self):
        self._stop.clear()
        link = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            timeout = 120

            def log_message(self, *a):
                pass

            def do_POST(self):
                try:
                    link._handle(self)
                except Exception as e:
                    try:
                        self._reply(400, {"error": str(e)})
                    except Exception:
                        pass

            def _reply(self, code, obj=None, raw=None):
                body = raw if raw is not None else json.dumps(obj or {}).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Content-Type", "application/octet-stream" if raw is not None else "application/json")
                self.end_headers()
                self.wfile.write(body)

        if self.key_error:
            raise LinkError(f"couldn't read my pairing key ({self.key_error})")
        try:
            self.server = ThreadingHTTPServer(("0.0.0.0", self.port), Handler)
        except OSError as e:
            raise LinkError(f"port {self.port} is busy: {e}")
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        threading.Thread(target=self._udp_listen, daemon=True).start()
        threading.Thread(target=self._beacon_loop, daemon=True).start()

    def stop(self):
        self._stop.set()
        if self.server:
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            self.server = None

    # ------------------------------------------------------------ discovery
    def _beacon(self):
        return json.dumps({"bolt": 1, "id": self.id, "name": self.name, "host": self.host, "port": self.port}).encode()

    def _beacon_loop(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        while not self._stop.is_set():
            msg = self._beacon()
            targets = broadcast_addresses() | {f.get("ip") for f in self.friends.values() if f.get("ip")} \
                | {a for f in self.friends.values() for a in (f.get("addrs") or [])}
            for addr in targets:
                try:
                    s.sendto(msg, (addr, self.udp_port))
                except OSError:
                    pass
            gone = [k for k, v in self.nearby.items() if time.time() - v["seen"] > 20]
            for k in gone:
                del self.nearby[k]
            if gone:
                self.nearby_changed.emit()
            self._stop.wait(5)
        s.close()

    def _udp_listen(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0", self.udp_port))
        except OSError as e:
            print("bot link: discovery port busy:", e)
            return
        s.settimeout(1)
        while not self._stop.is_set():
            try:
                data, (ip, _) = s.recvfrom(2048)
                b = json.loads(data)
            except (socket.timeout, ValueError):
                continue
            except OSError:
                continue
            if b.get("bolt") != 1 or b.get("id") in (None, self.id):
                continue
            port = int(b.get("port") or TCP_PORT)
            new = b["id"] not in self.nearby
            self.nearby[b["id"]] = {"name": str(b.get("name", "Bot"))[:40], "host": str(b.get("host", ""))[:60],
                                    "ip": ip, "port": port, "seen": time.time()}
            if b["id"] in self.friends:
                self.online[b["id"]] = time.time()
                f = self.friends[b["id"]]
                new_name = str(b.get("name", "Bot"))[:40]
                if new_name and f.get("name") != new_name:     # they renamed their bot
                    f["name"] = new_name
                    self.save_friends()
                known = f.get("addrs") or []
                changed = f.get("port") != port or ip not in known
                f["ip"], f["port"] = ip, port
                if ip not in known:
                    f["addrs"] = (known + [ip])[-12:]
                if changed:
                    self.save_friends()
            if new:
                self.nearby_changed.emit()
        s.close()

    # ------------------------------------------------------------ server side
    def _read_body(self, h, limit=1 << 20):
        n = int(h.headers.get("Content-Length") or 0)
        if n > limit:
            raise LinkError("too big")
        return h.rfile.read(n)

    def _wait(self, token, secs):
        w = self._waits[token]
        w["event"].wait(secs)
        self._waits.pop(token, None)
        return w.get("answer")

    def _handle(self, h):
        path = h.path
        if path == "/hi":
            self._read_body(h, 4096)
            return h._reply(200, {k: v for k, v in self.me().items() if k != "look"})
        if path == "/pair":
            return self._srv_pair(h)
        fid = h.headers.get("X-Bolt-Id", "")
        if fid not in self.friends:
            return h._reply(403, {"error": "not friends"})
        key = self.key_for(fid)
        self.online[fid] = time.time()
        f = self.friends[fid]
        f["ip"] = h.client_address[0]
        if path.startswith("/upload/"):
            return self._srv_upload(h, fid, key)
        body = self._read_body(h, 8 << 20 if path == "/sync" else 1 << 20)     # chat tabs make a shared bot bigger
        try:
            obj = json.loads(self.open_(key, body, path.encode()))
        except InvalidTag:                         # one of us has a new key since we paired
            if fid not in self.stale:
                self.stale.add(fid)
                self.mismatch.emit(fid)
            raise LinkError("")                    # what phones already understand as this
        self.stale.discard(fid)
        self._fresh(obj)
        if "addrs" in obj:
            addrs = clean_addrs(obj["addrs"])
            if h.client_address[0] not in addrs:
                addrs = (addrs + [h.client_address[0]])[-12:]
            if addrs != f.get("addrs"):
                f["addrs"] = addrs
                self.save_friends()
        look = obj.get("look")
        if isinstance(look, dict):                 # they may have changed buddy (robot -> axolotl) since pairing
            look = {str(k)[:20]: str(v)[:20] for k, v in list(look.items())[:10] if isinstance(v, (str, int))}
            if look and look != f.get("look"):
                f["look"] = look
                self.save_friends()
        if obj.get("theme") in THEMES and obj["theme"] != f.get("theme"):   # their portal style
            f["theme"] = obj["theme"]
            self.save_friends()
        if path == "/hello":
            text = str(obj.get("text", "Hi!"))[:1000]
            self.hello.emit(self.display(fid), text)
            self.message.emit(fid, self.display(fid), text)
            return h._reply(200, raw=self.seal(key, json.dumps({"ok": True}).encode(), path.encode()))
        if path == "/offer":
            return self._srv_offer(h, fid, key, obj)
        if path == "/sync":
            return self._srv_sync(h, fid, key, obj)
        if path == "/ask" and self.ask_handler:
            if not f.get("share"):
                return h._reply(403, {"error": "sharing is off"})
            return h._reply(200, raw=self.seal(key, json.dumps(self.ask_handler(fid, obj)).encode(), b"/ask"))
        if path == "/run" and self.run_handler:
            if not f.get("share"):
                return h._reply(403, {"error": "sharing is off"})
            return h._reply(200, raw=self.seal(key, json.dumps(self.run_handler(fid, obj)).encode(), b"/run"))
        if path == "/plugin" and self.plugin_handler:
            if not f.get("share"):
                return h._reply(403, {"error": "sharing is off"})
            return h._reply(200, raw=self.seal(key, json.dumps(self.plugin_handler(fid, obj)).encode(), b"/plugin"))
        if path == "/page" and self.page_handler and not f.get("share"):     # a shared notepad page (page_share.py)
            return h._reply(200, raw=self.seal(key, json.dumps(self.page_handler(fid, obj)).encode(), b"/page"))
        if path == "/fetch" and self.fetch_handler:
            return self._srv_fetch(h, fid, key, obj)
        h._reply(404, {"error": "unknown"})

    def _srv_pair(self, h):
        req = json.loads(self._read_body(h, 64 << 10))
        if self._pair_busy or not req.get("pub") or req.get("id") == self.id:
            return h._reply(429, {"error": "busy"})
        if not self.cfg.get("link_enabled", True):
            return h._reply(403, {"error": "this bot isn't accepting friends"})
        self._pair_busy = True
        try:
            token = secrets.token_hex(8)
            self._waits[token] = {"event": threading.Event()}
            self.pair_request.emit({"token": token, "id": req["id"], "name": str(req.get("name", "Bot"))[:40],
                                    "host": str(req.get("host", ""))[:60], "ip": h.client_address[0],
                                    "code": pair_code(req["pub"], self.pub)})
            if not self._wait(token, 90):
                return h._reply(403, {"error": "declined"})
            self.friends[req["id"]] = {**self._kept(req["id"], req["pub"]), "name": str(req.get("name", "Bot"))[:40], "host": str(req.get("host", ""))[:60],
                                       "pub": req["pub"], "look": req.get("look") or {},
                                       "theme": req.get("theme") if req.get("theme") in THEMES else None, "ip": h.client_address[0],
                                       "port": int(req.get("port") or TCP_PORT),
                                       "addrs": clean_addrs(req.get("addrs")), "added": time.time()}
            self.online[req["id"]] = time.time()
            self.save_friends()
            h._reply(200, {"ok": True, **self.me()})
        finally:
            self._pair_busy = False

    def decide(self, token, answer):
        w = self._waits.get(token)
        if w:
            w["answer"] = answer
            w["event"].set()

    def _srv_sync(self, h, fid, key, obj):
        if not self.friends[fid].get("share"):
            return h._reply(403, {"error": "sharing is off"})
        token = secrets.token_hex(12)
        self._waits[token] = {"event": threading.Event()}
        self.sync_request.emit({"token": token, "fid": fid, "obj": obj})
        reply = self._wait(token, 15) or {"error": "busy"}
        if "error" in reply:
            return h._reply(403 if reply["error"] == "sharing is off" else 400, reply)
        h._reply(200, raw=self.seal(key, json.dumps(reply).encode(), b"/sync"))

    def _srv_fetch(self, h, fid, key, obj):
        got = self.fetch_handler(fid, obj.get("token"))
        if isinstance(got, str):
            return h._reply(403, {"error": got})
        path, fh, size = got
        token, ok = str(obj["token"]), False
        try:
            with fh:
                nchunks = max(1, -(-size // CHUNK))
                h.send_response(200)
                h.send_header("Content-Length", str(size + nchunks * (4 + 12 + 16)))
                h.send_header("Content-Type", "application/octet-stream")
                h.send_header("Connection", "close")
                h.end_headers()
                left = size
                for n in range(nchunks):
                    data = fh.read(min(CHUNK, left))
                    if len(data) != min(CHUNK, left):
                        raise LinkError("the file changed while sending")
                    left -= len(data)
                    frame = self.seal(key, data, f"fetch|{token}|{n}|{int(n == nchunks - 1)}".encode())
                    h.wfile.write(struct.pack(">I", len(frame)) + frame)
                h.wfile.flush()
                ok = True
        except (OSError, LinkError) as e:             # too late for an error reply: the cut-short body says it
            print("file request failed:", e)
        finally:
            h.close_connection = True
            self.fetched.emit({"fid": fid, "path": path, "size": size, "ok": ok})

    def _srv_offer(self, h, fid, key, obj):
        f = self.friends[fid]
        files = [{"name": safe_name(x.get("name")), "size": max(0, int(x.get("size", 0)))} for x in obj.get("files", [])][:50]
        total = sum(x["size"] for x in files)
        limit = float(self.cfg.get("link_max_gb", 4)) * (1 << 30)
        risky = [x["name"] for x in files if os.path.splitext(x["name"])[1].lower() in RISKY]
        token = secrets.token_hex(12)
        reason = None
        if not files:
            reason = "no files"
        elif total > limit:
            reason = f"too big (limit {self.cfg.get('link_max_gb', 4)} GB)"
        else:
            self.inbox.mkdir(parents=True, exist_ok=True)
            import shutil
            if shutil.disk_usage(self.inbox).free < total + (500 << 20):
                reason = "not enough disk space"
        auto = bool(f.get("auto_accept")) and not risky and not reason
        info = {"token": token, "fid": fid, "name": self.display(fid), "files": files, "total": total, "risky": risky,
                "auto": auto, "look": f.get("look") or {}, "theme": f.get("theme"), "reason": reason}
        if reason:
            self.offer.emit(info)
            return h._reply(200, raw=self.seal(key, json.dumps({"accept": False, "reason": reason}).encode(), b"/offer"))
        self._waits[token] = {"event": threading.Event()}
        self.offer.emit(info)
        ok = True if auto else self._wait(token, 120)
        if auto:
            self._waits.pop(token, None)
        if ok:
            folder = self.inbox / safe_name(f["name"] + (f" ({f['host']})" if f.get("host") else ""))
            folder.mkdir(parents=True, exist_ok=True)
            self._uploads[token] = {"fid": fid, "files": files, "folder": folder, "done": [], "bytes": 0,
                                    "total": max(1, total), "time": time.time()}
        reply = {"accept": bool(ok), "token": token if ok else None,
                 "reason": None if ok else ("declined" if ok is False else "no answer")}
        h._reply(200, raw=self.seal(key, json.dumps(reply).encode(), b"/offer"))

    def _srv_upload(self, h, fid, key):
        _, _, token, idx = h.path.split("/")
        up = self._uploads.get(token)
        if not up or up["fid"] != fid:
            return h._reply(404, {"error": "no such transfer"})
        i = int(idx)
        meta = up["files"][i]
        dest = unique_path(up["folder"], meta["name"])
        part = dest.with_name(dest.name + ".part")
        remaining = int(h.headers.get("Content-Length") or 0)
        got, n = 0, 0
        try:
            with open(part, "wb") as out:
                final = False
                while remaining > 0:
                    ln = struct.unpack(">I", h.rfile.read(4))[0]
                    if ln > CHUNK + 64:
                        raise LinkError("bad frame")
                    frame = h.rfile.read(ln)
                    remaining -= 4 + ln
                    final = remaining <= 0
                    aad = f"{token}|{i}|{n}|{int(final)}".encode()
                    data = self.open_(key, frame, aad)
                    out.write(data)
                    got += len(data)
                    n += 1
                    if got > meta["size"]:
                        raise LinkError("more data than offered")
                    up["bytes"] += len(data)
                    self.progress.emit(token, min(1.0, up["bytes"] / up["total"]))
            if got != meta["size"]:
                raise LinkError("file was cut short")
            os.replace(part, dest)
            mark_downloaded(dest, self.friends[fid].get("host", ""))
        except Exception as e:
            try:
                part.unlink()
            except OSError:
                pass
            self.receive_failed.emit(token, str(e))
            self._uploads.pop(token, None)
            return h._reply(400, {"error": str(e)})
        up["done"].append(str(dest))
        h._reply(200, raw=self.seal(key, json.dumps({"ok": True}).encode(), h.path.encode()))
        if len(up["done"]) == len(up["files"]):
            self._uploads.pop(token, None)
            self.received.emit({"token": token, "fid": fid, "name": self.display(fid), "paths": up["done"]})

    # ------------------------------------------------------------ client side
    def _addr(self, fid):
        """Where to reach a friend: the address we last heard them on, else try every address they've told us
        about (LAN, Wi-Fi, Tailscale/VPN) at once and use the first one that answers, in that order."""
        f = self.friends[fid]
        near = self.nearby.get(fid)
        if near and time.time() - near["seen"] < 20:
            return near["ip"], near["port"]
        port = int(f.get("port") or TCP_PORT)
        cands = []
        for ip in [f.get("ip")] + list(f.get("addrs") or []):
            if ip and ip not in cands:
                cands.append(ip)
        if not cands:
            raise LinkError(f"I don't know where {self.display(fid)} is")
        res = {}                                   # ip -> True (answered) / False (failed)

        def probe(ip):
            try:
                socket.create_connection((ip, port), timeout=2.5).close()
                res[ip] = True
            except OSError:
                res[ip] = False
        for ip in cands:
            threading.Thread(target=probe, args=(ip,), daemon=True).start()
        end = time.time() + 2.8
        while time.time() < end:
            for ip in cands:                       # best = first in order that answered, once all before it failed
                if res.get(ip) is None:
                    break
                if res[ip]:
                    f["ip"] = ip
                    return ip, port
            else:
                break
            time.sleep(0.02)
        for ip in cands:
            if res.get(ip):
                f["ip"] = ip
                return ip, port
        raise LinkError(f"couldn't reach {self.display(fid)}. Is their bot running, and are you on the same network or VPN?")

    def _post(self, ip, port, path, body, headers=None, timeout=150):
        c = HTTPConnection(ip, port, timeout=timeout)
        try:
            c.request("POST", path, body=body, headers={"Content-Length": str(len(body)), **(headers or {})})
            r = c.getresponse()
            data = r.read()
            if r.status != 200:
                try:
                    msg = json.loads(data).get("error", r.status)
                except Exception:
                    msg = r.status
                raise LinkError(str(msg))
            return data
        finally:
            c.close()

    def my_theme(self):
        """Our portal / panel theme as friends should see it, one of THEMES ("auto" follows the buddy)."""
        import themes
        t = self.cfg.get("theme", "auto")
        if t == "auto":
            t = themes.BUDDY.get((self.cfg.get("look") or {}).get("animal"), "auto")
        t = themes.like(t)                        # a plugin's theme: friends see the built-in one it's most like
        if t in THEMES:
            return t
        return "tech" if is_robot(self.cfg.get("look")) else "forest"

    def _call(self, fid, path, obj, timeout=150):
        key = self.key_for(fid)
        ip, port = self._addr(fid)
        obj = {**obj, "ts": time.time(), "n": secrets.token_hex(8), "addrs": local_addrs(),
               "look": self.cfg.get("look") or {}, "theme": self.my_theme()}
        raw = self._post(ip, port, path, self.seal(key, json.dumps(obj).encode(), path.encode()),
                         {"X-Bolt-Id": self.id}, timeout)
        self.online[fid] = time.time()
        return json.loads(self.open_(key, raw, path.encode()))

    def request_pair(self, ip, port=TCP_PORT, on_code=None):
        """Ask another bot to be friends (blocking; run in a thread). Returns (ok, message, friend).
        on_code(code, name) is called as soon as the 6-digit code is known, so it can be shown."""
        try:
            hi = json.loads(self._post(ip, int(port), "/hi", b"{}", timeout=8))
            if not hi.get("pub") or hi.get("id") == self.id:
                raise LinkError("that isn't another bot")
            if hi["id"] in self.friends and self.friends[hi["id"]].get("pub") == hi["pub"] and self._still_friends(hi["id"]):
                return True, f"You're already friends with {hi.get('name')}.", self.friends[hi["id"]]
            if on_code:
                on_code(pair_code(self.pub, hi["pub"]), str(hi.get("name", "Bot")))
            raw = self._post(ip, int(port), "/pair", json.dumps(self.me()).encode(), timeout=100)
            them = json.loads(raw)
            if them.get("pub") != hi["pub"] or them.get("id") != hi["id"]:
                raise LinkError("the other bot's key changed mid-pairing. Not safe, stopping")
            self.friends[them["id"]] = {**self._kept(them["id"], them["pub"]), "name": str(them.get("name", "Bot"))[:40], "host": str(them.get("host", ""))[:60],
                                        "pub": them["pub"], "look": them.get("look") or {},
                                        "theme": them.get("theme") if them.get("theme") in THEMES else None, "ip": ip,
                                        "port": int(them.get("port") or port),
                                        "addrs": clean_addrs((them.get("addrs") or []) + [ip]), "added": time.time()}
            self.online[them["id"]] = time.time()
            self.save_friends()
            return True, f"You're now friends with {them.get('name')}!", self.friends[them["id"]]
        except Exception as e:
            msg = str(e)
            if "declined" in msg:
                msg = "They said no (or didn't answer in time)."
            elif "refused" in msg.lower() or "timed out" in msg.lower() or "10061" in msg or "10060" in msg:
                msg = "Couldn't reach that bot. Is it running, and allowed through the firewall?"
            return False, msg, {}

    def say_hello(self, fid, text="Hi!"):
        return self._call(fid, "/hello", {"text": text}, timeout=10)

    def send_files(self, fid, paths, job):
        """Blocking. Emits send_status(job, state, fraction, msg)."""
        try:
            files = [{"name": os.path.basename(p), "size": os.path.getsize(p)} for p in paths]
            self.send_status.emit(job, "waiting", 0.0, f"Waiting for {self.display(fid)} to accept…")
            ans = self._call(fid, "/offer", {"files": files}, timeout=150)
            if not ans.get("accept"):
                return self.send_status.emit(job, "declined", 0.0, ans.get("reason") or "declined")
            token = ans["token"]
            key = self.key_for(fid)
            ip, port = self._addr(fid)
            total = max(1, sum(f["size"] for f in files))
            sent = 0
            for i, p in enumerate(paths):
                size = os.path.getsize(p)
                nchunks = max(1, -(-size // CHUNK))
                length = size + nchunks * (4 + 12 + 16)
                path = f"/upload/{token}/{i}"
                c = HTTPConnection(ip, port, timeout=120)
                c.putrequest("POST", path)
                c.putheader("X-Bolt-Id", self.id)
                c.putheader("Content-Length", str(length))
                c.endheaders()
                with open(p, "rb") as fh:
                    for n in range(nchunks):
                        data = fh.read(CHUNK)
                        final = n == nchunks - 1
                        frame = self.seal(key, data, f"{token}|{i}|{n}|{int(final)}".encode())
                        c.send(struct.pack(">I", len(frame)) + frame)
                        sent += len(data)
                        self.send_status.emit(job, "sending", sent / total, os.path.basename(p))
                r = c.getresponse()
                body = r.read()
                c.close()
                if r.status != 200:
                    raise LinkError(json.loads(body).get("error", r.status))
            self.send_status.emit(job, "done", 1.0, f"Delivered to {self.display(fid)}!")
        except Exception as e:
            self.send_status.emit(job, "failed", 0.0, str(e))
