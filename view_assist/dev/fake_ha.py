"""A tiny stand-in for Home Assistant, to try the Bolt card and plugin without a real one.

    python view_assist/dev/fake_ha.py [--port 8124]

Then point a test Bolt's Home Assistant connection at http://127.0.0.1:8124 with the token "dev-token", and open
http://127.0.0.1:8124/preview in a browser. Only what the card and plugin use is here: states, input_text.set_value,
events, and the WebSocket's auth, subscribe_events, subscribe_trigger (state) and fire_event. It also answers like a
one-line Ollama at /api/chat, so a test Bolt can "think" without an AI.
Local testing only: it listens on 127.0.0.1 and takes a fixed token.
"""
import argparse
import json
import time
from pathlib import Path

from aiohttp import WSMsgType, web

TOKEN = "dev-token"
HERE = Path(__file__).resolve().parent
WWW = HERE.parent / "www"


class FakeHA:
    def __init__(self):
        self.states = {"input_text.bolt_ask": self._state("input_text.bolt_ask", "", {"max": 255, "friendly_name": "Ask Bolt"})}
        self.sockets = {}             # id(ws) -> (ws, subs) where subs: id -> ("event", type) | ("trigger", entity) | ("states", None)
        self.log = []

    @staticmethod
    def _state(eid, state, attrs):
        now = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())
        return {"entity_id": eid, "state": str(state), "attributes": attrs, "last_changed": now, "last_updated": now}

    async def set_state(self, eid, state, attrs):
        old = self.states.get(eid)
        new = self._state(eid, state, attrs)
        self.states[eid] = new
        self.log.append(("state", eid, str(state)[:60]))
        for ws, subs in list(self.sockets.values()):
            for sid, (kind, what) in list(subs.items()):
                try:
                    if kind == "trigger" and what == eid and (not old or old["state"] != new["state"]):
                        await ws.send_json({"id": sid, "type": "event", "event": {"variables": {"trigger": {
                            "platform": "state", "entity_id": eid, "from_state": old, "to_state": new}}}})
                    elif kind == "states":
                        await ws.send_json({"id": sid, "type": "event", "event": {"changed": {eid: new}}})
                except Exception:
                    pass

    async def fire(self, etype, data):
        self.log.append(("event", etype, json.dumps(data)[:60]))
        for ws, subs in list(self.sockets.values()):
            for sid, (kind, what) in list(subs.items()):
                if kind == "event" and what in (etype, None):
                    try:
                        await ws.send_json({"id": sid, "type": "event", "event": {"event_type": etype, "data": data}})
                    except Exception:
                        pass


def authed(req):
    return req.headers.get("Authorization") == f"Bearer {TOKEN}"


def app_for(ha):
    r = web.RouteTableDef()

    @r.get("/api/")
    async def api(req):
        return web.json_response({"message": "API running."}) if authed(req) else web.Response(status=401)

    @r.get("/api/states")
    async def states(req):
        return web.json_response(list(ha.states.values())) if authed(req) else web.Response(status=401)

    @r.get("/api/states/{eid}")
    async def get_state(req):
        if not authed(req):
            return web.Response(status=401)
        st = ha.states.get(req.match_info["eid"])
        return web.json_response(st) if st else web.json_response({"message": "Entity not found."}, status=404)

    @r.post("/api/states/{eid}")
    async def post_state(req):
        if not authed(req):
            return web.Response(status=401)
        body = await req.json()
        eid = req.match_info["eid"]
        await ha.set_state(eid, body.get("state", ""), body.get("attributes") or {})
        return web.json_response(ha.states[eid], status=200)

    @r.post("/api/services/{domain}/{service}")
    async def service(req):
        if not authed(req):
            return web.Response(status=401)
        d, s, body = req.match_info["domain"], req.match_info["service"], await req.json()
        ha.log.append(("service", f"{d}.{s}", json.dumps(body)[:80]))
        if (d, s) == ("input_text", "set_value"):
            eid = body["entity_id"]
            old = ha.states.get(eid)
            if not old:
                return web.json_response({"message": "no such entity"}, status=400)
            v = str(body.get("value", ""))
            if len(v) > old["attributes"].get("max", 100):
                return web.json_response({"message": "value too long"}, status=400)
            await ha.set_state(eid, v, old["attributes"])
        return web.json_response([])

    @r.post("/api/events/{etype}")
    async def event(req):
        if not authed(req):
            return web.Response(status=401)
        await ha.fire(req.match_info["etype"], await req.json())
        return web.json_response({"message": "Event fired."})

    @r.get("/api/websocket")
    async def websocket(req):
        ws = web.WebSocketResponse(max_msg_size=1 << 24)
        await ws.prepare(req)
        await ws.send_json({"type": "auth_required", "ha_version": "fake"})
        msg = await ws.receive_json()
        if msg.get("access_token") != TOKEN:
            await ws.send_json({"type": "auth_invalid", "message": "bad token"})
            await ws.close()
            return ws
        await ws.send_json({"type": "auth_ok", "ha_version": "fake"})
        subs = {}
        ha.sockets[id(ws)] = (ws, subs)
        try:
            async for m in ws:
                if m.type != WSMsgType.TEXT:
                    continue
                d = json.loads(m.data)
                t, sid = d.get("type"), d.get("id")
                if t == "subscribe_events":
                    subs[sid] = ("event", d.get("event_type"))
                elif t == "subscribe_trigger":
                    trig = d.get("trigger") or {}
                    subs[sid] = ("trigger", trig.get("entity_id"))
                elif t == "subscribe_states":           # the preview page's stand-in for the frontend's own sync
                    subs[sid] = ("states", None)
                    await ws.send_json({"id": sid, "type": "result", "success": True, "result": ha.states})
                    continue
                elif t == "fire_event":
                    await ha.fire(d.get("event_type"), d.get("event_data") or {})
                await ws.send_json({"id": sid, "type": "result", "success": True, "result": None})
        finally:
            ha.sockets.pop(id(ws), None)
        return ws

    @r.post("/api/chat")                                # a one-line "Ollama"
    async def ollama(req):
        body = await req.json()
        q = body["messages"][-1]["content"]
        text = f"Beep boop! You asked me: {q}" if "joke" not in q.lower() else \
            "Why did the robot go on holiday? It needed to recharge its batteries!"
        return web.Response(text=json.dumps({"message": {"content": text}, "done": True}) + "\n",
                            content_type="application/x-ndjson")

    @r.get("/api/tags")
    async def tags(req):
        return web.json_response({"models": [{"name": "fake"}]})

    @r.get("/dev/log")
    async def devlog(req):
        return web.json_response(ha.log[-50:])

    @r.post("/dev/state")                               # set states for screenshots without a Bolt (no token: local only)
    async def devstate(req):
        body = await req.json()
        await ha.set_state(body["entity_id"], body.get("state", ""), body.get("attributes") or {})
        return web.json_response({"ok": True})

    @r.get("/preview")
    async def preview(req):
        return web.FileResponse(HERE / "preview.html")

    @r.get("/local/bolt-card.js")
    async def card(req):
        return web.FileResponse(WWW / "bolt-card.js", headers={"Cache-Control": "no-store"})

    app = web.Application(client_max_size=1 << 24)
    app.add_routes(r)
    return app


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8124)
    a = ap.parse_args()
    web.run_app(app_for(FakeHA()), host="127.0.0.1", port=a.port, print=lambda *x: print(f"fake HA on http://127.0.0.1:{a.port}", flush=True))
