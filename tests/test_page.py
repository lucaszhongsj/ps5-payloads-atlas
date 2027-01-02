"""Tests for page."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from tempfile import TemporaryDirectory
from unittest import mock
import unittest
from catalog.settings import Settings
from catalog import settings as settings_mod
import atlas
import page as site_page
from support import quiet
class SitePackaging(unittest.TestCase):
    def test_page_is_a_catalogue_app_with_direct_file_links(self):
        site = settings_mod.DEFAULT_ROOT / "sites"
        page = site_page.page_html()
        app = (site / "page.js").read_text(encoding="utf-8")
        self.assertIn("<!DOCTYPE html>", page)
        self.assertIn("<title>PS5 Payloads Atlas</title>", page)
        self.assertIn('rel="icon" type="image/svg+xml" href="icon.svg"', page)
        self.assertIn('<link rel="stylesheet" href="page.css">', page)
        self.assertIn('<script src="theme.js"></script>', page)
        self.assertIn('<script src="page.js"></script>', page)
        self.assertIn('<script type="module" src="atlas3d.js"></script>', page)
        for expected in ('href="payloads.json"', 'href="payloads-cn.json"', 'id="search"',
                         'id="filters"',
                         'data-copy="https://lucaszhongsj.github.io/ps5-payloads-atlas/payloads.json"',
                         'data-copy="https://cdn.jsdelivr.net/gh/lucaszhongsj/ps5-payloads-atlas@main/payloads-cn.json"'):
            self.assertIn(expected, page)
        # catalogue text is rendered as text nodes, never as HTML
        self.assertIn("issues/new?template=1-suggest-repo.yml", page)
        self.assertNotIn("innerHTML", page + app)
        for expected in ("fetch('payloads.json')", "fetch('icons.json')",
                         "sort: 'last_update', dir: -1", "renderSort();"):
            self.assertIn(expected, app)
        for column in ('name', 'author', 'category', 'last_update'):
            self.assertIn(f'data-sort="{column}"', page)

    def test_page_template_is_read_from_the_site_file(self):
        self.assertTrue((settings_mod.DEFAULT_ROOT / "sites" / "page.html").is_file())
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sites").mkdir()
            (root / "sites" / "page.html").write_text("sentinel", encoding="utf-8")
            with mock.patch.object(site_page, "DEFAULT_ROOT", root):
                self.assertEqual(site_page.page_html(), "sentinel")
            (root / "sites" / "page.html").unlink()
            with mock.patch.object(site_page, "DEFAULT_ROOT", root), \
                    self.assertRaises(FileNotFoundError):
                site_page.page_html()

    def test_page_assets_exist_in_site_sources(self):
        site = settings_mod.DEFAULT_ROOT / "sites"
        page = site_page.page_html()
        for expected in ('href="icon.svg"', 'href="page.css"', 'src="theme.js"',
                         'src="page.js"', 'src="atlas3d.js"'):
            self.assertIn(expected, page)
        self.assertIn("three.module.min.js", (site / "atlas3d.js").read_text(encoding="utf-8"))
        for name in ("icon.svg", "page.css", "theme.js", "page.js", "atlas3d.js",
                     "three.module.min.js"):
            self.assertTrue((site / name).is_file(), name)

    def test_every_referenced_asset_is_packed(self):
        """The packing list in scripts/page.py must cover every local reference."""
        page = site_page.page_html()
        site = settings_mod.DEFAULT_ROOT / "sites"
        packed = ("icon.svg", "page.css", "theme.js", "page.js",
                  "atlas3d.js", "three.module.min.js")
        for name in packed:
            self.assertTrue((site / name).is_file(), name)
        for attribute in ('href="icon.svg"', 'href="page.css"', 'src="theme.js"',
                          'src="page.js"', 'src="atlas3d.js"'):
            self.assertIn(attribute, page)
        # every local href/src the page mentions must be on the packing list
        referenced = set()
        for kind in ('href="', 'src="'):
            start = 0
            while True:
                begin = page.find(kind, start)
                if begin < 0:
                    break
                end = page.find('"', begin + len(kind))
                referenced.add(page[begin + len(kind):end])
                start = end + 1
        data_files = {"payloads.json", "payloads-cn.json", "icons.json"}
        local = {name for name in referenced
                 if not name.startswith(("http", "#", "mailto:", "data:"))}
        self.assertLessEqual(local, set(packed) | data_files,
                             f"references without a packing entry: {local - set(packed) - data_files}")
        self.assertIn("three.module.min.js", (site / "atlas3d.js").read_text(encoding="utf-8"))

    def test_site_packs_site_assets(self):
        with TemporaryDirectory() as tmp:
            settings = Settings(root=Path(tmp))
            settings.catalogue_file.write_text('{"name": "x", "payloads": []}', encoding="utf-8")
            (settings.root / "sites").mkdir()
            assets = {
                "icon.svg": "<svg/>",
                "page.css": ":root {}",
                "theme.js": "document.documentElement.dataset.theme = 'auto';",
                "page.js": "fetch('payloads.json');",
                "atlas3d.js": "import 'three.module.min.js';",
                "three.module.min.js": "export {};",
            }
            for name, body in assets.items():
                (settings.root / "sites" / name).write_text(body, encoding="utf-8")
            quiet(lambda: atlas.cmd_site(settings, []))
            for name, body in assets.items():
                self.assertEqual((settings.site_dir / name).read_text(encoding="utf-8"), body)

    def test_site_packs_page_catalogues_and_icons(self):
        with TemporaryDirectory() as tmp:
            settings = Settings(root=Path(tmp))
            settings.catalogue_file.write_text(
                '{"name": "x", "icons_url": "icons.json", "payloads": []}', encoding="utf-8")
            settings.cn_catalogue_file.write_text(
                '{"name": "x (CN proxy)", "payloads": []}', encoding="utf-8")
            settings.icons_file.write_text('{"icons": {}}', encoding="utf-8")
            quiet(lambda: atlas.cmd_site(settings, []))
            self.assertEqual((settings.site_dir / "index.html").read_text(encoding="utf-8"),
                             site_page.page_html())
            self.assertTrue((settings.site_dir / "payloads.json").exists())
            self.assertTrue((settings.site_dir / "payloads-cn.json").exists())
            self.assertEqual((settings.site_dir / "icons.json").read_text(encoding="utf-8"),
                             '{"icons": {}}')

    def test_site_packs_without_optional_files(self):
        with TemporaryDirectory() as tmp:
            settings = Settings(root=Path(tmp))
            settings.catalogue_file.write_text('{"name": "x", "payloads": []}', encoding="utf-8")
            quiet(lambda: atlas.cmd_site(settings, []))
            self.assertTrue((settings.site_dir / "index.html").exists())
            self.assertFalse((settings.site_dir / "payloads-cn.json").exists())
            self.assertFalse((settings.site_dir / "icons.json").exists())
