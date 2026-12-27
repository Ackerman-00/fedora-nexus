#!/usr/bin/env python3
"""Compute the next fleet teardown slice from the relay ledger.

Rotation must cover the whole inventory within four runs, so a slice is at
least ceil(specs / 4). The relay records where the last slice stopped as
`teardown-slice: <pkgs> | next-start: <pkg>`. Deriving the next slice from
that line by hand is the step that silently repeats or skips packages, so it
is computed here instead: start at the recorded next-start, walk the
inventory in order, wrap at the end, and print the next-start for the run
after this one.

A package whose own COPR build outruns the run clock is named in an
`over-budget:` tail instead of being proposed forever: it can never finish
`rpmbuild -bb` here, so proposing it burns a slot every run.
"""
import argparse
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

RUNS_PER_FLEET = 4
SLICE_MAX_BUILD_MIN = 120


_MINUTES_CACHE = None


def build_minutes():
    """Per package COPR build minutes, or {} when the API is unreachable."""
    global _MINUTES_CACHE
    if _MINUTES_CACHE is None:
        try:
            import hunt as H
            _MINUTES_CACHE = H.build_minutes()
        except Exception:
            _MINUTES_CACHE = {}
    return _MINUTES_CACHE


def over_budget(pkgs, minutes, cap=SLICE_MAX_BUILD_MIN):
    """Packages whose own build cannot finish inside one run."""
    return [p for p in pkgs if minutes.get(p, 0) > cap]


def inventory(root):
    """Package directories that hold exactly one spec, in directory order.

    The spec name is not required to match the directory: python3-materialyoucolor
    lives in materialyoucolor/, and keying on the name silently dropped it from
    the rotation.
    Directory order, not spec-path order, so `astal` and `astal-gjs` rotate in
    the same sequence hunt.py checks.
    """
    pkgs = []
    for pkg in sorted(os.listdir(root)):
        pdir = os.path.join(root, pkg)
        if not os.path.isdir(pdir):
            continue
        if len(glob.glob(os.path.join(pdir, "*.spec"))) == 1:
            pkgs.append(pkg)
    return pkgs


def ledger(text):
    """The newest teardown-slice line: (packages, next-start or None).

    The relay is newest-block-first, so the newest slice is the first
    teardown-slice line in the file.
    """
    for line in text.splitlines():
        if line.startswith("teardown-slice:"):
            body = line.split(":", 1)[1]
            pkgs, _sep, tail = body.partition("|")
            match = re.search(r"next-start:\s*([A-Za-z0-9._+-]+)", tail)
            return pkgs.split(), (match.group(1) if match else None)
    return [], None


def rotation_start(pkgs, slice_pkgs, recorded):
    """Where this run's slice starts.

    A recorded next-start wins. A newest slice line that omits it still names
    the packages torn down, so the rotation continues after that slice's last
    package instead of restarting at the first package.
    """
    if recorded and recorded in pkgs:
        return recorded
    if slice_pkgs:
        after = following(pkgs, slice_pkgs)
        if after:
            return after
    return pkgs[0] if pkgs else None


def min_slice(total):
    return (total + RUNS_PER_FLEET - 1) // RUNS_PER_FLEET


def rotation_start_in_pool(pkgs, start, pool):
    """Keep the ledger order when the recorded start is over-budget."""
    if not pool:
        return None
    if start in pool:
        return start
    if start in pkgs:
        index = pkgs.index(start)
        for step in range(1, len(pkgs) + 1):
            cand = pkgs[(index + step) % len(pkgs)]
            if cand in pool:
                return cand
    return pool[0]


def next_slice(pkgs, start, size):
    if not pkgs:
        return []
    index = pkgs.index(start) if start in pkgs else 0
    return [pkgs[(index + step) % len(pkgs)] for step in range(min(size, len(pkgs)))]


def following(pkgs, slice_pkgs):
    if not slice_pkgs:
        return None
    return pkgs[(pkgs.index(slice_pkgs[-1]) + 1) % len(pkgs)]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--relay", default=".opencode-relay.md")
    ap.add_argument("--root", default=".")
    ap.add_argument("--start", default="", help="override the recorded next-start")
    ap.add_argument("--size", type=int, default=0, help="defaults to ceil(specs/4)")
    ap.add_argument("--list", action="store_true", help="one package per line")
    ap.add_argument("--check", default="", help="comma or space separated slice to validate")
    a = ap.parse_args(argv)

    pkgs = inventory(a.root)
    if not pkgs:
        print("no package specs under %s" % a.root, file=sys.stderr)
        return 2

    recorded = None
    recorded_slice = []
    if os.path.exists(a.relay):
        recorded_slice, recorded = ledger(open(a.relay, encoding="utf-8").read())

    if a.check:
        proposed = [p for p in re.split(r"[,\s]+", a.check.strip()) if p]
        unknown = [p for p in proposed if p not in pkgs]
        if unknown:
            print("FAIL: not in the inventory: %s" % " ".join(unknown), file=sys.stderr)
            return 1
        need = min_slice(len(pkgs))
        if len(set(proposed)) < need:
            print("FAIL: slice has %d packages, need >= %d" % (len(set(proposed)), need),
                  file=sys.stderr)
            return 1
        print("PASS: slice of %d covers the fleet in %d runs" % (len(set(proposed)), RUNS_PER_FLEET))
        return 0

    start = a.start or rotation_start(pkgs, recorded_slice, recorded) or pkgs[0]
    size = a.size or min_slice(len(pkgs))
    minutes = build_minutes()
    over = over_budget(pkgs, minutes)
    pool = [p for p in pkgs if p not in over]
    start = rotation_start_in_pool(pkgs, start, pool)
    slice_pkgs = next_slice(pool, start, size)
    tail = " | over-budget: %s" % " ".join(
        "%s(%dm)" % (p, minutes[p]) for p in over) if over else ""
    if a.list:
        print("\n".join(slice_pkgs))
    else:
        print("teardown-slice: %s | next-start: %s%s"
              % (" ".join(slice_pkgs), following(pool, slice_pkgs), tail))
    return 0


if __name__ == "__main__":
    sys.exit(main())
