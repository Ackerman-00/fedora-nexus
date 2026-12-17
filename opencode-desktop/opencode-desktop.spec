%global debug_package %{nil}

%global __provides_exclude_from ^(/opt/OpenCode/|/usr/share/opencode/).*$
%global __requires_exclude_from ^(/opt/OpenCode/|/usr/share/opencode/).*$

Name:           opencode-desktop
Version:        2.6.1
Release:        2%{?dist}
Summary:        AI coding agent desktop app

License:        MIT
URL:            https://opencode.ai
Source0:        https://opencode.ai/files/bin/%{version}/opencode-desktop-linux-amd64.deb
# sha256: e0e3860a9c898258d00994b42cfae01e8101f2bcf53b79e10810d8d501d54bb9

ExclusiveArch:  x86_64

BuildRequires:  binutils
BuildRequires:  tar
BuildRequires:  xz
BuildRequires:  zstd
BuildRequires:  desktop-file-utils

Requires:       gtk3
Requires:       nss
Requires:       libXScrnSaver
Requires:       libnotify
Requires:       at-spi2-core
Requires:       xdg-utils
Requires:       libXtst
Requires:       libuuid
Requires:       libsecret
Requires:       alsa-lib
Requires:       cups-libs
Requires:       mesa-libgbm
Requires:       libdrm
Requires:       hicolor-icon-theme

%description
OpenCode desktop app: chat sessions, background commands and subagents, file
editing, terminal, browser panel and session management driven by local or
remote models. (For the CLI, use the upstream installer instead.)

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
# upstream 2.6.x layout: single-file app at usr/bin/opencode, CLI sidecar
# at usr/share/opencode/, /opt entry is a symlink into usr/bin
install -dm755 %{buildroot}%{_bindir} %{buildroot}%{_datadir}/opencode %{buildroot}/opt/OpenCode
install -Dm0755 usr/bin/opencode %{buildroot}%{_bindir}/opencode
install -Dm0755 usr/share/opencode/opencode-cli %{buildroot}%{_datadir}/opencode/opencode-cli
install -Dm0644 usr/share/opencode/opencode-cli.version %{buildroot}%{_datadir}/opencode/opencode-cli.version
ln -s ../../usr/bin/opencode %{buildroot}/opt/OpenCode/ai.opencode
usr/share/opencode/opencode-cli --version 2>/dev/null | grep -q '^opencode v' || { echo "ERROR: bundled opencode-cli does not answer" >&2; exit 1; }

cat > %{buildroot}%{_bindir}/opencode-desktop <<WRAPPER_EOF
#!/bin/sh
export OPENCODE_DISABLE_AUTOUPDATE=1
exec %{_bindir}/opencode "\$@"
WRAPPER_EOF
chmod 755 %{buildroot}%{_bindir}/opencode-desktop


icons=0
for sz in 32x32 64x64 128x128; do
    src=$(ls usr/share/icons/hicolor/"$sz"/apps/*.png 2>/dev/null | head -1)
    [ -n "$src" ] || continue
    install -Dm0644 "$src" %{buildroot}%{_datadir}/icons/hicolor/"$sz"/apps/opencode-desktop.png
    icons=$((icons + 1))
done
[ "$icons" -gt 0 ] || { echo "ERROR: upstream deb ships no hicolor app icon" >&2; exit 1; }

install -dm755 %{buildroot}%{_datadir}/applications/
cat > %{buildroot}%{_datadir}/applications/opencode-desktop.desktop <<DESKTOP_EOF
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

desktop-file-validate %{buildroot}%{_datadir}/applications/opencode-desktop.desktop || true

find %{buildroot} \( -path '*/resources/app-update.yml' -o -path '*/resources/package-type' \) -delete 2>/dev/null || true

%files
%license usr/share/doc/opencode/LICENSE
%{_bindir}/opencode-desktop
%{_bindir}/opencode
%{_datadir}/opencode/
%{_datadir}/applications/opencode-desktop.desktop
/opt/OpenCode/
%{_datadir}/icons/hicolor/*/apps/opencode-desktop.png

%changelog
* Thu Dec 17 2026 Ackerman-00 <no-reply> - 2.6.1-2
- Fix 2.6.x payload layout: single-file app plus share/opencode CLI sidecar
* Thu Dec 17 2026 Ackerman-00 <no-reply> - 2.6.1-1
- Auto-update to upstream release 2.6.1
