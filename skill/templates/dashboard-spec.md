# Dashboard payload contract

The local engine emits the versioned payload described by `skill/schema/dashboard-payload.schema.json`. It contains current level/XP, next threshold, streak state, up to three quests with verified states, earned and locked badges, timestamped follower snapshots with gaps, the latest exact follower total and observation time, descriptive daily activity counts with coverage, latest report, read budget, and safe evidence links. Keep raw stats separate from XP and quality judgments; partial counts say “at least N,” and unavailable values say “Unknown.”

The page reads only the payload provided to it; it does not fetch files from the Bot computer. Keep layout assets separate from each sync. The engine measures serialized UTF-8 size, trims older history first, and caps output at 60,000 bytes. Preserve current-day data. Page injection remains a platform adapter to validate in Grok Bot.
