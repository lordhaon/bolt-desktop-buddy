/* Bolt card: Bolt on a Home Assistant / View Assist screen.
 *
 * Reads sensor.bolt and sensor.bolt_art, which the "View Assist display" plugin on your PC keeps up to date, and asks
 * Bolt things by writing into input_text.bolt_ask. Nothing here talks to the PC directly; it all goes through Home Assistant.
 *
 *   type: custom:bolt-card
 *   entity: sensor.bolt              # optional, these are the defaults
 *   art_entity: sensor.bolt_art
 *   ask_entity: input_text.bolt_ask
 *   full_screen: true                # fill the screen (a View Assist view); false inside a normal dashboard
 *   quick: ["What's the weather?", "Tell me a joke"]
 *   show_clock: true                 # the clock above him
 *   clock_24h: false                 # leave out to follow the screen's language
 *
 * Plain JavaScript, no build step, nothing loaded from the internet.
 */
const BOLT_CARD_VERSION = "1.0.0";

const F = {             // picture numbers in sensor.bolt_art (buddy_art.FRAMES)
  stand: 0, breathe: 1, blink: 2, mouth: 3, mouthUp: 4, walk: [5, 6, 7, 8], sit: 9, doze: 10,
  happy: 19, happyTalk: 20, cheer: 21, wave: [22, 23], hover: [34, 35],
};
const DEFAULT_QUICK = ["What's the weather?", "What's on my calendar?", "Tell me a joke", "My reminders"];

async function decodeArt(a) {
  const bin = Uint8Array.from(atob(a.px), (c) => c.charCodeAt(0));
  const stream = new Blob([bin]).stream().pipeThrough(new DecompressionStream("deflate"));
  const px = new Uint8Array(await new Response(stream).arrayBuffer());
  const pal = a.pal.map((h) => {
    const v = parseInt(h.slice(1), 16);
    return [(v >>> 16) & 255, (v >>> 8) & 255, v & 255, (v >>> 24) & 255];
  });
  const n = a.frames.length, size = a.w * a.h, frames = [];
  for (let f = 0; f < n; f++) {
    const c = document.createElement("canvas");
    c.width = a.w; c.height = a.h;
    const g = c.getContext("2d"), img = g.createImageData(a.w, a.h);
    for (let i = 0; i < size; i++) {
      const k = px[f * size + i];
      if (!k) continue;
      const [r, gg, b, al] = pal[k];
      img.data.set([r, gg, b, al], i * 4);
    }
    g.putImageData(img, 0, 0);
    frames.push(c);
  }
  return { w: a.w, h: a.h, frames, scale: a.scale || 2, pad: a.pad || [4, 7] };
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function when(ts) {
  const d = new Date(ts * 1000), now = new Date();
  const t = d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  const days = Math.round((new Date(d.toDateString()) - new Date(now.toDateString())) / 864e5);
  if (days === 0) return { day: "Today", t };
  if (days === 1) return { day: "Tomorrow", t };
  return { day: d.toLocaleDateString([], { weekday: "short", month: "short", day: "numeric" }), t };
}

class BoltCard extends HTMLElement {
  setConfig(config) {
    this._cfg = {
      entity: "sensor.bolt", art_entity: "sensor.bolt_art", ask_entity: "input_text.bolt_ask",
      full_screen: true, quick: DEFAULT_QUICK, show_chat: true, show_reminders: true, show_clock: true, ...config,
    };
    if (!this.shadowRoot) this._build();
  }

  static getStubConfig() { return { full_screen: false }; }
  getCardSize() { return this._cfg?.full_screen ? 12 : 8; }

  set hass(h) {
    this._hass = h;
    const st = h.states[this._cfg.entity], art = h.states[this._cfg.art_entity];
    if (st !== this._st) { this._st = st; this._update(); }
    if (art && art.state !== this._artId) {
      this._artId = art.state;
      decodeArt(art.attributes).then((a) => { this._art = a; this._fit(); }).catch((e) => console.warn("bolt-card art", e));
    }
  }

  connectedCallback() {
    if (!this._timer) this._timer = setInterval(() => this._tick(), 1000 / 8);
    if (!this._clock) this._clock = setInterval(() => this._update(), 20000);
    if (!this._clockT) { this._showClock(); this._clockT = setInterval(() => this._showClock(), 1000); }
    if (!this._ro && window.ResizeObserver) { this._ro = new ResizeObserver(() => this._fit()); this._ro.observe(this); }
  }

  disconnectedCallback() {
    clearInterval(this._timer); clearInterval(this._clock); clearInterval(this._clockT); this._timer = this._clock = this._clockT = null;
    if (this._ro) { this._ro.disconnect(); this._ro = null; }
  }

  // ------------------------------------------------------------ layout
  _build() {
    const root = this.attachShadow({ mode: "open" });
    root.innerHTML = `<style>${CSS}</style>
      <div class="card ${this._cfg.full_screen ? "full" : ""}">
        <div class="stage">
          <div class="top"><span class="name"></span><span class="dot"></span><span class="status"></span></div>
          <div class="clock"><div class="time"></div><div class="date"></div></div>
          <div class="bubble hidden"><div class="btext"></div></div>
          <canvas class="bolt"></canvas>
          <div class="ground"></div>
        </div>
        <div class="side">
          <section class="rem"><h2>⏰ Reminders</h2><ul class="rems"></ul></section>
          <section class="talk"><h2>💬 Chat</h2><div class="chat"></div></section>
        </div>
        <div class="bar">
          <div class="quick"></div>
          <form class="ask"><input class="q" maxlength="240" autocomplete="off" placeholder="Ask Bolt something…">
            <button class="send" type="submit">Send</button></form>
          <div class="note"></div>
        </div>
      </div>`;
    this._$ = (s) => root.querySelector(s);
    this._canvas = this._$("canvas.bolt");
    this._$("form.ask").addEventListener("submit", (e) => { e.preventDefault(); this._send(this._$(".q").value); });
    this._$(".quick").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) this._send(b.dataset.q); });
    this._canvas.addEventListener("click", () => { this._pose = { kind: "cheer", until: Date.now() + 1200 }; });
    this._x = 0.5; this._dir = 1; this._walkTo = null; this._t = 0;
  }

  _fit() {
    const c = this._canvas, stage = this._$(".stage");
    if (!c || !this._art) return;
    const a = this._art, avail = Math.max(120, stage.clientHeight * (this._cfg.show_clock !== false ? 0.5 : 0.62));
    this._k = Math.max(1, Math.floor(avail / a.h));
    c.width = a.w * this._k; c.height = a.h * this._k;
    const below = Math.max(0, a.h - (22 + a.pad[1]) * a.scale) * this._k;     // empty rows under his feet (grid is 22 tall)
    this._headPad = a.pad[1] * a.scale * this._k;                              // empty rows over his head
    c.style.bottom = `calc(14% - ${below + 2}px)`;
    c.getContext("2d").imageSmoothingEnabled = false;
  }

  // ------------------------------------------------------------ state from Home Assistant
  _online() {
    const a = this._st?.attributes;
    if (!a || ["unavailable", "unknown"].includes(this._st.state)) return false;
    return Date.now() / 1000 - (a.updated || 0) < (a.heartbeat || 45) * 3 + 10;
  }

  _update() {
    if (!this.shadowRoot) return;
    const a = this._st?.attributes || {}, th = a.theme || {}, card = this._$(".card");
    const vars = { bg: th.bg, deep: th.deep, field: th.field, line: th.line, border: th.border, accent: th.accent,
      text: th.text, muted: th.muted, namec: th.name_color, bubble: th.bubble, btext: th.bubble_text,
      bline: th.bubble_line, button: th.button, good: th.good };
    for (const [k, v] of Object.entries(vars)) if (v) card.style.setProperty(`--${k}`, v);
    card.dataset.theme = th.name || "tech";
    const online = this._online();
    this._$(".name").textContent = a.name || "Bolt";
    this._$(".dot").className = `dot ${online ? "on" : "off"}`;
    this._$(".status").textContent = !this._st ? "waiting for the PC…" : online ? "" : "PC is asleep or off";
    card.classList.toggle("offline", !online);

    // reminders
    const rems = a.reminders || [];
    this._$(".rem").style.display = this._cfg.show_reminders ? "" : "none";
    this._$(".rems").innerHTML = rems.length ? rems.map((r) => {
      const w = when(r.due);
      return `<li><span class="when"><b>${esc(w.t)}</b><i>${esc(w.day)}</i></span><span class="what">${esc(r.text)}${r.repeat ? ' <span class="rep">↻</span>' : ""}</span></li>`;
    }).join("") : `<li class="empty">Nothing coming up.</li>`;

    // chat
    const chat = a.chat || [], box = this._$(".chat");
    this._$(".talk").style.display = this._cfg.show_chat ? "" : "none";
    const sig = JSON.stringify(chat.map((c) => [c.at, c.text]));
    if (sig !== this._chatSig) {
      this._chatSig = sig;
      box.innerHTML = chat.length ? chat.map((c) =>
        `<div class="line ${c.who === "you" ? "you" : "bot"} ${esc(c.src)}">${c.who === "you" ? "" : `<span class="who">${esc(a.name || "Bolt")}</span>`}${esc(c.text)}</div>`).join("")
        : `<div class="line hint">Say “ask ${esc(a.name || "Bolt")} …” or type below.</div>`;
      box.scrollTop = box.scrollHeight;
    }

    // bubble
    const b = a.bubble || {};
    if (b.at && b.at !== this._bubbleAt) {
      const fresh = this._bubbleAt !== undefined || Date.now() / 1000 - b.at < 15;
      this._bubbleAt = b.at;
      if (fresh) this._show(b.text);
    }
    if (this._waiting && a.answer_id === this._waiting.id) this._waiting = null;

    // the bar
    const q = this._cfg.quick || [];
    const qs = JSON.stringify(q);
    if (qs !== this._quickSig) {
      this._quickSig = qs;
      this._$(".quick").innerHTML = q.map((t) => `<button type="button" data-q="${esc(t)}">${esc(t)}</button>`).join("");
    }
    const canAsk = !!this._hass?.states[this._cfg.ask_entity];
    this._$(".note").textContent = !this._st ? "" : !canAsk ? `Add ${this._cfg.ask_entity} (see the guide) to ask from here.`
      : a.accept === false ? "Asking from this screen is off on the PC." : "";
  }

  _showClock() {
    if (!this.shadowRoot) return;
    const box = this._$(".clock"), on = this._cfg.show_clock !== false;
    box.style.display = on ? "" : "none";
    if (!on) return;
    const now = new Date(), opt = { hour: "numeric", minute: "2-digit" };
    if (this._cfg.clock_24h !== undefined) opt.hour12 = !this._cfg.clock_24h;
    const parts = now.toLocaleTimeString([], opt).split(/\s+/);          // "6:42" and "PM" apart, so PM can be small
    const t = `${parts[0]}${parts[1] ? `<small>${parts.slice(1).join(" ")}</small>` : ""}`;
    if (t !== this._clockText) { this._clockText = t; this._$(".time").innerHTML = t; }
    const d = now.toLocaleDateString([], { weekday: "long", month: "long", day: "numeric" });
    if (d !== this._dateText) { this._dateText = d; this._$(".date").textContent = d; }
  }

  _show(text) {
    const el = this._$(".bubble");
    this._$(".btext").textContent = text;
    el.classList.remove("hidden", "pop"); void el.offsetWidth; el.classList.add("pop");
    const secs = Math.min(20, 4 + text.length / 14);
    this._talkUntil = Date.now() + Math.min(secs, 2 + text.length / 18) * 1000;
    this._pose = { kind: "wave", until: Date.now() + 900 };
    clearTimeout(this._hideT);
    this._hideT = setTimeout(() => el.classList.add("hidden"), secs * 1000);
  }

  async _send(text) {
    text = String(text || "").trim();
    if (!text || !this._hass) return;
    const id = Math.random().toString(36).slice(2, 8);
    const ent = this._cfg.ask_entity;
    try {
      if (this._hass.states[ent]) {
        const max = this._hass.states[ent].attributes.max || 255;
        await this._hass.callService("input_text", "set_value", { entity_id: ent, value: `${id}|${text}`.slice(0, max) });
      } else {
        await this._hass.callApi("POST", "events/bolt_ask", { text: `${id}|${text}` });   // needs an admin user
      }
      this._$(".q").value = "";
      this._waiting = { id, until: Date.now() + 30000 };
    } catch (e) {
      this._show(`I couldn't hear that: ${e.message || e}`);
    }
  }

  // ------------------------------------------------------------ him
  _frame(now) {
    const t = this._t;
    if (!this._online()) return (t % 40 < 30) ? F.doze : F.sit;
    if (this._pose && now < this._pose.until) {
      if (this._pose.kind === "cheer") return F.cheer;
      return F.wave[Math.floor(t / 2) % 2];
    }
    if (this._waiting && now < this._waiting.until) return F.hover[Math.floor(t / 2) % 2];
    if (this._talkUntil && now < this._talkUntil) return [F.mouth, F.stand, F.happyTalk, F.breathe][Math.floor(t / 2) % 4];
    if (this._walkTo !== null) return F.walk[Math.floor(t / 2) % 4];
    if (t % 60 === 0 || t % 60 === 1) return F.blink;
    return Math.floor(t / 8) % 2 ? F.breathe : F.stand;
  }

  _tick() {
    if (!this._art || !this._canvas) return;
    if (!this._k) this._fit();
    this._t++;
    const now = Date.now(), busy = (this._talkUntil && now < this._talkUntil) || this._waiting;
    // now and then he wanders a little across his stage
    if (this._walkTo === null && !busy && this._online() && this._t % 80 === 0 && Math.random() < 0.5)
      this._walkTo = 0.2 + Math.random() * 0.6;
    if (this._walkTo !== null) {
      if (busy) this._walkTo = null;
      else {
        const d = this._walkTo - this._x;
        this._dir = d >= 0 ? 1 : -1;
        if (Math.abs(d) < 0.01) this._walkTo = null;
        else this._x += Math.sign(d) * 0.006;
      }
    }
    const c = this._canvas, g = c.getContext("2d"), f = this._art.frames[this._frame(now)] || this._art.frames[0];
    g.clearRect(0, 0, c.width, c.height);
    g.imageSmoothingEnabled = false;
    g.save();
    if (this._dir < 0) { g.translate(c.width, 0); g.scale(-1, 1); }
    g.drawImage(f, 0, 0, c.width, c.height);
    g.restore();
    const stage = this._$(".stage");
    const left = this._x * (stage.clientWidth - c.width);
    c.style.left = `${Math.max(0, left)}px`;
    const bub = this._$(".bubble");
    const bw = bub.offsetWidth, cx = Math.max(0, left) + c.width / 2;
    const head = c.offsetTop + (this._headPad || 0) * 0.6;          // just over his head, but under the name line
    const clock = this._$(".clock"), under = clock.offsetParent ? clock.offsetTop + clock.offsetHeight + 8 : 48;
    bub.style.top = `${Math.max(under, head - bub.offsetHeight - 16)}px`;
    bub.style.left = `${Math.min(Math.max(8, cx - bw / 2), stage.clientWidth - bw - 8)}px`;
    bub.style.setProperty("--tail", `${Math.min(Math.max(18, cx - parseFloat(bub.style.left)), bw - 18)}px`);
  }
}

const CSS = `
:host { display: block; height: 100%; }
.card { --bg:#161e28; --deep:#0f1720; --field:#1e222b; --line:#2b3a4a; --border:#3a8fd1; --accent:#6ec6ff; --text:#e6edf3;
  --muted:#8b9bb0; --namec:#7dffb0; --bubble:#fdfdf8; --btext:#1e2430; --bline:#1e2430; --button:#1f4a6e; --good:#3a9a61;
  box-sizing: border-box; display: grid; grid-template-columns: minmax(0, 3fr) minmax(260px, 2fr);
  grid-template-rows: minmax(0, 1fr) auto; gap: 12px; padding: 12px; min-height: 480px;
  background: radial-gradient(120% 90% at 30% 0%, var(--bg), var(--deep)); color: var(--text);
  font-family: "Segoe UI", Roboto, system-ui, sans-serif; border: 3px solid var(--border); border-radius: 16px; overflow: hidden; }
.card.full { height: 100vh; border-radius: 0; border-width: 0; }
.card * { box-sizing: border-box; }
.stage { position: relative; min-height: 300px; border-radius: 14px; overflow: hidden;
  background: linear-gradient(var(--field), var(--deep)); border: 3px solid var(--line); }
.stage::before { content: ""; position: absolute; inset: 0; opacity: .5; pointer-events: none;
  background-image: radial-gradient(var(--accent) 1px, transparent 1.5px); background-size: 38px 38px; background-position: 7px 11px;
  -webkit-mask-image: linear-gradient(#000, transparent 70%); mask-image: linear-gradient(#000, transparent 70%); }
.top { position: absolute; top: 10px; left: 14px; right: 14px; display: flex; align-items: center; gap: 8px; z-index: 3; }
.clock { position: absolute; top: 36px; left: 0; right: 0; text-align: center; z-index: 1; pointer-events: none; }
.time { font: 700 clamp(44px, 10vh, 104px)/1 ui-monospace, Consolas, monospace; color: var(--text); letter-spacing: 2px;
  text-shadow: 4px 4px 0 var(--deep), 0 0 24px color-mix(in srgb, var(--accent) 35%, transparent); }
.time small { font-size: .38em; margin-left: .25em; color: var(--accent); letter-spacing: 1px; }
.date { margin-top: 4px; font: 600 clamp(14px, 2.4vh, 22px)/1.2 "Segoe UI", Roboto, system-ui, sans-serif; color: var(--muted); }
.offline .time { opacity: .6; }
.name { font: 700 clamp(18px, 2.6vw, 28px)/1 ui-monospace, Consolas, monospace; color: var(--namec); letter-spacing: 1px;
  text-shadow: 2px 2px 0 var(--deep); }
.dot { width: 12px; height: 12px; border-radius: 3px; background: var(--muted); }
.dot.on { background: var(--good); box-shadow: 0 0 10px var(--good); }
.status { color: var(--muted); font-size: 14px; }
.ground { position: absolute; left: 0; right: 0; bottom: 0; height: 14%; background: var(--line);
  border-top: 4px solid var(--border); box-shadow: inset 0 6px 0 rgba(255,255,255,.06); }
canvas.bolt { position: absolute; bottom: calc(14% - 6px); image-rendering: pixelated; cursor: pointer; z-index: 2; }
.offline canvas.bolt { filter: saturate(.4) brightness(.8); }
.bubble { position: absolute; top: 48px; max-width: min(92%, 560px); z-index: 4; background: var(--bubble); color: var(--btext);
  border: 3px solid var(--bline); border-radius: 12px; padding: 12px 16px; font-size: clamp(16px, 2vw, 24px); line-height: 1.3;
  box-shadow: 4px 4px 0 rgba(0,0,0,.35); transition: opacity .25s; }
.bubble::after { content: ""; position: absolute; bottom: -14px; left: var(--tail, 40px); width: 18px; height: 14px;
  background: var(--bubble); border: 3px solid var(--bline); border-top: 0; border-left: 0; transform: translateX(-50%) skewX(-30deg); }
.bubble.hidden { opacity: 0; pointer-events: none; }
.bubble.pop { animation: pop .25s steps(3); }
@keyframes pop { from { transform: scale(.85); } to { transform: scale(1); } }
.btext { max-height: 9.5em; overflow: hidden; }
.side { display: flex; flex-direction: column; gap: 12px; min-height: 0; }
section { background: color-mix(in srgb, var(--deep) 75%, transparent); border: 3px solid var(--line); border-radius: 14px;
  padding: 10px 12px; min-height: 0; display: flex; flex-direction: column; }
section.rem { flex: 0 1 auto; max-height: 45%; }
section.talk { flex: 1 1 0; }
h2 { margin: 0 0 8px; font: 700 15px/1.2 ui-monospace, Consolas, monospace; color: var(--accent); letter-spacing: .5px; text-transform: uppercase; }
ul { list-style: none; margin: 0; padding: 0; overflow: auto; }
li { display: flex; gap: 12px; align-items: center; padding: 7px 0; border-bottom: 2px dashed var(--line); font-size: 17px; }
li:last-child { border-bottom: 0; }
li.empty { color: var(--muted); }
.when { display: flex; flex-direction: column; flex: none; width: 88px; padding: 4px 8px; border-radius: 8px; background: var(--button);
  border: 2px solid var(--border); text-align: center; }
.when b { font: 700 15px ui-monospace, Consolas, monospace; } .when i { font-style: normal; font-size: 12px; color: var(--muted); }
.rep { color: var(--accent); }
.chat { overflow: auto; display: flex; flex-direction: column; gap: 6px; flex: 1; scroll-behavior: smooth; }
.line { max-width: 88%; padding: 7px 11px; border-radius: 10px; font-size: 16px; line-height: 1.3; border: 2px solid var(--line); }
.line.bot { align-self: flex-start; background: var(--field); }
.line.you { align-self: flex-end; background: var(--button); border-color: var(--border); }
.line.reminder { border-color: var(--accent); }
.line.pc { opacity: .75; }
.line.hint { align-self: center; color: var(--muted); border-style: dashed; }
.who { display: block; font: 700 12px ui-monospace, Consolas, monospace; color: var(--namec); margin-bottom: 2px; }
.bar { grid-column: 1 / -1; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.quick { display: flex; gap: 8px; flex-wrap: wrap; }
.quick button, .send { font: 600 16px "Segoe UI", Roboto, system-ui, sans-serif; color: var(--text); background: var(--button);
  border: 3px solid var(--border); border-radius: 12px; padding: 10px 16px; min-height: 48px; cursor: pointer; box-shadow: 0 4px 0 var(--deep); }
.quick button:active, .send:active { transform: translateY(3px); box-shadow: 0 1px 0 var(--deep); }
.send { background: var(--border); color: var(--deep); }
form.ask { display: flex; gap: 8px; flex: 1 1 320px; }
.q { flex: 1; min-width: 0; min-height: 48px; font-size: 18px; color: var(--text); background: var(--field);
  border: 3px solid var(--line); border-radius: 12px; padding: 0 14px; outline: none; }
.q:focus { border-color: var(--accent); }
.note { flex-basis: 100%; color: var(--muted); font-size: 13px; }
.note:empty { display: none; }
@media (max-width: 760px) {
  .card { grid-template-columns: 1fr; grid-template-rows: minmax(300px, 50vh) auto auto; }
  .card.full { height: auto; min-height: 100vh; }
  section.rem { max-height: none; }
  .side { max-height: none; }
  section.talk { min-height: 220px; }
}
@media (max-height: 520px) and (min-width: 761px) {         /* small displays like a 960x480 Echo Show 5 */
  .card { gap: 8px; padding: 8px; min-height: 0; }
  .quick button { padding: 6px 10px; min-height: 40px; font-size: 14px; }
  .q, .send { min-height: 40px; }
  li { padding: 4px 0; font-size: 15px; }
  .clock { top: 30px; }
}
`;

if (!customElements.get("bolt-card")) customElements.define("bolt-card", BoltCard);
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "bolt-card"))
  window.customCards.push({ type: "bolt-card", name: "Bolt", description: "Your Bolt buddy, his chat and your reminders." });
console.info(`%c BOLT-CARD %c ${BOLT_CARD_VERSION} `, "background:#3a8fd1;color:#0f1720;font-weight:700", "");
