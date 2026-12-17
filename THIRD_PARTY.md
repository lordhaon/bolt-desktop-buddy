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

The **Emberwing** plugin ([`buddies/emberwing`](buddies/emberwing)) is an original dragon. He's drawn with pixelfx's painter
(`src/core`). His powers are pixelfx effects, recoloured and cut to size into `buddies/emberwing/effects/` by
`buddies/emberwing/src/bake.mjs`:

| Emberwing power | pixelfx effect |
| --- | --- |
| `breath` | `fire/fire-breath` |
| `fireball` | `fire/fireball` |
| `ring` | `fire/fire-ring` |
| `tornado` | `fire/fire-tornado` |
| `meteor` | `fire/meteor` |
| `blaze` | `fire/spirit-flame` |
| `pillar` | `fire/flame-pillar` |
| `portal` | `arcane/portal` (in pixelfx's fire palette) |
| `alert`, `hearts`, `sleep`, `confetti`, `dizzy`, `halo` | Bolt's own (above), recoloured to fire: he plays these instead while he's your buddy |

pixelfx is under the MIT License (full text in [`effects/LICENSE-pixelfx.txt`](effects/LICENSE-pixelfx.txt)):

    Copyright (c) 2026 Patch
    Copyright (c) 2026 Hugo Duprez

Parts of pixelfx adapt Sprite Fusion's open-source pixel art VFX (https://www.spritefusion.com/pixel-art-vfx),
Copyright (c) 2026 Hugo Duprez, MIT License, as pixelfx's NOTICE.md says. Bolt doesn't use the Patch Pixel font, which isn't
covered by pixelfx's MIT license.

## mGBA: the phone's Game Boy

The Game Boy on the phone runs **[mGBA](https://mgba.io)** by Vicki Pfau and its contributors, as its libretro core
(`android/app/src/main/jniLibs/<abi>/libmgba_libretro.so`, unchanged builds from the
[libretro buildbot](https://buildbot.libretro.com/nightly/android/latest/)). mGBA is under the
[Mozilla Public License 2.0](https://www.mozilla.org/MPL/2.0/); its source code is at
[github.com/mgba-emu/mgba](https://github.com/mgba-emu/mgba) (libretro port in `src/platform/libretro`). Thank you!

## JNA

The phone calls the mGBA core through **[JNA](https://github.com/java-native-access/jna)** (Java Native Access), used
under the Apache License 2.0.

## Voice ID model

Voice ID (`voice_id.py`) downloads the **WeSpeaker** ResNet34 speaker model (`wespeaker_en_voxceleb_resnet34_LM`), trained
on VoxCeleb by the [WeSpeaker](https://github.com/wenet-e2e/wespeaker) team (Apache-2.0), as converted to ONNX in the
[sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) model releases. It isn't bundled: it's fetched when you first teach
Bolt your voice, and checked against its SHA-256.

## comtypes

Pilot (`pilot.py`) talks to Windows' UI Automation through [comtypes](https://github.com/enthought/comtypes) (MIT).

