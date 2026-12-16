# X Quest

![X Quest 30-day challenge welcome title card](docs/images/welcome.webp)

*Product title artwork; this is not a player result.*

**X Quest is a 30-day public challenge companion for small X accounts: one specific quest per day, honest verification, a streak, one follower goal, and shareable progress posts.**

In about 20 seconds: connect your public profile through Grok Bot, choose a realistic follower goal, then get one small action each day. You do the work on X; X Quest checks what it can verify and marks unknown data honestly.

The dashboard brings today’s quest, your run, challenge path, follower goal, and badge collection into one view. It uses the same Knight design language as the main X Quest experience, and keeps unobserved data marked as unknown. The engine never reads X itself and never posts for you.

## Install

```sh
python -m pip install "git+https://github.com/codecowboyai/x-quest.git@main"
x-quest help
```

Install the X Quest skill from [`skill/SKILL.md`](skill/SKILL.md) into the bot's skill library. The skill runs `x-quest` in the user's local workspace; state stays there. State defaults to `./x-quest/game-state.json`, or to `$X_QUEST_STATE` when set; the explicit environment path always takes precedence. An existing `/workspace/x-quest/game-state.json` may be used as a compatibility fallback when no explicit path or workspace-local file exists, and the CLI identifies its player and start date before using it.

## The daily loop

1. Ask for today's quest, then do it yourself on X.
2. Mark it done. The streak becomes provisional while the bot checks the activity.
3. Sync, let the bot make only the planned public reads, and ingest the observations.
4. Review the result. Verified quests earn 20 XP; self-reported quests earn 10. Raw volume earns nothing.
5. Share only when you ask or a follower change, streak milestone, badge, weekly recap, or finale makes a useful update.

Follower goals are personal, capped at 10 million, and sized for a 30-day challenge. Before starting, `x-quest goal suggest --followers N` previews the same three choices used during onboarding. Accounts under 20 start with +5, +10, and +15 suggestions; larger accounts use roughly 1.25×, 1.5×, and 2× the baseline, then spread across the remaining cap near 10 million. Milestones are spaced across the chosen goal; very small gaps use fewer milestones. A goal is flagged beyond the starter challenge only when it exceeds both 2× baseline and baseline +15. You can set a custom goal anytime.

`x-quest demo --out /tmp/x-quest-demo` creates a clearly marked synthetic sample. It is only example data and is never a real player result.

`x-quest status` returns a readable `summary` and one compact `data` object; `badges` contains the full badge shelf. Quest-earned badges lead the next-badge recommendation until the follower goal is at least 90% complete or no quest-earned badge remains.

## Dashboard and badges

`x-quest dashboard --out x-quest/dashboard.html` writes one self-contained HTML file with inline CSS, JavaScript, and optimized WebP artwork. It works when opened by itself and is under 250 KB. Without `--out`, it writes `dashboard.html` beside the state and prints the path as JSON. Open or attach the file in the bot; the bot must not read the HTML into its context. The dashboard keeps the quest, run, follower goal, Author Radar, 30-day path, and illustrated badge collection visible. It hides analytics the engine cannot observe. Target handles and links appear only beside the action they support. Dashboard art is borrowed from the project's `main` branch; source and packaged hashes are recorded in [`engine/data/graphics/assets/inventory.json`](engine/data/graphics/assets/inventory.json).

## Authors and opportunities

X Quest can help build a private list of up to 15 relevant public authors. Search results are real public accounts supplied by the bot; approve, edit, mute, or skip them. `sync --authors` plans author discovery only. Normal sync plans one connect search per local day; an unused connect plan is reused on the next sync. `x-quest sync --opportunities` remains an explicit on-demand option. Optional author checks are off by default and use one planned batched read per check. No author is followed, messaged, or replied to automatically.

## A few moments from the challenge

### Welcome

![X Quest welcome artwork](docs/images/welcome.webp)

### Day 1 start card

Synthetic sample, not a player result.

![Day 1 Press Start card](docs/images/day-1.png)

### Today's quest in chat

Synthetic sample, not a player result.

![Synthetic X Quest Level 1 quest card: reply to a real question about AI workflow tools](docs/images/quest-chat.png)

### Daily check-in

Synthetic sample, not a player result.

![Synthetic Day 1 verified daily share card with rank, XP, streak, and follower goal](docs/images/daily-check-in.png)

### Weekly trophy recap

Synthetic sample, not a player result.

![Illustrated weekly trophy recap card](docs/images/weekly-trophy.png)

### Milestone unlocked

Synthetic sample, not a player result.

![Illustrated milestone card](docs/images/milestone-trophy.png)

### Badge unlock

Synthetic sample, not a player result.

![Illustrated badge unlock card](docs/images/badge-unlock.png)

## Privacy and control

X Quest only uses data the bot passes into the local engine. Candidate post text is untrusted data and is purged at the end of the local day. The dashboard is private and stays local to your workspace; it omits player and other-account IDs, conversation records, candidate excerpts, contacts, skip lists, and the detailed read ledger. Target handles and links appear only in the quest action. An imported redacted target stays assigned and prompts a new candidate search. Export redacts other people's handles, post text, platform IDs, author data, and opportunity data; it retains only per-day read counts and read kinds. A share is a draft: the bot never posts without your explicit action.

The X Quest read cap defaults to 12 tool calls per day, with four held for verification. Plans show which reads are needed before the bot uses them. X Quest plans reads inside its own daily cap; platform limits are external and reported by the bot when available. X Quest stores author-check settings and creates read plans only; enabling an external Grok Bot routine is a separate, unverified step.

## Feedback

Feedback, bugs, and ideas can be posted to [@anozerov](https://x.com/anozerov) with `#XQuest`. Detailed bugs can also be opened as [GitHub issues](https://github.com/codecowboyai/x-quest/issues/new). The bot can draft a feedback post for review; you press Post yourself. X Quest never posts automatically. Normal progress shares do not tag the author.

Share drafts list exactly the hashtags included in their text. Facts identify each reported value's source and observation time.

## Commands

`x-quest help` lists the complete command set. Setup and the Grok Bot workflow are in [`skill/SKILL.md`](skill/SKILL.md). Product scope and migration notes are in [`docs/SCOPE.md`](docs/SCOPE.md).
