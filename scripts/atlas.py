#!/usr/bin/env python3
"""The atlas pipeline behind one entry point — five stages, one command each.

    python scripts/atlas.py check              # local self-test: all the steps above minus the network
    python scripts/atlas.py collect [--force]   # refresh mirror snapshots (network)
    python scripts/atlas.py build [--offline]   # observe + shape the catalogue (network)
    python scripts/atlas.py icons               # attach GitHub owner avatar icons (network)
    python scripts/atlas.py mirror              # pick a live proxy, refresh payloads-cn.json (network)
    python scripts/atlas.py site                # package _site/ for Pages

All pipeline logic lives in scripts/catalog.py; this file is only the CLI
surface: argv, env vars, exit codes.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import catalog
from catalog import Settings


def cmd_collect(settings: Settings, argv: list[str]) -> None:
    """Stage 1 — refresh the mirrors listed in sources/mirror/mirror.toml."""
    catalog.collect(settings, force="--force" in argv)


def cmd_build(settings: Settings, argv: list[str]) -> None:
    """Stage 2 — observe every repo, then shape the client catalogue.

    Two sub-stages, one command, because they belong to different worlds:
    observe talks to GitHub/Gitea/Codeberg once per repo (network, slow), build
    shapes those observations into the client schema (pure, instant). The
    observation is written to build/releases.json, so --offline re-shapes the
    catalogue without touching the network again.
    """
    offline = "--offline" in argv
    layers = catalog.source_layers(settings)
    slots = catalog.slots(settings, layers)
    active = [slot for slot in slots.values() if not slot.get("exclude")]

    if offline:
        facts = catalog.load_observations(settings)
        if not facts:
            sys.exit(f"error: --offline needs {settings.facts_file}; "
                     "run once without it first")
        print(f"Reusing {len(facts)} observations from {settings.facts_file.name}")
    else:
        known_canon = catalog.known_canon_map(settings)
        facts = catalog.observe(active)
        catalog.carry_known_canon(facts, known_canon)
        catalog.save_observations(settings, facts)

    document, counters = catalog.build(settings, slots, facts)
    catalog.atomic_write_json(settings.catalogue_file, document)

    audit = catalog.audit_summary(facts, layers)

    stale = sum(1 for fact in facts.values() if fact.get("stale_pattern"))
    ambiguous = sum(1 for fact in facts.values() if fact.get("ambiguous"))
    redundant = sum(1 for fact in facts.values() if fact.get("redundant_pattern"))
    print(f"\nWrote {settings.catalogue_file.name}: {len(document['payloads'])} records, "
          f"{counters['excluded']} skipped by source, {counters['deduped']} deduped, "
          f"{counters['carried']} carried over, {counters['placeholder']} placeholders, "
          f"{stale} stale patterns, {ambiguous} ambiguous assets, {redundant} redundant patterns")
    if audit:
        # One annotation, no files: every item rides along.
        print(f"::warning::{len(audit)} audit item(s) need a look: {'; '.join(audit)}")


def cmd_icons(settings: Settings, argv: list[str]) -> None:
    """Stage 3 — fetch one GitHub owner avatar per owner, fill icon_key entries."""
    catalog.refresh_icons(settings)


def cmd_mirror(settings: Settings, argv: list[str]) -> None:
    """Stage 4 — probe the proxy candidates, then write the CN view.

    A proxy that answers now may be dead in six hours, so the published file
    names the one that answered during this run rather than a fixed host. When
    none answers, the previous file is kept: rewriting it to direct URLs would
    turn a transient CI failure into a silent loss of the acceleration. The
    stage is optional, so its own failure never blocks the catalogue.
    """
    try:
        document = json.loads(settings.catalogue_file.read_text(encoding="utf-8"))
        base = catalog.choose_proxy(document.get("payloads", []))
        if base is None:
            print("::warning::mirror: no proxy reachable; payloads-cn.json left unchanged")
            return
        catalog.write_cn_catalogue(settings, base)
    except (OSError, ValueError) as exc:
        # Expected environment/data failures stay fail-open; a programming error
        # still crashes, because a silently green CI is worse than a red one.
        print(f"::warning::mirror: skipped ({exc})")


def cmd_site(settings: Settings, argv: list[str]) -> None:
    """Stage 5 — package `_site/` for Pages: the browse page, catalogues and icons."""
    settings.site_dir.mkdir(exist_ok=True)
    (settings.site_dir / "index.html").write_text(catalog.page_html(), encoding="utf-8")
    assets = [
        ("icon.svg", settings.root / "docs" / "icon.svg"),
        ("atlas3d.js", settings.root / "site" / "atlas3d.js"),
        ("three.module.min.js", settings.root / "site" / "three.module.min.js"),
    ]
    for name, src in assets:
        if src.exists():
            (settings.site_dir / name).write_bytes(src.read_bytes())
    (settings.site_dir / "payloads.json").write_bytes(settings.catalogue_file.read_bytes())
    packed = f"index.html + {settings.catalogue_file.name}"
    for name, src in assets:
        if src.exists():
            packed += f" + {name}"
    if settings.cn_catalogue_file.exists():
        (settings.site_dir / settings.cn_catalogue_file.name).write_bytes(
            settings.cn_catalogue_file.read_bytes())
        packed += f" + {settings.cn_catalogue_file.name}"
    if settings.icons_file.exists():
        (settings.site_dir / settings.icons_file.name).write_bytes(settings.icons_file.read_bytes())
        packed += f" + {settings.icons_file.name}"
    print(f"Packed {settings.site_dir.name}/: {packed}")


def cmd_check(settings: Settings, argv: list[str]) -> None:
    """One-command local self-test: unit tests, then a cached build.

    One networked `build` seeds build/releases.json; after that build
    reuses the cache. On a fresh clone check runs that networked build
    itself, so one command works on any clone.
    """
    import subprocess
    if not settings.facts_file.exists():
        print("== build (first run; seeds the cache) ==")
        if subprocess.run([sys.executable, "scripts/atlas.py", "build"],
                         cwd=settings.root).returncode != 0:
            sys.exit("check failed: build")
    stages = [
        ("unit tests", [sys.executable, "-m", "unittest", "discover", "-s", "tests"]),
        ("build --offline", [sys.executable, "scripts/atlas.py", "build", "--offline"]),
    ]
    failed = []
    for name, stage_argv in stages:
        print(f"== {name} ==")
        if subprocess.run(stage_argv, cwd=settings.root).returncode != 0:
            failed.append(name)
    if failed:
        sys.exit(f"check failed: {', '.join(failed)}")
    print("check: all green")


COMMANDS = {"collect": cmd_collect, "build": cmd_build, "icons": cmd_icons,
            "mirror": cmd_mirror, "site": cmd_site, "check": cmd_check}


def main(argv: list[str]) -> None:
    if not argv or argv[0] not in COMMANDS:
        sys.exit(f"usage: atlas.py {'|'.join(COMMANDS)} [--force | --offline]")
    settings = Settings()
    COMMANDS[argv[0]](settings, argv[1:])


if __name__ == "__main__":
    main(sys.argv[1:])
