# Install X Quest

Install X Quest from the `main` branch in the bot's workspace:

```sh
python -m pip install "git+https://github.com/codecowboyai/x-quest.git@main"
x-quest help
```

Then install [`skill/SKILL.md`](skill/SKILL.md) in the Grok Bot skill library. State defaults to `./x-quest/game-state.json` relative to the bot's working directory. Set `X_QUEST_STATE` to use another file. An existing `/workspace/x-quest/game-state.json` is used only when its schema is supported; unsupported legacy files are ignored with a one-line notice. Parent folders are created when state is saved.

The bot must run the installed `x-quest` command from the same workspace each time so the local state persists. The engine has no X API client. The bot performs built-in public reads and passes only schema-valid observations to the engine.

For local development:

```sh
git clone --branch main https://github.com/codecowboyai/x-quest.git
cd x-quest
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pytest -q
```

On Windows, activate `.venv\\Scripts\\activate`. `tzdata` is installed on Windows for IANA timezone support. Run `x-quest demo --out /tmp/x-quest-demo` to inspect clearly marked synthetic output; it is never a real player result.
