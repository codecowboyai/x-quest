# Borrowed dashboard artwork

The dashboard uses artwork copied from `codecowboyai/x-quest` on the
`main` branch. The source path, source SHA-256, original dimensions, packaged
SHA-256, packaged dimensions, and derivative note for every file are recorded
in `inventory.json`.

The badge illustrations, level icons, and backgrounds are existing project
art. Dashboard copies are WebP derivatives with a combined size below 150 KB;
share-card source PNGs are stored separately in `engine/data/graphics/share-cards/`
at their original resolution. See that folder's `inventory.json` for source
branch, commit, dimensions, hashes, and packaging details. No artwork was
generated or redrawn; the original compositions were preserved. Additional
badge entries reuse the closest existing badge art; their IDs and source art
are visible in `engine/achievements.py`.
