// Bakes Emberwing: every pose of dragon.js, and his fire powers from pixelfx's effects, into the sprite sheets the
// plugin uses (../art and ../effects). Needs Node 18+ and a copy of pixelfx (https://github.com/patch-gg/pixelfx, MIT):
//
//   git clone https://github.com/patch-gg/pixelfx
//   node bake.mjs path/to/pixelfx
//
// Then turn the plugin off and on again in Bolt (Menu → Skills) to see the changes.
import { writeFileSync, mkdirSync, copyFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { pathToFileURL, fileURLToPath } from "node:url";
import * as dragon from "./dragon.js";

const PFX = process.argv[2];
if (!PFX) throw new Error("usage: node bake.mjs path/to/pixelfx");
const HERE = dirname(fileURLToPath(import.meta.url)), ROOT = join(HERE, "..");
const imp = (p) => import(pathToFileURL(join(PFX, p)).href);
const core = await imp("src/core/index.js");
const { encodePNG } = await imp("tools/lib/png.mjs");
const { createFrame, clearFrame, createFx, composite, painterFor, PAL } = core;
dragon.use(core);

function sheet(frames, w, h, file) {
  const n = frames.length, cols = Math.max(1, Math.min(n, Math.ceil(Math.sqrt((n * h) / w)))), rows = Math.ceil(n / cols);
  const out = new Uint8ClampedArray(cols * w * rows * h * 4);
  frames.forEach((px, i) => {
    const x0 = (i % cols) * w, y0 = Math.floor(i / cols) * h;
    for (let y = 0; y < h; y++) out.set(px.subarray(y * w * 4, (y + 1) * w * 4), ((y0 + y) * cols * w + x0) * 4);
  });
  writeFileSync(file, encodePNG(cols * w, rows * h, out));
  return cols;
}

// ---------------------------------------------------------------- the dragon's poses
mkdirSync(join(ROOT, "art"), { recursive: true });
const order = [];
for (const body of dragon.BODIES) for (const eyes of dragon.EYES) for (const mouth of dragon.MOUTHS) order.push({ body, eyes, mouth });
const art = { w: dragon.W, h: dragon.H, ox: dragon.OX, oy: dragon.OY, order: order.map((o) => `${o.body} ${o.eyes} ${o.mouth}`), palettes: {} };
for (const [key, pal] of Object.entries(dragon.PALETTES)) {
  const f = createFrame(dragon.W, dragon.H, -dragon.OX, -dragon.OY), frames = [];
  for (const pose of order) {
    clearFrame(f);
    dragon.draw(painterFor(f), pose, pal);
    frames.push(composite(f, new Uint8ClampedArray(dragon.W * dragon.H * 4), null));
  }
  art.cols = sheet(frames, dragon.W, dragon.H, join(ROOT, "art", `${key}.png`));
  art.palettes[key] = { label: pal.label, body: pal.scale[3], shade: pal.scale[1], hi: pal.scale[5], accent: pal.seam, eye: pal.eye, out: pal.out,
                        glow: pal.glow, cheek: pal.wing[3], mouth: pal.mouth, claw: pal.claw };
  console.log("dragon", key, frames.length, "poses");
}
writeFileSync(join(ROOT, "art", "art.json"), JSON.stringify(art, null, 1));

// ---------------------------------------------------------------- his powers, from pixelfx's effects
// where: "feet" | "middle" | "head", or cell: [x, y] on his grid (he faces right); flip: turn round when he faces left;
// move: [x, y] effect pixels a second (it travels); cycles: how many rounds of a looping effect to keep.
// red-hot: deeper than pixelfx's fire ramp, so the !, halo and the like don't look like Bolt's gold ones
const RED_HOT = ["#1f0606", "#4a0c0a", "#8a160e", "#c42a12", "#ee4a16", "#ff7424", "#ffa848", "#ffd890"];
const POWERS = {
  breath: { id: "fire/fire-breath", cell: [16.5, 9], flip: true, cycles: 1 },
  fireball: { id: "fire/fireball", cell: [17, 8], flip: true, cycles: 1, move: [150, 0] },
  ring: { id: "fire/fire-ring", where: "feet" },
  tornado: { id: "fire/fire-tornado", where: "feet", cycles: 1 },
  meteor: { id: "fire/meteor", cell: [30, 21.5], flip: true },
  blaze: { id: "fire/spirit-flame", where: "feet", cycles: 1, options: { palette: PAL.fire } },
  pillar: { id: "fire/flame-pillar", where: "feet", cycles: 1 },
  portal: { id: "arcane/portal", where: "feet", cycles: 1, options: { palette: PAL.fire } },
  // Bolt's own effects, recoloured to fire: the plugin plays these instead of his defaults while he's your buddy
  confetti: { id: "ui/confetti", where: "feet", options: { palette: ["#8c1d1c", "#cc3a1a", "#f2701f", "#ffae35", "#ffe27a", "#fff8d6", "#ff5a2a"] } },
  hearts: { id: "status/charmed", where: "head", options: { palette: ["#4a1118", "#8c1d1c", "#cc3a1a", "#f2701f", "#ffae35", "#ffe27a", "#fff8d6"] } },
  sleep: { id: "status/sleep", where: "head", options: { palette: ["#2a0e08", "#5a1a0c", "#a8341a", "#f2701f", "#ffcf7a", "#fff4dc"] } },
  alert: { id: "ui/exclamation", where: "head", options: { palette: RED_HOT } },
  dizzy: { id: "status/confused", where: "head", options: { palette: ["#2a0e08", "#6a1a10", "#cc3a1a", "#f2701f", "#ffcf7a", "#fff4dc"],
                                                         marks: ["#2a1608", "#b0401a", "#ffb347", "#fff0c0"] } },
  halo: { id: "holy/halo", where: "head", options: { palette: RED_HOT } },
};
mkdirSync(join(ROOT, "effects"), { recursive: true });
const index = {};
for (const [name, pw] of Object.entries(POWERS)) {
  const mod = await imp(`src/fx/${pw.id}.js`), meta = mod.meta, [W, H] = meta.size, [OX, OY] = meta.origin, fps = meta.fps;
  const n = meta.loop ? Math.round(meta.duration * fps * (pw.cycles ?? 1)) : Math.round(meta.duration * fps) + 1;
  const frame = createFrame(W, H, 0, 0), inst = createFx(mod, { x: OX, y: OY, ...(pw.options ?? {}) }), raw = [];
  let x0 = W, y0 = H, x1 = -1, y1 = -1;
  for (let i = 0; i < n; i++) {
    if (i > 0) inst.update(1 / fps);
    clearFrame(frame);
    inst.draw(frame);
    const px = composite(frame, new Uint8ClampedArray(W * H * 4), null);
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) if (px[(y * W + x) * 4 + 3] > 8) {
      if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
    }
    raw.push(px);
  }
  const w = x1 - x0 + 1, h = y1 - y0 + 1;
  const frames = raw.map((px) => { const o = new Uint8ClampedArray(w * h * 4); for (let y = 0; y < h; y++) o.set(px.subarray(((y + y0) * W + x0) * 4, ((y + y0) * W + x0 + w) * 4), y * w * 4); return o; });
  const cols = sheet(frames, w, h, join(ROOT, "effects", `${name}.png`));
  index[name] = { id: pw.id, name: meta.name, w, h, n, fps, loop: !!meta.loop, ox: OX - x0, oy: OY - y0, actor: !!meta.actor, cols,
                  ...(pw.where ? { where: pw.where } : {}), ...(pw.cell ? { cell: pw.cell } : {}), ...(pw.flip ? { flip: true } : {}),
                  ...(pw.move ? { move: pw.move } : {}) };
  console.log("power", name, pw.id, `${w}x${h}`, n, "frames");
}
writeFileSync(join(ROOT, "effects", "effects.json"), JSON.stringify(index, null, 1));
copyFileSync(join(PFX, "LICENSE"), join(ROOT, "effects", "LICENSE-pixelfx.txt"));
