"""HTTP, API and atomic file transport helpers."""

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

# ─── transport ───────────────────────────────────────────────────────
# The only section that talks network: retries classify failures instead of
# retrying everything, and writes land atomically.

HTTP_ATTEMPTS = 3    # GitHub hits TLS EOF now and then; one failure would drop the entry for a whole run
GH_API_ATTEMPTS = 3  # the same retry budget, for calls that go through `gh`
FETCH_WORKERS = 8    # fetching is pure network wait; serially a refresh would stretch into tens of minutes
# a publishable checksum is exactly 64 hex digits; build and the release section share this one test.
SHA256_HEX = re.compile(r"^[0-9a-fA-F]{64}$")


def http_get(url: str, timeout: int = 30) -> str:
    """GET with retries. Transport errors and 5xx are blips; 4xx are answers."""
    request = urllib.request.Request(url, headers={"User-Agent": "ps5-payloads-atlas/1.0"})
    for attempt in range(1, HTTP_ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code < 500 or attempt == HTTP_ATTEMPTS:
                raise
        except Exception:
            if attempt == HTTP_ATTEMPTS:
                raise
    raise AssertionError("unreachable")


def gh_api(endpoint: str):
    """Call `gh api`, classifying the failure instead of retrying everything.

    `gh` reports the HTTP status in stderr, not in the exception, so the
    classification has to read stderr — otherwise every 404 gets retried as if
    it were a network glitch. A rate limit is not one entry's problem: it aborts
    the run rather than quietly publishing a catalogue with holes.
    """
    for attempt in range(1, GH_API_ATTEMPTS + 1):
        try:
            result = subprocess.run(
                ["gh", "api", endpoint], capture_output=True, text=True, timeout=60
            )
        except subprocess.TimeoutExpired:
            # a subprocess without a timeout hangs the whole task on a black-hole connection.
            if attempt == GH_API_ATTEMPTS:
                print(f"  gh api {endpoint} timed out; treating as unreachable")
                return None
            print(f"  gh api {endpoint} timed out, retrying")
            time.sleep(2)
            continue
        if result.returncode == 0:
            return json.loads(result.stdout) if result.stdout.strip() else None
        error = (result.stderr or result.stdout or "").strip().splitlines()
        error = error[0] if error else f"exit status {result.returncode}"
        if "HTTP 404" in error or "HTTP 410" in error:
            print(f"  gh api {endpoint}: not found")
            return None
        if "rate limit" in error.lower() or "HTTP 429" in error:
            sys.exit(f"error: GitHub rate limit hit at {endpoint} ({error}); "
                     "refusing to publish a catalogue with silently missing entries")
        if attempt == GH_API_ATTEMPTS:
            print(f"  gh api {endpoint} failed after {attempt} attempts: {error}")
            return None
        print(f"  gh api {endpoint} transport error, retrying: {error}")
        time.sleep(2)
    return None


def forgejo_api(host: str, endpoint: str):
    """Forgejo/Gitea speaks a compatible API; failures degrade to None."""
    try:
        return json.loads(http_get(f"https://{host}/api/v1/{endpoint}"))
    except Exception as e:
        print(f"  forgejo {host}/{endpoint} failed: {e}")
        return None


def atomic_write_json(path, document) -> None:
    """Write via a sibling temp file so a crash never truncates a valid artifact."""
    path = str(path)
    fd, temporary = tempfile.mkstemp(prefix=os.path.basename(path) + ".",
                                     dir=os.path.dirname(path) or ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(document, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
        os.chmod(temporary, 0o644)  # mkstemp defaults to 0600; published files must be readable
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


