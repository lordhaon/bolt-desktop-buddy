// Emberwing, drawn in code with pixelfx's painter (https://github.com/patch-gg/pixelfx, MIT).
//
// One pixel here is one cell of Bolt's 18 x 22 buddy grid: x 0..17 left to right, y 0..21 top to bottom, his feet on
// row 21. He faces right (Bolt mirrors him when he walks left). draw(p, pose, pal) paints one pose; bake.mjs paints every
// pose into the sprite sheet the plugin uses.
//
// How it's built: each body part is a simple shape (an ellipse, a polygon, a thick curve). Every pixel takes the part
// that's in front, then gets shaded from that part's own shape (light from the upper left, a warm glow from below), and
// the whole thing gets a 1 px outline, with a darker edge where a part sits in front of another. Change a shape, a ramp
// or a number and run bake.mjs again.

// pixelfx's helpers (bake.mjs hands them over from wherever pixelfx is): at (pick a ramp step), hex, clamp
let at, hex, clamp;
export function use(core) { ({ at, hex, clamp } = core); }

export const W = 28, H = 28, OX = 5, OY = 5;          // the frame: grid x -5..22, y -5..22

export const PALETTES = {
  obsidian: {
    label: "Obsidian",
    scale: ["#120d14", "#1f1820", "#2e2430", "#433445", "#5d4a5c", "#7a6274"],
    belly: ["#3a1a14", "#5e2a1a", "#8a3d1e", "#b4552a"],
    seam: "#ff8a2a", glow: "#ff6a1a",
    wing: ["#3a0c10", "#5e1416", "#8a2018", "#b8361e", "#e0602a"],
    strut: "#241418",
    horn: ["#4a3c34", "#7a6a58", "#b4a184", "#e4d6b4"],
    eye: "#ffd23c", pupil: "#1a0a06", out: "#0b0710", claw: "#e8dcc0", mouth: "#2a0806", ember: "#ffb347",
  },
  crimson: {
    label: "Crimson",
    scale: ["#2a080c", "#4a1016", "#741c1e", "#a02a22", "#c9442a", "#e8683a"],
    belly: ["#5a3a1a", "#8a5a24", "#c08a3a", "#e8b65a"],
    seam: "#ffd23c", glow: "#ffb03a",
    wing: ["#1c0c14", "#2e1420", "#48202e", "#6a3040", "#904a58"],
    strut: "#14060c",
    horn: ["#26201e", "#463c38", "#6e625a", "#a89a8c"],
    eye: "#7cf0ff", pupil: "#06141a", out: "#12060a", claw: "#f4ead8", mouth: "#1e0406", ember: "#ffe066",
  },
};

export const BODIES = ["stand", "walk0", "walk2", "sit", "fly0", "fly1"];
// open/blink/happy/x: poses. content…grumpy: his moods (Bolt's feelings.py), with bigger eyes and a mouth to match.
export const EYES = ["open", "blink", "happy", "x", "content", "sad", "sleepy", "curious", "grumpy"];
export const MOUTHS = [0, 1];

// ---------------------------------------------------------------- shapes
const LIGHT = norm(-0.55, -0.8);
function norm(x, y) { const d = Math.hypot(x, y) || 1; return [x / d, y / d]; }

/** An ellipse part: inside(x, y) and how lit a point on it is (0 dark .. 1 bright). */
function ellipse(cx, cy, rx, ry) {
  return {
    inside: (x, y) => ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1,
    lit: (x, y) => {
      const nx = (x - cx) / rx, ny = (y - cy) / ry, r2 = nx * nx + ny * ny;
      return clamp(0.58 + 0.42 * (nx * LIGHT[0] + ny * LIGHT[1]) - 0.3 * r2 * r2);
    },
    under: (x, y) => (y - cy) / ry,                   // -1 top .. 1 bottom: where the fire below lights it
  };
}

function polygon(pts) {
  const inside = (x, y) => {
    let c = false;
    for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
      const [xi, yi] = pts[i], [xj, yj] = pts[j];
      if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) c = !c;
    }
    return c;
  };
  return { inside, lit: () => 0.5, under: () => 0 };
}

/** A thick curve through points, its radius going from r0 to r1. */
function tube(pts, r0, r1) {
  const segs = [];
  let total = 0;
  for (let i = 1; i < pts.length; i++) {
    const l = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
    segs.push([pts[i - 1], pts[i], total, l]);
    total += l;
  }
  const near = (x, y) => {
    let best = [Infinity, 0, 0, 0];
    for (const [[ax, ay], [bx, by], s0, l] of segs) {
      const t = clamp(((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / (l * l || 1));
      const px = ax + (bx - ax) * t, py = ay + (by - ay) * t, d = Math.hypot(x - px, y - py);
      if (d < best[0]) best = [d, (s0 + t * l) / total, x - px, y - py];
    }
    return best;
  };
  return {
    inside: (x, y) => { const [d, u] = near(x, y); return d <= r0 + (r1 - r0) * u; },
    lit: (x, y) => { const [d, u, dx, dy] = near(x, y), r = r0 + (r1 - r0) * u; const [nx, ny] = norm(dx, dy);
      return clamp(0.55 + 0.4 * (nx * LIGHT[0] + ny * LIGHT[1]) * (d / r)); },
    along: (x, y) => near(x, y)[1],
    under: () => 0,
  };
}

// ---------------------------------------------------------------- the dragon, part by part
function parts(pose) {
  const { body } = pose;
  const sit = body === "sit", fly = body === "fly0" || body === "fly1";
  const dy = sit ? 2 : fly ? -1 : 0;                  // sitting lowers him, flying lifts him
  const P = [];
  const add = (name, shape, opts = {}) => P.push({ name, shape, ...opts });

  // tail, with a spiked club at the end
  const tail = fly ? [[6, 17.5 + dy], [3.6, 19.4 + dy], [1.8, 21 + dy], [0.8, 22.2 + dy]]
    : sit ? [[6.5, 19.5], [3.6, 20.6], [1.4, 20.2], [0.4, 18.4]]
      : [[6, 18.2], [3.4, 19.4], [1.4, 18.8], [0.5, 17]];
  add("tail", tube(tail, 1.7, 0.8), { ramp: "scale" });
  const [kx, ky] = tail[tail.length - 1];
  add("club", polygon([[kx, ky - 2.2], [kx + 1.2, ky - 0.6], [kx + 2, ky + 0.1], [kx + 1, ky + 0.8], [kx + 0.4, ky + 2],
    [kx - 0.6, ky + 0.9], [kx - 1.8, ky + 0.4], [kx - 0.9, ky - 0.5]]), { ramp: "horn", flat: 1 });

  // the far wing, behind him: folded at his back, up or down when he flies
  const S = [6.6, 10.6 + dy];
  const wing = body === "fly0" ? [S, [4.2, 4.6 + dy], [0.4, 0.6 + dy], [0.6, 5 + dy], [-2, 6.6 + dy], [1, 9 + dy], [-1.6, 11 + dy], [4, 12.4 + dy]]
    : body === "fly1" ? [S, [3.4, 11.4 + dy], [-2, 13.4 + dy], [0.8, 14.4 + dy], [-0.8, 17 + dy], [2.8, 15.8 + dy], [3.8, 18 + dy], [6.2, 13.8 + dy]]
      : [S, [4.2, 6.6 + dy], [1.2, 4.6 + dy], [1.8, 8 + dy], [0, 9.8 + dy], [2.6, 10.8 + dy], [1.6, 13 + dy], [5.4, 13.2 + dy]];
  add("wing", polygon(wing), { ramp: "wing", struts: [wing[2], wing[4], wing[6]].map((tip) => [S, tip]) });

  // back spikes
  for (const [x, y] of [[5.4, 10.4], [4.6, 12.4], [4.3, 14.6]])
    add("spike", polygon([[x + 0.8, y + dy - 0.8], [x - 1.4, y + dy], [x + 0.8, y + dy + 0.9]]), { ramp: "horn", flat: 1 });

  // body and belly plates
  const bodyE = sit ? ellipse(9, 15.6 + 1, 5.2, 4.5) : ellipse(9, 14.6 + dy, 4.9, 5);
  add("body", bodyE, { ramp: "scale" });
  const bellyE = sit ? ellipse(10.6, 16.4, 2.9, 3.4) : ellipse(10.4, 15.2 + dy, 2.9, 4);
  add("belly", { ...bellyE, inside: (x, y) => bellyE.inside(x, y) && bodyE.inside(x, y) }, { ramp: "belly", plates: true });

  // feet with claws
  const feet = fly ? [[8, 19.6 + dy, 1.2, 0.8], [11, 19.6 + dy, 1.2, 0.8]]
    : sit ? [[11.8, 20.8, 1.8, 0.9], [14.2, 20.6, 1.6, 0.9]]
      : [[7.2, 20.5 - (body === "walk0" ? 1 : 0), 1.8, 1], [11.6, 20.5 - (body === "walk2" ? 1 : 0), 1.8, 1]];
  for (const [x, y, rx, ry] of feet) add("foot", ellipse(x, y, rx, ry), { ramp: "scale", claws: [x + rx - 0.2, y + ry * 0.4] });

  // head, snout, jaw
  const hy = dy + (sit ? 0.4 : 0);
  add("head", ellipse(10, 6.2 + hy, 5, 4.3), { ramp: "scale" });
  add("snout", ellipse(14.4, 7.7 + hy, 2.7, 1.9), { ramp: "scale" });
  if (pose.mouth) add("jaw", ellipse(13.9, 9.6 + hy, 2.3, 1.0), { ramp: "scale" });

  // horns curving back
  add("horn", tube([[7.6, 3 + hy], [5.8, 0.9 + hy], [3.6, 0.3 + hy]], 0.9, 0.35), { ramp: "horn", horn: true });
  add("horn", tube([[10.8, 2.4 + hy], [10.1, 0.1 + hy], [8.7, -1.3 + hy]], 0.9, 0.35), { ramp: "horn", horn: true });
  // a little frill behind the cheek
  add("frill", polygon([[6, 5.4 + hy], [3.6, 4.2 + hy], [4.6, 6.2 + hy], [3.4, 7.6 + hy], [5.8, 7.8 + hy]]), { ramp: "wing" });
  return { P, hy, dy };
}

// ---------------------------------------------------------------- painting
export function draw(p, pose, pal) {
  const R = { scale: pal.scale.map(hex), belly: pal.belly.map(hex), wing: pal.wing.map(hex), horn: pal.horn.map(hex) };
  const { P, hy } = parts(pose);
  // which part is in front at each pixel (the last one listed wins)
  const lab = new Int16Array(W * H).fill(-1);
  for (let y = 0; y < H; y++)
    for (let x = 0; x < W; x++) {
      const gx = x - OX + 0.5, gy = y - OY + 0.5;
      for (let i = P.length - 1; i >= 0; i--) if (P[i].shape.inside(gx, gy)) { lab[y * W + x] = i; break; }
    }
  const part = (x, y) => (x < 0 || y < 0 || x >= W || y >= H ? -1 : lab[y * W + x]);
  const OUT = hex(pal.out);
  for (let y = 0; y < H; y++)
    for (let x = 0; x < W; x++) {
      const i = part(x, y), gx = x - OX, gy = y - OY;
      if (i < 0) {                                     // the outline: just outside him
        if ([part(x - 1, y), part(x + 1, y), part(x, y - 1), part(x, y + 1)].some((k) => k >= 0)) p.dot(gx, gy, OUT);
        continue;
      }
      const pt = P[i], ramp = R[pt.ramp];
      let k = pt.flat ? 0.6 : pt.shape.lit(gx + 0.5, gy + 0.5);
      if (pt.horn) k = 0.25 + 0.75 * pt.shape.along(gx + 0.5, gy + 0.5);
      // a darker edge where this part sits behind the one next to it
      if ([part(x - 1, y), part(x + 1, y), part(x, y - 1), part(x, y + 1)].some((n) => n > i && P[n].name !== "belly" && pt.name !== "jaw")) k -= 0.28;
      let c = at(ramp, clamp(k));
      if (pt.plates) {                                 // belly plates, their seams glowing like lava
        const rowY = gy + 0.5 - (pose.body === "sit" ? 16.4 : 15.2 + (pose.body.startsWith("fly") ? -1 : 0));
        if (((Math.round(rowY) % 3) + 3) % 3 === 1) { c = hex(pal.seam); p.light(gx, gy, hex(pal.glow), 0.55); }
      }
      if (pt.ramp === "wing" && pt.struts)              // the wing's bones
        for (const [[ax, ay], [bx, by]] of pt.struts) {
          const t = clamp(((gx + 0.5 - ax) * (bx - ax) + (gy + 0.5 - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2));
          if (Math.hypot(gx + 0.5 - (ax + (bx - ax) * t), gy + 0.5 - (ay + (by - ay) * t)) < 0.5) c = hex(pal.strut);
        }
      p.dot(gx, gy, c);
      const sh = pt.shape.under(gx + 0.5, gy + 0.5);  // warm light from below on his underside
      if (sh > 0.45 && pt.ramp === "scale") p.light(gx, gy, hex(pal.glow), 0.22 * (sh - 0.45) * 2);
      if (pt.claws) { const [cx, cy] = pt.claws; if (Math.abs(gx + 0.5 - cx) < 0.9 && gy + 0.5 > cy) p.dot(gx, gy, hex(pal.claw)); }
    }
  face(p, pose, pal, hy);
}

function face(p, pose, pal, hy) {
  const y0 = Math.round(5 + hy), OUTC = hex(pal.out), EYE = hex(pal.eye), PUP = hex(pal.pupil), WHITE = hex("#ffffff");
  const e = pose.eyes;
  const big = (ex) => {                              // a row taller: gold, a dragon's slit pupil, a sparkle
    p.dot(ex, y0 - 1, WHITE); p.dot(ex + 1, y0 - 1, EYE);
    p.dot(ex, y0, EYE); p.dot(ex + 1, y0, PUP);
    p.dot(ex, y0 + 1, EYE); p.dot(ex + 1, y0 + 1, PUP);
    p.light(ex, y0 + 1, EYE, 0.25);
  };
  [8, 12].forEach((ex, n) => {
    const innerLeft = n > 0;                         // the second eye's inside is on its left
    if (e === "open" || (e === "curious" && n === 0)) {
      p.dot(ex, y0, EYE); p.dot(ex + 1, y0, WHITE); p.dot(ex, y0 + 1, PUP); p.dot(ex + 1, y0 + 1, EYE);
      p.light(ex, y0 + 1, EYE, 0.25);
    } else if (e === "content" || e === "curious") {
      big(ex);
    } else if (e === "blink") {
      p.dot(ex, y0 + 1, OUTC); p.dot(ex + 1, y0 + 1, OUTC);
    } else if (e === "happy") {
      p.dot(ex, y0 + 1, EYE); p.dot(ex + 1, y0, EYE); p.dot(ex + 2, y0 + 1, EYE);      // ^, glowing so it shows on dark scales
    } else if (e === "sleepy") {                     // half-closed: a heavy lid over the gold
      p.dot(ex, y0, OUTC); p.dot(ex + 1, y0, OUTC);
      p.dot(ex, y0 + 1, EYE); p.dot(ex + 1, y0 + 1, EYE);
    } else if (e === "sad" || e === "grumpy") {      // sad: high at the inside; grumpy: low at the inside
      const highLeft = (e === "sad") === innerLeft;
      p.dot(highLeft ? ex : ex + 1, y0, EYE);
      p.dot(ex, y0 + 1, EYE); p.dot(ex + 1, y0 + 1, EYE);
      p.dot(innerLeft ? ex : ex + 1, y0 + 1, PUP);
    } else {                                         // x: dizzy
      p.dot(ex, y0, OUTC); p.dot(ex + 1, y0 + 1, OUTC); p.dot(ex + 1, y0, OUTC); p.dot(ex, y0 + 1, OUTC);
    }
  });
  const ny = Math.round(7 + hy);
  p.dot(16, ny - 1, OUTC);                           // nostril, with a little smoulder
  p.light(16, ny - 1, hex(pal.glow), 0.6);
  const my = Math.round(9 + hy);
  if (pose.mouth) {                                  // open: dark inside, a glow at the back of the throat, one fang
    for (let x = 12; x <= 16; x++) p.dot(x, my, hex(pal.mouth));
    for (let x = 13; x <= 15; x++) p.dot(x, my + 1, hex(pal.mouth));
    p.dot(13, my, hex(pal.ember)); p.light(13, my, hex(pal.glow), 0.9);
    p.dot(15, my, hex(pal.claw));
  } else if (e === "happy" || e === "content") {     // a smile: the corner turns up (more for happy)
    for (let x = 12; x <= 16; x++) p.dot(x, my - (x === 16 ? 1 : 0), OUTC);
    if (e === "happy") { p.dot(17, my - 2, OUTC); p.dot(12, my - 1, OUTC); }
  } else if (e === "sad") {                          // the corner turns down
    for (let x = 12; x <= 15; x++) p.dot(x, my, OUTC);
    p.dot(16, my + 1, OUTC);
  } else if (e === "grumpy") {                       // flat and tight
    for (let x = 12; x <= 16; x++) p.dot(x, my, OUTC);
  } else if (e === "sleepy" || e === "curious") {    // small
    for (let x = 13; x <= 15; x++) p.dot(x, my, OUTC);
  } else {
    for (let x = 12; x <= 16; x++) p.dot(x, my - (x === 16 ? 1 : 0), OUTC);
  }
}
