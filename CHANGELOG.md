# Changelog

## v0.2.0 — 2026-12-15

- Added level-gated, three-day boss battles with verified-evidence damage, idempotent ledger entries, capability gating, loss retries, and a mercy adjustment after three losses.
- Added placeholder boss portraits and victory badges, encounter/progress/victory cards, a mode-specific quest map, dashboard map payload/SVG, and boss/map CLI commands.
- Bumped game-state schema to v2 with a backup-preserving v1→v2 migration.

- Added a Grok Bot skill contract, normalized observation schemas, configurable game rules, and a local deterministic game engine.
- Added a responsive synthetic-data dashboard preview, Pillow card renderer, placeholder art, a mission card, a public-post opportunity card, and a multi-day offline demo.
- Added timestamped current follower counts, change since the previous observed snapshot, daily descriptive activity totals, and safe links to observed public threads; raw volume does not affect rewards.
- Added tests for scoring, idempotency, read budgets, persistence, dashboard payloads, graphics, and the demo path.
- Added stored morning/evening sync preferences, optional daytime checks, a bounded approved-author watchlist, opt-in public alert preferences, budget reservation, deduplication, and a persistent pending-alert queue.
- Live Grok Bot reads, schedule creation, Page injection, and template installation remain unverified; the Python engine makes no network calls.
