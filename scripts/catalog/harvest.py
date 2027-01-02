"""Harvest repository URLs from upstream catalogues and link documents."""

import json

from .identity import REPO_SHORT, REPO_URL, SHORT_HOSTS, canonical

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


