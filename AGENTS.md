# AGENTS.md

## Contributing

Suggesting a repository, or reporting an entry that is wrong or outdated: open an issue with the **Add a repository** or **Fix a catalogue entry** template — the owner lands accepted changes by hand and credits the suggester in the commit message.

First, check that the repository is not already listed: https://lucaszhongsj.github.io/ps5-payloads-atlas/payloads.json

Pull requests touching `sources/manual/` are closed with thanks and redirected: catalogue content goes through the issue templates above. Pull requests editing generated files directly (`payloads.json`, `payloads-cn.json`, `README.md`, `_site/`, `build/`, and the mirrored snapshots in `sources/mirror/` — collect rewrites those from upstream) are also closed. Changes to `scripts/`, the CI workflow or tests are welcome as pull requests.

## Landing changes into main

Never edit generated files (`payloads.json`, `payloads-cn.json`, `README.md`, `sources/mirror/*.json`, `_site/`, `build/`) — and therefore never commit them: the catalogue workflow rebuilds them on every push of `sources/manual/` or `scripts/` to main, so hand-made changes are overwritten and fight the next automated one. Catalogue entries live in `sources/manual/` and are suggested through the issue templates above.

CI and humans both write main, so a rejected push is normal. Run the fixed loop instead of improvising — the only correct resolution for generated-file conflicts is to take CI's version. Discard local changes to the generated files freely — CI owns them and regenerates them.

## Local check

Before opening an improvement pull request, run this on the branch:

```bash
python scripts/atlas.py check
```

One command: the unit tests, then a build of the catalogue — networked on a fresh clone, where it seeds the release cache for later reuse — then a cached rebuild, then the README render. Success is the line `check: all green`; a failing stage exits non-zero and names itself.
