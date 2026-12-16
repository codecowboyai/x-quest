# Changelog

## v0.8.0-lite

### Kept and simplified
- One personal 30-day challenge, one daily quest, manual/verified completion, four badges, four milestone XP awards, a personal follower goal, a streak, read planning, privacy-safe sharing, and a self-contained dashboard.
- Knight visual language for quests and the dashboard; original trophy-sticker cards for weekly, milestone, and finale moments.
- Local state backups, schema validation, public-data-only verification, and no engine-side X calls or automatic posts.

### Removed from the Lite branch
- Pirate and meme skins, weekly bosses, author watchlists/alerts, flavor settings, feedback collection, the rich analytics dashboard, broad badge collection, group/social automation, and unused demo assets.
- The full feature set remains available at the preserved [`v0.7.0` tag](https://github.com/codecowboyai/x-quest/tree/v0.7.0).

### Migration
- State schema v6 migrates to v7 with a backup at `game-state.json.bak` and a separate `game-state.legacy-v6.json`. Allowed progress is copied into Lite; removed data remains only in that local legacy file and is never included in Lite exports.
