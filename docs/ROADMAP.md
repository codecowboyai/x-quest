# Roadmap

The roadmap keeps the core product decisions consistent: players can choose a flexible pace; useful conversations matter more than reply volume; players do not log replies manually; and automatic syncing starts with a conservative read budget.

## Milestone 1: Local demo

**Goal:** Demonstrate the game loop without connecting to an account.

Acceptance criteria:

- Game state is anonymous and stored locally for the demo.
- Scoring is deterministic for a given input.
- Synthetic X observations exercise the scoring and recap flow.
- Card and dashboard previews work with synthetic data.
- Flexible pace and useful-conversation scoring are represented; no manual reply logging is required.

## Milestone 2: Private Grok Bot beta

**Goal:** Validate the Bot workflow in a clean test environment before public distribution.

Acceptance criteria:

- A fresh user can complete onboarding in a clean test Bot.
- Activity uses Grok Bot’s built-in public X reads only, with a conservative default sync budget.
- Game state persists across runs.
- A scheduled routine runs and produces a rendered update.
- The update to the existing Page is visually verified at the same URL.
- Account-plan access and usage limitations are recorded.

## Milestone 3: Public v0.1

**Goal:** Release a usable, clearly documented public version.

Acceptance criteria:

- Installation instructions are verified from a fresh setup.
- A v0.1.0 release is tagged.
- The Grok Bot template link is tested end to end before it is published in the docs.
- Screenshots use synthetic data and are verified against the released experience.
- Known limitations, access requirements, and usage limits are documented.
