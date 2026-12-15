# Installation and validation

X Quest is an early-development project. The local demo and graphics tools run from source. **Grok Bot installation is not yet verified:** there is no published Bot template or tagged source release, and the Bot has not been tested with this skill end to end.

## Local synthetic demo

Requirements: Python 3.11 or later. Pillow is installed from the package metadata; no X API key, GitHub connection, or network access is used by the demo.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
python -m engine.cli demo --out build/demo
```

The demo initializes a synthetic player, processes multiple simulated days including a rate-limited day and retry, scores quests, unlocks achievements, emits a dashboard payload, and renders cards. It never accesses a real account.

## Grok Bot template

**Pending platform validation.** No template URL is published, so there is no install button. Once a template is published, validate a clean import, first launch, one-time routine execution, Page privacy, rendered in-place Page update, Bot restart persistence, and an upgrade that preserves progress. Some Grok Bot features may require a qualifying plan and usage allowance; use depends on the player’s account and plan.

## GitHub source

This source repository includes `skill/` instructions, Python code, configuration, synthetic fixtures, and graphics support. A tagged source release is the intended manual distribution path, but no release exists yet. Do not assume arbitrary scripts or assets transfer through a Bot template.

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
