# AGENTS.md

## Contributing

**Pull requests are closed with thanks — every change goes through an issue first.** The owner reviews, lands accepted changes by hand, and credits the suggester in the commit message.

- A repository missing from the catalogue → **Add a repository** template
- An entry that is wrong or outdated → **Fix a catalogue entry** template
- Tooling, CI workflow, rendered pages, documentation → **Improve the project** template
- Anything else → **Question or something else** template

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
python scripts/atlas.py collect && python scripts/atlas.py build && python scripts/atlas.py render
```

`build` must end with `Wrote payloads.json` and no `error:` lines.
