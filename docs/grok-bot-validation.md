# Grok Bot validation checklist

Local fixtures and unit tests prove only local behavior. The following items require a real Grok Bot session and must not be reported as verified until someone checks them directly.

## Clean import and first run

- Confirm the installed skill contains the expected `SKILL.md` and references.
- Test from a clean Bot with no X Quest state. Verify signup-free onboarding and the public profile lookup wording.
- Confirm no GitHub connection, paid X plugin, API key, or email field is requested.
- Confirm the player can confirm/correct time zone, skip optional goal fields, change pace, and override strategy.
- Confirm onboarding offers morning/evening sync times, optional daytime checks, public-reply reminders, author-post alerts, and quiet hours.
- Verify the author shortlist contains only real topic-matching public accounts/posts, is reviewed by the player, and is capped at 15.
- Confirm a Page/routine is not duplicated when the player resumes.

## Public reads, budget, and state

- Verify which built-in public reads are actually available; do not rely on guessed tool names.
- Confirm profile snapshot, exact local-day activity, post type distinctions, thread links, and missing/partial coverage are normalized correctly.
- Confirm the 8 soft/12 hard app budget counts failed attempts and survives a retry/restart. These are app defaults, not platform limits.
- Confirm each daytime check preserves reads for both full syncs, uses no more than one batched read for the author list, and defers if batching is unavailable.
- Confirm alert cards contain the exact public post, author, timestamp, fit reason, optional reply angle, and the clickable original link in the Bot message.
- Exercise shared rate limiting below the player’s observed allowance. Verify cooldown behavior and that unavailable dates remain pending.
- Restart the Bot and verify XP, ledger IDs, contacts, cooldown, approved watchlist, notification preferences, alert deduplication, support-message shown state, and dashboard Page ID persist.

## Routines and Page

- Verify schedule creation is preceded by explicit approval; test local time-zone and DST boundaries.
- Test morning full sync, optional one/two daytime checks, and evening full sync at player-local times, including quiet hours and DST boundaries.
- Check Page privacy before any player data is written. Confirm the data-slot limit with a real platform observation; the reported POC limit was 64 KB, while this app caps serialized dashboard data at 60,000 bytes.
- Visually inspect the same Page URL after an in-place update on desktop and mobile widths.
- Force Page update failure and verify committed game state is not scored again on retry.

## Release and upgrade

- Import the actual published template in a clean Bot and verify the version and files.
- Upgrade from a tagged source release; confirm state backup, migration, progress preservation, rollback, and no blind remote installer.
- Verify one-time routine messages and the post-first-quest support prompt do not repeat after retries or later achievements.
- Confirm X Quest never performs post, reply, like, follow, repost, or DM actions.
