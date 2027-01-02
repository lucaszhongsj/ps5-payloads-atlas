"""Tests for icons."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from tempfile import TemporaryDirectory
import base64
import hashlib
import io
import json
import unittest
import urllib.error
from catalog.settings import Settings
from catalog import icons as icons_mod
from support import quiet
class Icons(unittest.TestCase):
    URI_A = "data:image/png;base64,QUFB"
    URI_B = "data:image/png;base64,QkJC"
    REPO_ONE = "https://github.com/Owner/one"
    REPO_TWO = "https://github.com/owner/two"
    REPO_OTHER = "https://github.com/other/three"
    AVATAR_OWNER = "https://github.com/owner.png"
    AVATAR_OTHER = "https://github.com/other.png"

    def doc(self):
        return {"name": "atlas", "payloads": [
            {"id": "one", "source": self.REPO_ONE},
            {"id": "two", "source": self.REPO_TWO},
            {"id": "three", "source": self.REPO_OTHER},
            {"id": "four", "source": "https://codeberg.org/someone/four", "author": "mike.de.berger"},
        ]}

    def resolve(self, repo_url, **kwargs):
        """Test suggest(): use a repo icon only for /one, otherwise fall back."""
        if repo_url.endswith("/one"):
            return "https://raw.githubusercontent.com/Owner/one/main/assets/icon0.png"
        return None

    def test_non_github_source_uses_valid_github_author_login(self):
        calls = []

        def fetch(source):
            calls.append(source)
            return self.URI_A if source == "https://github.com/earthonion.png" else None

        doc = {"name": "x", "payloads": [
            {"id": "forgejo", "source": "https://git.etawen.dev/earthonion/np-fake-signin",
             "author": "earthonion"},
            {"id": "dotauthor", "source": "https://codeberg.org/a/b",
             "author": "mike.de.berger"},
            {"id": "missing", "source": "https://codeberg.org/c/d", "author": "nobodyhere"},
        ]}
        (updated, icons, _), _ = quiet(lambda: icons_mod.fill_icons(
            doc, fetch, lambda repo: None))
        self.assertEqual(calls, ["https://github.com/earthonion.png", "https://github.com/nobodyhere.png"])
        by_id = {p["id"]: p for p in updated["payloads"]}
        self.assertIn("icon_key", by_id["forgejo"])
        self.assertNotIn("icon_key", by_id["dotauthor"])
        self.assertNotIn("icon_key", by_id["missing"])

    def test_one_fetch_per_source_and_owners_payloads_share_one_entry(self):
        calls = []

        def fetch(source):
            calls.append(source)
            return self.URI_A if source == self.AVATAR_OWNER else self.URI_B

        updated, icons, report = icons_mod.fill_icons(self.doc(), fetch, self.resolve)
        self.assertEqual(sorted(calls), sorted([self.AVATAR_OWNER, self.AVATAR_OTHER,
                                               "https://raw.githubusercontent.com/Owner/one/main/assets/icon0.png"]))
        by_id = {p["id"]: p for p in updated["payloads"]}
        key_a = hashlib.sha256(self.URI_A.encode()).hexdigest()
        self.assertEqual(by_id["two"]["icon_key"], key_a)
        self.assertNotEqual(by_id["one"]["icon_key"], key_a)
        self.assertNotEqual(by_id["three"]["icon_key"], key_a)
        self.assertNotIn("icon_key", by_id["four"])
        self.assertEqual(icons[key_a], self.URI_A)
        self.assertEqual(len(icons), 2)
        self.assertTrue(updated["icons_url"].startswith("icons.json?v="))

    def test_repo_bundled_icon_takes_priority_over_owner_avatar(self):
        bundled = "https://raw.githubusercontent.com/Owner/one/main/assets/icon0.png"
        calls = []

        def fetch(source):
            calls.append(source)
            return self.URI_B if source == bundled else self.URI_A

        updated, icons, report = icons_mod.fill_icons(
            self.doc(), fetch, lambda repo: bundled if repo.endswith("/one") else None)
        by_id = {p["id"]: p for p in updated["payloads"]}
        self.assertEqual(by_id["one"]["icon_key"], hashlib.sha256(self.URI_B.encode()).hexdigest())
        self.assertEqual(by_id["two"]["icon_key"], hashlib.sha256(self.URI_A.encode()).hexdigest())
        self.assertEqual(len(icons), 2)
        self.assertEqual(report["bundled"], 1)
        self.assertEqual(report["avatar"], 2)
        self.assertEqual(report["skipped"], ["four"])
        self.assertNotIn(self.REPO_ONE, calls)
        self.assertIn(self.AVATAR_OWNER, calls)

    def test_identical_image_bytes_share_one_catalog_entry(self):
        updated, icons, report = icons_mod.fill_icons(self.doc(), lambda source: self.URI_A, self.resolve)
        self.assertEqual(len(icons), 1)
        keys = {p["icon_key"] for p in updated["payloads"] if "icon_key" in p}
        self.assertEqual(len(keys), 1)

    def test_failed_or_unusable_source_is_skipped_without_blocking(self):
        def fetch(source):
            if source == self.AVATAR_OWNER:
                raise OSError("boom")
            return None

        (updated, icons, report), printed = quiet(lambda: icons_mod.fill_icons(self.doc(), fetch, self.resolve))
        self.assertEqual(icons, {})
        self.assertNotIn("icons_url", updated)
        self.assertTrue(all("icon_key" not in p for p in updated["payloads"]))
        self.assertIn("owner", printed)
        self.assertIn("other", printed)

    def test_fill_replaces_stale_keys_without_mutating_input(self):
        document = self.doc()
        document["payloads"][0]["icon_key"] = "stale"
        document["icons_url"] = "icons.json?v=old"
        updated, _, report = icons_mod.fill_icons(document, lambda source: self.URI_B, self.resolve)
        self.assertEqual(list(updated), ["name", "icons_url", "payloads"])
        self.assertNotEqual(updated["icons_url"], "icons.json?v=old")
        self.assertNotIn("icon_key", updated["payloads"][3])
        self.assertEqual(document["payloads"][0]["icon_key"], "stale")

    def test_no_icons_omits_stale_icons_url(self):
        document = {"name": "atlas", "icons_url": "icons.json?v=old",
                    "payloads": [{"id": "x", "source": "https://codeberg.org/a/b"}]}
        updated, icons, report = icons_mod.fill_icons(document, lambda source: self.URI_A, self.resolve)
        self.assertEqual(icons, {})
        self.assertNotIn("icons_url", updated)

    def test_resolve_icon_source_handles_aliases(self):
        self.assertEqual(icons_mod.resolve_icon_source("@owner"), "https://github.com/owner.png")
        self.assertEqual(icons_mod.resolve_icon_source("https://github.com/owner"),
                         "https://github.com/owner.png")
        self.assertEqual(icons_mod.resolve_icon_source("data:image/png;base64,QUFB"),
                         "data:image/png;base64,QUFB")
        blob = "https://github.com/owner/repo/blob/main/assets/icon.png"
        self.assertEqual(icons_mod.resolve_icon_source(blob),
                         "https://raw.githubusercontent.com/owner/repo/main/assets/icon.png")

    def test_suggest_icon_source_prefers_bundled_paths_in_order(self):
        hits = {
            "https://raw.githubusercontent.com/o/r/main/icon0.png": (b"PNG", "image/png"),
        }

        def get(url, timeout=30):
            if url in hits:
                return hits[url]
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)

        source = icons_mod.suggest_icon_source("https://github.com/o/r", get)
        self.assertEqual(source, "https://raw.githubusercontent.com/o/r/main/icon0.png")
        self.assertEqual(icons_mod.suggest_icon_source("https://github.com/o/r", get), source)

    def test_convert_image_to_data_uri_shrinks_and_rejects_webp(self):
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (512, 512), (200, 30, 20)).save(buf, format="PNG")
        uri = icons_mod.convert_image_to_data_uri(
            "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(),
            lambda url: (buf.getvalue(), "image/png"))
        self.assertTrue(uri.startswith("data:image/"))
        self.assertLess(len(uri), icons_mod.ICON_URI_LIMIT)
        with Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))) as img:
            self.assertLessEqual(max(img.size), 128)
        webp = io.BytesIO()
        Image.new("RGB", (16, 16)).save(webp, format="WEBP")
        self.assertIsNone(icons_mod.convert_image_to_data_uri(
            "data:image/webp;base64," + base64.b64encode(webp.getvalue()).decode()))

    def test_convert_image_to_data_uri_falls_back_to_smaller_jpeg(self):
        import os
        from PIL import Image
        buf = io.BytesIO()
        Image.frombytes("RGB", (128, 128), os.urandom(128 * 128 * 3)).save(buf, format="PNG")
        uri = icons_mod.convert_image_to_data_uri(
            "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(),
            lambda url: (buf.getvalue(), "image/png"))
        self.assertTrue(uri.startswith("data:image/jpeg;base64,"))
        self.assertLess(len(uri), icons_mod.ICON_URI_LIMIT)

    def test_convert_image_to_data_uri_preserves_svg(self):
        svg = b"<!-- comment --><svg xmlns='http://www.w3.org/2000/svg'></svg>"
        uri = icons_mod.convert_image_to_data_uri(
            "https://example.org/icon.svg", lambda url: (svg, "image/svg+xml"))
        self.assertTrue(uri.startswith("data:image/svg+xml;base64,"))
        self.assertNotIn("comment", base64.b64decode(uri.split(",", 1)[1]).decode())

    def test_report_counts_bundled_and_avatar_sources(self):
        bundled = "https://raw.githubusercontent.com/Owner/one/main/assets/icon0.png"

        def fetch(source):
            return self.URI_B if source == bundled else self.URI_A

        _, _, report = icons_mod.fill_icons(
            self.doc(), fetch, lambda repo: bundled if repo.endswith("/one") else None)
        self.assertEqual(report["bundled"], 1)
        self.assertEqual(report["avatar"], 2)
        self.assertEqual(report["skipped"], ["four"])
        self.assertEqual(report["with_icon"], 3)
        self.assertEqual(report["total"], 4)

    def test_refresh_icons_writes_catalog_and_is_idempotent(self):
        with TemporaryDirectory() as tmp:
            settings = Settings(root=Path(tmp))
            settings.catalogue_file.write_text(json.dumps({"name": "atlas", "payloads": [
                {"id": "one", "source": "https://github.com/a/one"},
                {"id": "two", "source": "https://github.com/b/two"}]}), encoding="utf-8")
            fetch = lambda source: self.URI_A if source == "https://github.com/a.png" else self.URI_B

            _, printed = quiet(lambda: icons_mod.refresh_icons(settings, fetch))
            icons_text = settings.icons_file.read_text(encoding="utf-8")
            document = json.loads(settings.catalogue_file.read_text(encoding="utf-8"))
            self.assertEqual(len(json.loads(icons_text)["icons"]), 2)
            version = hashlib.sha256(icons_text.encode()).hexdigest()[:12]
            self.assertEqual(document["icons_url"], f"icons.json?v={version}")
            self.assertEqual([p["icon_key"] for p in document["payloads"]],
                             [hashlib.sha256(self.URI_A.encode()).hexdigest(),
                              hashlib.sha256(self.URI_B.encode()).hexdigest()])
            self.assertIn("2 icons, 2/2 payloads", printed)

            _, printed_again = quiet(lambda: icons_mod.refresh_icons(settings, fetch))
            self.assertIn("unchanged", printed_again)
            self.assertEqual(settings.icons_file.read_text(encoding="utf-8"), icons_text)
