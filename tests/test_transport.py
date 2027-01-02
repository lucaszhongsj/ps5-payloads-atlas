"""Tests for transport."""

import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from catalog.transport import atomic_write_json


class AtomicWriteJson(unittest.TestCase):
    def test_writes_readable_json_and_replaces_the_previous_file(self):
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "payloads.json"
            atomic_write_json(target, {"first": 1})
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"first": 1})
            self.assertTrue(target.read_text(encoding="utf-8").endswith("\n"))
            self.assertEqual(target.stat().st_mode & 0o777, 0o644)

            atomic_write_json(target, {"second": "中文"})
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"second": "中文"})
            self.assertEqual(list(Path(tmp).iterdir()), [target])


if __name__ == "__main__":
    unittest.main()
