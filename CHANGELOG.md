# Changelog

## Unreleased

- Restored the main-branch dashboard layout and illustrated badge/level art on Lite, adapted to its one-quest, 30-day state and Author Radar.
- Added the restored achievement catalog, evidence-based locked/earned/progress states, and migration of legacy Lite badge IDs while retaining earned dates.
- Moved dashboard artwork to adjacent WebP files with CSS fallbacks, a 30 KB HTML limit, and write-only-if-changed asset syncing.
- Made badge calculations tolerate missing or null quest and target history, and added null-target demo regressions.


## v0.8.1

- Added a local welcome title card and one-per-challenge Day 1 “Press Start” share card using the supplied X Quest artwork.
- Added privacy-limited author discovery, approval and management, tier-aware suggestions, opt-in batched checks, and planned connect-intent search.
- Added compact dashboard opportunity status and documented the welcome, author, and connect flows.

- Added feedback drafts for bugs, ideas, praise, and questions. Drafts work before onboarding, can include only explicitly consented, allowlisted diagnostics, and never post automatically.
- Added a natural-language routing map and short X Quest help menu to the skill, including read-only and confirmation rules.
- Fixed Lite state export/import privacy and round trips, quest transition guards, minimal sync plans, high-follower goal suggestions, and synthetic demo consistency.
- Improved share tags, observed facts, human-readable dates, follower comparisons, and weekly/milestone card layouts.
- Moved bundled config, schemas, dashboard markup, and fonts into the `engine` package so the wheel installs only the project package.
- Added workspace-local state resolution with environment override and legacy fallback; made onboarding options explicit.
- Removed pre-Lite skill references and routines, stale graphics fixtures/docs, and obsolete contribution guidance.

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
