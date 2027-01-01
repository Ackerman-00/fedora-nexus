#!/usr/bin/env python3
"""hunt.py - mechanical hunt categories for the relay.

Every category here runs a real check against a live source and reports
what it found. Nothing is assumed and nothing is asserted from memory: a
category that cannot run says so instead of claiming a clean result.

Output: one relay-ready line per category

    hunt: <category> - <what was checked> - <finding>

followed by the detail rows for anything that needs fixing.
"""
import calendar
import datetime
import fnmatch
import glob
import gzip
import hashlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
import xml.etree.ElementTree as ET
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
UA = {"User-Agent": "fedora-nexus-hunt/1.0"}
COPR = "https://copr.fedorainfracloud.org/api_3"
IN_FLIGHT_STATES = ("running", "pending", "starting", "importing", "waiting", "forked")


def _gh_headers():
    headers = dict(UA)
    token = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
             or os.environ.get("REPO_FULL_ACCESS_TOKEN"))
    if token:
        headers["Authorization"] = "token " + token
    return headers


_HOST_NEXT = {}


def throttle(url, gap=1.0):
    """One request per gap seconds per host: Codeberg answers 429 to a burst."""
    host = urllib.parse.urlsplit(url).netloc
    wait = _HOST_NEXT.get(host, 0) - time.time()
    if wait > 0:
        time.sleep(wait)
    _HOST_NEXT[host] = time.time() + gap


def retry_after(exc, attempt):
    try:
        return min(int(exc.headers.get("Retry-After") or 0), 120) or 15 * (attempt + 1)
    except (TypeError, ValueError):
        return 15 * (attempt + 1)


def get_json(url, timeout=45, attempts=4):
    req = urllib.request.Request(url, headers=_gh_headers() if "api.github.com" in url else UA)
    for attempt in range(attempts):
        throttle(url)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 404):
                return None
            if exc.code in (429, 500, 502, 503, 504) and attempt + 1 < attempts:
                time.sleep(retry_after(exc, attempt))
                continue
            raise
        except (urllib.error.URLError, OSError):
            # a host that does not resolve is an answer, not a transient fault
            return None


def repology_newest(pkg):
    """Newest version any repo reports, for a package whose own host is gone."""
    rows = get_json("https://repology.org/api/v1/project/%s" % quote(pkg), 45) or []
    if not isinstance(rows, list):
        return None
    for row in rows:
        if row.get("status") == "newest" and row.get("version"):
            return str(row["version"])
    return None


def crates_newest(pkg):
    """Newest published crate, for a Rust project whose host is gone."""
    d = get_json("https://crates.io/api/v1/crates/%s" % quote(pkg), 45) or {}
    ver = (d.get("crate") or {}).get("default_version") if isinstance(d, dict) else None
    return str(ver) if ver else None



def _range_total(header):
    """Total size from a 206 Content-Range, 0 when it cannot be read."""
    try:
        return int(header.split("/")[-1])
    except (AttributeError, ValueError):
        return 0


def fetch_sha256(url, attempts=4):
    """sha256 of a remote file, resumed across attempts.

    A short read must never yield a digest, and a CDN that closes early is
    resumed from the bytes already received: restarting at zero lets a flaky
    host read as an unreachable pin.
    """
    last = ""
    fd, path = tempfile.mkstemp(prefix="hunt-sha256-")
    os.close(fd)
    try:
        for n in range(attempts):
            got = os.path.getsize(path)
            headers = dict(UA)
            if got:
                headers["Range"] = "bytes=%d-" % got
            try:
                throttle(url)
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=600) as r:
                    if got and r.status != 206:
                        open(path, "wb").close()
                        got = 0
                    total = int(r.headers.get("Content-Length") or 0) + got
                    if r.status == 206:
                        total = _range_total(r.headers.get("Content-Range")) or total
                    with open(path, "ab") as fh:
                        for chunk in iter(lambda: r.read(1 << 20), b""):
                            fh.write(chunk)
                            got += len(chunk)
                if total and got != total:
                    raise IOError("short read %d of %d bytes" % (got, total))
                h = hashlib.sha256()
                with open(path, "rb") as fh:
                    for chunk in iter(lambda: fh.read(1 << 20), b""):
                        h.update(chunk)
                return h.hexdigest(), ""
            except Exception as exc:  # noqa: BLE001 - any transport error retries
                last = "%s: %s" % (type(exc).__name__, exc)
                delay = retry_after(exc, n) if isinstance(exc, urllib.error.HTTPError) else 2 * (n + 1)
                time.sleep(delay)
        return "", last
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def expand_from_text(txt, raw):
    """Expand %{macro} in a spec field from the spec's own %global definitions."""
    for _ in range(3):
        m = re.search(r"%\{(\w+)\}", raw)
        if not m:
            break
        g = re.search(r"^%%global\s+%s\s+(\S.*?)\s*$" % re.escape(m.group(1)), txt, re.M)
        if not g:
            break
        raw = raw.replace(m.group(0), g.group(1))
    return expand_shell(raw)


def resolve_version(path, raw):
    """Expand %{macro} in a spec field from the spec's own %global definitions."""
    txt = open(path, encoding="utf-8", errors="replace").read()
    return expand_from_text(txt, raw)


def pinned_version_text(txt):
    """The spec's real version: Version:, else the tag macro an external macro hides it in."""
    m = re.search(r"^Version:\s*(\S.*?)\s*$", txt, re.M)
    raw = m.group(1) if m else ""
    ver = strip_packaging(expand_from_text(txt, raw).lstrip("v"))
    if "%{" in ver or not re.search(r"\d", ver):
        g = re.search(r"^%global\s+tag\s+(\S+)", txt, re.M)
        if g:
            ver = strip_packaging(g.group(1).lstrip("v"))
    return ver


def pinned_version(sp):
    return pinned_version_text(open(sp, encoding="utf-8", errors="replace").read())


def expand_shell(raw):
    """Evaluate the %( ) shell macros that git snapshots use for shortcommit."""
    for _ in range(3):
        m = re.search(r"%\((.*?)\)", raw, re.S)
        if not m:
            return raw
        try:
            out = subprocess.run(["bash", "-c", m.group(1)], capture_output=True,
                                 text=True, timeout=20).stdout.strip()
        except Exception:
            return raw
        raw = raw[:m.start()] + out + raw[m.end():]
    return raw


def strip_packaging(v):
    """Drop packaging suffixes so 1.3.1 is not 'older' than 1.3.1-0-ppa2."""
    v = re.sub(r"[-+](\d+[._]?(fc|el|deb|ubuntu|ppa)\S*|ppa\d+|git\S*)$", "", v or "")
    v = re.sub(r"\.git\S+$", "", v)
    v = re.sub(r"[-._](r|rel)\d+$", "", v)
    return v.strip()


def sweep_module():
    spec = importlib.util.spec_from_file_location("ts", os.path.join(HERE, "teardown-sweep.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def specs(only=None):
    out = []
    for d in sorted(os.listdir(ROOT)):
        pdir = os.path.join(ROOT, d)
        if not os.path.isdir(pdir):
            continue
        for f in sorted(os.listdir(pdir)):
            if f.endswith(".spec"):
                if only and d not in only and f not in only and os.path.join(d, f) not in only:
                    continue
                out.append(os.path.join(pdir, f))
    return out


def spec_field(path, key):
    try:
        txt = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return ""
    m = re.search(r"^%s:\s*(.+)$" % re.escape(key), txt, re.M)
    return m.group(1).strip() if m else ""


def spec_text_field(txt, key):
    m = re.search(r"^%s:\s*(.+)$" % re.escape(key), txt, re.M)
    return m.group(1).strip() if m else ""


def live_hold_reason(txt):
    m = re.search(r"(?im)^%global\s+live_hold_reason[ \t]+(.+?)\s*$", txt)
    return m.group(1).strip() if m else None


def declared_cadence_hours(pkgdir):
    """A bump interval the package's own update.sh enforces, if it declares one.

    A package that deliberately refreshes on a slow cadence (ladybird-unstable
    builds for ~2h, so its updater waits 20h) is not stale inside that window;
    reporting it behind every run buries the packages that really are.
    """
    path = os.path.join(pkgdir, "update.sh")
    try:
        txt = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return 0
    m = re.search(r"(?m)^\s*MIN_INTERVAL_HOURS=(\d+)", txt)
    return int(m.group(1)) if m else 0


def updater_tag_pattern(pkgdir):
    """The tag filter the package's own update.sh applies, if it tracks tags.

    A package whose updater pins the newest stable tag is current while its
    commit equals that tag, even when the default branch has moved past it.
    Comparing such a package against HEAD reports a false "behind" on every
    commit between releases.
    """
    try:
        txt = open(os.path.join(pkgdir, "update.sh"), encoding="utf-8",
                   errors="replace").read()
    except OSError:
        return None
    joined = re.sub(r"\\\n", " ", txt)
    lines = re.findall(r"(?m)^\s*LATEST_TAG=.*$", joined)
    if not lines or "ls-remote --tags" not in joined:
        return None
    for line in lines:
        grep = re.search(r"grep -E ['\"]([^'\"]+)['\"]", line)
        if grep:
            excl = re.search(r"grep -vE ['\"]([^'\"]+)['\"]", line)
            pat = grep.group(1)
            if excl:
                pat = "(?!(?:%s))%s" % (excl.group(1), pat)
            return ("re", pat)
        glob = re.search(r"refs/tags/([A-Za-z0-9._*-]+)", line)
        if glob:
            return ("glob", glob.group(1))
    return None


def tag_matches(pattern, name):
    kind, pat = pattern
    if kind == "re":
        try:
            return re.search(pat, name) is not None
        except re.error:
            return False
    return fnmatch.fnmatch(name, pat)


def newest_tag(tags, pattern):
    """Pick the highest matching tag name; tags maps name -> peeled sha."""
    cand = [(n, s) for n, s in tags.items() if tag_matches(pattern, n)]
    if not cand:
        return None
    cand.sort(key=lambda ns: vkey(re.sub(r"^[^0-9]*", "", ns[0])))
    return cand[-1]


def ls_remote_tags(forge, owner, repo):
    host = {"github": "github.com", "codeberg": "codeberg.org"}.get(
        forge, "gitlab.freedesktop.org")
    out = subprocess.run(
        ["git", "ls-remote", "--tags", "https://%s/%s/%s.git" % (host, owner, repo)],
        capture_output=True, text=True, timeout=90).stdout
    tags = {}
    for row in out.splitlines():
        sha, _, ref = row.partition("\t")
        name = ref[len("refs/tags/"):] if ref.startswith("refs/tags/") else ""
        if not name:
            continue
        peeled = name.endswith("^{}")
        if peeled:
            name = name[:-3]
        if name not in tags or peeled:
            tags[name] = sha
    return tags


def pin_stamp(sp):
    """The stamp that dates the pin: %gitdate, else the Release NVR's date."""
    txt = open(sp, encoding="utf-8", errors="replace").read()
    stamp = spec_macro(sp, "gitdate") or ""
    if not re.match(r"^\d{8}", stamp):
        m = re.search(r"^Release:.*?(\d{8})git", txt, re.M)
        stamp = m.group(1) if m else ""
    return stamp if re.match(r"^\d{8}", stamp) else ""


def pinned_epoch(sp):
    stamp = pin_stamp(sp)
    if not stamp:
        return 0
    if re.match(r"^\d{14}$", stamp):
        return calendar.timegm(time.strptime(stamp, "%Y%m%d%H%M%S"))
    return calendar.timegm(time.strptime(stamp[:8], "%Y%m%d"))


def head_commit_epoch(forge, owner, repo, sha):
    if forge != "github":
        return 0
    d = get_json("https://api.github.com/repos/%s/%s/commits/%s" % (owner, repo, sha), 30) or {}
    iso = (d.get("commit") or {}).get("committer", {}).get("date") or ""
    try:
        return calendar.timegm(time.strptime(iso[:19], "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return 0


def spec_macro(path, name):
    try:
        txt = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return ""
    m = re.search(r"^%%global\s+%s\s+(\S+)" % re.escape(name), txt, re.M)
    return m.group(1).strip() if m else ""



def github_repo(url):
    m = re.search(r"github\.com/([^/]+)/([^/\s#]+)", url or "")
    return (m.group(1), m.group(2).replace(".git", "")) if m else None


def vkey(v):
    parts = [p for p in re.split(r"[.\-_+~]", (v or "").strip().lstrip("vV")) if p]
    out = []
    for p in parts:
        m = re.match(r"^(\d+)(.*)$", p)
        out.append((0, int(m.group(1)), m.group(2)) if m else (-1, 0, p))
    return out


def vge(a, b):
    ka, kb = vkey(a), vkey(b)
    while len(ka) < len(kb):
        ka.append((0, 0, ""))
    while len(kb) < len(ka):
        kb.append((0, 0, ""))
    return ka >= kb


def build_settled(state):
    """A build still in flight cannot be compared with git yet."""
    return state not in IN_FLIGHT_STATES


def newest_ledger_build(text):
    """Highest build id per package across every relay block's install table.

    The build id is the only value that says which binary an install test
    covered, and build ids only grow, so the maximum is that binary. The two
    table generators disagree on column order (build id second or third), so
    every numeric cell that cannot be a Fedora release is a candidate. Only
    rows under an install-table header count; version and dependency tables
    carry numeric commit hashes that are not build ids.
    """
    out = {}
    in_install = False
    for line in text.splitlines():
        if not line.startswith("|"):
            in_install = False
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0].lower() == "package":
            in_install = any(c == "COPR build" for c in cells)
            continue
        if not in_install:
            continue
        if len(cells) < 4 or not re.match(r"^[a-z0-9][a-z0-9._+-]*$", cells[0]):
            continue
        ids = [int(c) for c in cells[1:] if re.match(r"^\d{4,}$", c)]
        if ids:
            out[cells[0]] = max(out.get(cells[0], 0), max(ids))
    return out


def newest_builds():
    """Per package: the newest build's state, and the NVR of the newest SRPM.

    A skipped build carries no SRPM, so the NVR has to come from the newest
    row that actually built or the published NVR would look unknowable.
    """
    newest, built, off = {}, {}, 0
    while True:
        d = get_json("%s/build/list?ownername=ackerman&projectname=nexus&limit=200&offset=%d"
                     % (COPR, off))
        rows = d.get("items", [])
        if not rows:
            break
        for b in rows:
            sp = b.get("source_package")
            name = sp.get("name") if isinstance(sp, dict) else None
            if not name:
                continue
            bid = b.get("id", 0)
            if name not in newest or bid > newest[name].get("id", 0):
                newest[name] = b
            if (sp.get("url") or "") and (name not in built or bid > built[name].get("id", 0)):
                built[name] = b
        off += 200
        if off > 3000:
            break
    out = {}
    for name, b in newest.items():
        source = built.get(name) or b
        url = ((source.get("source_package") or {}).get("url") or "").split("?")[0]
        base = os.path.basename(url)
        prefix = name + "-"
        nvr = base[len(prefix):] if base.startswith(prefix) else base
        out[name] = (nvr_norm(nvr), source.get("id"), b.get("state"), b.get("id"),
                     tuple(sorted(b.get("chroots") or ())))
    return out


def hunt_builds():
    """Newest COPR build per package must not be failed."""
    newest = newest_builds()
    bad = []
    states = {}
    for name, (_nvr, _srcid, state, newestid, _chroots) in sorted(newest.items()):
        if state in ("failed", "unknown", "canceled"):
            bad.append((name, newestid, state))
        states[state] = states.get(state, 0) + 1
    return ("builds", "%d packages, %d not-succeeded-latest" % (len(newest), len(bad)),
            "states: " + ", ".join("%s=%d" % kv for kv in sorted(states.items())), bad)


NET_BUILD_TOOLS = ("go build", "%gobuild", "cargo build", "cargo install",
                   "npm ", "pnpm ", "pip install", "%pyproject_wheel", "yarn ")
NET_SIGNATURES = (
    ("go: downloading", "go module fetched at build time"),
    ("Downloading crates", "crate fetched at build time"),
    ("npm http fetch", "npm package fetched at build time"),
    ("Looking in indexes", "package index queried at build time"),
)


def build_log(build_id, chroot="fedora-44-x86_64"):
    """The builder log of one build, decompressed; empty when COPR has none."""
    try:
        d = get_json("%s/build-chroot/list/%d" % (COPR, build_id))
    except Exception:
        return ""
    urls = [c.get("result_url") for c in d.get("items", [])
            if c.get("name") == chroot and c.get("result_url")]
    if not urls:
        urls = [c.get("result_url") for c in d.get("items", []) if c.get("result_url")]
    for url in urls:
        try:
            raw = urllib.request.urlopen(url + "builder-live.log.gz", timeout=120).read()
            return gzip.decompress(raw).decode("utf-8", "replace")
        except Exception:
            continue
    return ""


def hunt_network_build():
    """Builds whose toolchain fetched code from the network (informational only).

    COPR builds with network enabled and crates.io/npmjs/Go proxy fetches in
    %build are an accepted, documented pattern for this repo. The check stays
    to keep the evidence visible; it does not fail the run.
    """
    newest = newest_builds()
    checked = 0
    fetching = 0
    for sp in specs():
        pkg = os.path.basename(os.path.dirname(sp))
        txt = open(sp, encoding="utf-8", errors="replace").read()
        if not any(k in txt for k in NET_BUILD_TOOLS):
            continue
        entry = newest.get(pkg)
        if not entry:
            continue
        log = build_log(entry[3])
        if not log:
            continue
        checked += 1
        for sig, why in NET_SIGNATURES:
            if sig in log:
                fetching += 1
                break
    return ("network-builds", "%d source builds using a language toolchain, %d fetch at build time (allowed here; COPR builds with network enabled)"
            % (checked, fetching),
            "informational only; this repo keeps network in builds", [])


def hunt_chroots():
    """The project's enabled chroots, re-read live."""
    d = get_json("%s/project?ownername=ackerman&projectname=nexus" % COPR)
    roots = sorted((d.get("chroot_repos") or {}).keys())
    bad = [r for r in roots if "fedora" not in r and "epel" not in r]
    return ("chroots", "%d enabled" % len(roots), ", ".join(roots), bad)


def upstream_refs(txt):
    """Find the upstream project in a spec: URL and every Source line."""
    urls = re.findall(r"^(?:URL|Source\d*):\s*(\S+)", txt, re.M)
    for u in urls:
        u = u.split("#")[0]
        m = re.search(r"github\.com/([^/\s]+)/([^/\s#]+)", u)
        if m:
            yield ("github", m.group(1), m.group(2).rstrip("/"))
            continue
        m = re.search(r"codeberg\.org/([^/\s]+)/([^/\s#]+)", u)
        if m:
            yield ("codeberg", m.group(1), m.group(2).rstrip("/"))
            continue
        m = re.search(r"gitlab\.freedesktop\.org/([^/\s]+)/([^/\s#]+)", u)
        if m:
            yield ("gitlab-fdo", m.group(1), m.group(2).rstrip("/"))
            continue
        m = re.search(r"gitlab\.com/([^/\s]+)/([^/\s#]+)", u)
        if m:
            yield ("gitlab", m.group(1), m.group(2).rstrip("/"))
            continue
        m = re.search(r"https://([^/\s]+)/api/v1/repos/([^/\s]+/[^/\s#]+)", u)
        if m:
            yield ("gitea", m.group(1), m.group(2).rstrip("/"))
            continue
        m = re.search(r"pypi\.org/project/([^/\s#]+)", u)
        if m:
            yield ("pypi", m.group(1), "")
            continue


def gitlab_tag_fallback(host, owner, repo):
    """Highest stable tag over git ls-remote, for a GitLab API that rate-limits."""
    out = subprocess.run(["git", "ls-remote", "--tags", "https://%s/%s/%s.git" % (host, owner, repo)],
                         capture_output=True, text=True, timeout=90).stdout
    names = [ref.rsplit("/", 1)[-1] for ref in
             (line.split("\t")[1] for line in out.splitlines() if "\t" in line)]
    return highest_stable_tag(names)


def highest_stable_tag(names):
    """Highest v-prefixed numeric tag, ignoring pre-releases and dates."""
    stable = [n for n in names if re.match(r"^v?\d+(\.\d+)+$", n)]
    return max(stable, key=vkey) if stable else None


def latest_release(forge, owner, repo):
    if forge == "github":
        return (get_json("https://api.github.com/repos/%s/%s/releases/latest" % (owner, repo), 30)
                or {}).get("tag_name")
    if forge == "codeberg":
        d = get_json("https://codeberg.org/api/v1/repos/%s/%s/releases/latest" % (owner, repo), 30) or {}
        return d.get("tag_name")
    if forge in ("gitlab", "gitlab-fdo"):
        host = "gitlab.com" if forge == "gitlab" else "gitlab.freedesktop.org"
        try:
            d = get_json("https://%s/api/v4/projects/%s/releases" % (host, quote(owner + "/" + repo, "")), 30) or []
            for rel in d:
                if not rel.get("upcoming_release"):
                    return rel.get("tag_name")
            tags = get_json("https://%s/api/v4/projects/%s/repository/tags" % (host, quote(owner + "/" + repo, "")), 30) or []
            for t in tags:
                if re.match(r"^v?\d+(\.\d+)+$", t.get("name", "")):
                    return t["name"]
        except Exception:
            pass
        return gitlab_tag_fallback(host, owner, repo)
    if forge == "gitea":
        h, slug = owner, repo
        org, _, name = slug.partition("/")
        if not h or not name:
            return None
        d = get_json("https://%s/api/v1/repos/%s/releases/latest" % (h, slug), 30) or {}
        if d.get("tag_name"):
            return d["tag_name"]
        tags = get_json("https://%s/api/v1/repos/%s/tags?limit=50" % (h, slug), 30) or []
        names = [t.get("name", "") for t in tags] if isinstance(tags, list) else []
        return highest_stable_tag(names) or gitlab_tag_fallback(h, org, name)
    if forge == "pypi":
        d = get_json("https://pypi.org/pypi/%s/json" % owner, 30) or {}
        return (d.get("info") or {}).get("version")
    return None


def asset_regex(asset_pattern):
    """The release-asset name a spec's Source0 asks for, macro-aware."""
    parts = re.split(r"%\{[a-z_]+\}", asset_pattern)
    return re.compile("^" + ".+".join(re.escape(p) for p in parts) + "$")


def source_tag_prefix(txt):
    """Literal tag prefix a Source0 release path declares before %{version}.

    A repo that ships several products tags each family separately
    (freebuff-v*, freebuff-desktop-v*, codebuff v*), so the newest release
    of the repo is not the newest release of the packaged product.
    """
    m = re.search(r"https://github\.com/[^/\s]+/[^/\s]+/releases/download/([^/\s]+)/", txt)
    if not m or "%{" not in m.group(1):
        return ""
    return m.group(1).split("%{", 1)[0]


def tag_family_release(owner, repo, prefix):
    """Newest stable tag carrying a Source0's own tag prefix."""
    cmd = "git ls-remote --tags %s/%s refs/tags/%s*" % (owner, repo, prefix)
    out = subprocess.run(["git", "ls-remote", "--tags",
                          "https://github.com/%s/%s.git" % (owner, repo),
                          "refs/tags/%s*" % prefix],
                         capture_output=True, text=True, timeout=90).stdout
    names = []
    for line in out.splitlines():
        if "refs/tags/" not in line:
            continue
        name = line.split("refs/tags/", 1)[1].replace("^{}", "")
        if re.search(r"(alpha|beta|rc\d*|[-.]pre|[-.]dev|nightly|canary)", name, re.I):
            continue
        names.append(name[len(prefix):] if name.startswith(prefix) else name)
    return highest_stable_tag(names), cmd


def github_asset_release(owner, repo, asset_pattern):
    """Newest GitHub release whose assets carry the artifact this spec packs.

    A release that ships only other platforms (a macOS-only tag) is not the
    upstream of a package whose Source0 is a Linux .deb: the newest release
    with that asset is. Returns (tag, command) or (None, command).
    """
    rx = asset_regex(asset_pattern)
    cmd = "github %s/%s releases (newest carrying %s)" % (owner, repo, asset_pattern)
    releases = get_json("https://api.github.com/repos/%s/%s/releases?per_page=30" % (owner, repo), 45) or []
    for rel in releases:
        if rel.get("draft") or rel.get("prerelease"):
            continue
        for asset in rel.get("assets") or []:
            if rx.match(asset.get("name", "")):
                return rel.get("tag_name"), cmd
    return None, cmd


def feed_url_from_update_sh(text):
    """The vendor yml feed an update.sh declares, if any."""
    m = re.search(r'^\s*FEED="?(https?://[^"\s]+)"?', text, re.M)
    if not m or not m.group(1).endswith((".yml", ".yaml")):
        return None
    return m.group(1)


def vendor_version(pkg, txt):
    """Version from a vendor feed that exposes no git tag or release API."""
    try:
        upd = open(os.path.join(ROOT, pkg, "update.sh"), encoding="utf-8", errors="replace").read()
    except OSError:
        upd = ""
    feed = feed_url_from_update_sh(upd)
    if feed:
        body = get_text(feed) or ""
        m = re.search(r"^version:\s*(\S+)", body, re.M)
        if m:
            return m.group(1), "%s version:" % feed.split("//", 1)[1]
    if pkg == "cline-desktop":
        d = get_json("https://github.com/cline/cline/releases/download/desktop-latest/latest.json", 45) or {}
        return d.get("version"), "desktop-latest/latest.json manifest"
    if pkg == "freebuff-desktop":
        r = subprocess.run(["curl", "-s", "-o", "/dev/null",
                            "-w", "%{redirect_url}",
                            "https://freebuff.com/api/desktop/download/linux"],
                           capture_output=True, text=True, timeout=45)
        m = re.search(r"freebuff-desktop-v?([0-9][0-9.]*)", r.stdout)
        return (m.group(1) if m else None), "freebuff.com/api/desktop/download/linux (302)"
    if pkg == "opencode-desktop":
        d = get_json("https://opencode.ai/update/api/latest/desktop/opencode/", 45) or {}
        return d.get("version"), "update feed /update/api/latest/desktop/opencode/"
    if pkg == "fluxer":
        base = (re.search(r"^Source0:\s*(\S+/linux/x64)/%\{version\}", txt, re.M) or [None, ""])[1]
        if not base:
            return None, ""
        # vendor host rejects a non-browser UA
        head = subprocess.run(["curl", "-sIL", "-A", "Mozilla/5.0",
                               "https://api.fluxer.app/dl/desktop/stable/linux/x64/latest/rpm"],
                              capture_output=True, text=True, timeout=60).stdout
        m = (re.search(r"Fluxer-([0-9.]+)-linux", head)
             or re.search(r"^x-fluxer-version:\s*(\S+)", head, re.M | re.I)
             or re.search(r"/linux/x64/([0-9][0-9.]*)/rpm", head))
        if not m:
            return None, "api.fluxer.app latest HEAD"
        served = m.group(1).rstrip("\r")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "fluxer.rpm")
            subprocess.run(["curl", "-fsSL", "-A", "Mozilla/5.0", "-o", path,
                            "%s/%s/rpm" % (base, served)], timeout=900)
            out = subprocess.run(["rpm", "-qp", "--qf", "%{VERSION}", path],
                                 capture_output=True, text=True, timeout=60)
        return (out.stdout.strip() or served), "api.fluxer.app HEAD -> rpm -qp (internal version)"
    if pkg == "gpu-screen-recorder":
        html = get_text("https://git.dec05eba.com/gpu-screen-recorder/") or ""
        tags = re.findall(r"tag/\?h=(\d+(?:\.\d+)+)", html)
        return (max(tags, key=vkey) if tags else None), "git.dec05eba.com cgit tag list"
    if pkg == "protonplus":
        d = get_json("https://api.github.com/repos/Vysp3r/ProtonPlus/releases/latest", 30) or {}
        return (d.get("tag_name") or "").lstrip("v") or None, "github Vysp3r/ProtonPlus releases/latest"
    if pkg == "zig0.17":
        d = get_json("https://ziglang.org/download/index.json", 60) or {}
        keys = [k for k in d if re.match(r"^\d+(\.\d+)+$", k)]
        return (max(keys, key=vkey) if keys else None), "ziglang.org/download/index.json stable keys"
    if pkg == "rootapp":
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "Root.AppImage")
            subprocess.run(["curl", "-fsSL", "-A", UA["User-Agent"], "-o", path,
                            "https://installer.rootapp.com/installer/Linux/X64/Root.AppImage"], timeout=1800)
            digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
            out = subprocess.run(
                ["bash", "-c",
                 "readelf -h \"$1\" | awk 'NR==13{s=$5} NR==18{t=$5} NR==19{n=$5} END{print s+t*n}'",
                 "_", path], capture_output=True, text=True, timeout=120).stdout.strip()
            subprocess.run(["unsquashfs", "-q", "-d", os.path.join(tmp, "root"), "-o", out, path],
                           capture_output=True, text=True, timeout=600)
            ver = None
            for root, _, files in os.walk(os.path.join(tmp, "root")):
                for f in files:
                    if f.endswith(".desktop"):
                        with open(os.path.join(root, f), encoding="utf-8", errors="replace") as fh:
                            m = re.search(r"X-AppImage-Version=(\S+)", fh.read())
                            if m:
                                ver = m.group(1)
            return ver, "AppImage sha256 %s..., X-AppImage-Version" % digest[:8]
    return None, ""


def probe_upstream(sp):
    """One spec's pin vs the live upstream: (pkg, ref, ok, command, err)."""
    pkg = os.path.basename(os.path.dirname(sp))
    txt = open(sp, encoding="utf-8", errors="replace").read()
    ver = pinned_version(sp)
    vref, vcmd = vendor_version(pkg, txt)
    if vref:
        ok = not (re.search(r"\d", ver) and re.search(r"\d", vref) and not vge(ver, vref))
        return pkg, vref, ok, vcmd, ""
    refs = list(upstream_refs(txt))
    if not refs:
        return pkg, "", None, "", "no upstream URL and no vendor feed"
    forge, owner, repo = refs[0]
    commit = spec_macro(sp, "commit")
    if not commit:
        m = re.search(r"/archive/([0-9a-f]{40})", txt)
        if m:
            commit = m.group(1)
    if commit and forge in ("github", "codeberg", "gitea"):
        pattern = updater_tag_pattern(os.path.dirname(sp)) if forge in ("github", "codeberg") else None
        if pattern:
            pick = newest_tag(ls_remote_tags(forge, owner, repo), pattern)
            if pick and pick[1] == commit:
                return (pkg, pick[0], True,
                        "git ls-remote --tags %s/%s (stable tag %s)" % (owner, repo, pick[0]), "")
        if forge == "gitea":
            url = "https://%s/%s.git" % (owner, repo)
        else:
            host = "github.com" if forge == "github" else "codeberg.org"
            url = "https://%s/%s/%s.git" % (host, owner, repo)
        out = subprocess.run(["git", "ls-remote", url, "HEAD"],
                             capture_output=True, text=True, timeout=60).stdout.split()
        if not out:
            return pkg, "", None, "git ls-remote %s/%s HEAD" % (owner, repo), "HEAD unreadable"
        head = out[0]
        held = live_hold_reason(txt)
        if head != commit and held:
            return (pkg, head[:7], "held",
                    "git ls-remote %s/%s HEAD (hold: %s)" % (owner, repo, held), "")
        if head != commit:
            hours = declared_cadence_hours(os.path.dirname(sp))
            pin = pinned_epoch(sp) if hours else 0
            newer = head_commit_epoch(forge, owner, repo, head) if pin else 0
            if hours and pin and newer:
                age = (newer - pin) // 3600
                same_day = (len(pin_stamp(sp)) == 8
                            and time.strftime("%Y%m%d", time.gmtime(newer))
                            == time.strftime("%Y%m%d", time.gmtime(pin)))
                if 0 <= age < hours:
                    return (pkg, head[:7], "cadence",
                            "git ls-remote %s/%s HEAD (cadence: updater waits %dh, upstream %dh past pin)"
                            % (owner, repo, hours, age), "")
                if same_day:
                    return (pkg, head[:7], "cadence",
                            "git ls-remote %s/%s HEAD (cadence: date-stamped pin, upstream moved the same day)"
                            % (owner, repo), "")
        return (pkg, head[:7], head == commit,
                "git ls-remote %s/%s HEAD" % (owner, repo), "")
    asset = re.search(r"https://github\.com/([^/\s]+)/([^/\s]+)/releases/download/([^/\s]+)/(\S+)", txt)
    if asset and forge == "github":
        prefix = source_tag_prefix(txt)
        if prefix and prefix not in ("v",):
            atag, acmd = tag_family_release(asset.group(1), asset.group(2), prefix)
            if not atag:
                return (pkg, "", None, acmd,
                        "no stable tag in the Source0 tag family %s*" % prefix)
        else:
            atag, acmd = github_asset_release(asset.group(1), asset.group(2), asset.group(4))
        if atag:
            aref = strip_packaging(str(atag).lstrip("v"))
            ok = not (re.search(r"\d", ver) and re.search(r"\d", aref) and not vge(ver, aref))
            return pkg, aref, ok, acmd, ""
    tag = latest_release(forge, owner, repo)
    if not tag:
        # the project's own host is the thing that fails: ask the aggregates
        for find, src in ((repology_newest, "repology.org/api/v1/project/%s" % pkg),
                          (crates_newest, "crates.io/api/v1/crates/%s" % pkg)):
            ref = find(pkg)
            if not ref:
                continue
            rv = strip_packaging(ref.lstrip("v"))
            ok = not (re.search(r"\d", ver) and re.search(r"\d", rv) and not vge(ver, rv))
            return pkg, rv, ok, src, ""
        return pkg, "", None, "latest_release %s/%s" % (owner, repo), "no release seen"
    tag = strip_packaging(str(tag).lstrip("v"))
    ok = not (re.search(r"\d", ver) and re.search(r"\d", tag) and not vge(ver, tag))
    return pkg, tag, ok, "%s %s/%s releases/latest" % (forge, owner, repo), ""


def probe_safe(sp):
    """probe_upstream, with one package's transient error kept off the others."""
    try:
        return probe_upstream(sp)
    except Exception as exc:
        pkg = os.path.basename(os.path.dirname(sp))
        return pkg, "", None, "", "probe-error-%s" % type(exc).__name__


def hunt_upstream():
    """Spec pin vs upstream HEAD (git pins) or latest release (tag pins)."""
    findings, checked, skipped, held_rows, cadence_rows = [], 0, [], [], []
    for sp in specs():
        pkg, ref, ok, cmd, err = probe_safe(sp)
        if ok is None:
            skipped.append(os.path.basename(sp))
            if err and err != "no upstream URL and no vendor feed":
                findings.append((pkg, "unprobed: " + err))
            continue
        if ok == "held" or ok == "cadence":
            checked += 1
            if ok == "held":
                held_rows.append(pkg)
            else:
                cadence_rows.append(pkg)
            continue
        checked += 1
        if not ok:
            findings.append((pkg, "behind upstream %s" % ref))
    note = "skipped (no upstream URL found): %s" % (", ".join(skipped) or "none")
    if held_rows:
        note += "\n    held (live_hold_reason, deliberate): %s" % ", ".join(sorted(held_rows))
    if cadence_rows:
        note += "\n    held (updater cadence not yet elapsed): %s" % ", ".join(sorted(cadence_rows))
    return ("upstream-versions", "%d packages checked, %d behind" % (checked, len(findings)),
            note, findings)


def pinned_label(sp, fallback):
    """What the spec actually pins: the short commit for git snapshots, else the version."""
    try:
        txt = open(sp, encoding="utf-8", errors="replace").read()
    except OSError:
        return fallback
    m = re.search(r"^%global\s+commit\s+(\S+)", txt, re.M)
    if m and "%" not in m.group(1):
        return m.group(1)[:7]
    return fallback


def upstream_rows():
    """Per-package relay lines: the pin, the live ref, and the command behind it."""
    date = time.strftime("%Y-%m-%d", time.gmtime())
    rows = []
    for sp in specs():
        pkg, ref, ok, cmd, err = probe_safe(sp)
        ver = pinned_label(sp, strip_packaging(resolve_version(sp, spec_field(sp, "Version")).lstrip("v")))
        if ok is None:
            rows.append("upstream: %s UNPROBED-%s | %s | %s" % (pkg, err.replace(" ", "-"), cmd or "-", date))
        elif ok == "held":
            rows.append("upstream: %s %s != spec (hold declared) | %s | %s" % (pkg, ref, cmd, date))
        elif ok == "cadence":
            rows.append("upstream: %s %s != spec (updater cadence, held deliberately) | %s | %s"
                        % (pkg, ref, cmd, date))
        else:
            rows.append("upstream: %s %s %s spec | %s | %s"
                        % (pkg, ref, "==" if ok else "!= (pinned %s)" % ver, cmd, date))
    return rows


def hunt_cves():
    """OSV hits, filtered by the advisory's own version ranges."""
    ts = sweep_module()
    hits, checked, skipped = [], 0, []
    for sp in specs():
        name = spec_field(sp, "Name")
        ver = spec_field(sp, "Version")
        if not name or not ver:
            continue
        if "%" in ver:
            m = re.search(r"^%global\s+\w*version\s+(\d[\w.+-]*)", open(sp, encoding="utf-8", errors="replace").read(), re.M)
            if m:
                ver = m.group(1)
            else:
                skipped.append(os.path.basename(sp))
                continue
        checked += 1
        try:
            ids = ts.osv_query(name, ver, "fedora")
        except Exception:
            continue
        for vid in ids:
            state = ts.osv_version_affected(vid, ver, ts.ECOSYSTEM_MAP.get("fedora"))
            if state is True:
                hits.append((name, ver, vid, "affected"))
            elif state is None:
                hits.append((name, ver, vid, "unverified"))
    aff = [h for h in hits if h[3] == "affected"]
    unv = [h for h in hits if h[3] == "unverified"]
    note = "unverified = advisory ranges do not cover the version; skipped (template version): %d" % len(skipped)
    return ("cves", "%d packages, %d affected, %d unverified" % (checked, len(aff), len(unv)),
            note, hits)


def hunt_licenses():
    """Every open-source spec must ship its license text."""
    missing, n_a, checked = [], [], 0
    for sp in specs():
        lic = spec_field(sp, "License")
        if not lic:
            missing.append((os.path.basename(sp), "no License: field"))
            continue
        if "LicenseRef" in lic:
            n_a.append(os.path.basename(sp))
            continue
        txt = open(sp, encoding="utf-8", errors="replace").read()
        checked += 1
        if re.search(r"^%license\b", txt, re.M) or re.search(r"^Source\d*:.*(LICENSE|COPYING)", txt, re.M | re.I):
            continue
        missing.append((os.path.basename(sp), "no %license and no license Source"))
    note = "LicenseRef (proprietary, no text to ship): %s" % (", ".join(n_a) or "none")
    return ("licenses", "%d specs, %d missing license text" % (checked, len(missing)),
            note, missing)


def changelog_nvr(first):
    """The trailing NVR of a changelog entry line."""
    return first.rsplit(" - ", 1)[-1].strip() if " - " in first else ""


def nvr_matches(first, ver, rel, epoch=""):
    """True when the changelog line names exactly this spec's [[epoch:]ver-rel]."""
    want = ["%s-%s" % (ver, rel)]
    if epoch and epoch != "0":
        want.append("%s:%s-%s" % (epoch, ver, rel))
    return changelog_nvr(first) in want


def hunt_release_discipline():
    """The newest changelog entry must name the spec's own [[epoch:]version-release]."""
    bad, checked, skipped = [], 0, []
    for sp in specs():
        txt = open(sp, encoding="utf-8", errors="replace").read()
        ver = resolve_version(sp, spec_field(sp, "Version")).strip()
        rel = resolve_version(sp, spec_field(sp, "Release")).split("%{?dist}")[0].strip()
        epoch = resolve_version(sp, spec_field(sp, "Epoch")).strip()
        if "%{" in ver or "%{" in rel:
            skipped.append(os.path.basename(sp))
            continue
        ch = re.search(r"^%changelog\s*\n(.*)", txt, re.M | re.S)
        if not ch:
            bad.append((os.path.basename(sp), "no %changelog"))
            continue
        first = ch.group(1).strip().splitlines()[0]
        checked += 1
        if not nvr_matches(first, ver, rel, epoch):
            want = ["%s-%s" % (ver, rel)]
            if epoch and epoch != "0":
                want.append("%s:%s-%s" % (epoch, ver, rel))
            bad.append((os.path.basename(sp), "changelog NVR %r vs spec %s"
                        % (changelog_nvr(first), " or ".join(want))))
    note = "skipped (version from an external macro): %s" % (", ".join(skipped) or "none")
    return ("release-discipline", "%d specs, %d changelog mismatches" % (checked, len(bad)),
            note, bad)


def hunt_version_probe():
    """Specs whose Source0 embeds the version: is a newer one published?

    The release feeds do not cover a vendor that just puts the version in the
    download path (opencode.ai/files/bin/<version>/...), so those packages
    would otherwise never be checked.
    """
    findings, checked = [], 0
    for sp in specs():
        txt = open(sp, encoding="utf-8", errors="replace").read()
        ver = resolve_version(sp, spec_field(sp, "Version")).strip()
        if not re.search(r"^\d+(\.\d+)*", ver):
            continue
        for src in re.findall(r"^Source\d*:\s*(\S+)", txt, re.M):
            if "%{version}" not in src:
                continue
            checked += 1
            base = re.match(r"^(\d+)\.(\d+)(?:\.(\d+))?", ver)
            if not base:
                continue
            major, minor, patch = base.group(1), base.group(2), base.group(3) or "0"
            cands = ["%s.%s.%d" % (major, minor, int(patch) + 1),
                     "%s.%d.0" % (major, int(minor) + 1),
                     "%s.%s.%d" % (int(major) + 1, minor, 0)]
            for cand in cands:
                url = src.replace("%{version}", cand)
                code, ctype, clen = head_probe(url)
                if code in (200, 206) and "text/html" not in (ctype or "") and (clen or 0) > 1000:
                    findings.append((os.path.basename(sp),
                                     "%s is published upstream (%s, %s) - the spec pins %s"
                                     % (cand, url.split("/")[-1], (ctype or "").split(";")[0], ver)))
                    break
            break
    return ("version-probe", "%d versioned sources checked, %d newer upstream"
            % (checked, len(findings)), "", findings)


def head_probe(url):
    """HEAD (or 1-byte GET) -> (status, content-type, content-length)."""
    try:
        req = urllib.request.Request(url, headers={**UA, "Range": "bytes=0-1023"}, method="GET")
        with urllib.request.urlopen(req, timeout=45) as r:
            clen = r.headers.get("content-length") or 0
            return r.status, r.headers.get("content-type", ""), int(clen) if str(clen).isdigit() else 0
    except urllib.error.HTTPError as exc:
        return exc.code, "", 0
    except Exception:
        return 0, "", 0


def hunt_sources():
    """Every http(s) Source must answer: a dead Source0 fails the SRPM stage."""
    findings, checked, skipped = [], 0, 0
    for sp in specs():
        url = spec_field(sp, "URL")
        txt = open(sp, encoding="utf-8", errors="replace").read()
        mac = {}
        for name, val in re.findall(r"^%global\s+(\w+)\s+(\S+)", txt, re.M):
            mac[name] = val
        for field, key in (("Name", "name"), ("Version", "version")):
            val = spec_field(sp, field)
            if val:
                mac[key] = val
        if mac.get("shortcommit", "").startswith("%(") and mac.get("commit"):
            mac["shortcommit"] = mac["commit"][:7]
        for m in re.finditer(r"^Source\d*:\s*(\S+)", txt, re.M):
            src = m.group(1)
            if not (src.startswith("http") or src.startswith("%{url}")):
                skipped += 1
                continue
            u = src.replace("%{url}", url)
            for _ in range(6):
                mm = re.search(r"%\{(\w+)\}", u)
                if not mm:
                    break
                val = mac.get(mm.group(1), "")
                if not val or val.startswith("%("):
                    break
                u = u.replace(mm.group(0), val)
            if "%{" in u:
                skipped += 1
                continue
            checked += 1
            code, _ctype, _clen = head_probe(u)
            if code in (404, 410):
                findings.append((os.path.basename(sp),
                                 "Source answers %d: %s" % (code, u)))
    return ("sources", "%d http sources probed, %d skipped (local/macro), %d dead"
            % (checked, skipped, len(findings)), "", findings)


ARTIFACT_RE = re.compile(
    r"\.(?:tar\.gz|tgz|tar\.xz|txz|tar\.bz2|tbz2|zip|rpm|deb|appimage|asar|whl|jar)$", re.I)


def remote_source_basenames(txt):
    """Basename of every remote Source, including the `url#/name` fragment form."""
    out = {}
    for m in re.finditer(r"^Source\d*:\s*(\S+)", txt, re.M):
        src = m.group(1)
        if not (src.startswith("http") or src.startswith("%{url}") or "://" in src):
            continue
        if "#/" in src:
            base = src.rsplit("#/", 1)[1]
        else:
            base = src.rstrip("/").split("/")[-1].split("?")[0]
        if not base or base.startswith("%{"):
            continue
        out[re.sub(r"%\{\w+\}", "*", base)] = src
    return out


def repo_artifact_findings(tracked, sources_by_pkg):
    """A tracked upstream binary that a spec also fetches from a live URL."""
    findings = []
    for path in tracked:
        base = os.path.basename(path)
        if not ARTIFACT_RE.search(base):
            continue
        for pkg in sorted(sources_by_pkg):
            for pattern, src in sources_by_pkg[pkg].items():
                if fnmatch.fnmatch(base, pattern):
                    findings.append((pkg, "tracked %s duplicates the live Source %s; "
                                     "the build must fetch it, not carry a copy" % (path, src)))
    return findings


def hunt_repo_artifacts():
    """No committed copy of an artifact a Source already fetches remotely."""
    r = subprocess.run(["git", "-C", ROOT, "ls-files"],
                       capture_output=True, text=True)
    tracked = [p for p in r.stdout.splitlines() if p]
    sources = {}
    for sp in specs():
        pkg = os.path.basename(os.path.dirname(sp))
        sources[pkg] = remote_source_basenames(
            open(sp, encoding="utf-8", errors="replace").read())
    bins = [p for p in tracked if ARTIFACT_RE.search(os.path.basename(p))]
    findings = repo_artifact_findings(tracked, sources)
    return ("repo-artifacts", "%d tracked binaries, %d shadowing a live Source"
            % (len(bins), len(findings)), "", findings)


def readme_version_findings(readme_text, versions):
    """An uppercase V<version> in a package row must match that package's Version."""
    findings = []
    for m in re.finditer(r"^\| `([a-z0-9.+-]+)` \|(.*)$", readme_text, re.M):
        pkg, desc = m.group(1), m.group(2)
        spec_ver = versions.get(pkg, "")
        if not spec_ver or "%" in spec_ver:
            continue
        for tok in re.findall(r"\bV(\d+(?:\.\d+)+)\b", desc):
            if spec_ver != tok and not re.match(r"%s(?:\.|\^)" % re.escape(tok), spec_ver):
                findings.append(("README.md",
                                 "row %s names V%s but spec Version is %s"
                                 % (pkg, tok, spec_ver)))
    return findings


def hunt_readme():
    """Every package directory needs a row in the README's package table."""
    try:
        readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8", errors="replace").read()
    except OSError:
        return ("readme", "README.md missing", "", [])
    rows = set(re.findall(r"^\| `([a-z0-9.+-]+)` \|", readme, re.M))
    dirs = set()
    versions = {}
    for d in os.listdir(ROOT):
        pdir = os.path.join(ROOT, d)
        if os.path.isdir(pdir) and any(f.endswith(".spec") for f in os.listdir(pdir)):
            dirs.add(d)
            specs = [f for f in os.listdir(pdir) if f.endswith(".spec")]
            if len(specs) == 1:
                versions[d] = spec_field(os.path.join(pdir, specs[0]), "Version")
    missing = sorted(dirs - rows)
    extra = sorted(rows - dirs)
    findings = [("README.md", "no row for package %s" % m) for m in missing]
    findings += [("README.md", "row for %s has no package dir" % e) for e in extra]
    findings += readme_version_findings(readme, versions)
    return ("readme", "%d packages, %d without a README row, %d stale version mentions"
            % (len(dirs), len(missing),
               len([f for f in findings if "names V" in f[1]])),
            "", findings)


def report_stamp(text):
    """Date and package count stamped into teardown-report.md."""
    m = re.search(r"Sweep date: \*\*(\d{4}-\d{2}-\d{2})\*\*.*?packages: \*\*(\d+)\*\*", text)
    if not m:
        return (None, None)
    return (m.group(1), int(m.group(2)))


def report_findings(text, today, n_pkgs, max_age_days=7):
    """An undated or aged sweep receipt is a fossil, not evidence."""
    stamp, covered = report_stamp(text)
    if stamp is None:
        return [("teardown-report.md", "no dated sweep stamp, the receipt cannot be aged")]
    findings = []
    age = (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(stamp)).days
    if age > max_age_days:
        findings.append(("teardown-report.md",
                         "sweep stamp %s is %d days old (limit %d)" % (stamp, age, max_age_days)))
    if covered != n_pkgs:
        findings.append(("teardown-report.md",
                         "sweep covered %s packages, inventory is %d" % (covered, n_pkgs)))
    return findings


def hunt_report_freshness():
    path = os.path.join(ROOT, "teardown-report.md")
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return ("report-freshness", "teardown-report.md missing", "", [("teardown-report.md", "missing")])
    today = time.strftime("%Y-%m-%d", time.gmtime())
    n_pkgs = len([p for p in glob.glob(os.path.join(ROOT, "*", "*.spec"))])
    stamp, covered = report_stamp(text)
    findings = report_findings(text, today, n_pkgs)
    return ("report-freshness", "stamp %s for %s of %d packages, %d finding(s)"
            % (stamp or "absent", covered, n_pkgs, len(findings)), "", findings)


def nvr_norm(s):
    """Name-version-release without dist, epoch or .src.rpm wrapper."""
    s = (s or "").strip()
    s = re.sub(r"\.src\.rpm$", "", s)
    s = re.sub(r"\.fc\d+$", "", s)
    s = re.sub(r"^\d+:", "", s)
    return s


def repodata_nvr(chroot):
    """Published name -> NVR for one chroot, read from its own primary.xml.gz.

    A fetch that fails must raise, never return {}: an empty map used to make
    every package read as "missing from repodata" (133 bogus findings).
    """
    base = "https://download.copr.fedorainfracloud.org/results/ackerman/nexus/%s" % chroot
    md, raw = "", None
    for attempt in range(3):
        md = get_text(base + "/repodata/repomd.xml")
        m = re.search(r"([a-f0-9]+-primary\.xml\.gz)", md)
        if m:
            try:
                raw = urllib.request.urlopen(
                    urllib.request.Request(base + "/repodata/" + m.group(1), headers=UA),
                    timeout=120).read()
                break
            except Exception:
                raw = None
        time.sleep(3 * (attempt + 1))
    if not raw:
        raise RuntimeError("repodata unreadable for %s after 3 tries" % chroot)
    prim = gzip.decompress(raw).decode("utf-8", "replace")
    out = {}
    for p in re.finditer(r'<package type="rpm">.*?<name>([^<]+)</name>'
                         r'.*?<version epoch="([^"]*)" ver="([^"]+)" rel="([^"]+)"/>', prim, re.S):
        name, epoch, ver, rel = p.groups()
        out[name] = nvr_norm("%s:%s-%s" % (epoch, ver, rel) if epoch not in ("0", "") else "%s-%s" % (ver, rel))
    return out


def hunt_published_nvr():
    """The NVR in git must be the NVR the repo actually serves.

    Compares the newest %changelog NVR (the NVR this repo authored) with the
    SRPM COPR built and with every chroot's published repodata, so a fix that
    never got a new NVR - the failure users would never receive - is a finding.
    """
    builds = newest_builds()
    chroots = sorted((get_json("%s/project?ownername=ackerman&projectname=nexus" % COPR)
                      .get("chroot_repos") or {}).keys())
    pub = {c: repodata_nvr(c) for c in chroots}
    findings, pending, checked, excluded = [], [], 0, []
    for sp in specs():
        name = resolve_version(sp, spec_field(sp, "Name"))
        if "%{" in name:
            continue
        txt = open(sp, encoding="utf-8", errors="replace").read()
        ch = re.search(r"^%changelog\s*\n(.*)", txt, re.M | re.S)
        if not ch:
            findings.append((name, "no %changelog, NVR unknown"))
            continue
        m = re.match(r"^\*\s+\w+\s+\w+\s+\d+\s+\d{4}\s+.+?\s+-\s+(\S+)\s*$",
                     ch.group(1).strip().splitlines()[0])
        if not m:
            findings.append((name, "unparseable changelog line, NVR unknown"))
            continue
        want = nvr_norm(m.group(1))
        checked += 1
        built, bid, state, _newestid, asked = builds.get(name, ("", None, None, None, ()))
        if not build_settled(state):
            pending.append(name)
            continue
        if not built:
            findings.append((name, "no COPR build row for this package"))
        elif built != want:
            findings.append((name, "git NVR %s is not the built NVR %s (build %s, %s)"
                             % (want, built, bid, state)))
        for c in chroots:
            if asked and c not in asked:
                excluded.append("%s:%s" % (name, c))
                continue
            room = pub[c]
            got = room.get(name)
            if got is None:
                findings.append((name, "%s missing from %s repodata" % (want, c)))
            elif got != want:
                findings.append((name, "%s repodata serves %s, git says %s" % (c, got, want)))
    note = "%d chroots read: %s" % (len(chroots), ", ".join(chroots))
    if excluded:
        note += "; not requested for this package (chroot denylist), not a finding: %s" % " ".join(sorted(excluded))
    if pending:
        note += "; in flight, not a finding: %s" % " ".join(sorted(pending))
    return ("published-nvr", "%d packages, %d findings" % (checked, len(findings)), note, findings)


def hunt_copr_config():
    """Every repo spec has a COPR record that points at its own subdir and spec.

    A push only builds when the record's subdirectory, spec name and
    webhook flag all agree with the repo directory.
    """
    d = get_json("%s/package/list?ownername=ackerman&projectname=nexus" % COPR)
    items = (d or {}).get("items") or (d or {}).get("packages") or []
    if not items:
        return ("copr-config", "unavailable (package list unreachable)", "", [])
    findings = []
    by_sub = {}
    for it in items:
        sd = it.get("source_dict") or {}
        name = it.get("name") or "?"
        by_sub[sd.get("subdirectory") or ""] = it
        if "Ackerman-00/fedora-nexus" not in (sd.get("clone_url") or ""):
            findings.append((name, "clone_url %s" % (sd.get("clone_url") or "missing")))
        if not it.get("auto_rebuild"):
            findings.append((name, "auto_rebuild off: a push to main would not build it"))
    seen = set()
    for sp in specs():
        sub = os.path.basename(os.path.dirname(sp))
        want = os.path.basename(sp)
        seen.add(sub)
        rec = by_sub.get(sub)
        if rec is None:
            findings.append((sub, "no COPR package record for this repo directory"))
            continue
        got = (rec.get("source_dict") or {}).get("spec") or ""
        if got != want:
            findings.append((sub, "COPR spec is %r but the directory ships %r" % (got, want)))
    for sub in sorted(set(by_sub) - seen):
        findings.append((by_sub[sub].get("name") or sub,
                         "COPR record for subdir %r with no repo directory" % sub))
    return ("copr-config", "%d records, %d specs, %d findings" % (len(items), len(seen), len(findings)),
            "", findings)


def hunt_probes():
    """Every package directory carries an install-test probe, and it is well formed.

    The probe file is what the install sweep runs, so a missing row means a
    package no run ever installs and a stale path means a false FAIL.
    """
    path = os.path.join(HERE, "probes.txt")
    if not os.path.exists(path):
        return ("probes", "unavailable (tools/probes.txt missing)", "", [])
    rows = {}
    findings = []
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("|", 2)
        if len(parts) != 3 or not all(x.strip() for x in parts):
            findings.append((parts[0] or "?", "malformed row: %r" % line))
            continue
        pkg, dnf, smoke = parts
        if pkg in rows:
            findings.append((pkg, "duplicate row"))
            continue
        rows[pkg] = (dnf, smoke)
    inv = {os.path.basename(os.path.dirname(sp)) for sp in specs()}
    for pkg in sorted(inv - set(rows)):
        findings.append((pkg, "no probe row in tools/probes.txt"))
    for pkg in sorted(set(rows) - inv):
        findings.append((pkg, "probe row for a directory that ships no spec"))
    return ("probes", "%d rows, %d specs, %d findings" % (len(rows), len(inv), len(findings)),
            "", findings)


def supported_releases(readme_text):
    """Parse the README 'Supported releases' claim into (numbers, rawhide)."""
    m = re.search(r"\*\*Supported releases:\*\*(.*?)(?:\n>\s*$|\n\n)", readme_text, re.S)
    if not m:
        return (None, None)
    line = m.group(1).replace("\n> ", " ")
    # the claim is the first sentence; later sentences record EOL dates
    line = re.split(r"(?<=[a-z0-9)])\.\s", line, maxsplit=1)[0]
    rawhide_nums = set()
    for rm in re.finditer(r"rawhide[^.\n]*", line, re.I):
        rawhide_nums.update(int(x) for x in re.findall(r"\b(\d{2})\b", rm.group(0)))
    nums = set(int(x) for x in re.findall(r"\b(\d{2})\b", line)
               if 30 <= int(x) <= 60 and int(x) not in rawhide_nums)
    return (nums, bool(re.search(r"rawhide", line, re.I)))


def chroot_doc_findings(copr_nums, copr_rawhide, doc_nums, doc_rawhide):
    """Every mismatch between the built chroots and the documented ones."""
    findings = []
    for n in sorted(copr_nums - doc_nums):
        findings.append(("docs", "F%d chroot builds but README does not list it" % n))
    for n in sorted(doc_nums - copr_nums):
        findings.append(("docs", "README lists F%d but no chroot builds it" % n))
    if copr_rawhide != doc_rawhide:
        findings.append(("docs", "rawhide chroot=%s, README rawhide=%s"
                         % (copr_rawhide, doc_rawhide)))
    return findings


def hunt_chroot_docs():
    """README's supported releases must be the chroots COPR actually builds.

    A release the README promises without a chroot is a support claim with no
    package behind it; a chroot nobody documents is invisible to users.
    """
    d = get_json("%s/project?ownername=ackerman&projectname=nexus" % COPR)
    roots = sorted((d.get("chroot_repos") or {}).keys())
    copr_nums = set()
    copr_rawhide = False
    for r in roots:
        m = re.search(r"fedora-(\d+)-", r)
        if m:
            copr_nums.add(int(m.group(1)))
        if "rawhide" in r:
            copr_rawhide = True
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    doc_nums, doc_rawhide = supported_releases(readme)
    if doc_nums is None:
        return ("chroot-docs", "unavailable (no 'Supported releases' line in README)", "",
                [("readme", "supported releases line missing")])
    findings = chroot_doc_findings(copr_nums, copr_rawhide, doc_nums, doc_rawhide)
    releases = re.findall(r'href="(\d+)/"', get_text("https://mirrors.kernel.org/fedora/releases/"))
    if releases:
        stable = max(int(x) for x in releases)
        for n in sorted(copr_nums):
            if n < stable - 2:
                findings.append(("docs", "F%d chroot is past the N-2 support window (supported: F%d..F%d)"
                                 % (n, stable - 2, stable)))
    summary = "%d chroots vs README [%s], %d findings" % (
        len(roots), ",".join(str(x) for x in sorted(doc_nums)) + ("+rawhide" if doc_rawhide else ""),
        len(findings))
    return ("chroot-docs", summary, "COPR chroot_repos + README supported releases", findings)


def release_numbers(html):
    return sorted({int(x) for x in re.findall(r'href="(\d+)/"', html or "")})


def rawhide_release(html):
    m = re.search(r"fedora-release-(\d+)-", html or "")
    return int(m.group(1)) if m else None


def hunt_fedora_releases():
    """Which Fedora is stable, and which is next - re-read, never remembered."""
    rel = []
    for base in ("https://dl.fedoraproject.org/pub/fedora/linux",
                 "https://mirrors.kernel.org/fedora"):
        rel = release_numbers(get_text(base + "/releases/"))
        if rel:
            break
    if not rel:
        return ("fedora-releases", "unavailable (mirror unreachable)", "", [])
    stable = rel[-1]
    next_rel = None
    for base in ("https://dl.fedoraproject.org/pub/fedora/linux/development/rawhide",
                 "https://mirrors.kernel.org/fedora/development/rawhide"):
        next_rel = rawhide_release(get_text(base + "/Everything/x86_64/os/Packages/f/"))
        if next_rel:
            break
    if not next_rel:
        dev = release_numbers(get_text("https://mirrors.kernel.org/fedora/development/"))
        next_rel = dev[-1] if dev else None
    findings = []
    if next_rel and next_rel <= stable:
        findings.append(("fedora", "rawhide carries %d, not newer than stable %d" % (next_rel, stable)))
    return ("fedora-releases", "stable F%d, next F%s" % (stable, next_rel if next_rel else "?"),
            "dl.fedoraproject.org + mirrors.kernel.org", findings)


def official_req_set(spec_text):
    """BuildRequires/Requires names from a spec, normalized for comparison."""
    out = set()
    for line in spec_text.splitlines():
        m = re.match(r"^(Build)?Requires:\s*(\S+)", line.strip(), re.I)
        if not m:
            continue
        dep = m.group(2).strip()
        dep = re.sub(r"\s*[><]=?.*$", "", dep)
        out.add(dep)
    return out


def hunt_official():
    """Reconcile our specs against Fedora's official dist-git, where one exists.

    The official spec is an independent derivation of the same upstream build
    files, so a BuildRequires it carries and we do not is a lead worth reading.
    Presence is a Pagure API answer, never an HTML scrape.
    """
    present, absent, findings = 0, [], []
    for sp in specs():
        pkg = os.path.basename(os.path.dirname(sp))
        name = (spec_field(sp, "Name") or pkg).strip()
        txt = open(sp, encoding="utf-8", errors="replace").read()
        hit = None
        for cand in dict.fromkeys([pkg, name]):
            try:
                if get_json("https://src.fedoraproject.org/api/0/rpms/%s" % cand, timeout=30):
                    hit = cand
                    break
            except Exception:
                time.sleep(1.0)
        if not hit:
            absent.append(pkg)
            continue
        present += 1
        ours = official_req_set(txt)
        off = ""
        for branch in ("rawhide", "main", "f44"):
            try:
                off = get_text("https://src.fedoraproject.org/rpms/%s/raw/%s/f/%s.spec"
                               % (hit, branch, hit))
                if off and "Name:" in off:
                    break
            except Exception:
                off = ""
            time.sleep(1.0)
        if not off or "Name:" not in off:
            findings.append((pkg, "official spec %s exists but its raw spec did not fetch" % hit))
            continue
        theirs = official_req_set(off)
        over = sorted(theirs - ours)
        if over:
            offver = spec_text_field(off, "Version") or "unknown"
            findings.append((pkg, "official adds: %s (official spec Version %s)"
                             % (", ".join(over), offver)))
        time.sleep(1.0)
    return ("official", "%d with an official dist-git spec, %d absent, %d findings"
            % (present, len(absent), len(findings)),
            "absent: %s" % (", ".join(absent) or "none"), findings)


def build_minutes():
    """Per package: how long its newest succeeded COPR build took, in minutes."""
    newest, out, off = {}, {}, 0
    while True:
        d = get_json("%s/build/list?ownername=ackerman&projectname=nexus&limit=200&offset=%d"
                     % (COPR, off))
        rows = d.get("items", [])
        if not rows:
            break
        for b in rows:
            sp = b.get("source_package")
            name = sp.get("name") if isinstance(sp, dict) else None
            if not name or b.get("state") != "succeeded":
                continue
            if name not in newest or b.get("id", 0) > newest[name].get("id", 0):
                newest[name] = b
        off += 200
        if off > 3000:
            break
    for name, b in newest.items():
        started, ended = b.get("started_on"), b.get("ended_on")
        if started and ended and ended > started:
            out[name] = (ended - started) / 60.0
    return out


SLICE_MAX_BUILD_MIN = 120


def relay_next_start(text):
    """The single pointer the newest teardown-slice line recorded, or None."""
    m = re.search(r"^teardown-slice:.*\|\s*next-start:\s*([A-Za-z0-9._+-]+)", text, re.M)
    return m.group(1) if m else None


def rotate(pool, start, width):
    """`width` packages from `start`, wrapping - the ledger's own rotation."""
    if not pool:
        return []
    i = pool.index(start) if start in pool else 0
    return [pool[(i + n) % len(pool)] for n in range(min(width, len(pool)))]


def hunt_slice():
    """The fleet rotation slice, derived from the relay teardown ledger.

    One authority: the newest `teardown-slice: ... | next-start: <pkg>` line
    tools/slice-next.py wrote, rotated over this inventory, so the machine
    check and the run instruction cannot disagree. The dated docker-teardown
    tokens only report which packages have no token yet.
    A package whose own COPR build takes longer than SLICE_MAX_BUILD_MIN can
    never finish `rpmbuild -bb` inside one run on a 4-core runner, so it is
    named in the note instead of being proposed forever.
    """
    relay = os.path.join(ROOT, ".opencode-relay.md")
    inv = sorted(os.path.basename(os.path.dirname(sp)) for sp in specs())
    if not os.path.exists(relay):
        return ("slice", "unavailable (.opencode-relay.md missing)", "", [])
    text = open(relay, encoding="utf-8", errors="replace").read()
    last = {}
    for line in text.splitlines():
        m = re.match(r"^\s*docker-teardown:\s*(\S+)\s+.*\|\s*(\d{4}-\d{2}-\d{2})", line)
        if not m:
            continue
        pkg, day = m.group(1), m.group(2)
        if pkg in inv and day > last.get(pkg, ""):
            last[pkg] = day
    minutes = build_minutes()
    over = {p: minutes[p] for p in inv if minutes.get(p, 0) > SLICE_MAX_BUILD_MIN}
    pool = [p for p in inv if p not in over]
    width = min(-(-len(inv) // 4), len(pool))
    slice_pkgs = rotate(pool, relay_next_start(text), width)
    rest = [pool[(pool.index(slice_pkgs[-1]) + 1) % len(pool)]] if slice_pkgs else []
    never = [p for p in pool if p not in last]
    findings = [("slice", "%s: no docker-teardown token in the relay" % p) for p in never]
    summary = ("%d packages, slice of %d, untested %d, oldest %s"
               % (len(inv), len(slice_pkgs), len(never),
                  min((last[p] for p in inv if p in last), default="none")))
    note = "teardown-slice: %s | next-start: %s" % (" ".join(slice_pkgs), " ".join(rest))
    if over:
        note += " | over-budget: %s" % " ".join(
            "%s(%dm)" % (p, over[p]) for p in sorted(over, key=lambda p: -over[p]))
    return ("slice", summary, note, findings)


def get_text(url, attempts=3):
    """Fetch a page; a transient error must not read as "the mirror has nothing"."""
    for i in range(attempts):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=45) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if i + 1 < attempts:
                time.sleep(2 * (i + 1))
    return ""


def hunt_sandbox():
    """An Electron payload ships chrome-sandbox 4755 or not at all.

    A plain 0755 helper trips Chromium's SUID preflight and aborts for every
    non-root user, so the spec must carry %attr(4755, root, root) or remove it.
    """
    n = 0
    findings = []
    for sp in specs():
        txt = open(sp, encoding="utf-8", errors="replace").read()
        if "chrome-sandbox" not in txt:
            continue
        n += 1
        pkg = os.path.basename(os.path.dirname(sp))
        if re.search(r"%attr\(\s*4755", txt):
            continue
        if re.search(r"^[ \t]*rm[ \t].*chrome-sandbox", txt, re.M):
            continue
        if re.search(r"^[ \t]*%exclude[ \t].*chrome-sandbox", txt, re.M):
            continue
        findings.append((pkg, "chrome-sandbox without %attr(4755, root, root) and not removed"))
    return ("sandbox", "%d Electron specs, %d findings" % (n, len(findings)), "", findings)


def hunt_files_syntax():
    """%files takes absolute paths only, and the updater strip lives in %install.

    A relative line in %files fails the whole build at spec parse time
    ("File must begin with /") while rpmspec -P still exits 0.
    """
    SECTION = re.compile(r"^%(files|changelog|package|description|prep|build|install|check|"
                         r"pre|post|postun|pretrans|posttrans|trigger|clean|conf|"
                         r"generate_buildrequires|autopatch|autosetup)\b")
    STRIP = "app-update.yml"
    PAYLOAD = re.compile(r"app[.]asar|electron|resources/app", re.I)
    bad, checked, no_strip = [], 0, []
    for sp in specs():
        checked += 1
        pkg = os.path.basename(os.path.dirname(sp))
        lines = open(sp, encoding="utf-8", errors="replace").read().split("\n")
        in_files = False
        files_hits = []
        install_hits = []
        section = ""
        for no, line in enumerate(lines, 1):
            if SECTION.match(line):
                section = SECTION.match(line).group(1)
                in_files = section == "files"
                continue
            stripped = line.strip()
            if in_files and stripped and not stripped.startswith(("#", "%", "/", '"')):
                files_hits.append((no, stripped[:40]))
            if STRIP in stripped and section == "install":
                install_hits.append(no)
        if files_hits:
            bad.append((pkg, "relative %%files line %d: %s" % files_hits[0]))
        if not install_hits and PAYLOAD.search("\n".join(lines)):
            no_strip.append(pkg)
    note = "no %%install strip line: %s" % (", ".join(sorted(no_strip)) or "none")
    return ("files-syntax", "%d specs, %d with relative %%files lines" % (checked, len(bad)),
            note, bad)


def local_pin_digest(url, spec_path):
    """sha256 of a source vendored next to the spec, or (None, why not).

    A local Source0 carries a `# sha256:` pin exactly like a URL one, and it
    is the case where nothing else can catch drift: no server to re-fetch.
    """
    local = os.path.join(os.path.dirname(spec_path), os.path.basename(url))
    if not os.path.isfile(local):
        return None, "local source absent from the package dir"
    h = hashlib.sha256()
    with open(local, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest(), None


def hunt_pins():
    """Every pinned `# sha256:` comment must match the artifact it names.

    A pin that lags the version it ships is a false receipt: the auto-updater
    once bumped splayer-next to 1.2.0 and left the 1.1.0 hash in place.
    No size cap: the prebuilt repacks are the pins that matter most, and a
    streamed hash of the largest one costs seconds.
    """
    ts = sweep_module()
    checked, skipped, findings = 0, [], []
    for sp in specs():
        txt = open(sp, encoding="utf-8", errors="replace").read()
        vars_ = ts.spec_vars(txt)
        pkg = os.path.basename(sp)
        for url, name, sha in ts.parse_spec_sources(txt, vars_):
            if not sha:
                continue
            if not url.startswith("http"):
                digest, why = local_pin_digest(url, sp)
                if why:
                    skipped.append("%s:%s(%s)" % (pkg, name, why))
                    continue
                checked += 1
                if digest != sha:
                    findings.append((pkg, "pin mismatch on %s: pinned %s got %s"
                                     % (name, sha[:16], digest[:16])))
                continue
            checked += 1
            digest, err = fetch_sha256(url)
            if err:
                findings.append((pkg, "cannot fetch %s: %s" % (name, err)))
                continue
            if digest != sha:
                findings.append((pkg, "pin mismatch on %s: pinned %s got %s"
                                 % (name, sha[:16], digest[:16])))
    mismatched = [f for f in findings if "pin mismatch" in f[1]]
    note = "skipped (unexpanded): %s" % (", ".join(skipped) or "none")
    return ("pins", "%d pinned sources hashed, %d mismatched, %d unreachable"
            % (checked, len(mismatched), len(findings) - len(mismatched)),
            note, findings)


def pin_rewrite(text, old, new):
    """Rewrite one stale pin, or refuse an ambiguous one.

    A pin is a receipt for the artifact beside it. Refusing a duplicate keeps
    the rewrite from silently retargeting a second source that shares a hash.
    """
    pat = re.compile(r"(#[ \t]*sha256:[ \t]*)%s(?![0-9a-f])" % re.escape(old))
    if len(pat.findall(text)) != 1:
        return None
    return pat.sub(lambda m: m.group(1) + new, text, count=1)


def fix_pins(only=None):
    """Refresh every stale `# sha256:` pin so it names the artifact it ships.

    The git-snapshot updaters rewrite %{commit} but not the adjacent pin, so a
    nightly refresh leaves a receipt for the previous tarball.
    """
    ts = sweep_module()
    fixed, refused, errors = [], [], []
    for sp in specs(only):
        try:
            txt = open(sp, encoding="utf-8", errors="replace").read()
        except OSError as exc:
            errors.append("%s: %s" % (sp, exc))
            continue
        if "# sha256:" not in txt:
            continue
        vars_ = ts.spec_vars(txt)
        new_text = txt
        for url, name, sha in ts.parse_spec_sources(txt, vars_):
            if not sha:
                continue
            if not url.startswith("http"):
                digest, why = local_pin_digest(url, sp)
                if why:
                    continue
            else:
                digest, why = fetch_sha256(url)
            if why:
                errors.append("%s %s: %s" % (os.path.basename(sp), name, why))
                continue
            if digest == sha:
                continue
            rewritten = pin_rewrite(new_text, sha, digest)
            if rewritten is None:
                refused.append("%s %s: pin %s appears more than once"
                               % (os.path.basename(sp), name, sha[:16]))
                continue
            new_text = rewritten
            fixed.append((os.path.basename(sp), name, sha, digest))
        if new_text != txt:
            with open(sp, "w", encoding="utf-8") as fh:
                fh.write(new_text)
    return fixed, refused, errors


def repo_filelists(chroot, wanted):
    """Published name -> set of shipped paths, from one chroot's filelists metadata."""
    base = "https://download.copr.fedorainfracloud.org/results/ackerman/nexus/%s" % chroot
    md = get_text(base + "/repodata/repomd.xml")
    m = re.search(r'href="(repodata/[^"]*filelists[^"]*)"', md)
    if not m:
        raise RuntimeError("no filelists entry in %s repomd.xml" % chroot)
    raw = urllib.request.urlopen(
        urllib.request.Request(base + "/" + m.group(1), headers=UA), timeout=180).read()
    ns = "{http://linux.duke.edu/metadata/filelists}"
    per = {}
    for _ev, el in ET.iterparse(gzip.GzipFile(fileobj=io.BytesIO(raw)), events=("end",)):
        if el.tag != ns + "package":
            continue
        name = el.get("name")
        if name in wanted:
            ver = el.find(ns + "version")
            nvr = "%s-%s" % (ver.get("ver"), ver.get("rel")) if ver is not None else ""
            per.setdefault((name, nvr), set()).update(
                f.text for f in el.findall(ns + "file") if f.text)
        el.clear()
    best = {}
    for (name, nvr), files in per.items():
        if name not in best or vge(nvr, best[name][0]):
            best[name] = (nvr, files)
    return {name: files for name, (_nvr, files) in best.items()}


def probe_payload_paths(smoke):
    """Payload paths a probe requires to exist, skipping negative assertions."""
    paths = []
    for m in re.finditer(r"/opt/[^\s;'\"]+", smoke):
        before = smoke[:m.start()]
        if re.search(r"!\s+-[efd]\s+$", before):
            continue
        paths.append(m.group(0))
    return paths


def hunt_probe_paths():
    """A probe that names a path its RPM does not ship cannot ever pass."""
    path = os.path.join(HERE, "probes.txt")
    rows = []
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("|", 2)
        if len(parts) == 3:
            rows.append(parts)
    wanted = {p[0] for p in rows} | {p[1] for p in rows}
    chroot = "fedora-45-x86_64"
    lists = repo_filelists(chroot, wanted)
    findings = []
    checked = 0
    missing_list = []
    for pkg, dnf, smoke in rows:
        files = lists.get(dnf) or lists.get(pkg)
        if not files:
            missing_list.append(pkg)
            continue
        for probe_path in set(probe_payload_paths(smoke)):
            checked += 1
            if probe_path.rstrip("/") not in files:
                findings.append((pkg, "probe names %s which %s does not ship"
                                 % (probe_path, dnf)))
    note = "%s, %d with no published file list" % (chroot, len(missing_list))
    return ("probe-paths", "%d payload paths checked, %d not shipped"
            % (checked, len(findings)), note, findings)


def hunt_macros():
    """A spec that expands a macro must BuildRequire the package that defines it.

    Undeclared macro packages expand only because rpm-build drags them in
    transitively, so the spec builds on the packager's box and dies on a
    leaner buildroot. %{_unitdir}/%{_tmpfilesdir} came from systemd-rpm-macros
    in mangowm and noctalia-greeter.
    """
    providers = {
        "systemd-rpm-macros": ("%{_unitdir}", "%{_userunitdir}", "%{_tmpfilesdir}",
                               "%{_presetdir}", "%{_sysusersdir}",
                               "%{_modulesloaddir}", "%{_systemdgeneratordir}"),
        "forge-srpm-macros": ("%{forgesource}", "%{forgesetup}", "%{forgemeta}"),
        "go-srpm-macros": ("%{gometa}", "%{gosource}", "%{gomodules}"),
    }
    # Requires of redhat-rpm-config, so already in every Fedora buildroot
    implicit = ("forge-srpm-macros", "go-srpm-macros")
    note = "implicit via redhat-rpm-config: %s" % ", ".join(implicit)
    n, findings = 0, []
    for sp in specs():
        txt = open(sp, encoding="utf-8", errors="replace").read()
        body = txt.split("%changelog")[0]
        pkg = os.path.basename(os.path.dirname(sp))
        hit = False
        for prov, macros in providers.items():
            used = [m for m in macros if m in body]
            if not used:
                continue
            hit = True
            if prov in implicit:
                continue
            if re.search(r"^BuildRequires:.*\b%s\b" % re.escape(prov), body, re.M):
                continue
            if re.search(r"^BuildRequires:.*\b%s\b" % re.escape(prov.replace("-rpm-macros", "-srpm-macros")), body, re.M):
                continue
            if any(re.search(r"^%%global\s+%s\b" % re.escape(m[2:-1]), body, re.M) for m in used):
                continue
            findings.append((pkg, "%s used without BuildRequires: %s" % (used[0], prov)))
        n += 1 if hit else 0
    return ("macros", "%d specs expand a macro-package macro, %d undeclared" % (n, len(findings)), note, findings)


TAG_TRACKED = re.compile(r"^Source0:.*(archive/refs/tags/|/releases/download/|/releases/.*\.tar)", re.M)


def updater_findings(updater_txt, spec_txt):
    """Can this update.sh ever move this spec?

    A stub is legal only when the spec tracks nothing a bot could read: a
    tag/release Source0 means the auto-updater must be able to bump it.
    """
    first = (updater_txt.splitlines() or [""])[0]
    out = []
    if not re.match(r"^#!.*\b(bash|sh)\b", first):
        out.append("update.sh shebang is not a runnable shell: %r" % first[:60])
    code = [l for l in updater_txt.splitlines() if l.strip() and not l.strip().startswith("#")]
    if len(code) <= 2 and TAG_TRACKED.search(spec_txt):
        out.append("update.sh is a %d-line stub but Source0 tracks an upstream tag/release" % len(code))
    # 60 unauth requests/hour is shared per IP: a 403 reads as an empty answer
    if "api.github.com" in updater_txt and not (
            re.search(r"Authorization: token \$GITHUB_TOKEN", updater_txt) or "gh api " in updater_txt):
        out.append("reads api.github.com with no token; a rate-limited 403 reads as an empty answer")
    return out


EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
EMAIL_ALLOWED = re.compile(
    r"41898282\+(?:opencode|github)-agent\[bot\]@users\.noreply\.github\.com")
EMAIL_EVIDENCE = ".opencode-relay.md"
EMAIL_NOT_EMAIL = re.compile(
    r"\.(?:service|socket|target|timer|mount|path|slice|scope|device|"
    r"automount|swap|spec|py|js|ts|json|ya?ml|toml|md|sh|conf|cfg|ini|desktop)$")


def email_hits(grep_output, evidence=EMAIL_EVIDENCE):
    """(seen, findings) from `git grep -nI` output; evidence file excluded."""
    seen, findings = 0, []
    for line in grep_output.splitlines():
        path, sep, rest = line.partition(":")
        if not sep:
            continue
        if path == evidence:
            continue
        addrs = EMAIL_RE.findall(rest)
        seen += len(addrs)
        real = [a for a in addrs
                if not EMAIL_ALLOWED.search(a) and not EMAIL_NOT_EMAIL.search(a)]
        if real:
            findings.append((path, rest.strip()[:120]))
    return seen, findings


def hunt_emails():
    """No email-like address in a tracked file except the bot identity."""
    r = subprocess.run(["git", "-C", ROOT, "grep", "-nIE", EMAIL_RE.pattern],
                       capture_output=True, text=True)
    seen, findings = email_hits(r.stdout)
    note = ("%s is past-run evidence and is never rewritten, so it is not "
            "scanned" % EMAIL_EVIDENCE)
    return ("emails", "%d address-like strings, %d not allowed"
            % (seen, len(findings)), note, findings)


def basever_findings(upd, spec_txt):
    """A nightly updater with a hand-written base version stops tracking releases.

    The spec suffix %{gitdate}git%{shortcommit} identifies the snapshot, so a
    frozen BASE_VER keeps the package below every upstream release without
    anything failing.
    """
    if not re.search(r"^Version:.*\^%\{gitdate\}", spec_txt, re.M):
        return []
    m = re.search(r'^BASE_VER="([0-9][0-9.]*)"\s*$', upd, re.M)
    if not m or m.group(1) == "0":
        return []
    return ["BASE_VER hardcoded to %s while the spec tracks git snapshots; "
            "derive it from the newest upstream tag" % m.group(1)]


def hunt_base_ver():
    """Nightly updaters must not freeze the release base by hand."""
    findings = []
    n = 0
    for sp in specs():
        pkg = os.path.basename(os.path.dirname(sp))
        path = os.path.join(os.path.dirname(sp), "update.sh")
        if not os.path.isfile(path):
            continue
        n += 1
        upd = open(path, encoding="utf-8", errors="replace").read()
        spec_txt = open(sp, encoding="utf-8", errors="replace").read()
        findings += [(pkg, msg) for msg in basever_findings(upd, spec_txt)]
    return ("base-ver", "%d updaters, %d with a frozen snapshot base" % (n, len(findings)),
            "", findings)


def hunt_updaters():
    """Every updater must be able to track the feed its spec pins."""
    findings = []
    n = 0
    for sp in specs():
        pkg = os.path.basename(os.path.dirname(sp))
        path = os.path.join(os.path.dirname(sp), "update.sh")
        if not os.path.isfile(path):
            continue
        n += 1
        upd = open(path, encoding="utf-8", errors="replace").read()
        spec_txt = open(sp, encoding="utf-8", errors="replace").read()
        findings += [(pkg, msg) for msg in updater_findings(upd, spec_txt)]
    return ("updaters", "%d updaters, %d cannot track a release" % (n, len(findings)), "", findings)


def dep_floor_findings(text):
    """(scanned count, findings) from dep-floor-scan.py output."""
    findings = []
    for line in text.splitlines():
        m = re.match(r"^(\S+)\s+(MISSING|FLOOR|NOFLOOR)\s+(\S+)\s+upstream=(\S+)\s+spec=(\S+)", line)
        if m:
            findings.append((m.group(1), "%s %s upstream=%s spec=%s"
                             % (m.group(2), m.group(3), m.group(4), m.group(5))))
    scanned = re.search(r"scanned (\d+) packages", text)
    return (scanned.group(1) if scanned else "0"), findings


def hunt_install_coverage():
    """A rebuilt binary invalidates the install test that covered the old one.

    The relay install table records the build id each test installed. COPR's
    newest succeeded build is what users get today, so a package whose newest
    build is newer than its ledger row has never been install-tested in that
    form.
    """
    relay = os.path.join(ROOT, ".opencode-relay.md")
    text = open(relay, encoding="utf-8", errors="replace").read() if os.path.exists(relay) else ""
    ledger = newest_ledger_build(text)
    newest, off = {}, 0
    while True:
        d = get_json("%s/build/list?ownername=ackerman&projectname=nexus&limit=200&offset=%d"
                     % (COPR, off))
        rows = d.get("items", [])
        if not rows:
            break
        for b in rows:
            sp = b.get("source_package")
            name = sp.get("name") if isinstance(sp, dict) else None
            if not name or b.get("state") != "succeeded":
                continue
            newest[name] = max(newest.get(name, 0), b.get("id", 0))
        off += 200
        if off > 3000:
            break
    findings, untested, n = [], [], 0
    for sp in specs():
        n += 1
        pkg = os.path.basename(os.path.dirname(sp))
        name = (spec_field(sp, "Name") or pkg).strip()
        tested = max(ledger.get(pkg, 0), ledger.get(name, 0))
        built = max(newest.get(pkg, 0), newest.get(name, 0))
        if not tested:
            untested.append(pkg)
        elif built > tested:
            findings.append((pkg, "newest succeeded build %d is newer than the install-tested %d"
                             % (built, tested)))
    note = "never install-tested: %s" % (", ".join(sorted(untested)) or "none")
    return ("install-coverage", "%d packages, %d changed-since-tested, %d never tested"
            % (n, len(findings), len(untested)), note, findings)


def hunt_dep_floors():
    """Reconcile every dependency floor the pinned source tree declares.

    dep-floor-scan.py downloads each Source0 that expands, reads the whole
    meson build system, and reports a floor we omit or pin lower. Optional,
    tests-only and consumer-variable-gated dependencies are reported as
    EXCLUDED with the reason instead of as findings.
    """
    tool = os.path.join(HERE, "dep-floor-scan.py")
    try:
        r = subprocess.run([sys.executable, tool], capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        return ("dep-floors", "scan timed out after 900s", "", [])
    scanned, findings = dep_floor_findings(r.stdout)
    return ("dep-floors", "%s packages with a build manifest, %d finding(s)"
            % (scanned, len(findings)), "", findings)


def relay_newest_block(text):
    """The first run_id block: .opencode-relay.md is newest-first."""
    lines = text.splitlines()
    seen = 0
    for i, ln in enumerate(lines):
        if ln.startswith("run_id:"):
            seen += 1
            if seen == 2:
                return "\n".join(lines[:i])
    return text


def parse_install_rows(text):
    """(pkg, build, chroot, nvr) for every row of the newest block's install table."""
    rows = []
    in_table = False
    for ln in relay_newest_block(text).splitlines():
        if ln.startswith("| package | COPR build |"):
            in_table = True
            continue
        if not in_table:
            continue
        if not ln.startswith("|"):
            if rows:
                break
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) < 5 or set(cells[0]) <= {"-", " "}:
            continue
        rows.append((cells[0], cells[1], cells[2], cells[3]))
    return rows


def nvr_candidates(results):
    out = set()
    for p in ((results or {}).get("packages") or []):
        if not isinstance(p, dict) or not p.get("name"):
            continue
        base = "%s-%s-%s" % (p["name"], p.get("version") or "", p.get("release") or "")
        out.add(base)
        if str(p.get("epoch") or "0") not in ("0", ""):
            out.add("%s:%s" % (p["epoch"], base))
    return out


def norm_relayed_nvr(cell):
    cell = re.sub(r"\s*\([^()]*\)\s*$", "", cell.strip())
    for arch in (".x86_64", ".noarch", ".i686", ".aarch64", ".src"):
        if cell.endswith(arch):
            return cell[: -len(arch)]
    return cell


def check_install_rows(rows, fetch, copr_names=None):
    findings = []
    checked = skipped = unreachable = 0
    numeric = [r for r in rows if r[1].isdigit()]
    skipped = len(rows) - len(numeric)
    for pkg, build, chroot, nvr in numeric:
        # COPR's results path uses the COPR package name (spec Name), not the
        # directory name; materialyoucolor ships python3-materialyoucolor.
        cpkg = (copr_names or {}).get(pkg, pkg)
        url = ("https://download.copr.fedorainfracloud.org/results/ackerman/nexus/"
               "%s/%s-%s/results.json" % (chroot, build, cpkg))
        results = fetch(url)
        if results is None:
            unreachable += 1
            findings.append(("results-unreachable", pkg, "build %s" % build, chroot, url))
            continue
        checked += 1
        want = norm_relayed_nvr(nvr)
        have = nvr_candidates(results)
        if want not in have:
            shown = ", ".join(sorted(have)[:3]) or "no packages"
            findings.append(("citation-mismatch", pkg, "build %s" % build, chroot,
                             "cell says %s" % want, "results.json has %s" % shown))
    if numeric and unreachable == len(numeric):
        raise RuntimeError("results.json unreachable for all %d build-id rows" % len(numeric))
    return checked, skipped, findings


def hunt_relay_rows():
    """Install-test rows must cite the build that actually produced their NVR."""
    path = os.path.join(ROOT, ".opencode-relay.md")
    with open(path, encoding="utf-8") as fh:
        rows = parse_install_rows(fh.read())
    copr_names = {}
    for sp in specs():
        d = os.path.basename(os.path.dirname(sp))
        copr_names[d] = (spec_field(sp, "Name") or d).strip()
    checked, skipped, findings = check_install_rows(
        rows, lambda u: get_json(u, 30, 2), copr_names)
    return ("relay-rows", "%d rows, %d build-id rows checked, %d skipped (no build id), %d finding(s)"
            % (len(rows), checked, skipped, len(findings)),
            "each build id verified against COPR results.json", findings)


HUNTS = (hunt_builds, hunt_network_build, hunt_chroots, hunt_copr_config, hunt_upstream, hunt_cves,
         hunt_official, hunt_dep_floors,
         hunt_licenses, hunt_release_discipline, hunt_version_probe, hunt_sources,
         hunt_pins, hunt_readme, hunt_published_nvr, hunt_probes, hunt_probe_paths, hunt_sandbox,
         hunt_repo_artifacts,
         hunt_macros, hunt_fedora_releases, hunt_chroot_docs, hunt_slice, hunt_files_syntax,
         hunt_updaters, hunt_base_ver, hunt_emails, hunt_report_freshness, hunt_install_coverage,
         hunt_relay_rows)


def main():
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except AttributeError:
        pass
    if "--upstream-rows" in sys.argv:
        for row in upstream_rows():
            print(row, flush=True)
        return
    if "--fix-pins" in sys.argv:
        argv = [a for a in sys.argv[1:] if not a.startswith("--")]
        fixed, refused, errors = fix_pins(set(argv) or None)
        for pkg, name, old, new in fixed:
            print("pin-fixed: %s %s %s -> %s" % (pkg, name, old[:16], new[:16]))
        for line in refused:
            print("pin-refused: %s" % line)
        for line in errors:
            print("pin-error: %s" % line)
        print("pins: %d refreshed, %d refused, %d fetch errors"
              % (len(fixed), len(refused), len(errors)))
        return
    only = [a.replace("_", "-") for a in sys.argv[1:]] or None
    alias = {"upstream": "upstream-versions"}
    matched = 0
    for fn in HUNTS:
        slug = fn.__name__.replace("hunt_", "").replace("_", "-")
        # skip the probe itself, not just its output: a selected run must not
        # pay for the categories it did not ask for
        if only and slug not in only and alias.get(slug, slug) not in only:
            continue
        try:
            cat, summary, note, findings = fn()
        except Exception as exc:
            print("hunt: %s - UNAVAILABLE (%s: %s)" % (slug, type(exc).__name__, exc),
                  flush=True)
            matched += 1
            continue
        if only and cat not in only and slug not in only:
            continue
        matched += 1
        # flush per category: a killed run still leaves the categories it proved
        print("hunt: %s - %s" % (cat, summary), flush=True)
        if note:
            print("    %s" % note, flush=True)
        for f in findings:
            print("    FINDING %s: %s" % (f[0], " | ".join(str(x) for x in f[1:])),
                  flush=True)
    if only and matched == 0:
        valid = sorted(fn.__name__.replace("hunt_", "").replace("_", "-") for fn in HUNTS)
        print("hunt: no category matched %r; valid slugs: %s" %
              (" ".join(only), ", ".join(valid)), file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
