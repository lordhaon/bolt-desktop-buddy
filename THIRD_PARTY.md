# Thanks and credits

## pixelfx: the pixel effects

Bolt's pixel effects (confetti, the poof, the zap, hearts, the floating Zs, the bouncing !, sparkles, the dizzy spiral and the
halo) come from **[pixelfx](https://github.com/patch-gg/pixelfx)** by **Patch** ([patch.gg](https://patch.gg)) and
**Hugo Duprez**. Thank you!

They were turned into the sprite sheets in [`effects/`](effects/), unchanged except for being cut to size. `effects/effects.json`
records which pixelfx effect each one is:

| In Bolt | pixelfx effect |
| --- | --- |
| `confetti` | `ui/confetti` |
| `poof` | `spawn/poof` |
| `zap` | `lightning/zap-hit` |
| `hearts` | `status/charmed` |
| `sleep` | `status/sleep` |
| `alert` | `ui/exclamation` |
| `sparkle` | `pickups/collect-burst` |
| `dizzy` | `status/confused` |
| `halo` | `holy/halo` |

pixelfx is under the MIT License (full text in [`effects/LICENSE-pixelfx.txt`](effects/LICENSE-pixelfx.txt)):

    Copyright (c) 2026 Patch
    Copyright (c) 2026 Hugo Duprez

Parts of pixelfx adapt Sprite Fusion's open-source pixel art VFX (https://www.spritefusion.com/pixel-art-vfx),
Copyright (c) 2026 Hugo Duprez, MIT License, as pixelfx's NOTICE.md says. Bolt doesn't use the Patch Pixel font, which isn't
covered by pixelfx's MIT license.
