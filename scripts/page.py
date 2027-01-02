"""Site packaging: the standalone page template and the `_site/` bundle."""

from pathlib import Path

from catalog.settings import Settings

DEFAULT_ROOT = Path(__file__).resolve().parents[1]


def page_html() -> str:
    """The standalone catalogue page; it reads the sibling JSON files at runtime."""
    return (DEFAULT_ROOT / "sites" / "page.html").read_text(encoding="utf-8")


def cmd_site(settings: Settings, argv: list[str]) -> None:
    """Stage 5 — package `_site/` for Pages: the browse page, catalogues and icons."""
    settings.site_dir.mkdir(exist_ok=True)
    (settings.site_dir / "index.html").write_text(page_html(), encoding="utf-8")
    assets = [
        ("icon.svg", settings.root / "sites" / "icon.svg"),
        ("page.css", settings.root / "sites" / "page.css"),
        ("theme.js", settings.root / "sites" / "theme.js"),
        ("page.js", settings.root / "sites" / "page.js"),
        ("atlas3d.js", settings.root / "sites" / "atlas3d.js"),
        ("three.module.min.js", settings.root / "sites" / "three.module.min.js"),
    ]
    for name, src in assets:
        if src.exists():
            (settings.site_dir / name).write_bytes(src.read_bytes())
    (settings.site_dir / "payloads.json").write_bytes(settings.catalogue_file.read_bytes())
    packed = f"index.html + {settings.catalogue_file.name}"
    for name, src in assets:
        if src.exists():
            packed += f" + {name}"
    if settings.cn_catalogue_file.exists():
        (settings.site_dir / settings.cn_catalogue_file.name).write_bytes(
            settings.cn_catalogue_file.read_bytes())
        packed += f" + {settings.cn_catalogue_file.name}"
    if settings.icons_file.exists():
        (settings.site_dir / settings.icons_file.name).write_bytes(settings.icons_file.read_bytes())
        packed += f" + {settings.icons_file.name}"
    print(f"Packed {settings.site_dir.name}/: {packed}")
