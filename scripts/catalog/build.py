"""Shape observed facts and source slots into the client catalogue."""

import json
import re
from datetime import datetime, timedelta, timezone

from .categories import derive_category
from .identity import normalize_repo_url, parse_repo_url
from .observe import empty_facts
from .settings import CATALOGUE_NAME, Settings
from .transport import SHA256_HEX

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


