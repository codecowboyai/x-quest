# X Quest

![X Quest: 30-Day Challenge title card with Quest, Streak, and Goal awards and the One Quest a Day motto](docs/images/welcome.webp)

*Product title artwork, not a player result.*

X Quest is a 30-day public challenge companion for small X accounts: one specific quest per day, relevant authors to engage with, honest verification, a streak, one follower goal, and shareable progress posts.

**Beta:** built for small X accounts using Grok Bot. Try it and tell us what feels useful, confusing, or broken.

- One quest a day
- Author Radar and connect opportunities
- Verified progress, XP, streaks, badges, and weekly share cards

## See the dashboard

![Synthetic X Quest dashboard showing today's quest, player run and streak, Author Radar, follower goal, verification status, and earned badge collection](docs/images/dashboard.webp)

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

Author Radar suggests a private list of up to 15 public accounts around your confirmed topics, mixing peer, rising, and larger voices. Review by number, approve relevant people, then edit, mute, or skip as needed. Search quality is being evaluated; tell us how many suggestions were worth replying to.

With an assigned quest and budget, X Quest can plan one morning connect search per local day for fresh conversations. Optional approved-author checks are off by default; one planned read can check several accounts. Spam and follow-for-follow targets are rejected where filters apply. X Quest never follows, messages, replies, likes, reposts, or posts for you.

## Choose a goal

Think of the three suggestions as **Steady** (smallest), **Stretch** (middle), and **Ambitious** (largest), or choose a custom target. Tiny accounts get small absolute steps; larger accounts get proportional suggestions. Milestones mark your path. A goal is a challenge target, not a forecast or promise of growth.

## Trust and control

- X Quest never posts, follows, likes, reposts, or DMs. Reply angles are guidance, not copy to paste.
- The engine never reads X; the bot uses planned reads. Missing evidence stays unknown.
- State stays in your workspace. Export removes others' handles, posts, platform IDs, author, and opportunity data.
- Default cap: 12 reads a day, four reserved for verification. Review the plan first.
- Shares and feedback are drafts you send. Progress shares omit author tags; feedback drafts include `@anozerov` and `#XQuest`.

## Install

### Player and Grok Bot

You need Grok Bot skill access, Python 3.11+, and a persistent workspace. Install from `main`, then add [`skill/SKILL.md`](skill/SKILL.md) to the bot's skill library:

```sh
python -m pip install "git+https://github.com/codecowboyai/x-quest.git@main"
x-quest help
```

Then say **Start X Quest**. State lives at `./x-quest/game-state.json` or `$X_QUEST_STATE`; keep using that workspace so it persists.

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

The demo uses synthetic data. See [INSTALL.md](INSTALL.md) and [CONTRIBUTING.md](CONTRIBUTING.md) for details.

## Moments from the challenge

*Synthetic sample, not player results.*

![Synthetic Day 1 start card for @sample, showing a first quest and an 80 to 100 follower goal](docs/images/day-1.png)

*Synthetic sample, not player results.*

![Synthetic chat card for a quest to reply to a real question about an AI workflow tool](docs/images/quest-chat.png)

*Synthetic sample, not player results.*

![Synthetic daily check-in card showing a verified quest, Squire rank, 20 XP, one-day streak, and 80 of 100 followers](docs/images/daily-check-in.png)

*Synthetic sample, not player results.*

![Synthetic weekly trophy card showing one quest, a one-day streak, follower count not checked, and Squire rank](docs/images/weekly-trophy.png)

*Synthetic sample, not player results.*

![Synthetic milestone card showing 85 of 100 followers and Squire rank](docs/images/milestone-trophy.png)

*Synthetic sample, not player results.*

![Synthetic Trailhead badge-unlocked card for a first verified core quest](docs/images/badge-unlock.png)

## Beta feedback

Draft feedback for [@anozerov](https://x.com/anozerov) with `#XQuest`, or prepare a [GitHub issue](https://github.com/codecowboyai/x-quest/issues/new). Review and send it yourself. Tell us about onboarding, author suggestions, connect targets, verification failures, dashboard screenshots, or moments when you did not know what to write. Progress shares do not tag the author.

## FAQ

**Does X Quest post for me?** No. It prepares drafts for you to review.

**Does it guarantee follower growth?** No. It suggests daily actions and tracks observed progress.

**What counts as verified?** A planned read must find the assigned activity after selection: a reply referencing its target, or a new original post matching a confirmed topic. Otherwise it stays pending or unknown. After 48 hours, self-report earns 10 XP; later verification may upgrade it.

**What if verification fails?** Unknown stays unknown; self-report is available after 48 hours.

**How many X reads?** The default is 12 per day, with four reserved. The bot shows the plan first.

**Can I change my goal or authors?** Yes. Update your goal, approve or remove authors, mute, or change optional checks.

**Where is my data stored?** In local workspace state, or at `$X_QUEST_STATE`.

**What happens after Day 30?** You see a finale and can start another challenge.

**Is Grok Bot runtime verified?** Not yet. The engine tests locally; beta feedback is needed on Grok Bot setup and behavior.

## Developer notes

Run `x-quest help` for commands. See [scope](docs/SCOPE.md) and the [asset inventory](engine/data/graphics/assets/inventory.json). Generate/open the dashboard locally; do not read it into the bot context.
