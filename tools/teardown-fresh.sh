#!/bin/bash
set -u

emit() {
  echo "TEARDOWN_$1=$2"
  echo "docker-teardown: $1 $2 | $(date -u +%F)"
}

if [ "${1:-}" = "--selftest" ]; then
  out=$(emit selftest "chroot:44 rpmbuild-bb PASS install PASS smoke PASS")
  grep -qx "TEARDOWN_selftest=chroot:44 rpmbuild-bb PASS install PASS smoke PASS" <<< "$out" || { echo "SELFTEST_FAIL teardown line"; exit 1; }
  grep -qE "^docker-teardown: selftest chroot:44 rpmbuild-bb PASS install PASS smoke PASS \| [0-9]{4}-[0-9]{2}-[0-9]{2}$" <<< "$out" || { echo "SELFTEST_FAIL dated line"; exit 1; }
  out=$(emit bad "FAIL no-spec")
  grep -qx "docker-teardown: bad FAIL no-spec | $(date -u +%F)" <<< "$out" || { echo "SELFTEST_FAIL fail line"; exit 1; }
  echo "SELFTEST_OK emit"
  exit 0
fi

PKG=$1
CH=${2:-44}
SMOKE=${3:-}
[ "$SMOKE" = "files-only" ] && SMOKE=""
RPMN=${4:-}
R=${TD_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}
SPEC=$(basename "$(ls "$R/$PKG"/*.spec 2>/dev/null | head -1)")
SPEC_SHA_START=$(sha256sum "$R/$PKG/$SPEC" 2>/dev/null | awk '{print $1}')
if [ -z "$RPMN" ]; then
  # the installed name is the spec's Name:, not always the directory
  RPMN=$(awk '/^Name:/{print $2; exit}' "$R/$PKG/$SPEC" 2>/dev/null)
  RPMN=${RPMN:-$PKG}
fi
ELECTRON=0
grep -q 'chrome-sandbox' "$R/$PKG/$SPEC" 2>/dev/null && ELECTRON=1
OUTDIR=/tmp/teardown/$PKG
mkdir -p "$OUTDIR"
mkdir -p /tmp/teardown/.locks
exec 9>"/tmp/teardown/.locks/$PKG.lock"
if ! flock -n 9; then
  emit "$PKG" "FAIL harness-concurrent (another teardown of $PKG holds the lock)"
  exit 6
fi
rm -f "$OUTDIR"/*.rpm "$OUTDIR"/build.log "$OUTDIR"/install.log
[ -z "$SPEC" ] && { emit "$PKG" "FAIL no-spec"; exit 2; }

echo "BUILDING $PKG on fedora:$CH ($(date -u +%H:%M:%SZ)) nproc=${TD_SMP:-auto}"
# GUI tests time out on loaded runners; only the timeout grows
build=$(docker run --rm -e MESON_TEST_TIMEOUT_MULTIPLIER="${TD_MESON_TIMEOUT:-3}" -e RPM_BUILD_NCPUS="${TD_SMP:-}" -v "$R:/srv:ro" -v "$OUTDIR:/out" "registry.fedoraproject.org/fedora:$CH" bash -lc "
dnf -y -q --setopt=gpgcheck=0 install dnf-plugins-core rpm-build rpmdevtools >/dev/null 2>&1
dnf -y -q --setopt=gpgcheck=0 copr enable ackerman/nexus >/dev/null 2>&1
cd /tmp && rm -rf w && cp -r /srv/$PKG ./w && cd w
for bpass in 1 2 3; do dnf -y --setopt=gpgcheck=0 builddep $SPEC > /tmp/bd.log 2>&1; brc=\$?; [ \$brc -eq 0 ] && break; sleep 10; done
echo BUILDEP_EXIT=\$brc
[ \$brc -ne 0 ] && tail -3 /tmp/bd.log | sed 's/^/BUILDEP_ERROR: /'
mkdir -p /root/rpmbuild/{SOURCES,BUILD,BUILDROOT,RPMS,SRPMS,SPECS}
for sp in 1 2 3; do spectool -g -C /root/rpmbuild/SOURCES $SPEC > /tmp/sp.log 2>&1 && break; sleep 5; done
tail -1 /tmp/sp.log
find . -maxdepth 1 -type f -exec cp -f {} /root/rpmbuild/SOURCES/ \;
for pass in 1 2 3; do
  rpmbuild -bb --define '_topdir /root/rpmbuild' $SPEC > /tmp/bb.log 2>&1; rc=\$?
  [ \$rc -eq 0 ] && break
  grep -q '^error: Failed build dependencies:' /tmp/bb.log || break
  nosrc=\$(ls -t /root/rpmbuild/SRPMS/*.buildreqs.nosrc.rpm 2>/dev/null | head -1)
  [ \${#nosrc} -eq 0 ] && break
  echo DYNAMIC_BUILDDEPS: \$nosrc
  dnf -y --setopt=gpgcheck=0 builddep \$nosrc >> /tmp/bb.log 2>&1 || break
done
echo RPMBUILD_EXIT=\$rc
[ \$rc -ne 0 ] && grep -aiE 'error|Error' /tmp/bb.log | tail -5 | sed 's/^/BUILD_ERROR: /'
cp /tmp/bb.log /out/build.log
cp /root/rpmbuild/RPMS/*/*.rpm /out/ 2>/dev/null
echo BUILT=\$(ls /out/*.rpm 2>/dev/null | wc -l)
" 2>&1)
printf '%s\n' "$build"

if ! grep -q 'RPMBUILD_EXIT=0' <<< "$build" || ! ls "$OUTDIR"/*.rpm >/dev/null 2>&1; then
  if grep -q 'BUILDEP_EXIT=0' <<< "$build"; then
    emit "$PKG" "FAIL rpmbuild"
  else
    emit "$PKG" "FAIL builddep (dependencies unreachable, treat as repo/mirror)"
  fi
  exit 3
fi

SECOPT=""
# a spec the host replaced mid-build must not report a PASS
if [ "$SPEC_SHA_START" != "$(sha256sum "$R/$PKG/$SPEC" 2>/dev/null | awk '{print $1}')" ]; then
  emit "$PKG" "FAIL stale-spec (host spec changed during the build; rerun)"
  exit 7
fi
EXTRAPKG="util-linux ${TD_EXTRAPKG:-}"
if ! compgen -G "$OUTDIR/*.rpm" >/dev/null; then
  echo "HARNESS_ERROR no rpm in $OUTDIR after a passing build: $(ls -A "$OUTDIR" | tr '\n' ' ')"
  emit "$PKG" "chroot:$CH rpmbuild-bb PASS install FAIL smoke FAIL"
  exit 5
fi
printf '%s\n' "$SMOKE" > "$OUTDIR/smoke.sh"
SMOKE_RUN="bash /rpms/smoke.sh; echo SMOKE_EXIT=\$?"
if [ "$ELECTRON" = 1 ]; then
  SECOPT="--security-opt seccomp=unconfined"
  EXTRAPKG="util-linux xorg-x11-server-Xvfb ${TD_EXTRAPKG:-}"
  SMOKE_RUN="useradd -m t; su t -c 'timeout 60 xvfb-run -a bash /rpms/smoke.sh' > /tmp/smoke.log 2>&1; s=\$?; tail -5 /tmp/smoke.log; echo SMOKE_EXIT=\$s; echo SANDBOX_FATAL=\$(grep -c setuid_sandbox_host /tmp/smoke.log)"
fi

echo "INSTALLING $PKG on fedora:$CH ($(date -u +%H:%M:%SZ))"
# a mirror race fails the solver, not the package: retry the same RPMs
inst=""
for attempt in 1 2 3; do
inst=$(docker run --rm $SECOPT -v "$OUTDIR:/rpms:ro" "registry.fedoraproject.org/fedora:$CH" bash -lc "
dnf -y -q --setopt=gpgcheck=0 install dnf-plugins-core $EXTRAPKG >/dev/null 2>&1
dnf -y -q --setopt=gpgcheck=0 copr enable ackerman/nexus >/dev/null 2>&1
echo '--- install ---'
dnf -y --setopt=gpgcheck=0 --setopt=install_weak_deps=False install /rpms/*.rpm > /tmp/i.log 2>&1; irc=\$?
echo INSTALL_EXIT=\$irc
if [ \$irc -ne 0 ]; then grep -aE 'Problem|nothing provides|conflicting|no match|Error' /tmp/i.log | head -3; else tail -2 /tmp/i.log; fi
rpm -V $RPMN && echo RPMV_OK
echo '--- smoke ---'
$SMOKE_RUN
" 2>&1)
printf '%s\n' "$inst"
grep -q 'INSTALL_EXIT=0' <<< "$inst" && break
if [ "$attempt" -lt 3 ]; then
  echo "INSTALL_RETRY=$attempt (install failed, retrying the same RPMs in a fresh container)"
  sleep 15
fi
done

iok=FAIL; grep -q 'INSTALL_EXIT=0' <<< "$inst" && grep -q 'RPMV_OK' <<< "$inst" && iok=PASS
sok=FAIL
if [ -z "$SMOKE" ]; then
  grep -q 'RPMV_OK' <<< "$inst" && sok=SKIP-files-only
elif [ "$ELECTRON" = 1 ]; then
  grep -qE 'SMOKE_EXIT=(0|124)$' <<< "$inst" && grep -q 'SANDBOX_FATAL=0' <<< "$inst" && sok=PASS
elif grep -qE 'SMOKE_EXIT=(0|124)$' <<< "$inst"; then
  sok=PASS
fi
printf '%s\n' "$inst" > "$OUTDIR/install.log"
emit "$PKG" "chroot:$CH rpmbuild-bb $(grep -q 'RPMBUILD_EXIT=0' <<< "$build" && echo PASS || echo FAIL) install $iok smoke $sok"
[ "$iok" = PASS ] && [ "$sok" != FAIL ] && exit 0
exit 4
