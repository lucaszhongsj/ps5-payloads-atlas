"""Tests for sources."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from tempfile import TemporaryDirectory
from unittest import mock
import json
import unittest
from catalog.collect import collect
from catalog.merge import slots
from catalog.settings import Settings
from catalog.sources import read_manual, read_mirror, source_layers
from catalog import build as build_mod
from catalog import collect as collect_mod
from catalog import observe as observe_mod
from support import ROOT, quiet, write
class Contract(unittest.TestCase):
    def test_layers_are_additional_then_manual_then_mirrors(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp),
                      additional=["https://github.com/a/t"],
                      snapshots={"feed.json": ["https://github.com/b/s"]})
            layers, _ = quiet(lambda: source_layers(s))
            self.assertEqual([(l["name"], l["role"]) for l in layers],
                             [("additional", "intake"), ("manual", "correction"),
                              ("feed", "mirror")])

    def test_missing_additional_list_is_an_error(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp))
            with self.assertRaises(SystemExit):
                quiet(lambda: source_layers(s))

    def test_stray_file_in_manual_is_reported(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            s = write(root, additional=["https://github.com/a/t"])
            (root / "sources" / "manual" / "notes.txt").write_text("hello")
            _, printed = quiet(lambda: source_layers(s))
            self.assertIn("not part of the manual contract", printed)

    def test_shipped_sources_pass_the_same_contract(self):
        settings = Settings(root=ROOT)
        self.assertTrue(read_manual(settings))
        layers, _ = quiet(lambda: source_layers(settings))
        self.assertTrue(layers)

    def test_every_shipped_correction_carries_a_reason(self):
        lines = (ROOT / "sources" / "manual" / "manual.toml").read_text(
            encoding="utf-8").splitlines()
        unreasoned = [f"{i + 1}: {line}" for i, line in enumerate(lines)
                      if line.startswith("[") and not lines[i - 1].startswith("#")]
        self.assertEqual(unreasoned, [],
                         "every table in manual.toml needs a comment above it")

    def test_built_catalogue_never_ships_a_helper_asset(self):
        # the invariant the helper heuristic grades, end to end: observe runs
        # the curated pattern and the heuristic together, build publishes
        # the single file observe picked. each fixture repo ships the payload
        # beside a companion build, like the three real releases this branch
        # fixed; without the heuristic the companion would win whenever the
        # pattern had drifted or gone missing
        repos = ["https://github.com/a/diag-repo",
                 "https://github.com/a/fwprobe-repo",
                 "https://github.com/a/plain-repo",
                 "https://github.com/a/restore-repo"]
        manual = (
            '# comment above every table\n'
            '["https://github.com/a/diag-repo"]\n'
            'asset_pattern = \'^ps5-control-hub-v\\d+\\.elf$\'\n'
            '\n'
            '["https://github.com/a/restore-repo"]\n'
            'asset_pattern = \'^web-browser-fullscreen\'\n')
        releases = {
            "https://github.com/a/fwprobe-repo":
                ["auto-mvfg120.elf", "fwprobe.elf", "mvfg120.elf"],
            "https://github.com/a/restore-repo":
                ["web-browser-fullscreen-v0.1b.elf",
                 "web-browser-restore-v0.1b.elf"],
            "https://github.com/a/diag-repo":
                ["ps5-control-hub-v021.elf",
                 "ps5-control-hub-diag-v021.elf"],
            "https://github.com/a/plain-repo": ["plain.elf"],
        }
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp), additional=repos, manual=manual)
            slots_map, _ = quiet(lambda: slots(s))

            def release_for(url, include_prereleases=False):
                return {"tag_name": "v1.0",
                        "published_at": "2026-10-21T20:55:47Z",
                        "assets": [{"name": n,
                                    "browser_download_url": f"{url}/d/{n}"}
                                   for n in releases[url]]}
            with mock.patch.object(observe_mod, "latest_release",
                                   side_effect=release_for), \
                    mock.patch.object(observe_mod, "repo_metadata",
                                     return_value={"name": "Tool",
                                                  "description": "d"}):
                facts, _ = quiet(lambda: observe_mod.observe(list(slots_map.values())))
            built, _printed = quiet(lambda: build_mod.build(s, slots_map, facts))
            document, _counters = built
        offenders = [p["filename"] for p in document["payloads"]
                    if observe_mod._is_helper(p["filename"])
                    and "helper" not in p["source"].rsplit("/", 1)[-1].lower()]
        self.assertEqual(offenders, [],
                         "built catalogue carries companion builds, not payloads")



class Corrections(unittest.TestCase):
    def test_empty_table_corrects_nothing(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp), additional=[],
                      manual='["https://github.com/a/t"]\n')
            with self.assertRaises(SystemExit):
                read_manual(s)

    def test_unknown_field_is_rejected(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp), additional=[],
                      manual='["https://github.com/a/t"]\nlicense = "MIT"\n')
            with self.assertRaises(SystemExit):
                read_manual(s)

    def test_category_must_be_a_known_name(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp), additional=[],
                      manual='["https://github.com/a/t"]\ncategory = "X"\n')
            with self.assertRaises(SystemExit):
                read_manual(s)

    def test_category_correction_is_read(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp), additional=[],
                      manual='["https://github.com/a/t"]\ncategory = "Games"\n')
            entries = read_manual(s)
        self.assertEqual(entries, [{"url": "https://github.com/a/t", "category": "Games"}])

    def test_unparseable_key_is_rejected(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp), additional=[],
                      manual='["not a url"]\nskip = true\n')
            with self.assertRaises(SystemExit):
                read_manual(s)

    def test_duplicate_table_is_a_toml_error(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp), additional=[],
                      manual='["https://github.com/a/t"]\nskip = true\n'
                                '["https://github.com/a/t"]\nskip = true\n')
            with self.assertRaises(SystemExit):
                read_manual(s)

    def test_skip_must_be_true(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp), additional=[],
                      manual='["https://github.com/a/t"]\nskip = "because"\n')
            with self.assertRaises(SystemExit):
                read_manual(s)

    def test_skip_false_corrects_nothing(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp), additional=[],
                      manual='["https://github.com/a/t"]\nskip = false\n')
            with self.assertRaises(SystemExit):
                read_manual(s)

    def test_asset_pattern_must_compile(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp), additional=[],
                      manual='["https://github.com/a/t"]\nasset_pattern = "(\n')
            with self.assertRaises(SystemExit):
                read_manual(s)



class Manifest(unittest.TestCase):
    def test_mirror_needs_a_url(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp), mirror='["https://github.com/a/feed"]\n')
            with self.assertRaises(SystemExit):
                read_mirror(s)

    def test_mirror_table_takes_nothing_but_a_url(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp),
                      mirror='["https://github.com/a/feed"]\nurl = "https://x"\nbranch = "main"\n')
            with self.assertRaises(SystemExit):
                read_mirror(s)

    def test_key_must_be_a_repository_url(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp), mirror='["not a url"]\nurl = "https://x"\n')
            with self.assertRaises(SystemExit):
                read_mirror(s)

    def test_two_mirrors_cannot_share_a_snapshot(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp),
                      mirror='["https://github.com/Feed/tool"]\nurl = "https://x"\n'
                              '["https://github.com/feed/tool"]\nurl = "https://y"\n')
            with self.assertRaises(SystemExit):
                read_mirror(s)

    def test_snapshot_name_is_derived_from_the_repo(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp),
                      mirror='["https://github.com/SomeOne/My-List"]\nurl = "https://x"\n')
            self.assertEqual(read_mirror(s), {"my-list": "https://x"})

    def test_uncollected_mirror_is_reported_by_lists(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp), additional=[],
                      mirror='["https://github.com/ghost/list"]\nurl = "https://x"\n')
            _, printed = quiet(lambda: source_layers(s))
            self.assertIn("no snapshot yet", printed)



class Ordering(unittest.TestCase):
    def test_unsorted_json_is_rejected(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp),
                      additional=["https://github.com/b/t", "https://github.com/a/t"])
            with self.assertRaises(SystemExit):
                quiet(lambda: source_layers(s))

    def test_order_is_case_insensitive(self):
        with TemporaryDirectory() as tmp:
            # plain code-point order would put B/t2 first; dictionary order does not
            s = write(Path(tmp),
                      additional=["https://github.com/a/t", "https://github.com/B/t2"])
            layers, _ = quiet(lambda: source_layers(s))
            self.assertEqual(layers[0]["entries"],
                             [{"url": "https://github.com/a/t"},
                              {"url": "https://github.com/B/t2"}])

    def test_unsorted_manual_tables_are_rejected(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp), additional=[],
                      manual='["https://github.com/b/t"]\nskip = true\n'
                                '["https://github.com/a/t"]\nskip = true\n')
            with self.assertRaises(SystemExit):
                read_manual(s)

    def test_unsorted_mirror_tables_are_rejected(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp),
                      mirror='["https://github.com/b/feed"]\nurl = "https://x"\n'
                              '["https://github.com/a/feed"]\nurl = "https://y"\n')
            with self.assertRaises(SystemExit):
                read_mirror(s)

    def test_collect_writes_snapshots_in_dictionary_order(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            s = write(root, mirror='["https://github.com/a/feed"]\nurl = "https://x"\n')
            upstream = ["https://github.com/B/two", "https://github.com/a/one"]
            with mock.patch.object(collect_mod, "http_get", return_value=""), \
                 mock.patch.object(collect_mod, "harvest", return_value=upstream):
                collect(s)
            kept = json.loads((root / "sources" / "mirror" / "feed.json").read_text())
            self.assertEqual(kept, ["https://github.com/a/one", "https://github.com/B/two"])
