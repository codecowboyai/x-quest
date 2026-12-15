# Data sources and platform boundary

The intended live source is Grok Bot’s built-in public X reads. The exact tool surface is selected and exercised by the Bot runtime; this repository does not name or implement a Grok API client. The local engine accepts the normalized JSON contract in `skill/schema/observation.schema.json` and never accesses the network.

Keep source links, UTC observation timestamps, player-local day, and coverage state (`verified`, `partial`, or `unavailable`). A missing value is unknown, not zero. Partial counts are phrased as “at least N.” Follower values are timestamped snapshots. Do not infer historical followers or causality.

When supported, surface the latest exact follower total with its observation timestamp and coverage, plus daily observed counts for original posts, replies sent, and replies received. Link to the actual conversation thread where a safe public URL is present. These are descriptive measures, not quality scores or rewards; never rank or award for raw reply volume. If coverage is partial, present each observed count as “at least N”; if unavailable, show “Unknown” rather than zero.

The reported proof of concept reproduced one day of public activity and follower counts for one account. A Page data-slot update was acknowledged at the same URL, but render, privacy, persistence, schedule, fresh-user import, and shared rate-limit behavior still need real platform validation. The 8 soft/12 hard daily read budget is an app policy, not a platform limit.

The `conversation-starter` and `first-breakout` badges require explicit `capabilities.repliedByOthersAvailable: true` and `capabilities.impressionsAvailable: true`, respectively. Set a capability to true only after this Bot runtime returns that signal in a public read and the normalized data is checked. If absent or false, leave the badge unavailable and do not infer the event from engagement counts or timelines.

Never use a paid X plugin, request a paid X API key, connect to GitHub from the Bot, or perform X write actions on a player’s behalf.


Optional notification reads are public-only and opt-in. The normalized observation may include `publicSignals` for verified unanswered public replies and posts by approved watchlist authors. A watchlist alert must match an approved handle, be no more than 48 hours old, include a safe `https://x.com/` or `https://twitter.com/` URL, and carry a concise topic-fit reason and optional reply angle. The notification ledger deduplicates by source post/reply ID. Private DMs are outside this contract. The local `engine.notifications` module consumes these normalized signals; it performs no network reads and sends no X interactions.
