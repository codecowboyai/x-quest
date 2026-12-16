# Installation and validation

X Quest is an early-development project. The local engine accepts schema-validated normalized observations through `ingest`, and includes deterministic boss battles, a quest map, local feedback drafts, and configurable flavor messages, three visual modes, and additional milestone cards. The `v0.6.1` source tag is available; **Grok Bot installation and runtime handoff are not yet verified** with a clean Bot environment.

## Local synthetic demo

Requirements: Python 3.11 or later. Pillow is installed from the package metadata; no X API key, GitHub connection, or network access is used by the demo.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
python -m engine.cli demo
```

The demo initializes a synthetic player, processes multiple simulated days including a rate-limited day and retry, scores quests, unlocks achievements, emits a dashboard payload, and renders cards under `/workspace/x-quest/output/demo/`. It never accesses a real account.

## Manual tagged-source installation (v0.6.1)

The skill file alone is only instructions; install the versioned engine and assets separately into persistent storage. In a Bot runtime that supports a shell and persistent `/workspace`, use:

```sh
mkdir -p /workspace/x-quest
git clone --branch v0.6.1 --depth 1 https://github.com/codecowboyai/x-quest.git /workspace/x-quest/app
python -m venv /workspace/x-quest/.venv
/workspace/x-quest/.venv/bin/python -m pip install -e /workspace/x-quest/app
mkdir -p /workspace/x-quest/output
/workspace/x-quest/.venv/bin/python -m engine.cli start --state /workspace/x-quest/game-state.json
```

At each supported sync, save the normalized observation JSON and run:

```sh
/workspace/x-quest/.venv/bin/python -m engine.cli ingest /workspace/x-quest/output/observation.json --state /workspace/x-quest/game-state.json
/workspace/x-quest/.venv/bin/python -m engine.cli page --state /workspace/x-quest/game-state.json --out /workspace/x-quest/output/dashboard-page.html
```

`ingest` checks `skill/schema/observation.schema.json`, sanitizes public text, finalizes elapsed local days, scores the observation, and commits state through the CLI. The Bot must pass the rendered Page document to its supported Page update mechanism. This runtime handoff still needs manual validation.

## Grok Bot template

**Pending platform validation.** No template URL is published, so there is no install button. Once a template is published, validate a clean import, first launch, one-time routine execution, Page privacy, rendered in-place Page update, Bot restart persistence, and an upgrade that preserves progress. Some Grok Bot features may require a qualifying plan and usage allowance; use depends on the player’s account and plan.

## GitHub source

This source repository includes `skill/` instructions, Python code, configuration, synthetic fixtures, and graphics support. The `v0.6.1` tag is the intended manual distribution path. Do not assume arbitrary scripts or assets transfer through a Bot template.

Asking a fresh test Bot to “Install X Quest from https://github.com/codecowboyai/x-quest” is **experimental**, not a supported install path. It is acceptable only for a controlled validation run. Confirm that the Bot downloads the intended version, registers the skill, can run the engine, and initializes its own separate state and Page before documenting it as supported. Do not use an unattended remote installer or claim direct GitHub import.

## Platform boundary and smoke test

The intended game uses Grok Bot’s built-in public X reads; players do not supply a paid X API key. Access and usage limits depend on the player’s account and plan. The Python engine consumes normalized observations and produces local outputs; it does not implement a second network client.

Before announcing a Bot release, verify manually in a clean test Bot:

1. Skill/template contents and first launch.
2. Public profile lookup and one normalized daily observation.
3. State persistence after a Bot restart.
4. One approved routine execution and cooldown/rate-limit handling.
5. Page privacy and a visually inspected update to the existing Page.
6. A tagged-version upgrade that preserves state and can be rolled back.

No real account data should be used in the local demo or committed fixtures.
