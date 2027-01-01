"""The catalogue pipeline, verified end to end and section by section.

One test file mirrors one production module: the classes below are ordered like
the sections of scripts/catalog.py — identity, harvest, the sources contract,
merging, collect, releases, build, failure paths, render, site packaging, the
CLI, and the end-to-end pipeline.
"""

import base64
import contextlib
import hashlib
import io
import json
import subprocess
import sys
import unittest
import urllib.error
from unittest import mock
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import atlas
import catalog
from catalog import (Settings, assign_filenames, assign_ids, build, canonical,
                     choose_proxy, cn_catalogue, cn_proxy_url,
                     collect, checksum_of, derive_category,
                     digest_from_checksum_assets, format_last_update, harvest,
                     source_layers, normalize_repo_url, parse_repo_url, read_mirror,
                     read_manual, render_readme, slots, slugify, payload_table,
                     version_of, write_cn_catalogue, write_readme)

ROOT = Path(__file__).resolve().parents[1]


# ─── fixtures ────────────────────────────────────────────────────────

def write(tmp: Path, additional: list[str] | None = None, manual: str = "",
          mirror: str = "", snapshots: dict[str, list[str]] | None = None) -> Settings:
    """Lay out a sources/ tree: the manual contract plus optional mirror data."""
    root = tmp / "sources"
    (root / "manual").mkdir(parents=True, exist_ok=True)
    (root / "mirror").mkdir(parents=True, exist_ok=True)
    if additional is not None:
        (root / "manual" / "additional.json").write_text(
            json.dumps(additional, indent=2), encoding="utf-8")
    if manual:
        (root / "manual" / "manual.toml").write_text(manual, encoding="utf-8")
    if mirror:
        (root / "mirror" / "mirror.toml").write_text(mirror, encoding="utf-8")
    for name, urls in (snapshots or {}).items():
        (root / "mirror" / name).write_text(json.dumps(urls, indent=2), encoding="utf-8")
    return Settings(root=tmp)


def fact(repo: str, name: str = "Tool", asset: str = "tool.elf",
         reason: str = "") -> dict:
    """One observation; `reason` non-empty means the release could not be read."""
    if reason:
        return {"repo": repo, "canon": "", "name": "", "description": "",
                "tag": "", "published_at": "", "asset_name": "", "asset_url": "",
                "digest": "", "reason": reason,
                "stale_pattern": "", "ambiguous": None, "redundant_pattern": ""}
    return {"repo": repo, "canon": repo.lower(), "name": name, "description": "d",
            "tag": "v1.0", "published_at": "2026-10-21T20:55:47Z",
            "asset_name": asset, "asset_url": f"{repo}/releases/download/v1.0/{asset}",
            "digest": "sha256:" + "A" * 64, "reason": "",
            "stale_pattern": "", "ambiguous": None, "redundant_pattern": ""}


def payload(description="d", version="v1", category="Utilities & Tools") -> dict:
    """A published record, as render sees it."""
    return {"source": "https://github.com/a/tool", "version": version,
            "category": category, "description": description,
            "last_update": "2026-10-22T04:55:47+08:00"}


def quiet(callable_):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        result = callable_()
    return result, out.getvalue()


# ─── URL identity ────────────────────────────────────────────────────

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


# ─── harvest ─────────────────────────────────────────────────────────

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


# ─── sources: contracts ──────────────────────────────────────────────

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
            with mock.patch.object(catalog, "latest_release",
                                   side_effect=release_for), \
                    mock.patch.object(catalog, "repo_metadata",
                                     return_value={"name": "Tool",
                                                  "description": "d"}):
                facts, _ = quiet(lambda: catalog.observe(list(slots_map.values())))
            built, _printed = quiet(lambda: catalog.build(s, slots_map, facts))
            document, _counters = built
        offenders = [p["filename"] for p in document["payloads"]
                    if catalog._is_helper(p["filename"])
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


# ─── sources: dictionary order ───────────────────────────────────────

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
            with mock.patch.object(catalog, "http_get", return_value=""), \
                 mock.patch.object(catalog, "harvest", return_value=upstream):
                collect(s)
            kept = json.loads((root / "sources" / "mirror" / "feed.json").read_text())
            self.assertEqual(kept, ["https://github.com/a/one", "https://github.com/B/two"])


# ─── merging ─────────────────────────────────────────────────────────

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


# ─── audit ───────────────────────────────────────────────────────────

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
            {"name": "manual", "role": catalog.CORRECTION,
             "entries": [{"url": "https://github.com/a/gone"}]},
            {"name": "additional", "role": catalog.INTAKE, "entries": []},
        ]
        lines = catalog.audit_summary(facts, layers)
        self.assertEqual(len(lines), 3)
        joined = "\n".join(lines)
        for url in ("https://github.com/a/Stale", "https://github.com/a/Amb",
                    "https://github.com/a/gone"):
            self.assertIn(url, joined)

    def test_clean_observation_produces_no_signal(self):
        facts = {"a": {"repo": "r", "stale_pattern": "", "ambiguous": None}}
        self.assertEqual(catalog.audit_summary(facts, []), [])

    def test_flags_intake_entries_already_listed_or_skipped(self):
        layers = [
            {"name": "additional", "role": catalog.INTAKE, "entries": [
                {"url": "https://github.com/a/mirrored"},
                {"url": "https://github.com/a/skipped"},
                {"url": "https://github.com/a/curated"}]},
            {"name": "ps5-payloads-mirror", "role": catalog.MIRROR, "entries": [
                {"url": "https://github.com/A/mirrored/"}]},
            {"name": "manual", "role": catalog.CORRECTION, "entries": [
                {"url": "https://github.com/a/skipped", "skip": True}]},
        ]
        lines = catalog.audit_summary({}, layers)
        self.assertEqual(lines, [
            "intake already mirrored https://github.com/a/mirrored",
            "intake skipped by manual https://github.com/a/skipped",
        ])


# ─── collect ─────────────────────────────────────────────────────────

class ShrinkGuard(unittest.TestCase):
    def test_shrink_over_threshold_is_refused_without_force(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            s = write(root, snapshots={"feed.json": [f"https://github.com/a/r{i}"
                                                     for i in range(20)]},
                      mirror='["https://github.com/a/feed"]\nurl = "https://x"\n')
            smaller = [f"https://github.com/a/r{i}" for i in range(5)]
            with mock.patch.object(catalog, "http_get", return_value=""), \
                 mock.patch.object(catalog, "harvest", return_value=smaller):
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
            with mock.patch.object(catalog, "http_get", return_value=""), \
                 mock.patch.object(catalog, "harvest", return_value=smaller):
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


# ─── releases asset selection ────────────────────────────────────────

class AssetSelection(unittest.TestCase):
    def test_orbis_counts_as_the_ps4_build(self):
        assets = [{"name": "patch-bundle-orbis.elf", "browser_download_url": ""},
                  {"name": "patch-bundle-prospero.elf", "browser_download_url": ""}]
        chosen, *_ = catalog.pick_asset(assets, "", "https://github.com/a/b")
        self.assertEqual(chosen["name"], "patch-bundle-prospero.elf")

    def test_literal_ps4_still_excluded(self):
        assets = [{"name": "ftpsrv-ps4.elf", "browser_download_url": ""},
                  {"name": "ftpsrv-ps5.elf", "browser_download_url": ""}]
        chosen, *_ = catalog.pick_asset(assets, "", "https://github.com/a/b")
        self.assertEqual(chosen["name"], "ftpsrv-ps5.elf")

    def test_companion_builds_never_outrank_the_payload(self):
        # one property over the whole vocabulary: whatever companion name
        # shape upstream ships, the payload must be what gets published
        for token in catalog.HELPER_TOKENS + catalog.PROBE_SUBSTRINGS:
            for companion in (f"mytool-{token}.elf", f"mytool-{token}-v2.elf"):
                assets = [{"name": "mytool.elf", "browser_download_url": ""},
                          {"name": companion, "browser_download_url": ""}]
                chosen, *_ = catalog.pick_asset(assets, "",
                                               "https://github.com/a/b")
                self.assertEqual(chosen["name"], "mytool.elf",
                                 f"{companion} outranked the payload")

    def test_latest_token_is_not_a_helper_marker(self):
        # substring matching would call "latest" a test build; token
        # matching must not
        assets = [{"name": "mvfg-latest.elf", "browser_download_url": ""},
                  {"name": "mvfg-restore.elf", "browser_download_url": ""}]
        chosen, *_ = catalog.pick_asset(assets, "", "https://github.com/a/b")
        self.assertEqual(chosen["name"], "mvfg-latest.elf")


# ─── releases digest ─────────────────────────────────────────────────

class DigestFromChecksumAssets(unittest.TestCase):
    def test_coreutils_sums_matched_by_basename(self):
        assets = [{"name": "app.elf", "browser_download_url": "https://example/d"},
                  {"name": "SHA256SUMS", "browser_download_url": "https://example/s"}]
        body = f"{'a' * 64}  app.elf\n{'b' * 64}  notes.txt\n"
        with mock.patch.object(catalog, "http_get", return_value=body):
            self.assertEqual(digest_from_checksum_assets(assets, "app.elf"),
                             f"sha256:{'a' * 64}")

    def test_binary_mode_marker_and_path_are_stripped(self):
        assets = [{"name": "tool.elf", "browser_download_url": "https://example/d"},
                  {"name": "SHA256SUMS", "browser_download_url": "https://example/s"}]
        body = f"{'a' * 64} *dir/tool.elf\n"
        with mock.patch.object(catalog, "http_get", return_value=body):
            self.assertEqual(digest_from_checksum_assets(assets, "tool.elf"),
                             f"sha256:{'a' * 64}")

    def test_single_asset_sha256_attachment_with_bare_digest(self):
        assets = [{"name": "AnyPad-PS5-0.9.5-beta.elf",
                   "browser_download_url": "https://example/d"},
                  {"name": "AnyPad-PS5-0.9.5-beta.elf.sha256",
                   "browser_download_url": "https://example/s"}]
        with mock.patch.object(catalog, "http_get", return_value=f"{'b' * 64}\n"):
            self.assertEqual(digest_from_checksum_assets(
                assets, "AnyPad-PS5-0.9.5-beta.elf"), f"sha256:{'b' * 64}")

    def test_unmatched_names_degrade_to_no_checksum(self):
        assets = [{"name": "app.elf", "browser_download_url": "https://example/d"},
                  {"name": "SHA256SUMS", "browser_download_url": "https://example/s"}]
        body = f"{'a' * 64}  something-else.elf\n"
        with mock.patch.object(catalog, "http_get", return_value=body):
            self.assertEqual(digest_from_checksum_assets(assets, "app.elf"), "")

    def test_fetch_failure_degrades_to_no_checksum(self):
        assets = [{"name": "app.elf", "browser_download_url": "https://example/d"},
                  {"name": "SHA256SUMS", "browser_download_url": "https://example/s"}]
        with mock.patch.object(catalog, "http_get", side_effect=OSError("down")):
            self.assertEqual(digest_from_checksum_assets(assets, "app.elf"), "")

    def test_no_checksum_attachment_is_a_no_op(self):
        assets = [{"name": "app.elf", "browser_download_url": "https://example/d"},
                  {"name": "README.md", "browser_download_url": "https://example/r"}]
        self.assertEqual(digest_from_checksum_assets(assets, "app.elf"), "")

    def test_malformed_lines_are_skipped_not_fatal(self):
        assets = [{"name": "app.elf", "browser_download_url": "https://example/d"},
                  {"name": "SHA256SUMS", "browser_download_url": "https://example/s"}]
        body = f"not-a-hash  app.elf\n\n{'a' * 64}  app.elf\n"
        with mock.patch.object(catalog, "http_get", return_value=body):
            self.assertEqual(digest_from_checksum_assets(assets, "app.elf"),
                             f"sha256:{'a' * 64}")


# ─── releases: which release counts ──────────────────────────────────

class LatestRelease(unittest.TestCase):
    STABLE = {"tag_name": "v1.0", "draft": False, "prerelease": False}
    PRERELEASE = {"tag_name": "v1.1-rc1", "draft": False, "prerelease": True}
    DRAFT = {"tag_name": "v1.2", "draft": True, "prerelease": False}

    def test_newer_prerelease_wins_over_older_stable(self):
        with mock.patch.object(catalog, "gh_api",
                               return_value=[self.PRERELEASE, self.STABLE]):
            release = catalog.latest_release("https://github.com/a/tool",
                                            include_prereleases=True)
        self.assertEqual(release["tag_name"], "v1.1-rc1")

    def test_draft_on_top_does_not_hide_the_newest_published(self):
        with mock.patch.object(catalog, "gh_api",
                               return_value=[self.DRAFT, self.PRERELEASE, self.STABLE]):
            release = catalog.latest_release("https://github.com/a/tool",
                                           include_prereleases=True)
        self.assertEqual(release["tag_name"], "v1.1-rc1")

    def test_stable_only_repo_is_unchanged(self):
        with mock.patch.object(catalog, "gh_api", return_value=[self.STABLE]):
            release = catalog.latest_release("https://github.com/a/tool")
        self.assertEqual(release["tag_name"], "v1.0")

    def test_forgejo_lists_use_the_limit_page(self):
        with mock.patch.object(catalog, "forgejo_api",
                               return_value=[self.PRERELEASE]) as api:
            release = catalog.latest_release("https://codeberg.org/a/tool",
                                          include_prereleases=True)
        api.assert_called_once_with("codeberg.org", "repos/a/tool/releases?limit=10")
        self.assertEqual(release["tag_name"], "v1.1-rc1")

    def test_no_releases_is_none(self):
        with mock.patch.object(catalog, "gh_api", return_value=[]):
            self.assertIsNone(catalog.latest_release("https://github.com/a/tool"))

    def test_default_takes_the_newest_stable(self):
        with mock.patch.object(catalog, "gh_api",
                               return_value=[self.PRERELEASE, self.STABLE]):
            release = catalog.latest_release("https://github.com/a/tool",
                                             include_prereleases=False)
        self.assertEqual(release["tag_name"], "v1.0")

    def test_default_returns_none_when_only_prereleases(self):
        with mock.patch.object(catalog, "gh_api", return_value=[self.PRERELEASE]):
            self.assertIsNone(catalog.latest_release("https://github.com/a/tool",
                                                     include_prereleases=False))

# ─── build: field shaping ────────────────────────────────────────────

class FieldShaping(unittest.TestCase):
    def test_version_strips_project_prefix_only_when_followed_by_v_number(self):
        self.assertEqual(version_of("file-explorer-v0.2.1"), "v0.2.1")
        self.assertEqual(version_of("nightly-20250901"), "nightly-20250901")
        self.assertEqual(version_of("v1.0"), "v1.0")

    def test_checksum_accepts_only_64_hex_digits(self):
        digest = "sha256:" + "A" * 64
        self.assertEqual(checksum_of(digest), "a" * 64)
        self.assertEqual(checksum_of("sha256:short"), "")
        self.assertEqual(checksum_of(""), "")

    def test_last_update_is_iso_with_utc_plus_8(self):
        self.assertEqual(format_last_update("2026-10-21T20:55:47Z"),
                         "2026-10-22T04:55:47+08:00")
        self.assertEqual(format_last_update(""), "")

    def test_category_rules_cover_upstream_vocabulary(self):
        # Every category of upstream itsPLK/ps5-payloads-mirror is derivable,
        # and the two traps stay out: a game mod loader is a Games payload,
        # not a Loaders one, and "jailbroken"/"save" in a description do not
        # pull an ordinary tool into System & Jailbreak or Files & Saves.
        cases = [
            ("elfldr", "", "Loaders"),
            ("ps5-linux-loader", "", "Loaders"),
            ("ps5-webkit-autoloader", "", "Loaders"),
            ("kstuff-lite", "", "System & Jailbreak"),
            ("nexHEN", "", "System & Jailbreak"),
            ("PS5-Lapy-JB-Daemon", "", "System & Jailbreak"),
            ("VIModLoader", "", "Games"),
            ("VI-Patch", "", "Games"),
            ("NeoEnabler",
             "Allows PS4 games with no PS4 Pro Support to receive patches via "
             "illusionyy's ps-patch-system that can unlock higher resolutions",
             "Games"),
            ("ShadowMountPlus", "", "Games"),
            ("garlic-savemgr", "", "Files & Saves"),
            ("Haul", "PS5 game storage and file manager for jailbroken consoles.",
             "Files & Saves"),
            ("ftpsrv", "", "Networking & Servers"),
            ("orbit-play-ps5", "Remote Play helper for jailbroken PS5s (requires PC app)",
             "Networking & Servers"),
            ("klogsrv", "", "Monitoring & Debugging"),
            ("PrefBar", "On-screen performance overlay: FPS, CPU/GPU, temperatures, fan, memory",
             "Monitoring & Debugging"),
            ("ps5-homeassistant",
             "Your jailbroken PS5 as a Home Assistant device: a payload that publishes "
             "temperatures, power, FPS and more", "Monitoring & Debugging"),
            ("ps5-date-time-sync", "", "Utilities & Tools"),
            ("PS5-LiteJB", "100% Offline PS5 homescreen WebKit autoloader (3.00-13.60) "
                           "with Wobkot Relapse, Poops fallback", "Loaders"),
            ("PS5-NetDis", "", "Monitoring & Debugging"),
            ("ps5-dualsense-overlay",
             "On-screen DualSense controller overlay for a PS5 running homebrew.",
             "Monitoring & Debugging"),
            ("ps5-questLamp", "A native PlayStation 5 game information and statistics overlay",
             "Utilities & Tools"),
            ("np-fake-signin", "", "Utilities & Tools"),
            ("Kacpers-PS5-Account-Activator",
             "All-in-one offline PS5 Account Activator & NP Fake Sign-in payload",
             "Utilities & Tools"),
            ("ps5-account-tools", "", "Utilities & Tools"),
            ("PoorDS4", "Use a wireless DualShock 4 in native PS5 games on jailbroken consoles.",
             "Utilities & Tools"),
            ("hush", "Turns off recent-gameplay recording. With nothing encoded, there is "
                     "nothing for the console to save.", "Utilities & Tools"),
            ("random-tool", "", "Utilities & Tools"),
        ]
        for name, description, expected in cases:
            with self.subTest(name=name):
                self.assertEqual(derive_category(name, description), expected)

    def test_manual_category_overrides_derived_one(self):
        with TemporaryDirectory() as tmp:
            s = write(Path(tmp), additional=["https://github.com/a/tool"],
                      manual='["https://github.com/a/tool"]\ncategory = "Games"\n')
            slot_map, _ = quiet(lambda: slots(s))
            built, _ = quiet(lambda: build(
                s, slot_map, {"https://github.com/a/tool": fact("https://github.com/a/tool",
                                                                 name="ftpsrv")}))
            document, _ = built
        self.assertEqual(document["payloads"][0]["category"], "Games")

    def test_upstream_labels_still_hold(self):
        # Every itsPLK/ps5-payloads-mirror entry that is also in this catalogue,
        # with the category upstream gives it (payloads_v2.json). The rules
        # must keep agreeing with that vocabulary entry by entry.
        labels = [
            ("ps5upload", "Networking & Servers"),
            ("NeoEnabler", "Games"),
            ("garlic-savemgr", "Files & Saves"),
            ("zftpd", "Networking & Servers"),
            ("ps5-web-file-manager", "Files & Saves"),
            ("ps5-disk-space-analyzer", "Files & Saves"),
            ("ps5-webkit-autoloader", "Loaders"),
            ("onionHEN", "System & Jailbreak"),
            ("ps4mount", "Games"),
            ("ps5-date-time-sync", "Utilities & Tools"),
            ("ps5-linux-loader", "Loaders"),
            ("ps5-pkg-manager", "Games"),
            ("CheatRunner", "Games"),
            ("ps5debug-NG", "Monitoring & Debugging"),
            ("ps5-dump-forge", "Games"),
            ("PSWloader", "Loaders"),
            ("PrefBar", "Monitoring & Debugging"),
            ("WelcomeHubActivator", "Utilities & Tools"),
            ("BFpilot", "Files & Saves"),
            ("kstuff-ng", "System & Jailbreak"),
            ("nanoDNS", "Networking & Servers"),
            ("ShadowMountPlus", "Games"),
            ("ftpsrv", "Networking & Servers"),
            ("ftpsrv", "Networking & Servers"),
            ("ps5-exporter", "Monitoring & Debugging"),
            ("ps-patch-system", "Games"),
            ("PS5Save", "Files & Saves"),
            ("elfldr", "Loaders"),
            ("orbit-play-ps5", "Networking & Servers"),
            ("LiveShell", "Utilities & Tools"),
            ("ps5-web-browser-fullscreen", "Utilities & Tools"),
            ("ps5-smbd", "Networking & Servers"),
            ("ps5-homeassistant", "Monitoring & Debugging"),
            ("ps5-app-dumper", "Games"),
            ("kstuff-lite", "System & Jailbreak"),
            ("websrv", "Networking & Servers"),
            ("shsrv", "Networking & Servers"),
            ("klogsrv", "Monitoring & Debugging"),
            ("PS5-Lapy-JB-Daemon", "System & Jailbreak"),
            ("BackPork", "Games"),
        ]
        descriptions = {
            "NeoEnabler": "Allows PS4 games with no PS4 Pro Support to receive patches "
                          "via illusionyy's ps-patch-system that can unlock higher resolutions",
            "orbit-play-ps5": "Remote Play helper for jailbroken PS5s (requires PC app)",
            "BackPork": "Lets you sideload system libraries into PS5 games",
        }
        for name, expected in labels:
            with self.subTest(name=name):
                self.assertEqual(derive_category(name, descriptions.get(name, "")), expected)

    def test_category_rules_reject_lookalike_words(self):
        self.assertEqual(derive_category("ps5-service-manager", ""), "Utilities & Tools")
        self.assertEqual(derive_category("ps5-device-info", ""), "Utilities & Tools")
        self.assertEqual(derive_category("hudson-tool", ""), "Utilities & Tools")
        self.assertEqual(derive_category("ps5-config-sync",
                                         "Saves your controller settings to USB"),
                         "Utilities & Tools")
        self.assertEqual(derive_category("ps5-save-mounter",
                                         "Save mounter for jailbroken PS5"),
                         "Files & Saves")


class IdsAndFilenames(unittest.TestCase):
    def test_ids_are_pinned_across_runs(self):
        items = [{"id": "", "name": "Renamed Tool", "source": "https://github.com/a/tool"}]
        assign_ids(items, {"https://github.com/a/tool": "tool-old-slug"})
        self.assertEqual(items[0]["id"], "tool-old-slug")

    def test_id_collisions_get_numeric_suffix(self):
        items = [{"id": "", "name": "Tool", "source": "https://github.com/a/tool"},
                 {"id": "", "name": "Tool", "source": "https://github.com/b/tool"}]
        assign_ids(items, {})
        self.assertEqual([p["id"] for p in items], ["tool", "tool-2"])

    def test_slug_matches_the_client_on_consecutive_dots(self):
        # the client inserts a hyphen on consecutive dots (the first '.' sets
        # lastDash=false, the second '.' falls into the else branch) — the quirk
        # must be replicated exactly.
        self.assertEqual(slugify("Foo..Bar"), "foo.-bar")
        self.assertEqual(slugify("_tool."), "tool")

    def test_filenames_are_lowercased(self):
        items = [{"id": "cheat", "filename": "", "_asset_name": "CheatRunner.elf",
                  "source": "https://github.com/a/cheat"}]
        assign_filenames(items)
        self.assertEqual(items[0]["filename"], "cheatrunner.elf")

    def test_collision_falls_back_to_id_not_overwrite(self):
        items = [{"id": "a-kstuff", "filename": "", "_asset_name": "kstuff.elf",
                  "source": "https://github.com/a/kstuff"},
                 {"id": "b-kstuff", "filename": "", "_asset_name": "kstuff.elf",
                  "source": "https://github.com/b/kstuff"}]
        assign_filenames(items)
        self.assertEqual([p["filename"] for p in items],
                         ["kstuff.elf", "b-kstuff.elf"])

    def test_placeholder_does_not_claim_an_install_name(self):
        items = [{"id": "ghost", "filename": "", "_asset_name": "",
                  "source": "https://github.com/a/ghost"}]
        assign_filenames(items)
        self.assertEqual(items[0]["filename"], "")


# ─── build failure path ──────────────────────────────────────────────

class FailurePath(unittest.TestCase):
    def test_transient_failure_carries_the_last_good_record(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = write(root, additional=["https://github.com/Alpha/Tool"])
            settings.catalogue_file.write_text(json.dumps({"name": "x", "payloads": [
                {"id": "tool", "source": "https://github.com/alpha/tool", "name": "Tool",
                 "filename": "tool.elf", "url": "https://example/tool.elf",
                 "version": "v1.0", "checksum": "a" * 64}]}))

            slot_map = slots(settings)
            facts = {"https://github.com/alpha/tool":
                     fact("https://github.com/Alpha/Tool",
                          reason="no release found (or repo unreachable)")}
            document, counters = build(settings, slot_map, facts)

            self.assertEqual(counters["carried"], 1)
            self.assertEqual(len(document["payloads"]), 1)
            kept = document["payloads"][0]
            self.assertEqual(kept["filename"], "tool.elf")
            self.assertEqual(kept["url"], "https://example/tool.elf")

    def test_carry_over_refreshes_category_under_current_rules(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = write(root, additional=["https://github.com/Alpha/Tool"])
            settings.catalogue_file.write_text(json.dumps({"name": "x", "payloads": [
                {"id": "tool", "source": "https://github.com/alpha/tool", "name": "ftpsrv",
                 "filename": "ftpsrv.elf", "url": "https://example/tool.elf",
                 "version": "v1.0", "checksum": "a" * 64, "category": "Utilities & Tools"}]}))
            slot_map = slots(settings)
            facts = {"https://github.com/alpha/tool":
                     fact("https://github.com/Alpha/Tool", reason="no release found")}
            document, counters = build(settings, slot_map, facts)
        self.assertEqual(counters["carried"], 1)
        self.assertEqual(document["payloads"][0]["category"], "Networking & Servers")

    def test_carry_over_takes_the_manual_category_override(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = write(root, additional=["https://github.com/Alpha/Tool"],
                             manual='["https://github.com/Alpha/Tool"]\ncategory = "Games"\n')
            settings.catalogue_file.write_text(json.dumps({"name": "x", "payloads": [
                {"id": "tool", "source": "https://github.com/alpha/tool", "name": "ftpsrv",
                 "filename": "ftpsrv.elf", "url": "https://example/tool.elf",
                 "version": "v1.0", "checksum": "a" * 64, "category": "Utilities & Tools"}]}))
            slot_map, _ = quiet(lambda: slots(settings))
            facts = {"https://github.com/alpha/tool":
                     fact("https://github.com/Alpha/Tool", reason="no release found")}
            document, counters = build(settings, slot_map, facts)
        self.assertEqual(counters["carried"], 1)
        self.assertEqual(document["payloads"][0]["category"], "Games")

    def test_never_resolved_record_stays_out_of_the_artifact(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = write(root, additional=["https://github.com/Alpha/Tool"])

            slot_map = slots(settings)
            facts = {"https://github.com/alpha/tool":
                     fact("https://github.com/Alpha/Tool",
                          reason="no release found (or repo unreachable)")}
            document, counters = build(settings, slot_map, facts)

            self.assertEqual(document["payloads"], [])
            self.assertEqual(counters["placeholder"], 1)
            self.assertEqual(counters["carried"], 0)

    def test_redirected_slot_carries_over_via_prior_known_canon(self):
        # A slot URL differs from the published record's `source` (an upstream
        # redirect or rename). When a later fetch fails, carry-over must still
        # find that record through the canon learned on a prior good run,
        # while two distinct forks of the same repo name never match by guess.
        with TemporaryDirectory() as tmp:
            settings = write(Path(tmp),
                             additional=["https://forgejo.example.org/owner/tool"],
                             snapshots={"feed.json": ["https://github.com/fork/tool"]})
            settings.facts_file.parent.mkdir(parents=True)
            settings.facts_file.write_text(json.dumps({"observations": {
                "https://forgejo.example.org/owner/tool": {
                    "repo": "https://forgejo.example.org/owner/tool",
                    "canon": "https://github.com/new-owner/tool"},
            }}), encoding="utf-8")
            settings.catalogue_file.write_text(json.dumps({"name": "x", "payloads": [
                {"id": "tool", "source": "https://github.com/new-owner/tool", "name": "Tool",
                 "filename": "tool.elf", "url": "https://example/tool.elf",
                 "version": "v1.0", "checksum": "a" * 64, "category": "Utilities & Tools"}]}),
                encoding="utf-8")
            slot_map, _ = quiet(lambda: slots(settings))
            facts = {
                "https://forgejo.example.org/owner/tool":
                    fact("https://forgejo.example.org/owner/tool",
                         reason="no release found (or repo unreachable)"),
                "https://github.com/fork/tool":
                    fact("https://github.com/fork/tool",
                         reason="no release found (or repo unreachable)"),
            }
            known = catalog.known_canon_map(settings)
            catalog.carry_known_canon(facts, known)
            self.assertEqual(facts["https://forgejo.example.org/owner/tool"]["canon"],
                             "https://github.com/new-owner/tool")
            self.assertTrue(facts["https://forgejo.example.org/owner/tool"]["reason"])
            self.assertEqual(facts["https://forgejo.example.org/owner/tool"]["asset_url"], "")
            document, counters = build(settings, slot_map, facts)
        self.assertEqual(counters["carried"], 1)
        self.assertEqual(counters["placeholder"], 1)
        sources = {p["source"] for p in document["payloads"]}
        self.assertEqual(sources, {"https://github.com/new-owner/tool"})


# ─── icons: repo-bundled icons or owner avatars ─────────────────────

class Icons(unittest.TestCase):
    URI_A = "data:image/png;base64,QUFB"
    URI_B = "data:image/png;base64,QkJC"
    REPO_ONE = "https://github.com/Owner/one"
    REPO_TWO = "https://github.com/owner/two"
    REPO_OTHER = "https://github.com/other/three"
    AVATAR_OWNER = "https://github.com/owner.png"
    AVATAR_OTHER = "https://github.com/other.png"

    def doc(self):
        return {"name": "atlas", "payloads": [
            {"id": "one", "source": self.REPO_ONE},
            {"id": "two", "source": self.REPO_TWO},
            {"id": "three", "source": self.REPO_OTHER},
            {"id": "four", "source": "https://codeberg.org/someone/four", "author": "mike.de.berger"},
        ]}

    def resolve(self, repo_url, **kwargs):
        """Test suggest(): use a repo icon only for /one, otherwise fall back."""
        if repo_url.endswith("/one"):
            return "https://raw.githubusercontent.com/Owner/one/main/assets/icon0.png"
        return None

    def test_non_github_source_uses_valid_github_author_login(self):
        calls = []

        def fetch(source):
            calls.append(source)
            return self.URI_A if source == "https://github.com/earthonion.png" else None

        doc = {"name": "x", "payloads": [
            {"id": "forgejo", "source": "https://git.etawen.dev/earthonion/np-fake-signin",
             "author": "earthonion"},
            {"id": "dotauthor", "source": "https://codeberg.org/a/b",
             "author": "mike.de.berger"},
            {"id": "missing", "source": "https://codeberg.org/c/d", "author": "nobodyhere"},
        ]}
        (updated, icons, _), _ = quiet(lambda: catalog.fill_icons(
            doc, fetch, lambda repo: None))
        self.assertEqual(calls, ["https://github.com/earthonion.png", "https://github.com/nobodyhere.png"])
        by_id = {p["id"]: p for p in updated["payloads"]}
        self.assertIn("icon_key", by_id["forgejo"])
        self.assertNotIn("icon_key", by_id["dotauthor"])
        self.assertNotIn("icon_key", by_id["missing"])

    def test_one_fetch_per_source_and_owners_payloads_share_one_entry(self):
        calls = []

        def fetch(source):
            calls.append(source)
            return self.URI_A if source == self.AVATAR_OWNER else self.URI_B

        updated, icons, report = catalog.fill_icons(self.doc(), fetch, self.resolve)
        self.assertEqual(sorted(calls), sorted([self.AVATAR_OWNER, self.AVATAR_OTHER,
                                               "https://raw.githubusercontent.com/Owner/one/main/assets/icon0.png"]))
        by_id = {p["id"]: p for p in updated["payloads"]}
        key_a = hashlib.sha256(self.URI_A.encode()).hexdigest()
        self.assertEqual(by_id["two"]["icon_key"], key_a)
        self.assertNotEqual(by_id["one"]["icon_key"], key_a)
        self.assertNotEqual(by_id["three"]["icon_key"], key_a)
        self.assertNotIn("icon_key", by_id["four"])
        self.assertEqual(icons[key_a], self.URI_A)
        self.assertEqual(len(icons), 2)
        self.assertTrue(updated["icons_url"].startswith("icons.json?v="))

    def test_repo_bundled_icon_takes_priority_over_owner_avatar(self):
        bundled = "https://raw.githubusercontent.com/Owner/one/main/assets/icon0.png"
        calls = []

        def fetch(source):
            calls.append(source)
            return self.URI_B if source == bundled else self.URI_A

        updated, icons, report = catalog.fill_icons(
            self.doc(), fetch, lambda repo: bundled if repo.endswith("/one") else None)
        by_id = {p["id"]: p for p in updated["payloads"]}
        self.assertEqual(by_id["one"]["icon_key"], hashlib.sha256(self.URI_B.encode()).hexdigest())
        self.assertEqual(by_id["two"]["icon_key"], hashlib.sha256(self.URI_A.encode()).hexdigest())
        self.assertEqual(len(icons), 2)
        self.assertEqual(report["bundled"], 1)
        self.assertEqual(report["avatar"], 2)
        self.assertEqual(report["skipped"], ["four"])
        self.assertNotIn(self.REPO_ONE, calls)
        self.assertIn(self.AVATAR_OWNER, calls)

    def test_identical_image_bytes_share_one_catalog_entry(self):
        updated, icons, report = catalog.fill_icons(self.doc(), lambda source: self.URI_A, self.resolve)
        self.assertEqual(len(icons), 1)
        keys = {p["icon_key"] for p in updated["payloads"] if "icon_key" in p}
        self.assertEqual(len(keys), 1)

    def test_failed_or_unusable_source_is_skipped_without_blocking(self):
        def fetch(source):
            if source == self.AVATAR_OWNER:
                raise OSError("boom")
            return None

        (updated, icons, report), printed = quiet(lambda: catalog.fill_icons(self.doc(), fetch, self.resolve))
        self.assertEqual(icons, {})
        self.assertNotIn("icons_url", updated)
        self.assertTrue(all("icon_key" not in p for p in updated["payloads"]))
        self.assertIn("owner", printed)
        self.assertIn("other", printed)

    def test_fill_replaces_stale_keys_without_mutating_input(self):
        document = self.doc()
        document["payloads"][0]["icon_key"] = "stale"
        document["icons_url"] = "icons.json?v=old"
        updated, _, report = catalog.fill_icons(document, lambda source: self.URI_B, self.resolve)
        self.assertEqual(list(updated), ["name", "icons_url", "payloads"])
        self.assertNotEqual(updated["icons_url"], "icons.json?v=old")
        self.assertNotIn("icon_key", updated["payloads"][3])
        self.assertEqual(document["payloads"][0]["icon_key"], "stale")

    def test_no_icons_omits_stale_icons_url(self):
        document = {"name": "atlas", "icons_url": "icons.json?v=old",
                    "payloads": [{"id": "x", "source": "https://codeberg.org/a/b"}]}
        updated, icons, report = catalog.fill_icons(document, lambda source: self.URI_A, self.resolve)
        self.assertEqual(icons, {})
        self.assertNotIn("icons_url", updated)

    def test_resolve_icon_source_handles_aliases(self):
        self.assertEqual(catalog.resolve_icon_source("@owner"), "https://github.com/owner.png")
        self.assertEqual(catalog.resolve_icon_source("https://github.com/owner"),
                         "https://github.com/owner.png")
        self.assertEqual(catalog.resolve_icon_source("data:image/png;base64,QUFB"),
                         "data:image/png;base64,QUFB")
        blob = "https://github.com/owner/repo/blob/main/assets/icon.png"
        self.assertEqual(catalog.resolve_icon_source(blob),
                         "https://raw.githubusercontent.com/owner/repo/main/assets/icon.png")

    def test_suggest_icon_source_prefers_bundled_paths_in_order(self):
        hits = {
            "https://raw.githubusercontent.com/o/r/main/icon0.png": (b"PNG", "image/png"),
        }

        def get(url, timeout=30):
            if url in hits:
                return hits[url]
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)

        source = catalog.suggest_icon_source("https://github.com/o/r", get)
        self.assertEqual(source, "https://raw.githubusercontent.com/o/r/main/icon0.png")
        self.assertEqual(catalog.suggest_icon_source("https://github.com/o/r", get), source)

    def test_convert_image_to_data_uri_shrinks_and_rejects_webp(self):
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (512, 512), (200, 30, 20)).save(buf, format="PNG")
        uri = catalog.convert_image_to_data_uri(
            "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(),
            lambda url: (buf.getvalue(), "image/png"))
        self.assertTrue(uri.startswith("data:image/"))
        self.assertLess(len(uri), catalog.ICON_URI_LIMIT)
        with Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))) as img:
            self.assertLessEqual(max(img.size), 128)
        webp = io.BytesIO()
        Image.new("RGB", (16, 16)).save(webp, format="WEBP")
        self.assertIsNone(catalog.convert_image_to_data_uri(
            "data:image/webp;base64," + base64.b64encode(webp.getvalue()).decode()))

    def test_convert_image_to_data_uri_falls_back_to_smaller_jpeg(self):
        import os
        from PIL import Image
        buf = io.BytesIO()
        Image.frombytes("RGB", (128, 128), os.urandom(128 * 128 * 3)).save(buf, format="PNG")
        uri = catalog.convert_image_to_data_uri(
            "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(),
            lambda url: (buf.getvalue(), "image/png"))
        self.assertTrue(uri.startswith("data:image/jpeg;base64,"))
        self.assertLess(len(uri), catalog.ICON_URI_LIMIT)

    def test_convert_image_to_data_uri_preserves_svg(self):
        svg = b"<!-- comment --><svg xmlns='http://www.w3.org/2000/svg'></svg>"
        uri = catalog.convert_image_to_data_uri(
            "https://example.org/icon.svg", lambda url: (svg, "image/svg+xml"))
        self.assertTrue(uri.startswith("data:image/svg+xml;base64,"))
        self.assertNotIn("comment", base64.b64decode(uri.split(",", 1)[1]).decode())

    def test_report_counts_bundled_and_avatar_sources(self):
        bundled = "https://raw.githubusercontent.com/Owner/one/main/assets/icon0.png"

        def fetch(source):
            return self.URI_B if source == bundled else self.URI_A

        _, _, report = catalog.fill_icons(
            self.doc(), fetch, lambda repo: bundled if repo.endswith("/one") else None)
        self.assertEqual(report["bundled"], 1)
        self.assertEqual(report["avatar"], 2)
        self.assertEqual(report["skipped"], ["four"])
        self.assertEqual(report["with_icon"], 3)
        self.assertEqual(report["total"], 4)

    def test_stats_line_includes_icon_coverage(self):
        doc = {"name": "atlas", "payloads": [
            {"id": "a", "source": self.REPO_ONE, "category": "Games", "icon_key": "k1"},
            {"id": "b", "source": self.REPO_TWO, "category": "Games"},
        ]}
        line = catalog.stats_line(doc["payloads"], {"k1": self.URI_A})
        self.assertIn("2 records", line)
        self.assertIn("1/2 payloads (50.0%)", line)
        self.assertIn("1 distinct", line)

    def test_render_readme_writes_coverage_into_stats_block(self):
        with TemporaryDirectory() as tmp:
            settings = Settings(root=Path(tmp))
            readme = settings.readme_file
            readme.write_text("<!-- STATS_START -->\n<!-- STATS_END -->\n"
                              "<!-- PAYLOADS_START -->\n<!-- PAYLOADS_END -->\n", encoding="utf-8")
            settings.catalogue_file.write_text(json.dumps({"name": "atlas", "payloads": [
                {"id": "a", "source": self.REPO_ONE, "category": "Games", "icon_key": "k1"},
                {"id": "b", "source": self.REPO_TWO, "category": "Games"},
            ]}), encoding="utf-8")
            settings.icons_file.write_text(json.dumps({"icons": {"k1": self.URI_A}}), encoding="utf-8")
            catalog.render_readme(settings)
            text = readme.read_text(encoding="utf-8")
            self.assertIn("1/2 payloads (50.0%)", text)

    def test_refresh_icons_writes_catalog_and_is_idempotent(self):
        with TemporaryDirectory() as tmp:
            settings = Settings(root=Path(tmp))
            settings.catalogue_file.write_text(json.dumps({"name": "atlas", "payloads": [
                {"id": "one", "source": "https://github.com/a/one"},
                {"id": "two", "source": "https://github.com/b/two"}]}), encoding="utf-8")
            fetch = lambda source: self.URI_A if source == "https://github.com/a.png" else self.URI_B

            _, printed = quiet(lambda: catalog.refresh_icons(settings, fetch))
            icons_text = settings.icons_file.read_text(encoding="utf-8")
            document = json.loads(settings.catalogue_file.read_text(encoding="utf-8"))
            self.assertEqual(len(json.loads(icons_text)["icons"]), 2)
            version = hashlib.sha256(icons_text.encode()).hexdigest()[:12]
            self.assertEqual(document["icons_url"], f"icons.json?v={version}")
            self.assertEqual([p["icon_key"] for p in document["payloads"]],
                             [hashlib.sha256(self.URI_A.encode()).hexdigest(),
                              hashlib.sha256(self.URI_B.encode()).hexdigest()])
            self.assertIn("2 icons, 2/2 payloads", printed)

            _, printed_again = quiet(lambda: catalog.refresh_icons(settings, fetch))
            self.assertIn("unchanged", printed_again)
            self.assertEqual(settings.icons_file.read_text(encoding="utf-8"), icons_text)


# ─── render ──────────────────────────────────────────────────────────

class Table(unittest.TestCase):
    def test_pipes_are_escaped_so_columns_survive(self):
        row = payload_table([payload(description="manager | browser based")]).splitlines()[-1]
        self.assertEqual(row.count(" | "), 4)  # 5 columns → 4 inner separators
        self.assertIn(r"manager \| browser based", row)

    def test_long_descriptions_are_truncated_with_ellipsis(self):
        row = payload_table([payload(description="x" * 200)]).splitlines()[-1]
        self.assertIn("…", row.split(" | ")[3])  # ellipsis lands in the description column
        self.assertLessEqual(len(row), 400)

    def test_empty_version_renders_dash(self):
        self.assertIn("—", payload_table([payload(version="")]))


class Write(unittest.TestCase):
    def test_second_write_changes_nothing(self):
        with TemporaryDirectory() as tmp:
            readme = Path(tmp) / "README.md"
            readme.write_text("<!-- STATS_START -->\n<!-- STATS_END -->\n"
                              "<!-- PAYLOADS_START -->\n<!-- PAYLOADS_END -->\n",
                              encoding="utf-8")
            settings = Settings(root=Path(tmp))
            self.assertTrue(write_readme(settings, [payload()]))
            self.assertFalse(write_readme(settings, [payload()]))

    def test_missing_markers_is_an_error_not_a_silent_skip(self):
        with TemporaryDirectory() as tmp:
            (Path(tmp) / "README.md").write_text("no markers here", encoding="utf-8")
            with self.assertRaises(SystemExit):
                write_readme(Settings(root=Path(tmp)), [payload()])


# ─── site packaging (pure functions) ─────────────────────────────────

class SitePackaging(unittest.TestCase):
    def test_page_is_a_catalogue_app_with_direct_file_links(self):
        page = catalog.page_html()
        self.assertIn("<!DOCTYPE html>", page)
        self.assertIn("<title>PS5 Payloads Atlas</title>", page)
        for expected in ('href="payloads.json"', 'href="payloads-cn.json"', 'href="icons.json"',
                         "fetch('payloads.json')", "fetch('icons.json')", 'id="search"',
                         'id="filters"',
                         'data-copy="https://lucaszhongsj.github.io/ps5-payloads-atlas/payloads.json"',
                         'data-copy="https://cdn.jsdelivr.net/gh/lucaszhongsj/ps5-payloads-atlas@main/payloads-cn.json"'):
            self.assertIn(expected, page)
        # catalogue text is rendered as text nodes, never as HTML
        self.assertIn("issues/new?template=add-repo.yml", page)
        self.assertNotIn("innerHTML", page)
        for column in ('name', 'category', 'version', 'last_update'):
            self.assertIn(f'data-sort="{column}"', page)
        self.assertIn("sort: 'last_update', dir: -1", page)
        self.assertIn("renderSort();", page)

    def test_site_packs_page_catalogues_and_icons(self):
        with TemporaryDirectory() as tmp:
            settings = Settings(root=Path(tmp))
            settings.catalogue_file.write_text(
                '{"name": "x", "icons_url": "icons.json", "payloads": []}', encoding="utf-8")
            settings.cn_catalogue_file.write_text(
                '{"name": "x (CN proxy)", "payloads": []}', encoding="utf-8")
            settings.icons_file.write_text('{"icons": {}}', encoding="utf-8")
            quiet(lambda: atlas.cmd_site(settings, []))
            self.assertEqual((settings.site_dir / "index.html").read_text(encoding="utf-8"),
                             catalog.page_html())
            self.assertTrue((settings.site_dir / "payloads.json").exists())
            self.assertTrue((settings.site_dir / "payloads-cn.json").exists())
            self.assertEqual((settings.site_dir / "icons.json").read_text(encoding="utf-8"),
                             '{"icons": {}}')

    def test_site_packs_without_optional_files(self):
        with TemporaryDirectory() as tmp:
            settings = Settings(root=Path(tmp))
            settings.catalogue_file.write_text('{"name": "x", "payloads": []}', encoding="utf-8")
            quiet(lambda: atlas.cmd_site(settings, []))
            self.assertTrue((settings.site_dir / "index.html").exists())
            self.assertFalse((settings.site_dir / "payloads-cn.json").exists())
            self.assertFalse((settings.site_dir / "icons.json").exists())


# ─── CN proxy view ──────────────────────────────────────────────────

GH = "https://github.com/a/tool/releases/download/v1/tool.elf"


def asset(name: str) -> dict:
    """A routable catalogue record: GitHub release, checksummed, `.elf`."""
    return {"url": f"https://github.com/a/{name}/releases/download/v1/{name}.elf",
            "checksum": "a" * 64}


class FakeResponse:
    """The slice of an http.client response that `probe_proxy` uses."""

    def __init__(self, body=b"", status=200, url="https://p/",
                 content_type="application/octet-stream"):
        self._body, self._offset = body, 0
        self.status = status
        self._url = url
        self.headers = {"Content-Type": content_type}

    def read(self, count=-1):
        chunk = self._body[self._offset:self._offset + count]
        self._offset += len(chunk)
        return chunk

    def read1(self, count=-1):
        return self.read(count)

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class CnProxyView(unittest.TestCase):
    def test_only_checksummed_github_release_downloads_are_routed(self):
        checksum = "a" * 64
        self.assertEqual(cn_proxy_url(GH, checksum, "https://p/"), "https://p/" + GH)
        self.assertEqual(cn_proxy_url(GH, "", "https://p/"), GH)
        self.assertEqual(cn_proxy_url(None, None, "https://p/"), "")
        archive = "https://github.com/a/tool/archive/v1.zip"
        self.assertEqual(cn_proxy_url(archive, checksum, "https://p/"), archive)
        codeberg = "https://codeberg.org/a/tool/releases/download/v1/tool.elf"
        self.assertEqual(cn_proxy_url(codeberg, checksum, "https://p/"), codeberg)

    def test_the_cn_view_does_not_mutate_the_catalogue(self):
        document = {"name": "atlas", "icons_url": "icons.json", "payloads": [asset("tool")]}
        view = cn_catalogue(document, "https://p/")
        self.assertEqual(view["name"], "atlas (CN proxy)")
        self.assertEqual(view["icons_url"], "icons.json")
        self.assertEqual(view["payloads"][0]["url"], "https://p/" + asset("tool")["url"])
        self.assertEqual(document["payloads"][0]["url"], asset("tool")["url"])

    def test_probe_targets_spread_across_the_catalogue(self):
        payloads = [{"url": "https://example.com/x.elf", "checksum": "a" * 64}] + \
                   [asset(f"p{index}") for index in range(5)]
        targets, _ = quiet(lambda: catalog._probe_targets(payloads))
        self.assertEqual(len(targets), 3)
        self.assertEqual(targets[0], payloads[1]["url"])
        self.assertEqual(targets[-1], payloads[-1]["url"])

    def test_probe_targets_are_empty_without_routable_entries(self):
        self.assertEqual(catalog._probe_targets([{"url": "https://example.com/x"}]), [])

    def test_a_served_asset_passes_the_probe(self):
        body = catalog.ELF_MAGIC + b"\0" * 2048
        with mock.patch("urllib.request.urlopen",
                        return_value=FakeResponse(body, status=206, url="https://p/" + GH)):
            self.assertIsNotNone(catalog.probe_proxy("https://p/", GH))

    def test_a_redirect_off_the_proxy_is_a_failure(self):
        body = catalog.ELF_MAGIC + b"\0" * 2048
        with mock.patch("urllib.request.urlopen",
                        return_value=FakeResponse(body, url="https://objects.example/x")):
            self.assertIsNone(catalog.probe_proxy("https://p/", GH))

    def test_a_downgrade_to_http_is_a_failure(self):
        body = catalog.ELF_MAGIC + b"\0" * 2048
        with mock.patch("urllib.request.urlopen",
                        return_value=FakeResponse(body, url="http://p/" + GH)):
            self.assertIsNone(catalog.probe_proxy("https://p/", GH))

    def test_error_pages_and_wrong_magic_are_failures(self):
        cases = [
            FakeResponse(b"<html>blocked</html>", content_type="text/html"),
            FakeResponse(b'{"error":"rate limited"}', content_type="application/json"),
            FakeResponse(b'{"error":"rate limited"}'),
            FakeResponse(b"PK\x03\x04" + b"\0" * 128),
        ]
        for response in cases:
            with self.subTest(content_type=response.headers["Content-Type"]):
                with mock.patch("urllib.request.urlopen", return_value=response):
                    self.assertIsNone(catalog.probe_proxy("https://p/", GH))

    def test_a_bom_prefixed_html_page_is_a_failure(self):
        response = FakeResponse(b"\xef\xbb\xbf<html>blocked</html>")
        with mock.patch("urllib.request.urlopen", return_value=response):
            self.assertIsNone(catalog.probe_proxy("https://p/", GH))

    def test_a_non_success_status_is_a_failure(self):
        for status in (403, 404, 500):
            with self.subTest(status=status):
                response = FakeResponse(catalog.ELF_MAGIC + b"\0" * 64, status=status)
                with mock.patch("urllib.request.urlopen", return_value=response):
                    self.assertIsNone(catalog.probe_proxy("https://p/", GH))

    def test_a_base_without_a_trailing_slash_still_probes(self):
        body = catalog.ELF_MAGIC + b"\0" * 64
        response = FakeResponse(body, url="https://p/" + GH)
        with mock.patch("urllib.request.urlopen", return_value=response) as opener:
            self.assertIsNotNone(catalog.probe_proxy("https://p", GH))
        self.assertEqual(opener.call_args.args[0].full_url, "https://p/" + GH)

    def test_the_probe_stops_at_its_total_deadline(self):
        response = FakeResponse(catalog.ELF_MAGIC + b"\0" * 64)
        ticks = iter([0.0, 0.0, 100.0])
        with mock.patch("urllib.request.urlopen", return_value=response), \
                mock.patch.object(catalog.time, "monotonic",
                                  side_effect=lambda: next(ticks, 100.0)):
            self.assertIsNone(catalog.probe_proxy("https://p/", GH, timeout=5))

    def test_transport_failure_is_a_failure(self):
        with mock.patch("urllib.request.urlopen", side_effect=OSError("boom")):
            self.assertIsNone(catalog.probe_proxy("https://p/", GH))

    def test_the_first_candidate_serving_every_target_wins(self):
        payloads = [asset(f"p{index}") for index in range(3)]
        timings = {"https://dead/": None, "https://live/": 0.4}
        base, _ = quiet(lambda: choose_proxy(
            payloads, ("https://dead/", "https://live/"),
            probe=lambda candidate, url: timings[candidate]))
        self.assertEqual(base, "https://live/")

    def test_one_transient_miss_demotes_to_a_full_pass(self):
        payloads = [asset(f"p{index}") for index in range(3)]

        def probe(candidate, url):
            return None if candidate == "https://partial/" and url.endswith("p1.elf") else 0.1

        base, _ = quiet(lambda: choose_proxy(
            payloads, ("https://partial/", "https://full/"), probe=probe))
        self.assertEqual(base, "https://full/")

    def test_a_majority_falls_back_when_no_candidate_serves_everything(self):
        payloads = [asset(f"p{index}") for index in range(3)]

        def probe(candidate, url):
            return None if url.endswith("p0.elf") else 0.1

        base, output = quiet(lambda: choose_proxy(
            payloads, ("https://partial/",), probe=probe))
        self.assertEqual(base, "https://partial/")
        self.assertIn("falling back", output)

    def test_no_candidate_means_no_view(self):
        payloads = [asset("tool")]
        base, _ = quiet(lambda: choose_proxy(
            payloads, ("https://dead/",), probe=lambda candidate, url: None))
        self.assertIsNone(base)

    def test_write_skips_an_identical_snapshot(self):
        with TemporaryDirectory() as tmp:
            settings = Settings(root=Path(tmp))
            settings.catalogue_file.write_text(json.dumps(
                {"name": "atlas", "payloads": [asset("tool")]}), encoding="utf-8")
            writes = []
            original = catalog.atomic_write_json

            def counting(path, document):
                writes.append(path)
                original(path, document)

            with mock.patch.object(catalog, "atomic_write_json", side_effect=counting):
                write_cn_catalogue(settings, "https://p/")
                write_cn_catalogue(settings, "https://p/")
            self.assertEqual(len(writes), 1)
            self.assertIn("https://p/" + asset("tool")["url"],
                          settings.cn_catalogue_file.read_text(encoding="utf-8"))

    def test_a_corrupt_snapshot_is_rewritten(self):
        with TemporaryDirectory() as tmp:
            settings = Settings(root=Path(tmp))
            settings.catalogue_file.write_text(json.dumps(
                {"name": "atlas", "payloads": [asset("tool")]}), encoding="utf-8")
            settings.cn_catalogue_file.write_text("<<<not json>>>", encoding="utf-8")
            write_cn_catalogue(settings, "https://p/")
            self.assertIn("(CN proxy)",
                          settings.cn_catalogue_file.read_text(encoding="utf-8"))


# ─── CLI ─────────────────────────────────────────────────────────────

class CliEndToEnd(unittest.TestCase):
    def test_render_via_the_documented_cli(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "atlas.py"), "render"],
            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


# ─── end to end ──────────────────────────────────────────────────────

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


if __name__ == "__main__":
    unittest.main()
