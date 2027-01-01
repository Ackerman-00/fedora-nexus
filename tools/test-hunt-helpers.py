#!/usr/bin/env python3
"""Tests for hunt.py's README/chroot parity helpers.

Run: python3 tools/test-hunt-helpers.py
"""
import hashlib
import importlib.util
import os
import sys
import tempfile

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("hunt", os.path.join(here, "hunt.py"))
hunt = importlib.util.module_from_spec(spec)
sys.modules["hunt"] = hunt
spec.loader.exec_module(hunt)

FAILS = []


def check(name, got, want):
    if got != want:
        FAILS.append("%s: got %r want %r" % (name, got, want))


READMES = [
    ("> **Supported releases:** Fedora 44, 45 and Rawhide (x86_64), exactly the\n"
     "> three chroots this COPR builds.\n>\n", ({44, 45}, True)),
    ("> **Supported releases:** Fedora 44 and Rawhide (x86_64).\n>\n", ({44}, True)),
    ("> **Supported releases:** Fedora 44.\n>\n", ({44}, False)),
    ("no support line here\n", (None, None)),
    ("> **Supported releases:** Fedora 44, 45 and Rawhide (x86_64). Fedora 45 is\n"
     "> current stable; Rawhide is Fedora 46 (`fedora-release-46-0.1`).\n>\n",
     ({44, 45}, True)),
    ("> **Supported releases:** Fedora 44 and Rawhide (x86_64). Rawhide is Fedora 45.\n>\n",
     ({44}, True)),
    ("> **Supported releases:** Fedora 44, 45 and Rawhide (x86_64), exactly the three\n"
     "> chroots this COPR builds. Fedora 42 reached end-of-life on 2026-06-02, so its\n"
     "> chroot is disabled.\n>\n", ({44, 45}, True)),
]
for text, want in READMES:
    check("parse %r" % text[:40], hunt.supported_releases(text), want)

check("in-sync", hunt.chroot_doc_findings({44, 45}, True, {44, 45}, True), [])
check("undocumented chroot",
      [f[1] for f in hunt.chroot_doc_findings({44, 45}, True, {45}, True)],
      ["F44 chroot builds but README does not list it"])
check("phantom release",
      [f[1] for f in hunt.chroot_doc_findings({44}, True, {44, 46}, True)],
      ["README lists F46 but no chroot builds it"])
check("rawhide drift",
      [f[1] for f in hunt.chroot_doc_findings({44}, False, {44}, True)],
      ["rawhide chroot=False, README rawhide=True"])

check("hold detected", hunt.live_hold_reason("%global live_hold_reason upstream deleted lang/gjs in 9b67eb5\n"), "upstream deleted lang/gjs in 9b67eb5")
check("hold absent", hunt.live_hold_reason("%global commit abc\n"), None)
check("hold case-insensitive-flag, spaced", hunt.live_hold_reason("%GLOBAL  live_hold_reason   spaced out reason  \n"), "spaced out reason")

check("feed url", hunt.feed_url_from_update_sh('FEED="https://download.example/x/latest-linux.yml"\n'),
      "https://download.example/x/latest-linux.yml")
check("feed unquoted", hunt.feed_url_from_update_sh("FEED=https://a/b/latest.yaml\n"), "https://a/b/latest.yaml")
check("feed non-yml", hunt.feed_url_from_update_sh('FEED="https://a/b.json"\n'), None)
check("feed absent", hunt.feed_url_from_update_sh("SPEC_FILE=x.spec\n"), None)

NIGHTLY = "Name: p\nVersion: 1.2^%{gitdate}git%{shortcommit}\n"
check("frozen snapshot base",
      hunt.basever_findings('BASE_VER="25.04"\n', NIGHTLY),
      ["BASE_VER hardcoded to 25.04 while the spec tracks git snapshots; "
       "derive it from the newest upstream tag"])
check("base derived from tags",
      hunt.basever_findings('BASE_VER=$(git ls-remote --tags https://h/r.git | tail -1)\n', NIGHTLY), [])
check("placeholder base is not a frozen release",
      hunt.basever_findings('BASE_VER="0"\n', NIGHTLY), [])
check("tag-pinned spec needs no base version",
      hunt.basever_findings('BASE_VER="25.04"\n', "Name: p\nVersion: 1.2\n"), [])

check("in-flight build is not settled", hunt.build_settled("running"), False)
check("pending build is not settled", hunt.build_settled("pending"), False)
check("succeeded build is settled", hunt.build_settled("succeeded"), True)
check("failed build is settled, so it is reported", hunt.build_settled("failed"), True)

import tempfile as _tf
import calendar as _cal
import time as _time
_want = _cal.timegm(_time.strptime("20261113162906", "%Y%m%d%H%M%S"))
with _tf.TemporaryDirectory() as _d:
    _p = os.path.join(_d, "p.spec")
    open(_p, "w").write("Name: p\n%global gitdate 20261113162906\nVersion: 1\n")
    _stamp = hunt.pinned_epoch(_p)
check("14-digit gitdate keeps the hour", _stamp, _want)
with _tf.TemporaryDirectory() as _d:
    _p = os.path.join(_d, "p.spec")
    open(_p, "w").write("Name: p\n%global gitdate 20261113\nVersion: 1\n")
    _stamp = hunt.pinned_epoch(_p)
check("8-digit gitdate parses at midnight", _stamp, _cal.timegm(_time.strptime("20261113", "%Y%m%d")))
with _tf.TemporaryDirectory() as _d:
    _p = os.path.join(_d, "p.spec")
    open(_p, "w").write("Name: p\nVersion: 0.0.0\nRelease: 31.20261115giteb909f8\n")
    _stamp = hunt.pin_stamp(_p)
check("date-only Release stamp is readable", _stamp, "20261115")
with _tf.TemporaryDirectory() as _d:
    _p = os.path.join(_d, "p.spec")
    open(_p, "w").write("Name: p\nVersion: 1.0\nRelease: 3\n")
    _stamp = hunt.pin_stamp(_p)
check("tag-pinned spec carries no snapshot stamp", _stamp, "")

_rx = hunt.asset_regex("OpenClaw-%{version}-amd64.deb")
check("asset regex accepts the release asset", bool(_rx.match("OpenClaw-2026.11.2-amd64.deb")), True)
check("asset regex rejects another platform", bool(_rx.match("OpenClaw-2026.11.3-arm64.dmg")), False)
check("asset regex handles a literal version", bool(hunt.asset_regex(
    "omnirush-linux-amd64-3.8.4.deb").match("omnirush-linux-amd64-3.8.4.deb")), True)

class _Resp:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

_calls = {"n": 0}
_real_urlopen = hunt.urllib.request.urlopen

def _flaky(req, timeout=None):
    _calls["n"] += 1
    if _calls["n"] < 3:
        raise OSError("transient")
    return _Resp(b"<html>ok</html>")

hunt.urllib.request.urlopen = _flaky
check("get_text retries a transient failure", hunt.get_text("https://example.invalid/"), "<html>ok</html>")
check("get_text retried three times", _calls["n"], 3)

_calls["n"] = 0

def _dead(req, timeout=None):
    _calls["n"] += 1
    raise OSError("down")

hunt.urllib.request.urlopen = _dead
check("get_text reports empty after every attempt fails", hunt.get_text("https://example.invalid/"), "")
check("get_text stops at the attempt cap", _calls["n"], 3)
hunt.urllib.request.urlopen = _real_urlopen

with _tf.TemporaryDirectory() as _d:
    _p = os.path.join(_d, "p.spec")
    open(_p, "w").write("Name: p\n%global commit abcdef1234567890\nVersion: 0.0.0\n")
    _label = hunt.pinned_label(_p, "0.0.0")
check("pinned label reports the pinned commit", _label, "abcdef1")
with _tf.TemporaryDirectory() as _d:
    _p = os.path.join(_d, "p.spec")
    open(_p, "w").write("Name: p\nVersion: 1.2.3\n")
    _label = hunt.pinned_label(_p, "1.2.3")
check("pinned label falls back to the version", _label, "1.2.3")

check("changelog NVR exact match",
      hunt.nvr_matches("* Sun Nov 15 2026 Ackerman-00 <no-reply> - 2.7.2-2", "2.7.2", "2"), True)
check("changelog NVR one release behind",
      hunt.nvr_matches("* Sun Nov 15 2026 Ackerman-00 <no-reply> - 2.7.2-1", "2.7.2", "2"), False)
check("changelog NVR epoch prefix",
      hunt.nvr_matches("* Sun Nov 15 2026 Ackerman-00 <no-reply> - 2:1.24.2b-2", "1.24.2b", "2", "2"), True)
check("changelog NVR epoch implied by version digits",
      hunt.nvr_matches("* Sun Nov 15 2026 Ackerman-00 <no-reply> - 2.7.2-1", "2.7.2", "2", "0"), False)

TAGGED_SPEC = "Name: p\nSource0: https://github.com/o/r/archive/refs/tags/v1.tar.gz\n"
GIT_SPEC = "Name: p\nSource0: %{url}/archive/%{commit}/p-%{shortcommit}.tar.gz\n"
check("updater: broken shebang flagged",
      len(hunt.updater_findings("#!/usr/bin/env bashset -u\necho nothing\n", TAGGED_SPEC)), 2)
check("updater: stub on a tag-tracked spec",
      hunt.updater_findings("#!/bin/bash\necho manual\n", TAGGED_SPEC)[0][:12].strip(),
      "update.sh is")
check("updater: stub on a commit-pinned spec is legal",
      hunt.updater_findings("#!/bin/bash\necho manual\n", GIT_SPEC), [])
check("updater: real updater is clean",
      hunt.updater_findings("#!/bin/bash\nset -u\nsed -i \"s/^Version:.*/Version: 2/\" p.spec\n"
                            "curl -sL -H \"Authorization: token $GITHUB_TOKEN\" "
                            "https://api.github.com/repos/o/r/releases/latest\n", TAGGED_SPEC), [])

check("gitea tag fallback: highest numeric tag wins",
      hunt.highest_stable_tag(["v0.13.45", "v0.13.47", "v0.13.9"]), "v0.13.47")
check("gitea tag fallback: ignores nightly and date tags",
      hunt.highest_stable_tag(["nightly", "2026-11-17", "v0.13.46"]), "v0.13.46")
check("gitea tag fallback: nothing stable is None",
      hunt.highest_stable_tag(["nightly", "latest"]), None)

check("fedora releases: numbers from a mirror listing",
      hunt.release_numbers('<a href="43/">x</a><a href="45/">y</a><a href="45/">z</a>'), [43, 45])
check("fedora releases: rawhide from the fedora-release rpm name",
      hunt.rawhide_release('fedora-release-46-0.1.noarch.rpm'), 46)
check("fedora releases: a package that only starts with fedora-release is not one",
      hunt.rawhide_release('fedora-release-notes-46.noarch.rpm'), None)

_scratch = tempfile.mkdtemp()
_spec = os.path.join(_scratch, "p.spec")
open(_spec, "w").close()
_vend = os.path.join(_scratch, "p-1.tar.gz")
with open(_vend, "wb") as _fh:
    _fh.write(b"vendored\n")
_want = hashlib.sha256(b"vendored\n").hexdigest()
with open(os.path.join(_scratch, "p-big.tar.gz"), "wb") as _fh:
    _fh.write(b"x" * (3 << 20))
check("local pin: vendored source hashes from the package dir",
      hunt.local_pin_digest("p-1.tar.gz", _spec), (_want, None))
check("local pin: absent source is reported, never silently clean",
      hunt.local_pin_digest("p-2.tar.gz", _spec)[1], "local source absent from the package dir")
check("local pin: a large vendored source is hashed, never skipped",
      hunt.local_pin_digest("p-big.tar.gz", _spec)[0], hashlib.sha256(b"x" * (3 << 20)).hexdigest())


def _fake_json(payload):
    def _g(url, timeout=45, attempts=3):
        return payload
    return _g


_real_get_json = hunt.get_json
hunt.get_json = _fake_json([{"status": "outdated", "version": "0.9.5"},
                            {"status": "newest", "version": "0.12.1"}])
check("repology: newest row wins, never the first", hunt.repology_newest("awww"), "0.12.1")
hunt.get_json = _fake_json({"error": "404"})
check("repology: a non-list answer is no answer", hunt.repology_newest("nope"), None)
hunt.get_json = _fake_json([])
check("repology: empty project file is no answer", hunt.repology_newest("nope"), None)
hunt.get_json = _fake_json({"crate": {"default_version": "0.1.2"}})
check("crates: default_version is the published version", hunt.crates_newest("rustypipe-botguard"), "0.1.2")
hunt.get_json = _fake_json({"errors": [{"detail": "Not Found"}]})
check("crates: an unknown crate is no answer", hunt.crates_newest("nope"), None)
hunt.get_json = _real_get_json

_floor_out = (
    "umbriel-git                      FLOOR    libdisplay-info              upstream=0.3.0      spec=0.2.0\n"
    "astal                            MISSING  gtk4                         upstream=-          spec=-\n"
    "portal                           EXCLUDED libwebp                      upstream=-          spec=- (consumer variable codecs never set)\n"
    "greeter                          FALLBACK epoxy                        upstream=-          spec=- (only if the primary dep is absent)\n"
    "scanned 17 packages with a build manifest; 2 finding(s)\n")
check("dep-floors: only MISSING/FLOOR rows are findings",
      hunt.dep_floor_findings(_floor_out),
      ("17", [("umbriel-git", "FLOOR libdisplay-info upstream=0.3.0 spec=0.2.0"),
              ("astal", "MISSING gtk4 upstream=- spec=-")]))
check("dep-floors: a scan that never ran reports no count and no finding",
      hunt.dep_floor_findings(""), ("0", []))


BOT = "41898282+opencode-agent[bot]" + "@" + "users.noreply.github.com"
BAD = "bot" + "@" + "github.com"
UNIT = "kmsconvt@tty1.service"
_grep = (
    "tools/x.md:3:author is %s\n" % BOT
    + "pkg/pkg.spec:9:changelog Nexus Bot <%s> - 1.0-1\n" % BAD
    + "pkg/pkg.spec:12:systemctl disable %s\n" % UNIT
    + "pkg/pkg.spec:14:unit %s owner %s\n" % (UNIT, BAD)
    + ".opencode-relay.md:7:old evidence quoted %s\n" % ("noreply" + "@" + "example.com"))
check("emails: only the bot identity and unit names pass",
      hunt.email_hits(_grep),
      (4, [("pkg/pkg.spec", "9:changelog Nexus Bot <%s> - 1.0-1" % BAD),
           ("pkg/pkg.spec", "14:unit %s owner %s" % (UNIT, BAD))]))
check("emails: clean input reports no finding", hunt.email_hits(""), (0, []))

OFFICIAL = ("Name:           wlroots\n"
            "Version:        0.20.2\n"
            "Release:        3%{?dist}\n"
            "BuildRequires:  pkgconfig(x11-xcb)\n")
check("official: Version is read so a same-version delta is visible",
      hunt.spec_text_field(OFFICIAL, "Version"), "0.20.2")
check("official: a missing field reports empty, never a stale value",
      hunt.spec_text_field(OFFICIAL, "Epoch"), "")
check("official: a macro Version comes back raw instead of silently expanded",
      hunt.spec_text_field("Version: %{basever}%{snap}\n", "Version"), "%{basever}%{snap}")
check("official: a Requires line is not mistaken for the Version field",
      hunt.spec_text_field(OFFICIAL, "Requires"), "")

STAMPED = "# Teardown Sweep Report\n\nSweep date: **2026-11-25** | commit: `abc1234` | packages: **74**.\n"
check("report: dated stamp is read with its package count",
      hunt.report_stamp(STAMPED), ("2026-11-25", 74))
check("report: a report without a stamp reads as absent, never as today",
      hunt.report_stamp("# Teardown Sweep Report\n\nSweep of **74** packages.\n"), (None, None))
check("report: a fresh, complete stamp has no findings",
      hunt.report_findings(STAMPED, "2026-11-25", 74), [])
check("report: an aged receipt is a finding",
      hunt.report_findings(STAMPED, "2026-12-05", 74),
      [("teardown-report.md", "sweep stamp 2026-11-25 is 10 days old (limit 7)")])
check("report: a receipt that skipped a new package is a finding",
      hunt.report_findings(STAMPED, "2026-11-25", 75),
      [("teardown-report.md", "sweep covered 74 packages, inventory is 75")])
check("report: an undated receipt is called out instead of passing",
      hunt.report_findings("# Teardown Sweep Report\n", "2026-11-25", 74),
      [("teardown-report.md", "no dated sweep stamp, the receipt cannot be aged")])


class Clock:
    def __init__(self):
        self.now = 1000.0
        self.slept = []

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


clock = Clock()
real_time = hunt.time
hunt.time = clock
hunt._HOST_NEXT.clear()
hunt.throttle("https://codeberg.org/LGFae/awww")
hunt.throttle("https://codeberg.org/ThetaDev/rustypipe-botguard")
check("throttle: a second call to the same host waits the gap", round(clock.slept[-1], 2), 1.0)
hunt.throttle("https://api.github.com/repos/x/y")
check("throttle: another host is not delayed by the first", len(clock.slept), 1)
clock.slept.clear()
hunt._HOST_NEXT.clear()
hunt.throttle("https://codeberg.org/LGFae/awww", gap=3)
hunt.throttle("https://codeberg.org/LGFae/awww")
check("throttle: the gap is per call, not fixed", round(clock.slept[-1], 2), 3.0)
hunt.time = real_time
hunt._HOST_NEXT.clear()


def test_probe_payload_paths():
    smoke = ("test -x /opt/App/App && test ! -e /opt/App/resources/app-update.yml "
             "&& grep -q x /opt/App/resources/install-stamp.json")
    check("probe_payload_paths skips negated paths",
          hunt.probe_payload_paths(smoke),
          ["/opt/App/App", "/opt/App/resources/install-stamp.json"])
    check("probe_payload_paths keeps plain paths",
          hunt.probe_payload_paths("test -e /opt/A/x; test -f /opt/A/y"),
          ["/opt/A/x", "/opt/A/y"])


def http_error(headers=None):
    return hunt.urllib.error.HTTPError("u", 429, "slow", headers or {}, None)


check("retry: Retry-After seconds are honoured",
      hunt.retry_after(http_error({"Retry-After": "30"}), 0), 30)
check("retry: an oversized Retry-After is capped",
      hunt.retry_after(http_error({"Retry-After": "9999"}), 0), 120)
check("retry: a missing Retry-After backs off per attempt",
      hunt.retry_after(http_error(), 1), 30)
check("retry: a garbage Retry-After still backs off",
      hunt.retry_after(http_error({"Retry-After": "soon"}), 0), 15)

POOL = ["a", "b", "c", "d"]
check("rotate: starts at the pointer", hunt.rotate(POOL, "c", 2), ["c", "d"])
check("rotate: wraps at the end", hunt.rotate(POOL, "d", 2), ["d", "a"])
check("rotate: an unknown pointer starts at the top", hunt.rotate(POOL, "zz", 1), ["a"])
check("rotate: a missing pointer starts at the top", hunt.rotate(POOL, None, 2), ["a", "b"])
check("rotate: width is capped by the pool", hunt.rotate(POOL, "a", 9), POOL)
check("rotate: empty pool", hunt.rotate([], "a", 3), [])

TAG_PREFIXES = [
    ("Source0: https://github.com/CodebuffAI/codebuff-community/releases/download/freebuff-v%{version}/freebuff-linux-x64.tar.gz\n",
     "freebuff-v"),
    ("Source0: https://github.com/o/r/releases/download/v%{version}/x.tar.gz\n", "v"),
    ("Source0: https://github.com/o/r/releases/download/freebuff-desktop-v0.0.208/x.deb\n", ""),
    ("Source0: https://example.org/x%{version}.tar.gz\n", ""),
]
for text, want in TAG_PREFIXES:
    check("source_tag_prefix: %r" % text[:50], hunt.source_tag_prefix(text), want)

FAMILY = ["freebuff-v0.2.36", "freebuff-v0.2.38", "freebuff-v0.2.40-beta1", "freebuff-desktop-v9.9.9"]
check("tag family ignores another product's tags and pre-releases",
      hunt.highest_stable_tag([n.split("freebuff-v", 1)[1] for n in FAMILY
                               if n.startswith("freebuff-v") and "beta" not in n]),
      "0.2.38")

TAG_TRACK = os.path.join(tempfile.mkdtemp(), "pkg")
os.makedirs(TAG_TRACK)
with open(os.path.join(TAG_TRACK, "update.sh"), "w", encoding="utf-8") as fh:
    fh.write("LATEST_TAG=$(git ls-remote --tags https://github.com/o/r.git 2>/dev/null | awk '{print $2}' | grep -E '^v0\\.[0-9]+\\.[0-9]+$' | sort -V | tail -1)\n")
check("updater_tag_pattern finds the stable-tag regex",
      hunt.updater_tag_pattern(TAG_TRACK), ("re", "^v0\\.[0-9]+\\.[0-9]+$"))
TAG_API_FALLBACK = os.path.join(tempfile.mkdtemp(), "pkg")
os.makedirs(TAG_API_FALLBACK)
with open(os.path.join(TAG_API_FALLBACK, "update.sh"), "w", encoding="utf-8") as fh:
    fh.write("LATEST_TAG=$(gh api reps/o/r/releases/latest --jq .tag_name || true)\n"
             "LATEST_TAG=$(git ls-remote --tags https://github.com/o/r.git | "
             "grep -E '^v[0-9]+\\.[0-9]+\\.[0-9]+$' | sort -V | tail -1)\n")
check("updater_tag_pattern reads the fallback tag assignment",
      hunt.updater_tag_pattern(TAG_API_FALLBACK), ("re", "^v[0-9]+\\.[0-9]+\\.[0-9]+$"))
TAG_API_ONLY = os.path.join(tempfile.mkdtemp(), "pkg")
os.makedirs(TAG_API_ONLY)
with open(os.path.join(TAG_API_ONLY, "update.sh"), "w", encoding="utf-8") as fh:
    fh.write("LATEST_TAG=$(gh api reps/o/r/releases/latest --jq .tag_name || true)\n")
check("updater_tag_pattern rejects an API-only updater without tag listing",
      hunt.updater_tag_pattern(TAG_API_ONLY), None)
TAG_EXCL = os.path.join(tempfile.mkdtemp(), "pkg")
os.makedirs(TAG_EXCL)
with open(os.path.join(TAG_EXCL, "update.sh"), "w", encoding="utf-8") as fh:
    fh.write("LATEST_TAG=$(git ls-remote --tags https://github.com/o/r.git | "
             "grep -E '^v[0-9]+\\.[0-9]+\\.[0-9]+$' | "
             "grep -vE '^v20[0-9]{2}\\.' | sort -V | tail -1)\\n")
check("updater_tag_pattern folds grep -vE into the stable-tag pattern",
      hunt.updater_tag_pattern(TAG_EXCL),
      ("re", "(?!(?:^v20[0-9]{2}\\.))^v[0-9]+\\.[0-9]+\\.[0-9]+$"))
check("folded exclusion rejects date tags",
      hunt.tag_matches(hunt.updater_tag_pattern(TAG_EXCL), "v2026.9.24"), False)
check("folded exclusion accepts semver tags",
      hunt.tag_matches(hunt.updater_tag_pattern(TAG_EXCL), "v1.1.1"), True)
check("tag_matches accepts the stable tag",
      hunt.tag_matches(("re", "^v0\\.[0-9]+\\.[0-9]+$"), "v0.23.6"), True)
check("tag_matches rejects a prerelease",
      hunt.tag_matches(("re", "^v0\\.[0-9]+\\.[0-9]+$"), "v0.24.0-rc1"), False)
TAGS = {"v0.23.5": "a" * 40, "v0.23.6": "b" * 40, "v0.24.0-rc1": "c" * 40, "nightly": "d" * 40}
check("newest_tag picks the highest stable tag",
      hunt.newest_tag(TAGS, ("re", "^v0\\.[0-9]+\\.[0-9]+$")), ("v0.23.6", "b" * 40))
check("newest_tag honors a glob pattern",
      hunt.newest_tag(TAGS, ("glob", "v0.23.6")), ("v0.23.6", "b" * 40))
check("newest_tag returns None when nothing matches",
      hunt.newest_tag(TAGS, ("glob", "v9.*")), None)

RELAYS = [
    ("teardown-slice: a b | next-start: c\nenclosing\n", "c"),
    ("docker-teardown: a x | 2026-12-01\nteardown-slice: a b | next-start: 0.2\n", "0.2"),
    ("teardown-slice: a b |\n", None),
    ("no ledger here\n", None),
]
for text, want in RELAYS:
    check("relay_next_start: %r" % text[:40], hunt.relay_next_start(text), want)

LEDGERS = [
    ("run_id: 1\n| package | chroot | COPR build | installed NVR | verdict |\n"
     "| pkg | 44 | 11000011 | pkg-1-1.fc44 | PASS |\n", {"pkg": 11000011}),
    ("run_id: 1\n| package | COPR build | chroot | installed NVR | verdict |\n"
     "| pkg | 11000012 | 44 | pkg-1-1.fc44 | PASS |\n", {"pkg": 11000012}),
    ("run_id: 1\n| package | chroot | COPR build | installed NVR | verdict |\n"
     "| pkg | 44 | 11000011 | pkg-1-1.fc44 | PASS |\n"
     "| pkg | 45 | 11000012 | pkg-1-1.fc45 | PASS |\n", {"pkg": 11000012}),
    ("run_id: 1\n| package | chroot | COPR build | installed NVR | verdict |\n"
     "| old | 44 | 11000099 | old-1-1.fc44 | PASS |\nrun_id: 2\n"
     "| package | chroot | COPR build | installed NVR | verdict |\n"
     "| new | 44 | 11000005 | new-1-1.fc44 | PASS |\n", {"old": 11000099, "new": 11000005}),
    ("run_id: 1\n| package | chroot | COPR build | installed NVR | verdict |\n"
     "| pkg | 44 | - | pkg-1-1.fc44 | PASS |\n", {}),
    ("run_id: 1\n| package | chroot | COPR build | installed NVR | verdict |\n"
     "| pkg | 44 | 11000011 | pkg-1-1.fc44 | PASS |\n"
     "| package | upstream deps found | in spec | missing | extra | unproven | status |\n"
     "| pkg | x | 13 BuildRequires | none | none | unproven: 0 | deps-verified |\n",
     {"pkg": 11000011}),
    ("run_id: 1\n## version accuracy table\n"
     "| package | packaged version | upstream latest | status |\n"
     "| noctalia-greeter | 1.7.3^git6121839 | 6121839 | up-to-date |\n", {}),
]
for text, want in LEDGERS:
    check("newest_ledger_build: %r" % text[:40], hunt.newest_ledger_build(text), want)

FILEREF = ("%global tag         v0.6.10\n"
           "Name: protonplus\n"
           "Version:        %{fileref}\n"
           "Release:        1%{?dist}\n")
check("pinned_version_text falls back to the tag macro when Version is an external macro",
      hunt.pinned_version_text(FILEREF), "0.6.10")
FILEREF_OLD = FILEREF.replace("v0.6.10", "v0.6.9")
check("pinned_version_text exposes a behind fileref package",
      hunt.vge(hunt.pinned_version_text(FILEREF_OLD), "0.6.10"), False)
LOCALMACRO = ("%global ghostty_version 1.4.0\n"
              "Name: ghostty\n"
              "Version:        %{ghostty_version}\n")
check("pinned_version_text expands a local version macro",
      hunt.pinned_version_text(LOCALMACRO), "1.4.0")
GITPIN = ("%global base_version 0.1.54\n"
          "%global shortcommit abcdef1\n"
          "Version:        %{base_version}+git20261204.%{shortcommit}\n")
check("pinned_version_text strips a git suffix to the base version",
      hunt.pinned_version_text(GITPIN), "0.1.54")

PIN_SPEC = ("Source0:        https://example.invalid/x-%{version}.tar.gz\n"
            "# sha256: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n")
PIN_SPEC2 = ("Source0:        https://example.invalid/x-1.tar.gz\n"
             "# sha256: aaaaaaaa\n"
             "Source1:        https://example.invalid/y-1.tar.gz\n"
             "# sha256: aaaaaaaa\n")
NEW = "b" * 64
check("pin_rewrite replaces the single stale pin",
      hunt.pin_rewrite(PIN_SPEC, "a" * 64, NEW),
      PIN_SPEC.replace("a" * 64, NEW))
check("pin_rewrite refuses a hash that two sources share",
      hunt.pin_rewrite(PIN_SPEC2, "a" * 8, NEW), None)
check("pin_rewrite is a no-op when the stale value is absent",
      hunt.pin_rewrite(PIN_SPEC, NEW, "c" * 64), None)

SHADOW_SPEC = ("Source0:        https://example.invalid/a/archive/abc.tar.gz\n"
               "Source1:        https://example.invalid/a/archive/def.tar.gz#/vendor-def.tar.gz\n")
SHADOW = hunt.remote_source_basenames(SHADOW_SPEC)
check("remote_source_basenames reads the plain basename",
      sorted(SHADOW), ["abc.tar.gz", "vendor-def.tar.gz"])
check("a tracked tarball that a remote Source fetches is flagged",
      len(hunt.repo_artifact_findings(["pkg/abc.tar.gz"], {"pkg": SHADOW})), 1)
check("the #/name form catches the renamed local copy",
      len(hunt.repo_artifact_findings(["pkg/vendor-def.tar.gz"], {"pkg": SHADOW})), 1)
check("a vendored local Source is not flagged",
      len(hunt.repo_artifact_findings(["pkg/vendor-local.tar.gz"], {"pkg": SHADOW})), 0)
check("a non-artifact file is never flagged",
      len(hunt.repo_artifact_findings(["pkg/abc.tar.gz.sha256"], {"pkg": SHADOW})), 0)

README_ROW = "| `hatter-icon-theme` | Hatter icon theme (multi-color variants, V4.3) | Stable |\n"
check("README row version lags spec",
      hunt.readme_version_findings(README_ROW, {"hatter-icon-theme": "4.4"}),
      [("README.md", "row hatter-icon-theme names V4.3 but spec Version is 4.4")])
check("README row version matches spec",
      hunt.readme_version_findings(README_ROW.replace("V4.3", "V4.4"),
                                   {"hatter-icon-theme": "4.4"}), [])
check("README row with a macro version is skipped",
      hunt.readme_version_findings(README_ROW, {"hatter-icon-theme": "%{ver}"}), [])

test_probe_payload_paths()

if FAILS:
    for f in FAILS:
        print("FAIL " + f)
    sys.exit(1)
print("PASS: hunt helpers (%d readme cases)" % len(READMES))
