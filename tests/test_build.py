"""Tests for build."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from tempfile import TemporaryDirectory
import json
import unittest
from catalog.build import assign_filenames, assign_ids, build, checksum_of, format_last_update, slugify, version_of
from catalog.categories import derive_category
from catalog.merge import slots
from catalog import observe as observe_mod
from support import fact, quiet, write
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
            known = observe_mod.known_canon_map(settings)
            observe_mod.carry_known_canon(facts, known)
            self.assertEqual(facts["https://forgejo.example.org/owner/tool"]["canon"],
                             "https://github.com/new-owner/tool")
            self.assertTrue(facts["https://forgejo.example.org/owner/tool"]["reason"])
            self.assertEqual(facts["https://forgejo.example.org/owner/tool"]["asset_url"], "")
            document, counters = build(settings, slot_map, facts)
        self.assertEqual(counters["carried"], 1)
        self.assertEqual(counters["placeholder"], 1)
        sources = {p["source"] for p in document["payloads"]}
        self.assertEqual(sources, {"https://github.com/new-owner/tool"})
