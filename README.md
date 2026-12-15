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

- Four strategy profiles and three selectable paces, with independent Knight and Pirate themes.
- Deterministic quest assignment, evidence checks, XP, levels, six badge rules, and idempotent award ledgers.
- An auditable read planner with soft and hard app-level budgets, cooldown state, and schema-validated `ingest` for normalized observations. It does not call X or Grok.
- Atomic local state persistence, JSON schema contracts, a responsive dashboard with timestamped follower counts, descriptive daily activity stats and evidence links, opt-in sync/alert preferences with a bounded public author watchlist, and synthetic-data quest/post-alert cards.

The reported Grok Bot proof of concept reproduced one day of public activity and follower counts for one test account using built-in reads. A Page update was acknowledged at the same URL, but its rendered result was not visually verified. Tool availability, scheduling, persistent state, real template installation, Page privacy/rendering, and shared rate-limit behavior remain to be tested in Grok Bot.

## Bosses & Map

Verified XP unlocks a level gate and starts a three-day boss battle. Boss damage comes only from verified, deduplicated evidence, with per-type daily caps; relevant replies require an explicit coaching review, and missing platform capabilities keep a boss unavailable rather than awarding progress. A win unlocks the level and a legendary boss badge; after three losses, the next attempt uses a 20% lower HP total. XP is never removed.

The quest map shows cleared, current, boss-active, and locked level nodes. Use `python -m engine.cli boss status` to inspect the gate or `python -m engine.cli render map --out /workspace/x-quest/output/quest-map.png` to create a local map card. Boss and map illustrations in this release are labeled placeholders. The engine makes no X API calls and never posts or schedules activity.

## Feedback

Players can prepare a bug report, feature request, idea, or art note with `python -m engine.cli feedback --type bug --text "Describe the issue"`. The CLI sanitizes the message, saves a local draft, and returns a copyable message and a prefilled GitHub issue link. A prefilled X DM link appears only after the maintainer adds a numeric recipient ID to `config/community.json`. X Quest never sends a DM or creates an issue; review the text and choose what to share. Optional diagnostics are allowlisted and redact local paths and personal or activity data.

## Notifications & tone

Choose flavor during `start` or later with `settings`: fun, motivational, mixed, or off; set how often a line may appear, which real events can carry one, optional quiet hours, and milestone easter eggs. The default is mixed tone, at most one line per day, all events enabled, no quiet hours, and easter eggs on. Flavor lines come from the validated `config/messages.json` pool, decorate existing quest or milestone output, and never create notifications or replace verified facts. Preview examples with `python -m engine.cli flavor --preview`.

## Product principles

- Let players choose their strategy and pace; make changing pace safe.
- Reward verified actions and conversation outcomes, not raw reply volume.
- Never require manual reply logging or promise follower growth from a tactic.
- Treat measured activity as evidence and relevance as coaching judgment.
- Use public reads only. Never post, like, follow, reply, repost, or DM for a player.
- Keep v0.1 signup-free. Do not collect email or ship personal game state.

## About the maker

X Quest is built by CodeCowboyAI. I build practical AI tools and experiment with ways to automate repetitive work. I started testing X Quest on my own account as part of a challenge to grow from 76 to 1,000 followers on X.

## Support X Quest

If X Quest helps you build a better routine on X, give the [repo](https://github.com/codecowboyai/x-quest) a ⭐. It helps more people discover the project.

Follow [@anozerov on X](https://x.com/anozerov) for updates on my 76-to-1,000 challenge and what I learn along the way.

Stars and follows are voluntary and never affect XP, badges, access, or gameplay.

Source tag: [`v0.4.0`](https://github.com/codecowboyai/x-quest/tree/v0.4.0) is current and supersedes [`v0.3.0`](https://github.com/codecowboyai/x-quest/tree/v0.3.0), [`v0.2.0`](https://github.com/codecowboyai/x-quest/tree/v0.2.0), [`v0.1.1`](https://github.com/codecowboyai/x-quest/tree/v0.1.1), and [`v0.1.0`](https://github.com/codecowboyai/x-quest/tree/v0.1.0). No separate GitHub Release entry or verified Bot template is available yet.

## License

X Quest is open source under the [MIT License](LICENSE). Future third-party fonts and art must retain their own license notices.
