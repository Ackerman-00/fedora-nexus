#!/bin/bash
_update_sh_dir=$(cd "$(dirname "$0")" && pwd) || exit 1
if [ "$(pwd)" != "$_update_sh_dir" ]; then
    echo "FATAL: run update.sh from its package directory:" >&2
    echo "  cd $_update_sh_dir && bash update.sh" >&2
    exit 1
fi

SPEC_FILE="opencode-desktop.spec"
PACKAGER="Ackerman-00 <no-reply>"
UPDATE_API="https://opencode.ai/update/api/latest/desktop/opencode"
STABLE_URL="https://opencode.ai/download/stable/linux-x64-deb"

echo "Checking for upstream updates..."

LATEST_VERSION=$(curl -fsSL --max-time 30 "$UPDATE_API" 2>/dev/null | python3 -c "import sys,json; print(json.load(sys.stdin).get('version',''))" 2>/dev/null || true)
if ! printf %s "$LATEST_VERSION" | grep -qE '^[0-9]+\.[0-9]+\.[0-9]+$'; then
    LATEST_VERSION=""
fi
if [ -z "$LATEST_VERSION" ]; then
    EFFECTIVE_URL=""
    for attempt in 1 2 3; do
        EFFECTIVE_URL=$(curl -s -L -r 0-0 -o /dev/null -w '%{url_effective}' --max-time 30 "$STABLE_URL")
        LATEST_VERSION=$(echo "$EFFECTIVE_URL" | grep -oP 'files/bin/\K[0-9]+\.[0-9]+\.[0-9]+' | head -1)
        [ -n "$LATEST_VERSION" ] && break
        echo "  -> version lookup attempt $attempt failed (got: $EFFECTIVE_URL), retrying..."
        sleep 5
    done
fi

if [ -z "$LATEST_VERSION" ]; then
    echo "Error: Could not resolve version from $UPDATE_API or $STABLE_URL."
    exit 1
fi

CURRENT_VERSION=$(grep -E "^Version:" "$SPEC_FILE" | awk '{print $2}')

if [ "$LATEST_VERSION" != "$CURRENT_VERSION" ]; then
    echo "Update found: $CURRENT_VERSION -> $LATEST_VERSION"

    DEB_URL="https://opencode.ai/files/bin/$LATEST_VERSION/opencode-desktop-linux-amd64.deb"
    echo "  -> [CHECK] Verifying $DEB_URL"
    if ! curl --output /dev/null --silent --location --head --fail "$DEB_URL"; then
        echo "  -> [SKIP] DEB for $LATEST_VERSION is not published (yet). Keeping $CURRENT_VERSION."
        exit 0
    fi

    sed -i -E "s/^Version:.*/Version:        $LATEST_VERSION/" "$SPEC_FILE"
    sed -i -E "s/^Release:.*/Release:        1%{?dist}/" "$SPEC_FILE"
    sed -i -E "s|files/bin/[^/]+/opencode-desktop-linux-amd64.deb|files/bin/%{version}/opencode-desktop-linux-amd64.deb|" "$SPEC_FILE"

    echo "  -> [HASH] Computing sha256 of $DEB_URL"
    if ! SHA256=$(bash "$_update_sh_dir/../tools/fetch-sha256.sh" "$DEB_URL"); then
        echo "Error: could not download $DEB_URL for hashing." >&2
        exit 1
    fi
    if [ -n "$SHA256" ]; then
        sed -i -E "s|^# sha256:.*|# sha256: $SHA256|" "$SPEC_FILE"
    else
        echo "  -> [WARN] Could not compute sha256; pin left stale on purpose"
    fi

    DATE=$(LC_ALL=C date +"%a %b %d %Y")
    sed -i '/^%changelog/,$d' "$SPEC_FILE"
    {
        echo "%changelog"
        echo "* $DATE $PACKAGER - $LATEST_VERSION-1"
        echo "- Auto-update to upstream release $LATEST_VERSION"
    } >> "$SPEC_FILE"

    echo "Successfully patched $SPEC_FILE."
else
    echo "Package is already at $LATEST_VERSION. No update needed."
fi
if ! grep -q "^Name:" "$SPEC_FILE"; then
    echo "FATAL: $SPEC_FILE lost its Name: header during update; restoring" >&2
    git checkout -- "$SPEC_FILE" 2>/dev/null || true
    exit 1
fi
