#!/usr/bin/env bash
set -euo pipefail
if [[ "${1:-}" == "--print-mains" ]]; then
  echo "umbriel-git xdg-desktop-portal-umbriel-git helium-browser zen-browser heroic-games-launcher protonplus mangowm noctalia-greeter wlroots"
  exit 0
fi
RUN_ID="${RUN_ID:-}"
RELAY=".opencode-relay.md"
FAIL=0
changed_pkgs=""
MAINS="$(bash "${BASH_SOURCE[0]}" --print-mains)"

scope_of() { awk -v id="run_id: $2" 'f && /^run_id: /{exit} $0==id{f=1;next} f' "$1"; }

missing_changed_tokens() {
  local scope=$1 pkg=$2 tok
  for tok in plan deps artifact; do
    grep -qE "^[[:space:]]*$tok: $pkg " <<< "$scope" || echo "$tok"
  done
}

bad_teardown_tokens() {
  local scope=$1 t_pkg
  while IFS= read -r t_pkg; do
    [[ -z "$t_pkg" ]] && continue
    if [[ ! -d "$t_pkg" ]] || ! compgen -G "$t_pkg/*.spec" >/dev/null; then
      printf '%s\n' "$t_pkg"
    fi
  done < <(printf '%s' "$scope" | grep -oE 'docker-teardown: [A-Za-z0-9._+-]+' | awk '{print $2}' | sort -u)
}

if [[ "${1:-}" == "--selftest-changed" ]]; then
  rc=0
  good=$'changed: otr\nplan: otr - a - b\ndeps: otr - source: meson.build\nartifact: otr - upstream: https://x - format: tar'
  miss=$'changed: otr\nplan: otr - a - b'
  [ -z "$(missing_changed_tokens "$good" otr)" ] || { echo "FAIL selftest: complete scope reported missing tokens"; rc=1; }
  [ "$(missing_changed_tokens "$miss" otr | tr '\n' ' ')" = "deps artifact " ] || { echo "FAIL selftest: incomplete scope not reported"; rc=1; }
  [ "$(missing_changed_tokens "$good" other | tr '\n' ' ')" = "plan deps artifact " ] || { echo "FAIL selftest: other package not reported"; rc=1; }
  [ $rc -eq 0 ] && echo "changed-token selftest PASS"
  exit $rc
fi

if [[ "${1:-}" == "--selftest-teardown" ]]; then
  rc=0
  good=$'docker-teardown: wlroots chroot:44 rpmbuild-bb PASS install PASS smoke PASS | 2026-12-04'
  typo=$'docker-teardown: umbrial-git chroot:44 rpmbuild-bb PASS install PASS smoke PASS | 2026-12-04'
  [ -z "$(bad_teardown_tokens "$good")" ] || { echo "FAIL teardown selftest: a real package was reported unknown"; rc=1; }
  [ "$(bad_teardown_tokens "$typo" | tr '\n' ' ')" = "umbrial-git " ] || { echo "FAIL teardown selftest: a typo token was not rejected"; rc=1; }
  [ $rc -eq 0 ] && echo "teardown selftest PASS"
  exit $rc
fi

if [[ "${1:-}" == "--selftest-scope" ]]; then
  tmp=$(mktemp)
  printf 'run_id: 1\nstatus: complete\nrun_id: 1\nstatus: unfinished\nrun_id: 2\nstatus: complete\n' > "$tmp"
  rc=0
  first=$(scope_of "$tmp" 1)
  [ "$first" = "status: complete" ] || { echo "FAIL scope selftest: a duplicate run_id line did not end the block ($first)"; rc=1; }
  second=$(scope_of "$tmp" 2)
  [ "$second" = "status: complete" ] || { echo "FAIL scope selftest: the later block was not reached ($second)"; rc=1; }
  rm -f "$tmp"
  [ $rc -eq 0 ] && echo "scope selftest PASS"
  exit $rc
fi

echo "----- VERIFICATION REPORT -----"
if [[ -f "$RELAY" ]]; then
  if [[ -z "$RUN_ID" ]]; then
    echo "FAIL: NOT COMPLETE -- RUN_ID not set, cannot verify relay ownership"
    FAIL=1
  elif ! grep -qx "run_id: $RUN_ID" "$RELAY"; then
    echo "FAIL: NOT COMPLETE -- relay is not for this run (expected run_id: $RUN_ID)"
    FAIL=1
  else
    echo "PASS: relay run_id matches this run"
  fi

  expected=$(find . -mindepth 2 -maxdepth 2 -name '*.spec' -type f -print | wc -l)
  if [[ "$expected" -eq 0 ]]; then
    echo "FAIL: NOT COMPLETE -- no package specs found"
    FAIL=1
  fi

  scope=$(scope_of "$RELAY" "$RUN_ID")
  claims_scope=$(awk '
    /^----- VERIFICATION REPORT -----$/ { report = 1; next }
    report && /^$/ { report = 0; next }
    report { next }
    { print }
  ' <<< "$scope")

  if ! grep -qix "status: complete" <<< "$scope"; then
    echo "FAIL: NOT COMPLETE -- this run's block does not carry status: complete"
    FAIL=1
  else
    echo "PASS: status complete in this run's block"
  fi
  if ! grep -q "| package | upstream deps found |" <<< "$scope"; then
    echo "FAIL: NOT COMPLETE -- dependency audit table header missing from THIS run's block (gate requires '| package | upstream deps found |')"
    FAIL=1
  else
    echo "PASS: dependency audit table header present"
  fi

  dep_rows=$(printf '%s' "$scope" | grep -oE "^\| [a-zA-Z0-9._+-]+ \|.*\| (deps-verified|deps-fixed|version-checked|retired-stub) \|" | awk -F'|' '{gsub(/ /,"",$2); print $2}' | sort -u | wc -l || true)
  dep_rows=${dep_rows:-0}
  echo "Inventory: $expected specs; strict dependency rows: $dep_rows"
  if [[ "$dep_rows" -lt "$expected" ]]; then
    echo "FAIL: NOT COMPLETE -- every package needs deps-verified/deps-fixed/version-checked teardown evidence (or retired-stub) in THIS run's block; found $dep_rows, need $expected"
    FAIL=1
  else
    echo "PASS: strict dependency rows cover inventory"
  fi

  unproven_rows=$(printf '%s' "$scope" | grep -oE "^\| [a-zA-Z0-9._+-]+ \|.*unproven:" | awk -F'|' '{gsub(/ /,"",$2); print $2}' | sort -u | wc -l || true)
  unproven_rows=${unproven_rows:-0}
  echo "Correctness-contract rows: $unproven_rows (need $expected)"
  if [[ "$unproven_rows" -lt "$expected" ]]; then
    echo "FAIL: NOT COMPLETE -- every dependency row needs an unproven: contract in THIS run's block"
    FAIL=1
  else
    echo "PASS: correctness contract covers inventory"
  fi

  TODAY=$(date -u +%F)
  YEST=$(date -u -d yesterday +%F 2>/dev/null || date -u -v-1d +%F)
  upstream_rows=$(printf '%s' "$scope" | grep -E "upstream: [a-zA-Z0-9._+-]+ .*($TODAY|$YEST)" | grep -oE "upstream: [a-zA-Z0-9._+-]+" | awk '{print $2}' | sort -u | wc -l || true)
  upstream_rows=${upstream_rows:-0}
  echo "Upstream evidence rows (distinct packages): $upstream_rows (need $expected)"
  if [[ "$upstream_rows" -lt "$expected" ]]; then
    echo "FAIL: NOT COMPLETE -- every package needs a fresh upstream evidence row in THIS run's block"
    FAIL=1
  else
    echo "PASS: upstream evidence covers inventory"
  fi
  for pkg in $(printf '%s' "$scope" | grep -oE "^\| [a-zA-Z0-9._+-]+ \|.*\| version-checked \|" | awk -F'|' '{gsub(/ /,"",$2); print $2}' | sort -u); do
    if ! grep -qE "upstream: $pkg .*($TODAY|$YEST)" <<< "$scope"; then
      echo "FAIL: NOT COMPLETE -- $pkg is version-checked with no same-run upstream row"
      FAIL=1
    fi
  done

  if bash tools/check-workflows.sh >/tmp/check-workflows.log 2>&1; then
    echo "PASS: workflow files on main are valid"
  else
    echo "FAIL: NOT COMPLETE -- the workflow files on main are not valid:"
    grep -E '^FAIL' /tmp/check-workflows.log | head -5
    FAIL=1
  fi

  if python3 tools/relay-tables.py --selftest >/dev/null 2>&1; then
    echo "PASS: relay table generator self-test"
  else
    echo "FAIL: NOT COMPLETE -- tools/relay-tables.py --selftest fails; relay tables must be generated from evidence"
    FAIL=1
  fi

  if ! grep -q "| package | packaged version |" <<< "$scope"; then
    echo "FAIL: NOT COMPLETE -- version accuracy table missing from THIS run's block"
    FAIL=1
  else
    echo "PASS: version accuracy table present"
  fi
  for tool in "rpmspec -P" "dnf builddep" "rpmlint"; do
    if ! grep -qi "$tool.*PASS\|PASS.*$tool" <<< "$scope"; then
      echo "FAIL: NOT COMPLETE -- missing PASS evidence for $tool in THIS run's block"
      FAIL=1
    else
      echo "PASS: $tool evidence present"
    fi
  done
  if ! grep -qi "install-test table" <<< "$scope" && ! grep -qiE "\| package \| (chroot \| )?COPR build \|" <<< "$scope"; then
    echo "FAIL: NOT COMPLETE -- install-test table missing from THIS run's block"
    FAIL=1
  else
    echo "PASS: install-test table present"
  fi
  IT=$(printf '%s' "$scope" | awk -F'|' '
              /^\|/ {
                n = split($0, a, "|");
                if (n < 3) next;
                verdict = "";
                for (i = 2; i <= n; i++) {
                  c = a[i];
                  gsub(/^[ \t]+|[ \t]+$/, "", c);
                  lc = tolower(c);
                  if (lc == "pass" || lc == "ok" || lc == "installable" || lc == "fixed") { verdict = "PASS"; continue }
                  if (lc == "fail" || lc == "broken" || lc ~ /^broken[-_(]/) { verdict = "FAIL"; continue }
                  if (lc == "external" || lc == "blocked" || lc ~ /^blocked[-_(]/) { verdict = "EXTERNAL"; continue }
                }
                if (verdict == "") next;
                pkg = a[2];
                gsub(/^[ \t]+|[ \t]+$/, "", pkg);
                if (pkg == "" || pkg == "package") next;
                printf "%s %s\n", pkg, verdict;
              }' | sort -u)
  it_fail=$(grep -c ' FAIL$' <<< "$IT" || true)
  it_pass=$(grep -c ' PASS$' <<< "$IT" || true)
  if [[ "$it_fail" -gt 0 ]]; then
    echo "FAIL: NOT COMPLETE -- install-test table has $it_fail FAIL row(s): $(grep ' FAIL$' <<< "$IT" | awk '{printf "%s ", $1}')"
    FAIL=1
  fi
  if [[ $(( it_fail + it_pass )) -lt 10 ]]; then
    echo "FAIL: NOT COMPLETE -- install-test table has $(( it_fail + it_pass )) machine-readable rows, need >= 10"
    FAIL=1
  fi
  for pkg in $MAINS; do
    if ! grep -qx "$pkg PASS" <<< "$IT"; then
      if grep -qx "$pkg EXTERNAL" <<< "$IT" && grep -qiE "GAP: external.*$pkg" <<< "$scope"; then
        continue
      fi
      echo "FAIL: NOT COMPLETE -- main package '$pkg' has no PASS install-test row"
      FAIL=1
    fi
  done
  for pkg in $(awk '{print $1}' <<< "$IT"); do
    if grep -qE "docker-teardown: $pkg .*install PASS" <<< "$scope" && grep -qx "$pkg FAIL" <<< "$IT"; then
      echo "FAIL: NOT COMPLETE -- $pkg says install FAIL but has a same-run docker-teardown install PASS"
      FAIL=1
    fi
  done
  changed_line=$(grep -m1 -E "^[[:space:]]*changed:" <<< "$scope" || true)
  if [[ -z "$changed_line" ]]; then
    echo "FAIL: NOT COMPLETE -- no 'changed:' line naming the packages this run touched"
    FAIL=1
  else
    changed_pkgs=$(printf '%s' "$changed_line" | sed -E 's/^[[:space:]]*changed:[[:space:]]*//')
    for pkg in $changed_pkgs; do
      if ! grep -qx "$pkg PASS" <<< "$IT"; then
        if grep -qx "$pkg EXTERNAL" <<< "$IT" && grep -qiE "GAP: external.*$pkg" <<< "$scope"; then
          continue
        fi
        echo "FAIL: NOT COMPLETE -- changed package '$pkg' has no PASS install-test row"
        FAIL=1
      fi
      for tok in $(missing_changed_tokens "$scope" "$pkg"); do
        echo "FAIL: NOT COMPLETE -- changed package '$pkg' has no '$tok:' evidence line in this run's block"
        FAIL=1
      done    done
    echo "PASS: changed packages carry install evidence"
  fi
  for ext_pkg in $(awk '$2=="EXTERNAL"{print $1}' <<< "$IT"); do
    if ! grep -qiE "GAP: external.*$ext_pkg" <<< "$scope"; then
      echo "FAIL: NOT COMPLETE -- $ext_pkg install verdict is EXTERNAL without a GAP: external line naming it"
      FAIL=1
    fi
  done

  slice_line=$(printf '%s' "$scope" | grep -m1 -E "^teardown-slice:" || true)
  if [[ -z "$slice_line" ]]; then
    echo "FAIL: NOT COMPLETE -- teardown-slice ledger missing from THIS run's block"
    FAIL=1
  else
    slice_pkgs=$(printf '%s' "$slice_line" | sed -E 's/^teardown-slice: *//; s/ *\|.*$//')
    slice_n=$(printf '%s\n' $slice_pkgs | grep -c . || true)
    min_slice=$(( (expected + 3) / 4 ))
    if [[ "$slice_n" -lt "$min_slice" ]]; then
      echo "FAIL: NOT COMPLETE -- teardown slice has $slice_n packages, need >= $min_slice (fleet rotates within 4 runs)"
      FAIL=1
    else
      echo "PASS: teardown slice size $slice_n >= $min_slice"
    fi
    for pkg in $slice_pkgs; do
      if ! grep -qiE "docker-teardown: $pkg .*PASS.*($TODAY|$YEST)" <<< "$scope"; then
        echo "FAIL: NOT COMPLETE -- slice package '$pkg' lacks a fresh dated docker-teardown PASS"
        FAIL=1
      fi
    done
  fi

  for pkg in $(printf '%s' "$scope" | grep -oE "^\| [a-zA-Z0-9._+-]+ \|.*\| (deps-verified|deps-fixed) \|" | awk -F'|' '{gsub(/ /,"",$2); print $2}' | sort -u); do
    if ! grep -qiE "docker-teardown: $pkg .*PASS.*($TODAY|$YEST)" <<< "$scope"; then
      echo "FAIL: NOT COMPLETE -- $pkg is deps-verified with no same-run docker-teardown PASS"
      FAIL=1
    fi
  done
  for pkg in $MAINS; do
    if ! grep -qiE "docker-teardown: $pkg .*PASS.*($TODAY|$YEST)" <<< "$scope"; then
      echo "FAIL: NOT COMPLETE -- main package '$pkg' lacks fresh dated docker-teardown PASS"
      FAIL=1
    fi
    if ! grep -qiE "upstream: $pkg .*($TODAY|$YEST)" <<< "$scope"; then
      echo "FAIL: NOT COMPLETE -- main package '$pkg' lacks fresh upstream evidence"
      FAIL=1
    fi
  done
  g_decl=$(grep -ciE "^[[:space:]]*([-*][[:space:]]*)?((GAP|HOLD)[[:space:]]*:|not verified\b)" <<< "$scope" || true)
  g_head=$(grep -ciE "^[[:space:]]*([-*][[:space:]]*)?((GAP|HOLD)[[:space:]]*:|not verified\b)[^:]*:[[:space:]]*$" <<< "$scope" || true)
  g_cls=$(grep -ciE "^[[:space:]]*([-*][[:space:]]*)?((GAP|HOLD)[[:space:]]*:[[:space:]]*(external|actionable)|not verified\b.*\b(external|actionable)\b|(GAP|HOLD)[[:space:]]*:[[:space:]]*(none|nothing|n/a)\b|not verified\b[ 	]*:?[ 	]*(none|nothing|n/a)\b)" <<< "$scope" || true)
  g_act=$(grep -ciE "^[[:space:]]*([-*][[:space:]]*)?((GAP|HOLD)[[:space:]]*:[[:space:]]*actionable|not verified\b.*\bactionable\b)" <<< "$scope" || true)
  g_noreason=$(grep -ciE "^[[:space:]]*([-*][[:space:]]*)?((GAP|HOLD)[[:space:]]*:[[:space:]]*external|not verified\b.*\bexternal\b)[[:space:]]*:?[[:space:]]*$" <<< "$scope" || true)
  g_need=$(( g_decl - g_head ))
  g_unclass=$(( g_need - g_cls ))
  [ "$g_unclass" -lt 0 ] && g_unclass=0
  if [[ "$g_act" -gt 0 ]]; then
    echo "FAIL: NOT COMPLETE -- $g_act actionable gap(s)/HOLD(s) in this run's block; they must be FIXED, not named"
    FAIL=1
  fi
  if [[ "$g_unclass" -gt 0 ]]; then
    echo "FAIL: NOT COMPLETE -- $g_unclass gap(s)/HOLD(s) with no classification; use 'GAP: external - <reason>' or 'GAP: actionable - <what>'"
    FAIL=1
  fi
  if [[ "$g_noreason" -gt 0 ]]; then
    echo "FAIL: NOT COMPLETE -- $g_noreason 'external' gap(s)/HOLD(s) with no reason after the marker"
    FAIL=1
  fi
  g_ext=$(grep -ciE "^[[:space:]]*([-*][[:space:]]*)?(GAP|HOLD): external" <<< "$scope" || true)
  g_probe=$(grep -ciE "^[[:space:]]*([-*][[:space:]]*)?(GAP|HOLD): external.*\[probe:" <<< "$scope" || true)
  if [[ "$g_ext" -gt 0 && "$g_ext" -ne "$g_probe" ]]; then
    echo "FAIL: NOT COMPLETE -- $g_ext external gap(s) but $g_probe [probe:] token(s); every external gap must name the command and result that prove it"
    FAIL=1
  fi
  g_stale=0
  while IFS= read -r gap_line; do
    [ -n "$gap_line" ] || continue
    if ! grep -qE "($TODAY|$YEST)" <<< "$gap_line"; then
      g_stale=$((g_stale + 1))
    fi
  done < <(printf '%s' "$scope" | grep -iE "^[[:space:]]*([-*][[:space:]]*)?(GAP|HOLD): external" || true)
  if [[ "$g_stale" -gt 0 ]]; then
    echo "FAIL: NOT COMPLETE -- $g_stale external gap(s) carry no date from this run; a carried-over gap must be re-probed now and the probe token must name the UTC date"
    FAIL=1
  fi
  if ! grep -qiE "docker-teardown:.*PASS.*($TODAY|$YEST)" <<< "$scope"; then
    echo "FAIL: NOT COMPLETE -- no docker teardown evidence in THIS run's block"
    FAIL=1
  fi
  while IFS= read -r t_pkg; do
    [[ -z "$t_pkg" ]] && continue
    echo "FAIL: NOT COMPLETE -- docker-teardown token names '$t_pkg', which is not a package directory in this repo (a typo token proves nothing)"
    FAIL=1
  done < <(bad_teardown_tokens "$scope")
else
  echo "FAIL: NOT COMPLETE -- $RELAY missing"
  FAIL=1
fi

bad_specs=0
while IFS= read -r spec; do
  if ! grep -q '^Name:' "$spec" 2>/dev/null; then
    echo "FAIL: spec $spec missing Name:"
    bad_specs=$((bad_specs+1))
  fi
done < <(find . -mindepth 2 -maxdepth 2 -name '*.spec' -type f -print)
if [[ "$bad_specs" -gt 0 ]]; then
  FAIL=1
fi

probe_report=$(python3 tools/hunt.py probes 2>&1 || true)
if ! grep -q ' 0 findings$' <<< "$probe_report"; then
  echo "FAIL: NOT COMPLETE -- tools/probes.txt does not cover the inventory:"
  printf '%s\n' "$probe_report" | sed 's/^/  /'
  FAIL=1
else
  echo "PASS: install probes cover the inventory"
fi

d_found=$(grep -oE '^[[:space:]]*defects-found:[[:space:]]*[0-9]+' <<< "$scope" | tail -1 | grep -oE '[0-9]+' || true)
d_fixed=$(grep -oE '^[[:space:]]*defects-fixed:[[:space:]]*[0-9]+' <<< "$scope" | tail -1 | grep -oE '[0-9]+' || true)
if [[ -z "$d_found" || -z "$d_fixed" ]]; then
  echo "FAIL: NOT COMPLETE -- defects-found/defects-fixed accounting missing from THIS run's block"
  FAIL=1
elif [[ $(( d_fixed + ${g_decl:-0} )) -lt $d_found ]]; then
  echo "FAIL: NOT COMPLETE -- defects-found: $d_found but defects-fixed: $d_fixed with ${g_decl:-0} external gap(s)"
  FAIL=1
else
  echo "PASS: defect accounting ($d_found found, $d_fixed fixed, ${g_decl:-0} external)"
fi
hunt_cats=$(grep -oE '^[[:space:]]*hunt: [a-z0-9-]+' <<< "$scope" | sort -u | wc -l || true)
if [[ "$hunt_cats" -lt 8 ]]; then
  echo "FAIL: NOT COMPLETE -- only $hunt_cats hunt categories recorded, need >= 8"
  FAIL=1
else
  echo "PASS: hunt categories $hunt_cats >= 8"
fi
for cat in builds chroots upstream-versions cves pins sources probes published-nvr; do
  if ! grep -qE "^[[:space:]]*hunt: $cat " <<< "$scope"; then
    echo "FAIL: NOT COMPLETE -- mandatory hunt category '$cat' missing"
    FAIL=1
  fi
done
skills_line=$(grep -m1 -E '^[[:space:]]*skills:' <<< "$scope" || true)
if [[ -z "$skills_line" ]]; then
  echo "FAIL: NOT COMPLETE -- no 'skills:' line naming the skills loaded this run"
  FAIL=1
else
  skills_n=$(printf '%s\n' "$skills_line" | grep -oE '\b(web-research|linux-packaging|rpm-copr|security-audit|code-review|systematic-debugging|verification-before-completion|github-ops|container-validation|python-tooling|writing-for-agents|fedora-triage|repo-improvement|why-from-record)\b' | sort -u | wc -l || true)
  if [[ "$skills_n" -lt 14 ]]; then
    echo "FAIL: NOT COMPLETE -- skills: names $skills_n of the 14 required skills"
    FAIL=1
  else
    echo "PASS: all 14 skills named as loaded"
  fi
fi
today="$TODAY"; yest="$YEST"
web_line=$(grep -m1 -E "^[[:space:]]*websearch: .*($today|$yest)" <<< "$scope" || true)
if [[ -z "$web_line" ]]; then
  echo "FAIL: NOT COMPLETE -- no dated 'websearch:' line with live research for THIS run"
  FAIL=1
elif ! grep -qiE 'https?://' <<< "$web_line"; then
  echo "FAIL: NOT COMPLETE -- websearch: line carries no source URL"
  FAIL=1
else
  echo "PASS: live websearch recorded"
fi
for plan_pkg in $changed_pkgs; do
  if ! grep -qE "^[[:space:]]*plan: $plan_pkg " <<< "$scope"; then
    echo "FAIL: NOT COMPLETE -- changed package '$plan_pkg' has no pre-action plan: line"
    FAIL=1
  fi
done
for deps_pkg in $changed_pkgs; do
  if ! grep -qE "^[[:space:]]*deps: $deps_pkg " <<< "$scope"; then
    echo "FAIL: NOT COMPLETE -- changed package '$deps_pkg' has no upstream dependency check (deps:) before the fix"
    FAIL=1
  fi
done
if ! grep -qE '^[[:space:]]*deps: .*(Cargo\.toml|meson\.build|CMakeLists\.txt|go\.mod|pyproject\.toml|https?://|\.spec)' <<< "$scope"; then
  echo "FAIL: NOT COMPLETE -- deps: line has no official spec URL or full build-system source"
  FAIL=1
fi
for art_pkg in $changed_pkgs; do
  if ! grep -qE "^[[:space:]]*artifact: $art_pkg " <<< "$scope"; then
    echo "FAIL: NOT COMPLETE -- changed package '$art_pkg' has no artifact teardown (artifact:) before the fix"
    FAIL=1
  fi
done
for art_field in 'https?://' 'format:' 'fedora-deps:' 'improvements:'; do
  if ! grep -qE "^[[:space:]]*artifact: .*$art_field" <<< "$scope"; then
    echo "FAIL: NOT COMPLETE -- artifact: line missing $art_field"
    FAIL=1
  fi
done
improve_line=$(grep -m1 -E '^[[:space:]]*improve: [0-9]+ ' <<< "$scope" || true)
if [[ -z "$improve_line" ]]; then
  echo "FAIL: NOT COMPLETE -- no 'improve: <N candidates> - <top pick> - landed: ...' line"
  FAIL=1
else
  improve_n=$(printf '%s\n' "$improve_line" | sed -E 's/^[[:space:]]*improve: ([0-9]+).*/\1/')
  if [[ "$improve_n" -lt 5 ]] || ! grep -qE 'landed:[[:space:]]*[0-9a-f]{7,40}|issue[[:space:]]*#[0-9]+' <<< "$improve_line"; then
    echo "FAIL: NOT COMPLETE -- improve: needs >= 5 candidates and a landed outcome (commit or issue #)"
    FAIL=1
  else
    echo "PASS: improvement brainstorm landed"
  fi
fi
why_line=$(grep -m1 -E '^[[:space:]]*why: .*source:' <<< "$scope" || true)
if [[ -z "$why_line" ]]; then
  echo "FAIL: NOT COMPLETE -- no 'why: <subject> - source: <record>' line"
  FAIL=1
elif ! grep -qE '[0-9a-f]{7,40}|AGENTS\.md#|issue[[:space:]]*#[0-9]+|relay[[:space:]]+[0-9]+' <<< "$why_line"; then
  echo "FAIL: NOT COMPLETE -- why: line has no commit / AGENTS.md / issue / relay source"
  FAIL=1
else
  echo "PASS: why answered from the record"
fi
wait_line=$(grep -im1 -E '^[[:space:]]*([-*][[:space:]]*)?(needs-owner|waiting for (the )?owner|awaiting (the )?owner|pending owner|owner approval|human approval|needs approval|owner to apply|requires owner)' <<< "$claims_scope" || true)
owner_ask=$(grep -im1 -E 'needs[[:space:]]*-?[[:space:]]*owner|wait(ing)? for (the )?owner|ask(ing)? (the )?owner|owner.{0,20}(approv|decid|permission)|(approv|permission).{0,20}from (the )?owner|owner declined' <<< "$claims_scope" || true)
if [[ -n "$wait_line" || -n "$owner_ask" ]]; then
  echo "FAIL: NOT COMPLETE -- owner-approval/needs-owner marker in this run: ${wait_line:-$owner_ask}"
  FAIL=1
else
  echo "PASS: no owner-approval waiting"
fi

if [[ "$FAIL" -ne 0 ]]; then
  echo "FAIL: NOT COMPLETE -- agent must continue, repair gaps, and rerun verification"
  exit 1
fi
echo "PASS: VERIFICATION PASSED -- strict dependency, upstream, evidence, and install gates passed"
exit 0
