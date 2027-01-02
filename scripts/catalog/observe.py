"""Observe upstream releases and select installable assets."""

import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

from .identity import normalize_repo_url, parse_repo_url
from .settings import Settings
from .transport import (FETCH_WORKERS, SHA256_HEX, atomic_write_json,
                        forgejo_api, gh_api, http_get)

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


