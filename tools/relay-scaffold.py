#!/usr/bin/env python3
"""Build the mechanical relay tables from live data.

Rows are derived here; verdicts are not. A package lands in
`deps-verified` only when its name is passed with --verified, which the
agent may do only after it ran a same-run container teardown.
"""
import argparse
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hunt as H  # noqa: E402


def changelog_version(sp):
    """The version this spec last shipped, read from its newest NVR.

    A Version field built from shell or forge macros (%{fileref}) does not
    expand outside rpmbuild, and a half-expanded cell reads as a wrong
    version. The changelog NVR is the value the repo authored and COPR built.
    """
    txt = open(sp, encoding="utf-8", errors="replace").read()
    m = re.search(r"^%changelog\s*\n\s*\*\s+\w+\s+\w+\s+\d+\s+\d{4}\s+.+?\s+-\s+(\S+)\s*$",
                  txt, re.M)
    if not m:
        return None
    nvr = m.group(1)
    if "%{" in nvr:
        return None
    return re.sub(r"-\d+$", "", nvr)


def version_table():
    rows = ["| package | packaged version | upstream latest | status |",
            "| --- | --- | --- | --- |"]
    for sp in H.specs():
        pkg = os.path.basename(os.path.dirname(sp))
        ver = changelog_version(sp) or H.strip_packaging(
            H.resolve_version(sp, H.spec_field(sp, "Version")).lstrip("v"))
        _p, ref, ok, _cmd, err = H.probe_safe(sp)
        if ok is None:
            rows.append("| %s | %s | unprobed (%s) | needs-build |" % (pkg, ver, err))
        elif ok is True:
            rows.append("| %s | %s | %s | up-to-date |" % (pkg, ver, ref))
        elif ok == "held":
            rows.append("| %s | %s | %s | held (live_hold_reason) |" % (pkg, ver, ref))
        elif ok == "cadence":
            rows.append("| %s | %s | %s | held (updater cadence) |" % (pkg, ver, ref))
        else:
            rows.append("| %s | %s | %s | needs-build |" % (pkg, ver, ref))
    return "\n".join(rows)


def upstream_rows():
    """Relay-ready live-check row per package: what was probed and when."""
    today = time.strftime("%Y-%m-%d", time.gmtime())
    rows = []
    for sp in H.specs():
        pkg, ref, ok, cmd, err = H.probe_safe(sp)
        if ok is True:
            state = "%s == spec" % ref
        elif ok is False:
            state = "%s != spec (behind)" % ref
        elif ok == "held":
            state = "%s held (live_hold_reason)" % ref
        elif ok == "cadence":
            state = "%s held (updater cadence)" % ref
        else:
            state = "unprobed (%s)" % (err or "no feed")
        rows.append("upstream: %s %s | %s | %s" % (pkg, state, cmd or "no probe", today))
    return "\n".join(rows)


def dep_table(verified, fixed, notes):
    rows = ["| package | upstream deps found | in spec | missing | extra/dropped | unproven | status |",
            "| --- | --- | --- | --- | --- | --- | --- |"]
    for sp in H.specs():
        pkg = os.path.basename(os.path.dirname(sp))
        txt = open(sp, encoding="utf-8", errors="replace").read()
        nbr = len([l for l in txt.splitlines() if l.startswith("BuildRequires")])
        if pkg in notes:
            rows.append(notes[pkg])
            continue
        if pkg in verified:
            status = "deps-fixed" if pkg in fixed else "deps-verified"
            rows.append("| %s | build files of the pinned Source0, consumed by this run's "
                        "container build | %d BuildRequires | none: builddep resolved every "
                        "one and rpmbuild -bb + install PASS (smoke where a binary ships) | unused-BR rot not "
                        "re-derived (build proof only) | unproven: 0 missing (a missing "
                        "BR cannot compile); unused-BR rot unproven on extras | %s |" % (pkg, nbr, status))
        else:
            rows.append("| %s | Source0 artifact (version-checked only) | %d BuildRequires | none found | n/a "
                        "| unproven: dependency list not re-derived this run (outside the "
                        "re-tear slice); version proven against this run's upstream row | version-checked |" % (pkg, nbr))
    return "\n".join(rows)


def copr_chroot(cell):
    """Map install-sweep's short chroot to COPR's chroot directory name."""
    c = cell.strip()
    if c.isdigit():
        return "fedora-%s-x86_64" % c
    if c == "rawhide":
        return "fedora-rawhide-x86_64"
    return c


def build_nvr(name, url):
    """The SRPM NVR carried by a COPR source_package.url, or None."""
    base = os.path.basename((url or "").split("?")[0])
    if not base.endswith(".src.rpm"):
        return None
    base = base[:-len(".src.rpm")]
    prefix = (name or "") + "-"
    return base[len(prefix):] if base.startswith(prefix) else base


def nvr_key(name, nvr):
    """Normalize an installed NVR and an SRPM NVR to the same comparison key."""
    s = (nvr or "").strip()
    s = re.sub(r"^\d+:", "", s)
    s = re.sub(r"\.(?:src|x86_64|noarch|i686|aarch64)\.rpm$", "", s)
    s = re.sub(r"\.(?:x86_64|noarch|i686|aarch64)$", "", s)
    s = re.sub(r"\.fc\d+$", "", s)
    prefix = (name or "") + "-"
    if name and s.startswith(prefix):
        s = s[len(prefix):]
    return s


def nvr_build_ids(builds, states):
    """(COPR package, normalized SRPM NVR) -> newest build id in states."""
    out = {}
    for b in builds:
        if b.get("state") not in states:
            continue
        sp = b.get("source_package") or {}
        name = sp.get("name")
        nvr = build_nvr(name, sp.get("url"))
        if not name or not nvr:
            continue
        key = (name, nvr_key(name, nvr))
        out[key] = max(out.get(key, 0), b.get("id", 0))
    return out


def succeeded_build_ids(builds):
    """(COPR package, normalized SRPM NVR) -> newest succeeded build id."""
    return nvr_build_ids(builds, ("succeeded",))


def all_builds():
    rows, off = [], 0
    while True:
        d = H.get_json("%s/build/list?ownername=ackerman&projectname=nexus"
                       "&limit=200&offset=%d" % (H.COPR, off))
        items = d.get("items", [])
        rows.extend(items)
        if len(items) < 200:
            break
        off += 200
        if off > 3000:
            break
    return rows


def install_table(rows_paths):
    """Install-test rows from every install-sweep rows.txt, with the COPR build id.

    rows.txt is the sweep's own log: pkg|chroot|nvr|smoke|verdict|why. The build
    id is the succeeded COPR build that produced the installed NVR, never a
    newer failed/running build for a different NVR. One sweep per chroot means
    the caller passes several files.
    """
    builds = {name: v[3] for name, v in H.newest_builds().items()}
    try:
        builds_all = all_builds()
        by_nvr = succeeded_build_ids(builds_all)
        running = nvr_build_ids(builds_all, ("running",))
    except Exception:
        by_nvr, running = {}, {}
    names = {}
    for sp in H.specs():
        names[os.path.basename(os.path.dirname(sp))] = (H.spec_field(sp, "Name") or "").strip()
    out = ["| package | COPR build | chroot | installed NVR | verdict |",
           "| --- | --- | --- | --- | --- |"]
    seen = {}
    for rows_path in rows_paths:
        for line in open(rows_path, encoding="utf-8"):
            parts = line.rstrip("\n").split("|")
            if len(parts) < 5:
                continue
            # a smoke command may carry a pipe; the last two fields are fixed
            head, verdict = line.rstrip("\n").rsplit("|", 2)[:2]
            pkg, chroot, nvr, _smoke = head.split("|", 3)
            seen[(pkg, copr_chroot(chroot))] = (nvr, verdict)
    for (pkg, chroot) in sorted(seen):
        nvr, verdict = seen[(pkg, chroot)]
        name = names.get(pkg) or pkg
        key_pkg, key_name = nvr_key(pkg, nvr), nvr_key(name, nvr)
        bid = (by_nvr.get((pkg, key_pkg))
               or by_nvr.get((name, key_name))
               or running.get((pkg, key_pkg))
               or running.get((name, key_name)))
        if not bid and not by_nvr and not running:
            bid = builds.get(pkg) or builds.get(name)
        out.append("| %s | %s | %s | %s | %s |"
                   % (pkg, bid or "-", chroot, nvr or "-", verdict))
    return "\n".join(out)


def seed_block(run_id):
    """Audit anchor written before the agent starts.

    A run killed in its first minutes must still leave the inventory, the
    version table and the dated upstream rows on main, so the next run reads
    state instead of a blank. One probe per package feeds both tables.
    """
    today = time.strftime("%Y-%m-%d", time.gmtime())
    specs = list(H.specs())
    deps = dep_table(set(), set(), {})
    vrows = ["| package | packaged version | upstream latest | status |",
             "| --- | --- | --- | --- |"]
    urows = []
    for sp in specs:
        pkg = os.path.basename(os.path.dirname(sp))
        ver = changelog_version(sp) or H.strip_packaging(
            H.resolve_version(sp, H.spec_field(sp, "Version")).lstrip("v"))
        _p, ref, ok, cmd, err = H.probe_safe(sp)
        if ok is True:
            vrows.append("| %s | %s | %s | up-to-date |" % (pkg, ver, ref))
            state = "%s == spec" % ref
        elif ok == "held":
            vrows.append("| %s | %s | %s | held (live_hold_reason) |" % (pkg, ver, ref))
            state = "%s held (live_hold_reason)" % ref
        elif ok == "cadence":
            vrows.append("| %s | %s | %s | held (updater cadence) |" % (pkg, ver, ref))
            state = "%s held (updater cadence)" % ref
        elif ok is False:
            vrows.append("| %s | %s | %s | needs-build |" % (pkg, ver, ref))
            state = "%s != spec (behind)" % ref
        else:
            vrows.append("| %s | %s | unprobed (%s) | needs-build |" % (pkg, ver, err))
            state = "unprobed (%s)" % (err or "no feed")
        urows.append("upstream: %s %s | %s | %s" % (pkg, state, cmd or "no probe", today))
    return ("run_id: %s\nstatus: unfinished\n\n### Run %s (%s) - seeded at job start\n\n"
            "scope: %d specs; this block is written and pushed before the agent "
            "starts, so a run killed early still leaves the inventory, its version "
            "table, its dated upstream rows and its dependency rows on main.\n\n"
            "changed:\n\ndefects-found: 0\ndefects-fixed: 0\n\n"
            "## version accuracy table\n\n%s\n\n## upstream live checks\n\n%s\n\n%s\n"
            % (run_id, today, run_id, len(specs), "\n".join(vrows),
               "\n".join(urows), deps))


def seed(run_id):
    path = ".opencode-relay.md"
    old = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
    if ("\nrun_id: %s\n" % run_id) in "\n" + old or old.startswith("run_id: %s\n" % run_id):
        print("relay already carries run_id %s" % run_id)
        return 0
    open(path, "w", encoding="utf-8").write(seed_block(run_id) + "\n" + old)
    print("seeded relay block for run_id %s" % run_id)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", default="", help="prepend a minimal unfinished block for RUN_ID")
    ap.add_argument("--verified", default="", help="packages torn down this run")
    ap.add_argument("--fixed", default="", help="packages whose spec this run changed")
    ap.add_argument("--dep-rows", default="", help="file of hand-written dep rows (pkg|row lines)")
    ap.add_argument("--install-rows", action="append", default=[],
                    help="install-sweep rows.txt to render (repeat for one sweep per chroot)")
    ap.add_argument("--only", choices=["versions", "deps", "both", "install", "upstream"],
                    default="both")
    a = ap.parse_args()
    if a.seed:
        return seed(a.seed)
    notes = {}
    if a.dep_rows:
        for line in open(a.dep_rows, encoding="utf-8"):
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            pkg, row = line.split("|", 1)
            notes[pkg.strip()] = row.strip()
    out = []
    if a.only in ("versions", "both"):
        out.append(version_table())
    if a.only in ("deps", "both"):
        out.append(dep_table(set(a.verified.split()), set(a.fixed.split()), notes))
    if a.only == "install":
        out.append(install_table(a.install_rows))
    if a.only == "upstream":
        out.append(upstream_rows())
    print("\n\n".join(out))


if __name__ == "__main__":
    main()
