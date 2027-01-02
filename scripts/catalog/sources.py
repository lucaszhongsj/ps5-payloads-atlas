"""Source contracts: manual entries, mirrors, ordering and validation."""

import json
import re
import sys
import tomllib
from pathlib import Path

from .categories import CATEGORY_NAMES
from .identity import canonical, parse_repo_url
from .settings import Settings

# ─── sources: contracts ──────────────────────────────────────────────
# The repositories this catalogue is built from — data in JSON, opinions in
# TOML.
#
#     sources/manual/additional.json    repos nobody else source_layers       bare url array
#     sources/manual/manual.toml     corrections to a listed repo  url-keyed tables
#     sources/mirror/mirror.toml        the repo each mirror copies   url-keyed tables
#     sources/mirror/*.json             copies of upstream source_layers      bare url arrays
#
# `manual/` is everything a human writes; `mirror/` is everything collect
# writes — the directory is the write permission, so a mistyped name costs a
# snapshot at worst and can never reach a hand-maintained file. Within that,
# the format is the intent: a `.json` can only hold url strings, so additions
# and snapshots carry no opinions; every opinion lives in TOML, keyed by the
# identity it talks about.
#
# Layers merge in a fixed order — additional, then manual, then mirrors
# alphabetically. That is the only precedence the merge needs: curated answers
# before mirrored copies. A later source wins nothing an earlier one already
# answered, and `skip` is sticky — a repo a maintainer rejected cannot come
# back through someone else's list.

MANUAL = "manual"
MIRROR = "mirror"
ADDITIONAL = "additional"
# Role labels: the additional list is intake, the manual tables correct, snapshots are mirrors.
INTAKE = "intake"
CORRECTION = "correction"
# Keys allowed in manual.toml; category picks one of CATEGORY_NAMES when the
# naming rules cannot tell a repo's kind from its name and description.
MANUAL_KEYS = ("asset_pattern", "category", "skip", "track_prerelease")
# a mirror shedding many repos at once is almost always upstream truncation or a revamp, not a real purge.
SHRINK_RATIO = 0.7
SHRINK_FLOOR = 10


def _read_toml(path: Path) -> dict:
    try:
        with open(path, "rb") as stream:
            return tomllib.load(stream)
    except OSError as e:
        sys.exit(f"error: cannot read {path}: {e}")
    except tomllib.TOMLDecodeError as e:
        sys.exit(f"error: {path} is not valid TOML: {e}")


def _sort_key(url: str) -> tuple[str, str]:
    """Dictionary order for urls: case-insensitive, original text breaks ties."""
    return (url.lower(), url)


def _misordered(items: list[str]) -> tuple[str, str] | None:
    """First adjacent pair that violates dictionary order, if any."""
    for a, b in zip(items, items[1:]):
        if _sort_key(b) < _sort_key(a):
            return a, b
    return None


def _require_sorted(path: Path, items: list[str], what: str) -> None:
    """Refuse a file whose entries are not in dictionary order."""
    misordered = _misordered(items)
    if misordered:
        a, b = misordered
        sys.exit(f"error: {path}: {what} are not in dictionary order; "
                 f"{b!r} belongs before {a!r}")


def read_urls(path: Path, check_order: bool = True) -> list[str]:
    """A bare array of repository urls — the only thing a sources/*.json can say.

    The array must be in dictionary order; the build refuses an unsorted file
    so the sources tree stays greppable and diffs stay honest. `collect` reads
    previous snapshots with the check off: it only needs a set, and it rewrites
    the file in order anyway.
    """
    if not path.exists():
        sys.exit(f"error: {path} is missing")
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        sys.exit(f"error: cannot read {path}: {e}")
    except json.JSONDecodeError as e:
        sys.exit(f"error: {path} is not valid JSON: {e}")
    if not isinstance(document, list) or not all(isinstance(u, str) for u in document):
        sys.exit(f"error: {path} must be a bare array of url strings")
    if check_order:
        _require_sorted(path, document, "urls")
    return document


def read_manual(settings: Settings) -> list[dict]:
    """Corrections from manual.toml: `[{url, ...fields}]`, validated.

    The table key is the repository url — the identity the correction talks
    about — so a mistyped key fails loudly here instead of silently matching
    nothing. Duplicate tables are already a TOML error: the format checks
    identity uniqueness for free. `asset_pattern` must compile, `category` must
    name one of CATEGORY_NAMES, `skip` must be exactly `true` — an exclusion
    carries no message; the reason is a comment.
    """
    path = settings.sources_dir / MANUAL / f"{MANUAL}.toml"
    if not path.exists():
        return []
    document = _read_toml(path)
    _require_sorted(path, list(document), "tables")
    entries = []
    for url, body in document.items():
        if not isinstance(body, dict):
            sys.exit(f"error: {path}: [{url}] must be a table of correction fields")
        unknown = sorted(set(body) - set(MANUAL_KEYS))
        if unknown:
            sys.exit(f"error: {path}: [{url}] has unknown field(s) {unknown}; "
                     f"allowed corrections are {', '.join(MANUAL_KEYS)}")
        if not body:
            sys.exit(f"error: {path}: [{url}] corrects nothing — "
                     f"an addition belongs in {ADDITIONAL}.json")
        if not parse_repo_url(url):
            sys.exit(f"error: {path}: [{url}] is not a repository url")
        pattern = body.get("asset_pattern")
        if pattern is not None:
            if not isinstance(pattern, str):
                sys.exit(f"error: {path}: [{url}] asset_pattern must be a regex string")
            try:
                re.compile(pattern)
            except re.error as e:
                sys.exit(f"error: {path}: [{url}] asset_pattern {pattern!r} "
                         f"is not a valid regex: {e}")
        if "category" in body and body["category"] not in CATEGORY_NAMES:
            sys.exit(f"error: {path}: [{url}] category must be one of "
                     f"{', '.join(CATEGORY_NAMES)}")
        if "skip" in body and body["skip"] is not True:
            sys.exit(f"error: {path}: [{url}] skip must be `true`; "
                     "the reason belongs in a comment above the table")
        if "track_prerelease" in body and body["track_prerelease"] is not True:
            sys.exit(f"error: {path}: [{url}] track_prerelease must be `true`")
        entries.append({"url": url, **body})
    return entries


def read_mirror(settings: Settings) -> dict[str, str]:
    """`{snapshot name: upstream url}` — every mirror collect may refresh.

    The table key is the repository being mirrored — identity, the same schema
    as manual.toml — and `url` is where its list lives. The snapshot filename
    is derived, never declared: the repo in the key, lowercased, the same rule
    every other filename here follows.
    """
    path = settings.mirror_file
    if not path.exists():
        return {}
    document = _read_toml(path)
    _require_sorted(path, list(document), "tables")
    mirrors, files = {}, set()
    for repo_url, body in document.items():
        if not isinstance(body, dict):
            sys.exit(f"error: {path}: [{repo_url}] must be a table with a `url`")
        if not body.get("url"):
            sys.exit(f"error: {path}: {repo_url} needs a `url` to copy from")
        unknown = sorted(set(body) - {"url"})
        if unknown:
            sys.exit(f"error: {path}: [{repo_url}] has unknown field(s) {unknown}; "
                     "only `url` applies")
        parsed = parse_repo_url(repo_url)
        if not parsed or not canonical(*parsed):
            sys.exit(f"error: {path}: [{repo_url}] is not a repository url")
        name = parsed[2].lower()
        if name in files:
            sys.exit(f"error: {path}: two mirrors would both write {name}.json; keep one")
        files.add(name)
        mirrors[name] = body["url"]
    return mirrors


def source_layers(settings: Settings) -> list[dict]:
    """Every source in merge order: `[{name, role, entries}]`, already validated.

    Entries are normalized to `{"url": ...}` at this boundary so the merge never
    sees two shapes. A mirror declared in `mirror.toml` but never collected is
    reported — silence would look exactly like upstream listing nothing — and a
    file outside the manual contract is reported too, before it can be mistaken
    for data.
    """
    manual_dir = settings.sources_dir / MANUAL
    mirror_dir = settings.sources_dir / MIRROR
    layers = [
        {"name": ADDITIONAL, "role": INTAKE,
         "entries": [{"url": u} for u in read_urls(manual_dir / f"{ADDITIONAL}.json")]},
        {"name": MANUAL, "role": CORRECTION, "entries": read_manual(settings)},
    ]
    for path in sorted(mirror_dir.glob("*.json"), key=lambda p: p.name.lower()):
        layers.append({"name": path.stem, "role": MIRROR,
                       "entries": [{"url": u} for u in read_urls(path)]})
    for name in read_mirror(settings):
        if not (mirror_dir / f"{name.lower()}.json").exists():
            print(f"warning: mirror {name!r} has no snapshot yet; run collect first")
    for path in sorted(manual_dir.iterdir()):
        if path.name not in (f"{ADDITIONAL}.json", f"{MANUAL}.toml"):
            print(f"warning: {path.name} is not part of the manual contract "
                  f"({ADDITIONAL}.json, {MANUAL}.toml); ignored")
    return layers


