"""Audit items that need human review after a catalogue build."""

from .identity import normalize_repo_url
from .merge import _orphan_urls
from .sources import CORRECTION, INTAKE, MIRROR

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


