"""Tests for merge."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from tempfile import TemporaryDirectory
import unittest
from catalog.merge import slots
from support import quiet, write
class Merge(unittest.TestCase):
    def test_curated_wins_over_mirror_and_skip_is_sticky(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp),
                      additional=["https://github.com/a/tool", "https://github.com/b/skip"],
                      manual='["https://github.com/a/tool"]\nasset_pattern = "^x"\n'
                                '["https://github.com/b/skip"]\nskip = true\n',
                      snapshots={"feed.json": ["https://github.com/a/tool"]})
            slot_map, _ = quiet(lambda: slots(s))
            self.assertEqual(slot_map["https://github.com/a/tool"]["asset_pattern"], "^x")
            self.assertEqual(slot_map["https://github.com/a/tool"]["sources"],
                             ["additional", "manual", "feed"])
            self.assertTrue(slot_map["https://github.com/b/skip"]["exclude"])



class OrphanCorrections(unittest.TestCase):
    def test_trailing_slash_does_not_false_positive(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp),
                      additional=["https://github.com/a/tool"],
                      manual='["https://github.com/a/tool/"]\nasset_pattern = "^x"\n',
                      snapshots={"feed.json": ["https://github.com/a/tool"]})
            _, printed = quiet(lambda: slots(s))
            self.assertNotIn("no other source lists", printed)

    def test_unlisted_correction_is_skipped_not_fatal(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp),
                      additional=["https://github.com/a/other"],
                      manual='["https://github.com/a/unlisted"]\nasset_pattern = "^x"\n')
            merged, printed = quiet(lambda: slots(s))
            self.assertIn("https://github.com/a/unlisted", printed)
            self.assertNotIn("https://github.com/a/unlisted", merged)
