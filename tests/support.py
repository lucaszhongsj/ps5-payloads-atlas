"""Shared fixtures for the catalogue pipeline tests."""

import contextlib
import io
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from catalog.settings import Settings
ROOT = Path(__file__).resolve().parents[1]


def write(tmp: Path, additional: list[str] | None = None, manual: str = "",
          mirror: str = "", snapshots: dict[str, list[str]] | None = None) -> Settings:
    """Lay out a sources/ tree: the manual contract plus optional mirror data."""
    root = tmp / "sources"
    (root / "manual").mkdir(parents=True, exist_ok=True)
    (root / "mirror").mkdir(parents=True, exist_ok=True)
    if additional is not None:
        (root / "manual" / "additional.json").write_text(
            json.dumps(additional, indent=2), encoding="utf-8")
    if manual:
        (root / "manual" / "manual.toml").write_text(manual, encoding="utf-8")
    if mirror:
        (root / "mirror" / "mirror.toml").write_text(mirror, encoding="utf-8")
    for name, urls in (snapshots or {}).items():
        (root / "mirror" / name).write_text(json.dumps(urls, indent=2), encoding="utf-8")
    return Settings(root=tmp)


def fact(repo: str, name: str = "Tool", asset: str = "tool.elf",
         reason: str = "") -> dict:
    """One observation; `reason` non-empty means the release could not be read."""
    if reason:
        return {"repo": repo, "canon": "", "name": "", "description": "",
                "tag": "", "published_at": "", "asset_name": "", "asset_url": "",
                "digest": "", "reason": reason,
                "stale_pattern": "", "ambiguous": None, "redundant_pattern": ""}
    return {"repo": repo, "canon": repo.lower(), "name": name, "description": "d",
            "tag": "v1.0", "published_at": "2026-10-21T20:55:47Z",
            "asset_name": asset, "asset_url": f"{repo}/releases/download/v1.0/{asset}",
            "digest": "sha256:" + "A" * 64, "reason": "",
            "stale_pattern": "", "ambiguous": None, "redundant_pattern": ""}


def payload(description="d", version="v1", category="Utilities & Tools") -> dict:
    """A published record, as build produces it."""
    return {"source": "https://github.com/a/tool", "version": version,
            "category": category, "description": description,
            "last_update": "2026-10-22T04:55:47+08:00"}


def quiet(callable_):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        result = callable_()
    return result, out.getvalue()
