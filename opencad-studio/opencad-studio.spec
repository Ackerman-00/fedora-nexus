%global appid io.github.HakanSeven12.OpenCadStudio

%global debug_package %{nil}
%global __provides_exclude_from ^/opt/opencad-studio/.*$
%global __requires_exclude_from ^/opt/opencad-studio/.*$

Name:           opencad-studio
Version:        2026.51
Release:        2%{?dist}
Summary:        Open-source 2D/3D CAD with native DWG/DXF support

License:        GPL-3.0-only
URL:            https://www.opencadstudio.com
ExclusiveArch:  x86_64
Source0:        https://github.com/HakanSeven12/OpenCADStudio/releases/download/v2026.51/OpenCADStudio-v2026.51-linux-x86_64.AppImage
# sha256: c726cb9587d388fc4f2cbaf5fe4072a17811d7ad29727130fc350126450f45c2
Source1:        https://raw.githubusercontent.com/HakanSeven12/OpenCADStudio/v%{version}/LICENSE

BuildRequires:  binutils
BuildRequires:  squashfs-tools
BuildRequires:  coreutils
BuildRequires:  desktop-file-utils

Requires:       dbus
Requires:       fontconfig
Requires:       freetype
Requires:       libX11
Requires:       libXcursor
Requires:       libXext
Requires:       libXi
Requires:       libXinerama
Requires:       libXrandr
Requires:       libwayland-client
Requires:       libxcb
Requires:       libxkbcommon
Requires:       libxkbcommon-x11
Requires:       mesa-libGL
Requires:       mesa-dri-drivers
Requires:       vulkan-loader
Requires:       xkeyboard-config
Requires:       hicolor-icon-theme
Requires(post): gtk-update-icon-cache
Requires(postun): gtk-update-icon-cache
Recommends:     mesa-vulkan-drivers
Recommends:     xdg-desktop-portal
Recommends:     xdg-utils

%description
Open CAD Studio is an open-source 2D/3D CAD application with native DWG/DXF
read and write, built in Rust. No FreeCAD or OCCT inside: geometry kernel,
codecs and renderers are its own crates.

%prep
%setup -T -c
OFFSET=$(LC_ALL=C readelf -h %{SOURCE0} | awk 'NR==13{e_shoff=$5} NR==18{e_shentsize=$5} NR==19{e_shnum=$5} END{print e_shoff+e_shentsize*e_shnum}')
unsquashfs -q -d squashfs-root -o "$OFFSET" %{SOURCE0}
chmod go-w squashfs-root

%install
mkdir -p %{buildroot}/opt/opencad-studio
cp -a squashfs-root/usr/* %{buildroot}/opt/opencad-studio/

mkdir -p %{buildroot}%{_bindir}
cat > %{buildroot}%{_bindir}/opencad-studio <<'EOF'
#!/bin/sh
exec /opt/opencad-studio/bin/OpenCADStudio "$@"
EOF
chmod 0755 %{buildroot}%{_bindir}/opencad-studio

install -Dm0644 squashfs-root/usr/share/applications/%{appid}.desktop \
    %{buildroot}%{_datadir}/applications/%{appid}.desktop
sed -i 's|^Exec=.*|Exec=opencad-studio %F|' \
    %{buildroot}%{_datadir}/applications/%{appid}.desktop

install -Dm0644 squashfs-root/usr/share/icons/hicolor/256x256/apps/%{appid}.png \
    %{buildroot}%{_datadir}/icons/hicolor/256x256/apps/%{appid}.png

install -Dm0644 squashfs-root/usr/share/metainfo/%{appid}.metainfo.xml \
    %{buildroot}%{_datadir}/metainfo/%{appid}.metainfo.xml

desktop-file-validate %{buildroot}%{_datadir}/applications/%{appid}.desktop

install -Dm0644 %{SOURCE1} %{buildroot}%{_licensedir}/%{name}/LICENSE

find %{buildroot} \( -path '*/resources/app-update.yml' -o -path '*/resources/package-type' \) -delete 2>/dev/null || true

%files
%license %{_licensedir}/%{name}/LICENSE
%{_bindir}/opencad-studio
/opt/opencad-studio/
%{_datadir}/applications/%{appid}.desktop
%{_datadir}/icons/hicolor/*/apps/%{appid}.png
%{_datadir}/metainfo/%{appid}.metainfo.xml

%post
gtk-update-icon-cache -f -t %{_datadir}/icons/hicolor || :

%postun
gtk-update-icon-cache -f -t %{_datadir}/icons/hicolor || :

%changelog
* Mon Dec 21 2026 Ackerman-00 <no-reply> - 2026.51-2
- Declare Requires(post)/Requires(postun) gtk-update-icon-cache for scriptlets

* Mon Dec 14 2026 Ackerman-00 <no-reply> - 2026.51-1
- Auto-update to upstream release v2026.51
