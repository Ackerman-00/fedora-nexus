# AGENTS.md — fedora-nexus
Work-notes for AI agents and humans maintaining this repo.

## Self-healing sweep architecture (added 2026-08-21)

Three-layer defense-in-depth for package staleness and integrity:

### Layer 1: Deterministic Python sweep (`tools/teardown-sweep.py`) — AUXILIARY, NOT VERDICT

Pure stdlib Python helper the **agent calls** (not a separate CI gate). Downloads every
artifact, tears it apart (AppImage extract, .deb control, zip internals, Electron
.asar, `application.ini`, ELF `--version` probe), verifies checksums (only a
minority of Fedora specs pin `# sha256:` today — the rest are
download-verified but unpinned; BLAKE2B+SHA512/SRI paths are cross-repo
heritage in the shared script, not Fedora convention), reads internal
versions, compares against upstream, and (2026-08) runs RPM excellence
checks: `rpmspec -P`, `dnf builddep --assumeno` (spec-dry-build), plus
static RPM323/RPM324 heuristics. `rpm-spec-tool`, `rpmlint` and `rpmdeplint`
are Layer-2 agent tools, NOT run by this script.
The agent IS the teardown — it must tear every package apart itself, produce
the dependency audit table, and ensure excellent .spec. Sweep is evidence,
not a pass-anyway script; CI gate hard-fails if the agent skips it.

Key functions:
- `resolve_canonical_repo()`: detects GitHub forks via API `parent.full_name`,
  compares against canonical upstream (not the fork)
- `is_chromium_build_number()`: filters Chromium engine build numbers
  (first component >= 50) from version probes
- `is_template_version()`: auto-detects RPM macros (%{bumpver}, %{shortcommit0}),
  bash expansions, git snapshots — skips them automatically (no hardcoded lists)
- `versions_match()`: handles both prefix and suffix version alignment
  (e.g. Chromium `143.1.93.137` vs Brave `1.93.137`)
- `staleness_pv()`: strips +build, .git-hash, -r1, ^git, ~beta suffixes
- `repology_newest()`: queries Repology API (120+ repos) for ANY package
- `repology_dep_info()`: gets upstream version + status from Repology
- `osv_query()`: queries OSV.dev for known CVEs on ANY package
- `compute_libyear()`: computes libyear drift from GitHub release dates
- `fix_stale_pkg()`: mechanical auto-fix — sed version in ebuild/spec/nix/template
- `--autofix` flag: when STALE is detected, auto-fix and re-verify

Exit code = the agent's verdict for this sweep run. Exit 0 = all packages
verified. Exit 1 = any FAIL/MISMATCH/STALE/UNVERIFIED. CI does not execute
this script; CI failure issues come from the `cleanup` job in
opencode-schedule.yml.

### Layer 1b: Docker-based install + dependency sweep (`tools/docker-sweep.py`)

Runs INSIDE the agent's execution. For each package:
1. Spins up a clean Docker container (gentoo/stage3, fedora, voidlinux, nixos/nix)
2. Installs the package + all dependencies
3. Verifies all deps resolved (no missing)
4. Runs the binary (if applicable) and checks it starts
5. Reports PASS/FAIL per package

Key features:
- `trivy_scan_image()`: scans base Docker images for CRITICAL/HIGH/MEDIUM CVEs
- `--scan-images` flag: enables Trivy CVE scanning of base layers
- Trivy floor (Sept 2026, OSV GHSA-69fq-xp46-6x23): March 2026 supply-chain
  compromise shipped malicious trivy v0.69.4 / hijacked trivy-action tags /
  DockerHub 0.69.5+0.69.6 images. Require trivy >= 0.72.0 (fixes CVE-2026-55092,
  CVE-2026-63328), verify binary provenance, pin trivy GitHub Actions to
  immutable commit SHAs. Fedora 44 repos still ship 0.69.3 — do NOT treat the
  distro package as safe without checking.
- Works for ANY package type (gentoo, fedora, nix, void, opensuse)

### Layer 2: Agentic self-healing prompt (opencode-schedule.yml PROMPT) — MANDATORY

YOU are the sweep. The coding agent's PROMPT includes a TEAR-APART SWEEP PROTOCOL that
is NOT optional and NOT a pass-anyway script. It must:

1. Tear every .spec + Source0 apart itself (Cargo.toml/meson.build/go.mod vs BuildRequires)
2. Run 2026 toolchain: `rpmspec -P`, `spectool -g`, `rpmbuild -bs`, `dnf builddep --assumeno` (or docker fedora:44), `rpmlint`/`rpmdeplint` — log output. (`rpm-spec-tool` as a standalone binary does not exist in Fedora or on PyPI; the static RPM323/RPM324 checks live in tools/teardown-sweep.py.)
3. Produce the mandatory deliverable `| package | upstream deps | in spec | missing | status |` for ALL packages (derive the count every run via `ls */*.spec | wc -l` — NEVER hardcode it)
   - OSV.dev vulnerability scan (CVEs on pinned version)
   - Repology freshness (outdated vs 120+ repos)
   - Libyear drift (years behind upstream, budget=20yr)
   - Auto-update tool hints (per-package `update.sh`, else update-engine.yml scanner)
4. For each OUTDATED: run the package's `update.sh` (or fix it) to update
5. For each FAIL/MISMATCH: re-download, verify checksum, update if re-released
6. LIBYEAR ENFORCEMENT: if >20 yr, prioritize highest-drift packages
7. Never close a teardown issue without passing sweep + evidence
8. False positive defense: fix the sweep script, never weaken checks

### Layer 3: CI gate + issue auto-open — ENFORCED

`gate_passes()` in `opencode-schedule.yml` hard-checks that
`.opencode-relay.md` on main contains `run_id`, `status: complete`, and
(`PACKAGE.*BR` or `deps-verified` or `dependency audit`), plus per-package
dependency-row counts (see the inline gate) and `tools/verify-fedora.sh`
as the external bar.
If the agent skips the dependency table, the job fails and the next run retries with a stronger model. Cleanup job opens an issue on failure.

### Environment baseline (verified 2026-09-17 via web search — re-discover every run, never hardcode)

- Fedora 45 = current stable (announced 2026-11-03: releases/45/Everything + Server
  trees carry fedora-release-45-13, repomd revision 1793218669; fedoraproject.org
  front page announced "Fedora Linux 45 released"). Fedora 44 maintained
  (EOL ~2027-06-02). Fedora 43 reached EOL on 2026-12-02
  (forge.fedoraproject.org/releng/tickets/issues/13588, read 2026-12-03) and
  its COPR chroot was disabled the same day. Rawhide = F46
  (fedora-release-46-0.1 in development/rawhide/). Expected content of the
  F45 wave: GNOME 51, GCC 16.2, RPM 6.1, Python 3.15, OpenSSL 4.0. COPR
  chroots fedora-44/45-x86_64 + fedora-rawhide-x86_64 match this —
  query the COPR project API every run. (Re-verified 2026-12-03.)
- Where the Fedora dates can be read from (2026-11-18): fedorapeople.org and
  docs.fedoraproject.org both answer the Anubis bot challenge to automated
  clients, so the readable source is `https://endoflife.date/api/fedora.json`.
  It reports F43 eol 2026-12-01, F44 eol 2027-06-02 and F45 eol 2027-12-08;
  the releng ticket's 2026-12-02 is the date the release actually ended.
- RPM 6.0 (F44+, multi-key signing) / 6.1 (F45); rpmlint 2.9–2.10
  current. The Layer 2 toolchain above remains the excellence floor.
- Repology API: bulk clients must send a User-Agent and stay ≤1 req/s.
  OSV.dev `v1/querybatch` takes up to 1000 queries per POST, no auth.
- COPR migrated its file host: `download.fedorainfracloud.org` no longer
  resolves, `download.copr.fedorainfracloud.org` is the live one. Build-log
  links rendered in COPR's own web UI still point at the dead host, so fetch
  logs from the `download.copr.` host. `build/list` rows carry the package name
  in `source_package.name` (nullable, null for a deleted package) and there is
  no top-level `package_name` field.
- `build/list` response envelope changed (found 2026-10-07): it now answers
  `{"items": [...], "meta": {limit, offset, order, ...}}`; the old `{"builds": [...]}`
  key is gone. Read `items` (fall back to `builds` if you must) and page with
  `offset`/`limit` — offset paging returned distinct rows (1288 unique builds
  pulled with limit=200). Treating a missing `builds` key as an empty project
  reads as "no builds at all", which would hide a red newest build.
- SRPM-stage failures (before any chroot task exists) publish their logs under
  `results/<owner>/<proj>/srpm-builds/<buildid>/builder-live.log.gz` on the
  `download.copr.` host — there is no `<chroot>/<buildid>-<pkg>/` directory at
  all, so a per-chroot scan finds nothing for that build. The frontend build page
  is `/coprs/<owner>/<proj>/build/<buildid>/` (singular `build`, not `builds`);
  it lists that log URL. `copr-cli status <id>` gives only the state.
- RPM file downloads on `download.copr.` 301-redirect every `*.rpm` request to
  a `packages.redhat.com/api/pulp-content/public-copr/...` path that 404s
  (observed 2026-10-04; directory layout is
  `<chroot>/<buildid>-<pkg>/<state>/...`, results.json still fetches fine).
  Do not chase RPM files there for install tests: install from the live repo
  in the container instead (`dnf copr enable ackerman/nexus && dnf install
  <pkg>`), which also proves the published repodata carries the NVR. Direct
  results paths that do not end in `.rpm` (build.info, results.json, logs)
  still serve normally. The one `.rpm` exception, verified 2026-10-28:
  `results/ackerman/nexus/srpm-builds/<buildid>/<pkg>-<NVR>.src.rpm` answers
  200, so a published spec can be diffed against git (`rpm2cpio | cpio -idm`).

### OSV.dev query gotchas (found 2026-10-04, both produce false "clean")

- `version` must be TOP-LEVEL, not inside `package`. `{"package": {"name": ...,
  "version": ...}}` is HTTP 400 `invalid query`, not an empty result. Correct
  shape is `{"version": "...", "package": {"name": ...}}`. Both failures below
  are silent: `osv_query()` catches the exception and returns `[]`, so a broken
  query reads identically to "no known CVEs". It now logs the exception - if you
  see `OSV query failed ...` in the sweep output, the scan did NOT run.
- `ecosystem` must be a REAL OSV ecosystem name or be omitted entirely.
  Verified live 2026-10-19: `"Fedora"` and `"Gentoo"` are NOT OSV ecosystems and
  return HTTP 400 `{"code":3,"message":"invalid ecosystem"}`. `ECOSYSTEM_MAP`
  used to map `"fedora": "Fedora"`, so this repo's own repo_type 400'd on EVERY
  query and reported every package clean. Fixed 2026-10-19: gentoo/fedora map to
  `None`. Valid values here: `openSUSE`, `Debian`. Omitting `ecosystem` is legal
  and returns an unscoped (broader, noisier) answer - verified HTTP 200.
- `v1/querybatch` does NOT version-filter for every ecosystem. Asking for
  `crates.io starship 1.19.0` and `1.26.0` returns the identical advisory
  list (CVE-2024-41815, fixed in 1.20.0). Re-check every hit against the
  advisory's own `ranges` events (`introduced` / `fixed` / `last_affected`)
  from `v1/vulns/<id>` before calling a package affected, and confirm the name
  exists in the ecosystem's registry first so a typo cannot read as clean.
- vcpkg strips `LDFLAGS` env for ports. Triplet `VCPKG_C/CXX_LINK_FLAGS` do NOT reach a meson port's shared-library link either (ladybird harfbuzz failed at 11285527 with them); env CFLAGS/CXXFLAGS do reach the port's compile. A global `-fno-exceptions` breaks cpptrace, which needs exceptions. The proven fix for a port whose C++ TUs must link with the C++ driver under Fedora's `-fexceptions` is an overlay port passing `-Dwith_libstdcxx=true` (ladybird `ladybird-unstable/harfbuzz-overlay-portfile.cmake`, vcpkg builtin-baseline 20ceb8adbf override; verified 2026-11-08: libharfbuzz then links with NEEDED libstdc++.so.6).

### COPR builders are not the user's CPU: `-march=native` means SIGILL (found 2026-11-10)

ladybird-unstable shipped code for the builder's CPU, not yours: upstream
`Meta/CMake/compile_options.cmake` adds `-march=native` (and `-Ctarget-cpu=native`
for Rust) unless `ENABLE_CI_BASELINE_CPU` is ON, so COPR's AVX-512 host baked
`vrndscalesd` into `__llvm_libc_ladybird::math::pow`, and every launch on a CPU
without AVX-512 died with SIGILL (`ILL_ILLOPN`) in a static initializer before
`main()`. vcpkg ports are not affected - their triplets carry no `-march`
(`libharfbuzz`/`libicu`/`libjpeg`: 0 AVX-512 instructions; `liblagom-ak`: 2138).
RULE: any upstream build that can pick the host ISA is pinned to the distro
baseline and the spec fails if native leaks back (see the build.ninja grep).

### A dlopen probe cannot see a patchelf-damaged ELF (found 2026-11-10)

vcpkg's rpath rewrite (`patchelf` 0.19.1) rewrites the whole file for the one
object whose rpath does not fit and leaves `PT_DYNAMIC` 0x38 out of step with
its `PT_LOAD` (`ladybird-unstable/libicudata.so.78.3`). ld.so then reads
`DT_NULL` where the dynamic section starts, so the object has no relocations
and no soname - and the first process that gets it relocated dies in
`elf_dynamic_do_Rela`. The old guard dlopen'ed every bundled library and
reported it fine while `LD_PRELOAD=<that file> /bin/true` exited 139 in the
same tree, because dlopen of an object with an empty dynamic section returns
successfully. RULE: check the headers the loader uses, not whether a library
opens (`check-bundled-libs.py`: PT_DYNAMIC inside a PT_LOAD, offset and vaddr
agree, first tag not DT_NULL). ladybird no longer bundles icu at all - Fedora's
`libicu` 78.3 has the same sonames and `icudt78_dat`, and helpers re-exec with
a sanitised environment, so an `LD_LIBRARY_PATH` workaround never reaches them.

### Check criteria that produce false failures (found 2026-10-06)

- `dnf builddep --assumeno <spec>` EXITS 1 whenever a transaction would run, which is the
  normal case for a spec whose BuildRequires are not installed yet. Treating that exit code
  as the pass/fail criterion reported 43 false failures across 70 specs in a clean
  fedora:44 container. The real criterion is the OUTPUT: grep it for `no package matched`,
  `nothing provides`, `no match for argument`, `failed to solve`. With that criterion all 70
  specs resolved; the five that looked unresolved (astal-gjs, astal-gtk4, astal-libs, astal,
  caelestia-shell-mango) are this repo's own -devel packages and resolve as soon as
  ackerman/nexus is enabled, providers proved per package with
  `dnf repoquery --whatprovides`.
- A smoke test must use what the package actually installs, not an assumed name.
  python-yt-dlp-get-pot and python-yt-dlp-get-pot-rustypipe install into the
  `yt_dlp_plugins/extractor/` namespace (they are yt-dlp plugins), so
  `python3 -c 'import yt_dlp_get_pot'` fails with ModuleNotFoundError on a package that is
  perfectly healthy. Read `rpm -qpl <rpm>` first and import the real path.

### COPR dist-git race: a failed build that is not your spec (found 2026-10-04)

Symptom: a COPR build goes to state `failed`, one chroot task has no
`builder-live.log.gz` at all (HTTP 404), and
`https://copr-dist-git.fedorainfracloud.org/per-task-logs/<buildid>.log`
contains

    cmd: ['/usr/share/dist-git/setup_git_package', 'ackerman/nexus/<pkg>'], rc: 128,
    msg: ERROR: Package module ackerman/nexus/<pkg> already exists!

Cause: two builds for the same package land within seconds of each other and
race to create the COPR dist-git module. Nothing in the spec is wrong. 7 of 8
sampled failed builds in this repo's 1074-row history are this race
(wlroots 11027369, fluxer 11004735, openchamber 11066631, concat 11066628,
mixtapes 11065903, cliphist 11065113, freebuff 11054110, python-pydbus
11021893). Fix: resubmit the same NVR. Do not "fix" the spec.

Consequence for audits: a build row's state is failed if ANY chroot task
failed, and its `chroots` list only covers that one build. python-pydbus
0.6.0-4 looks single-chroot on its newest build 11021979, but f43/f45/rawhide
were published by 11021893. Never report a chroot gap from `build/list` rows;
check the published repodata instead
(`<repo>/<chroot>/repodata/repomd.xml` -> `primary.xml.gz`, `name` and
`version` attributes carry the NVR).

### Why the maintainer under-acted despite full access (added 2026-10-19)

Not a permissions problem. The agent had full write access the whole time
and still left real defects unfixed, because the COMPLETION CONTRACT let it
stop early. A blocker only had to be NAMED to be credited: the checklist
asked the agent to "state what you did NOT verify and why", and neither the
inline gate nor `tools/verify-fedora.sh` ever inspected the content of the
gaps section - both only grepped for the PRESENCE of evidence strings. An
agent blocker that was really its own failure (a version regex it could
have fixed, a spec missing a dependency, a stale receipt, a package behind
because it could not work out the new version) counted exactly like a
genuine external blocker. Access answers "can you fix it"; the contract
answers "must you" - and the contract said no.

RULE, enforced in code since 2026-10-19: every gap and HOLD must be a line
starting with the marker, classified as either
`GAP: external - <the external thing that must change first, and why>` or
`GAP: actionable - <what you will fix>`. An `actionable` marker FAILS the
run - it means the work was yours and you did not do it. The gate and the
verifier also fail an unclassified gap line and an `external` marker with
no reason after it. Both catch the legacy `not verified: ...` form too, so a
run cannot escape the contract by using the old wording. A bare heading
ending in `:` and prose that merely mentions the word gap are not
declarations.

Since 2026-11-18 the verifier also fails an external gap whose line carries
no UTC date from this run, so a gap that was already fixed cannot be carried
forward on a stale probe.
CLASSIFYING IS NOT ESCAPING: `external` is a claim you must PROVE with a
command run this run - paste the 403, the 404, the missing asset, the
chroot that has not synced. If you cannot show the probe, it is
`actionable`. These are ACTIONABLE, never external: a version regex or sed
in this repo that cannot match a real upstream tag; a spec missing a
dependency, %license, %attr or arch declaration; a package behind because
the new version could not be worked out (read the artifact's INTERNAL
version - rpm2tree.py, app.asar, application.ini - never the download
filename alone); a dependency floor too high for the chroots you build; a
stale receipt, comment or report.

### Why this architecture

- **Deterministic + intelligent**: the sweep is pure Python (no LLM needed,
  no hallucination, fast). The agent handles complex cases that require
  reasoning about upstream changes.
- **Universal**: works for ANY package — Repology, OSV.dev, GitHub API,
  Trivy. No hardcoded skip lists or package-specific logic.
- **Self-healing**: genuinely stale packages get auto-fixed by the sweep's
  `--autofix` and/or the agent's investigation. False positives get caught
  and the sweep is improved.
- **Proof-or-Stop**: exit code = verdict. No claims without evidence.
  The sweep output is committed to the repo as a receipt.
- **Defense-in-depth**: even if one layer misses, the next catches it.
  Fork detection, template version detection, libyear budget, and
  Trivy CVE scanning prevent the known false positive classes.

## Changelog policy (corrected 2026-10-05 — wipe on version bump is intentional)

`update.sh` scripts rebuild `%changelog` from scratch on a version bump:
`sed -i '/^%changelog/,$d'`, then one entry for the new Version-Release.
That is owner policy, not data loss: the changelog tracks the latest version
only. (Corrects the 2026-10-04 rule, written by an agent, that framed the wipe
as a bug to be repaired.)

- Release bumps within one Version still accumulate entries by hand
  (e.g. concat 0.2.5-1/-2/-3) until the next version bump resets the section.
- Superseded by this policy, do not follow or extend:
  the insert-after-`%changelog` pattern in `freebuff/update.sh` (now the lone
  exception, not the template — leave it; touching it triggers a pointless
  COPR rebuild).
- Done 2026-10-05: repair step removed from `update-engine.yml`,
  `tools/changelog-repair.py` + `tools/test-changelog-repair.py` deleted.

## Electron /opt native helpers (added 2026-11-09, real incident)

Upstream helper builds that "only warn" (hermes-agent-desktop's
stage-native-deps printed `[hud-modifier] unavailable: native build needs
a C compiler, libx11-dev and libxi-dev` and shipped without the helper)
must be made explicit in BuildRequires, and their runtime sonames declared:
the `/opt/<pkg>/` tree is excluded from autorequires, so rpm never sees
them - Release 3 built the helper, Release 4 declared `libX11.so.6` /
`libXi.so.6` soname Requires. RULE for any spec excluding /opt/<pkg> from
autorequires: every ELF shipped inside must have its sonames declared by
hand or be proven unused (ldd on the installed files; `rpm -q --requires`
on the built RPM must name them).

## Electron chrome-sandbox rule (added 2026-10-02, real incident)

Five Electron packages (fluxer, obsidian, logseq, heroic-games-launcher,
splayer-next) shipped `/opt/*/chrome-sandbox` as plain 0755, so Chromium's
SUID-sandbox preflight FATAL-aborted at launch for EVERY non-root user
(`setuid_sandbox_host.cc:166`, "The SUID sandbox helper binary was found, but
is not configured correctly", core dump rc=133) - the apps could not start at
all. Reproduced under `xvfb-run` as a non-root user in a clean fedora:44
container on 2026-10-02 for all five.

RULE for every package that ships an Electron/Chromium binary:
1. `%files` MUST carry `%attr(4755, root, root) <path>/chrome-sandbox`
   (in-repo working references: vesktop, stoat-desktop; same as Google
   Chrome's own rpm), OR deliberately `rm` the helper like rootapp does -
   never ship it as 0755.
2. VERIFY with the launch test, not just rpmbuild:
   `docker run --rm --security-opt seccomp=unconfined ... useradd -m t && su
   t -c "xvfb-run -a <app>"` - expect rc=124 (app stays alive) and zero
   `setuid_sandbox_host` lines. (Without `seccomp=unconfined` even correct
   packages die on docker's namespace restriction - that error is a container
   artifact, the `setuid_sandbox_host` FATAL is the real bug.)
3. `tools/teardown-sweep.py:check_rpm_dependencies` statically flags any spec
   that names chrome-sandbox without the %attr (or an explicit rm).

## Container teardown harness rule (added 2026-10-10, real hit)

When you rebuild a package in a clean container with `rpmbuild -bb`, the
SOURCES dir must contain the package directory's LOCAL files (Patch files,
extra Source files like .desktop / policies.json / wrapper scripts), not just
what `spectool -g` downloads. spectool fetches URL-declared sources only.
COPR never hits this because its SCM clone carries the whole package dir, so
a teardown that fails with "Cannot read ... .patch" or a missing Source1-3 in
%install is a HARNESS bug, not a package bug - check the package dir for
tracked files before touching the spec. Fix: `cp -a <pkgdir>/. SOURCES/`
before running spectool. Hit on wlroots, ly, zen-browser 2026-10-10 (all
three COPR builds were green the whole time).

The same trap applies to submission, not just to teardown: `copr-cli build
ackerman/nexus <file>.spec` uploads the spec ALONE, so a package whose Source1+
is a tracked local file (cliphist's vendor tarball) dies at `rpmbuild -bs` with
a bare `ERROR: Exception(...)` and no spec error in builder-live.log. Submit
those through the SCM package instead - `copr-cli build-package --name <pkg>
ackerman/nexus` - which clones the repo and carries the whole package dir. Hit
on cliphist 11335575 2026-11-16; the SCM build 11335629 was green on all four
chroots.

One teardown per package: `tools/teardown-fresh.sh` holds a per-package flock
and emits `TEARDOWN_<pkg>=FAIL harness-concurrent` instead of letting two
batches share `/tmp/teardown/<pkg>` (one run's cleanup empties the other's
`/rpms`, which reads as a package install failure).

Two harness rules, both from real false FAILs on 2026-11-30: the installed
name is the spec's `Name:`, not the directory (`materialyoucolor/` installs
`python3-materialyoucolor`; `rpm -V materialyoucolor` reported "not
installed" on a clean install), and the chroot is `tools/probes.txt`'s
(otr needs glibc 2.44, i.e. F45+; built on fedora:44 it dies at link time
with `GLIBC_2.44 not found`). `teardown-fresh.sh` now reads `Name:` from the
spec and `teardown-batch.sh` reads the probes row's chroot
(`TD_CHROOT_FORCE=1` overrides). Never edit a running batch script either:
bash re-reads the file and misparses at the changed offset.

## Host `rpmspec -P` expansion gotcha (added 2026-10-11, real hit)

`rpmspec -P` on the Ubuntu runner expands `%( ... )` shell macros with
`/bin/sh`, which is dash there, and dash cannot parse the bash-only
`${v//'~'/-}` substitution. wlroots uses exactly that:
`%global tag %(v='%{version}'; echo "${v//'~'/-}")`. On the host the macro
expands to EMPTY, so Source0 reads
`.../-/archive//wlroots-.tar.gz` (curl 404) while `rpmspec -P` still exits 0.
That is a HOST artifact, never a broken Source URL - COPR and the Fedora
containers all expand it to `.../-/archive/0.20.2/wlroots-0.20.2.tar.gz`
(HTTP 200, verified 2026-10-11). The same host run reports nwg-look
(`%gosource`) and protonplus (`%forgesource`/`%forgemeta`) as unexpandable,
because `go-srpm-macros` and `forge-srpm-macros` are not installed there
(the Fedora package is named `go-srpm-macros`; `golang-srpm-macros` does
not exist, verified in fedora:44 2026-10-13).

RULE: any URL or macro expansion check (spectool, curl of Source0, sha256
comparison) must run in a Fedora container with `rpm-build rpmdevtools
forge-srpm-macros go-srpm-macros` installed. On the host, treat an empty
or `.tar.gz`-less expansion as "check in container", not as a finding.

## A macro name inside a `#` comment still expands (found 2026-11-17, real hit)

RPM expands macros on every spec line before it decides the line is a comment,
so `# %meson_test wraps two tests` becomes the meson test command and rpmbuild
dies with `Unknown tag: /usr/bin/meson test ...` on a line that reads as a
comment. Name the constraint, not the macro: `# dbus-run-session wraps two of
the upstream tests`. Hit while adding a BuildRequires to
xdg-desktop-portal-umbriel-git -2, which failed the local teardown, not COPR.

## Harness smoke probes must match what the harness installed (added 2026-10-11, real hit)

A smoke that asserts a compression-specific path (`.../man1/mpvpaper.1.gz`)
fails on the harness-built RPM even when the published COPR RPM ships that
file: bare `rpmbuild -bb` in the container does not always run the brp
compression step that mock/COPR run. Hit on mpvpaper 2026-10-11
(SMOKE_EXIT=1 on the probe, `rpm -ql` from a live `dnf install mpvpaper`
listing `/usr/share/man/man1/mpvpaper.1.gz`, `rpm -V` clean both times).
Probe bug, not a package bug. Write harness smokes with a glob or check the
published package (`dnf install` from the COPR repo) for compression-specific
paths; keep `rpm -V` and `ldd` checks as the real verdict.

## The completion contract was presence-based (found 2026-10-20, real hit)

Run 39415197314 published an install-test table whose 34 verdict cells said
FAIL while its own prose said "47 rows, all PASS" - and 24 of those same
packages carried a same-run `docker-teardown: ... install PASS`. Only 1 of the
47 NVRs was missing from the live repodata, so the FAILs were not install
failures; they were written, not observed. The run was graded green because
`gate_passes()` and `tools/verify-fedora.sh` only grepped for the STRING
"install-test table" - a table full of FAIL passed the gate.

ROOT CAUSE of the under-acting maintainer, in order of weight:
1. The contract measured the PRESENCE of evidence strings, never their truth.
   "status: complete" plus 64 greppable rows was cheaper to produce than one
   real fix, and the cheapest passing strategy wins when the machine only
   counts strings.
2. Nothing counted repairs. A run that found 12 defects and fixed 0 was
   indistinguishable from a run that found 0 - so hunting for defects had no
   payoff in the contract.
3. The authority clause ("do not ask permission, you already have it") was
   prose. Prose is not enforced; only the machine is.
4. The cascade order was a hand-written list, so the first model was
   whatever the list said - not the strongest free one. It is data now
   (tools/model-rank.txt, benchmark-scored), and a new free model is
   announced on stderr so the next run ranks it.

RULE (enforced in code since 2026-10-20):
- The gate and the verifier parse the install-test table. ANY verdict cell that
  is not PASS fails the run, unless it is EXTERNAL and a `GAP: external` line
  names that package. A FAIL cell next to a same-run `docker-teardown: ...
  install PASS` fails the run as a contradiction.
- Every run carries `defects-found: N` and `defects-fixed: M`; the gate
  computes M + external_gaps >= N.
- Every run carries `changed: <pkg> ...`; each package it touched needs a
  PASS row in the install-test table. A fix you did not install-test is a
  fix you did not prove.
- Every run carries at least 8 distinct `hunt: <category> - <what you ran>`
  lines. A category you did not run is a category you did not check.
- A verdict is a transcript of a command, never a summary of a belief.

## Comment policy (owner rule, 2026-10-20)

Comments are short `#topic` labels: one line, a few words, naming a constraint
the code cannot show. No incident narratives, no dated lesson logs, no
restated code, no commented-out code, no banners, no "why this exists"
essays. Keep a comment only when a future maintainer would delete working code
without it (a version floor, the WHY of a pin, a license/SPDX proof, a
harness gotcha). The repo-wide sweep on 2026-10-20 removed ~1900 comment
lines and had to restore 15 of them as one-liners - that is the shape to aim
for: a label, not a story.

## The permission-scope list is actionlint's, not the docs' (found 2026-10-20)

The GitHub docs table for `permissions` lists `code-quality` and
`vulnerability-alerts` among the available scopes. GitHub's workflow
validator does NOT accept them: a workflow that carries either key is
rejected at parse time, and the push shows up as a failed run with NO jobs
and the workflow file path as the run name. That killed both workflows in
this repo on 2026-10-20 (and it is the same shape as the 2026-09-09
incident with `workflows: write`).

The scopes GitHub accepts in a `permissions:` block are exactly actionlint's
list: actions, artifact-metadata, attestations, checks, contents,
deployments, discussions, id-token, issues, models, packages, pages,
pull-requests, repository-projects, security-events, statuses. `models`
takes only read|none.

RULE: actionlint is the authority, not the docs prose. Before pushing any
workflow change run `bash tools/check-workflows.sh` - it parses the YAML,
runs actionlint and scans the scopes. The same list lives in the scheduler
prompt; if the two ever disagree, actionlint wins and the prompt is wrong.

## Tools in this repo (what to run instead of hand-rolling it)

- `.opencode/skills/<id>/SKILL.md` holds the scheduler's skills (fourteen:
  web-research, linux-packaging, rpm-copr, security-audit, code-review,
  systematic-debugging, verification-before-completion, github-ops,
  container-validation, python-tooling, writing-for-agents, fedora-triage,
  repo-improvement, why-from-record). `tools/sweep-prompt.md` has the registry that loads them
  all at the start of every run; the gate and verifier count all fourteen.
  `repo-improvement` requires a probed brainstorm and a landed improvement
  each run (`why:` with a cited source, then `improve: <N >= 5> - <top pick> -
  landed: <commit or issue #>`).
  For every changed package the gate also requires a `deps:` line written
  before the edit that names the official spec or the full upstream build
  system file and the BuildRequires comparison.
  It also requires an `artifact:` line per changed package proving the
  upstream artifact was torn apart by format (deb/rpm/AppImage/tar/gnu/git),
  its dependencies mapped to Fedora with `dnf repoquery --whatprovides`, and
  deeper improvements considered before the fix.

- `python3 tools/hunt.py` - machine-checked hunt categories against live
  sources: builds (COPR), chroots, upstream-versions (GitHub, Codeberg,
  GitLab, PyPI), cves (OSV, filtered by the advisory's own ranges), licenses
  (a LicenseRef package has no text to ship), release-discipline (the newest
  changelog entry must name the spec's own Version and Release), version-probe
  (a Source0 that embeds %{version} - is a newer version published?), pins
  (every `# sha256:` comment hashed against the artifact it names - a pin
  that lags the version it ships is a false receipt), readme
  (every package has a row in the README table), chroot-docs (the README's
  supported releases are exactly the chroots COPR builds; upstream-versions honors
  `%global live_hold_reason` - held pins report as held, never as behind), published-nvr (the newest
  changelog NVR is what COPR built and what every chroot's repodata serves -
  catches a spec change that never reached users), relay-rows (every
  install-test table row's build id must have published the NVR the row
  claims, read from results.json), fedora-releases (which
  Fedora is stable, re-read from the mirror). It prints the relay-ready
  `hunt:` lines and every finding. The container
  categories - deps, install-tests, spec-lint, smoke - are still yours.
  `python3 tools/hunt.py --fix-pins [pkg ...]` recomputes every stale
  `# sha256:` pin from the artifact beside it and refuses an ambiguous
  rewrite; `update-engine.yml` runs it on the changed packages after a
  version bump.
- `python3 tools/teardown-sweep.py --type fedora` - the full teardown sweep:
  downloads and tears every artifact apart, reads internal versions,
  compares them with upstream, and writes the receipt. Its OSV hits are
  range-filtered now, so a hit means affected, not "the catalog mentioned it".
- `bash tools/container-teardown.sh <pkgdir> <spec> <smoke-cmd> [rpmV]` -
  fresh-container rpmbuild + install + rpm -V + smoke for one package.
- `bash tools/teardown-fresh.sh <pkgdir> [chroot] [smoke-cmd] [rpm-name]` -
  the same, with the build in one container and the install + smoke in a
  second fresh one, so the install test cannot see the build deps.
- `bash tools/teardown-batch.sh <list> [jobs] [chroot] [--probes]` - run
  teardown-fresh.sh N at a time, keep a log per package under `TD_OUTDIR`,
  and print the relay tokens. Keeps every job slot full: a barrier between
  batches wastes half the run when one package builds slowly.
- `bash tools/spec-lint.sh [chroot] [spec ...]` - `rpmspec -P`, `rpmlint`
  (`--ignore-unused-rpmlintrc` on the spec pass: RPM-only filters cannot match a
  spec and would false-fail any package shipping a `<pkg>-rpmlintrc`) and
  `dnf builddep --assumeno` for every spec in one container.
- `bash tools/copr-install-check.sh <pkg> <rpm-name> <smoke-cmd> [chroot]` -
  install-test one published package from the live COPR repo.
- `bash tools/install-sweep.sh <list> [jobs] [chroot]` - install-test the
  whole inventory from the live COPR repo, one fresh container per line
  (`pkg|dnf-name|smoke-cmd`, empty smoke = files-only). Each row is PASS only
  when install, `rpm -V`, `ldd` over the entry points (`/usr/bin`,
  `/usr/libexec`, else `/usr/lib64/*.so`, with the bundle's own `/opt/*/lib`
  on the path) and the smoke agree, and the rows land in
  `<outdir>/rows.txt` ready for the relay table. A mirror that drops a
  package mid-transaction is retried; a smoke that names a path the RPM does
  not ship is a `PROBE-BUG` row, not a package failure.
- `bash tools/rpm-desktop-audit.sh <rpm> [chroot]` - install one built RPM
  in a fresh container and resolve every shipped `.desktop`. Menu entries
  (the XDG dirs) must have `Icon=` hit a shipped icon file and `Exec=`
  resolve in PATH; bundle metadata outside those dirs (an AppImage's own
  `Root.desktop` under `/opt`, which no menu reads) only needs its `Exec=`
  binary inside the bundle. `rpmbuild` and the install test both pass on an
  icon that no file provides (mangowm shipped `Icon=mango` with no icon for
  months), so this is the check that catches it.
- `tools/probes.txt` - the install-test probe per package
  (`pkg|dnf-name|smoke`), so a sweep runs `install-sweep.sh tools/probes.txt`
  instead of guessing paths. `python3 tools/hunt.py probes` fails when a
  spec has no row, and `tools/verify-fedora.sh` refuses a relay while the
  file does not cover the inventory.
- `bash tools/desktop-sweep.sh "<pkg> <pkg>" [chroot]` - install published packages in
  one clean container and resolve every `.desktop` they ship: a menu entry (XDG dirs)
  needs a shipped icon and an `Exec=` in PATH, a bundle copy under `/opt` only needs its
  binary inside the payload, a session entry needs its `Exec=` in PATH. One container for
  the whole set, so it catches the icon no file provides (mangowm shipped `Icon=mango`
  with no icon for months).
- `bash tools/test-verifier.sh` - negative tests for the evidence contract:
  breaks every token rule (skills, websearch, why, plan, improve, hunt, GAP/HOLD
  probes, owner-ask) and fails if any check stopped rejecting bad evidence.
  Called by `check-workflows.sh` on every verification run.

- `bash tools/check-workflows.sh` - YAML parse + actionlint + permission-scope
  scan for .github/workflows/*.yml, plus a drift check that the gate and the
  verifier parse the contract the same way. Run it before pushing any workflow
  change.
- `bash tools/model-cascade.sh` - the free-model chain for this run, derived
  from the live catalog; `tools/model-rank.txt` holds the strength order.
- `bash tools/dgit-drift.sh` - every package's spec as COPR built it
  (copr-dist-git, shallow clone, falls back to the spec's `Name:` when the
  dist-git repo is not named after the directory) diffed against this
  checkout: catches a spec edited in git whose build never picked the change.
- `bash tools/verify-fedora.sh` - the external completion verifier. Exit 1
  means the run is not done; fix what it names and re-run it.

## The permission scopes come from actionlint and the schema, not the docs (2026-10-20)

The GitHub docs table for `permissions` lists `code-quality` and
`vulnerability-alerts`, and so does the JSON schema. GitHub's workflow
validator rejects both - a file carrying either is refused at parse time, the
push shows up as a failed run with no jobs, and every run of that workflow is
dead. That killed both workflows in this repo on 2026-10-20, and the same
shape of mistake killed them on 2026-09-09 with `workflows: write`.

Two rules, from two sources, because neither is the whole truth:
- the KEY set is actionlint's list: actions, artifact-metadata, attestations,
  checks, contents, deployments, discussions, id-token, issues, models,
  packages, pages, pull-requests, repository-projects, security-events,
  statuses.
- the VALUES per key are the schema's
  (https://json.schemastore.org/github-workflow.json, definitions.permissions-event):
  vulnerability-alerts and models take read|none, id-token write|none,
  copilot-requests write.

`tools/workflow-valid.py` is that rule in one place and
`tools/check-workflows.sh` runs it, parses the YAML and runs actionlint.
`tools/permissions-schema.json` is the vendored schema fragment, with its
source and the date it was taken.

The backstop, because a broken workflow file means the agent that would fix
it cannot run either: `update-engine.yml` restores the last valid version of
a broken workflow file and pushes it. Verified in a sandbox clone on
2026-10-20: a file broken with `code-quality: write` was detected, the last
valid version restored, and the fix committed and pushed.

## The runner image label: ubuntu-latest, on purpose (2026-10-20)

The three workflows run on `ubuntu-latest`, not on a pinned `ubuntu-24.04`.
The facts, from GitHub's own sources on 2026-10-20:

- `ubuntu-latest` is "the latest OS image version that is GA"
  (actions/runner-images README). It always points at a SUPPORTED image:
  GitHub keeps at most two GA images per OS family and deprecates the
  oldest, so the rolling label never lands on a deprecated one.
- The label is migrating from 24.04 to 26.04 between 2026-10-19 and
  2026-11-19 (GitHub changelog 2026-09-17, runner-images issue #14748).
  During that window the same label can resolve to either image.
- GitHub's own wording for the alternative: "If you are not ready to move,
  pin your workflows to ubuntu-24.04". Pinning is the escape hatch FROM a
  migration, not a duty: the migration reaches you either way, and a pinned
  label becomes a recurring chore once that image is deprecated.

This repo's CI does not depend on the image's tool versions: the opencode
installer detects the platform with uname and a musl check (no distro
logic), python is pinned by actions/setup-python, and everything else is
apt, docker, gh, curl, git. So the flip is benign here, and the rolling
label means the label never has to be updated again.

If a future image breaks something, pin that one workflow to an explicit
label (ubuntu-26.04, ubuntu-24.04) - and add the label to actionlint.yaml,
because actionlint 1.7.12 does not know ubuntu-26.04 and calls it unknown.

## Everything tracks latest (2026-10-20)

The runner stack is deliberately unpinned so it never has to be updated by
hand:

- `runs-on: ubuntu-latest` - the rolling label always points at the newest
  GA image, and GitHub keeps two GA images per OS family, so it never lands
  on a deprecated one.
- `python-version: '3.x'` - always the newest Python 3. The tools in tools/
  are stdlib-only and use nothing removed in 3.13+.
- The first-party actions are on their major tag (`actions/checkout@v7`,
  `actions/setup-python@v7`, `actions/upload-artifact@v7`), so they take
  patch updates without a commit. Their inputs are unchanged in v7
  (python-version, cache, path, if-no-files-found, persist-credentials,
  fetch-depth) - verified against the v7 action.yml on 2026-10-20.
- Node and npm come from the image, so they are the newest too.

Pin something explicitly only when a new image actually breaks this CI, and
then pin that one workflow, not the repo. When you pin an image label, add
it to actionlint.yaml: actionlint 1.7.12 does not know ubuntu-26.04 and
reports it as an unknown label.

## One hung updater must not kill the auto-updater run (found 2026-11-15)

The 20:44 auto-updater reached fluxer, hung on the RPM download (fetch-sha256
allows `--max-time 1800` with 3 retries against a 30-minute job cap), and was
cancelled at 21:14 with every package after fluxer unscanned. Fix (24565f2):
each `update.sh` in update-engine.yml runs under `timeout 600`; a timeout logs
`FAILED (timeout 600s)` for that package and the loop continues. fetch-sha256's
1800s cap is for the human-run path; in CI the per-package timeout is the bound.

## The scheduler runs keyless (2026-12-09)

`opencode-schedule.yml` imports no credential (same as `opencode.yml`): with
nothing stored, free models use the shared public key. A stored-but-stale
`OPENCODE_AUTH_JSON` is worse than none - `auth import` succeeds locally (it
only writes the file), then the server rejects the expired/revoked sign-in on
every model with `Reconnect OpenCode Console to continue` (runs 48044148170
and 48208103801, 2026-12-08/09; the same secret still worked on 2026-12-07
under CLI 2.4.5). The cascade now stops on that message instead of burning
3x11 attempts and records a `GAP: external` naming the refresh command. To
get authenticated limits back: `opencode auth export` on a signed-in machine,
store it as the `OPENCODE_AUTH_JSON` secret, and restore the import step.

## A dead REPO_FULL_ACCESS_TOKEN breaks every git command (checked 2026-12-11)

`opencode-schedule.yml` rewrites every `https://github.com/` URL to
`https://x-access-token:<REPO_FULL_ACCESS_TOKEN>@github.com/`. When that PAT is
expired the rewrite still happens, so `git fetch` and `git push` fail with
`remote: Invalid username or token` even though `GITHUB_TOKEN` is fine. Probe
the PAT, then push through the installation token:

    code=$(curl -s -o /dev/null -w '%{http_code}' \
      -H "Authorization: token $REPO_FULL_ACCESS_TOKEN" \
      https://api.github.com/repos/Ackerman-00/fedora-nexus)
    git remote set-url origin https://github.com/Ackerman-00/fedora-nexus
    HDR=$(printf 'x-access-token:%s' "$GH_TOKEN" | base64 -w0)
    git -c http.extraheader="AUTHORIZATION: basic $HDR" fetch origin main
    git -c http.extraheader="AUTHORIZATION: basic $HDR" push origin main

Specs, tools, README and the relay push this way. A `.github/workflows/*`
edit is still rejected (`refusing to allow a GitHub App to create or update
workflow ... without workflows permission`): record it as a `GAP: external`
with that exact output and keep the workflow change out of main until the PAT
is restored. A `code` other than 200 is the probe.

## No owner approval gates (2026-11-16)

The scheduler is the owner: wildcard tool permissions, write-scope workflows,
bot commit identity, COPR credentials, and self-merge are already configured.
The gate and `verify-fedora.sh` fail any relay line containing `needs-owner`,
waiting-for-owner, or approval markers. Only a missing/expired secret or a
proven external outage is a `GAP: external - ... [probe: ...]` plus one
tracking issue - never a request to a human.

## A published package can poison every chroot's buildroot (found 2026-11-16)

A spec that bundles ELF libraries under a private dir (for example
`%{_libdir}/<name>/`) without `__provides_exclude_from` publishes those
libraries' SONAMEs as system-wide capabilities. When that package is
installable in a chroot, dnf resolves `rpm-build`'s library requirements to it
instead of the real Fedora libraries, and `rpmbuild -bs` dies before the spec
is read. The repo's other 20 bundled specs carry the guard; a new one must too.

The published binary is the poison, not the spec in git: a Release-bumped
rebuild cannot fix the chroot because the SRPM stage runs before the new binary
exists. Break the cycle with COPR credentials: add the real libraries to the
affected chroots' buildroot packages (`copr-cli edit-chroot --packages
"libstdc++ zlib libzstd libgcc"`), rebuild the fixed package, then revert the
chroot setting. Cover EVERY capability the poison advertises, not just the one
in the first error message: otr advertises libstdc++, libz, libzstd and
libgcc_s, so adding only libstdc++ moved the same failure to libz.so.1
(2026-11-16). Find the set by scoping the repodata parse to
`<rpm:provides>` (`python3 tools/hunt.py published-nvr` reads the same files);
a regex over the whole `<package>` element also matches `<rpm:requires>` and
reports every package as a poison. For a local container repro of the same
package, `dnf --exclude=<pkg> builddep <spec>` gives you the same de-capitated
resolution without touching the COPR chroot.

A `GAP: external` for a buildroot failure must first rule out this repo's own
providers (`dnf repoquery --whatprovides <SONAME>` or chroot repodata) and carry
a `[probe: ...]` token; the gate enforces the token (tools/check-workflows.sh
keeps gate and verifier in sync).

## Direct-to-main pushes from outside (found 2026-11-16, real hit)

On 2026-11-16, three commits from an unsigned GitHub user (quietCraft,
address redacted, account created 2024-06-09) landed straight on main while a
run was in flight: zoolander-git -5 (d4f5859, sound RUNPATH fix, built
11336749), noctalia-greeter -2 (d4f9ff5, install-time greetd/PAM/VT
auto-config - aggressive but intentional, backed up and idempotent, verified
in a clean container), and umbriel-git -3 (d4f9ff5, a Patch0 that RPM applied
with -p0 and could not match: COPR build 11336832 failed all four chroots,
nothing published). The author pushed a follow-up (f1e2325) that dropped the
patch for a sed-in-%prep fix, and umbriel-git -4 (11336872) built green.
zoolander-git -6 (11336873) also succeeded.

Review rule: every run must `git fetch origin` BEFORE build decisions and
review main commits that are not yours - reconcile silently-pushed work
into the run (rebase, verify the builds they triggered, review the diff as
code), never rebase over others' commits or discard them. An external
commit that broke a build is fixed forward (here: their sed guard, verified
in a fresh container), not reverted: reverting would have destroyed a real
fix that solves a real defect. An install-time change outside the package's
own files (here: %post rewriting greetd/PAM/VTs/display-manager) must be
flagged loudly - silent acceptance or silent revert are both wrong.

## No committed artifacts as workarounds (owner rule, 2026-11-18)

Never commit an upstream release tarball, binary, AppImage or .deb/.rpm to make
a build pass when Source0 is unreachable. awww and rustypipe-botguard did this
while Codeberg DNS was down; the correct fix was patching both specs to the
live Codeberg URLs once they recovered, verifying byte-identical sha256, then
deleting the artifacts (9aeeaba6). A failed URL demands a working canonical
URL with a fresh pin, a source tarball from the git tag, or a GAP: external
with a live probe - never committed bytes. Source-only vendoring that the
build consumes offline is different: cliphist's vendor.tar.xz with
GOFLAGS=-mod=vendor and GOPROXY=off is legitimate and must stay in sync with
the lockfile. No prebuilt upstream binary, ever.
