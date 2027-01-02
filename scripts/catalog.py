"""The catalogue pipeline — one module, sections in pipeline order.

    identity → transport → harvest → sources → collect → releases → build → icons → mirror → site

    sources/ contracts + mirror snapshots
        |  collect             refresh the mirror snapshots  (network)
        v
    slots                   merge into one opinion per repo (pure)
        |  observe            watch each repo's latest release (network)
        v
    build                   shape into the client catalogue  (pure)
        |  fill_icons         one repo icon or owner avatar per payload (network)
        |  cn_catalogue      the CN proxy view               (pure)
        |  choose_proxy      which proxy the view points at  (network)
        v
    payloads.json / payloads-cn.json / icons.json / _site

Every path is derived from one `Settings`, and nothing reads a module-level
constant. That is the whole point: a test can point `root` at a temp directory
and run the pipeline end to end without touching the checkout, and without a
network.
"""

from collections import Counter
import base64
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

CATALOGUE_NAME = "lucaszhongsj/ps5-payloads-atlas"
DEFAULT_ROOT = Path(__file__).resolve().parents[1]


# ─── Settings ────────────────────────────────────────────────────────
# Every path the pipeline touches, derived from a single `root` — the seam
# that lets a test point the whole pipeline at a temp directory.

@dataclass(frozen=True)
class Settings:
    """Every path the pipeline touches, derived from a single `root`."""

    root: Path = DEFAULT_ROOT

    @property
    def mirror_file(self) -> Path:
        """Where each mirror copies from — the manifest beside the snapshots it drives."""
        return self.sources_dir / "mirror" / "mirror.toml"

    @property
    def sources_dir(self) -> Path:
        return self.root / "sources"

    @property
    def facts_file(self) -> Path:
        """The observation artifact: what upstream said, before any shaping."""
        return self.root / "build" / "releases.json"

    @property
    def catalogue_file(self) -> Path:
        return self.root / "payloads.json"

    @property
    def icons_file(self) -> Path:
        """Owner avatars as data URIs, referenced by `icons_url` in the catalogue."""
        return self.root / "icons.json"

    @property
    def cn_catalogue_file(self) -> Path:
        """The CN proxy view: same entries, GitHub downloads routed through one proxy."""
        return self.root / "payloads-cn.json"

    @property
    def site_dir(self) -> Path:
        return self.root / "_site"


# ─── URL identity ────────────────────────────────────────────────────
# What counts as the same repository is defined here and nowhere else.
# Discovery, merging, dedupe and the API path all call these functions; a
# second copy is how a catalogue ends up listing one repo twice.

# https://host/owner/repo — the only shape we treat as an address, and the shape
# the collector scans documents for.
REPO_URL = re.compile(r"https?://([\w.-]+)/([\w.-]+)/([\w.-]+)")
# `github:owner/repo` shorthand, used by link source_layers.
REPO_SHORT = re.compile(r"\b(github|codeberg|git):([\w.-]+)/([\w.-]+)")
SHORT_HOSTS = {"github": "github.com", "codeberg": "codeberg.org", "git": "github.com"}
# Documentation examples look like real repos; they are not.
PLACEHOLDER_OWNERS = {"me", "owner", "user", "username", "example", "your-org", "org", "you"}
# Hosts that serve files about a repo rather than being the repo.
NON_REPO_HOSTS = {"api.github.com", "raw.githubusercontent.com", "codeload.github.com"}
# A "repo" that ends in one of these is a document someone linked.
NON_REPO_SUFFIXES = (".json", ".txt", ".md", ".rs")


def canonical(host: str, owner: str, repo: str) -> str | None:
    """`host/owner/repo` → `https://host/owner/repo`, or None if it is not one."""
    if host in NON_REPO_HOSTS or "." not in host or owner.lower() in PLACEHOLDER_OWNERS:
        return None
    repo = repo.split("#")[0].split("?")[0]
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not repo or repo.endswith(NON_REPO_SUFFIXES):
        return None
    return f"https://{host}/{owner}/{repo}".lower()


def normalize_repo_url(url: str) -> str:
    """Lowercase a repo HTML URL for use as a map key. Trims trailing slash and .git."""
    if not url:
        return ""
    url = url.strip().rstrip("/")
    if url.endswith(".git"):
        url = url[:-4]
    return url.lower()


def parse_repo_url(url: str):
    """Extract (host, owner, repo) from a repo HTML URL, for API calls."""
    match = re.search(r"https?://([^/]+)/([^/]+)/([^/?#]+)", url or "")
    if not match:
        return None
    host, owner, repo = match.groups()
    repo = repo.rstrip("/")
    if repo.endswith(".git"):
        repo = repo[:-4]
    return host, owner, repo


# ─── transport ───────────────────────────────────────────────────────
# The only section that talks network: retries classify failures instead of
# retrying everything, and writes land atomically.

HTTP_ATTEMPTS = 3    # GitHub hits TLS EOF now and then; one failure would drop the entry for a whole run
GH_API_ATTEMPTS = 3  # the same retry budget, for calls that go through `gh`
FETCH_WORKERS = 8    # fetching is pure network wait; serially a refresh would stretch into tens of minutes
# a publishable checksum is exactly 64 hex digits; build and the release section share this one test.
SHA256_HEX = re.compile(r"^[0-9a-fA-F]{64}$")


def http_get(url: str, timeout: int = 30) -> str:
    """GET with retries. Transport errors and 5xx are blips; 4xx are answers."""
    request = urllib.request.Request(url, headers={"User-Agent": "ps5-payloads-atlas/1.0"})
    for attempt in range(1, HTTP_ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code < 500 or attempt == HTTP_ATTEMPTS:
                raise
        except Exception:
            if attempt == HTTP_ATTEMPTS:
                raise
    raise AssertionError("unreachable")


def gh_api(endpoint: str):
    """Call `gh api`, classifying the failure instead of retrying everything.

    `gh` reports the HTTP status in stderr, not in the exception, so the
    classification has to read stderr — otherwise every 404 gets retried as if
    it were a network glitch. A rate limit is not one entry's problem: it aborts
    the run rather than quietly publishing a catalogue with holes.
    """
    for attempt in range(1, GH_API_ATTEMPTS + 1):
        try:
            result = subprocess.run(
                ["gh", "api", endpoint], capture_output=True, text=True, timeout=60
            )
        except subprocess.TimeoutExpired:
            # a subprocess without a timeout hangs the whole task on a black-hole connection.
            if attempt == GH_API_ATTEMPTS:
                print(f"  gh api {endpoint} timed out; treating as unreachable")
                return None
            print(f"  gh api {endpoint} timed out, retrying")
            time.sleep(2)
            continue
        if result.returncode == 0:
            return json.loads(result.stdout) if result.stdout.strip() else None
        error = (result.stderr or result.stdout or "").strip().splitlines()
        error = error[0] if error else f"exit status {result.returncode}"
        if "HTTP 404" in error or "HTTP 410" in error:
            print(f"  gh api {endpoint}: not found")
            return None
        if "rate limit" in error.lower() or "HTTP 429" in error:
            sys.exit(f"error: GitHub rate limit hit at {endpoint} ({error}); "
                     "refusing to publish a catalogue with silently missing entries")
        if attempt == GH_API_ATTEMPTS:
            print(f"  gh api {endpoint} failed after {attempt} attempts: {error}")
            return None
        print(f"  gh api {endpoint} transport error, retrying: {error}")
        time.sleep(2)
    return None


def forgejo_api(host: str, endpoint: str):
    """Forgejo/Gitea speaks a compatible API; failures degrade to None."""
    try:
        return json.loads(http_get(f"https://{host}/api/v1/{endpoint}"))
    except Exception as e:
        print(f"  forgejo {host}/{endpoint} failed: {e}")
        return None


def atomic_write_json(path, document) -> None:
    """Write via a sibling temp file so a crash never truncates a valid artifact."""
    path = str(path)
    fd, temporary = tempfile.mkstemp(prefix=os.path.basename(path) + ".",
                                     dir=os.path.dirname(path) or ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(document, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
        os.chmod(temporary, 0o644)  # mkstemp defaults to 0600; published files must be readable
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


# ─── harvest: upstream documents → repo urls ─────────────────────────
# Three shapes, one rule: a document is either JSON with objects that name a
# repo (`source` / `url` / `homepage`), free text that mentions repos, or a
# link list that uses the `github:owner/repo` shorthand. The shape is
# discovered, never declared — which is why tracking another maintainer is one
# TOML table and no code.
#
# Only URLs come out of here. Names, descriptions and categories are
# deliberately not copied: they are observable from the repo itself, so
# transcribing them would create a second copy that goes stale.

def harvest_json(document) -> list[str]:
    """Every repository URL named by an object inside a JSON document."""
    items = document.get("payloads") if isinstance(document, dict) else document
    if not isinstance(items, list):
        items = [document]
    urls = []
    for item in items:
        if not isinstance(item, dict):
            continue
        raw = item.get("source") or item.get("url") or item.get("homepage") or ""
        match = REPO_URL.search(str(raw))
        url = canonical(*match.groups()) if match else None
        if url:
            urls.append(url)
    return urls


def harvest_text(text: str) -> list[str]:
    """Every repository URL or `<host>:owner/repo` token in free text."""
    urls = []
    for host, owner, repo in REPO_URL.findall(text):
        url = canonical(host, owner, repo)
        if url:
            urls.append(url)
    for short, owner, repo in REPO_SHORT.findall(text):
        url = canonical(SHORT_HOSTS[short], owner, repo)
        if url:
            urls.append(url)
    return urls


def harvest(text: str) -> list[str]:
    """Deduplicated repository urls, in document order."""
    try:
        urls = harvest_json(json.loads(text))
    except json.JSONDecodeError:
        urls = harvest_text(text)
    if not urls:
        urls = harvest_text(text)
    return list(dict.fromkeys(urls))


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


# ─── collect: refresh the mirror snapshots ───────────────────────────

def collect(settings: Settings, force: bool = False) -> None:
    """Refresh every mirror in `sources/mirror/mirror.toml`. Nothing else is written.

    The directory is the permission: collect reads one manifest and writes one
    directory. The files under `manual/` are outside that world, and a snapshot
    is a bare url array — there is nothing in one to hand-edit.

    Two properties this deliberately does not have:

    - **No delete power.** A mirror dropped from the manifest leaves its file
      behind as an inert orphan, reported at the end. Discovery only reads what
      the role directories hold, so an orphan cannot leak into the catalogue.
    - **No opinion about upstream churn.** A fetch failure keeps the previous
      snapshot; a suspicious shrink refuses to overwrite unless `--force`.
    """
    mirrors = read_mirror(settings)
    mirror_dir = settings.sources_dir / MIRROR
    for name, url in sorted(mirrors.items(), key=lambda kv: kv[0].lower()):
        path = mirror_dir / f"{name.lower()}.json"
        previous = set(read_urls(path, check_order=False)) if path.exists() else set()
        print(f"Collecting {name}…")
        try:
            entries = harvest(http_get(url))
        except Exception as e:
            print(f"  fetch failed ({e}); keeping {len(previous)} previous repos")
            continue
        if not entries:
            print(f"  found no repositories in {url}; keeping previous repos")
            continue
        entries = sorted(entries, key=_sort_key)
        current = set(entries)
        if previous == current:
            print(f"  unchanged ({len(entries)} repos)")
            continue
        if len(previous) >= SHRINK_FLOOR and len(current) < len(previous) * SHRINK_RATIO and not force:
            print(f"  error: {name} shrank from {len(previous)} to {len(current)} repos "
                  f"(> {(1 - SHRINK_RATIO):.0%} drop); refusing to overwrite. "
                  "If upstream really deleted them, re-run with --force")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(path, entries)
        print(f"  wrote {len(entries)} repos")
        _report_drift(previous, current)

    known = {f"{name.lower()}.json" for name in mirrors}
    for path in sorted(mirror_dir.glob("*.json")):
        if path.name not in known:
            print(f"warning: {path.name} has no entry in mirror.toml; "
                  "ignored — delete it if obsolete")


def _report_drift(previous: set[str], current: set[str]) -> None:
    """Say what the mirror just gained or lost. Silence would hide upstream churn."""
    for label, urls in (("added", current - previous), ("removed", previous - current)):
        for url in sorted(urls):
            print(f"  {label}: {url}")


# ─── merging: one opinion per repository ─────────────────────────────

def slots(settings: Settings, layers: list[dict] | None = None) -> dict[str, dict]:
    """Union every source into {repo_key: slot}, curated before mirrored.

    `layers` is accepted so a caller that already read the sources (build, for
    the audit) can hand them over instead of reading the tree twice.
    """
    layers = source_layers(settings) if layers is None else layers
    orphans = _warn_orphan_corrections(layers)
    merged: dict[str, dict] = {}
    for order, layer in enumerate(layers):
        print(f"Source {layer['name']}: {len(layer['entries'])} entries")
        for entry in layer["entries"]:
            repo_url = (entry.get("url") or "").strip()
            if not repo_url:
                print(f"warning: {layer['name']} entry without url, skipped: {entry}")
                continue
            if not parse_repo_url(repo_url):
                print(f"warning: {layer['name']} entry has no parseable url {repo_url!r}, skipped")
                continue
            if layer["role"] == CORRECTION and normalize_repo_url(repo_url) in orphans:
                continue
            slot = merged.setdefault(normalize_repo_url(repo_url),
                                     {"repo_url": repo_url, "order": order, "sources": []})
            slot["sources"].append(layer["name"])
            for field in MANUAL_KEYS:
                if entry.get(field) and not slot.get(field):
                    slot[field] = entry[field]
            if entry.get("skip"):
                # skip is a pure switch: the reason lives in manual.toml comments, the data carries none.
                slot["exclude"] = True
    print(f"Merged {len(merged)} distinct repos")
    return merged


def _orphan_urls(layers: list[dict]) -> set[str]:
    """Corrections whose repo no other source lists — pure, so the audit reuses it."""
    listed = {normalize_repo_url(entry["url"])
              for layer in layers if layer["role"] != CORRECTION
              for entry in layer["entries"]}
    corrected = {normalize_repo_url(entry.get("url") or "")
                 for layer in layers if layer["role"] == CORRECTION
                 for entry in layer["entries"]}
    return (corrected - listed) - {""}


def _warn_orphan_corrections(layers: list[dict]) -> set[str]:
    """A correction whose repo no other source lists is skipped, never promoted.

    Nobody decides that on purpose; it happens when an upstream drops a repo. A
    correction that now *creates* a payload has stopped doing its job, so the
    merge drops it and the log says where the entry belongs instead. Returns the
    normalized urls to skip.
    """
    orphans = _orphan_urls(layers)
    for layer in layers:
        if layer["role"] != CORRECTION:
            continue
        for entry in layer["entries"]:
            url = normalize_repo_url(entry.get("url") or "")
            if url in orphans:
                print(f"warning: {layer['name']} corrects {url}, which no other source lists; "
                      f"skipped — move it to {ADDITIONAL}.json if it should be catalogued")
    return orphans


# ─── releases: watch what upstream published ─────────────────────────
# The only stage that observes anything. `resolve()` answers questions, it does
# not decide anything: it returns a flat dictionary of facts — tag, asset,
# digest, published date, the repo's own name and description — plus a `reason`
# when it could not. Shaping those facts into the client schema is `build`'s
# job, which is why a change to the output format never needs the network
# again.
#
# This is also where the catalogue's *format policy* lives: only `.elf` release
# assets are collected, so a repo that ships `.bin` alone simply has no facts
# to give.

ASSET_SUFFIX = ".elf"
# upstream occasionally ships PS4 and PS5 builds side by side; this PS5 catalogue
# wants only the latter. Orbis is the PS4 platform codename and travels in the
# same releases, so it is excluded exactly like a literal "ps4".
WRONG_PLATFORM_MARKERS = ("ps4", "orbis")
# assets whose name announces they are not the payload itself, but its
# diagnostic, restore or stop helper. Mostly matched as whole tokens so
# "latest" is not a test build; "probe" is matched as a substring because
# probing tools embed it ("fwprobe") rather than standing alone.
HELPER_TOKENS = ("check", "debug", "dev", "diag", "helper", "restore",
                 "status", "stop", "test", "uninstall")
PROBE_SUBSTRINGS = ("probe",)


def _wrong_platform(name: str) -> bool:
    """True when an asset name carries a PS4-family marker."""
    lowered = name.lower()
    return any(marker in lowered for marker in WRONG_PLATFORM_MARKERS)


def _is_helper(name: str) -> bool:
    """True when the asset looks like a companion build, not the payload."""
    lowered = name.lower()
    if any(marker in lowered for marker in PROBE_SUBSTRINGS):
        return True
    return any(token in re.split(r"[^a-z0-9]+", lowered) for token in HELPER_TOKENS)


def latest_release(repo_url: str, include_prereleases: bool = False) -> dict | None:
    """The newest release; drafts never ship.

    Both APIs list releases newest-first and include pre-releases — only the
    `latest` endpoint hides them. Reading the list directly means a fresh
    `-rc` or `-beta` updates the catalogue without waiting for a stable tag,
    but a catalogue of shipped payloads should not track test builds by
    default: a pre-release never a second redeems a console file. A repo
    whose meaningful releases are pre-releases opts back in with
    `track_prerelease` in manual.toml. Ten entries are scanned so a stale
    draft on top cannot hide the newest published one.
    """
    info = parse_repo_url(repo_url)
    if not info:
        return None
    host, owner, repo = info
    api = gh_api if host == "github.com" else (lambda endpoint: forgejo_api(host, endpoint))
    page = "per_page=10" if host == "github.com" else "limit=10"
    releases = api(f"repos/{owner}/{repo}/releases?{page}") or []
    for release in releases:
        if not isinstance(release, dict) or release.get("draft"):
            continue
        if not include_prereleases and release.get("prerelease"):
            continue
        return release
    return None


def release_repo_url(release: dict) -> str:
    """`…/releases/tag/v1` → the repo root, so a renamed repo folds onto its new name.

    Anchored on `/releases/tag/` so an owner or repo whose name contains
    'releases' is not truncated.
    """
    match = re.match(r"^(.*?)/releases/tag/", release.get("html_url") or "")
    return match.group(1).lower() if match else ""


def repo_metadata(repo_url: str) -> dict:
    """The repo's own name and one-liner — the only source of `name`/`description`."""
    info = parse_repo_url(repo_url)
    if not info:
        return {"name": "", "description": ""}
    host, owner, repo = info
    data = gh_api(f"repos/{owner}/{repo}") if host == "github.com" \
        else forgejo_api(host, f"repos/{owner}/{repo}")
    if not isinstance(data, dict):
        data = {}
    return {"name": data.get("name") or "",
            "description": (data.get("description") or "").strip()}


def pick_asset(assets: list, asset_pattern: str, repo_url: str):
    """Choose the canonical asset, and report what curation may need to change.

    Returns `(asset, stale, ambiguous, redundant)`:

    - `stale` — a curated pattern no longer matches any asset. Selection falls
      back so the entry keeps working, but curation has drifted from upstream.
      The heuristic prefers a payload over a diagnostic or restore helper of
      the same name family, so the fallback is rarely the wrong file.
    - `ambiguous` — no pattern, and the heuristics still leave several plausible
      builds. This is the only case that genuinely needs a person to choose.
    - `redundant` — a pattern that still matches, but picks exactly the asset the
      heuristics would have picked anyway. The correction no longer does anything,
      and nothing else would ever say so.

    All three are curation debt made visible; none of them block a release.
    """
    candidates = [a for a in assets if a["name"].endswith(ASSET_SUFFIX)]
    if not candidates:
        return None, None, None, None

    def preferred(pool: list) -> dict:
        return min(pool, key=lambda a: (_wrong_platform(a["name"]),
                                        _is_helper(a["name"]),
                                        len(a["name"])))

    heuristic = preferred(candidates)
    stale = ambiguous = redundant = None
    chosen = heuristic

    if asset_pattern:
        matched = [a for a in candidates if re.search(asset_pattern, a["name"], re.IGNORECASE)]
        if matched:
            chosen = preferred(matched)
            if chosen["name"] == heuristic["name"]:
                redundant = {"url": repo_url, "pattern": asset_pattern}
        else:
            print(f"  warning: asset_pattern {asset_pattern!r} matched nothing for {repo_url}")
            stale = {"url": repo_url, "pattern": asset_pattern}
    else:
        pool = [a for a in candidates if not _wrong_platform(a["name"])] or candidates
        if len(pool) > 1:
            ambiguous = {"url": repo_url, "candidates": sorted(a["name"] for a in pool)}

    return chosen, stale, ambiguous, redundant


def digest_from_checksum_assets(assets: list, asset_name: str) -> str:
    """Read the asset's digest from an upstream checksum file when the API has none.

    Forgejo releases carry no `digest` field, but many publishers attach a
    `SHA256SUMS` or `<asset>.sha256` file. Parsing it keeps the rule that a
    checksum is copied, never computed. Lines are coreutils-shaped
    (`<hex>  <name>` or `<hex> *<name>`), matched by basename; a single bare hex
    line is the digest of the file the attachment is named after. The result is
    shaped like the API's own digest (`sha256:<hex>`) so downstream sees one
    format. Anything unparseable degrades to no checksum rather than a wrong one.
    """
    for attachment in assets:
        name = (attachment.get("name") or "").lower()
        if name != "sha256sums" and not name.endswith(".sha256"):
            continue
        try:
            text = http_get(attachment.get("browser_download_url") or "")
        except Exception:
            continue
        pairs = []
        for line in text.splitlines():
            digest, _, target = line.strip().partition(" ")
            if not SHA256_HEX.fullmatch(digest):
                continue
            target = target.lstrip("*").strip()
            pairs.append((digest.lower(), target.rsplit("/", 1)[-1].lower()))
        for digest, target in pairs:
            if target and target == asset_name.lower():
                return f"sha256:{digest}"
        if len(pairs) == 1 and not pairs[0][1]:
            return f"sha256:{pairs[0][0]}"
    return ""


def resolve(slot: dict) -> dict:
    """Observe one repo. Always returns facts; `reason` says what went wrong."""
    repo_url = slot["repo_url"]
    facts = empty_facts(repo_url)

    if not parse_repo_url(repo_url):
        facts["reason"] = "unparseable repo url"
        return facts

    print(f"Checking {repo_url}...")
    # track_prerelease opts a repo back into pre-release watching; every other
    # repo stops at the newest stable release.
    release = latest_release(repo_url, include_prereleases=bool(slot.get("track_prerelease")))
    if not release:
        facts["reason"] = "no release found (or repo unreachable)"
        return facts
    assets = release.get("assets") or []
    if not assets:
        facts["reason"] = f"release {release.get('tag_name')} has no assets"
        return facts

    # repo_metadata is fetched only once a release is confirmed: a repo that fails to observe never reaches the artifact, so the call would be wasted.
    facts.update(repo_metadata(repo_url))

    asset, stale, ambiguous, redundant = pick_asset(assets, slot.get("asset_pattern") or "",
                                                    repo_url)
    if not asset:
        facts["reason"] = f"no {ASSET_SUFFIX} asset in the latest release"
        return facts

    digest = asset.get("digest") or ""
    if not digest:
        digest = digest_from_checksum_assets(assets, asset["name"])

    facts.update({
        "canon": release_repo_url(release),
        "tag": release.get("tag_name") or "",
        "published_at": release.get("published_at") or "",
        "asset_name": asset["name"],
        "asset_url": asset["browser_download_url"],
        "digest": digest,
        "stale_pattern": stale["pattern"] if stale else "",
        "ambiguous": ambiguous,
        "redundant_pattern": redundant["pattern"] if redundant else "",
    })
    print(f"  → {asset['name']} @ {facts['tag']}")
    return facts


def empty_facts(repo_url: str, reason: str = "") -> dict:
    """The fact shape before anything is known. One constructor, so adding a key
    to the fact schema only ever happens here."""
    return {"repo": repo_url, "canon": "", "name": "", "description": "",
            "tag": "", "published_at": "", "asset_name": "", "asset_url": "",
            "digest": "", "reason": reason, "stale_pattern": "", "ambiguous": None,
            "redundant_pattern": ""}


def observe(slots: list[dict]) -> dict[str, dict]:
    """Observe every slot concurrently, keyed by normalised repo URL.

    Results are collected per future and merged here, so no thread mutates shared
    state; keys are unique because slots are already keyed by normalised URL.
    """
    facts: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=FETCH_WORKERS) as pool:
        futures = {pool.submit(resolve, slot): slot for slot in slots}
        try:
            for future in as_completed(futures):
                slot = futures[future]
                try:
                    facts[normalize_repo_url(slot["repo_url"])] = future.result()
                except Exception as e:
                    print(f"  error observing {slot['repo_url']}: {e}")
                    key = normalize_repo_url(slot["repo_url"])
                    facts[key] = empty_facts(slot["repo_url"],
                                             f"observation crashed: {e}")
        except BaseException:
            # on a rate limit gh_api sys.exits; do not wait out the dozens of in-flight requests too.
            pool.shutdown(wait=False, cancel_futures=True)
            raise
    return facts


def save_observations(settings: Settings, facts: dict[str, dict]) -> None:
    """Write the observation so `build --offline` can re-shape without the network."""
    settings.facts_file.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(settings.facts_file, {"observations": facts})


def load_observations(settings: Settings) -> dict[str, dict]:
    """Read the last observation. Missing or unreadable reads as empty."""
    try:
        return json.loads(settings.facts_file.read_text(encoding="utf-8")).get("observations", {})
    except (OSError, json.JSONDecodeError):
        return {}


def known_canon_map(settings: Settings) -> dict[str, str]:
    """{normalised slot url: canonical repo url} from the last successful observation.

    A repo that redirects (theghostonline.dev -> github.com/theghostonline1)
    reports its GitHub URL in `canon` on a good run. Keeping that identity
    mapping across runs lets a later failed run still recognise which published
    record belongs to this slot, without guessing from URL strings.
    """
    canon = {}
    for key, fact in load_observations(settings).items():
        value = fact.get("canon") or ""
        if value:
            canon[key] = normalize_repo_url(value)
    return canon


def carry_known_canon(facts: dict[str, dict], known: dict[str, str]) -> None:
    """Fill `canon` on failed observations from prior runs, in place.

    Only `canon` is carried — `reason` and the empty asset fields stay untouched
    so a failed observation never looks like a successful one.
    """
    for key, fact in facts.items():
        if not fact.get("canon") and known.get(key):
            fact["canon"] = known[key]


# ─── build: shape into the client catalogue ──────────────────────────
# Pure: no network, no globals. The only section that knows what `payloads.json`
# looks like. Everything it needs arrives as arguments — slots, facts, and a
# `Settings` for where to read the previous publication — so the whole schema
# can be re-derived from a fixture in a test, or from the last observation via
# `build --offline`.
#
# Three invariants are enforced here rather than hoped for, because each one,
# when violated, breaks something on a real console:
#
# - `source` (identity) is unique — one record per repo.
# - `id` is unique — it is the slot key the client persists favourites against.
# - `filename` is unique — it is the file the console writes, so a collision
#   means one payload silently overwrites another.

# the client parses last_update as ISO 8601; dates are expressed in UTC+8.
UTC_PLUS_8 = timezone(timedelta(hours=8))


def format_last_update(iso_str: str) -> str:
    """Upstream UTC timestamp → ISO 8601 in UTC+8 ('2026-10-22T04:55:47+08:00').

    The client parses this as a date for version tie-breaking; a non-ISO string
    silently degrades that to lexicographic comparison.
    """
    if not iso_str:
        return ""
    try:
        moment = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return moment.astimezone(UTC_PLUS_8).isoformat(timespec="seconds")
    except (ValueError, TypeError):
        return iso_str


def checksum_of(digest: str) -> str:
    """`sha256:…` → 64 hex digits, else empty.

    The client rejects an entry whose non-empty checksum is malformed, so a
    missing or foreign digest degrades to "no checksum" rather than a bad one.
    """
    value = digest.split(":", 1)[1] if digest.startswith("sha256:") else ""
    return value.lower() if SHA256_HEX.fullmatch(value) else ""


def version_of(tag: str) -> str:
    """Strip a project-name prefix when it is followed by 'v<digit>.'.

    'file-explorer-v0.2.1' → 'v0.2.1'. Bare-digit tags ('1.2.3', 'nightly-20250901')
    and already-clean 'v…' tags pass through untouched.
    """
    match = re.match(r"^[a-z][a-z0-9-]*-(?=v\d+\.)", tag or "", re.IGNORECASE)
    return tag[match.end():] if match else (tag or "")


# The vocabulary matches the seven categories of upstream
# itsPLK/ps5-payloads-mirror (its payloads_v2.json and CONTRIBUTING.md), so the
# two catalogues never diverge. Upstream files each payload by its primary
# purpose, not by its transport or name token: System & Jailbreak is the
# jailbreak core itself (HENs, kstuff, kernel/FPKG patches), while account and
# generic system tweaks are Utilities & Tools; Loaders start payload chains or
# another OS (ELF loaders, autoloaders, Linux/Windows boot payloads); Games
# installs, mounts, dumps, patches or mods games; Files & Saves manages files,
# saves and storage; Networking & Servers transfers data or serves the network;
# Monitoring & Debugging observes, reports or diagnoses the console (debuggers,
# logs, telemetry, overlays, hardware diagnostics); anything unmatched lands in
# Utilities & Tools.
#
# Derivation is name-first: a payload whose name announces its kind (kstuff,
# ftpsrv, ps5debug, ...) is filed by that; otherwise the description is matched
# against the service phrases below (never the name again, so a name token
# cannot leak past a name rule into a text rule). Rules about payloads that
# modify, mount or patch games come before the broad catch-all. manual.toml's
# `category` overrides a rule when a repo's name and description carry too
# little to tell.
CATEGORY_LOADERS = "Loaders"
CATEGORY_SYSTEM = "System & Jailbreak"
CATEGORY_GAMES = "Games"
CATEGORY_FILES = "Files & Saves"
CATEGORY_NETWORK = "Networking & Servers"
CATEGORY_MONITORING = "Monitoring & Debugging"
CATEGORY_DEFAULT = "Utilities & Tools"
CATEGORY_NAMES = (CATEGORY_SYSTEM, CATEGORY_LOADERS, CATEGORY_GAMES, CATEGORY_FILES,
                  CATEGORY_NETWORK, CATEGORY_MONITORING, CATEGORY_DEFAULT)
CATEGORY_NAME_RULES = [
    (r"kstuff|kernel|jailbreak|\bjb\b|(?:eta|onion|nex|pizza)[-_ ]?hen\b|exploit|fself|npdrm|lapy",
     CATEGORY_SYSTEM),
    (r"elfldr|elf[-_ ]?(?:loader|launcher)|autoload|litejb|pswloader|linux[-_ ]?loader|plinux|payload[-_ ]?loader",
     CATEGORY_LOADERS),
    (r"gta|\bvice(?:city|hud|tuner|fx)?\b|leonida|rdr2|red[-_ ]?dead|\bvi\b|vimodloader|modloader|voice[-_ ]?loader"
     r"|qssr|framegen|fgng|mvfg|fpsunlock|60fps|lz4|game[-_ ]?compressor|dump[-_ ]?forge|dumper|shadowripper"
     r"|shadowmount|ps4mount|kraken|pkg[-_ ]?manager|patchdl|game[-_ ]?updater|ps[-_ ]?patch|cheatrunner",
     CATEGORY_GAMES),
    (r"file[-_ ]?(?:manager|explorer|browser)|fileden|bfpilot|ntfs[-_ ]?browser|\bhaul\b|savemgr"
     r"|save[-_ ]?(?:manager|mounter)|ps5save|memcard|disk[-_ ]?space|backup|unrar|7zip|wfm", CATEGORY_FILES),
    (r"ftpsrv|ftpd|zftpd|\bftp\b|websrv|shsrv|zsshd|\bsshd?\b|smbd?|dns|tailscale|upload|aria2|airplay"
     r"|sunshine|netblocker|remote[-_ ]?play", CATEGORY_NETWORK),
    (r"debug|gdbsrv|\bgdb\b|klogsrv|klog|exporter|homeassistant|hass[-_ ]?payload|prefbar|orangehud"
     r"|fps[-_ ]?monitor|heatline|thermal|ps5diag|devtools|memdbg|\bhud\b|\boverlay\b|netdis|monitor",
     CATEGORY_MONITORING),
]
CATEGORY_TEXT_RULES = [
    (r"save[-_ ]?(?:manager|backup|data|file|mounter|mount)|(?:ps[45](?:/ps5)?|games?|console)\b[^.]{0,24}?\bsaves\b"
     r"|file (?:manager|explorer|browser)|disk space|storage (?:usage|and file)|archive|unrar|7-?zip|memcard",
     CATEGORY_FILES),
    (r"performance (?:overlay|hud|monitor)|hardware (?:monitor|diagnostic)|live (?:system|hardware) monitoring"
     r"|prometheus|home assistant|\bmqtt\b|memory debug|debugger|crash report|\bgdb\b|klog"
     r"|temperatures?, (?:power|uptime|fps)|diagnosis|check-up", CATEGORY_MONITORING),
    (r"homebrew (?:enabler|environment)|jailbreak daemon|npdrm|fself", CATEGORY_SYSTEM),
    (r"elf loader|payload loader|autoloader|bootloader|custom uefi|elf payload launcher|webkit autoloader",
     CATEGORY_LOADERS),
    (r"fpkg|shadowmount|kraken|ps-patch-system|\bps4 games\b|installed titles"
     r"|game (?:discs?|dumps?|images|patcher|mounter)|sideload[^.]*libraries|(?:game|pkg|fpkg|disc|image)[- ]?mounter\b",
     CATEGORY_GAMES),
    (r"remote play|moonlight|sunshine|screen[- ]mirroring|dns (?:proxy|server|filtering)|telnet|ssh server"
     r"|smb2?/3?|smb \(|web server|http server|https? daemon|socket server|network diagnostics"
     r"|every network port|file sharing|tailscale|airplay", CATEGORY_NETWORK),
]


def derive_category(name: str, description: str) -> str:
    lowered = name.lower()
    for pattern, category in CATEGORY_NAME_RULES:
        if re.search(pattern, lowered):
            return category
    text = description.lower()
    for pattern, category in CATEGORY_TEXT_RULES:
        if re.search(pattern, text):
            return category
    return CATEGORY_DEFAULT


def item_from_facts(facts: dict, slot: dict) -> dict:
    """One installable record. Field order is the order the client sees."""
    repo_url = slot["repo_url"]
    # name fallback: the repo's own name wins; otherwise the last segment of the url.
    name = facts.get("name") or repo_url.rstrip("/").split("/")[-1]
    description = facts.get("description") or ""
    info = parse_repo_url(repo_url)
    return {
        # assign_ids fills the id after the whole set is sorted, keeping output order stable.
        "id": "",
        "name": name,
        "filename": "",
        "url": facts["asset_url"],
        "source": facts["canon"] or normalize_repo_url(repo_url),
        "author": info[1] if info else "",
        "description": description,
        "version": version_of(facts["tag"]),
        "category": slot.get("category") or derive_category(name, description),
        "checksum": checksum_of(facts["digest"]),
        "last_update": format_last_update(facts["published_at"]),
        # internal field (stripped before output): the raw asset name decides the install filename.
        "_asset_name": facts["asset_name"],
    }


def slugify(text: str) -> str:
    """Slug identical to the client's slot_slug, so ids match its default.

    Replicates the frontend rule exactly: alphanumerics lowercase, `.` and `_`
    kept (but a `.` never follows a `.` or starts the slug), every other run of
    characters becomes one dash, trailing `-._` stripped.
    """
    out = []
    last_dash = True
    for char in text or "":
        if char.isalnum():
            out.append(char.lower())
            last_dash = False
        elif char in ("_", ".") and out and out[-1] != ".":
            out.append(char)
            last_dash = False
        elif not last_dash:
            out.append("-")
            last_dash = True
    return "".join(out).rstrip("-._") or "payload"


def assign_ids(items: list[dict], pinned: dict) -> None:
    """Fill ids: the previous run's id wins, fresh entries slug their name."""
    used = set()
    for item in items:
        candidate = pinned.get(item["source"])
        if candidate and candidate not in used:
            item["id"] = candidate
            used.add(candidate)
    for item in items:
        if item["id"]:
            continue
        base = slugify(item["name"])[:120]
        candidate, suffix = base, 2
        while candidate in used:
            candidate = f"{base}-{suffix}"
            suffix += 1
        item["id"] = candidate
        used.add(candidate)


def assign_filenames(items: list[dict]) -> None:
    """Lowercase the install key and make it globally unique.

    Identity is the URL, never the filename — two forks are two payloads. The
    console saves by filename, so a shared name means one file overwrites the
    other; that is the client's constraint, not a second identity. We only
    guarantee uniqueness, and we do not rank which project "deserves" the plain
    name: the order is the source URL, which is identity, stable, and carries no
    opinion about who is upstream. The loser falls back to its stable `id`.
    """
    for item in sorted(items, key=lambda p: p["source"]):
        raw = item.pop("_asset_name", None) or ""
        if not raw:
            # no asset name means no install name: this record is not installable and must not claim anyone's filename.
            item["filename"] = ""
            continue
        extension = "." + raw.rsplit(".", 1)[1].lower() if "." in raw else ""
        base = raw.lower()  # the client installs by name; a case flip would read as a second payload
        owner = _owner_of(items, base)
        if owner is None:
            item["filename"] = base
            continue
        print(f'  filename clash: {base!r} kept by {owner}; {item["id"]} saves as its id')
        candidate, suffix = f"{item['id']}{extension}", 2
        while _owner_of(items, candidate) is not None:
            candidate = f"{item['id']}-{suffix}{extension}"
            suffix += 1
        item["filename"] = candidate


def _owner_of(items: list[dict], filename: str) -> str | None:
    """Which item already claimed this install name, if any."""
    for other in items:
        if other.get("filename") and other["filename"].lower() == filename.lower():
            return other["id"]
    return None


def load_previous_catalogue(settings: Settings) -> tuple[dict, dict]:
    """{source: id} and {source: record} from the last published catalogue.

    Both exist to protect users: the id keeps a payload's slot, and the record is
    what a failed fetch is carried over from instead of being dropped.
    """
    try:
        document = json.loads(settings.catalogue_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}, {}
    ids, records = {}, {}
    for record in document.get("payloads", []):
        key = normalize_repo_url(record.get("source", ""))
        if not key:
            continue
        records[key] = {k: v for k, v in record.items() if not k.startswith("_")}
        if record.get("id"):
            ids[key] = record["id"]
    return ids, records


def build(settings: Settings, slots: dict, facts: dict) -> tuple[dict, dict]:
    """Assemble the catalogue and report what happened to each source entry."""
    previous_ids, previous_records = load_previous_catalogue(settings)
    counters = {"excluded": 0, "deduped": 0, "carried": 0, "placeholder": 0}

    active = []
    for key in sorted(slots, key=lambda k: (slots[k]["order"], k)):
        slot = slots[key]
        if slot.get("exclude"):
            print(f"Skipped by {slot['sources'][0]}: {slot['repo_url']}")
            counters["excluded"] += 1
            continue
        active.append(slot)

    items, listed = [], set()
    for slot in active:
        key = normalize_repo_url(slot["repo_url"])
        # a missing observation becomes an empty fact set carrying the reason, so
        # the else branch below always holds facts (never None).
        observed = facts.get(key) or empty_facts(slot["repo_url"], "no observation")
        reason = observed.get("reason", "")

        if reason:
            fallback = _fallback(slot, key, observed.get("canon") or "", reason,
                                 previous_records, counters)
            if fallback is None:
                continue
            item, canon = fallback
        else:
            item, canon = item_from_facts(observed, slot), \
                observed["canon"] or normalize_repo_url(slot["repo_url"])

        if canon in listed:
            print(f"  dedup: {slot['repo_url']} folds into {canon}, already listed")
            counters["deduped"] += 1
            continue
        listed.add(canon)
        items.append(item)

    # sort before assigning ids and filenames: a fixed (name, source) order makes conflict disambiguation reproducible.
    items.sort(key=lambda p: (p.get("name", "").lower(), p.get("source", "")))
    assign_ids(items, previous_ids)
    assign_filenames(items)
    _enforce_invariants(items)

    document = {"name": CATALOGUE_NAME, "payloads": items}
    return document, counters


def _fallback(slot: dict, key: str, canon: str, reason: str, previous: dict, counters: dict):
    """What to publish when observation failed: the last good record, if there was one.

    A repo that resolved before is republished — its category re-derived under
    the current rules and manual overrides — because a transient fetch failure
    must neither yank an installable payload out of users' catalogues nor
    freeze an outdated classification. `canon`, when a prior successful run
    learned a redirect, locates the previous record even though its `source`
    differs from this slot's URL. A repo that never resolved has nothing
    installable to offer: the client's own spec requires a filename, so
    publishing an empty-shaped entry would put a broken row into its catalogue.
    The record lives in the facts instead and returns by itself once the repo
    resolves.
    """
    reused = previous.get(key) or (previous.get(canon) if canon else None)
    if reused:
        print(f"  carry-over: {slot['repo_url']} kept from the last published run")
        counters["carried"] += 1
        item = dict(reused)
        # clear the filename: assign_filenames re-claims the same name from _asset_name;
        # carrying the old value into _owner_of counts the record as its own occupant
        # and collides the original name into the id-based one.
        item["filename"] = ""
        item["_asset_name"] = reused["filename"]
        item["category"] = slot.get("category") or derive_category(
            item.get("name", ""), item.get("description", ""))
        return item, reused["source"]

    print(f"  placeholder: {slot['repo_url']} — {reason} (kept out of the artifact; "
          "facts recorded)")
    counters["placeholder"] += 1
    return None


def _enforce_invariants(items: list[dict]) -> None:
    """Refuse to publish a catalogue that would misbehave on a console."""
    filenames = [p["filename"].lower() for p in items if p["filename"]]
    duplicates = {
        "source": len({p["source"] for p in items}) != len(items),
        "id": len({p["id"] for p in items}) != len(items),
        "filename": len(set(filenames)) != len(filenames),
    }
    if any(duplicates.values()):
        raise SystemExit("error: duplicate survived dedup "
                         f"({', '.join(k for k, v in duplicates.items() if v)}); "
                         "two entries would overwrite each other on the console")


# ─── audit: what needs a human ───────────────────────────────────────
# None of these signals block a release: the catalogue stays valid, a person just
# has to look. They surface as one warning line at the end of the build, so a
# scheduled run that drifted is visible without reading the whole log.


def orphan_corrections(layers: list[dict]) -> set[str]:
    """Corrections the merge skipped because no other source lists their repo."""
    return _orphan_urls(layers)


def audit_summary(facts: dict[str, dict], layers: list[dict]) -> list[str]:
    """One short line per signal that needs a person: kind plus repo.

    The repo is what a reader acts on; the regex and the candidate list stay in
    the build log above, so the annotation stays scannable. Skipped repos are not
    probed: most skips are deliberate duplicates or renames whose .elf assets
    never change the decision, so that signal was pure noise.
    """
    lines = []
    for fact in facts.values():
        if fact.get("stale_pattern"):
            lines.append(f"stale pattern {fact.get('repo', '')}")
        if fact.get("ambiguous"):
            lines.append(f"ambiguous asset {fact.get('repo', '')}")
    lines += [f"orphan correction {url}" for url in orphan_corrections(layers)]
    mirrored = {normalize_repo_url(entry["url"])
                for layer in layers if layer["role"] == MIRROR
                for entry in layer["entries"]}
    skipped = {normalize_repo_url(entry["url"])
               for layer in layers if layer["role"] == CORRECTION
               for entry in layer["entries"] if entry.get("skip")}
    for layer in layers:
        if layer["role"] != INTAKE:
            continue
        for entry in layer["entries"]:
            url = entry.get("url") or ""
            key = normalize_repo_url(url)
            if key in mirrored:
                lines.append(f"intake already mirrored {url}")
            elif key in skipped:
                lines.append(f"intake skipped by manual {url}")
    return sorted(lines)


# ─── icons: repo-bundled icons or owner avatars ──────────────────────
# Payload Manager renders a payload's icon from a separate icon catalog named
# by the top-level `icons_url`; each entry's `icon_key` indexes its `icons`
# map. Following the upstream mirror, a repository's bundled icon file comes
# first and the GitHub owner avatar is the fallback. Every image is converted
# to a compact PS5 WebKit-compatible data URI with a content-addressed key, so
# identical images never duplicate bytes in icons.json.
ICON_URI_LIMIT = 12_000        # upstream's safe ceiling for the 12KB backend buffer
ICON_CATALOG_LIMIT = 4 * 1024 * 1024
ICON_KEY_LIMIT = 4_096         # Payload Manager's ceiling on unique keys
ICON_DIMENSIONS = (128, 96, 80, 64, 48)
ICON_PATHS = (
    "assets/icon0.png", "assets/icon.png", "icon0.png", "icon.png",
    "assets/logo.png", "logo.png",
)
GITHUB_OWNER = re.compile(r"^https?://github\.com/([^/]+)/([^/]+)/?", re.IGNORECASE)
GITHUB_USERNAME = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")


def http_get_bytes(url: str, timeout: int = 30) -> tuple[bytes, str]:
    """GET raw bytes, retrying transport blips and 5xx; returns (body, media type)."""
    request = urllib.request.Request(url, headers={"User-Agent": "ps5-payloads-atlas/1.0"})
    for attempt in range(1, HTTP_ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                content_type = (response.headers.get("Content-Type") or "")
                content_type = content_type.split(";", 1)[0].strip().lower()
                return response.read(), content_type
        except urllib.error.HTTPError as e:
            if e.code < 500 or attempt == HTTP_ATTEMPTS:
                raise
        except Exception:
            if attempt == HTTP_ATTEMPTS:
                raise
    raise AssertionError("unreachable")


def resolve_icon_source(source: str) -> str:
    """Normalize @owner, GitHub profile and GitHub blob links to fetchable URLs."""
    source = source.strip()
    if source.startswith("data:image/"):
        return source
    if source.startswith("@"):
        return f"https://github.com/{source[1:].strip()}.png"
    match = re.match(r"^https?://github\.com/([a-zA-Z0-9\-_]+)/?$", source)
    if match and match.group(1) not in ("features", "marketplace", "explore", "topics", "trending", "collections"):
        return f"https://github.com/{match.group(1)}.png"
    match = re.match(r"^https?://github\.com/([^/]+)/([^/]+)/blob/([^/]+)/(.*)$", source)
    if match:
        owner, repo, branch, path = match.groups()
        return f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}"
    return source


def suggest_icon_source(source: str, get=http_get_bytes) -> str | None:
    """First bundled icon in the GitHub repo's main branch, or the owner avatar."""
    match = GITHUB_OWNER.match(source or "")
    if not match:
        return None
    owner = match.group(1)
    for path in ICON_PATHS:
        url = f"https://raw.githubusercontent.com/{match.group(1)}/{match.group(2)}/main/{path}"
        try:
            raw, content_type = get(url, timeout=4)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                continue
            return f"https://github.com/{owner}.png"
        except Exception:
            return f"https://github.com/{owner.lower()}.png"
        if raw and content_type != "text/html":
            return url
    return f"https://github.com/{owner.lower()}.png"


def convert_image_to_data_uri(source: str, get=http_get_bytes) -> str | None:
    """Fetch an image source and convert it to a PS5 WebKit-compatible data URI.

    Accepts a data URI, URL or local path; cleans SVG, normalizes EXIF and
    shrinks raster images across ICON_DIMENSIONS with PNG/JPEG fallbacks.
    Never emits WebP; returns None when the image cannot fit ICON_URI_LIMIT.
    """
    from PIL import Image, ImageOps

    source = resolve_icon_source(source)
    if not source:
        return None
    if source.startswith("data:image/"):
        header, b64_data = source.split(",", 1)
        raw, mime = base64.b64decode(b64_data), header.split(";")[0].replace("data:", "").lower()
    elif source.startswith(("http://", "https://")):
        try:
            raw, mime = get(source)
        except Exception:
            return None
    elif os.path.exists(source):
        with open(source, "rb") as handle:
            raw, mime = handle.read(), ""
    else:
        return None

    stripped = raw.strip()
    is_svg = ("svg" in mime or
              (stripped.startswith(b"<?xml") and b"<svg" in stripped[:300]) or
              stripped.startswith(b"<svg") or b"<svg" in stripped[:200])
    if is_svg:
        svg_text = raw.decode("utf-8", errors="ignore")
        svg_text = re.sub(r"<!--.*?-->", "", svg_text, flags=re.DOTALL)
        svg_text = re.sub(r"\s+", " ", svg_text).strip()
        uri = "data:image/svg+xml;base64," + base64.b64encode(svg_text.encode("utf-8")).decode("ascii")
        if len(uri) < ICON_URI_LIMIT:
            return uri

    try:
        img = Image.open(io.BytesIO(raw))
        if img.format == "WEBP":
            return None
    except Exception:
        return None
    try:
        img = ImageOps.exif_transpose(img)
    except Exception:
        pass

    has_alpha = False
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        if rgba.split()[-1].getextrema()[0] < 250:
            has_alpha = True
            img = rgba
        else:
            img = rgba.convert("RGB")
    else:
        img = img.convert("RGB")

    for dim in ICON_DIMENSIONS:
        resized = img.copy()
        resized.thumbnail((dim, dim), Image.Resampling.LANCZOS)
        candidates: list[str] = []
        buf = io.BytesIO()
        resized.save(buf, format="PNG", optimize=True)
        candidates.append("data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii"))
        if has_alpha:
            for colors in (128, 64, 32):
                buf = io.BytesIO()
                resized.quantize(colors=colors, method=Image.Quantize.FASTOCTREE).save(buf, format="PNG", optimize=True)
                candidates.append("data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii"))
        else:
            for quality in (85, 80, 75):
                buf = io.BytesIO()
                resized.save(buf, format="JPEG", quality=quality, optimize=True)
                candidates.append("data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii"))
            for colors in (128, 64):
                buf = io.BytesIO()
                resized.quantize(colors=colors, method=Image.Quantize.FASTOCTREE).save(buf, format="PNG", optimize=True)
                candidates.append("data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii"))
        for uri in candidates:
            if len(uri) < ICON_URI_LIMIT:
                return uri
    return None


def icon_sources(sources: list[str], fetch=convert_image_to_data_uri) -> dict[str, str]:
    """{source: data URI} for every distinct icon source that yields an image.

    Each source is fetched once, concurrently, in sorted order, so the log and
    the result stay deterministic. A failed or unusable source is skipped and
    named in the log; a missing icon never blocks the catalogue.
    """
    if not sources:
        return {}
    sources = sorted(set(sources))
    results: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=min(FETCH_WORKERS, len(sources))) as pool:
        futures = {source: pool.submit(fetch, source) for source in sources}
        for source in sources:
            try:
                uri = futures[source].result()
            except Exception as exc:
                print(f"  icon {source}: fetch failed ({exc}); skipped")
                continue
            if uri:
                results[source] = uri
            else:
                print(f"  icon {source}: no image within limits; skipped")
    return results


def icons_json_text(icons: dict[str, str]) -> str:
    """Canonical icons.json text; its hash versions icons_url to bust caches."""
    return json.dumps({"icons": dict(sorted(icons.items()))}, indent=2, ensure_ascii=False) + "\n"


def icon_catalog_url(icons: dict[str, str]) -> str:
    """Relative icons catalog URL, versioned by content so updates are noticed."""
    version = hashlib.sha256(icons_json_text(icons).encode("utf-8")).hexdigest()[:12]
    return f"icons.json?v={version}"


def _icon_candidate(payload: dict) -> tuple[str, str]:
    """Icon source candidates for a payload: repo URL and avatar account.

    GitHub sources probe their repo for a bundled icon before falling back to
    the owner avatar. Non-GitHub sources use an author field matching GitHub's
    username shape, only when that GitHub account returns a small avatar.
    """
    match = GITHUB_OWNER.match(payload.get("source") or "")
    if match:
        return f"https://github.com/{match.group(1)}/{match.group(2)}", match.group(1).lower()
    author = (payload.get("author") or "").strip()
    return "", author.lower() if GITHUB_USERNAME.fullmatch(author) else ""


def fill_icons(document: dict, fetch=convert_image_to_data_uri,
               suggest=suggest_icon_source) -> tuple[dict, dict[str, str], dict]:
    """Attach icons to a catalogue document without mutating it.

    Returns (updated document, icons catalog, report). Each payload resolves its
    repo icon first and its GitHub owner avatar second (plus the author-login
    fallback for non-GitHub sources). An icon is keyed by the SHA-256 of its
    data URI, so identical images share one entry. When at least one icon
    exists the document gets a content-versioned icons_url.
    """
    payloads: list[dict] = []
    sources: set[str] = set()
    for original in document.get("payloads", []):
        payload = dict(original)
        payload.pop("icon_key", None)
        repo_url, owner = _icon_candidate(payload)
        if owner:
            sources.add(f"https://github.com/{owner}.png")
        payloads.append((payload, repo_url, owner))

    resolved: dict[str, str] = {}
    repos = sorted({repo for _, repo, _ in payloads if repo})

    def resolve(repo_url: str) -> tuple[str, str]:
        try:
            return repo_url, suggest(repo_url) or ""
        except Exception:
            return repo_url, ""

    if repos:
        with ThreadPoolExecutor(max_workers=min(FETCH_WORKERS, len(repos))) as pool:
            for repo_url, chosen in pool.map(resolve, repos):
                if chosen:
                    resolved[repo_url] = chosen
                    sources.add(chosen)
    uris = icon_sources(sorted(sources), fetch)

    icons: dict[str, str] = {}
    report = {"bundled": 0, "avatar": 0, "skipped": []}
    for payload, repo_url, owner in payloads:
        chosen = resolved.get(repo_url)
        uri = uris.get(chosen) if chosen else None
        kind = "bundled" if uri and chosen and "raw.githubusercontent.com/" in chosen else ""
        if not uri and owner:
            uri = uris.get(f"https://github.com/{owner}.png")
            kind = "avatar" if uri else ""
        if not uri:
            report["skipped"].append(payload.get("id") or payload.get("name") or repo_url or owner)
            continue
        key = hashlib.sha256(uri.encode("ascii")).hexdigest()
        icons[key] = uri
        payload["icon_key"] = key
        report[kind or "avatar"] += 1

    plain_payloads = [p for p, _, _ in payloads]
    icons = dict(sorted(icons.items()))
    if len(icons) > ICON_KEY_LIMIT:
        sys.exit(f"error: {len(icons)} icon keys exceed Payload Manager's limit of {ICON_KEY_LIMIT}")
    updated: dict = {}
    for field, value in document.items():
        if field == "icons_url":
            continue
        if field == "payloads":
            if icons:
                updated["icons_url"] = icon_catalog_url(icons)
            updated["payloads"] = plain_payloads
        else:
            updated[field] = value
    if icons and "icons_url" not in updated:
        updated["icons_url"] = icon_catalog_url(icons)
    report.update({
        "total": len(plain_payloads),
        "with_icon": report["bundled"] + report["avatar"],
        "distinct": len(icons),
        "bytes": len(icons_json_text(icons).encode("utf-8")),
        "max_uri": max((len(uri) for uri in icons.values()), default=0),
        "mimes": dict(sorted(Counter(
            uri.split(";", 1)[0].replace("data:", "") for uri in icons.values()
        ).items())),
    })
    return updated, icons, report


def refresh_icons(settings: Settings, fetch=convert_image_to_data_uri) -> None:
    """Stage icon fill: read payloads.json, write icons.json and re-attach keys."""
    try:
        document = json.loads(settings.catalogue_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        sys.exit(f"error: icons needs a readable {settings.catalogue_file.name}: {exc}")
    updated, icons, report = fill_icons(document, fetch)
    text = icons_json_text(icons)
    if len(text.encode("utf-8")) >= ICON_CATALOG_LIMIT:
        sys.exit(f"error: icons.json is {len(text.encode('utf-8'))} bytes, over "
                 f"Payload Manager's {ICON_CATALOG_LIMIT}-byte catalog limit")
    path = settings.icons_file
    previous = path.read_text(encoding="utf-8") if path.exists() else None
    if previous != text:
        atomic_write_json(path, {"icons": icons})
    atomic_write_json(settings.catalogue_file, updated)
    total = report["total"]
    coverage = 100 * report["with_icon"] / total if total else 0
    mimes = ", ".join(f"{mime} {count}" for mime, count in report["mimes"].items())
    print(f"{path.name}: {'updated' if previous != text else 'unchanged'} "
          f"({report['distinct']} icons, {report['with_icon']}/{total} payloads, {coverage:.1f}%); "
          f"{settings.catalogue_file.name}: {total} records")
    print(f"  sources: bundled {report['bundled']}, avatar {report['avatar']}, "
          f"skipped {len(report['skipped'])}")
    print(f"  data URIs: {mimes or 'none'}; max {report['max_uri']} chars; "
          f"{report['bytes']} bytes")
    if report["skipped"]:
        print(f"  without icon: {', '.join(report['skipped'])}")


# ─── CN proxy view: the same catalogue, downloads through one proxy ──
# Mainland China often cannot reach GitHub release assets. Payload Manager has
# no fallback URL field, so the only lever is a second catalogue whose `url`s
# carry a proxy prefix. The proxy is a third party: two rules keep that
# survivable. Only GitHub release downloads are rewritten (nothing else can be
# proxied), and only entries carrying a SHA-256 are rewritten, because Payload
# Manager verifies the digest on every attempt — an entry without one would turn
# the proxy into an unverifiable middleman. The catalogue stays committed so
# jsDelivr can serve it when Pages itself is unreachable.
#
# The candidates below are probe targets, not a pin: each run keeps the first
# one that streams a real release asset, so a dead or redirecting proxy is
# skipped instead of frozen into the published file. The probe runs on the CI
# runner, so it proves liveness and streaming, not mainland reachability.
#
# Pool history (random-10 probes, 2026-12-06):
#   round 1:  gh-proxy.com 10/10 · ghproxy.net 1/10 · ghfast.top 0/10 · gh.llkk.cc 0/10
#   round 2:  gh-proxy.com 10/10 · ghproxy.net 10/10
#   round 3:  gh-proxy.com 10/10 · ghproxy.net 2/10 · ghfast.top 0/10 · gh.llkk.cc 0/10
#   round 4:  gh-proxy.com 8/10 · ghproxy.net 7/10 · five new candidates 0/10 each
#   round 5:  gh-proxy.com 3/3  · ghproxy.net 0/3
# `ghfast.top` and `gh.llkk.cc` were removed after three dead rounds; the removal
# stands. `ghproxy.net` is flaky (1/10, 10/10, 2/10, 7/10, 0/3) rather than dead,
# so it stays and the majority vote carries it — one bad sample never removes a
# candidate.
# Search-discovered candidates tested the same day, all 0/10, none added:
#   mirror.ghproxy.com, github.moeyy.xyz, gh.api.99988866.xyz, gh.ddlc.top,
#   hub.gitmirror.com
# The community mirror pool ages out fast: a candidate earns a place in this
# tuple only after a probe proves it, never before.

CN_PROXIES = (
    "https://gh-proxy.com/",
    "https://ghproxy.net/",
)
CN_RELEASE_PATH = "/releases/download/"
PROBE_BYTES = 1 << 16
PROBE_TIMEOUT = 20
PROBE_TARGETS = 3
ELF_MAGIC = b"\x7fELF"
# Response types that mean "an error page", never a release asset.
ERROR_TYPES = ("text/", "application/json", "application/xml", "application/xhtml+xml")


def _routable(url: str, checksum: str) -> bool:
    """Only a checksummed GitHub release download can be proxied safely."""
    return (bool(url) and url.startswith("https://github.com/")
            and CN_RELEASE_PATH in url
            and bool(SHA256_HEX.fullmatch(checksum or "")))


def cn_proxy_url(url: str, checksum: str, base: str) -> str:
    """Route a GitHub release download through `base`; anything else stays put."""
    return base.rstrip("/") + "/" + url if _routable(url or "", checksum or "") else (url or "")


def cn_catalogue(document: dict, base: str) -> dict:
    """Derive the CN view without mutating the catalogue it read."""
    payloads = [dict(payload, url=cn_proxy_url(payload.get("url"),
                                               payload.get("checksum"), base))
                for payload in document.get("payloads", [])]
    name = document.get("name") or CATALOGUE_NAME
    return dict(document, name=f"{name} (CN proxy)", payloads=payloads)


def _probe_targets(payloads: list[dict], count: int = PROBE_TARGETS) -> list[str]:
    """Up to `count` routable assets, spread across the catalogue.

    Spread rather than one asset: a single release can be deleted or go private
    while the catalogue still lists it, and a proxy is only trusted if it can
    serve more than that one entry.
    """
    targets = [payload.get("url", "") for payload in payloads
               if _routable(payload.get("url", ""), payload.get("checksum", ""))]
    if count < 2 or len(targets) <= count:
        return targets[:count]
    picks = [targets[round(i * (len(targets) - 1) / (count - 1))] for i in range(count)]
    return list(dict.fromkeys(picks))


def probe_proxy(base: str, url: str, timeout: int = PROBE_TIMEOUT) -> float | None:
    """Seconds to stream the first PROBE_BYTES through `base`, or None.

    Trust nothing until the bytes look like the asset: a proxy that jumps to
    another host (the client would then fetch from GitHub directly), downgrades
    to http, or answers with an error page is not serving payloads. Every
    catalogue entry is an `.elf`, so its magic is checked outright.
    """
    started = time.monotonic()
    deadline = started + timeout
    try:
        request = urllib.request.Request(
            base.rstrip("/") + "/" + url,
            headers={"Range": f"bytes=0-{PROBE_BYTES - 1}",
                     "User-Agent": "ps5-payloads-atlas/1.0"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.status
            final = urllib.parse.urlparse(response.geturl())
            content_type = (response.headers.get("Content-Type") or "").lower()
            chunks, received = [], 0
            while received < PROBE_BYTES:
                # `read` blocks until it fills the requested size, so the
                # deadline would never fire on a trickling proxy. `read1`
                # returns whatever one socket read yields, bounding each wait
                # by the socket timeout.
                if time.monotonic() > deadline:
                    return None
                chunk = response.read1(min(65536, PROBE_BYTES - received))
                if not chunk:
                    break
                chunks.append(chunk)
                received += len(chunk)
    except Exception:
        return None
    if status not in (200, 206) or final.scheme != "https":
        return None
    if final.netloc != urllib.parse.urlparse(base).netloc:
        return None
    body = b"".join(chunks)
    if not body or any(content_type.startswith(kind) for kind in ERROR_TYPES):
        return None
    if body.lstrip(b"\xef\xbb\xbf \t\r\n")[:1] in (b"<", b"{"):
        return None
    if url.lower().endswith(".elf") and not body.startswith(ELF_MAGIC):
        return None
    return time.monotonic() - started


def choose_proxy(payloads: list[dict], candidates: tuple[str, ...] = CN_PROXIES,
                 probe=probe_proxy) -> str | None:
    """First candidate that serves every probe target, else a majority.

    Order is the stated preference; runner-side latency is not mainland
    latency, so it is logged but never used to rank. One transient failure out
    of three should not demote a working proxy, hence the majority fallback;
    a candidate that serves none is never chosen.
    """
    targets = _probe_targets(payloads)
    if not targets or not candidates:
        print("::warning::mirror: no checksummed GitHub release entries to probe")
        return None
    with ThreadPoolExecutor(max_workers=min(8, len(candidates) * len(targets))) as pool:
        futures = {(base, index): pool.submit(probe, base, target)
                   for base in candidates for index, target in enumerate(targets)}
        timings = {key: future.result() for key, future in futures.items()}
    passes = {}
    for base in candidates:
        served = sum(timings[(base, index)] is not None for index in range(len(targets)))
        passes[base] = served
        print(f"proxy {urllib.parse.urlparse(base).netloc}: "
              f"{served}/{len(targets)} targets served")
    for base in candidates:
        if passes[base] == len(targets):
            return base
    needed = len(targets) // 2 + 1
    for base in candidates:
        if passes[base] >= needed:
            print(f"::warning::mirror: no proxy served every target; "
                  f"falling back to {urllib.parse.urlparse(base).netloc}")
            return base
    return None


def write_cn_catalogue(settings: Settings, base: str) -> None:
    """Write the CN view for `base`; a no-op when it already matches."""
    document = json.loads(settings.catalogue_file.read_text(encoding="utf-8"))
    mirror = cn_catalogue(document, base)
    path = settings.cn_catalogue_file
    if path.exists():
        try:
            if json.loads(path.read_text(encoding="utf-8")) == mirror:
                print(f"{path.name}: unchanged ({len(mirror['payloads'])} rows)")
                return
        except (OSError, ValueError):
            pass  # an unreadable snapshot is simply rewritten
    atomic_write_json(path, mirror)
    routed = sum(1 for payload in mirror["payloads"]
                 if payload["url"].startswith(base))
    print(f"{path.name}: updated ({len(mirror['payloads'])} rows, {routed} through "
          f"{urllib.parse.urlparse(base).netloc})")


# ─── site: the browse page -------------------------------------------
# Packaging is pure: the page is a static shell that fetches the sibling
# payloads.json and icons.json at runtime, so the published catalogue stays
# the one source of data and the page never repeats the README prose.

PAGE_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" type="image/svg+xml" href="icon.svg">
<title>PS5 Payloads Atlas</title>
<style>
:root {
  --bg: #ffffff;
  --surface: #eef0f4;
  --surface-deep: #e6e9ef;
  --surface-raised: #ffffff;
  --hero-glow: rgba(0, 0, 0, .10);
  --ink: #1d1d1f;
  --muted: #626267;
  --hairline: rgba(0, 0, 0, .1);
  --accent: #0071e3;
  --accent-hover: #0066cc;
  --link: #0066cc;
  --nav-bg: rgba(251, 251, 253, .5);
  --chip-bg: rgba(0, 0, 0, .04);
  --focus: #0071e3;
}
html[data-theme="dark"] .nav { box-shadow: inset 0 1px 0 rgba(255, 255, 255, .12), 0 8px 24px rgba(0, 0, 0, .45); }
html[data-theme="dark"] {
  --bg: #000000;
  --surface: #111111;
  --surface-deep: #0b0b0c;
  --surface-raised: #1d1d1f;
  --hero-glow: rgba(255, 255, 255, .10);
  --ink: #f5f5f7;
  --muted: #a1a1a6;
  --hairline: rgba(255, 255, 255, .12);
  --accent: #0071e3;
  --accent-hover: #0077ed;
  --link: #2997ff;
  --nav-bg: rgba(22, 22, 23, .5);
  --chip-bg: rgba(255, 255, 255, .1);
  --focus: #2997ff;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) .nav { box-shadow: inset 0 1px 0 rgba(255, 255, 255, .12), 0 8px 24px rgba(0, 0, 0, .45); }
  :root:not([data-theme="light"]) {
    --bg: #000000;
    --surface: #111111;
    --surface-deep: #0b0b0c;
    --surface-raised: #1d1d1f;
    --hero-glow: rgba(255, 255, 255, .10);
    --ink: #f5f5f7;
    --muted: #a1a1a6;
    --hairline: rgba(255, 255, 255, .12);
    --accent: #0071e3;
    --accent-hover: #0077ed;
    --link: #2997ff;
    --nav-bg: rgba(22, 22, 23, .5);
    --chip-bg: rgba(255, 255, 255, .1);
    --focus: #2997ff;
  }
}
* { box-sizing: border-box; }
::selection { background: rgba(0, 113, 227, .22); }
html { color-scheme: light dark; scroll-behavior: smooth; }
body {
  margin: 0; background: var(--bg); color: var(--ink);
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", "Helvetica Neue", Helvetica, Arial, sans-serif;
  font-size: 16px; line-height: 1.47; font-weight: 400;
  letter-spacing: -0.02em;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  font-variant-numeric: tabular-nums;
}
a { color: var(--link); text-decoration: none; }
a:hover { text-decoration: underline; }
:focus-visible { outline: 2px solid var(--focus); outline-offset: 3px; border-radius: 8px; }
button, input { font: inherit; color: inherit; letter-spacing: inherit; }
code { font-family: ui-monospace, "SF Mono", Menlo, monospace; letter-spacing: -0.01em; }

.nav {
  position: sticky; top: 0; z-index: 20;
  background: var(--nav-bg);
  -webkit-backdrop-filter: saturate(180%) blur(16px);
  backdrop-filter: saturate(180%) blur(16px);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, .6), 0 8px 24px rgba(0, 0, 0, .08);
  border-bottom: 1px solid var(--hairline);
}
.nav-inner {
  max-width: 1024px; margin: 0 auto; height: 52px; padding: 0 clamp(5px, 2.2vw, 24px);
  display: flex; align-items: center; justify-content: space-between;
}
.nav-brand { display: inline-flex; align-items: center; gap: 8px; font-weight: 600; font-size: clamp(11px, calc(1vw + 8px), 15px); color: var(--ink); letter-spacing: -0.01em; white-space: nowrap; }
.nav-brand:hover { text-decoration: none; opacity: .8; }
.brand-mark { display: inline-grid; place-items: center; width: 22px; height: 22px; flex: 0 0 auto; }
.brand-mark img { width: 22px; height: 22px; display: block; }
.nav-links { display: flex; align-items: center; gap: clamp(5px, 2vw, 26px); font-size: clamp(10px, calc(1.2vw + 6.8px), 12px); letter-spacing: -0.01em; white-space: nowrap; }
.nav-links a { color: var(--ink); opacity: .85; }
.nav-links a:hover { opacity: 1; color: var(--link); text-decoration: none; }
.nav-suggest { display: inline-flex; align-items: center; gap: clamp(3px, calc(0.4vw + 2px), 5px); }
.nav-suggest svg { width: clamp(12px, calc(0.5vw + 8.5px), 14px); height: clamp(12px, calc(0.5vw + 8.5px), 14px); flex: 0 0 auto; }
.theme-toggle { position: relative; display: inline-flex; align-items: center; justify-content: center; width: clamp(26px, 8vw, 34px); height: 28px; border: 0; border-radius: 8px; background: transparent; color: var(--muted); cursor: pointer; }
.theme-toggle:hover { color: var(--link); background: var(--chip-bg); }
.theme-toggle > svg { width: 15px; height: 15px; display: none; }
html:not([data-theme]) .theme-toggle > .icon-auto,
html[data-theme="light"] .theme-toggle > .icon-sun,
html[data-theme="dark"] .theme-toggle > .icon-moon { display: block; }
.theme-badge { position: absolute; right: 2px; bottom: 2px; display: none; align-items: center; justify-content: center; width: 12px; height: 12px; border-radius: 50%; background: var(--surface-raised); color: inherit; border: 1px solid var(--hairline); }
.theme-badge svg { width: 8px; height: 8px; display: none; }
html:not([data-theme]) .theme-badge { display: inline-flex; }
@media (prefers-color-scheme: dark) {
  :root:not([data-theme]) .theme-badge .icon-moon { display: block; }
}
@media (prefers-color-scheme: light) {
  :root:not([data-theme]) .theme-badge .icon-sun { display: block; }
}
.nav-cta { display: inline-flex; align-items: center; gap: clamp(3px, calc(0.4vw + 1.5px), 6px); background: var(--accent); color: #fff !important; padding: clamp(4px, calc(0.4vw + 2.5px), 5px) clamp(6px, calc(1vw + 2.8px), 12px); border-radius: 10px; font-weight: 500; }
.nav-cta svg { width: clamp(12px, calc(0.5vw + 8.5px), 14px); height: clamp(12px, calc(0.5vw + 8.5px), 14px); }
.nav-cta:hover { background: var(--accent-hover); }

.hero {
  padding: 76px 24px 62px; text-align: center;
  background: radial-gradient(1100px 480px at 50% -18%, var(--hero-glow), transparent 72%), var(--bg);
}
.hero .eyebrow {
  display: inline-flex; align-items: center; gap: 8px;
  margin: 0 0 16px; font-size: 13px; font-weight: 700; letter-spacing: .09em; text-transform: uppercase; color: var(--accent);
}
.hero h1 {
  margin: 0 auto 14px; max-width: 920px;
  font-size: clamp(42px, 6.4vw, 76px); line-height: 1.05; font-weight: 700; letter-spacing: -0.03em;
}
.hero .sub {
  margin: 0 auto 24px; max-width: 640px; text-wrap: balance;
  font-size: clamp(19px, 2.2vw, 25px); line-height: 1.3; font-weight: 500; letter-spacing: -0.018em; color: var(--muted);
}
.hero-meta { display: inline-flex; flex-wrap: wrap; justify-content: center; align-items: center; gap: 6px 18px; font-size: 14px; color: var(--muted); }
.hero-meta strong { color: var(--ink); font-weight: 600; }
.hero-meta .hero-stat { display: inline-flex; align-items: baseline; gap: 4px; white-space: nowrap; }
.hero-actions { display: flex; flex-wrap: wrap; justify-content: center; gap: 12px 22px; margin-top: 24px; }
.hero-browse { display: inline-flex; align-items: center; gap: 6px; font-size: 15px; font-weight: 500; color: var(--link); }
.hero-browse svg { width: 14px; height: 14px; animation: arrow-nudge 2s ease-in-out infinite; }
.hero-browse:hover { text-decoration: none; }
@keyframes arrow-nudge {
  0%, 4% { transform: translateY(0); }
  10% { transform: translateY(4px); }
  16% { transform: translateY(0); }
  22% { transform: translateY(4px); }
  28%, 100% { transform: translateY(0); }
}

.sources-band { background: linear-gradient(180deg, var(--surface) 0%, var(--surface-deep) 100%); padding: 64px 24px; }
.band-inner { max-width: 860px; margin: 0 auto; }
.band-head { text-align: center; margin-bottom: 30px; }
.band-head h2 { margin: 0; font-size: clamp(28px, 3.8vw, 44px); line-height: 1.1; letter-spacing: -0.025em; font-weight: 700; }

.segmented { display: flex; justify-content: center; margin: 0 auto 24px; }
.seg-control { display: inline-flex; padding: 3px; border-radius: 12px; background: var(--chip-bg); }
.seg-btn {
  border: 0; background: transparent; padding: 8px 22px; border-radius: 9px;
  font-size: 14px; font-weight: 500; cursor: pointer; color: var(--muted);
  transition: background-color 200ms ease, color 200ms ease, box-shadow 200ms ease;
}
.seg-btn[aria-pressed="true"] {
  background: var(--surface-raised); color: var(--ink);
  box-shadow: 0 1px 3px rgba(0, 0, 0, .1), 0 1px 2px rgba(0, 0, 0, .06);
}

.source-card { padding: 0 30px 8px; text-align: center; }
.source-card h3 { margin: 0 0 4px; font-size: 20px; font-weight: 600; letter-spacing: -0.018em; }
.source-card .desc { margin: 0 0 18px; font-size: 14px; color: var(--muted); }
.url-pill {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  background: var(--surface-raised); border: 1px solid var(--hairline); border-radius: 12px;
  padding: 10px 10px 10px 16px; margin: 0 auto 18px; text-align: left;
}
.url-pill code { font-size: 13px; line-height: 1.45; overflow-wrap: anywhere; color: var(--ink); }
.icon-btn {
  flex: 0 0 auto; width: 36px; height: 36px; border-radius: 8px; border: 0; cursor: pointer;
  background: var(--chip-bg); color: var(--ink); display: grid; place-items: center;
  transition: transform 120ms ease, background-color 200ms ease;
}
.icon-btn:hover { background: rgba(0, 113, 227, .12); color: var(--accent); }
.icon-btn:active { transform: scale(.94); }
.icon-btn svg { width: 16px; height: 16px; }
.pill-row { display: flex; justify-content: center; gap: 18px; flex-wrap: wrap; align-items: center; }
.btn-blue {
  display: inline-flex; align-items: center; gap: 6px; background: var(--accent); color: #fff;
  border: 0; border-radius: 980px; padding: 9px 18px; font-size: 14px; font-weight: 500; cursor: pointer;
  text-decoration: none; transition: background-color 180ms ease, transform 120ms ease;
}
.btn-blue:hover { background: var(--accent-hover); text-decoration: none; color: #fff; }
.btn-blue:active { transform: scale(.98); }
.btn-outline {
  display: inline-flex; align-items: center; gap: 6px; border-radius: 10px; padding: 8px 16px; font-size: 14px; font-weight: 500;
  text-decoration: none; color: var(--link); box-shadow: inset 0 0 0 1px rgba(0, 113, 227, .35);
}
.btn-outline:hover { background: rgba(0, 113, 227, .06); text-decoration: none; }

.steps { max-width: 720px; margin: 0 auto 28px; padding: 2px 8px 2px 22px; font-size: 15px; line-height: 1.6; color: var(--muted); }
.steps li { padding-left: 4px; }
.steps li::marker { color: var(--accent); font-weight: 700; }
.steps li + li { margin-top: 6px; }
.steps strong { color: var(--ink); font-weight: 600; }
.howto-note { text-align: center; margin: 16px 0 0; font-size: 13px; color: var(--muted); }

.catalogue { padding: 64px 24px 72px; background: var(--bg); }
.cat-inner { max-width: 1024px; margin: 0 auto; }
.cat-head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 10px; margin-bottom: 22px; }
.cat-head h2 { margin: 0; font-size: clamp(28px, 3.4vw, 40px); font-weight: 700; letter-spacing: -0.025em; }
.cat-head .count { color: var(--muted); font-size: 14px; }
.cat-head .count strong { color: var(--ink); font-weight: 600; }
.cat-head .freshness { width: 100%; margin-top: -4px; font-size: 13px; color: var(--muted); }
.cat-head .freshness strong { color: var(--ink); font-weight: 600; }
#top, #how-to-use, #catalogue { scroll-margin-top: 53px; }

.search-bar { position: relative; margin-bottom: 16px; }
.search-bar svg { position: absolute; left: 16px; top: 50%; transform: translateY(-50%); width: 16px; height: 16px; color: var(--muted); pointer-events: none; }
#search {
  width: 100%; height: 44px; border: 0; border-radius: 12px; background: var(--surface);
  padding: 0 44px 0 40px; font-size: 15px; outline: none;
  transition: box-shadow 180ms ease;
}
#search::placeholder { color: var(--muted); }
#search:focus { box-shadow: 0 0 0 4px rgba(0, 113, 227, .24); }
.chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 18px; }
.chip {
  border: 0; border-radius: 9px; background: var(--surface); padding: 5px 11px;
  font-size: 13px; font-weight: 500; color: var(--ink); cursor: pointer;
  transition: background-color 180ms ease, color 180ms ease, transform 120ms ease;
}
.chip:hover { background: var(--chip-bg); }
.chip:active { transform: scale(.97); }
.chip[aria-pressed="true"] { background: var(--accent); color: #fff; }
.chip span { opacity: .65; margin-left: 3px; font-size: 11px; }

.list {
  background: var(--surface); border-radius: 16px; overflow: hidden;
  padding: 0 4px;
  box-shadow: 0 24px 48px -30px rgba(0, 0, 0, .24);
}
.list-head {
  display: grid; grid-template-columns: 44px minmax(0, 1fr) 152px 138px 164px 26px;
  gap: 14px; padding: 12px 20px 10px; font-size: 12px; font-weight: 600; color: var(--muted);
  border-bottom: 1px solid var(--hairline);
}
.list-head button[data-sort="name"] { grid-column: 1 / 3; }
.list-head button[data-sort="last_update"] { justify-content: flex-end; }
.list-head button { display: inline-flex; align-items: center; gap: 5px; background: none; border: 0; padding: 0; text-align: left; font: inherit; color: inherit; cursor: pointer; }
.list-head button:hover { color: var(--ink); }
.list-head button[aria-sort] { color: var(--ink); }
.sort-arrow { font-size: 10px; color: var(--accent); }
.rows { }
.item { border-bottom: 1px solid var(--hairline); }
.item:last-child { border-bottom: 0; }
.row {
  display: grid; grid-template-columns: 44px minmax(0, 1fr) 152px 138px 164px 26px;
  gap: 14px; align-items: center; padding: 10px 20px; cursor: pointer;
  width: 100%; background: transparent; border: 0; text-align: left;
  transition: background-color 150ms ease;
}
.row:hover { background: rgba(0, 113, 227, .045); }
.row[aria-expanded="true"] { background: rgba(0, 113, 227, .06); }
.r-meta { display: contents; }
.r-icon {
  grid-column: 1; grid-row: 1; align-self: stretch; justify-self: stretch;
  width: 100%; height: 100%; min-height: 44px; aspect-ratio: 1; border-radius: 10px; overflow: hidden;
  background: var(--surface-raised); display: grid; place-items: center; font-weight: 600; font-size: 16px; color: var(--muted);
}
.r-icon img { width: 100%; height: 100%; object-fit: cover; display: block; }
.r-text { grid-column: 2; grid-row: 1; min-width: 0; min-height: 44px; display: flex; align-items: center; gap: 8px; padding-right: 22px; }
.r-name { font-size: 16px; font-weight: 700; letter-spacing: -0.015em; flex: 0 1 auto; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.r-sub { font-size: 12px; color: var(--muted); flex: 0 0 auto; white-space: nowrap; }
.r-sub strong { font-weight: 700; }
.r-author { grid-column: 3; grid-row: 1; font-size: 12.5px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; text-align: left; }
.r-cat { grid-column: 4; grid-row: 1; font-size: 12.5px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.r-date { grid-column: 5; grid-row: 1; font-size: 12px; color: var(--muted); white-space: nowrap; text-align: right; }
.r-chev { grid-column: 6; grid-row: 1; color: var(--muted); display: grid; place-items: center; }
.r-chev svg { width: 12px; height: 12px; transition: transform 180ms ease; }
.row[aria-expanded="true"] .r-chev svg { transform: rotate(90deg); color: var(--accent); }

.expand { padding: 2px 20px 16px 78px; background: rgba(0, 113, 227, .03); }
.expand-desc { margin: 4px 0 12px; font-size: 13.5px; color: var(--ink); max-width: 70ch; }
.expand-groups { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px 24px; margin-bottom: 14px; }
.expand-group-title { font-size: 11px; font-weight: 700; letter-spacing: .04em; text-transform: uppercase; color: var(--muted); margin-bottom: 6px; }
.expand-rows { display: grid; gap: 4px; }
.expand-row { display: grid; grid-template-columns: 68px minmax(0, 1fr); gap: 8px; align-items: baseline; font-size: 12px; color: var(--muted); }
.expand-key { font-weight: 600; }
.expand-val { font-size: 11.5px; color: var(--ink); overflow-wrap: anywhere; }
.expand-actions { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }
.expand-actions .btn-blue { padding: 6px 14px; font-size: 13px; }
.expand-actions .btn-outline { padding: 5px 13px; font-size: 13px; }

.state { text-align: center; color: var(--muted); padding: 40px 20px; font-size: 15px; background: var(--surface); border-radius: 16px; }
[hidden] { display: none !important; }

.foot { background: linear-gradient(180deg, var(--surface) 0%, var(--surface-deep) 100%); padding: 14px 24px 16px; font-size: 12px; color: var(--muted); }
.foot-inner { max-width: 1024px; margin: 0 auto; display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px 24px; }
.foot a { color: var(--ink); opacity: .75; }

@media (max-width: 760px) {
  .brand-mark { display: none; }
  .hero { padding: 48px 16px 44px; }
  .hero h1 { font-size: clamp(34px, 10.2vw, 42px); }
  .sources-band, .catalogue { padding: 48px 14px; }
  .source-card { padding: 0 4px 8px; }
  .url-pill { flex-wrap: wrap; padding: 12px; }
  .url-pill code { flex: 1 1 200px; }
  /* Header: four sort buttons split evenly on one line.
     Row: line 1 = icon + Payload (name + version/file), line 2 = three equal
     metadata columns (Author | Category | Updated) + chevron, no pixel indent. */
  .list-head { grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; padding: 10px 12px; font-size: 11px; }
  .list-head button[data-sort="name"] { grid-column: auto; }
  .list-head button[data-sort="last_update"] { justify-content: flex-end; text-align: right; }
  .list-head > span { display: none; }
  /* Fixed 22px + 22px rows; icon spans both for a 44px square. */
  .row { grid-template-columns: 44px minmax(0, 1fr) 20px; grid-template-rows: 22px 22px; gap: 0 8px; padding: 11px 12px; align-items: stretch; }
  .r-icon { grid-column: 1; grid-row: 1 / 3; align-self: center; justify-self: start; width: 44px; height: 44px; border-radius: 10px; font-size: 18px; }
  .r-icon img { width: 44px; height: 44px; }
  .r-text { grid-column: 2; grid-row: 1; display: flex; align-items: center; gap: 6px; height: 22px; min-height: 22px; min-width: 0; padding-right: 0; }
  .r-meta { grid-column: 2 / -1; grid-row: 2; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; height: 22px; align-items: center; }
  .r-author, .r-cat, .r-date { grid-row: 1; font-size: 11px; }
  .r-author { grid-column: 1; text-align: left; }
  .r-cat { grid-column: 2; }
  .r-date { grid-column: 3; text-align: right; }
  .r-chev { grid-column: 3; grid-row: 1; align-self: center; }
  .r-name { font-size: 14px; line-height: 22px; flex: 0 1 auto; min-width: 0; text-align: left; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .r-sub { font-size: 11px; line-height: 22px; }
  .steps { padding: 2px 4px 2px 22px; }
  .expand { padding: 2px 12px 14px; }
  .expand-groups { grid-template-columns: 1fr; gap: 14px; }
  .expand-row { grid-template-columns: 64px minmax(0, 1fr); }
  .expand-val { word-break: break-all; }
  .expand-actions .btn-blue, .expand-actions .btn-outline { width: auto; }
}
@media (prefers-reduced-motion: reduce) {
  * { transition: none !important; animation: none !important; scroll-behavior: auto !important; }
}
#top.hero { padding: 58px 24px 58px; }
.hero-grid { max-width: 1060px; margin: 0 auto; display: grid; grid-template-columns: 1fr; gap: 10px; justify-items: center; text-align: center; }
.hero-copy { text-align: center; }
.hero-copy .eyebrow { margin: 0 0 18px; white-space: nowrap; }
.hero-copy h1 { margin: 0 0 18px; max-width: none; font-size: clamp(33px, calc(11.7vw - 4px), 68px); text-align: center; white-space: nowrap; }
.hero-copy .sub { margin: 0 auto 22px; max-width: none; text-align: center; white-space: nowrap; font-size: clamp(10px, calc(3.45vw - 1px), 25px); }
.hero-copy .hero-meta { justify-content: center; flex-wrap: nowrap; white-space: nowrap; gap: 6px 10px; font-size: clamp(11px, 3.25vw, 14px); }
.hero-copy .hero-actions { justify-content: center; flex-wrap: nowrap; white-space: nowrap; gap: 12px clamp(10px, 3vw, 22px); }
.hero-copy .btn-blue, .hero-copy .hero-browse { white-space: nowrap; }
.hero-visual { position: relative; width: 100%; max-width: 860px; aspect-ratio: 14 / 9; height: auto; min-width: 0; margin: 0 auto; }
.hero-visual::before { content: ""; position: absolute; inset: 8% 4%; background: radial-gradient(closest-side, rgba(0, 113, 227, .13), transparent 72%); pointer-events: none; }
.hero-visual::after { content: ""; position: absolute; left: 24%; right: 24%; bottom: 6%; height: 30px; background: radial-gradient(ellipse at center, rgba(0, 0, 0, .22), transparent 70%); filter: blur(5px); pointer-events: none; }
.hero-visual canvas { position: relative; z-index: 1; display: block; width: 100%; height: 100%; }
@media (max-width: 820px) {
  #top.hero { padding: 40px 16px 36px; }
  .hero-grid { grid-template-columns: 1fr; gap: 10px; text-align: center; }
  .hero-copy { text-align: center; }
  .hero-copy h1, .hero-copy .sub { text-align: center; margin-left: auto; margin-right: auto; }
  .hero-copy .hero-meta, .hero-copy .hero-actions { justify-content: center; }
  .hero-visual { width: min(100vw, 860px); max-width: none; margin-left: calc((100% - min(100vw, 860px)) / 2); }
}

.logo-ghost { position: absolute; left: 50%; top: 50%; width: 148px; height: 148px; margin: -74px 0 0 -74px; z-index: 2; pointer-events: none; filter: drop-shadow(0 16px 26px rgba(0, 0, 0, .22)); will-change: opacity; }
html[data-theme="dark"] .hero-visual::after { background: radial-gradient(ellipse at center, rgba(41, 151, 255, .22), transparent 70%); }
html[data-theme="dark"] .logo-ghost { filter: drop-shadow(0 16px 28px rgba(41, 151, 255, .24)); }
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) .hero-visual::after { background: radial-gradient(ellipse at center, rgba(41, 151, 255, .22), transparent 70%); }
  :root:not([data-theme="light"]) .logo-ghost { filter: drop-shadow(0 16px 28px rgba(41, 151, 255, .24)); }
}
.hero-visual canvas { opacity: 0; }
.pin-card { position: absolute; left: 0; top: 0; z-index: 3; display: flex; align-items: center; gap: 10px; padding: 8px 14px 8px 8px; border-radius: 14px; background: var(--surface-raised); border: 1px solid var(--hairline); box-shadow: 0 12px 30px -10px rgba(0, 0, 0, .32), 0 2px 6px rgba(0, 0, 0, .08); color: var(--ink); opacity: 0; transform: translate(-50%, calc(-100% - 18px)) scale(.76); transform-origin: 50% 100%; transition: opacity 140ms ease, transform 300ms cubic-bezier(.34, 1.45, .64, 1); pointer-events: none; white-space: nowrap; }
.pin-card::after { content: ""; position: absolute; left: 50%; bottom: -6px; width: 11px; height: 11px; background: var(--surface-raised); border-right: 1px solid var(--hairline); border-bottom: 1px solid var(--hairline); transform: translateX(-50%) rotate(45deg); border-bottom-right-radius: 2px; }
.pin-card.visible { opacity: 1; transform: translate(-50%, calc(-100% - 18px)) scale(1); }
.pin-card.below { transform: translate(-50%, 18px) scale(.76); transform-origin: 50% 0; }
.pin-card.below.visible { transform: translate(-50%, 18px) scale(1); }
.pin-card.below::after { bottom: auto; top: -6px; border: 0; border-left: 1px solid var(--hairline); border-top: 1px solid var(--hairline); border-radius: 0; border-top-left-radius: 2px; }
.pin-icon { width: 34px; height: 34px; border-radius: 9px; overflow: hidden; background: var(--surface); flex: 0 0 auto; display: block; }
.pin-icon img { width: 100%; height: 100%; object-fit: cover; display: block; }
.pin-text { display: flex; flex-direction: column; gap: 1px; text-align: left; }
.pin-name { font-size: 13px; font-weight: 600; letter-spacing: -.01em; line-height: 1.25; }
.pin-meta { font-size: 11px; color: var(--muted); line-height: 1.25; }
</style>
<script>
(function() {
  try {
    const t = localStorage.getItem('theme');
    if (t === 'light' || t === 'dark') document.documentElement.dataset.theme = t;
  } catch (_) {}
})();
if ('scrollRestoration' in history) history.scrollRestoration = 'manual';
if (location.hash) history.replaceState(null, '', location.pathname + location.search);
</script>
</head>
<body>
<nav class="nav" aria-label="Primary">
  <div class="nav-inner">
    <a class="nav-brand" href="#top"><span class="brand-mark" aria-hidden="true"><img src="icon.svg" alt=""></span>PS5 Payloads Atlas</a>
    <div class="nav-links">
      <a class="nav-suggest" href="https://github.com/lucaszhongsj/ps5-payloads-atlas/issues/new?template=1-suggest-repo.yml"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>Suggest a repo</a>
      <a class="nav-cta" href="https://github.com/lucaszhongsj/ps5-payloads-atlas"><svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 .5C5.65.5.5 5.65.5 12c0 5.09 3.29 9.4 7.86 10.92.58.11.79-.25.79-.56 0-.28-.01-1.02-.02-2-3.2.7-3.88-1.54-3.88-1.54-.52-1.33-1.28-1.68-1.28-1.68-1.04-.71.08-.7.08-.7 1.15.08 1.76 1.18 1.76 1.18 1.03 1.75 2.69 1.25 3.34.95.1-.74.4-1.25.73-1.54-2.55-.29-5.24-1.28-5.24-5.68 0-1.26.45-2.29 1.18-3.09-.12-.29-.51-1.46.11-3.05 0 0 .97-.31 3.17 1.18a11.04 11.04 0 0 1 5.78 0c2.2-1.49 3.16-1.18 3.16-1.18.63 1.59.24 2.76.12 3.05.73.8 1.18 1.83 1.18 3.09 0 4.41-2.69 5.38-5.25 5.67.41.35.78 1.05.78 2.12 0 1.53-.01 2.76-.01 3.14 0 .31.21.68.8.56A11.51 11.51 0 0 0 23.5 12C23.5 5.65 18.35.5 12 .5z"/></svg>GitHub</a>
      <button type="button" id="theme-toggle" class="theme-toggle" aria-label="Color theme" title="Color theme">
        <svg class="icon-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/></svg>
        <svg class="icon-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>
        <svg class="icon-auto" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8M12 17v4"/></svg>
        <span class="theme-badge" aria-hidden="true">
          <svg class="icon-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/></svg>
          <svg class="icon-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>
        </span>
      </button>
    </div>
  </div>
</nav>

<header class="hero" id="top">
  <div class="hero-grid">
    <div class="hero-copy">
      <p class="eyebrow">PS5 Jailbreak Community</p>
      <h1>PS5 Payloads Atlas</h1>
      <p class="sub">One link. Every PS5 payload. Straight from their authors.</p>
      <div class="hero-meta" id="hero-meta">Loading catalogue…</div>
      <div class="hero-actions">
        <a class="btn-blue" href="#how-to-use">How to use</a>
        <a class="hero-browse" href="#catalogue">Browse the catalogue <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="6 9 12 15 18 9"/></svg></a>
      </div>
    </div>
    <div class="hero-visual" aria-hidden="true">
      <img class="logo-ghost" src="icon.svg" alt="">
      <canvas id="atlas3d"></canvas>
      <div class="pin-card" id="pin-card"><span class="pin-icon"><img id="pin-icon" alt=""></span><span class="pin-text"><span class="pin-name" id="pin-name"></span><span class="pin-meta" id="pin-meta"></span></span></div>
    </div>
  </div>
</header>

<section class="sources-band" id="how-to-use">
  <div class="band-inner">
    <div class="band-head">
      <h2>Add to Payload Manager in 2 steps</h2>
    </div>
    <ol class="steps">
      <li>Copy the Direct source URL below. Users in mainland China with slow access can switch to the Mirror.</li>
      <li>In Payload Manager: <strong>Settings → Manage Sources → Add Source</strong>, then paste it.</li>
    </ol>
    <div class="segmented">
      <div class="seg-control" role="group" aria-label="Choose source">
        <button type="button" class="seg-btn" data-tab="main" aria-pressed="true">Direct</button>
        <button type="button" class="seg-btn" data-tab="cn" aria-pressed="false">Mirror</button>
      </div>
    </div>
    <div class="source-card" id="card-main">
      <h3>Direct Source</h3>
      <p class="desc">Served directly from GitHub, synced with upstream every 6 hours.</p>
      <div class="url-pill">
        <code>https://lucaszhongsj.github.io/ps5-payloads-atlas/payloads.json</code>
        <button type="button" class="icon-btn" data-copy="https://lucaszhongsj.github.io/ps5-payloads-atlas/payloads.json" aria-label="Copy standard source URL" title="Copy">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="12" height="12" rx="2.5"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
        </button>
      </div>
      <div class="pill-row">
        <button type="button" class="btn-blue" data-copy="https://lucaszhongsj.github.io/ps5-payloads-atlas/payloads.json">Copy Source URL</button>
        <a class="btn-outline" href="payloads.json" target="_blank" rel="noopener noreferrer">Open payloads.json</a>
      </div>
    </div>
    <div class="source-card" id="card-cn" hidden>
      <h3>Mainland China Mirror</h3>
      <p class="desc">The same catalogue via jsDelivr, with release downloads routed through a public proxy. May lag up to 12 hours.</p>
      <div class="url-pill">
        <code>https://cdn.jsdelivr.net/gh/lucaszhongsj/ps5-payloads-atlas@main/payloads-cn.json</code>
        <button type="button" class="icon-btn" data-copy="https://cdn.jsdelivr.net/gh/lucaszhongsj/ps5-payloads-atlas@main/payloads-cn.json" aria-label="Copy mirror URL" title="Copy">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="12" height="12" rx="2.5"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
        </button>
      </div>
      <div class="pill-row">
        <button type="button" class="btn-blue" data-copy="https://cdn.jsdelivr.net/gh/lucaszhongsj/ps5-payloads-atlas@main/payloads-cn.json">Copy Mirror URL</button>
        <a class="btn-outline" href="payloads-cn.json" target="_blank" rel="noopener noreferrer">Open payloads-cn.json</a>
      </div>
    </div>
    <p class="howto-note">List stays empty? Enable third-party payload repositories in Payload Manager Settings, then refresh the source.</p>
  </div>
</section>

<section class="catalogue" id="catalogue">
  <div class="cat-inner">
    <div class="cat-head">
      <h2>Catalogue</h2>
      <span class="count" id="count" aria-live="polite">Loading…</span>
      <span class="freshness" id="freshness"></span>
    </div>
    <div class="search-bar">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><line x1="16.5" y1="16.5" x2="21" y2="21"/></svg>
      <input id="search" type="search" placeholder="Search name, author, repository or description" aria-label="Search payloads" autocomplete="off">
    </div>
    <div class="chips" id="filters" role="group" aria-label="Filter by category"></div>
    <div id="error" class="state" hidden></div>
    <div id="list-wrap" class="list" hidden>
      <div class="list-head">
        <button type="button" data-sort="name">Payload</button>
        <button type="button" data-sort="author">Author</button>
        <button type="button" data-sort="category">Category</button>
        <button type="button" data-sort="last_update">Updated</button>
        <span></span>
      </div>
      <div id="rows"></div>
    </div>
    <div id="empty" class="state" hidden>No payloads match your filter. Try another keyword or category.</div>
  </div>
</section>

<footer class="foot">
  <div class="foot-inner">
    <span>Catalogue data is MIT licensed. Each payload belongs to its author and keeps its upstream license.</span>
    <span>© <span id="year"></span> <a href="https://github.com/lucaszhongsj" target="_blank" rel="noopener noreferrer">lucaszhongsj</a></span>
  </div>
</footer>

<script>
const themeToggle = document.getElementById('theme-toggle');
const themeOrder = ['auto', 'dark', 'light'];
const themeNames = { auto: 'Auto (follow device)', dark: 'Dark', light: 'Light' };
function applyTheme(choice) {
  if (choice === 'auto') delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = choice;
  try { localStorage.setItem('theme', choice); } catch (_) {}
  const next = themeNames[themeOrder[(themeOrder.indexOf(choice) + 1) % themeOrder.length]];
  themeToggle.setAttribute('aria-label', `Theme: ${themeNames[choice]}. Click for ${next}`);
  themeToggle.title = `Theme: ${themeNames[choice]} — click for ${next}`;
}
themeToggle.addEventListener('click', () => {
  const current = (() => { try { return localStorage.getItem('theme') || 'auto'; } catch (_) { return 'auto'; } })();
  applyTheme(themeOrder[(themeOrder.indexOf(current) + 1) % themeOrder.length]);
});
applyTheme((() => { try { return localStorage.getItem('theme') || 'auto'; } catch (_) { return 'auto'; } })());
document.getElementById('year').textContent = new Date().getFullYear();

const CATEGORY_ORDER = ['Games', 'System & Jailbreak', 'Loaders', 'Files & Saves', 'Networking & Servers', 'Monitoring & Debugging', 'Utilities & Tools'];
const state = { payloads: [], icons: {}, query: '', category: 'All', sort: 'last_update', dir: -1, open: new Set() };
const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
const rowsEl = document.getElementById('rows'), listWrap = document.getElementById('list-wrap');
const filters = document.getElementById('filters'), searchEl = document.getElementById('search');
const countEl = document.getElementById('count'), emptyEl = document.getElementById('empty'), errorEl = document.getElementById('error');

function safeUrl(v) {
  try { const u = new URL(String(v || ''), window.location.href); return (u.protocol === 'https:' || u.protocol === 'http:') ? u.href : ''; }
  catch (_) { return ''; }
}
function iconNode(p) {
  const box = el('div', 'r-icon');
  const uri = p.icon_key && state.icons[p.icon_key];
  if (typeof uri === 'string' && uri.startsWith('data:image/')) {
    const img = el('img');
    img.src = uri; img.alt = ''; img.loading = 'lazy'; img.decoding = 'async';
    box.append(img);
  } else {
    box.textContent = String(p.name || p.author || '?').trim().charAt(0).toUpperCase();
  }
  return box;
}
function matches(p) {
  if (state.category !== 'All' && p.category !== state.category) return false;
  if (!state.query) return true;
  const hay = [p.name, p.id, p.author, p.description, p.source, p.filename].join(' ').toLowerCase();
  return state.query.toLowerCase().split(/\s+/).filter(Boolean).every(t => hay.includes(t));
}
function visibleList() {
  const key = state.sort;
  return state.payloads.filter(matches).sort((a, b) => {
    const av = String(a[key] || '').toLowerCase(), bv = String(b[key] || '').toLowerCase();
    const cmp = av.localeCompare(bv, undefined, { numeric: true });
    const tie = String(a.id || '').localeCompare(String(b.id || ''), undefined, { numeric: true });
    return state.dir * cmp || tie;
  });
}
function renderSort() {
  document.querySelectorAll('.list-head button[data-sort]').forEach(btn => {
    const active = btn.getAttribute('data-sort') === state.sort;
    const label = btn.firstChild.textContent;
    btn.setAttribute('aria-sort', active ? (state.dir === 1 ? 'ascending' : 'descending') : 'none');
    btn.replaceChildren(document.createTextNode(label),
      active ? el('span', 'sort-arrow', state.dir === 1 ? '▲' : '▼') : document.createTextNode(''));
  });
}
function renderFilters() {
  const counts = new Map();
  state.payloads.forEach(p => counts.set(p.category, (counts.get(p.category) || 0) + 1));
  const ordered = ['All', ...CATEGORY_ORDER.filter(c => counts.has(c)), ...Array.from(counts.keys()).filter(c => !CATEGORY_ORDER.includes(c)).sort()];
  filters.replaceChildren();
  ordered.forEach(cat => {
    const b = el('button', 'chip');
    b.type = 'button';
    b.setAttribute('aria-pressed', String(state.category === cat));
    b.append(document.createTextNode(cat === 'All' ? 'All' : cat));
    b.append(el('span', '', String(cat === 'All' ? state.payloads.length : counts.get(cat))));
    b.addEventListener('click', () => { state.category = cat; renderFilters(); renderRows(); });
    filters.append(b);
  });
}
function relativeTime(date) {
  const secs = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
  if (secs < 60) return 'just now';
  const mins = Math.floor(secs / 60);
  if (mins < 60) return `${mins} min${mins === 1 ? '' : 's'}`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours} hr${hours === 1 ? '' : 's'}`;
  const days = Math.floor(hours / 24);
  if (days < 30) return `${days} day${days === 1 ? '' : 's'}`;
  const months = Math.floor(days / 30);
  if (months < 12) return `${months} mo${months === 1 ? '' : 's'}`;
  return `${Math.floor(months / 12)} yr${Math.floor(months / 12) === 1 ? '' : 's'}`;
}
const mobileQuery = matchMedia('(max-width: 760px)');
function shortDate(iso) {
  const text = formatUpdated(iso);
  return text ? text.slice(5, 16) : '';
}
function formatUpdated(iso, withTz = false) {
  if (!iso) return '';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return String(iso);
  const pad = n => String(n).padStart(2, '0');
  let text = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  if (withTz) {
    const offset = -d.getTimezoneOffset();
    const sign = offset >= 0 ? '+' : '-';
    const hours = Math.abs(offset) / 60;
    text += ` GMT${sign}${Number.isInteger(hours) ? hours : hours.toFixed(1)}`;
  }
  return text;
}
function buildExpand(p) {
  const box = el('div', 'expand');
  if (p.description) box.append(el('p', 'expand-desc', p.description));
  const addGroup = (title, pairs) => {
    const group = el('div', 'expand-group');
    group.append(el('div', 'expand-group-title', title));
    const rows = el('div', 'expand-rows');
    for (const [label, val] of pairs) {
      if (!val) continue;
      const row = el('div', 'expand-row');
      row.append(el('span', 'expand-key', label), el('code', 'expand-val', val));
      rows.append(row);
    }
    if (rows.childNodes.length) group.append(rows);
    return group;
  };
  const groups = el('div', 'expand-groups');
  groups.append(
    addGroup('File', [['Filename', p.filename], ['SHA-256', p.checksum]]),
    addGroup('Upstream', [['Source', p.source], ['Updated', formatUpdated(p.last_update, true)]]),
  );
  box.append(groups);
  const act = el('div', 'expand-actions');
  const u = safeUrl(p.url);
  if (u) { const a = el('a', 'btn-blue', 'Download File'); a.href = u; a.rel = 'noopener noreferrer'; act.append(a); }
  const src = safeUrl(p.source);
  if (src) { const a = el('a', 'btn-outline', 'View Source'); a.href = src; a.rel = 'noopener noreferrer'; a.target = '_blank'; act.append(a); }
  box.append(act);
  return box;
}
function renderRows() {
  const list = visibleList();
  countEl.replaceChildren();
  if (state.category === 'All' && !state.query) {
    countEl.append(document.createTextNode(list.length + ' payloads'));
  } else {
    countEl.append(el('strong', '', String(list.length)),
      document.createTextNode(' of ' + state.payloads.length + ' payloads'));
  }
  listWrap.hidden = list.length === 0;
  emptyEl.hidden = list.length !== 0;
  rowsEl.replaceChildren();
  const frag = document.createDocumentFragment();
  list.forEach(p => {
    const id = p.id || p.source;
    const isOpen = state.open.has(id);
    const item = el('div', 'item');
    const row = el('button', 'row');
    row.type = 'button';
    row.setAttribute('aria-expanded', String(isOpen));
    const txt = el('div', 'r-text');
    txt.append(el('div', 'r-name', p.name || p.id || ''));
    const sub = el('div', 'r-sub');
    if (p.version) sub.append(el('strong', '', p.version));
    txt.append(sub);

    const chev = el('span', 'r-chev');
    const svgNS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(svgNS, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('fill', 'none');
    svg.setAttribute('stroke', 'currentColor'); svg.setAttribute('stroke-width', '2.2');
    svg.setAttribute('stroke-linecap', 'round'); svg.setAttribute('stroke-linejoin', 'round');
    const poly = document.createElementNS(svgNS, 'polyline');
    poly.setAttribute('points', '9 18 15 12 9 6');
    svg.append(poly); chev.append(svg);
    const meta = el('div', 'r-meta');
    meta.append(el('div', 'r-author', p.author || ''), el('div', 'r-cat', p.category || ''), el('div', 'r-date', mobileQuery.matches ? shortDate(p.last_update) : formatUpdated(p.last_update)));
    row.append(iconNode(p), txt, meta, chev);
    row.addEventListener('click', () => {
      if (state.open.has(id)) state.open.delete(id); else state.open.add(id);
      renderRows();
    });
    item.append(row);
    if (isOpen) item.append(buildExpand(p));
    frag.append(item);
  });
  rowsEl.append(frag);
}

document.querySelectorAll('a[href^="#"]').forEach(link => {
  link.addEventListener('click', e => {
    const id = link.getAttribute('href').slice(1);
    const target = id && document.getElementById(id);
    if (!target) return;
    e.preventDefault();
    target.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
  });
});
document.querySelectorAll('.seg-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    const tab = btn.getAttribute('data-tab');
    document.querySelectorAll('.seg-btn').forEach(b => b.setAttribute('aria-pressed', String(b === btn)));
    document.getElementById('card-main').hidden = tab !== 'main';
    document.getElementById('card-cn').hidden = tab !== 'cn';
  });
});
mobileQuery.addEventListener('change', renderRows);
document.querySelectorAll('.list-head button[data-sort]').forEach(btn => {
  btn.addEventListener('click', () => {
    const key = btn.getAttribute('data-sort');
    if (state.sort === key) state.dir = -state.dir;
    else { state.sort = key; state.dir = 1; }
    renderSort();
    renderRows();
  });
});
document.addEventListener('click', async e => {
  const btn = e.target.closest('[data-copy]');
  if (!btn) return;
  const text = btn.getAttribute('data-copy') || '';
  let ok = false;
  try { await navigator.clipboard.writeText(text); ok = true; } catch (_) {}
  if (btn.classList.contains('btn-blue')) {
    const old = btn.textContent;
    btn.textContent = ok ? 'Copied' : 'Select and copy';
    setTimeout(() => { btn.textContent = old; }, 1500);
  } else if (ok) {
    const prev = Array.from(btn.childNodes).map(n => n.cloneNode(true));
    btn.replaceChildren(Object.assign(document.createElement('span'), { textContent: 'Copied', style: 'font-size:11px;color:#0071e3;font-weight:700' }));
    setTimeout(() => btn.replaceChildren(...prev), 1400);
  }
});
searchEl.addEventListener('input', () => { state.query = searchEl.value.trim(); renderRows(); });
document.addEventListener('keydown', e => {
  if (e.key === '/' && document.activeElement !== searchEl) { e.preventDefault(); searchEl.focus(); }
});

async function init() {
  let lastModified = '';
  try {
    const r = await fetch('payloads.json');
    if (!r.ok) throw new Error('HTTP ' + r.status);
    lastModified = r.headers.get('last-modified') || '';
    const doc = await r.json();
    state.payloads = Array.isArray(doc) ? doc : (doc.payloads || []);
  } catch (err) {
    countEl.textContent = '';
    errorEl.hidden = false;
    errorEl.textContent = 'Could not load payloads.json (' + err.message + '). You can open it directly from the raw file links above.';
    return;
  }
  try {
    const ri = await fetch('icons.json');
    if (ri.ok) { const d = await ri.json(); state.icons = (d && d.icons) || {}; }
  } catch (_) {}
  const cats = new Set(state.payloads.map(p => p.category).filter(Boolean)).size;
  const hm = document.getElementById('hero-meta');
  hm.replaceChildren();
  const countStat = el('span', 'hero-stat');
  countStat.append(el('strong', '', String(state.payloads.length)), document.createTextNode(' payloads'));
  const catStat = el('span', 'hero-stat');
  catStat.append(el('strong', '', String(cats)), document.createTextNode(' categories'));
  const updatedStat = el('span', 'hero-stat');
  const stamp = lastModified ? new Date(lastModified) : null;
  const rel = stamp && !isNaN(stamp.getTime()) ? relativeTime(stamp) : '';
  updatedStat.append(document.createTextNode('updated '), el('strong', '', rel || 'recently'), document.createTextNode(rel === 'just now' ? '' : ' ago'));
  if (stamp && !isNaN(stamp.getTime())) updatedStat.title = formatUpdated(stamp.toISOString());
  hm.append(countStat, document.createTextNode(' · '), catStat, document.createTextNode(' · '), updatedStat);
  document.getElementById('freshness').replaceChildren(document.createTextNode('Catalogue updated '), el('strong', '', formatUpdated(lastModified)));
  renderFilters();
  renderSort();
  renderRows();
}
init();
</script>
<script type="module" src="atlas3d.js"></script>
</body>
</html>
"""


def page_html() -> str:
    """The standalone catalogue page; it reads the sibling JSON files at runtime."""
    return PAGE_TEMPLATE
