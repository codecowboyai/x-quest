# X Quest

![X Quest 30-day challenge welcome title card](docs/images/welcome.webp)

*Product title artwork; this is not a player result.*

**X Quest is a 30-day public challenge companion for small X accounts: one specific quest per day, honest verification, a streak, one follower goal, and shareable progress posts.**

In about 20 seconds: connect your public profile through Grok Bot, choose a realistic follower goal, then get one small action each day. You do the work on X; X Quest checks what it can verify and marks unknown data honestly.

The dashboard brings today’s quest, your run, challenge path, follower goal, and badge collection into one view. It uses the same Knight design language as the main X Quest experience, and keeps unobserved data marked as unknown. The engine never reads X itself and never posts for you.

## Install

```sh
python -m pip install "git+https://github.com/codecowboyai/x-quest.git@lite"
x-quest help
```

Install the X Quest skill from [`skill/SKILL.md`](skill/SKILL.md) into the bot's skill library. The skill runs `x-quest` in the user's local workspace; state stays there. State defaults to `./x-quest/game-state.json`, or to `$X_QUEST_STATE` when set. An existing `/workspace/x-quest/game-state.json` is used as a compatibility fallback when the workspace-local file does not exist.

## The daily loop

1. Ask for today's quest, then do it yourself on X.
2. Mark it done. The streak becomes provisional while the bot checks the activity.
3. Sync, let the bot make only the planned public reads, and ingest the observations.
4. Review the result. Verified quests earn 20 XP; self-reported quests earn 10. Raw volume earns nothing.
5. Share only when you ask or a follower change, streak milestone, badge, weekly recap, or finale makes a useful update.

Follower goals are personal, capped at 10 million, and sized for a 30-day challenge. Suggestions are roughly 1.25×, 1.5×, and 2× the baseline. You can set a custom goal anytime.

`x-quest demo --out /tmp/x-quest-demo` creates a clearly marked synthetic sample. It is only example data and is never a real player result.

## Dashboard and badges

`x-quest dashboard --out x-quest/dashboard.html` writes a compact page and reports its path without printing page or image contents. By default, `dashboard` prints HTML to stdout for shell redirection and puts local files in the current directory. The page is under 30 KB, with adjacent CSS and JavaScript plus optimized WebP artwork in `assets/`. Artwork is copied only when missing or changed; without it, CSS colors and built-in icon fallbacks keep the page usable. It shows the current one-quest state, level and streak, 30-day challenge path, follower goal, Author Radar status, and the restored illustrated badge shelf. Stats Lite cannot verify (such as post views, likes, and reply-back rates) remain unknown rather than being shown as zero. Dashboard artwork is borrowed from the project’s `main` branch and its source and packaged hashes are recorded in [`engine/data/graphics/assets/inventory.json`](engine/data/graphics/assets/inventory.json).

## Authors and opportunities

X Quest can help build a private list of up to 15 relevant public authors. Search results are real public accounts supplied by the bot; approve, edit, mute, or skip them. Optional author checks are off by default and use one planned batched read per check. A once-daily connect search looks for fresh topical introductions. No author is followed, messaged, or replied to automatically.

## A few moments from the challenge

### Today's quest in chat

![Knight-style X Quest daily quest card](docs/images/quest-chat.png)

### Weekly trophy recap

![Illustrated weekly trophy recap card](docs/images/weekly-trophy.png)

### Milestone unlocked

![Illustrated milestone trophy card](docs/images/milestone-trophy.png)

## Privacy and control

X Quest only uses data the bot passes into the local engine. Candidate post text is untrusted data and is purged at the end of the local day. Export redacts other people's handles, post text, platform IDs, and the read ledger. A share is a draft: the bot never posts without your explicit action.

The read cap defaults to 12 tool calls a day, with four held for verification. Plans show which reads are needed before the bot uses them. X Quest stores author-check settings and creates read plans only; enabling an external Grok Bot routine is a separate, unverified step.

## Feedback

Feedback, bugs, and ideas can be posted to [@anozerov](https://x.com/anozerov) with `#XQuest`. Detailed bugs can also be opened as [GitHub issues](https://github.com/codecowboyai/x-quest/issues/new). The bot can draft a feedback post for review; you press Post yourself. X Quest never posts automatically. Normal progress shares do not tag the author.

Share drafts list exactly the hashtags included in their text. Facts identify each reported value's source and observation time.

## Commands

`x-quest help` lists the complete command set. Setup and the Grok Bot workflow are in [`skill/SKILL.md`](skill/SKILL.md). Product scope and migration notes are in [`docs/SCOPE.md`](docs/SCOPE.md).
