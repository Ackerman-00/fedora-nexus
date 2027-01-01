#!/bin/bash
set -u
FORMAT=smoke-first
_args=()
for a in "$@"; do
  case "$a" in
    --probes) FORMAT=probes ;;
    *) _args+=("$a") ;;
  esac
done
set -- ${_args[@]+"${_args[@]}"}
summarize() {
  local f=$1 n
  n=$(wc -l < "$f" 2>/dev/null || echo 0)
  n=${n//[^0-9]/}
  [ -n "$n" ] || n=0
  if [ "$n" -gt 0 ]; then
    echo "TEARDOWN_FAILED=$n $(awk '{printf "%s ", $1}' "$f" | sed 's/ $//')"
    return 1
  fi
  echo "TEARDOWN_FAILED=0"
  return 0
}

if [ "${1:-}" = "--selftest" ]; then
  t=$(mktemp)
  : > "$t"
  summarize "$t" >/dev/null || { echo "FAIL selftest: empty failure list reported failure"; rm -f "$t"; exit 1; }
  printf 'nosuchpkg rc=2\n' > "$t"
  out=$(summarize "$t") && { echo "FAIL selftest: non-empty failure list did not fail"; rm -f "$t"; exit 1; }
  grep -qx 'TEARDOWN_FAILED=1 nosuchpkg' <<< "$out" || { echo "FAIL selftest: summary '$out'"; rm -f "$t"; exit 1; }
  rm -f "$t"
  echo "SELFTEST_OK summarize"
  exit 0
fi

LIST=${1:?usage: teardown-batch.sh <list-file> [jobs] [chroot] [--probes]}
JOBS=${2:-4}
CH=${3:-44}
OUT=${TD_OUTDIR:-/tmp/teardown-batch}
DATE=$(date -u +%F)
# split the cores across the batch: unshared -jN per container starves %check
_SMP=$(( $(nproc 2>/dev/null || echo 1) / JOBS ))
[ "$_SMP" -lt 1 ] && _SMP=1
TD_SMP=${TD_SMP:-$_SMP}
export TD_SMP
R=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
mkdir -p "$OUT"
: > "$OUT/tokens.txt"
: > "$OUT/failed.txt"

one() {
  local pkg smoke rpmn _rpmn pch row rest
  case "$1" in ''|\#*) return 0 ;; esac
  pch=$CH
  if [ "$FORMAT" = probes ]; then
    # split on the first two pipes only: a smoke command carries shell pipes
    row=$1
    pkg=${row%%|*}; rest=${row#*|}
    _rpmn=${rest%%|*}; smoke=${rest#*|}
    case "${smoke##*|}" in
      4[3-9]|rawhide)
        if [ "${smoke%|*}" != "$smoke" ]; then pch=${smoke##*|}; smoke=${smoke%|*}; fi ;;
    esac
    rpmn=$_rpmn
    if [ -z "$_rpmn" ] || [ -z "$smoke" ]; then
      echo "docker-teardown: $pkg HARNESS_ERROR list-not-probes-format (need pkg|dnf-name|smoke)"
      echo "$pkg rc=harness list-format" >> "$OUT/tokens.txt"
      return 6
    fi
  else
    IFS='|' read -r pkg smoke rpmn <<< "$1"
    # probes.txt owns the chroot a package supports (otr needs glibc 2.44, i.e. F45+);
    # building it on an older chroot reads as a package failure
    if [ "${TD_CHROOT_FORCE:-0}" != 1 ] && [ -f "$R/tools/probes.txt" ]; then
      prow=$(awk -F'|' -v p="$pkg" '$1==p{print; exit}' "$R/tools/probes.txt")
      case "${prow##*|}" in
        4[3-9]|rawhide)
          [ "${prow%|*}" != "$prow" ] && pch=${prow##*|} ;;
      esac
    fi
  fi
  if [[ "$rpmn" == *" "* || "$rpmn" == /* || "$rpmn" == *=* ]]; then
    echo "TEARDOWN_${pkg}_EXIT=harness"
    echo "docker-teardown: $pkg HARNESS_ERROR list-order (rpm-name field is a command: $rpmn)"
    echo "$pkg rc=harness list-order" >> "$OUT/tokens.txt"
    return 6
  fi
  [ -n "$pkg" ] || return 0
  bash "$R/tools/teardown-fresh.sh" "$pkg" "$pch" "$smoke" "${rpmn:-$pkg}" > "$OUT/$pkg.log" 2>&1
  local rc=$?
  local line fields
  line=$(grep -hF "TEARDOWN_$pkg=" "$OUT/$pkg.log" | tail -1)
  fields=${line#*=}
  if [ -z "$fields" ]; then
    fields="rpmbuild-bb FAIL install FAIL smoke FAIL"
  fi
  echo "TEARDOWN_${pkg}_EXIT=$rc"
  echo "docker-teardown: $pkg $fields | $DATE"
  echo "$pkg rc=$rc $line" >> "$OUT/tokens.txt"
  if [ "$rc" -ne 0 ] || [[ "$fields" == *FAIL* ]]; then
    echo "$pkg rc=$rc" >> "$OUT/failed.txt"
  fi
}
export -f one
export R CH OUT DATE FORMAT TD_SMP

# preflight: refuse a list whose columns are not readable in the chosen format
first=$(grep -m1 -vE '^[[:space:]]*(#|$)' "$LIST" || true)
IFS='|' read -r _f1 _f2 _f3 <<< "$first"
if [ "$FORMAT" = probes ]; then
  if [ -z "${_f2:-}" ] || [ -z "${_f3:-}" ]; then
    echo "FATAL: $LIST is not pkg|dnf-name|smoke; probes lists need 3 columns" >&2
    exit 2
  fi
elif [[ "${_f3:-}" == *" "* || "${_f3:-}" == /* || "${_f3:-}" == *=* ]]; then
  echo "FATAL: $LIST is pkg|dnf-name|smoke; re-run with --probes" >&2
  exit 2
fi

grep -vE '^[[:space:]]*(#|$)' "$LIST" | tr '\n' '\0' | xargs -0 -P "$JOBS" -I{} bash -c 'one "$@"' _ {}
echo "logs: $OUT"
summarize "$OUT/failed.txt" || exit 1
