# Contributing

X Quest is in early development. You can help by reporting bugs or proposing quests, strategies, badge art, and dashboard improvements.

When reporting a bug, include the steps to reproduce it and what you expected to happen. Use synthetic examples. Do not include account credentials, private account data, or personal game-state exports.

Quest and strategy proposals should support flexible pace, reward useful conversations over reply volume, and avoid manual reply logging. Dashboard and badge-art proposals should explain the player need they address.

The local demo uses synthetic data only. Set up a virtual environment, install `-e '.[dev]'`, then run `python -m engine.cli demo --out /tmp/x-quest-demo` and `pytest`. Do not use real account exports in tests or fixtures. Please do not treat Grok Bot platform behaviors as verified by local tests.
