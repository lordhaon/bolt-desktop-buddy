# Emberwing 🐉

An original fire dragon buddy for Bolt (2.5.0 or newer), as a plugin. It includes:

- **Emberwing himself.** He's a small, stout dragon with obsidian scales, curved horns, glowing lava seams down his belly and a
  spiked club of a tail. There are two colours: **Obsidian** and **Crimson**.
- **The Dragonfire theme**: ember panels with lava rock and rising sparks, a dragon's-lair app menu ("Search the hoard…") and
  fiery portals. "Match buddy" picks it while he's your buddy, or you can choose it in Customize.
- **Fire powers.** Say *breathe fire*, *fireball*, *fire ring*, *fire tornado*, *meteor*, *power up*, *flame pillar* or
  *fire portal*, or ask "what are your powers?". He shows off now and then by himself, too; turn that off in Menu → Skills →
  Emberwing. While he's your buddy, all of Bolt's effects turn to fire: an ember **!** for reminders, flame hearts, smouldering Zs, fire
  confetti when he levels up, a blaze for alerts, a fire portal for a new look and a ring of fire when you tick something off.

## Install

Zip this `emberwing` folder (the `src` folder can stay out) and add it in **Menu → Skills → Add a plugin**. Then pick
Emberwing in **Customize**. Your phone shows him too, because the PC sends it his poses. Phones only have Bolt's built-in
themes and effects, so there he gets the Mushroom theme (the closest one), and his powers play on the PC.

## How he's drawn: pixelfx

Emberwing isn't hand-pixelled. He's drawn in code with the painter from **[pixelfx](https://github.com/patch-gg/pixelfx)**
(MIT, by Patch and Hugo Duprez), then baked into sprite sheets:

| File | What it is |
| --- | --- |
| `src/dragon.js` | The dragon: his shapes (tail, wing, spikes, body, belly, feet, head, horns, frill), two palettes, and every pose |
| `src/bake.mjs` | Draws each pose into `art/`, and bakes his powers from pixelfx's effects into `effects/` |
| `art/*.png`, `art/art.json` | His poses for each colour: 6 bodies × 9 faces (4 poses, 5 moods) × 2 mouths, 28×28 pixels each |
| `effects/*.png`, `effects/effects.json` | His powers as sprite sheets (Bolt's `ctx.add_effects` plays them) |

`dragon.js` works on a 28×28 frame. It uses pixelfx's painter for the outline, the light from the upper left, the glow of his
seams and nostrils, and its colour ramps for the shading:

```js
const p = painterFor(frame);   // pixelfx: src/core
p.dot(x, y, colour);           // one pixel
p.light(x, y, colour, k);      // add light (his belly seams, his eyes)
```

To change him, edit `dragon.js`: the `PALETTES` (add a colour), the shapes in `draw()`, or the poses (`BODIES`, `EYES`, `MOUTHS`, drawn in `draw()`). Then rebake (Node 18+):

```
git clone https://github.com/patch-gg/pixelfx
cd buddies/emberwing/src
node bake.mjs path/to/pixelfx
```

To change his powers, edit `POWERS` in `bake.mjs`:

- `id` is any pixelfx effect, like `fire/fireball` or `arcane/portal`.
- `options` sets its options, such as `{ palette: PAL.fire }` to recolour it.
- `where` (`feet`, `middle` or `head`) or `cell: [x, y]` sets where it appears on his grid, facing right.
- `flip` turns it round when he faces left.
- `move: [x, y]` makes it travel, in effect pixels a second.

If you add a power, add its words to `POWERS` in `__init__.py` too. Then turn the plugin off and on in Menu → Skills.

## Credits

The dragon and theme are original to this plugin. The painter and the fire effects come from pixelfx, Copyright (c) 2026 Patch
and Copyright (c) 2026 Hugo Duprez, MIT License (`effects/LICENSE-pixelfx.txt`). Effects were recoloured and cut to size.
