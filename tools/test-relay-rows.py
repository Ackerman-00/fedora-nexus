#!/usr/bin/env python3
"""Tests for hunt.py's install-table citation checker.

Run: python3 tools/test-relay-rows.py
"""
import importlib.util
import os
import sys

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("hunt", os.path.join(here, "hunt.py"))
hunt = importlib.util.module_from_spec(spec)
sys.modules["hunt"] = hunt
spec.loader.exec_module(hunt)

FAILS = []


def check(name, got, want):
    if got != want:
        FAILS.append("%s: got %r want %r" % (name, got, want))


HEADER = ("| package | COPR build | chroot | installed NVR | verdict |\n"
          "| --- | --- | --- | --- | --- |\n")

# the motivating defect (run 49712139367): build 11492788 built release 74,
# but the row cited it with the -75 NVR that build 11505898 produced
BLOCK = (
    "run_id: 111\nstatus: complete\n\n"
    + HEADER
    + "| ladybird-unstable | 11492788 | fedora-44-x86_64"
      " | ladybird-unstable-0.0.0-75.20261216gita52915f.fc44 | PASS |\n"
      "| nimbra | 11506483 | fedora-45-x86_64 | nimbra-0.1.66-3.fc45.x86_64 | PASS |\n"
      "| wlroots | local-teardown | fedora-44-x86_64 | wlroots-0.20.3-1.fc44 | PASS |\n\n"
      "run_id: 999\nstatus: complete\n\n"
    + HEADER
    + "| stale-pkg | 42 | fedora-44-x86_64 | stale-pkg-9.9.9-1.fc44 | FAIL |\n"
)

RESULTS = {
    "fedora-44-x86_64/11492788-ladybird-unstable": {"packages": [
        {"name": "ladybird-unstable", "epoch": None, "version": "0.0.0",
         "release": "74.20261215git47d74fb.fc44", "arch": "x86_64"}]},
    "fedora-45-x86_64/11506483-nimbra": {"packages": [
        {"name": "nimbra", "epoch": None, "version": "0.1.66",
         "release": "3.fc45", "arch": "x86_64"}]},
    "fedora-44-x86_64/11506440-nimbra": {"packages": [
        {"name": "nimbra", "epoch": "2", "version": "0.1.66",
         "release": "2.fc44", "arch": "x86_64"}]},
}


def fake_fetch(url):
    key = url.split("/results/ackerman/nexus/")[1]
    key = key[: -len("/results.json")]
    return RESULTS.get(key)


def main():
    rows = hunt.parse_install_rows(BLOCK)
    check("parse reads only the newest block", len(rows), 3)
    check("parse keeps the build cell", rows[0][1], "11492788")
    check("nvr strips the arch suffix", hunt.norm_relayed_nvr("nimbra-0.1.66-3.fc45.x86_64"),
          "nimbra-0.1.66-3.fc45")
    check("nvr strips a trailing note",
          hunt.norm_relayed_nvr("nimbra-0.1.66-2.fc44 (repodata proof)"), "nimbra-0.1.66-2.fc44")

    checked, skipped, findings = hunt.check_install_rows(rows, fake_fetch)
    check("checked", checked, 2)
    check("skipped", skipped, 1)
    check("one finding for the wrong citation", len(findings), 1)
    check("finding kind", findings[0][0], "citation-mismatch")
    check("finding names the build", "11492788" in " ".join(findings[0]), True)

    fixed = BLOCK.replace("75.20261216gita52915f", "74.20261215git47d74fb")
    checked, skipped, findings = hunt.check_install_rows(hunt.parse_install_rows(fixed), fake_fetch)
    check("correct citation passes", findings, [])

    noted = ("run_id: 111\n" + HEADER
             + "| nimbra | 11506440 | fedora-44-x86_64 | nimbra-0.1.66-2.fc44 (repodata proof)"
               " | PASS |\n")
    checked, skipped, findings = hunt.check_install_rows(hunt.parse_install_rows(noted), fake_fetch)
    check("note-suffixed row with epoch in results passes", findings, [])

    epoch = ("run_id: 111\n" + HEADER
             + "| zen-browser | 11506440 | fedora-44-x86_64 | zen-browser-1.26b-1.fc44 | PASS |\n")
    RESULTS["fedora-44-x86_64/11506440-zen-browser"] = {"packages": [
        {"name": "zen-browser", "epoch": "2", "version": "1.26b", "release": "1.fc44",
         "arch": "x86_64"}]}
    checked, skipped, findings = hunt.check_install_rows(hunt.parse_install_rows(epoch), fake_fetch)
    check("cell without epoch matches epoch-carrying results", findings, [])

    try:
        hunt.check_install_rows(rows, lambda url: None)
    except RuntimeError:
        raised = True
    else:
        raised = False
    check("all rows unreachable raises, not passes", raised, True)

    # a row whose directory name differs from the COPR package name resolves
    # through the spec Name mapping, not the bare directory name.
    RESULTS["fedora-44-x86_64/11382149-python3-materialyoucolor"] = {"packages": [
        {"name": "python3-materialyoucolor", "epoch": None, "version": "3.1.0",
         "release": "1.fc44", "arch": "x86_64"}]}
    mycolor = hunt.parse_install_rows(
        "run_id: 111\n" + HEADER
        + "| materialyoucolor | 11382149 | fedora-44-x86_64"
          " | python3-materialyoucolor-3.1.0-1.fc44.x86_64 | PASS |\n")
    checked, skipped, findings = hunt.check_install_rows(
        mycolor, fake_fetch, {"materialyoucolor": "python3-materialyoucolor"})
    check("spec-Name mapping resolves results.json", findings, [])
    try:
        hunt.check_install_rows(mycolor, fake_fetch)
    except RuntimeError:
        unmapped_raises = True
    else:
        unmapped_raises = False
    check("unmapped dir name cannot pass as unreachable", unmapped_raises, True)

    # install_table must emit COPR's full chroot directory name, or relay-rows
    # builds .../<chroot>/<build>-<pkg>/results.json URLs that 404.
    spec2 = importlib.util.spec_from_file_location(
        "relay_scaffold", os.path.join(here, "relay-scaffold.py"))
    rs = importlib.util.module_from_spec(spec2)
    sys.modules["relay_scaffold"] = rs
    spec2.loader.exec_module(rs)
    check("numeric chroot maps", rs.copr_chroot("44"), "fedora-44-x86_64")
    check("rawhide maps", rs.copr_chroot("rawhide"), "fedora-rawhide-x86_64")
    check("full chroot unchanged", rs.copr_chroot("fedora-45-x86_64"), "fedora-45-x86_64")
    check("nvr key strips epoch arch dist and package",
          rs.nvr_key("zen-browser", "2:zen-browser-1.26b-1.fc44.x86_64"), "1.26b-1")
    check("nvr key strips src.rpm wrapper",
          rs.nvr_key("nimbra", "nimbra-0.1.66-3.src.rpm"), "0.1.66-3")
    check("build nvr strips package prefix",
          rs.build_nvr("nimbra", "https://x/srpm-builds/1/nimbra-0.1.66-3.src.rpm"),
          "0.1.66-3")
    check("running builds are not succeeded citations",
          rs.succeeded_build_ids([{"id": 1, "state": "running",
                                   "source_package": {"name": "a",
                                                      "url": "https://x/a-1-1.src.rpm"}}]),
          {})
    old_builds, old_specs, old_all = rs.H.newest_builds, rs.H.specs, rs.all_builds
    running_build = {
        "id": 11599999, "state": "running",
        "source_package": {"name": "nimbra",
                           "url": "https://x/srpm-builds/11599999/nimbra-0.1.66-4.src.rpm"}}
    ok_build = {
        "id": 11506483, "state": "succeeded",
        "source_package": {"name": "nimbra",
                           "url": "https://x/srpm-builds/11506483/nimbra-0.1.66-3.src.rpm"}}
    zen_build = {
        "id": 11506440, "state": "succeeded",
        "source_package": {"name": "zen-browser",
                           "url": "https://x/srpm-builds/11506440/zen-browser-1.26b-1.src.rpm"}}
    try:
        # newest build is running release 4; installed release 3 must cite the
        # succeeded release-3 build, not the in-flight one.
        rs.H.newest_builds = lambda: {"nimbra": (None, None, "running", 11599999)}
        rs.H.specs = lambda: []
        rs.all_builds = lambda: [running_build, ok_build, zen_build]
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as tf:
            tf.write("nimbra|44|nimbra-0.1.66-3.fc44.x86_64|true|PASS|\n"
                     "zen-browser|44|2:zen-browser-1.26b-1.fc44.x86_64|true|PASS|\n"
                     "ghostty|44|ghostty-9.9.9-1.fc44.x86_64|true|PASS|\n")
            tmp = tf.name
        try:
            table = rs.install_table([tmp])
        finally:
            os.unlink(tmp)
        # installed release 4 has only a running build, whose chroot task
        # already published the NVR: cite that build.
        rs.all_builds = lambda: [running_build]
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as tf:
            tf.write("nimbra|44|nimbra-0.1.66-4.fc44.x86_64|true|PASS|\n")
            tmp2 = tf.name
        try:
            table2 = rs.install_table([tmp2])
        finally:
            os.unlink(tmp2)
    finally:
        rs.H.newest_builds, rs.H.specs, rs.all_builds = old_builds, old_specs, old_all
    check("install table cites succeeded build for the installed NVR",
          "| nimbra | 11506483 | fedora-44-x86_64 | nimbra-0.1.66-3.fc44.x86_64 | PASS |" in table,
          True)
    check("install table does not cite an in-flight build",
          "11599999" in table, False)
    check("install table matches epoch+dist installed NVR",
          "| zen-browser | 11506440 | fedora-44-x86_64 | 2:zen-browser-1.26b-1.fc44.x86_64 | PASS |" in table,
          True)
    check("unmatched installed NVR gets no build id",
          "| ghostty | - | fedora-44-x86_64 | ghostty-9.9.9-1.fc44.x86_64 | PASS |" in table,
          True)
    check("running build cited only for its own NVR",
          "| nimbra | 11599999 | fedora-44-x86_64 | nimbra-0.1.66-4.fc44.x86_64 | PASS |" in table2,
          True)
    check("install table row has full chroot",
          "| 44 |" in table, False)

    if FAILS:
        for f in FAILS:
            print("FAIL: %s" % f)
        sys.exit(1)
    print("test-relay-rows: all checks passed")


if __name__ == "__main__":
    main()
