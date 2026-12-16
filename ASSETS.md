# X Quest assets

The dashboard embeds existing optimized WebP artwork as data URLs in its single HTML file. Trophy and badge share cards use existing project art, resized locally with Pillow. The bundled Bangers and Noto Sans fonts are under the SIL Open Font License; license texts ship beside them in `engine/data/graphics/fonts/`. Generated share cards are PNGs written beside the state file under `output/` and are not sent automatically.

The five README card preview images in `docs/images/` are generated with the same local renderer from synthetic sample data. They contain no real account or player data.

The welcome title artwork in `engine/data/graphics/welcome.webp` and its README copy in `docs/images/welcome.webp` were supplied by the project owner. The Day 1 share card uses an existing Knight level icon and synthetic challenge facts; live share cards are rendered locally only when the player requests one.
