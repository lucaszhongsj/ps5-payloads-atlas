"""Resolve and embed repository icons or owner avatars."""

import base64
import hashlib
import io
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from .settings import Settings
from .transport import FETCH_WORKERS, HTTP_ATTEMPTS, atomic_write_json

# ─── icons: repo-bundled icons or owner avatars ──────────────────────
# Payload Manager renders a payload's icon from a separate icon catalog named
# by the top-level `icons_url`; each entry's `icon_key` indexes its `icons`
# map. Following the upstream mirror, a repository's bundled icon file comes
# first and the GitHub owner avatar is the fallback. Every image is converted
# to a compact PS5 WebKit-compatible data URI with a content-addressed key, so
# identical images never duplicate bytes in icons.json.
ICON_URI_LIMIT = 12_000        # upstream's safe ceiling for the 12KB backend buffer
ICON_CATALOG_LIMIT = 4 * 1024 * 1024
ICON_KEY_LIMIT = 4_096         # Payload Manager's ceiling on unique keys
ICON_DIMENSIONS = (128, 96, 80, 64, 48)
ICON_PATHS = (
    "assets/icon0.png", "assets/icon.png", "icon0.png", "icon.png",
    "assets/logo.png", "logo.png",
)
GITHUB_OWNER = re.compile(r"^https?://github\.com/([^/]+)/([^/]+)/?", re.IGNORECASE)
GITHUB_USERNAME = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")


def http_get_bytes(url: str, timeout: int = 30) -> tuple[bytes, str]:
    """GET raw bytes, retrying transport blips and 5xx; returns (body, media type)."""
    request = urllib.request.Request(url, headers={"User-Agent": "ps5-payloads-atlas/1.0"})
    for attempt in range(1, HTTP_ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                content_type = (response.headers.get("Content-Type") or "")
                content_type = content_type.split(";", 1)[0].strip().lower()
                return response.read(), content_type
        except urllib.error.HTTPError as e:
            if e.code < 500 or attempt == HTTP_ATTEMPTS:
                raise
        except Exception:
            if attempt == HTTP_ATTEMPTS:
                raise
    raise AssertionError("unreachable")


def resolve_icon_source(source: str) -> str:
    """Normalize @owner, GitHub profile and GitHub blob links to fetchable URLs."""
    source = source.strip()
    if source.startswith("data:image/"):
        return source
    if source.startswith("@"):
        return f"https://github.com/{source[1:].strip()}.png"
    match = re.match(r"^https?://github\.com/([a-zA-Z0-9\-_]+)/?$", source)
    if match and match.group(1) not in ("features", "marketplace", "explore", "topics", "trending", "collections"):
        return f"https://github.com/{match.group(1)}.png"
    match = re.match(r"^https?://github\.com/([^/]+)/([^/]+)/blob/([^/]+)/(.*)$", source)
    if match:
        owner, repo, branch, path = match.groups()
        return f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}"
    return source


def suggest_icon_source(source: str, get=http_get_bytes) -> str | None:
    """First bundled icon in the GitHub repo's main branch, or the owner avatar."""
    match = GITHUB_OWNER.match(source or "")
    if not match:
        return None
    owner = match.group(1)
    for path in ICON_PATHS:
        url = f"https://raw.githubusercontent.com/{match.group(1)}/{match.group(2)}/main/{path}"
        try:
            raw, content_type = get(url, timeout=4)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                continue
            return f"https://github.com/{owner}.png"
        except Exception:
            return f"https://github.com/{owner.lower()}.png"
        if raw and content_type != "text/html":
            return url
    return f"https://github.com/{owner.lower()}.png"


def convert_image_to_data_uri(source: str, get=http_get_bytes) -> str | None:
    """Fetch an image source and convert it to a PS5 WebKit-compatible data URI.

    Accepts a data URI, URL or local path; cleans SVG, normalizes EXIF and
    shrinks raster images across ICON_DIMENSIONS with PNG/JPEG fallbacks.
    Never emits WebP; returns None when the image cannot fit ICON_URI_LIMIT.
    """
    from PIL import Image, ImageOps

    source = resolve_icon_source(source)
    if not source:
        return None
    if source.startswith("data:image/"):
        header, b64_data = source.split(",", 1)
        raw, mime = base64.b64decode(b64_data), header.split(";")[0].replace("data:", "").lower()
    elif source.startswith(("http://", "https://")):
        try:
            raw, mime = get(source)
        except Exception:
            return None
    elif os.path.exists(source):
        with open(source, "rb") as handle:
            raw, mime = handle.read(), ""
    else:
        return None

    stripped = raw.strip()
    is_svg = ("svg" in mime or
              (stripped.startswith(b"<?xml") and b"<svg" in stripped[:300]) or
              stripped.startswith(b"<svg") or b"<svg" in stripped[:200])
    if is_svg:
        svg_text = raw.decode("utf-8", errors="ignore")
        svg_text = re.sub(r"<!--.*?-->", "", svg_text, flags=re.DOTALL)
        svg_text = re.sub(r"\s+", " ", svg_text).strip()
        uri = "data:image/svg+xml;base64," + base64.b64encode(svg_text.encode("utf-8")).decode("ascii")
        if len(uri) < ICON_URI_LIMIT:
            return uri

    try:
        img = Image.open(io.BytesIO(raw))
        if img.format == "WEBP":
            return None
    except Exception:
        return None
    try:
        img = ImageOps.exif_transpose(img)
    except Exception:
        pass

    has_alpha = False
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        if rgba.split()[-1].getextrema()[0] < 250:
            has_alpha = True
            img = rgba
        else:
            img = rgba.convert("RGB")
    else:
        img = img.convert("RGB")

    for dim in ICON_DIMENSIONS:
        resized = img.copy()
        resized.thumbnail((dim, dim), Image.Resampling.LANCZOS)
        candidates: list[str] = []
        buf = io.BytesIO()
        resized.save(buf, format="PNG", optimize=True)
        candidates.append("data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii"))
        if has_alpha:
            for colors in (128, 64, 32):
                buf = io.BytesIO()
                resized.quantize(colors=colors, method=Image.Quantize.FASTOCTREE).save(buf, format="PNG", optimize=True)
                candidates.append("data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii"))
        else:
            for quality in (85, 80, 75):
                buf = io.BytesIO()
                resized.save(buf, format="JPEG", quality=quality, optimize=True)
                candidates.append("data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii"))
            for colors in (128, 64):
                buf = io.BytesIO()
                resized.quantize(colors=colors, method=Image.Quantize.FASTOCTREE).save(buf, format="PNG", optimize=True)
                candidates.append("data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii"))
        for uri in candidates:
            if len(uri) < ICON_URI_LIMIT:
                return uri
    return None


def icon_sources(sources: list[str], fetch=convert_image_to_data_uri) -> dict[str, str]:
    """{source: data URI} for every distinct icon source that yields an image.

    Each source is fetched once, concurrently, in sorted order, so the log and
    the result stay deterministic. A failed or unusable source is skipped and
    named in the log; a missing icon never blocks the catalogue.
    """
    if not sources:
        return {}
    sources = sorted(set(sources))
    results: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=min(FETCH_WORKERS, len(sources))) as pool:
        futures = {source: pool.submit(fetch, source) for source in sources}
        for source in sources:
            try:
                uri = futures[source].result()
            except Exception as exc:
                print(f"  icon {source}: fetch failed ({exc}); skipped")
                continue
            if uri:
                results[source] = uri
            else:
                print(f"  icon {source}: no image within limits; skipped")
    return results


def icons_json_text(icons: dict[str, str]) -> str:
    """Canonical icons.json text; its hash versions icons_url to bust caches."""
    return json.dumps({"icons": dict(sorted(icons.items()))}, indent=2, ensure_ascii=False) + "\n"


def icon_catalog_url(icons: dict[str, str]) -> str:
    """Relative icons catalog URL, versioned by content so updates are noticed."""
    version = hashlib.sha256(icons_json_text(icons).encode("utf-8")).hexdigest()[:12]
    return f"icons.json?v={version}"


def _icon_candidate(payload: dict) -> tuple[str, str]:
    """Icon source candidates for a payload: repo URL and avatar account.

    GitHub sources probe their repo for a bundled icon before falling back to
    the owner avatar. Non-GitHub sources use an author field matching GitHub's
    username shape, only when that GitHub account returns a small avatar.
    """
    match = GITHUB_OWNER.match(payload.get("source") or "")
    if match:
        return f"https://github.com/{match.group(1)}/{match.group(2)}", match.group(1).lower()
    author = (payload.get("author") or "").strip()
    return "", author.lower() if GITHUB_USERNAME.fullmatch(author) else ""


def fill_icons(document: dict, fetch=convert_image_to_data_uri,
               suggest=suggest_icon_source) -> tuple[dict, dict[str, str], dict]:
    """Attach icons to a catalogue document without mutating it.

    Returns (updated document, icons catalog, report). Each payload resolves its
    repo icon first and its GitHub owner avatar second (plus the author-login
    fallback for non-GitHub sources). An icon is keyed by the SHA-256 of its
    data URI, so identical images share one entry. When at least one icon
    exists the document gets a content-versioned icons_url.
    """
    payloads: list[dict] = []
    sources: set[str] = set()
    for original in document.get("payloads", []):
        payload = dict(original)
        payload.pop("icon_key", None)
        repo_url, owner = _icon_candidate(payload)
        if owner:
            sources.add(f"https://github.com/{owner}.png")
        payloads.append((payload, repo_url, owner))

    resolved: dict[str, str] = {}
    repos = sorted({repo for _, repo, _ in payloads if repo})

    def resolve(repo_url: str) -> tuple[str, str]:
        try:
            return repo_url, suggest(repo_url) or ""
        except Exception:
            return repo_url, ""

    if repos:
        with ThreadPoolExecutor(max_workers=min(FETCH_WORKERS, len(repos))) as pool:
            for repo_url, chosen in pool.map(resolve, repos):
                if chosen:
                    resolved[repo_url] = chosen
                    sources.add(chosen)
    uris = icon_sources(sorted(sources), fetch)

    icons: dict[str, str] = {}
    report = {"bundled": 0, "avatar": 0, "skipped": []}
    for payload, repo_url, owner in payloads:
        chosen = resolved.get(repo_url)
        uri = uris.get(chosen) if chosen else None
        kind = "bundled" if uri and chosen and "raw.githubusercontent.com/" in chosen else ""
        if not uri and owner:
            uri = uris.get(f"https://github.com/{owner}.png")
            kind = "avatar" if uri else ""
        if not uri:
            report["skipped"].append(payload.get("id") or payload.get("name") or repo_url or owner)
            continue
        key = hashlib.sha256(uri.encode("ascii")).hexdigest()
        icons[key] = uri
        payload["icon_key"] = key
        report[kind or "avatar"] += 1

    plain_payloads = [p for p, _, _ in payloads]
    icons = dict(sorted(icons.items()))
    if len(icons) > ICON_KEY_LIMIT:
        sys.exit(f"error: {len(icons)} icon keys exceed Payload Manager's limit of {ICON_KEY_LIMIT}")
    updated: dict = {}
    for field, value in document.items():
        if field == "icons_url":
            continue
        if field == "payloads":
            if icons:
                updated["icons_url"] = icon_catalog_url(icons)
            updated["payloads"] = plain_payloads
        else:
            updated[field] = value
    if icons and "icons_url" not in updated:
        updated["icons_url"] = icon_catalog_url(icons)
    report.update({
        "total": len(plain_payloads),
        "with_icon": report["bundled"] + report["avatar"],
        "distinct": len(icons),
        "bytes": len(icons_json_text(icons).encode("utf-8")),
        "max_uri": max((len(uri) for uri in icons.values()), default=0),
        "mimes": dict(sorted(Counter(
            uri.split(";", 1)[0].replace("data:", "") for uri in icons.values()
        ).items())),
    })
    return updated, icons, report


def refresh_icons(settings: Settings, fetch=convert_image_to_data_uri) -> None:
    """Stage icon fill: read payloads.json, write icons.json and re-attach keys."""
    try:
        document = json.loads(settings.catalogue_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        sys.exit(f"error: icons needs a readable {settings.catalogue_file.name}: {exc}")
    updated, icons, report = fill_icons(document, fetch)
    text = icons_json_text(icons)
    if len(text.encode("utf-8")) >= ICON_CATALOG_LIMIT:
        sys.exit(f"error: icons.json is {len(text.encode('utf-8'))} bytes, over "
                 f"Payload Manager's {ICON_CATALOG_LIMIT}-byte catalog limit")
    path = settings.icons_file
    previous = path.read_text(encoding="utf-8") if path.exists() else None
    if previous != text:
        atomic_write_json(path, {"icons": icons})
    atomic_write_json(settings.catalogue_file, updated)
    total = report["total"]
    coverage = 100 * report["with_icon"] / total if total else 0
    mimes = ", ".join(f"{mime} {count}" for mime, count in report["mimes"].items())
    print(f"{path.name}: {'updated' if previous != text else 'unchanged'} "
          f"({report['distinct']} icons, {report['with_icon']}/{total} payloads, {coverage:.1f}%); "
          f"{settings.catalogue_file.name}: {total} records")
    print(f"  sources: bundled {report['bundled']}, avatar {report['avatar']}, "
          f"skipped {len(report['skipped'])}")
    print(f"  data URIs: {mimes or 'none'}; max {report['max_uri']} chars; "
          f"{report['bytes']} bytes")
    if report["skipped"]:
        print(f"  without icon: {', '.join(report['skipped'])}")


