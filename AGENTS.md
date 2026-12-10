# AGENTS.md

## Contributing

Suggesting a repository, or reporting an entry that is wrong or outdated: open an issue with the **Add a repository** or **Fix a catalogue entry** template — the owner lands accepted changes by hand and credits the suggester in the commit message. Pull requests touching `sources/manual/` are closed with thanks and redirected to those templates.

Pull requests touching generated files (`payloads.json`, `payloads-cn.json`, `README.md`, `sources/mirror/`, `_site/`, `build/`) are also closed with thanks — CI produces them, so they can never be accepted; fix the source instead (`sources/manual/additional.json`, `sources/manual/manual.toml`, `scripts/catalog.py`).

Improvements to `scripts/`, the CI workflow, rendered pages or documentation are welcome as pull requests.

Check first the repository is not already listed: https://lucaszhongsj.github.io/ps5-payloads-atlas/payloads.json

## Landing changes into main

Never commit generated files (`payloads.json`, `payloads-cn.json`, `README.md`, `sources/mirror/`, `_site/`, `build/`): human commits contain only `sources/` and `scripts/`, and CI rebuilds the generated snapshot on every push of those directories to main. Fix generated content at its source (`sources/manual/additional.json`, `sources/manual/manual.toml`, `scripts/catalog.py`).

When a rebase stops on a conflict in generated files, take CI's version:

```bash
git checkout origin/main -- payloads.json payloads-cn.json README.md sources/mirror/
git add payloads.json payloads-cn.json README.md sources/mirror/
```

Local changes to generated files can be thrown away freely — CI regenerates them; never stash them.

## Local check

Before opening an improvement pull request, run this once:

```bash
python scripts/atlas.py check
```

It must end with `check: all green`.
