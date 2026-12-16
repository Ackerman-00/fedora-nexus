%global debug_package %{nil}
# prebuilt Rust binary
%global __strip /bin/true
# private WebKit payload
%global __provides_exclude_from ^%{_prefix}/lib/nimbra/.*$
%global __requires_exclude_from ^%{_prefix}/lib/nimbra/.*$
%global __requires_exclude ^libWPEWebKit-2[.]0[.]so[.]1
Name:           nimbra
Version:        0.1.66
Release:        3%{?dist}
Summary:        A calm, fast email client (native Rust/GPUI)
License:        MIT
URL:            https://nimbra.me
Source0:        https://github.com/nimbra-mail/desktop/releases/download/v%{version}/nimbra_%{version}_amd64.deb
# sha256:  4789eff0272035eb149b29161c2a40e015cc86616ed1b96b25535b10130c4755
Source1:        https://raw.githubusercontent.com/nimbra-mail/desktop/v%{version}/LICENSE
BuildRequires:  binutils
BuildRequires:  desktop-file-utils
BuildRequires:  tar
BuildRequires:  xz
BuildRequires:  zstd
Requires:       bubblewrap
Requires:       glib-networking
Requires:       hicolor-icon-theme
Requires:       xdg-dbus-proxy
Requires:       libEGL.so.1()(64bit)
Requires:       libGLESv2.so.2()(64bit)
Requires:       libatk-1.0.so.0()(64bit)
Requires:       libatk-bridge-2.0.so.0()(64bit)
Requires:       libatomic.so.1()(64bit)
Requires:       libdrm.so.2()(64bit)
Requires:       libepoxy.so.0()(64bit)
Requires:       libexpat.so.1()(64bit)
Requires:       libfontconfig.so.1()(64bit)
Requires:       libfreetype.so.6()(64bit)
Requires:       libgbm.so.1()(64bit)
Requires:       libgcrypt.so.20()(64bit)
Requires:       libgmodule-2.0.so.0()(64bit)
Requires:       libharfbuzz.so.0()(64bit)
Requires:       liblcms2.so.2()(64bit)
Requires:       liblzma.so.5()(64bit)
Requires:       libpng16.so.16()(64bit)
Requires:       libseccomp.so.2()(64bit)
Requires:       libsoup-3.0.so.0()(64bit)
Requires:       libsqlite3.so.0()(64bit)
Requires:       libstdc++.so.6()(64bit)
Requires:       libtasn1.so.6()(64bit)
Requires:       libvulkan.so.1()(64bit)
Requires:       libwebp.so.7()(64bit)
Requires:       libwebpdemux.so.2()(64bit)
Requires:       libwebpmux.so.3()(64bit)
Requires:       libz.so.1()(64bit)
Recommends:     hunspell-en
Recommends:     mesa-dri-drivers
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
deliberately not installed. The WebKit build the client renders with ships in
the payload under /usr/lib/nimbra, which the binary reaches through its
$ORIGIN/../lib/nimbra runpath.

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
install -d %{buildroot}%{_prefix}/lib
cp -a usr/lib/nimbra %{buildroot}%{_prefix}/lib/
# unversioned link reaches no runtime
rm -f %{buildroot}%{_prefix}/lib/nimbra/libWPEWebKit-2.0.so
install -Dm0644 %{SOURCE1} %{buildroot}%{_licensedir}/%{name}/LICENSE

find %{buildroot} \( -path '*/resources/app-update.yml' -o -path '*/resources/package-type' \) -delete 2>/dev/null || true
%check
desktop-file-validate %{buildroot}%{_datadir}/applications/com.riangle.nimbra.desktop
test -x %{buildroot}%{_prefix}/lib/nimbra/wpe-webkit-2.0/WPEWebProcess
test -f %{buildroot}%{_prefix}/lib/nimbra/libWPEWebKit-2.0.so.1
# the binary must resolve its WPE soname from the payload, not a system rpath
ldd %{buildroot}%{_bindir}/nimbra | grep -q 'libWPEWebKit-2\.0\.so\.1 => /'

%files
%license %{_licensedir}/%{name}/LICENSE
%{_bindir}/nimbra
%{_bindir}/nimbra-mcp
%{_prefix}/lib/nimbra
%{_datadir}/applications/com.riangle.nimbra.desktop
%{_datadir}/metainfo/com.riangle.nimbra.metainfo.xml
%dir %{_datadir}/icons/hicolor
%dir %{_datadir}/icons/hicolor/*
%dir %{_datadir}/icons/hicolor/*/apps
%{_datadir}/icons/hicolor/*/apps/com.riangle.nimbra.png

%changelog
* Wed Dec 16 2026 Ackerman-00 <no-reply> - 0.1.66-3
- Fail the build when the binary cannot resolve its bundled WPE soname, so
  a future payload reshuffle cannot ship an installable-but-unloadable RPM

* Wed Dec 16 2026 Ackerman-00 <no-reply> - 0.1.66-2
- Install the bundled WebKit payload under /usr/lib/nimbra: 0.1.66 links
  libWPEWebKit-2.0.so.1 from its own tree, so the shipped RPM was
  uninstallable and the client could not start
- Replace the GTK3/WebKitGTK Requires with the payload's real sonames plus
  glib-networking, bubblewrap and xdg-dbus-proxy; keep the private tree out
  of global Provides and Requires

* Wed Dec 16 2026 Ackerman-00 <no-reply> - 0.1.66-1
- Update to upstream release 0.1.66
