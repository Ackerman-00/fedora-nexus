#!/bin/bash
set -u
LIST=${1:?usage: install-sweep.sh <list> [jobs] [chroot]}
JOBS=${2:-4}
CH=${3:-44}
OUT=${IS_OUTDIR:-/tmp/install-sweep}
DATE=$(date -u +%F)
mkdir -p "$OUT"
: > "$OUT/rows.txt"

# split on the first two pipes: a smoke command carries shell pipes
parse_row() {
  pkg=${1%%|*}; local rest=${1#*|}
  dnf=${rest%%|*}; smoke=${rest#*|}
  tchr=""
  case "${smoke##*|}" in
    4[3-9]|rawhide)
      if [ "${smoke%|*}" != "$smoke" ]; then tchr=${smoke##*|}; smoke=${smoke%|*}; fi ;;
  esac
}

spec_nvr() {
  local spec=$1 ever erel nvr base
  ever=$(awk '/^Version:/{print $2; exit}' "$spec")
  erel=$(awk '/^Release:/{print $2; exit}' "$spec" | sed 's/%.*//; s/[^0-9].*//')
  case "$ever" in *%*|"") ever="" ;; esac
  case "$erel" in *[!0-9]*|"") erel="" ;; esac
  if [ -z "$ever" ] || [ -z "$erel" ]; then
    nvr=$(awk '/^%changelog/{f=1;next} f && /^\*/{sub(/^.* - /,""); gsub(/[ \t]+$/,""); print; exit}' "$spec")
    case "$nvr" in
      *-*)
        base=${nvr%-*}; erel=${nvr##*-}; ever=$base
        case "$erel" in *[!0-9]*|"") ever=""; erel="" ;; esac
        ;;
    esac
    [ -n "$ever" ] || erel=""
  fi
  printf '%s %s\n' "$ever" "$erel"
}

spec_of() {
  local dir=$1
  [ -f "$dir/$(basename "$dir").spec" ] && { printf '%s\n' "$dir/$(basename "$dir").spec"; return; }
  ls "$dir"/*.spec 2>/dev/null | head -1
}

summary_check() {
  local rows=$1 total bad
  total=$(grep -c . "$rows" 2>/dev/null || true)
  bad=$(awk -F'|' '$5 != "PASS" {n++} END {print n+0}' "$rows" 2>/dev/null)
  echo "summary: ${total:-0} rows, ${bad:-0} non-PASS"
  [ "${bad:-0}" -eq 0 ]
}

selftest() {
  local rc=0 got tmp
  parse_row 'a|a-smoke|test -x /usr/bin/a';             got="$pkg|$dnf|$smoke|$tchr"
  [ "$got" = 'a|a-smoke|test -x /usr/bin/a|' ] || { echo "SELFTEST_FAIL plain: $got"; rc=1; }
  parse_row 'b|b|b --help | grep -q ^B && test -f /x';  got="$pkg|$dnf|$smoke|$tchr"
  [ "$got" = 'b|b|b --help | grep -q ^B && test -f /x|' ] || { echo "SELFTEST_FAIL pipe: $got"; rc=1; }
  parse_row 'c|c|c --version | grep -q ^C|45';          got="$pkg|$dnf|$smoke|$tchr"
  [ "$got" = 'c|c|c --version | grep -q ^C|45' ] || { echo "SELFTEST_FAIL chroot: $got"; rc=1; }
  parse_row 'd|d|d --help | head';                      got="$pkg|$dnf|$smoke|$tchr"
  [ "$got" = 'd|d|d --help | head|' ] || { echo "SELFTEST_FAIL head: $got"; rc=1; }
  tmp=$(mktemp -d)
  cat > "$tmp/lit.spec" <<'EOS'
Name: lit
Version: 1.2.3
Release: 4%{?dist}
%changelog
* Fri Dec 18 2026 Ackerman-00 <no-reply> - 1.2.3-4
- x
EOS
  [ "$(spec_nvr "$tmp/lit.spec")" = "1.2.3 4" ] || { echo "SELFTEST_FAIL nvr literal: $(spec_nvr "$tmp/lit.spec")"; rc=1; }
  cat > "$tmp/macro.spec" <<'EOS'
Name: macro
%global zsver 0.13.97
Version: %{zsver}
Release: 2%{?dist}
%changelog
* Fri Dec 18 2026 Ackerman-00 <no-reply> - 0.13.97-2
- x
EOS
  [ "$(spec_nvr "$tmp/macro.spec")" = "0.13.97 2" ] || { echo "SELFTEST_FAIL nvr macro: $(spec_nvr "$tmp/macro.spec")"; rc=1; }
  cat > "$tmp/none.spec" <<'EOS'
Name: none
Version: %{ver}
Release: 1%{?dist}
%changelog
EOS
  [ "$(spec_nvr "$tmp/none.spec")" = " " ] || { echo "SELFTEST_FAIL nvr none: $(spec_nvr "$tmp/none.spec")"; rc=1; }
  mkdir -p "$tmp/materialyoucolor"
  cat > "$tmp/materialyoucolor/python3-materialyoucolor.spec" <<'EOS'
Name: python3-materialyoucolor
Version: 3.1.0
Release: 1%{?dist}
%changelog
EOS
  [ "$(spec_of "$tmp/materialyoucolor")" = "$tmp/materialyoucolor/python3-materialyoucolor.spec" ] || { echo "SELFTEST_FAIL spec_of glob: $(spec_of "$tmp/materialyoucolor")"; rc=1; }
  rm -rf "$tmp"
  tmp=$(mktemp)
  printf 'a|44|nvr|files-only|PASS|\n' > "$tmp"
  summary_check "$tmp" >/dev/null || { echo "SELFTEST_FAIL summary pass row"; rc=1; }
  printf 'b|44|nvr|files-only|FAIL|bad\n' >> "$tmp"
  if summary_check "$tmp" >/dev/null; then echo "SELFTEST_FAIL summary fail row"; rc=1; fi
  rm -f "$tmp"
  [ $rc -eq 0 ] && echo "SELFTEST_OK parse_row spec_nvr spec_of summary_check"
  return $rc
}

[ "${1:-}" = --selftest ] && { selftest; exit $?; }

one() {
  parse_row "$1"
  case "$pkg" in ''|\#*) return 0 ;; esac
  [ "$smoke" = files-only ] && smoke=""
  [ -n "$tchr" ] && CH="$tchr"
  local out="$OUT/$pkg.log"
  local spec ever erel
  spec=$(spec_of "$pkg")
  ever=""; erel=""
  if [ -n "$spec" ]; then
    read -r ever erel <<< "$(spec_nvr "$spec")"
  fi
  docker run --rm -i -e PKG="$pkg" -e DNFN="$dnf" -e SMOKE="$smoke" -e EVER="$ever" -e EREL="$erel" \
    "registry.fedoraproject.org/fedora:$CH" bash -s >"$out" 2>&1 <<'EOS'
dnf -y -q --setopt=gpgcheck=0 install dnf-plugins-core >/dev/null 2>&1
dnf -y -q --setopt=gpgcheck=0 copr enable ackerman/nexus >/dev/null 2>&1
echo '--- install ---'
iex=1
for try in 1 2 3; do
  dnf -y --setopt=gpgcheck=0 --setopt=install_weak_deps=False install "$DNFN" >/tmp/i.log 2>&1
  iex=$?
  [ $iex -eq 0 ] && break
  grep -qE 'Cannot download|All mirrors were tried|Librepo error|Timeout|timeout|No match for argument|No package .* available' /tmp/i.log || break
  echo "INSTALL_RETRY $try $(grep -m1 -E 'Librepo error|Cannot download|No match for argument' /tmp/i.log)"
  dnf -q clean all >/dev/null 2>&1
  sleep 5
done
tail -3 /tmp/i.log
echo INSTALL_EXIT=$iex
name=$DNFN
rpm -q "$name" >/dev/null 2>&1 || name=$(rpm -q --whatprovides "$DNFN" 2>/dev/null | head -1)
rpm -q "$name" >/dev/null 2>&1 || name=$PKG
if [ "$iex" -eq 0 ] && [ -n "$EVER" ] && [ -n "$EREL" ]; then
  gv=$(rpm -q --qf '%{VERSION}' "$name" 2>/dev/null)
  gr=$(rpm -q --qf '%{RELEASE}' "$name" 2>/dev/null)
  grn=$(printf '%s' "$gr" | sed 's/[^0-9].*//')
  if [ "$gv" != "$EVER" ] || [ "$grn" != "$EREL" ]; then
    echo "SHADOWED_BY_BARE_NAME installed=$gv-$gr spec=$EVER-$EREL"
    if [ "$name" != "$DNFN" ]; then
      dnf -y --setopt=gpgcheck=0 remove "$name" >/tmp/rm.log 2>&1 || true
      tail -2 /tmp/rm.log
    fi
    dnf -y --setopt=gpgcheck=0 --setopt=install_weak_deps=False install "$DNFN-$EVER-$EREL.*" >/tmp/i2.log 2>&1
    iex=$?
    tail -3 /tmp/i2.log
    echo "INSTALL_EXIT_PINNED=$iex"
    name=$DNFN
    rpm -q "$name" >/dev/null 2>&1 || name=$PKG
    gv=$(rpm -q --qf '%{VERSION}' "$name" 2>/dev/null)
    gr=$(rpm -q --qf '%{RELEASE}' "$name" 2>/dev/null)
    grn=$(printf '%s' "$gr" | sed 's/[^0-9].*//')
    if [ "$gv" != "$EVER" ] || [ "$grn" != "$EREL" ]; then
      echo "SHADOWED_PIN_FAILED installed=$gv-$gr spec=$EVER-$EREL"
      if [ -z "$(dnf -q repoquery --qf '%{name}' "$DNFN-$EVER-$EREL.*" 2>/dev/null | head -1)" ]; then
        echo "PIN_NOT_IN_REPO=$EVER-$EREL"
      fi
    else
      echo "SHADOWED_PINNED installed=$gv-$gr"
    fi
  fi
fi
echo NVR=$(rpm -q --qf '%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}' "$name" 2>/dev/null)
rpm -V "$name" >/tmp/v.log 2>&1 && echo RPMV_OK || { echo RPMV_DIRTY; head -3 /tmp/v.log; }
echo '--- ldd ---'
files=$(rpm -ql "$name" 2>/dev/null)
optlib=$(printf '%s\n' "$files" | grep -oE '^/opt/[^/]+/lib' | sort -u | paste -sd:)
shipped=$(printf '%s\n' "$files" | awk -F/ '{print $NF}' | sort -u)
targets=$(printf '%s\n' "$files" | grep -E '^/usr/(bin|libexec)/')
[ -z "$targets" ] && targets=$(printf '%s\n' "$files" | grep -E '^/usr/lib64/[^/]+\.so')
miss=0
for f in $targets; do
  [ -f "$f" ] || continue
  head -c4 "$f" 2>/dev/null | grep -q ELF || continue
  for soname in $(LD_LIBRARY_PATH="$optlib" ldd "$f" 2>/dev/null | awk '/not found/{print $1}'); do
    printf '%s\n' "$shipped" | grep -qx "$soname" && continue
    echo LDD_MISSING "$f" "$soname"; miss=$((miss+1))
  done
done
echo LDD_MISSING_COUNT=$miss
echo '--- probe ---'
pmiss=0
if [ "$iex" -eq 0 ]; then
  for lit in $(printf '%s\n' "$SMOKE" | grep -oE '/(usr|opt|etc)/[A-Za-z0-9._+@/-]+'); do
    printf '%s\n' "$files" | grep -qx -- "$lit" || { echo "PROBE_MISSING $lit"; pmiss=$((pmiss+1)); }
  done
fi
echo PROBE_MISSING_COUNT=$pmiss
echo '--- updater ---'
uph=0
for f in $(printf '%s\n' "$files" | grep -E '/(app-update\.ya?ml|package-type|updater|updater\.ini|update-settings\.ini)$'); do
  [ -f "$f" ] || continue
  echo "UPDATER_MANIFEST $f"; uph=$((uph+1))
done
echo UPDATER_MANIFEST_COUNT=$uph
echo '--- smoke ---'
if [ -n "$SMOKE" ]; then timeout 180 bash -c "$SMOKE"; else true; fi
echo SMOKE_EXIT=$?
EOS
  local nvr iex rv lddc sex
  nvr=$(grep -m1 '^NVR=' "$out" | cut -d= -f2-)
  iex=$(grep -m1 '^INSTALL_EXIT=' "$out" | cut -d= -f2)
  if grep -q '^INSTALL_EXIT_PINNED=' "$out"; then
    iex=$(grep -m1 '^INSTALL_EXIT_PINNED=' "$out" | cut -d= -f2)
  fi
  rv=$(grep -c 'RPMV_OK' "$out")
  lddc=$(grep -m1 '^LDD_MISSING_COUNT=' "$out" | cut -d= -f2)
  sex=$(grep -m1 '^SMOKE_EXIT=' "$out" | cut -d= -f2)
  local pmiss
  pmiss=$(grep -c '^PROBE_MISSING ' "$out")
  # a smoke command carries shell pipes; percent-encode them so the row keeps six fields
  local smoke_col
  smoke_col=${smoke:-files-only}
  smoke_col=${smoke_col//|/%7C}
  local verdict=PASS why=""
  if [ "$iex" = "0" ] && [ "$rv" = "1" ] && [ "${lddc:-0}" = "0" ] && [ "$sex" != "0" ] && [ "${pmiss:-0}" -gt 0 ]; then
    why="probe names $(grep -m1 '^PROBE_MISSING ' "$out" | cut -d' ' -f2-) which the RPM does not ship"
    printf '%s|%s|%s|%s|%s|%s\n' "$pkg" "$CH" "$nvr" "$smoke_col" "PROBE-BUG" "$why" >> "$OUT/rows.txt"
    echo "ROW $pkg $CH ${nvr:-?} PROBE-BUG $why"
    return 0
  fi
  if [ "$iex" != "0" ] && grep -q '^SHADOWED_PIN_FAILED' "$out"; then
    lag=$(grep -m1 '^PIN_NOT_IN_REPO=' "$out" | cut -d= -f2)
    inst=$(grep -m1 '^SHADOWED_PIN_FAILED' "$out" | sed 's/.*installed=//; s/ spec=.*//')
    if [ -n "$lag" ]; then
      why="$why spec NVR $lag not in repo yet (build pending); installed=$inst"
    else
      why="$why SHADOWED_PIN_FAILED installed=$inst spec=$ever-$erel"
    fi
  fi
  [ "$iex" = "0" ] || { verdict=FAIL; why="$why install rc=$iex"; }
  if grep -q '^SHADOWED_PIN_FAILED' "$out" && [ "$iex" != "0" ]; then
    verdict=FAIL; why="$why $(grep -m1 '^SHADOWED_PIN_FAILED' "$out" | cut -d' ' -f2-)"
  elif grep -q '^SHADOWED_PINNED' "$out"; then
    why="$why bare name resolves to a Fedora package; pinned NEVRA proved this one"
  fi
  [ "$rv" = "1" ] || { verdict=FAIL; why="$why rpm -V dirty"; }
  [ "${lddc:-0}" = "0" ] || { verdict=FAIL; why="$why ldd missing=$lddc"; }
  [ "$sex" = "0" ] || { verdict=FAIL; why="$why smoke rc=$sex"; }
  updc=$(grep -m1 '^UPDATER_MANIFEST_COUNT=' "$out" | cut -d= -f2)
  if [ "${updc:-0}" != "0" ]; then
    verdict=FAIL; why="$why payload ships an in-app updater manifest: $(grep -m1 '^UPDATER_MANIFEST ' "$out" | cut -d' ' -f2-)"
  fi
  printf '%s|%s|%s|%s|%s|%s\n' "$pkg" "$CH" "$nvr" "$smoke_col" "$verdict" "$why" >> "$OUT/rows.txt"
  echo "ROW $pkg $CH ${nvr:-?} $verdict $why"
}
export -f one parse_row spec_nvr spec_of
export OUT CH

tr '\n' '\0' < "$LIST" | xargs -0 -P "$JOBS" -I{} bash -c 'one "$@"' _ {}
echo "date: $DATE"
echo "rows: $OUT/rows.txt"
sort "$OUT/rows.txt"
summary_check "$OUT/rows.txt" || exit 1
