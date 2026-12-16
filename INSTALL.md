# Install X Quest Lite

Install from the `lite` branch in the bot's workspace:

```sh
python -m pip install "git+https://github.com/codecowboyai/x-quest.git@lite"
x-quest help
```

Then install [`skill/SKILL.md`](skill/SKILL.md) in the Grok Bot skill library. The bot must run the installed `x-quest` command from the same workspace each time so the local state persists. The engine has no X API client. The bot performs built-in public reads and passes only schema-valid observations to the engine.

For local development:

```sh
git clone --branch lite https://github.com/codecowboyai/x-quest.git
cd x-quest
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
pytest
```

On Windows, activate `.venv\\Scripts\\activate`. `tzdata` is installed on Windows for IANA timezone support. Run `x-quest demo --out /tmp/x-quest-demo` to inspect synthetic output without a real account.
