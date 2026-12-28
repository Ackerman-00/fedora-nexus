#!/bin/bash
_update_sh_dir=$(cd "$(dirname "$0")" && pwd) || exit 1
if [ "$(pwd)" != "$_update_sh_dir" ]; then
    echo "FATAL: run update.sh from its package directory:" >&2
    echo "  cd $_update_sh_dir && bash update.sh" >&2
    exit 1
fi

SPEC_FILE="rustypipe-botguard.spec"
CODEBERG_REPO="ThetaDev/rustypipe-botguard"
ASSET="rustypipe-botguard-x86_64-unknown-linux-gnu.tar.xz"
PACKAGER="Ackerman-00 <no-reply>"

echo "Checking Codeberg releases for $CODEBERG_REPO..."

LATEST_TAG=$(python3 -c "
import json,sys,time,urllib.request
url = 'https://codeberg.org/api/v1/repos/$CODEBERG_REPO/releases?limit=5'
for attempt in range(3):
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'nexus-update'})
        rels = json.load(urllib.request.urlopen(req, timeout=30))
        stable = [r['tag_name'] for r in rels if not r.get('draft') and not r.get('prerelease')]
        print(stable[0] if stable else '')
        break
    except Exception as exc:
        if attempt == 2:
            print(f'Codeberg API failed: {exc}', file=sys.stderr)
            sys.exit(1)
        time.sleep(5)
")
LATEST_VERSION=${LATEST_TAG#v}

if [ -z "$LATEST_VERSION" ]; then
    echo "  -> [SKIP] Release feed unreachable. Keeping $(grep -E '^Version:' "$SPEC_FILE" | awk '{print $2}')."
    exit 0
fi

CURRENT_VERSION=$(grep -E "^Version:" "$SPEC_FILE" | awk '{print $2}')

if [ "$LATEST_VERSION" == "$CURRENT_VERSION" ]; then
    echo "  -> [OK] Package is already at $CURRENT_VERSION. No update needed."
    exit 0
fi

echo "  -> [UPDATE] $CURRENT_VERSION -> $LATEST_VERSION"

ASSET_URL="https://codeberg.org/$CODEBERG_REPO/releases/download/${LATEST_TAG}/rustypipe-botguard-${LATEST_VERSION}-x86_64-unknown-linux-gnu.tar.xz"
echo "  -> [CHECK] Verifying $ASSET_URL"
if ! NEW_SHA=$(bash "$_update_sh_dir/../tools/fetch-sha256.sh" "$ASSET_URL" --http1.1); then
    NEW_SHA=""
fi
if [ -z "$NEW_SHA" ]; then
    echo "  -> [SKIP] Upstream asset for $LATEST_TAG is not fetchable (yet). Keeping $CURRENT_VERSION."
    exit 0
fi


sed -i -E "s/^Version:.*/Version:        $LATEST_VERSION/" "$SPEC_FILE"
sed -i -E "s/^Release:.*/Release:        1%{?dist}/" "$SPEC_FILE"
CUR_SRC=$(grep -m1 '^Source0:' "$SPEC_FILE" | sed 's/^Source0:[[:space:]]*//')
if [ "$(printf '%s' "$CUR_SRC" | sed "s|%{version}|$LATEST_VERSION|g")" != "$ASSET_URL" ]; then
  sed -i -E "s|^Source0:.*|Source0:        $ASSET_URL|" "$SPEC_FILE"
fi
sed -i -E "s/^# sha256:.*/# sha256: $NEW_SHA/" "$SPEC_FILE"

DATE=$(LC_ALL=C date +"%a %b %d %Y")
CHANGELOG_ENTRY="* $DATE $PACKAGER - $LATEST_VERSION-1\n- Auto-update to upstream release $LATEST_TAG (sha256 refreshed)\n"
if grep -q '^%changelog' "$SPEC_FILE"; then
    sed -i "0,/^%changelog$/s//%changelog\n$CHANGELOG_ENTRY/" "$SPEC_FILE"
else
    printf '\n%%changelog\n%b' "$CHANGELOG_ENTRY" >> "$SPEC_FILE"
fi

echo "  -> [DONE] Successfully patched $SPEC_FILE."
if ! grep -q "^Name:" "$SPEC_FILE"; then
    echo "FATAL: $SPEC_FILE lost its Name: header during update; restoring" >&2
    git checkout -- "$SPEC_FILE" 2>/dev/null || true
    exit 1
fi
