# Changelog

## v0.7.1 — 2026-12-15

- Fixed selectable suggested goals across small and large baselines, including evenly spaced milestone ratios below ten followers.
- Fixed daily share rendering without an explicit date; missing follower checks and missed quest days now use accurate neutral copy. Weekly share cards use badge display names, and daily cards retain the current level icon.
- Preserved the authoritative streak count when scheduling a rest day and made refused CLI values exit with a clean one-line error.
- Reduced rendered dashboard Page size by loading release-pinned CSS and JavaScript; added a full-file size regression check.
- Matched earned Meme badge tile surfaces to the theme panel color.

## v0.7.0 — 2026-12-15

- Added deterministic daily and weekly share-post drafts from verified facts, 280-character text fitting, 14-day wording rotation, custom hashtags, privacy-safe history, and mode-aware share cards. Drafts are never sent automatically.
- Shortened first-run setup to handle, verified follower baseline, and selectable personal goals; Knight remains the default and a one-action starter quest is ready immediately.
- Added an on-demand `sync` command, optional single daily sync preference (off by default), dashboard freshness and early signals, and share-copy/download Page controls for injected draft data.
- Added game-state schema v6 migration defaults for share preferences/history and optional daily sync. Updated Bot installation, sync, sharing and onboarding instructions; pinned current release references to `v0.7.0`.

## v0.6.1 — 2026-12-15

- Added theme-specific dashboard panel surfaces and text tokens, with CSS contrast checks for all three modes; earned badge art remains full color while locked art is dimmed.
- Pinned all dashboard image URLs, including level icons, to the current tagged source assets.
- Replaced the single follower-growth assumption with baseline-tiered monthly estimate ranges and balanced milestones whose step ratios stay within 35% of the average.
- Capped goal suggestions at 10,000,000, made refused goal choices exit unsuccessfully, and allowed gallery rendering without a player state by using its built-in sample data.
- Added regressions for boss scaling, goal preservation and recalibration, gallery fallback, theme contrast, pinned art, selectable goals, and release documentation links.

## v0.6.0 — 2026-12-15

- Added a progressive stats layer with a four-metric hero, a follower trend with event markers and range toggle, and collapsed activity, post, reply-back, and best-time details. Values are aggregated in the engine from saved records and snapshots; descriptive volume never awards XP.
- Added a 30-day X built-in read usage log, `usage` report command, account-shared remaining-read explanation, and export exclusion for usage logs and the derived people list.
- Added public-metrics allowlists for profile and post observations, persisted per-post metric snapshots with observedAt, and kept profile snapshots on every sync.
- Added per-player baselines, suggested personal targets, configurable growth assumptions and 3–10 geometric milestones, goal warnings/season support, pace recalibration offers, dynamic map nodes, and log-scaled boss difficulty.
- Added schema v5 migration defaults, goal victory cards, desktop/mobile dashboard review gallery for all themes, usage and goal onboarding documentation, and refreshed release references to `v0.6.0`.

## v0.5.1 — 2026-12-15

- Fixed `rest-day` state loading; added CLI coverage for date defaults, streak preservation, weekly limits, and meme-only Touched Grass.
- Redrew unique knight, pirate, and meme badges, pirate level wheels, and boss seals; removed the pirate placeholder label and meme map scribble.
- Mapped all meme award stickers, raised meme accent contrast, preserved mode styling for missing values, and made long-word truncation whole-word safe.
- Added report-triggered streak, boss-loss, and feedback-thanks cards; added `help` and executable contrast reporting.
- Added asset uniqueness and copy denylist checks, refreshed asset inventory, and bumped art references to `v0.5.1`.

## v0.5.0 — 2026-12-15

- Added three distinct art directions: neon Knight, parchment Pirate, and “Chronically Online” Meme mode with bundled OFL display fonts and mode-specific badge, boss, level, map, and card placeholder art.
- Added `level-up`, `boss-lost`, `streak`, `feedback-thanks`, and `gallery` cards; level icons now appear on quest, report, map, and dashboard views. The gallery builds a contact sheet across all cards and modes.
- Added meme-mode award names and capability-gated verified milestones, plus the CLI `rest-day` command (one planned rest day per rolling seven days, no XP, streak preserved).
- Added palette contrast QA, vector map markers, updated asset inventory and artist prompts, and onboarding previews for all three modes.

## v0.4.0 — 2026-12-15

- Added validated fun, motivational, and mixed flavor-message preferences with deterministic event selection, quiet hours, daily limits, 14-day line rotation, and opt-in easter-egg milestones.
- Added a 159-line mode-aware pool for all 13 supported events, onboarding and settings controls, local preview commands, and flavor decoration in existing CLI, dashboard, quest, report, and boss-card outputs.
- Added game-state schema v4 with migration defaults and message-pool schema validation. Flavor lines decorate existing events only and never create notifications or replace verified data.

## v0.3.0 — 2026-12-15

- Added local feedback drafts for bug reports, feature requests, ideas, and art notes, with validated categories, sanitized text, optional allowlisted diagnostics, URL-encoded DM/issue links, and no automatic sending or XP.
- Added schema v3 and a migration from v2 with bounded feedback history and redacted last CLI error details.
- Added player feedback commands and privacy guidance, plus maintainer triage instructions in `docs/feedback-triage.md`.

## v0.2.0 — 2026-12-15

- Added level-gated, three-day boss battles with verified-evidence damage, idempotent ledger entries, capability gating, loss retries, and a mercy adjustment after three losses.
- Added placeholder boss portraits and victory badges, encounter/progress/victory cards, a mode-specific quest map, dashboard map payload/SVG, and boss/map CLI commands.
- Bumped game-state schema to v2 with a backup-preserving v1→v2 migration.

## v0.1.0 — 2026-12-15

- Added a Grok Bot skill contract, normalized observation schemas, configurable game rules, and a local deterministic game engine.
- Added a responsive synthetic-data dashboard preview, Pillow card renderer, placeholder art, a mission card, a public-post opportunity card, and a multi-day offline demo.
- Added timestamped current follower counts, change since the previous observed snapshot, daily descriptive activity totals, and safe links to observed public threads; raw volume does not affect rewards.
- Added stored morning/evening sync preferences, optional daytime checks, a bounded approved-author watchlist, opt-in public alert preferences, budget reservation, deduplication, and a persistent pending-alert queue.
- Live Grok Bot reads, schedule creation, Page injection, and template installation remain unverified; the Python engine makes no network calls.
