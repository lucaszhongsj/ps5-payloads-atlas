"""Refresh mirror snapshots from upstream lists."""

from .harvest import harvest
from .settings import Settings
from .sources import MIRROR, SHRINK_FLOOR, SHRINK_RATIO, _sort_key, read_mirror, read_urls
from .transport import atomic_write_json, http_get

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


