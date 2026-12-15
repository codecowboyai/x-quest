# Missions

Mission IDs, text, observable activity types, and minimum counts are defined in `config/missions.json`. Strategy preferences are in `config/strategies.json`; pace slot counts are in `config/paces.json`.

The engine chooses up to three distinct quests for a local date. It varies families and avoids the exact previous day’s mission when alternatives exist. Each mission has a stable ID, clear win condition, effort fit, XP value, and verification status. One evidence item can satisfy only one scored mission.

Examples include answering a real question, joining a useful conversation, following up with a previously encountered contact, sharing one specific idea, and visiting distinct threads. Verification measures observable activity and conversation outcomes; it does not pretend to measure whether a reply was thoughtful or useful.
