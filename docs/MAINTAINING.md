# Maintaining PS5 Payloads Atlas

Maintainer documentation for the catalogue behind
[the website](https://lucaszhongsj.github.io/ps5-payloads-atlas/). Readers start at
the [README](../README.md).

## Sources

Repository lists are mirrored from
[ps5-payloads-mirror](https://github.com/itsPLK/ps5-payloads-mirror),
[ps5upload](https://github.com/phantomptr/ps5upload) and
[PLDMGR_JSON](https://github.com/RDX-Sci01/PLDMGR_JSON); the rest is curated in
`sources/manual/`.

`sources/` is the only writable surface. `manual/` holds everything a human edits;
`mirror/` belongs to the collector.

| File | Meaning | Written by |
| --- | --- | --- |
| `sources/manual/additional.json` | repos nobody else lists | owner |
| `sources/manual/manual.toml` | corrections to a listed repo | owner |
| `sources/mirror/mirror.toml` | which repository each mirror copies | owner |
| `sources/mirror/*.json` | snapshots of upstream lists | `collect` |

Layers merge in a fixed order: additional, then manual, then mirrors alphabetically.
Curated answers land before mirrored copies. Every file under `sources/` is kept in
dictionary order (case-insensitive); the build refuses an unsorted file.

- **Add a repo.** One url line in `additional.json`. A JSON there holds url strings
  only; any judgement belongs in the TOML beside it.
- **Correct a repo.** Add a table keyed by the repo url to `manual.toml`.
  `asset_pattern = '^that-one\.elf$'` picks the asset (`re.search`, case-insensitive).
  `skip = true` removes it from every source, with the reason in a comment above the
  table. `track_prerelease = true` lets a newer pre-release win, for a repo whose
  meaningful releases are pre-releases. `category` overrides the derived category
  with one of `System & Jailbreak`, `Loaders`, `Games`, `Files & Saves`,
  `Networking & Servers`, `Monitoring & Debugging` or `Utilities & Tools`. An empty
  table is rejected, and a correction nothing else lists is warned about and skipped.
- **Mirror another list.** Add a table keyed by their repository to `mirror.toml`,
  with `url` pointing at its list, then run `collect`. The snapshot lands as
  `<repo>.json`, named after the key's repo segment in lowercase. `collect` never
  deletes and refuses to shrink a mirror by more than 30% in one run; `--force`
  accepts that on purpose.

## Data model

- **Install names.** `filename` is the client's install key: lowercase and globally
  unique. When two entries ship the same name, the loser installs under its `id`.
- **Entry identity.** `source`, the upstream repository, is the identity: each
  repository is one entry, so forks are listed separately.
- **Checksums.** Copied from the upstream release: the API digest when present, or
  the release's own `SHA256SUMS` / `.sha256` file. Never computed here; an entry
  with neither has no checksum.
- **Disappearing entries?** A failed fetch keeps the last good record. A repo that
  never resolved waits outside the catalogue and returns by itself once it resolves.
- **Prereleases.** The newest stable release wins; releases marked pre-release are
  skipped unless a repo opts in with `track_prerelease = true` in `manual.toml`.
  Drafts never ship.
- **Icons.** A repository's bundled icon file (`assets/icon0.png` and similar)
  is preferred, falling back to the GitHub owner avatar; non-GitHub sources can
  use a matching GitHub author login. Images are converted into compact data
  URIs in `icons.json`, keyed by content hash so identical images share one entry.

## Pipeline

| Command | Does |
| --- | --- |
| `python scripts/atlas.py collect` | refresh mirror snapshots (network) |
| `python scripts/atlas.py build` | observe releases, shape `payloads.json` (network) |
| `python scripts/atlas.py build --offline` | re-shape from `build/releases.json`, no network |
| `python scripts/atlas.py icons` | prefer a repo-bundled icon or owner avatar, write `icons.json` and attach `icon_key` entries (network; needs Pillow) |
| `python scripts/atlas.py mirror` | probe the proxy candidates, write `payloads-cn.json` (network) |
| `python scripts/atlas.py site` | package `_site/` for Pages |

The repository targets Python 3.12 (see `.python-version`; CI uses the same
version, which keeps the pinned `Pillow>=10,<12` installable from a wheel) and
needs an authenticated `gh` CLI for `build`. Tests:
`python3 -m unittest discover -s tests` (no network), and `ruff check scripts tests`
for the lint gate (see `pyproject.toml` — deterministic rules only).

## Audit signal

`build` also reports the items a person may need to act on: an `asset_pattern`
that matches nothing, an asset choice left ambiguous, or a correction whose repo
no other source lists. None of them block a publication; they are printed as a
GitHub warning naming each repo, so a scheduled run that drifted shows up marked
in the Actions list.

## Generated files

CI rebuilds `payloads.json`, `payloads-cn.json`, `icons.json`, the mirror
snapshots in `sources/mirror/` and `_site/` every 6 hours. Never edit them by
hand: the next run overwrites them. Catalogue entries live in `sources/`;
`README.md`, this file and the rest of `docs/` are hand-written.
