"""Tests for pipeline."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from tempfile import TemporaryDirectory
import json
import unittest
from catalog.build import build
from catalog.merge import slots
from support import fact, write
class Pipeline(unittest.TestCase):
    def test_slots_plus_facts_become_the_client_document(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = write(root, additional=["https://github.com/Alpha/Tool"],
                             snapshots={"feed.json": ["https://github.com/Beta/Server"]})

            slot_map = slots(settings)
            facts = {"https://github.com/alpha/tool":
                     fact("https://github.com/Alpha/Tool", "Tool", "tool.elf"),
                     "https://github.com/beta/server":
                     fact("https://github.com/Beta/Server", "Server", "server.elf")}

            document, counters = build(settings, slot_map, facts)
            payloads = document["payloads"]
            self.assertEqual(len(payloads), 2)
            self.assertEqual({p["id"] for p in payloads}, {"server", "tool"})
            self.assertEqual({p["filename"] for p in payloads}, {"server.elf", "tool.elf"})
            self.assertTrue(all(p["checksum"] == "a" * 64 for p in payloads))
            self.assertEqual(counters["placeholder"], 0)

    def test_previous_id_is_kept_when_name_changes(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = write(root, additional=["https://github.com/Alpha/Tool"])
            settings.catalogue_file.write_text(json.dumps({"name": "x", "payloads": [
                {"id": "tool-old", "source": "https://github.com/alpha/tool",
                 "name": "Old Name", "filename": "tool.elf"}]}))

            slot_map = slots(settings)
            facts = {"https://github.com/alpha/tool":
                     fact("https://github.com/Alpha/Tool", "New Name", "tool.elf")}
            document, _ = build(settings, slot_map, facts)
            self.assertEqual(document["payloads"][0]["id"], "tool-old")
