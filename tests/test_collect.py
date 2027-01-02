"""Tests for collect."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from tempfile import TemporaryDirectory
from unittest import mock
import json
import unittest
from catalog import collect as collect_mod
from catalog.collect import collect
from support import quiet, write
class ShrinkGuard(unittest.TestCase):
    def test_shrink_over_threshold_is_refused_without_force(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            s = write(root, snapshots={"feed.json": [f"https://github.com/a/r{i}"
                                                     for i in range(20)]},
                      mirror='["https://github.com/a/feed"]\nurl = "https://x"\n')
            smaller = [f"https://github.com/a/r{i}" for i in range(5)]
            with mock.patch.object(collect_mod, "http_get", return_value=""), \
                 mock.patch.object(collect_mod, "harvest", return_value=smaller):
                collect(s)
            kept = json.loads((root / "sources" / "mirror" / "feed.json").read_text())
            self.assertEqual(len(kept), 20)

    def test_shrink_is_allowed_with_force(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            s = write(root, snapshots={"feed.json": [f"https://github.com/a/r{i}"
                                                     for i in range(20)]},
                      mirror='["https://github.com/a/feed"]\nurl = "https://x"\n')
            smaller = [f"https://github.com/a/r{i}" for i in range(5)]
            with mock.patch.object(collect_mod, "http_get", return_value=""), \
                 mock.patch.object(collect_mod, "harvest", return_value=smaller):
                collect(s, force=True)
            kept = json.loads((root / "sources" / "mirror" / "feed.json").read_text())
            self.assertEqual(len(kept), 5)

    def test_snapshot_without_manifest_entry_is_reported(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            s = write(root, snapshots={"leftover.json": ["https://github.com/a/t"]})
            _, printed = quiet(lambda: collect(s))
            self.assertIn("no entry in mirror.toml", printed)
            self.assertTrue((root / "sources" / "mirror" / "leftover.json").exists())
