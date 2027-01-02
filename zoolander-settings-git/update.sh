#!/bin/bash
_update_sh_dir=$(cd "$(dirname "$0")" && pwd) || exit 1
if [ "$(pwd)" != "$_update_sh_dir" ]; then
    echo "FATAL: run update.sh from its package directory:" >&2
    echo "  cd $_update_sh_dir && bash update.sh" >&2
    exit 1
fi

SPEC_FILE="zoolander-settings-git.spec"
API="https://git.pika-os.com/api/v1/repos/otter-shell"
PACKAGER="Ackerman-00 <no-reply>"
MACROS=(zsver geo utils conf render wayland theme ui desktop layouts config_types)
REPOS=(zoolander-settings otter-geo otter-utils otter-conf otter-render otter-wayland otter-theme otter-ui otter-desktop otter-layouts otter-config-types)
TMP=$(mktemp -d) || exit 1
trap 'rm -rf "$TMP"' EXIT

pin_for() {
    python3 - "$SPEC_FILE" "$1" "$2" <<'PYEOF'
import sys
path, repo, sha = sys.argv[1], sys.argv[2], sys.argv[3]
s = open(path).read()
needle = f"/otter-shell/{repo}/archive/"
idx = s.index(needle)
line_end = s.index("\n", idx) + 1
rest = s[line_end:]
if rest.startswith("# sha256:"):
    nl = rest.index("\n") + 1
    rest = f"# sha256: {sha}\n" + rest[nl:]
else:
    rest = f"# sha256: {sha}\n" + rest
open(path, "w").write(s[:line_end] + rest)
PYEOF
}

latest_tag() {
    curl -sSfL --retry 3 --connect-timeout 30 "$API/$1/tags?limit=20" \
        | python3 -c 'import json,re,sys
tags=[t["name"] for t in json.load(sys.stdin)]
sem=[t for t in tags if re.fullmatch(r"v\d+\.\d+\.\d+", t)]
sem.sort(key=lambda t: tuple(int(x) for x in t[1:].split(".")))
print(sem[-1] if sem else "")'
}

changed=0
base_changed=0
new=()
for i in "${!REPOS[@]}"; do
    tag=$(latest_tag "${REPOS[$i]}")
    if [ -z "$tag" ]; then
        echo "FATAL: no version tag for ${REPOS[$i]}" >&2
        exit 1
    fi
    ver=${tag#v}
    new+=("$ver")
    cur=$(grep -E "^%global ${MACROS[$i]} " "$SPEC_FILE" | awk '{print $3}')
    [ "$cur" = "$ver" ] || changed=1
    if [ "$i" -eq 0 ] && [ "$cur" != "$ver" ]; then
        base_changed=1
    fi
    echo "${MACROS[$i]}: ${cur} -> ${ver}"
done

if [ "$changed" -eq 0 ]; then
    echo "Already at the newest tags of all nine Otter sources."
    exit 0
fi

sha=()
for i in "${!REPOS[@]}"; do
    url="$API/${REPOS[$i]}/archive/v${new[$i]}.tar.gz"
    if ! curl -sSfL --retry 3 --connect-timeout 30 "$url" -o "$TMP/$i.tar.gz"; then
        echo "FATAL: download failed: $url" >&2
        exit 1
    fi
    tar -tzf "$TMP/$i.tar.gz" > /dev/null || { echo "FATAL: corrupt archive $url" >&2; exit 1; }
    sha+=("$(sha256sum "$TMP/$i.tar.gz" | awk '{print $1}')")
done

for i in "${!MACROS[@]}"; do
    sed -i -E "s/^%global ${MACROS[$i]} +.*/$(printf '%%global %-12s %s' "${MACROS[$i]}" "${new[$i]}")/" "$SPEC_FILE"
done

for i in "${!REPOS[@]}"; do
    pin_for "${REPOS[$i]}" "${sha[$i]}"
done

# otr c-deps Sources follow otter-render's fetch.sh pins at the new tag
python3 - "$SPEC_FILE" "$TMP/4.tar.gz" <<'PYEOF'
import re, sys, tarfile
spec_path, render_tar = sys.argv[1], sys.argv[2]
with tarfile.open(render_tar) as tf:
    member = next(m for m in tf.getmembers() if m.name.endswith("otr/c-deps/fetch.sh"))
    text = tf.extractfile(member).read().decode()
text = text.replace("\\\n", " ")
entries = []
for kind in ("fetch", "fetch_file"):
    for m in re.finditer(rf"^{kind}\s+(\S+)\s+(\S+)\s+([0-9a-f]{{64}})", text, re.M):
        entries.append((m.start(), m.group(1), m.group(2), m.group(3)))
entries.sort()
if not entries:
    sys.exit("FATAL: no c-deps entries parsed from fetch.sh")
lines = ["# otr c-deps cache"]
for i, (_pos, name, url, sha) in enumerate(entries, start=12):
    lines.append(f"Source{i}:{' ' * (8 - len(str(i)))} {url}#/{name}")
    lines.append(f"# sha256: {sha}")
spec = open(spec_path).read()
start = spec.index("# otr c-deps cache")
tail = spec[start:]
nl = tail.index("\n", tail.index("# sha256:", tail.rindex("# sha256:"))) + 1
spec = spec[:start] + "\n".join(lines) + "\n" + tail[nl:]
copy = "cp " + " ".join(f"%{{SOURCE{i}}}" for i in range(12, 12 + len(entries))) + " cdeps-cache/"
spec = re.sub(r"cp (?:%\{SOURCE\d+\} )+cdeps-cache/", lambda _m: copy, spec)
open(spec_path, "w").write(spec)
PYEOF

# release reset only on base version change
if [ "$base_changed" -eq 1 ]; then
    NEW_REL=1
else
    CUR_REL=$(awk '/^Release:/{print $2}' "$SPEC_FILE" | grep -oE '^[0-9]+' | head -1)
    NEW_REL=$(( ${CUR_REL:-0} + 1 ))
fi
sed -i -E "s/^Release: .*/Release:        ${NEW_REL}%{?dist}/" "$SPEC_FILE"
DATE=$(date -u "+%a %b %d %Y")
sed -i '/^%changelog/,$d' "$SPEC_FILE"
{
    echo "%changelog"
    echo "* $DATE $PACKAGER - ${new[0]}-${NEW_REL}"
    echo "- Update the Otter sources to their newest tags (settings ${new[0]},"
    echo "  geo ${new[1]}, utils ${new[2]}, conf ${new[3]}, render ${new[4]},"
    echo "  wayland ${new[5]}, theme ${new[6]}, ui ${new[7]}, desktop ${new[8]},"
    echo "  layouts ${new[9]}, config-types ${new[10]}; sha256 of every archive verified)"
} >> "$SPEC_FILE"

if ! grep -q "^Name:" "$SPEC_FILE"; then
    echo "FATAL: $SPEC_FILE lost its Name: header during update; restoring" >&2
    git checkout -- "$SPEC_FILE" 2>/dev/null || true
    exit 1
fi
echo "Updated zoolander-settings-git to ${new[0]}"
