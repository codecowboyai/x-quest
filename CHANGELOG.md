# Changelog

## v0.8.8

- Match AI-related terms and hashtags cleanly when checking original-idea topics.
- Verify player-authored original ideas by the local quest date, even when posted before a late assignment, and explain failed checks.
- Return a clear reason when pending quest observations do not verify.
- Normalize curly apostrophes and accept “Lets connect” invitations.

## v0.8.7

- Add a zero-read `wrapup` command for status-aware end-of-day summaries and optional check-in guidance.
- Format share drafts with readable line breaks, verified quest context, and explicit follower comparison bases.
- Derive streak counts and explanations consistently from daily history, including restarts and pending verification.
- Correct quest-specific read plans, release unused reads after ingest, and improve target-reason clarity.
- Refine weekly card rendering and align dashboard activity copy with the active quest target.

## v0.8.6
- Verify linked post authors using the username returned by X, never the handle in the URL.
- Only a confirmed profile read can set the player ID through ingest; post reads cannot overwrite it.

## v0.8.5

- Recover and verify the player ID from a matching post URL or confirmed profile read; explain when identity is still unknown.
- Exclude onboarding reads from the four-read verification reserve.
- Use packaged badge artwork on daily share cards, choosing an earned badge or Trailhead.


## v0.8.4

- Put the welcome card before onboarding reads, account setup, and the Day 1 quest; count onboarding reads accurately.
- Added labeled, honest goal choices and made bare `x-quest quest` show today's quest.
- Added optional targeted post verification, zero-read fresh posts after author approval, and stable suggestion numbering.
- Kept author-only syncs from spending reads on quest verification; clarified focused topic searches and rejection reporting.
- Fixed dashboard quest reasons and local activity timestamps; refreshed the Day 1 card with Trailhead art and “Challenge Accepted.”
- Completed and schema-checked all observation examples in the skill guide.


## v0.8.3

- Reworked daily share stats into fitted, non-overlapping cards with truthful rank, XP, streak, and follower details.
- Reduced status responses to a compact summary and single data object, with no repeated top-level fields or badge catalog.
- Bundled original higher-resolution share-card art from existing main-branch assets and recorded source/package hashes.
- Prioritized quest-earned badges over follower-goal progress until 90% goal completion or no quest-earned badges remain.
- Corrected connect-search reasons, local-time original-idea conditions, numbered remaining author suggestions, and expired read reservations.
- Added per-quest-type X read mapping examples and updated documentation previews from synthetic renderer output.

## v0.8.2

- Improved first-run ordering, goal suggestions, state-path notices, and welcome output handling.
- Tightened original-idea assignment and verification using X post references and timestamps.
- Added author approval by suggestion number, Radar toggles, topic matching, and clear no-read reasons.
- Added player-friendly help and status cards, complete feedback issue bodies, and daily share cards.
- Clarified dashboard quest targets, author suggestions, badge priority, and local check-time formatting.

## v0.8.1

- Restored the illustrated dashboard layout for the one-quest, 30-day challenge, with the quest, run, goal, Author Radar, map, and badge collection in view.
- Added the restored achievement catalog, evidence-based locked/earned/progress states, and migration of legacy X Quest badge IDs while retaining earned dates.
- Made the dashboard a single self-contained HTML file with inline CSS, JavaScript, and optimized borrowed WebP art; stdout and file output both work without side files.
- Made badge calculations tolerate missing or null quest and target history, and added null-target demo regressions.
- Restored +5/+10/+15 starter goals for tiny accounts, tightened milestone counts, and clarified the beyond-challenge threshold.
- Unified the `remaining` read-budget object across start, sync, status, and dashboard, including `verificationReserveRemaining`.
- Made author discovery sync-only, scheduled normal connect search once per local day, and reused unused connect plans.
- Preserved a clear target-hidden message after import and added private-dashboard regression coverage.
- Enlarged existing level and badge art on share cards, corrected weekly and badge alt text, and refreshed synthetic README previews.

- Hid dashboard analytics the local engine cannot observe and removed platform-limit and free-read claims.
- Limited dashboard data to the quest action and safe summaries; exports now retain only per-day read counts and read kinds.
- Kept all distinct follower-goal suggestions settable at the cap and made short milestone ladders use only the distinct steps available.
- Removed approved authors from pending suggestions and added a seven-day author opportunity cooldown.
- Ranked the next badge by observed progress, rarity, then catalog order; the dashboard and CLI share the same result.
- Added verified badge details and existing borrowed art to badge, milestone, weekly, and Day 1 share cards.
- Preserved a suggested angle across candidate refreshes and added `sync --opportunities` for one optional connect search outside the morning window.
- Preserved daily X Quest read counts and kinds through export/import, with `verificationReserve` and `pendingPlanned` labels.

- Added a local welcome title card and one-per-challenge Day 1 “Press Start” share card using the supplied X Quest artwork.
- Added privacy-limited author discovery, approval and management, tier-aware suggestions, opt-in batched checks, and planned connect-intent search.
- Added compact dashboard opportunity status and documented the welcome, author, and connect flows.

- Added feedback drafts for bugs, ideas, praise, and questions. Drafts work before onboarding, can include only explicitly consented, allowlisted diagnostics, and never post automatically.
- Added a natural-language routing map and short X Quest help menu to the skill, including read-only and confirmation rules.
- Fixed X Quest state export/import privacy and round trips, quest transition guards, minimal sync plans, high-follower goal suggestions, and synthetic demo consistency.
- Improved share tags, observed facts, human-readable dates, follower comparisons, and weekly/milestone card layouts.
- Moved bundled config, schemas, dashboard markup, and fonts into the `engine` package so the wheel installs only the project package.
- Added workspace-local state resolution with environment override and legacy fallback; made onboarding options explicit.
- Removed obsolete skill references and routines, stale graphics fixtures/docs, and obsolete contribution guidance.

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
