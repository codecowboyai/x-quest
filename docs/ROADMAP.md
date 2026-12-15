# Roadmap

Core decisions: flexible pace; useful conversations over reply volume; no manual reply logging; conservative default sync budget; public reads only; no automated X write actions.

## Milestone 1: Local demo — implemented foundation

Acceptance criteria:

- Anonymous player state, deterministic scoring, and synthetic observations run locally.
- The demo includes a rate-limited day and successful retry, quest completion, and at least one badge unlock.
- Dashboard payload and Knight/Pirate card previews render from synthetic data.
- Tests cover duplicate evidence, idempotent awards, budget exhaustion, state persistence, and payload/card constraints.

## Milestone 2: Private Grok Bot beta — pending

Acceptance criteria:

- A fresh player completes signup-free onboarding with strategy, pace, topics, optional goal, and a verified public profile lookup.
- Built-in public reads only are normalized into the observation contract; read use and missing coverage are visible.
- State survives restart; one routine is explicitly approved and tested.
- One personal Page is created/reused and an update is visually verified in place, including privacy.
- Shared rate limits, cooldown, plan access, and failure recovery are documented.

## Milestone 3: Public v0.1 — pending

Acceptance criteria:

- Fresh-install instructions are verified from a tagged source release.
- Bot template is published and tested before its URL is linked.
- Synthetic screenshots, known limitations, access requirements, and upgrade/rollback steps are documented.
- No personal game state, credentials, paid connector requirement, hosted backend, or X write operation ships by default.
