"""Merge source layers into one opinion per repository."""

from .identity import normalize_repo_url, parse_repo_url
from .settings import Settings
from .sources import ADDITIONAL, CORRECTION, MANUAL_KEYS, source_layers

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


