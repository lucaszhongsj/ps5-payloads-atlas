"""Tests for observe."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from unittest import mock
import unittest
from catalog.observe import digest_from_checksum_assets
from catalog import observe as observe_mod
class AssetSelection(unittest.TestCase):
    def test_orbis_counts_as_the_ps4_build(self):
        assets = [{"name": "patch-bundle-orbis.elf", "browser_download_url": ""},
                  {"name": "patch-bundle-prospero.elf", "browser_download_url": ""}]
        chosen, *_ = observe_mod.pick_asset(assets, "", "https://github.com/a/b")
        self.assertEqual(chosen["name"], "patch-bundle-prospero.elf")

    def test_literal_ps4_still_excluded(self):
        assets = [{"name": "ftpsrv-ps4.elf", "browser_download_url": ""},
                  {"name": "ftpsrv-ps5.elf", "browser_download_url": ""}]
        chosen, *_ = observe_mod.pick_asset(assets, "", "https://github.com/a/b")
        self.assertEqual(chosen["name"], "ftpsrv-ps5.elf")

    def test_companion_builds_never_outrank_the_payload(self):
        # one property over the whole vocabulary: whatever companion name
        # shape upstream ships, the payload must be what gets published
        for token in observe_mod.HELPER_TOKENS + observe_mod.PROBE_SUBSTRINGS:
            for companion in (f"mytool-{token}.elf", f"mytool-{token}-v2.elf"):
                assets = [{"name": "mytool.elf", "browser_download_url": ""},
                          {"name": companion, "browser_download_url": ""}]
                chosen, *_ = observe_mod.pick_asset(assets, "",
                                               "https://github.com/a/b")
                self.assertEqual(chosen["name"], "mytool.elf",
                                 f"{companion} outranked the payload")

    def test_latest_token_is_not_a_helper_marker(self):
        # substring matching would call "latest" a test build; token
        # matching must not
        assets = [{"name": "mvfg-latest.elf", "browser_download_url": ""},
                  {"name": "mvfg-restore.elf", "browser_download_url": ""}]
        chosen, *_ = observe_mod.pick_asset(assets, "", "https://github.com/a/b")
        self.assertEqual(chosen["name"], "mvfg-latest.elf")



class DigestFromChecksumAssets(unittest.TestCase):
    def test_coreutils_sums_matched_by_basename(self):
        assets = [{"name": "app.elf", "browser_download_url": "https://example/d"},
                  {"name": "SHA256SUMS", "browser_download_url": "https://example/s"}]
        body = f"{'a' * 64}  app.elf\n{'b' * 64}  notes.txt\n"
        with mock.patch.object(observe_mod, "http_get", return_value=body):
            self.assertEqual(digest_from_checksum_assets(assets, "app.elf"),
                             f"sha256:{'a' * 64}")

    def test_binary_mode_marker_and_path_are_stripped(self):
        assets = [{"name": "tool.elf", "browser_download_url": "https://example/d"},
                  {"name": "SHA256SUMS", "browser_download_url": "https://example/s"}]
        body = f"{'a' * 64} *dir/tool.elf\n"
        with mock.patch.object(observe_mod, "http_get", return_value=body):
            self.assertEqual(digest_from_checksum_assets(assets, "tool.elf"),
                             f"sha256:{'a' * 64}")

    def test_single_asset_sha256_attachment_with_bare_digest(self):
        assets = [{"name": "AnyPad-PS5-0.9.5-beta.elf",
                   "browser_download_url": "https://example/d"},
                  {"name": "AnyPad-PS5-0.9.5-beta.elf.sha256",
                   "browser_download_url": "https://example/s"}]
        with mock.patch.object(observe_mod, "http_get", return_value=f"{'b' * 64}\n"):
            self.assertEqual(digest_from_checksum_assets(
                assets, "AnyPad-PS5-0.9.5-beta.elf"), f"sha256:{'b' * 64}")

    def test_unmatched_names_degrade_to_no_checksum(self):
        assets = [{"name": "app.elf", "browser_download_url": "https://example/d"},
                  {"name": "SHA256SUMS", "browser_download_url": "https://example/s"}]
        body = f"{'a' * 64}  something-else.elf\n"
        with mock.patch.object(observe_mod, "http_get", return_value=body):
            self.assertEqual(digest_from_checksum_assets(assets, "app.elf"), "")

    def test_fetch_failure_degrades_to_no_checksum(self):
        assets = [{"name": "app.elf", "browser_download_url": "https://example/d"},
                  {"name": "SHA256SUMS", "browser_download_url": "https://example/s"}]
        with mock.patch.object(observe_mod, "http_get", side_effect=OSError("down")):
            self.assertEqual(digest_from_checksum_assets(assets, "app.elf"), "")

    def test_no_checksum_attachment_is_a_no_op(self):
        assets = [{"name": "app.elf", "browser_download_url": "https://example/d"},
                  {"name": "README.md", "browser_download_url": "https://example/r"}]
        self.assertEqual(digest_from_checksum_assets(assets, "app.elf"), "")

    def test_malformed_lines_are_skipped_not_fatal(self):
        assets = [{"name": "app.elf", "browser_download_url": "https://example/d"},
                  {"name": "SHA256SUMS", "browser_download_url": "https://example/s"}]
        body = f"not-a-hash  app.elf\n\n{'a' * 64}  app.elf\n"
        with mock.patch.object(observe_mod, "http_get", return_value=body):
            self.assertEqual(digest_from_checksum_assets(assets, "app.elf"),
                             f"sha256:{'a' * 64}")



class LatestRelease(unittest.TestCase):
    STABLE = {"tag_name": "v1.0", "draft": False, "prerelease": False}
    PRERELEASE = {"tag_name": "v1.1-rc1", "draft": False, "prerelease": True}
    DRAFT = {"tag_name": "v1.2", "draft": True, "prerelease": False}

    def test_newer_prerelease_wins_over_older_stable(self):
        with mock.patch.object(observe_mod, "gh_api",
                               return_value=[self.PRERELEASE, self.STABLE]):
            release = observe_mod.latest_release("https://github.com/a/tool",
                                            include_prereleases=True)
        self.assertEqual(release["tag_name"], "v1.1-rc1")

    def test_draft_on_top_does_not_hide_the_newest_published(self):
        with mock.patch.object(observe_mod, "gh_api",
                               return_value=[self.DRAFT, self.PRERELEASE, self.STABLE]):
            release = observe_mod.latest_release("https://github.com/a/tool",
                                           include_prereleases=True)
        self.assertEqual(release["tag_name"], "v1.1-rc1")

    def test_stable_only_repo_is_unchanged(self):
        with mock.patch.object(observe_mod, "gh_api", return_value=[self.STABLE]):
            release = observe_mod.latest_release("https://github.com/a/tool")
        self.assertEqual(release["tag_name"], "v1.0")

    def test_forgejo_lists_use_the_limit_page(self):
        with mock.patch.object(observe_mod, "forgejo_api",
                               return_value=[self.PRERELEASE]) as api:
            release = observe_mod.latest_release("https://codeberg.org/a/tool",
                                          include_prereleases=True)
        api.assert_called_once_with("codeberg.org", "repos/a/tool/releases?limit=10")
        self.assertEqual(release["tag_name"], "v1.1-rc1")

    def test_no_releases_is_none(self):
        with mock.patch.object(observe_mod, "gh_api", return_value=[]):
            self.assertIsNone(observe_mod.latest_release("https://github.com/a/tool"))

    def test_default_takes_the_newest_stable(self):
        with mock.patch.object(observe_mod, "gh_api",
                               return_value=[self.PRERELEASE, self.STABLE]):
            release = observe_mod.latest_release("https://github.com/a/tool",
                                             include_prereleases=False)
        self.assertEqual(release["tag_name"], "v1.0")

    def test_default_returns_none_when_only_prereleases(self):
        with mock.patch.object(observe_mod, "gh_api", return_value=[self.PRERELEASE]):
            self.assertIsNone(observe_mod.latest_release("https://github.com/a/tool",
                                                     include_prereleases=False))
