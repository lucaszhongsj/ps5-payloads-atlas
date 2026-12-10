# AGENTS.md

## Contributing

Suggesting a repository, or reporting an entry that is wrong or outdated: open an issue with the **Add a repository** or **Fix a catalogue entry** template — the owner lands accepted changes by hand and credits the suggester in the commit message. Pull requests touching `sources/manual/` are closed with thanks and redirected to those templates.

Pull requests touching generated files (`payloads.json`, `payloads-cn.json`, `README.md`, `sources/mirror/`, `_site/`, `build/`) are also closed with thanks — CI produces them, so they can never be accepted; fix the source instead (`sources/manual/additional.json`, `sources/manual/manual.toml`, `scripts/catalog.py`).

Improvements to `scripts/`, the CI workflow, rendered pages or documentation are welcome as pull requests and are reviewed and merged like ordinary changes.

Check first the repository is not already listed: https://lucaszhongsj.github.io/ps5-payloads-atlas/payloads.json

## Commits to main

Never commit generated files (`payloads.json`, `payloads-cn.json`, `README.md`, `sources/mirror/`, `_site/`, `build/`) — CI produces them; human commits contain only `sources/` and `scripts/`. Fix generated content at its source (`sources/manual/additional.json`, `sources/manual/manual.toml`, `scripts/catalog.py`).

CI and humans both push main, so a rejected push is normal:

```bash
git fetch origin main
git rebase origin/main
git checkout origin/main -- payloads.json payloads-cn.json README.md sources/mirror/
git push origin main
```

Take CI's version for conflicted generated files; discard local artifact changes freely.

## Local check

```bash
python scripts/atlas.py check
```

One command: unit tests, then `build --offline` (reuses the cached release observations — no network after one networked `build`) and `render`. On a fresh clone, run `python scripts/atlas.py build` once first so the cache exists; after that `check` is hermetic. It must end with `check: all green`.
