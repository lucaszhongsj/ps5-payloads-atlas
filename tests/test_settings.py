"""Tests for settings."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from catalog import settings as settings_mod
from catalog.settings import Settings
from support import ROOT


class SettingsPaths(unittest.TestCase):
    def test_paths_are_derived_from_root(self):
        settings = Settings(root=Path("/tmp/atlas-root"))
        self.assertEqual(settings.sources_dir, Path("/tmp/atlas-root/sources"))
        self.assertEqual(settings.mirror_file, Path("/tmp/atlas-root/sources/mirror/mirror.toml"))
        self.assertEqual(settings.facts_file, Path("/tmp/atlas-root/build/releases.json"))
        self.assertEqual(settings.catalogue_file, Path("/tmp/atlas-root/payloads.json"))
        self.assertEqual(settings.icons_file, Path("/tmp/atlas-root/icons.json"))
        self.assertEqual(settings.cn_catalogue_file, Path("/tmp/atlas-root/payloads-cn.json"))
        self.assertEqual(settings.site_dir, Path("/tmp/atlas-root/_site"))

    def test_default_root_is_the_repository_root(self):
        self.assertEqual(settings_mod.DEFAULT_ROOT, ROOT)
        self.assertTrue((settings_mod.DEFAULT_ROOT / "scripts" / "atlas.py").is_file())


if __name__ == "__main__":
    unittest.main()
