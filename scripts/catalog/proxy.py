"""CN proxy catalogue view: URL rewriting and live proxy selection."""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from .settings import CATALOGUE_NAME, Settings
from .transport import SHA256_HEX, atomic_write_json

# ─── CN proxy view: the same catalogue, downloads through one proxy ──
# Mainland China often cannot reach GitHub release assets. Payload Manager has
# no fallback URL field, so the only lever is a second catalogue whose `url`s
# carry a proxy prefix. The proxy is a third party: two rules keep that
# survivable. Only GitHub release downloads are rewritten (nothing else can be
# proxied), and only entries carrying a SHA-256 are rewritten, because Payload
# Manager verifies the digest on every attempt — an entry without one would turn
# the proxy into an unverifiable middleman. The catalogue stays committed so
# jsDelivr can serve it when Pages itself is unreachable.
#
# The candidates below are probe targets, not a pin: each run keeps the first
# one that streams a real release asset, so a dead or redirecting proxy is
# skipped instead of frozen into the published file. The probe runs on the CI
# runner, so it proves liveness and streaming, not mainland reachability.
#
# Pool history (random-10 probes, 2026-12-06):
#   round 1:  gh-proxy.com 10/10 · ghproxy.net 1/10 · ghfast.top 0/10 · gh.llkk.cc 0/10
#   round 2:  gh-proxy.com 10/10 · ghproxy.net 10/10
#   round 3:  gh-proxy.com 10/10 · ghproxy.net 2/10 · ghfast.top 0/10 · gh.llkk.cc 0/10
#   round 4:  gh-proxy.com 8/10 · ghproxy.net 7/10 · five new candidates 0/10 each
#   round 5:  gh-proxy.com 3/3  · ghproxy.net 0/3
# `ghfast.top` and `gh.llkk.cc` were removed after three dead rounds; the removal
# stands. `ghproxy.net` is flaky (1/10, 10/10, 2/10, 7/10, 0/3) rather than dead,
# so it stays and the majority vote carries it — one bad sample never removes a
# candidate.
# Search-discovered candidates tested the same day, all 0/10, none added:
#   mirror.ghproxy.com, github.moeyy.xyz, gh.api.99988866.xyz, gh.ddlc.top,
#   hub.gitmirror.com
# The community mirror pool ages out fast: a candidate earns a place in this
# tuple only after a probe proves it, never before.

CN_PROXIES = (
    "https://gh-proxy.com/",
    "https://ghproxy.net/",
)
CN_RELEASE_PATH = "/releases/download/"
PROBE_BYTES = 1 << 16
PROBE_TIMEOUT = 20
PROBE_TARGETS = 3
ELF_MAGIC = b"\x7fELF"
# Response types that mean "an error page", never a release asset.
ERROR_TYPES = ("text/", "application/json", "application/xml", "application/xhtml+xml")


def _routable(url: str, checksum: str) -> bool:
    """Only a checksummed GitHub release download can be proxied safely."""
    return (bool(url) and url.startswith("https://github.com/")
            and CN_RELEASE_PATH in url
            and bool(SHA256_HEX.fullmatch(checksum or "")))


def cn_proxy_url(url: str, checksum: str, base: str) -> str:
    """Route a GitHub release download through `base`; anything else stays put."""
    return base.rstrip("/") + "/" + url if _routable(url or "", checksum or "") else (url or "")


def cn_catalogue(document: dict, base: str) -> dict:
    """Derive the CN view without mutating the catalogue it read."""
    payloads = [dict(payload, url=cn_proxy_url(payload.get("url"),
                                               payload.get("checksum"), base))
                for payload in document.get("payloads", [])]
    name = document.get("name") or CATALOGUE_NAME
    return dict(document, name=f"{name} (CN proxy)", payloads=payloads)


def _probe_targets(payloads: list[dict], count: int = PROBE_TARGETS) -> list[str]:
    """Up to `count` routable assets, spread across the catalogue.

    Spread rather than one asset: a single release can be deleted or go private
    while the catalogue still lists it, and a proxy is only trusted if it can
    serve more than that one entry.
    """
    targets = [payload.get("url", "") for payload in payloads
               if _routable(payload.get("url", ""), payload.get("checksum", ""))]
    if count < 2 or len(targets) <= count:
        return targets[:count]
    picks = [targets[round(i * (len(targets) - 1) / (count - 1))] for i in range(count)]
    return list(dict.fromkeys(picks))


def probe_proxy(base: str, url: str, timeout: int = PROBE_TIMEOUT) -> float | None:
    """Seconds to stream the first PROBE_BYTES through `base`, or None.

    Trust nothing until the bytes look like the asset: a proxy that jumps to
    another host (the client would then fetch from GitHub directly), downgrades
    to http, or answers with an error page is not serving payloads. Every
    catalogue entry is an `.elf`, so its magic is checked outright.
    """
    started = time.monotonic()
    deadline = started + timeout
    try:
        request = urllib.request.Request(
            base.rstrip("/") + "/" + url,
            headers={"Range": f"bytes=0-{PROBE_BYTES - 1}",
                     "User-Agent": "ps5-payloads-atlas/1.0"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.status
            final = urllib.parse.urlparse(response.geturl())
            content_type = (response.headers.get("Content-Type") or "").lower()
            chunks, received = [], 0
            while received < PROBE_BYTES:
                # `read` blocks until it fills the requested size, so the
                # deadline would never fire on a trickling proxy. `read1`
                # returns whatever one socket read yields, bounding each wait
                # by the socket timeout.
                if time.monotonic() > deadline:
                    return None
                chunk = response.read1(min(65536, PROBE_BYTES - received))
                if not chunk:
                    break
                chunks.append(chunk)
                received += len(chunk)
    except Exception:
        return None
    if status not in (200, 206) or final.scheme != "https":
        return None
    if final.netloc != urllib.parse.urlparse(base).netloc:
        return None
    body = b"".join(chunks)
    if not body or any(content_type.startswith(kind) for kind in ERROR_TYPES):
        return None
    if body.lstrip(b"\xef\xbb\xbf \t\r\n")[:1] in (b"<", b"{"):
        return None
    if url.lower().endswith(".elf") and not body.startswith(ELF_MAGIC):
        return None
    return time.monotonic() - started


def choose_proxy(payloads: list[dict], candidates: tuple[str, ...] = CN_PROXIES,
                 probe=probe_proxy) -> str | None:
    """First candidate that serves every probe target, else a majority.

    Order is the stated preference; runner-side latency is not mainland
    latency, so it is logged but never used to rank. One transient failure out
    of three should not demote a working proxy, hence the majority fallback;
    a candidate that serves none is never chosen.
    """
    targets = _probe_targets(payloads)
    if not targets or not candidates:
        print("::warning::mirror: no checksummed GitHub release entries to probe")
        return None
    with ThreadPoolExecutor(max_workers=min(8, len(candidates) * len(targets))) as pool:
        futures = {(base, index): pool.submit(probe, base, target)
                   for base in candidates for index, target in enumerate(targets)}
        timings = {key: future.result() for key, future in futures.items()}
    passes = {}
    for base in candidates:
        served = sum(timings[(base, index)] is not None for index in range(len(targets)))
        passes[base] = served
        print(f"proxy {urllib.parse.urlparse(base).netloc}: "
              f"{served}/{len(targets)} targets served")
    for base in candidates:
        if passes[base] == len(targets):
            return base
    needed = len(targets) // 2 + 1
    for base in candidates:
        if passes[base] >= needed:
            print(f"::warning::mirror: no proxy served every target; "
                  f"falling back to {urllib.parse.urlparse(base).netloc}")
            return base
    return None


def write_cn_catalogue(settings: Settings, base: str) -> None:
    """Write the CN view for `base`; a no-op when it already matches."""
    document = json.loads(settings.catalogue_file.read_text(encoding="utf-8"))
    mirror = cn_catalogue(document, base)
    path = settings.cn_catalogue_file
    if path.exists():
        try:
            if json.loads(path.read_text(encoding="utf-8")) == mirror:
                print(f"{path.name}: unchanged ({len(mirror['payloads'])} rows)")
                return
        except (OSError, ValueError):
            pass  # an unreadable snapshot is simply rewritten
    atomic_write_json(path, mirror)
    routed = sum(1 for payload in mirror["payloads"]
                 if payload["url"].startswith(base))
    print(f"{path.name}: updated ({len(mirror['payloads'])} rows, {routed} through "
          f"{urllib.parse.urlparse(base).netloc})")
