"""Tests for harvest."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import unittest
from catalog.harvest import harvest
class Harvest(unittest.TestCase):
    def test_json_document_reads_source_urls(self):
        text = ('{"payloads": [{"source": "https://github.com/Alpha/Tool"},'
                '{"homepage": "https://codeberg.org/Beta/Thing"}]}')
        self.assertEqual(harvest(text),
                         ["https://github.com/alpha/tool",
                          "https://codeberg.org/beta/thing"])

    def test_text_scan_finds_full_and_shorthand_urls(self):
        text = "# see https://github.com/Alpha/Tool and github:Beta/Thing\n"
        self.assertEqual(harvest(text),
                         ["https://github.com/alpha/tool",
                          "https://github.com/beta/thing"])

    def test_duplicates_collapse_in_document_order(self):
        text = "https://github.com/Alpha/Tool\nhttps://github.com/Alpha/Tool\n"
        self.assertEqual(harvest(text), ["https://github.com/alpha/tool"])

    def test_example_repos_in_comments_are_not_harvested(self):
        self.assertEqual(harvest("example: https://github.com/me/my-payload"), [])
