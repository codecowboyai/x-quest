# Graphics assets

The root [ASSETS.md](../ASSETS.md) inventories every runtime image and labels its current placeholder/final status. The art brief is in [`docs/art-brief.md`](../docs/art-brief.md).

## Fonts

All shipped fonts use the SIL Open Font License 1.1 and include the full license beside the font file:

- Noto Sans — `assets/fonts/NotoSans.ttf`
- Noto Emoji — `assets/fonts/NotoEmoji.ttf`
- Comic Neue — `assets/fonts/ComicNeue-Regular.ttf`
- Bangers — `assets/fonts/Bangers-Regular.ttf`
- Cormorant Garamond — `assets/fonts/CormorantGaramond.ttf`

The manifest selects mode-specific body and title fonts. The renderer does not rely on host-installed or proprietary fonts.

Procedural artwork is original X Quest placeholder art, generated deterministically by `make_placeholders.py`. The former generated badge sheet has been moved to the non-runtime `art-source/` directory.
