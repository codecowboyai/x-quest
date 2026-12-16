# X Quest

X Quest combines a growth engine with a daily RPG: it recommends a useful next action for your goals on X, then turns that action into a short quest with a clear win condition and a reason to return. The intended Grok Bot experience uses built-in public X reads to verify supported activity, while the local Python engine scores synthetic or normalized observations without making network calls.

> **Status:** Early development. The local demo, rules engine, dashboard preview, and card renderer are implemented; Grok Bot tool access, scheduling, Page updates, and template installation still require platform validation.

## Install and quick start

See [INSTALL.md](INSTALL.md) for local setup and the Grok Bot validation boundary. From a checkout with Python 3.11 or later:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
python -m engine.cli demo
```

The demo uses synthetic data and no network. It writes sample state, dashboard payloads, and card previews under `/workspace/x-quest/output/demo/` by default; use `--out` to choose another directory for local development.

## What works locally

- Four strategy profiles and three selectable paces, with three distinct visual modes: Knight, Pirate, and Chronically Online.
- Deterministic quest assignment, evidence checks, XP, levels, six badge rules, and idempotent award ledgers.
- An auditable read planner with soft and hard app-level budgets, cooldown state, and schema-validated `ingest` for normalized observations. It does not call X or Grok.
- Atomic local state persistence, JSON schema contracts, a responsive dashboard with timestamped follower counts, descriptive daily activity stats and evidence links, opt-in sync/alert preferences with a bounded public author watchlist, and synthetic-data quest/post-alert cards.

The reported Grok Bot proof of concept reproduced one day of public activity and follower counts for one test account using built-in reads. A Page update was acknowledged at the same URL, but its rendered result was not visually verified. Tool availability, scheduling, persistent state, real template installation, Page privacy/rendering, and shared rate-limit behavior remain to be tested in Grok Bot.

## Bosses & Map

Verified XP unlocks a level gate and starts a three-day boss battle. Boss damage comes only from verified, deduplicated evidence, with per-type daily caps; relevant replies require an explicit coaching review, and missing platform capabilities keep a boss unavailable rather than awarding progress. A win unlocks the level and a legendary boss badge; after three losses, the next attempt uses a 20% lower HP total. XP is never removed.

The quest map shows cleared, current, boss-active, and locked level nodes. Use `python -m engine.cli boss status` to inspect the gate or `python -m engine.cli render map --out /workspace/x-quest/output/quest-map.png` to create a local map card. Boss and map illustrations are original deterministic placeholders; see [ASSETS.md](ASSETS.md) and [docs/art-brief.md](docs/art-brief.md). The engine makes no X API calls and never posts or schedules activity.

## Game modes & cards

`start` creates three onboarding sample quest cards under `/workspace/x-quest/output/onboarding/`; show them before asking which look the player wants. Save their choice with `settings --theme knight|pirate|meme`. Knight is an epic neon RPG, Pirate is a hand-drawn parchment map, and Meme is **Chronically Online**, a deliberately doodly comic style. Layout remains manifest-driven, artwork is deterministic and replaceable, and all fonts are OFL licensed.

| Existing badge ID | Chronically Online name | Existing verified trigger retained |
|---|---|---|
| `trailhead` | First Post Energy | First verified core quest |
| `conversation-starter` | Touching the Timeline | Observed original post receives another account’s reply; requires the existing reply capability |
| `back-for-more` | Still Here Somehow | Core quests across three eligible days |
| `bridge-builder` | Mutuals (Unforced) | Verified later follow-up with a prior contact |
| `first-breakout` | Went Mildly Viral | Existing configured impressions milestone; unavailable without impressions |
| `steady-hand` | Consistently Online | Core quests on four verified days in one local week |

Meme-mode extra awards include **Touched Grass** (one planned rest day while preserving an existing streak), **Main Character (Briefly)** (a verified reply above 1,000 impressions), **They Replied?!** (verified reply-back from an account at the configured 10K+ threshold), **Certified Yapper (Respectfully)** (ten distinct verified reply-backs), and **Ghost Busted** (an original post after seven fully verified quiet days). **Mom Liked It** remains unavailable until like-count data is supported and verified. We do not include Ratio Survivor. Capability-gated awards stay locked when evidence is unavailable. `rest-day` awards no XP, preserves the current streak, and is limited to one in any rolling seven-day period.

| Card | Command |
|---|---|
| Quest, report, post alert, share | `render quest`, `render report`, `render post`, `render share` |
| Boss encounter, progress, victory, escaped | `render boss-encounter`, `render boss-progress`, `render boss-victory`, `render boss-lost` |
| Level up, streak, feedback thanks, follower goal victory | `render level-up`, `render streak`, `render feedback-thanks`, `render goal-victory` |
| Map, full gallery | `render map`, `render gallery` |

Reports also create milestone cards for 3, 7, 14, 30, 50, and 100-day streaks, record a boss-loss card on its recorded date, and show a generic feedback thank-you card only on the date a draft is created.

Cards are local drafts and are never posted. `report` attaches a level-up card only on a day with a verified level unlock. `render gallery` writes `/workspace/x-quest/output/gallery/contact-sheet.png` and a `dashboard-gallery.html` with full/empty desktop and mobile examples in all three modes. See [the art brief](docs/art-brief.md) for production prompts and [ASSETS.md](ASSETS.md) for placeholder/final status.

## Dashboard stats and X read usage

The dashboard leads with followers versus the player’s active goal, a seven-day gain, an estimated goal date when at least three snapshots show positive pace, reply-back rate, and the current/best streak. The follower chart marks activity, planned rest days, and boss wins; its range switches between 30 days and the full available history. Activity counts, post views/likes, the top three posts, reply-back accounts, and best-time guidance stay in the collapsed **More stats** section. Missing data appears as “—”. Post metrics are descriptive; they never award XP. X returns lifetime-to-date impression counts, so the dashboard labels them “views so far.”

The engine aggregates only saved daily records and follower snapshots. Each sync should save the returned public metrics and a new follower snapshot through `ingest`. To log each built-in X read, run `python -m engine.cli usage --record --endpoint get_users_by_username --items-returned 1`; omit either remaining-count flag when the read response does not report it. Add `--rate-limited` for a 429. `python -m engine.cli usage` prints the same usage summary. The account-wide 1,000/day limit is shared with other bots; X Quest reports only the latest remaining count it observed. Usage history expires after 30 days and is excluded from portable exports. The listed cost is always `$0 (free built-in reads)`.

## Choosing your goal

Onboarding asks for the public handle, then uses Grok Bot’s free built-in public profile read to verify it and read `public_metrics.followers_count`. Pass the observed count and public user ID to `start --handle @name --baseline-followers N --player-id ID`. The CLI records a dated baseline snapshot. If the read fails, ask the player for their current follower count and pass `--baseline-source manual`; never guess. Goal suggestions use roughly 3×, 10×, 50×, and 500× the baseline, capped at the selectable 10,000,000 limit. Each estimate is shown as a range using tiered assumed growth rates: 20–35% monthly below 1K, 12–20% from 1K to 10K, and 5–10% above 10K. These are planning assumptions, not forecasts; real 14-day pace replaces them when enough snapshots exist.

Use `goal show`, `goal set TARGET`, and `goal season1`. Targets must exceed the baseline and stay at or below 10,000,000. Estimates over 12 months warn; over 36 months offer a shorter first season. Confirm a long target with `--accept-long-goal`. A target change backs up state, keeps completed bosses and badges, and freezes milestones already reached. Seasons start from the latest follower snapshot and retain the final goal. These choices never change effort-based missions or award XP for follower/reply volume.

## Sharing your progress

`share daily` and `share weekly` build a truthful post draft and a matching card from verified snapshots and records. Daily text can include follower change and total, streak, level, verified missions, XP, and a badge or boss milestone; weekly text can include start/end followers, best verified day, streak, level, boss progress, and earned badges. Missing facts are omitted. Losing followers stays visible. X-weighted text stays within 280 characters, and wording rotates deterministically without repeating for 14 days. Set up to two tags with `settings --share-hashtag '#BuildInPublic'` (repeat the option for a second tag).

```sh
python -m engine.cli share daily --state /workspace/x-quest/game-state.json
python -m engine.cli share weekly --state /workspace/x-quest/game-state.json
```

Both commands output JSON with copyable text, alt text, verified facts and a local PNG path. The bot may offer an X plugin draft only through its explicit unsent-draft flow (`media_upload` and `create_posts`) after the player chooses it; the player must press **Post**. The connected plugin may use API credits. Otherwise show the text and attach the card for Copy text / Download image, or let the player skip. Nothing is posted automatically, and a discarded draft is never retried.

`sync` asks the bot adapter to perform supported free built-in reads; the local engine itself makes no network calls. The player can request it anytime, and the bot should offer it after “I posted” or “done.” One optional daily sync can be enabled with `settings --daily-sync --daily-sync-at HH:MM`; it is off by default and requires the player’s choice. The Page shows relative freshness and today’s early signals when available.

## Feedback

Players can prepare a bug report, feature request, idea, or art note with `python -m engine.cli feedback --type bug --text "Describe the issue"`. The CLI sanitizes the message, saves a local draft, and returns a copyable message and a prefilled GitHub issue link. A prefilled X DM link appears only after the maintainer adds a numeric recipient ID to `config/community.json`. X Quest never sends a DM or creates an issue; review the text and choose what to share. Optional diagnostics are allowlisted and redact local paths and personal or activity data.

## Notifications & tone

Choose flavor during `start` or later with `settings`: fun, motivational, mixed, or off; set how often a line may appear, which real events can carry one, optional quiet hours, and milestone easter eggs. The default is mixed tone, at most one line per day, all events enabled, no quiet hours, and easter eggs on. Flavor lines come from the validated `config/messages.json` pool, decorate existing quest or milestone output, and never create notifications or replace verified facts. Preview examples with `python -m engine.cli flavor --preview`.

## Product principles

- Let players choose their strategy and pace; make changing pace safe.
- Reward verified actions and conversation outcomes, not raw reply volume.
- Never require manual reply logging or promise follower growth from a tactic.
- Treat measured activity as evidence and relevance as coaching judgment.
- Use built-in public reads. Never send anything automatically. An optional X post can only be prepared as a draft the player reviews and submits.
- Keep v0.1 signup-free. Do not collect email or ship personal game state.

## About the maker

X Quest is built by CodeCowboyAI. I build practical AI tools and experiment with ways to automate repetitive work. I started testing X Quest on my own account as part of a challenge to grow from 76 to 1,000 followers on X.

## Support X Quest

If X Quest helps you build a better routine on X, give the [repo](https://github.com/codecowboyai/x-quest) a ⭐. It helps more people discover the project.

Follow [@anozerov on X](https://x.com/anozerov) for updates on my 76-to-1,000 challenge and what I learn along the way.

Stars and follows are voluntary and never affect XP, badges, access, or gameplay.

Current source tag: [`v0.7.0`](https://github.com/codecowboyai/x-quest/tree/v0.7.0). No separate GitHub Release entry or verified Bot template is available yet.

## License

X Quest is open source under the [MIT License](LICENSE). Future third-party fonts and art must retain their own license notices.
