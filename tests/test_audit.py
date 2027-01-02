"""Tests for audit."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import unittest
from catalog import audit as audit_mod
from catalog import sources as sources_mod
class AuditSummary(unittest.TestCase):
    def test_lists_each_signal_with_its_repo(self):
        facts = {
            "https://github.com/a/stale": {
                "repo": "https://github.com/a/Stale", "stale_pattern": "^x",
                "ambiguous": None},
            "https://github.com/a/amb": {
                "repo": "https://github.com/a/Amb", "stale_pattern": "",
                "ambiguous": {"candidates": ["a.elf", "b.elf"]}},
        }
        layers = [
            {"name": "manual", "role": sources_mod.CORRECTION,
             "entries": [{"url": "https://github.com/a/gone"}]},
            {"name": "additional", "role": sources_mod.INTAKE, "entries": []},
        ]
        lines = audit_mod.audit_summary(facts, layers)
        self.assertEqual(len(lines), 3)
        joined = "\n".join(lines)
        for url in ("https://github.com/a/Stale", "https://github.com/a/Amb",
                    "https://github.com/a/gone"):
            self.assertIn(url, joined)

    def test_clean_observation_produces_no_signal(self):
        facts = {"a": {"repo": "r", "stale_pattern": "", "ambiguous": None}}
        self.assertEqual(audit_mod.audit_summary(facts, []), [])

    def test_flags_intake_entries_already_listed_or_skipped(self):
        layers = [
            {"name": "additional", "role": sources_mod.INTAKE, "entries": [
                {"url": "https://github.com/a/mirrored"},
                {"url": "https://github.com/a/skipped"},
                {"url": "https://github.com/a/curated"}]},
            {"name": "ps5-payloads-mirror", "role": sources_mod.MIRROR, "entries": [
                {"url": "https://github.com/A/mirrored/"}]},
            {"name": "manual", "role": sources_mod.CORRECTION, "entries": [
                {"url": "https://github.com/a/skipped", "skip": True}]},
        ]
        lines = audit_mod.audit_summary({}, layers)
        self.assertEqual(lines, [
            "intake already mirrored https://github.com/a/mirrored",
            "intake skipped by manual https://github.com/a/skipped",
        ])
