# Game rules

The authoritative defaults live in `config/missions.json`, `config/levels.json`, and `config/achievements.json`.

- Verified core quest: 15 XP. Verified optional quest: 10 XP. Completing all core quests for a day: 10 bonus XP once. Routine mission XP is capped at 55 per local day.
- Level thresholds for levels 1–5: 0, 80, 180, 320, and 500 cumulative XP. After level 5, add 200 XP per level.
- A day counts toward a streak only when all core quests are verified complete. The current day stays open. Rate-limited or unavailable days stay pending and may be reconciled. Verified missed days break the displayed streak; unknown/pending days are shown separately and do not get silently converted into misses or zeros.
- Each evidence ID can score one mission per local day. Award event IDs are stable by local day and event; retries, reports, and Page failures do not award twice.
- Activity and outcomes are measurable evidence. Relevance and usefulness remain coaching judgments. Never award points per raw reply, follow, repost, or like.
- Follower counts are timestamped snapshots and long-term trends. Do not infer missing counts or attribute growth to a quest.
