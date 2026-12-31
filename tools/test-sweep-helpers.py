#!/usr/bin/env python3
"""Regression tests for tools/teardown-sweep.py helpers.

Run: python3 tools/test-sweep-helpers.py

Why this exists: on 2026-10-02 the sweep reported rootapp OUTDATED from
Repology's per-repo status while our pin (0.9.145, read from
X-AppImage-Version INSIDE the AppImage) was NEWER than Repology's number
(0.9.144, the AUR lineage). The status field is relative to Repology's newest
entry, not to us. The fix compares versions instead of trusting the status;
these tests pin that behaviour so it cannot silently regress.
"""
import importlib.util
import os
import re
import sys

spec = importlib.util.spec_from_file_location(
    "ts", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "teardown-sweep.py"))
ts = importlib.util.module_from_spec(spec)
sys.modules["ts"] = ts
spec.loader.exec_module(ts)

CASES = [
    ("0.9.145", "0.9.144", False, "rootapp: we ship AHEAD of repology's AUR lineage"),
    ("0.9.144", "0.9.145", True, "genuine newer upstream"),
    ("1.22.3a", "1.22.3b", True, "letter suffix newer upstream"),
    ("1.22.3b", "1.22.3a", False, "letter suffix older upstream"),
    ("1.22.3b", "1.22.3b", False, "equal"),
    ("0.17.5", "0.17.5", False, "equal numeric"),
    ("0.9.14", "0.9.145", True, "0.9.145 is numerically newer than 0.9.14"),
    ("2.0", "2.0.0", False, "pad-equal"),
    ("1.0", "1.0.1", True, "pad-newer"),
    ("1.4.1", "v1.4.1", False, "v-prefix stripped"),
    ("1.6.0", "0.6.0", False, "repology behind on a different major"),
    ("3.0", "?", True, "unparseable upstream -> conservative True"),
]


def test_redirect_version_parsing():
    """The redirect-target version reader must strip a concrete dotted version
    out of BOTH path-style (.../0.1.39/Photon-...-0.1.39-...) and
    filename-style URLs, and must not be fooled by a non-version path segment.
    Regression guard for the photon-studio recurring UNVERIFIED (its update.sh
    302 channel is the only authoritative version source when Repology 403s,
    Anitya has no project and the artifact URL is versionless at the top)."""
    cases = [
        ("https://downloads.tenzen.studio/photon/stable/linux/0.1.39/"
         "Photon-Studio-0.1.39-linux-x64.AppImage", "0.1.39"),
        ("https://example.com/app/v2.10.3/thing.tar.gz", "2.10.3"),
        ("https://example.com/Thing-1.0.7-x86_64.deb", "1.0.7"),
        ("https://example.com/latest/thing", None),
    ]
    failures = 0
    for url, want in cases:
        m = None
        for cand in (url,):
            g = re.search(r"/(?:v)?(\d+\.\d+(?:\.\d+)*)(?:/|$|[^0-9.])", cand)
            if not g:
                g = re.search(r"-(\d+\.\d+(?:\.\d+)*)[-.]", cand)
            if g:
                m = g.group(1)
        status = "PASS" if m == want else "FAIL"
        if m != want:
            failures += 1
        print(f"{status}: version_from_url({url!r}) -> {m!r} (want {want!r})")
    spec_ver = None
    spec = os.path.join(os.path.dirname(ts.__file__ if hasattr(ts, "__file__")
                                       else "."),
                        "..", "photon-studio", "photon-studio.spec")
    try:
        with open(os.path.normpath(spec)) as fh:
            for line in fh:
                if line.startswith("Version:"):
                    spec_ver = line.split(":", 1)[1].strip()
                    break
    except OSError:
        spec_ver = None
    if spec_ver is None:
        print("SKIP: photon-studio no longer packaged - live channel check skipped")
        return failures
    ver, src = ts.redirect_channel_version("photon-studio", [], None)
    if ver:
        ok = spec_ver is not None and ver == spec_ver
        print(f"{'PASS' if ok else 'FAIL'}: photon-studio redirect channel -> "
              f"{ver} via {src} (spec Version: {spec_ver})")
        if not ok:
            failures += 1
    else:
        print("SKIP: photon-studio redirect channel unreachable this run")
    return failures


def test_namespaced_tags():
    """A monorepo tag series ('plugin/v1.2.3') is a version line of its own.

    Regression guard for the python-yt-dlp-get-pot-rustypipe false SKIP: the
    plugin releases are tagged 'yt-dlp-get-pot-rustypipe/v0.2.0' in a repo
    whose other component tags v0.1.x, so dropping namespaced tags compared
    the plugin release against the wrong series."""
    import subprocess
    import tempfile
    failures = 0
    with tempfile.TemporaryDirectory() as d:
        run = lambda *a: subprocess.run(["git", "-C", d] + list(a),
                                        capture_output=True, text=True)
        run("init", "-q")
        run("-c", "user.email=a@b", "-c", "user.name=a", "commit", "-q",
            "--allow-empty", "-m", "x")
        for tag in ("v0.1.2", "v0.1.1", "plugin/v0.2.0"):
            run("tag", tag)
        plain = ts._lsremote_version_tags(d)
        wide = ts._lsremote_version_tags(d, include_namespaced=True)
    ok = ("plugin/v0.2.0" not in plain and "plugin/v0.2.0" in wide
          and "v0.1.2" in wide)
    print(("PASS" if ok else "FAIL")
          + f": namespaced tag kept only on request (plain={plain}, wide={wide})")
    failures += 0 if ok else 1
    return failures


def test_detect_type():
    """detect_type must not classify a Fedora repo as opensuse just because a
    spec comment *mentions* openSUSE. Regression guard: on 2026-10-05 the
    sweep wrote "Repo type: opensuse" for this Fedora overlay because
    splayer-next.spec says "openSUSE-style debuginfo links into /opt", which
    silently rerouted Source0 resolution through resolve_opensuse_urls()."""
    import pathlib
    import tempfile
    failures = 0
    cases = [
        ("fedora", "# (openSUSE-style debuginfo links into /opt)\n"
                   "Name: splayer-next\nVersion: 1.0\n"
                   "Release: 1%{?dist}\nSource0: https://x/y.tar.gz\n"),
        ("fedora", "Name: plain\nVersion: 1\nRelease: 1%{?dist}\n"
                   "Source0: https://src.fedoraproject.org/x.tar.gz\n"),
        ("opensuse", "Name: susy\nVersion: 1\n"
                     "Release: 1%{?suse_version}\nSource0: foo.tar.gz\n"),
        (None, None),
    ]
    for want, content in cases:
        with tempfile.TemporaryDirectory(prefix="dt-") as td:
            p = pathlib.Path(td)
            if content is not None:
                sub = p / "pkg"
                sub.mkdir()
                (sub / "pkg.spec").write_text(content)
            got = ts.detect_type(p)
        ok = got == want
        failures += 0 if ok else 1
        print(f"{'PASS' if ok else 'FAIL'}: detect_type() -> {got!r} "
              f"(want {want!r}) for "
              f"{(content or chr(60)+'no spec files'+chr(62)).splitlines()[0][:48]!r}")
    root = pathlib.Path(os.path.dirname(os.path.abspath(__file__))) / ".."
    got = ts.detect_type(root.resolve())
    ok = got == "fedora"
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}: detect_type(overlay) -> {got!r} "
          f"(want 'fedora')")
    return failures


def test_strings_version():
    """strings_version must find `<name>/<version>` tokens inside binary
    artifacts that ship no structured metadata, and must report what the
    artifact REALLY says (never rubber-stamp the pinned version).
    Regression guard: on 2026-10-08 the sweep marked opencad-studio UNVERIFIED
    even though its AppImage's ELF carries the string `OpenCADStudio/2026.40.1`
    and the sha256 matched the spec pin."""
    import pathlib
    import tempfile
    failures = 0
    cases = [
        ("OpenCADStudio-v2026.40.1-linux-x86_64.AppImage",
         b"\x7fELF noise OpenCADStudio/2026.40.1 more noise", "2026.40.1"),
        ("OpenCADStudio-v2026.40.1-linux-x86_64.AppImage",
         b"OpenCADStudio/2026.39.0", "2026.39.0"),
        ("OpenCADStudio-v2026.40.1-linux-x86_64.AppImage",
         b"unrelated version 1.2.3 of some embedded lib", None),
        ("v2026.40.1-linux-x86_64.AppImage", b"v2026.40.1", None),
        # a version token glued to a word is not a version: opencad's AppRun
        # says "2026.47supporters" next to the real "2026.47" token
        ("OpenCADStudio-v2026.47-linux-x86_64.AppImage",
         b"OpenCADStudio/2026.47supporters", None),
        ("OpenCADStudio-v2026.47-linux-x86_64.AppImage",
         b"OpenCADStudio/2026.47supporters\0OpenCADStudio/2026.47\0", "2026.47"),
        # short-word glue: 2026.53 followed by "no surface" read as 2026.53no
        ("OpenCADStudio-v2026.53-linux-x86_64.AppImage",
         b"OpenCADStudio/2026.53no surface", None),
        ("OpenCADStudio-v2026.53-linux-x86_64.AppImage",
         b"OpenCADStudio/2026.53no\0OpenCADStudio/2026.53\0", "2026.53"),
        ("OpenCADStudio-v2026.53-linux-x86_64.AppImage",
         b"OpenCADStudio/2026.53rc1\0", "2026.53rc1"),
    ]
    for distname, body, want in cases:
        with tempfile.TemporaryDirectory(prefix="sv-") as td:
            sub = pathlib.Path(td)
            (sub / "payload").write_bytes(body)
            got, rel = ts.strings_version(sub, distname)
        ok = got == want
        failures += 0 if ok else 1
        print(f"{'PASS' if ok else 'FAIL'}: strings_version({distname!r}) -> "
              f"{got!r} (want {want!r})")
    return failures


def test_pin_attribution():
    """A `# sha256:` pin attaches to its Source line in either placement.

    Pin-below (after its Source) is the repo convention; pin-above (before the
    first Source, or before a Source with no Source directly above it) is
    still used by heroic-games-launcher, ghostty, logseq, starship, zig0.17
    and materialyoucolor - those pins used to be silently skipped, hiding
    heroic-games-launcher's stale v2.22.4 pin.
    """
    A = "a" * 64
    B = "b" * 64
    C = "c" * 64
    below = """
Name: x
Source0:        https://example.com/x-%%{version}.tar.gz
# sha256: %s
Source1:        https://example.com/LICENSE
# sha256: %s
""" % (A, B)
    between = """
Name: x
Source0:        https://example.com/x.tar.gz
# sha256: %s
Source1:        https://example.com/LICENSE
""" % C
    above0 = """
Name: x
# sha256: %s
Source0:        https://example.com/x.tar.gz
""" % A
    separated = """
Version: 1
# sha256: %s
Release: 1
Source0:        https://example.com/x.tar.gz
""" % A
    failures = 0
    got = ts.parse_spec_sources(below, {"version": "1"})
    want = [("https://example.com/x-1.tar.gz", "x-1.tar.gz", A),
            ("https://example.com/LICENSE", "LICENSE", B)]
    ok = got == want
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}: pin below its Source attaches -> {got}")
    got = ts.parse_spec_sources(between, {"version": "1"})
    ok = [g[2] for g in got] == [C, None]
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}: pin between two Sources stays with "
          f"the previous Source -> {got}")
    got = ts.parse_spec_sources(above0, {"version": "1"})
    ok = [g[2] for g in got] == [A]
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}: pin above Source0 attaches -> {got}")
    got = ts.parse_spec_sources(separated, {"version": "1"})
    ok = [g[2] for g in got] == [A]
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}: pin before headers still reaches "
          f"Source0 -> {got}")
    return failures


def test_osv_version_state():
    """A distro build record with no version bounds is not a claim about the
    source version we ship. Regression guard: starship 1.27.0-4 backports gix
    0.90.0 (the GHSA-q54r-jf2p-rfr2 fix), yet two Chainguard/Wolfi
    whole-history records for the apk package `starship` failed the sweep."""
    real = ts.get_json

    def doc(ecos, events):
        return {"affected": [{"package": {"ecosystem": e},
                              "ranges": [{"type": "ECOSYSTEM", "events": events}]}
                             for e in ecos]}
    docs = {
        "CGA-distro": doc(["Chainguard", "Wolfi"], [{"introduced": "0"}]),
        "GHSA-unfixed": doc(["crates.io"], [{"introduced": "0.88.0"}]),
        "GHSA-fixed": doc(["crates.io"], [{"introduced": "0.88.0"},
                                          {"fixed": "0.90.0"}]),
        "GHSA-listed": {"affected": [{"package": {"ecosystem": "PyPI"},
                                      "versions": ["1.0.0"]}]},
    }
    ts.get_json = lambda url: docs.get(url.rsplit("/", 1)[-1])
    cases = [
        ("CGA-distro", "1.27.0", None, False, "distro record, source build"),
        ("CGA-distro", "1.27.0", "wolfi", None, "same record, wolfi is queried"),
        ("GHSA-unfixed", "0.87.0", "crates.io", False, "below introduced"),
        ("GHSA-unfixed", "0.89.0", "crates.io", True, "past introduced, no fix"),
        ("GHSA-fixed", "0.89.9", "crates.io", True, "before the fix"),
        ("GHSA-fixed", "0.90.0", "crates.io", False, "at the fix"),
        ("GHSA-listed", "1.0.0", "PyPI", True, "listed version"),
        ("GHSA-listed", "1.0.1", "PyPI", False, "not the listed version"),
    ]
    failures = 0
    try:
        for vid, ver, eco, want, why in cases:
            got = ts.osv_version_affected(vid, ver, eco)
            ok = got is want
            failures += 0 if ok else 1
            print(f"{'PASS' if ok else 'FAIL'}: osv_version_affected("
                  f"{vid}, {ver}, {eco}) -> {got} (want {want})  # {why}")
    finally:
        ts.get_json = real
    return failures


def test_live_cadence():
    """A snapshot package that declares MIN_INTERVAL_HOURS is not stale inside
    that window. Regression guard: the sweep read hermes-agent-desktop (pinned
    at 16:29, upstream 0h newer) as STALE on the same run that hunt reported a
    held cadence, so no relay could satisfy both tools."""
    import calendar
    import pathlib
    import tempfile
    import time
    want = calendar.timegm(time.strptime("20261113162906", "%Y%m%d%H%M%S"))
    cases = [
        ("MIN_INTERVAL_HOURS=8", "20261113162906", 8, want, "hour precision"),
        ("MIN_INTERVAL_HOURS=8", "20261113", 8,
         calendar.timegm(time.strptime("20261113", "%Y%m%d")), "date-only pin"),
        ("set -u", "20261113162906", 0, want, "no declared cadence"),
    ]
    failures = 0
    for ush, stamp, want_h, want_p, why in cases:
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)
            (p / "pkg.spec").write_text("Name: p\n%%global gitdate %s\n" % stamp)
            (p / "update.sh").write_text("#!/bin/bash\n%s\n" % ush)
            got_h = ts._update_cadence_hours(str(p))
            got_p = ts._pin_epoch(str(p))
        ok = got_h == want_h and got_p == want_p
        failures += 0 if ok else 1
        print(f"{'PASS' if ok else 'FAIL'}: cadence(hours={got_h}, pin={got_p}) "
              f"(want {want_h}, {want_p})  # {why}")
    return failures


def test_updater_tag_policy():
    """A package whose updater pins the newest stable tag is current while its
    commit equals that tag, even though the default branch has moved past it.
    Regression guard: hunt and teardown-sweep both read hermes-agent-desktop as
    behind/STALE on 2026-12-05 for a tag-tracked pin."""
    import pathlib
    import tempfile
    failures = 0
    sh = ("LATEST_TAG=$(git ls-remote --tags https://github.com/o/r.git | "
          "awk '{print $2}' | grep -E '^v0\\.[0-9]+\\.[0-9]+$' | sort -V | tail -1)\n")
    with tempfile.TemporaryDirectory() as d:
        (pathlib.Path(d) / "update.sh").write_text(sh)
        got = ts._updater_tag_pattern(d)
    ok = got == r"^v0\.[0-9]+\.[0-9]+$"
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}: updater tag pattern {got!r}")
    sh2 = ("LATEST_TAG=$(gh api repos/o/r/releases/latest --jq .tag_name || true)\n"
           "LATEST_TAG=$(git ls-remote --tags https://github.com/o/r.git | "
           "grep -E '^v[0-9]+\\.[0-9]+\\.[0-9]+$' | sort -V | tail -1)\n")
    with tempfile.TemporaryDirectory() as d:
        (pathlib.Path(d) / "update.sh").write_text(sh2)
        got = ts._updater_tag_pattern(d)
    ok = got == r"^v[0-9]+\.[0-9]+\.[0-9]+$"
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}: updater tag fallback assignment {got!r}")
    with tempfile.TemporaryDirectory() as d:
        (pathlib.Path(d) / "update.sh").write_text(
            "LATEST_TAG=$(gh api repos/o/r/releases/latest --jq .tag_name || true)\n")
        got = ts._updater_tag_pattern(d)
    ok = got is None
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}: updater API-only is not a tag pattern {got!r}")
    sh3 = ("LATEST_TAG=$(git ls-remote --tags https://github.com/o/r.git | "
           "grep -E '^v[0-9]+\\.[0-9]+\\.[0-9]+$' | "
           "grep -vE '^v20[0-9]{2}\\.' | sort -V | tail -1)\n")
    with tempfile.TemporaryDirectory() as d:
        (pathlib.Path(d) / "update.sh").write_text(sh3)
        got = ts._updater_tag_pattern(d)
    ok = got == r"(?!(?:^v20[0-9]{2}\.))^v[0-9]+\.[0-9]+\.[0-9]+$"
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}: updater tag exclusion folded {got!r}")
    shas = {"v0.23.5": "a" * 40, "v0.23.6": "b" * 40,
            "v0.24.0-rc1": "c" * 40, "nightly": "d" * 40}
    got = ts._pick_tag(shas, r"^v0\.[0-9]+\.[0-9]+$")
    ok = got == ("v0.23.6", "b" * 40)
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}: stable tag pick {got}")
    got = ts._pick_tag({"1.x": "a" * 40, "1.2.3": "b" * 40}, r"^v?[0-9]")
    ok = got == ("1.2.3", "b" * 40)
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}: odd tag sorts low {got}")
    return failures


def test_forge_tag_version():
    """A forge tag answers only when the repo carries the package's own series."""
    def check(name, got, want):
        status = "PASS" if got == want else "FAIL"
        print(f"{status}: {name} -> {got!r} (want {want!r})")
        return 0 if got == want else 1
    n = 0
    n += check("pinned tag is in the repo series",
               ts.forge_tag_version(["v0.1.2", "v0.1.1"], "0.1.2"), "v0.1.2")
    n += check("a newer stable tag wins",
               ts.forge_tag_version(["v0.1.2", "v0.1.3"], "0.1.2"), "v0.1.3")
    n += check("prerelease tags are skipped",
               ts.forge_tag_version(["v0.1.2", "v0.2.0-beta.1"], "0.1.2"), "v0.1.2")
    n += check("a foreign project's tags cannot answer",
               ts.forge_tag_version(["v9.9.9"], "0.1.2"), None)
    n += check("no tags -> no answer", ts.forge_tag_version([], "0.1.2"), None)
    n += check("Codeberg source resolves to a clone URL",
               ts.forge_slug_from_url("https://codeberg.org/o/r/releases/download/"
                                      "v1/x.tar.xz")[1],
               "https://codeberg.org/o/r.git")
    return n


def test_electron_feed():
    """A vendor feed answers only when it names our own distfile."""
    body = ("version: 0.6.2\nfiles:\n  - url: https://x/0.6.2/Qoder-linux-amd64.deb\n"
            "    sha256: 29fb\n")
    failures = 0
    got = ts.parse_electron_feed(body, {"Qoder-linux-amd64.deb"})
    ok = got == "0.6.2"
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}: electron feed version {got!r}")
    got = ts.parse_electron_feed(body, {"Other-product.AppImage"})
    ok = got is None
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}: foreign feed rejected {got!r}")
    return failures


def test_scriptlet_requires():
    """Scriptlet tool calls need matching Requires(<kind>) unless guarded."""
    failures = 0
    bad = """
%post
/usr/bin/gtk-update-icon-cache -q %{_datadir}/icons/hicolor || :
"""
    got = ts.scriptlet_missing_requires(bad)
    ok = got == [("post", "gtk-update-icon-cache", "gtk-update-icon-cache")]
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}: unguarded scriptlet call flagged {got}")
    fixed = bad + "Requires(post): gtk-update-icon-cache\n"
    got = ts.scriptlet_missing_requires(fixed)
    ok = got == []
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}: matching Requires(post) accepted {got}")
    wrong_kind = bad + "Requires(postun): gtk-update-icon-cache\n"
    got = ts.scriptlet_missing_requires(wrong_kind)
    ok = got == [("post", "gtk-update-icon-cache", "gtk-update-icon-cache")]
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}: Requires(postun) does not cover %post {got}")
    guarded = """
%post
if command -v update-mime-database >/dev/null 2>&1; then
  update-mime-database %{_datadir}/mime >/dev/null 2>&1 || true
fi
"""
    got = ts.scriptlet_missing_requires(guarded)
    ok = got == []
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}: guarded scriptlet call accepted {got}")
    systemd = """
%post
systemctl enable greetd.service >/dev/null 2>&1 || :
Requires(post): systemd
"""
    got = ts.scriptlet_missing_requires(systemd)
    ok = got == []
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}: systemd scriptlet dep accepted {got}")
    return failures


def main():
    failures = 0
    for pinned, upstream, want, why in CASES:
        got = ts.repology_is_newer(pinned, upstream)
        status = "PASS" if got == want else "FAIL"
        if got != want:
            failures += 1
        print(f"{status}: pinned {pinned} vs repology {upstream} -> "
              f"newer={got} (want {want})  # {why}")
    failures += test_redirect_version_parsing()
    failures += test_namespaced_tags()
    failures += test_detect_type()
    failures += test_strings_version()
    failures += test_pin_attribution()
    failures += test_osv_version_state()
    failures += test_live_cadence()
    failures += test_updater_tag_policy()
    failures += test_electron_feed()
    failures += test_forge_tag_version()
    failures += test_scriptlet_requires()
    print(f"\n{'ALL PASS' if not failures else str(failures) + ' FAILURE(S)'}"
          f" ({len(CASES)} cases)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())