%global debug_package %{nil}
# prebuilt Rust binary
%global __strip /bin/true
Name:           nimbra
Version:        0.1.65
Release:        1%{?dist}
Summary:        A calm, fast email client (native Rust/GPUI)
License:        MIT
URL:            https://nimbra.me
Source0:        https://github.com/nimbra-mail/desktop/releases/download/v%{version}/nimbra_%{version}_amd64.deb
# sha256:  bbd00dfb37134fbe1ffe2ed1e7029430db332b3a920fd56baf16e1d8696b1238
Source1:        https://raw.githubusercontent.com/nimbra-mail/desktop/v%{version}/LICENSE
BuildRequires:  binutils
BuildRequires:  desktop-file-utils
BuildRequires:  tar
BuildRequires:  xz
BuildRequires:  zstd
Requires:       hicolor-icon-theme
Requires:       libcairo.so.2()(64bit)
Requires:       libcrypto.so.3()(64bit)
Requires:       libgcc_s.so.1()(64bit)
Requires:       libgdk-3.so.0()(64bit)
Requires:       libgio-2.0.so.0()(64bit)
Requires:       libglib-2.0.so.0()(64bit)
Requires:       libgobject-2.0.so.0()(64bit)
Requires:       libgtk-3.so.0()(64bit)
Requires:       libjavascriptcoregtk-4.1.so.0()(64bit)
Requires:       libsoup-3.0.so.0()(64bit)
Requires:       libwebkit2gtk-4.1.so.0()(64bit)
Requires:       libxcb.so.1()(64bit)
Requires:       libxkbcommon.so.0()(64bit)
Requires:       libxkbcommon-x11.so.0()(64bit)
Recommends:     mesa-vulkan-drivers
Recommends:     xdg-desktop-portal
Recommends:     xdg-desktop-portal-gtk
ExclusiveArch:  x86_64

%description
Nimbra is a native email client written in Rust (GPUI): Gmail, Microsoft and
any IMAP account in one place, split inbox, snooze and reminders, with mail
kept on your computer in an encrypted offline store. This spec re-packs the
upstream DEB payload (binary, desktop entry, icons, metainfo) without
recompiling; the Debian apt source and archive keyring the DEB also ships are
deliberately not installed.

%prep
%setup -q -c -T
ar x %{SOURCE0}
if [ -f data.tar.gz ]; then
  tar xzf data.tar.gz
elif [ -f data.tar.xz ]; then
  tar xf data.tar.xz
elif [ -f data.tar.zst ]; then
  tar --zstd -xf data.tar.zst
else
  echo "ERROR: unexpected data.tar compression in upstream DEB" >&2
  exit 1
fi

%build

%install
install -Dpm0755 usr/bin/nimbra %{buildroot}%{_bindir}/nimbra
install -Dpm0755 usr/bin/nimbra-mcp %{buildroot}%{_bindir}/nimbra-mcp
install -Dpm0644 usr/share/applications/com.riangle.nimbra.desktop \
  %{buildroot}%{_datadir}/applications/com.riangle.nimbra.desktop
install -Dpm0644 usr/share/metainfo/com.riangle.nimbra.metainfo.xml \
  %{buildroot}%{_datadir}/metainfo/com.riangle.nimbra.metainfo.xml
for icon in usr/share/icons/hicolor/*/apps/com.riangle.nimbra.png; do
  size=${icon#usr/share/icons/hicolor/}
  install -Dpm0644 "$icon" %{buildroot}%{_datadir}/icons/hicolor/${size}
done
install -Dm0644 %{SOURCE1} %{buildroot}%{_licensedir}/%{name}/LICENSE

find %{buildroot} \( -path '*/resources/app-update.yml' -o -path '*/resources/package-type' \) -delete 2>/dev/null || true
%check
desktop-file-validate %{buildroot}%{_datadir}/applications/com.riangle.nimbra.desktop

%files
%license %{_licensedir}/%{name}/LICENSE
%{_bindir}/nimbra
%{_bindir}/nimbra-mcp
%{_datadir}/applications/com.riangle.nimbra.desktop
%{_datadir}/metainfo/com.riangle.nimbra.metainfo.xml
%dir %{_datadir}/icons/hicolor
%dir %{_datadir}/icons/hicolor/*
%dir %{_datadir}/icons/hicolor/*/apps
%{_datadir}/icons/hicolor/*/apps/com.riangle.nimbra.png

%changelog
* Tue Dec 15 2026 Ackerman-00 <no-reply> - 0.1.65-1
- Update to upstream release 0.1.65
- Ship nimbra-mcp from the deb payload (was unpackaged)
