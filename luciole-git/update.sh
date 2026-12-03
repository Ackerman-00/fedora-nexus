#!/bin/bash
_update_sh_dir=$(cd "$(dirname "$0")" && pwd) || exit 1
if [ "$(pwd)" != "$_update_sh_dir" ]; then
    echo "FATAL: run update.sh from its package directory:" >&2
    echo "  cd $_update_sh_dir && bash update.sh" >&2
    exit 1
fi

SPEC_FILE="luciole-git.spec"
GITHUB_REPO="noctalia-dev/luciole"
PACKAGER="Ackerman-00 <no-reply>"
MIN_INTERVAL_HOURS=6

echo "Checking for upstream updates on $GITHUB_REPO..."

LATEST_COMMIT=$(git ls-remote https://github.com/$GITHUB_REPO.git HEAD 2>/dev/null | awk '{print $1}')
if [ -z "$LATEST_COMMIT" ]; then
    echo "Error: Failed to fetch HEAD commit."
    exit 1
fi

SHORT_COMMIT=${LATEST_COMMIT:0:7}
CURRENT_COMMIT=$(grep -E "^%global commit" "$SPEC_FILE" | awk '{print $3}')
if [ "$CURRENT_COMMIT" = "$LATEST_COMMIT" ]; then
    echo "Package is already at the latest commit ($SHORT_COMMIT). No update needed."
    exit 0
fi

BASE_VER=$(curl -fsSL "https://raw.githubusercontent.com/$GITHUB_REPO/$LATEST_COMMIT/VERSION" \
    | tr -d '[:space:]' | grep -E '^[0-9]+\.[0-9]+')
CURRENT_BASE_VER=$(grep "^Version:" "$SPEC_FILE" | awk '{print $2}' | sed 's/\^.*//')
if [ -z "$BASE_VER" ]; then
    echo "Error: Failed to read the upstream VERSION file."
    exit 1
fi

PIN_DATE=$(awk '/^%global gitdate/{print $3; exit}' "$SPEC_FILE")
PIN_EPOCH=$(date -u -d "${PIN_DATE:0:4}-${PIN_DATE:4:2}-${PIN_DATE:6:2} ${PIN_DATE:8:2}:${PIN_DATE:10:2}:${PIN_DATE:12:2}" +%s 2>/dev/null || echo 0)
AGE_H=$(( ( $(date -u +%s) - PIN_EPOCH ) / 3600 ))
if [ "$PIN_EPOCH" -gt 0 ] && [ "$BASE_VER" = "$CURRENT_BASE_VER" ] && [ "$AGE_H" -lt "$MIN_INTERVAL_HOURS" ]; then
    echo "Pinned snapshot is ${AGE_H}h old (window ${MIN_INTERVAL_HOURS}h); next nightly sync later."
    exit 0
fi

echo "New commit: ${CURRENT_COMMIT:0:7} -> $SHORT_COMMIT"
[ "$CURRENT_BASE_VER" != "$BASE_VER" ] && echo "Base version bump: $CURRENT_BASE_VER -> $BASE_VER"

TARBALL_URL="https://github.com/$GITHUB_REPO/archive/$LATEST_COMMIT/luciole-$SHORT_COMMIT.tar.gz"
WORKDIR=$(mktemp -d)
trap 'rm -rf "$WORKDIR"' EXIT
if ! curl -fsSL --retry 3 --connect-timeout 30 "$TARBALL_URL" -o "$WORKDIR/src.tar.gz"; then
    echo "FATAL: cannot fetch $TARBALL_URL" >&2
    exit 1
fi
if ! tar -tzf "$WORKDIR/src.tar.gz" > /dev/null; then
    echo "FATAL: corrupt source tarball" >&2
    exit 1
fi
TARBALL_VER=$(tar -xzOf "$WORKDIR/src.tar.gz" "luciole-$LATEST_COMMIT/VERSION" 2>/dev/null | tr -d '[:space:]')
if [ "$TARBALL_VER" != "$BASE_VER" ]; then
    echo "FATAL: internal VERSION $TARBALL_VER disagrees with $BASE_VER" >&2
    exit 1
fi
NEW_SHA=$(sha256sum "$WORKDIR/src.tar.gz" | awk '{print $1}')

if [ -n "${GITHUB_TOKEN:-}" ]; then
    COMMIT_DATE_RAW=$(curl -sL -H "Authorization: token $GITHUB_TOKEN" "https://api.github.com/repos/$GITHUB_REPO/commits/$LATEST_COMMIT" | python3 -c "import sys,json; print(json.load(sys.stdin).get('commit',{}).get('committer',{}).get('date',''))" 2>/dev/null)
else
    COMMIT_DATE_RAW=$(curl -sL "https://api.github.com/repos/$GITHUB_REPO/commits/$LATEST_COMMIT" | python3 -c "import sys,json; print(json.load(sys.stdin).get('commit',{}).get('committer',{}).get('date',''))" 2>/dev/null)
fi
if [ -z "$COMMIT_DATE_RAW" ]; then
    GIT_DATE=$PIN_DATE
else
    GIT_DATE=$(echo "$COMMIT_DATE_RAW" | tr -d '\-TZ:')
fi

sed -i -E "s/^%global commit.*/%global commit          $LATEST_COMMIT/" "$SPEC_FILE"
sed -i -E "s/^%global gitdate.*/%global gitdate         $GIT_DATE/" "$SPEC_FILE"
sed -i -E "s/^Release:.*/Release:        1%{?dist}/" "$SPEC_FILE"
sed -i -E "s/^Version:.*/Version:        ${BASE_VER}^%{gitdate}git%{shortcommit}/" "$SPEC_FILE"
sed -i -E "0,/^# sha256:.*/s//# sha256: $NEW_SHA/" "$SPEC_FILE"

if ! grep -q "^# sha256: $NEW_SHA" "$SPEC_FILE" || ! grep -q "^Name:" "$SPEC_FILE"; then
    echo "FATAL: $SPEC_FILE lost its header or source pin" >&2
    git checkout -- "$SPEC_FILE" 2>/dev/null || true
    exit 1
fi

DATE_STRING=$(LC_ALL=C date +"%a %b %d %Y")
CHANGELOG_VER="${BASE_VER}^${GIT_DATE}git${SHORT_COMMIT}-1"
sed -i '/^%changelog/,$d' "$SPEC_FILE"
{
    echo "%changelog"
    echo "* $DATE_STRING $PACKAGER - $CHANGELOG_VER"
    echo "- Nightly sync with upstream main branch (Commit: $SHORT_COMMIT)"
} >> "$SPEC_FILE"

echo "Successfully patched $SPEC_FILE."
