"""Tests for identity."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import unittest
from catalog.identity import canonical, normalize_repo_url, parse_repo_url
class RepoIdentity(unittest.TestCase):
    def test_normalize_handles_case_slash_and_git_suffix(self):
        self.assertEqual(normalize_repo_url("https://github.com/etaHEN/etaHEN/"),
                         "https://github.com/etahen/etahen")
        self.assertEqual(normalize_repo_url("https://github.com/x/y.git"),
                         "https://github.com/x/y")

    def test_parse_extracts_host_owner_repo(self):
        self.assertEqual(parse_repo_url("https://codeberg.org/elmonomalva0/Any-Pad-ps5"),
                         ("codeberg.org", "elmonomalva0", "Any-Pad-ps5"))
        self.assertIsNone(parse_repo_url("not a url"))

    def test_canonical_rejects_document_examples(self):
        for owner in ("me", "owner", "username", "example", "your-org"):
            self.assertIsNone(canonical("github.com", owner, "my-payload"))

    def test_canonical_rejects_hosts_and_documents_that_are_not_repos(self):
        self.assertIsNone(canonical("api.github.com", "x", "y"))
        self.assertIsNone(canonical("github.com", "x", "payloads.json"))
        self.assertIsNone(canonical("github.com", "x", "links.txt"))

    def test_canonical_builds_lowercased_url(self):
        self.assertEqual(canonical("github.com", "ItsPLK", "ps5-Payloads-Mirror"),
                         "https://github.com/itsplk/ps5-payloads-mirror")
