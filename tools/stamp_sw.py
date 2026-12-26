#!/usr/bin/env python3
"""Derive the service worker's cache version from the files it caches.

The version in sw.js must change whenever a cached file changes, or someone
who already has the game keeps the old copy. Relying on a person to remember
that is the whole problem, so nobody decides it: the version IS a fingerprint
of the cached files, and this recomputes it.

Run before committing. tests/pwa.py fails if it was not run, so forgetting is
caught rather than shipped.

    python3 tools/stamp_sw.py
"""
import hashlib, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / 'public'
SW = SITE / 'sw.js'


def cached_paths(text):
    """The CORE list in sw.js, as served paths."""
    block = re.search(r'const CORE = \[(.*?)\];', text, re.S)
    if not block:
        raise SystemExit("could not find the CORE list in sw.js")
    return re.findall(r"'([^']+)'", block.group(1))


def fingerprint(text):
    """One hash over every cached file, in a fixed order.

    sw.js itself is not in CORE and must not be: its own bytes change when
    the version does, which would never settle.
    """
    h = hashlib.sha256()
    for served in sorted(cached_paths(text)):
        local = SITE / 'index.html' if served == '/' else SITE / served.lstrip('/')
        if not local.exists():
            raise SystemExit(f"sw.js caches {served}, which does not exist at {local}")
        h.update(served.encode())
        h.update(hashlib.sha256(local.read_bytes()).digest())
    return h.hexdigest()[:12]


def current(text):
    m = re.search(r"const VERSION = '([^']+)';", text)
    if not m:
        raise SystemExit("could not find VERSION in sw.js")
    return m.group(1)


def stamp(write=True):
    text = SW.read_text()
    want = 'conquest-' + fingerprint(text)
    have = current(text)
    if have == want:
        return have, want, False
    if write:
        SW.write_text(text.replace(f"const VERSION = '{have}';",
                                   f"const VERSION = '{want}';", 1))
    return have, want, True


if __name__ == '__main__':
    have, want, changed = stamp()
    print(f"{have} -> {want}" if changed else f"{want} (already current)")
