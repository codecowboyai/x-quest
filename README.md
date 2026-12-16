# X Quest

![X Quest: 30-Day Challenge title card with Quest, Streak, and Goal awards and the One Quest a Day motto](docs/images/welcome.webp)

*Product title artwork, not a player result.*

X Quest is a 30-day challenge companion for small X accounts, with one daily quest, relevant authors, honest verification, a follower goal, streaks, badges, and shareable progress.

**Beta:** for small X accounts using Grok Bot. Tell us what feels useful, confusing, or broken.

- One quest a day
- Author Radar and connect opportunities
- Verified progress, XP, streaks, badges, and weekly share cards

## See the dashboard

![Synthetic Day 7 dashboard: @peerbuilder quest and angle, Knight level, XP and streak, three authors, 93/120 followers, verification, badge progress, and 30-day path](docs/images/dashboard.webp)

*Synthetic dashboard sample, not a player result. The full dashboard is generated locally by X Quest.*

## How it works

1. Say **Start X Quest**.
2. Confirm topics and choose a follower goal.
3. Review relevant author suggestions, or skip discovery.
4. Get today's target, why it fits, a done condition, and a suggested angle.
5. Do the action yourself on X; reply angles guide your own words and are never ready-to-paste text.
6. Say **done**, then **sync** to check what can be verified.
7. Earn progress, XP, and badges for real milestones; share when useful.

Say `quest`, `done`, `sync`, `status`, `dashboard`, `authors`, `share`, or `feedback`. Saved-state and draft commands use no X reads; live sync, search, and checks are planned reads.

## Author Radar and connect

Author Radar suggests a private list of up to 15 public accounts around your confirmed topics, mixing peer, rising, and larger voices. Review by number, approve relevant people, or edit, mute, and skip. Search quality is being evaluated; tell us how many suggestions were worth replying to.

With a quest and budget, it plans one local-morning search for fresh conversations. Optional checks of approved authors are off by default; one read can check several. Spam and follow-for-follow targets are rejected where filters apply. X Quest never acts on your behalf.

## Choose a goal

Choose **Steady**, **Stretch**, **Ambitious**, or a custom target. Suggestions scale with account size; milestones mark the path. A goal is not a forecast or promise of growth.

## Trust and control

- X Quest never posts, follows, likes, reposts, or DMs. Reply angles are guidance, not copy to paste.
- The engine never reads X; the bot uses planned reads. Missing evidence stays unknown.
- State stays in your workspace. Exports remove other people’s handles, posts, IDs, and opportunity data.
- Default cap: 12 reads a day, four reserved for verification. Review plans first.
- Shares and feedback are drafts you send. Progress shares omit author tags; feedback drafts include `@anozerov` and `#XQuest`.

## Install

### Player and Grok Bot

Install from `main` with Python 3.11+, then add [`skill/SKILL.md`](skill/SKILL.md) to Grok Bot’s skill library:

```sh
python -m pip install "git+https://github.com/codecowboyai/x-quest.git@main"
x-quest help
```

Then say **Start X Quest**. State lives in the persistent workspace at `./x-quest/game-state.json` or `$X_QUEST_STATE`.

### Developers

```sh
git clone --branch main https://github.com/codecowboyai/x-quest.git
cd x-quest
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pytest -q
x-quest demo --out /tmp/x-quest-demo
```

The demo uses synthetic data. See [INSTALL.md](INSTALL.md) and [CONTRIBUTING.md](CONTRIBUTING.md).

## Moments from the challenge

All cards below are synthetic samples, not player results.

![Synthetic Day 1 card: @sample quest, 80 to 100 follower goal](docs/images/day-1.png)

![Synthetic quest card: reply to an AI workflow question](docs/images/quest-chat.png)

![Synthetic daily card: self-reported Knight, 10 XP, seven-day streak, 82 of 120 followers, Steady Hand badge](docs/images/daily-check-in.png)

![Synthetic weekly card: one quest, one-day streak, followers unchecked, Squire rank](docs/images/weekly-trophy.png)

![Synthetic milestone card: 85 of 100 followers, Squire rank](docs/images/milestone-trophy.png)

![Synthetic Trailhead badge card: first verified core quest](docs/images/badge-unlock.png)

## Beta feedback

Draft feedback for [@anozerov](https://x.com/anozerov) with `#XQuest`, or prepare a [GitHub issue](https://github.com/codecowboyai/x-quest/issues/new); review and send it yourself. Tell us about onboarding, suggestions, targets, verification, dashboard clarity, or writing prompts. Progress shares do not tag the author.

## FAQ

**Does X Quest post for me?** No. Drafts are for your review.

**Does it guarantee follower growth?** No. A goal is a challenge target, not a promise.

**What counts as verified?** Planned reads check replies to their target or new original posts matching a confirmed topic. Missing evidence stays pending or unknown. Self-report after 48 hours earns 10 XP; later verification may upgrade it.

**What if verification fails?** Unknown stays unknown; self-report opens after 48 hours.

**How many X reads?** Default: 12 per day, four reserved for verification; the bot shows its plan first.

**Can I change my goal or authors?** Yes. Update the goal, edit or mute authors, and change optional checks.

**Where is my data stored?** In local workspace state or `$X_QUEST_STATE`.

**What happens after Day 30?** See a finale and optionally start another challenge.

**Is Grok Bot runtime verified?** Not yet. The engine tests locally; beta feedback is needed on runtime.

## Developer notes

Run `x-quest help`; see [scope](docs/SCOPE.md) and the [asset inventory](engine/data/graphics/assets/inventory.json). The dashboard is for the player to open locally.
