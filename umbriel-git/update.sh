#!/bin/bash
_update_sh_dir=$(cd "$(dirname "$0")" && pwd) || exit 1
if [ "$(pwd)" != "$_update_sh_dir" ]; then
    echo "FATAL: run update.sh from its package directory:" >&2
    echo "  cd $_update_sh_dir && bash update.sh" >&2
    exit 1
fi

SPEC_FILE="umbriel-git.spec"
GITHUB_REPO="noctalia-dev/umbriel"
PACKAGER="Ackerman-00 <no-reply>"

echo "Checking for upstream updates on $GITHUB_REPO..."

LATEST_COMMIT=$(git ls-remote https://github.com/$GITHUB_REPO.git HEAD 2>/dev/null | awk '{print $1}')

if [ -z "$LATEST_COMMIT" ]; then
    echo "Error: Failed to fetch HEAD commit."
    exit 1
fi

SHORT_COMMIT=${LATEST_COMMIT:0:7}

LATEST_TAG=$(git ls-remote --tags https://github.com/$GITHUB_REPO.git 2>/dev/null | awk '{print $2}' | sed 's|refs/tags/||;s/\^{}//' | grep -E '^v?[0-9]' | grep -vEi '(alpha|beta|rc[0-9]*|[-.]pre|[-.]dev|nightly|canary)' | sed -E 's/^v?([0-9].*)/\1 &/' | sort -V -k1,1 | tail -1 | awk '{print $2}')

if [ -n "$LATEST_TAG" ]; then
    BASE_VER=$(echo "$LATEST_TAG" | sed 's/^v//')
    echo "Latest upstream tag: $LATEST_TAG (base version: $BASE_VER)"
else
    BASE_VER=$(curl -fsSL "https://raw.githubusercontent.com/$GITHUB_REPO/$LATEST_COMMIT/meson.build" \
        | grep -oP "^\s*version:\s*'\K[^']+" | head -1)
    if [ -z "$BASE_VER" ]; then
        BASE_VER=$(curl -fsSL "https://raw.githubusercontent.com/$GITHUB_REPO/$LATEST_COMMIT/VERSION" \
            2>/dev/null | tr -d '[:space:]' | grep -E '^[0-9]+\.[0-9]+')
    fi
    echo "No upstream tags; base version from meson.build/VERSION: $BASE_VER"
fi

if [ -z "$BASE_VER" ]; then
    echo "Error: Failed to determine base version."
    exit 1
fi

USES_SCENEFX="no"
if curl -fsSL "https://raw.githubusercontent.com/$GITHUB_REPO/$LATEST_COMMIT/meson.build" 2>/dev/null | grep -q "scenefx"; then
    USES_SCENEFX="yes"
    echo "Upstream meson.build references scenefx — checking submodule pin..."
    check_scenefx_api() {
        local sha="$1"
        [ -n "$sha" ] || return 1
        local hdr
        hdr=$(curl -fsSL ${GITHUB_TOKEN:+-H "Authorization: token $GITHUB_TOKEN"} \
            "https://raw.githubusercontent.com/noctalia-dev/scenefx/$sha/include/scenefx/types/wlr_scene.h" 2>/dev/null) || return 1
        echo "$hdr" | grep -q wlr_scene_blur_set_ignore_alpha &&
        echo "$hdr" | grep -q wlr_scene_tree_set_clip &&
        echo "$hdr" | grep -q wlr_scene_output_set_sdr_white_level
    }
    SCENEFX_COMMIT=$(curl -sfL ${GITHUB_TOKEN:+-H "Authorization: token $GITHUB_TOKEN"} \
        "https://api.github.com/repos/$GITHUB_REPO/contents/subprojects/scenefx?ref=$LATEST_COMMIT" \
        | python3 -c "import sys,json; print(json.load(sys.stdin).get('sha',''))" 2>/dev/null)
    if ! check_scenefx_api "$SCENEFX_COMMIT"; then
        echo "Warning: scenefx gitlink ${SCENEFX_COMMIT:0:7} misses Umbriel patched APIs (upstream forgot to bump the submodule); falling back to umbriel branch HEAD."
        SCENEFX_COMMIT=$(curl -sfL ${GITHUB_TOKEN:+-H "Authorization: token $GITHUB_TOKEN"} \
            "https://api.github.com/repos/noctalia-dev/scenefx/commits/umbriel" \
            | python3 -c "import sys,json; print(json.load(sys.stdin).get('sha',''))" 2>/dev/null)
        if ! check_scenefx_api "$SCENEFX_COMMIT"; then
            echo "Error: even scenefx umbriel HEAD ${SCENEFX_COMMIT:0:7} lacks the patched APIs; upstream is mid-refactor."
            exit 1
        fi
    fi
else
    echo "Upstream meson.build no longer references scenefx (umbrielfx vendored) — skipping scenefx pin."
    SCENEFX_COMMIT=""
fi

CURRENT_COMMIT=$(grep -E "^%global commit" "$SPEC_FILE" | awk '{print $3}')
CURRENT_BASE_VER=$(grep "^Version:" "$SPEC_FILE" | awk '{print $2}' | sed 's/\^.*//')
CURRENT_SCENEFX=$(grep -E "^%global scenefx_commit" "$SPEC_FILE" 2>/dev/null | awk '{print $3}' || echo "")
HAS_SCENEFX_SPEC=$([ -n "$CURRENT_SCENEFX" ] && echo yes || echo no)

COMMIT_CHANGED=$([ "$CURRENT_COMMIT" != "$LATEST_COMMIT" ] && echo true || echo false)
BASE_VER_CHANGED=$([ "$CURRENT_BASE_VER" != "$BASE_VER" ] && echo true || echo false)
if [ "$USES_SCENEFX" == "yes" ]; then
    SCENEFX_CHANGED=$([ -n "$SCENEFX_COMMIT" ] && [ "$CURRENT_SCENEFX" != "$SCENEFX_COMMIT" ] && echo true || echo false)
else
    SCENEFX_CHANGED=$([ "$HAS_SCENEFX_SPEC" == "yes" ] && echo true || echo false)
fi

if [ "$COMMIT_CHANGED" == "false" ] && [ "$BASE_VER_CHANGED" == "false" ] && [ "$SCENEFX_CHANGED" == "false" ]; then
    echo "Package is already at the latest commit ($SHORT_COMMIT). No update needed."
    exit 0
fi

# cadence guard: one nightly sync per window, upstream commits every few minutes
MIN_INTERVAL_HOURS=6
if [ "$COMMIT_CHANGED" == "true" ] && [ "$BASE_VER_CHANGED" != "true" ] && [ "$SCENEFX_CHANGED" != "true" ]; then
    PIN_DATE=$(awk '/^%global gitdate/{print $3; exit}' "$SPEC_FILE")
    PIN_EPOCH=$(date -u -d "${PIN_DATE:0:4}-${PIN_DATE:4:2}-${PIN_DATE:6:2} ${PIN_DATE:8:2}:${PIN_DATE:10:2}:${PIN_DATE:12:2}" +%s 2>/dev/null || echo 0)
    AGE_H=$(( ( $(date -u +%s) - PIN_EPOCH ) / 3600 ))
    if [ "$PIN_EPOCH" -gt 0 ] && [ "$AGE_H" -lt "$MIN_INTERVAL_HOURS" ]; then
        echo "Pinned snapshot is ${AGE_H}h old (window ${MIN_INTERVAL_HOURS}h); next nightly sync later."
        exit 0
    fi
fi

[ "$COMMIT_CHANGED" == "true" ] && echo "New commit: ${CURRENT_COMMIT:0:7} -> $SHORT_COMMIT"
[ "$BASE_VER_CHANGED" == "true" ] && echo "Base version bump: $CURRENT_BASE_VER -> $BASE_VER"
if [ "$USES_SCENEFX" == "yes" ]; then
    [ "$SCENEFX_CHANGED" == "true" ] && echo "SceneFX submodule pin: ${CURRENT_SCENEFX:0:7} -> ${SCENEFX_COMMIT:0:7}"
else
    [ "$SCENEFX_CHANGED" == "true" ] && echo "SceneFX removed upstream (umbrielfx vendored) — dropping spec pin"
fi

if [ -n "$GITHUB_TOKEN" ]; then
    COMMIT_DATE_RAW=$(curl -sL -H "Authorization: token $GITHUB_TOKEN" "https://api.github.com/repos/$GITHUB_REPO/commits/$LATEST_COMMIT" | python3 -c "import sys,json; print(json.load(sys.stdin).get('commit',{}).get('committer',{}).get('date',''))" 2>/dev/null)
else
    COMMIT_DATE_RAW=$(curl -sL "https://api.github.com/repos/$GITHUB_REPO/commits/$LATEST_COMMIT" | python3 -c "import sys,json; print(json.load(sys.stdin).get('commit',{}).get('committer',{}).get('date',''))" 2>/dev/null)
fi

if [ -z "$COMMIT_DATE_RAW" ]; then
    echo "Warning: Could not fetch commit date. Using spec file date."
    GIT_DATE=$(grep "^%global gitdate" "$SPEC_FILE" | awk '{print $3}')
else
    GIT_DATE=$(echo "$COMMIT_DATE_RAW" | tr -d '\-TZ:')
fi

sed -i -E "s/^%global commit.*/%global commit          $LATEST_COMMIT/" "$SPEC_FILE"
sed -i -E "s/^%global gitdate.*/%global gitdate         $GIT_DATE/" "$SPEC_FILE"
if [ "$USES_SCENEFX" == "yes" ]; then
    if grep -q "^%global scenefx_commit" "$SPEC_FILE"; then
        sed -i -E "s/^%global scenefx_commit.*/%global scenefx_commit      $SCENEFX_COMMIT/" "$SPEC_FILE"
    else
        sed -i "/^%global gitdate/a %global scenefx_commit      $SCENEFX_COMMIT\n%global scenefx_shortcommit %(c=%{scenefx_commit}; echo \${c:0:7})" "$SPEC_FILE"
    fi
else
    sed -i -E "/^%global scenefx_commit/d" "$SPEC_FILE"
    sed -i -E "/^%global scenefx_shortcommit/d" "$SPEC_FILE"
    sed -i -E "/^Source1:.*scenefx/d" "$SPEC_FILE"
    sed -i -E "s/^%autosetup -n umbriel-%\{commit\} -a1/%autosetup -n umbriel-%{commit}/" "$SPEC_FILE"
    sed -i -E "/^rm -rf subprojects\/scenefx/d" "$SPEC_FILE"
    sed -i -E "/^mv scenefx-/d" "$SPEC_FILE"
    sed -i -E "/^# GitHub archives exclude git submodules.*scenefx/d" "$SPEC_FILE"
    sed -i -E "s/^%meson_install --skip-subprojects/%meson_install/" "$SPEC_FILE"
fi
sed -i -E "s/^Release:.*/Release:        1%{?dist}/" "$SPEC_FILE"
sed -i -E "s/^Version:.*/Version:        ${BASE_VER}^%{gitdate}git%{shortcommit}/" "$SPEC_FILE"
sed -i -E "s/-Dinit=both/-Dinit=all/" "$SPEC_FILE"

DATE_STRING=$(LC_ALL=C date +"%a %b %d %Y")
CHANGELOG_VER="${BASE_VER}^${GIT_DATE}git${SHORT_COMMIT}-1"
sed -i '/^%changelog/,$d' "$SPEC_FILE"
{
    echo "%changelog"
    echo "* $DATE_STRING $PACKAGER - $CHANGELOG_VER"
    echo "- Nightly sync with upstream main branch (Commit: $SHORT_COMMIT)"
} >> "$SPEC_FILE"

echo "Successfully patched $SPEC_FILE."
if ! grep -q "^Name:" "$SPEC_FILE"; then
    echo "FATAL: $SPEC_FILE lost its Name: header during update; restoring" >&2
    git checkout -- "$SPEC_FILE" 2>/dev/null || true
    exit 1
fi
