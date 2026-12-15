# Graphics and font assets

## Original project artwork

The Knight and Pirate backgrounds, badge sheet, badge crops, and level placeholders were created for X Quest with generative image tools and small local image-processing scripts. They are project artwork, not third-party game assets. The badge PNG files are cropped from `badges/generated-badge-sheet.png`; `make_placeholders.py` creates the basic level fallback art. See the repository `LICENSE` for the project asset license.

## Fonts

- **Noto Sans variable font** — `assets/fonts/NotoSans.ttf`, Copyright 2022 The Noto Project Authors.
- **Noto Emoji variable font** — `assets/fonts/NotoEmoji.ttf`, Copyright 2013 Google LLC.

Both fonts are distributed under SIL Open Font License 1.1. Their complete notices are included beside the font files as `NotoSans-OFL.txt` and `NotoEmoji-OFL.txt`. See the [Noto Sans source](https://github.com/google/fonts/tree/main/ofl/notosans) and [Noto Emoji source](https://github.com/google/fonts/tree/main/ofl/notoemoji).

The renderer reads the font paths from `assets/manifest.json`; it does not depend on Apple or host-installed fonts.
