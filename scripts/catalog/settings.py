"""Pipeline paths, defaults and the Settings value object."""

from dataclasses import dataclass
from pathlib import Path

CATALOGUE_NAME = "lucaszhongsj/ps5-payloads-atlas"
DEFAULT_ROOT = Path(__file__).resolve().parents[2]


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

