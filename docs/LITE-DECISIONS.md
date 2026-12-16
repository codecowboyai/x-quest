# X Quest Lite scope decisions

Lite is an intentionally small 30-day companion. It keeps a daily action, one personal goal, honest verification, an observable streak, four badges, read budgeting, and simple share moments. The v0.7.0 history remains at the `v0.7.0` Git tag; this branch does not rewrite it.

## Removed from the active Lite branch

| Removed | Why | v0.7.0 reference |
|---|---|---|
| Pirate and Meme modes, extra badge and boss art | One consistent Knight quest interface and a single original trophy-card style are easier to understand. | `config/themes.json`, `config/mode-text.json`, `graphics/assets/` |
| Weekly boss battles, encounter state, boss cards | The challenge needs one direct goal and a clear daily quest loop. | `engine/bosses.py`, `config/bosses.json` |
| Author watchlists and post alerts | These add ongoing monitoring and feed-like notifications outside the daily companion. | `engine/notifications.py`, `config/automation.json` |
| Rich analytics, usage panels, history charts | Lite answers only today's quest, goal distance, and streak status. | `engine/dashboard.py`, `dashboard/app.js`, `dashboard/styles.css` |
| Flavor message pool, feedback intake, social features | These are not needed for the 30-day loop and increase state and setup complexity. | `engine/flavor.py`, `engine/feedback.py`, `config/messages.json`, `config/community.json` |
| General multi-quest scoring, strategy and pace catalog | One effort-based mission is easier to start and verify. | `engine/scoring.py`, `config/strategies.json`, `config/paces.json` |

## Bring back later, only with evidence

- Meme skin
- Weekly boss challenge
- Community leaderboard
- Group raid
- Author alerts
- Rich dashboard
- More badges

The full v0.7.0 source remains recoverable from that tag. Lite migration keeps only the data listed in the product brief; the full old state is preserved locally as `game-state.legacy-v6.json`, not copied to the active file or export.
