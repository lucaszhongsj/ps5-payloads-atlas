"""URL identity: the single definition of repository equality."""

import re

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


