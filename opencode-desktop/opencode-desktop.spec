%global debug_package %{nil}

%global __provides_exclude_from ^(/opt/OpenCode/|/usr/share/opencode/).*$
%global __requires_exclude_from ^(/opt/OpenCode/|/usr/share/opencode/).*$
%global __brp_strip_exclude_from ^(/usr/bin/opencode-desktop\.bin|/usr/share/opencode/).*$

Name:           opencode-desktop
Version:        2.6.7
Release:        4%{?dist}
Summary:        AI coding agent desktop app (native Rust client)

License:        MIT
URL:            https://opencode.ai
Source0:        https://opencode.ai/files/bin/%{version}/opencode-desktop-linux-amd64.deb
# sha256: f328f3c9c6653a03705f5e2eb962e98198183f3320816abe133cd9c8b94b0d0e

ExclusiveArch:  x86_64

BuildRequires:  binutils
BuildRequires:  tar
BuildRequires:  xz
BuildRequires:  zstd
BuildRequires:  desktop-file-utils

Requires:       alsa-lib
Requires:       at-spi2-core
Requires:       fontconfig
Requires:       hicolor-icon-theme
Requires:       libX11
Requires:       libxcb
Requires:       libxkbcommon
Requires:       libxkbcommon-x11
Requires:       libwayland-client
Requires:       ripgrep
Recommends:     pulseaudio-libs
Recommends:     vulkan-loader
Recommends:     xdg-utils

%description
OpenCode desktop app: chat sessions, background commands and subagents, file
editing, terminal, browser panel and session management driven by local or
remote models. Since 2.6.0 the desktop is a native Rust client (Rune), not
Electron. It bundles the opencode CLI sidecar it drives. For interactive CLI
use, install the upstream CLI separately; this package deliberately does not
ship a /usr/bin/opencode binary.

%prep
%setup -T -c
ar x %{SOURCE0}
for data_archive in data.tar.zst data.tar.xz data.tar.gz; do
    if [ -f "$data_archive" ]; then
        tar xf "$data_archive"
        break
    fi
done

%install
install -dm755 %{buildroot}%{_bindir} %{buildroot}%{_datadir}/opencode %{buildroot}/opt/OpenCode
install -Dm0755 usr/bin/opencode %{buildroot}%{_bindir}/opencode-desktop.bin
cp -a usr/share/opencode/. %{buildroot}%{_datadir}/opencode/
ln -s ../../usr/bin/opencode-desktop %{buildroot}/opt/OpenCode/ai.opencode

cat > %{buildroot}%{_bindir}/opencode-desktop <<'WRAPPER_EOF'
#!/bin/sh
export OPENCODE_DISABLE_AUTOUPDATE=1
exec /usr/bin/opencode-desktop.bin "$@"
WRAPPER_EOF
chmod 755 %{buildroot}%{_bindir}/opencode-desktop

install -Dm0644 usr/share/doc/opencode/LICENSE %{buildroot}%{_licensedir}/%{name}/LICENSE
install -Dm0644 usr/share/doc/opencode/THIRD_PARTY_NOTICES.md %{buildroot}%{_licensedir}/%{name}/THIRD_PARTY_NOTICES.md

icons=0
for src in usr/share/icons/hicolor/*/apps/opencode.png; do
    [ -f "$src" ] || continue
    sz=$(printf %s "$src" | cut -d/ -f5)
    install -Dm0644 "$src" %{buildroot}%{_datadir}/icons/hicolor/"$sz"/apps/opencode-desktop.png
    icons=$((icons + 1))
done
[ "$icons" -gt 0 ] || { echo "ERROR: upstream deb ships no hicolor app icon" >&2; exit 1; }

install -dm755 %{buildroot}%{_datadir}/applications/
cat > %{buildroot}%{_datadir}/applications/opencode-desktop.desktop <<'DESKTOP_EOF'
[Desktop Entry]
Type=Application
Name=OpenCode
Comment=Open source AI coding agent
Exec=opencode-desktop %U
Icon=opencode-desktop
Terminal=false
StartupWMClass=ai.opencode.desktop
MimeType=x-scheme-handler/opencode;
Categories=Development;IDE;
DESKTOP_EOF

find %{buildroot} \( -path '*/resources/app-update.yml' -o -path '*/resources/package-type' \) -delete 2>/dev/null || true

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/opencode-desktop.desktop
test -x %{buildroot}%{_bindir}/opencode-desktop.bin
test ! -e %{buildroot}%{_bindir}/opencode
test -x %{buildroot}%{_datadir}/opencode/opencode-cli
grep -qx '%{version}' %{buildroot}%{_datadir}/opencode/opencode-cli.version

%files
%license %{_licensedir}/%{name}/LICENSE
%license %{_licensedir}/%{name}/THIRD_PARTY_NOTICES.md
%{_bindir}/opencode-desktop
%{_bindir}/opencode-desktop.bin
%{_datadir}/opencode/
%{_datadir}/applications/opencode-desktop.desktop
/opt/OpenCode/
%{_datadir}/icons/hicolor/*/apps/opencode-desktop.png

%changelog
* Sat Dec 26 2026 Ackerman-00 <no-reply> - 2.6.7-4
- Require the real Fedora packages for the native client: libwayland-client (no "wayland" binary package exists) and libxkbcommon-x11 for X11 input

* Sat Dec 26 2026 Ackerman-00 <no-reply> - 2.6.7-3
- Keep %check to file assertions; executing the bundled CLI in the mock chroot is environment-sensitive (COPR 11597491), the post-install probe runs it instead

* Sat Dec 26 2026 Ackerman-00 <no-reply> - 2.6.7-2
- Ship the Rust payload as opencode-desktop.bin behind the opencode-desktop wrapper (autoupdate off) instead of /usr/bin/opencode, which shadows the CLI
- Install the full bundled CLI tree including i18n data, ship THIRD_PARTY_NOTICES, and never strip either payload binary
- Replace Electron-era Requires with the libraries the native binary actually dlopens; pulseaudio, Vulkan loader and xdg-utils are recommendations
- Validate the desktop entry and bundled CLI version in %check

* Tue Dec 22 2026 Ackerman-00 <no-reply> - 2.6.7-1
- Auto-update to upstream release 2.6.7
