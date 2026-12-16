# X Quest assets

No raster art is loaded by the dashboard. Trophy stickers and the Knight quest shield are original shapes drawn in `engine/share.py` with Pillow. The bundled Bangers and Noto Sans fonts are under the SIL Open Font License; license texts ship beside them in `engine/data/graphics/fonts/`. Generated share cards are PNGs written beside the state file under `output/` and are not sent automatically.

The three README preview images in `docs/images/` are generated with the same local renderer from synthetic sample data. They contain no real account or player data.

The welcome title artwork in `engine/data/graphics/welcome.webp` and its README copy in `docs/images/welcome.webp` were supplied by the project owner. The Day 1 card uses that artwork as visual direction and is rendered locally from synthetic challenge facts; it does not reuse or publish player data unless the player explicitly requests the share draft.
