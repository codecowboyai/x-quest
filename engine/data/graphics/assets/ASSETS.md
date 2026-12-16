# Borrowed dashboard artwork

The Lite dashboard uses artwork copied from `codecowboyai/x-quest` on the
`main` branch. The source path, source SHA-256, original dimensions, packaged
SHA-256, packaged dimensions, and derivative note for every file are recorded
in `inventory.json`.

The badge illustrations, level icons, and backgrounds are existing project
art. Dashboard copies are WebP derivatives with a combined size below 150 KB;
wheel PNGs remain the source for share-card rendering. No artwork was generated
or redrawn; the original compositions were preserved. Lite-only badge
entries reuse the closest existing badge art; their IDs and source art are
visible in `engine/achievements.py`.
