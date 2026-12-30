%global zooland_commit   ebf59531f7afb15dfc5135700c7f5360406c0fcc
%global otter_utils_commit 298bcb6c96137348d80924746f7da0de57140d93
%global shortcommit     80d956f
%global gitdate         20261230145057
%global base_version    0.1.110

Name:           zoolander-git
Version:        %{base_version}+git%{gitdate}.%{shortcommit}
Release:        1%{?dist}
Summary:        Zoolander Wayland compositor, built from the git snapshot

License:        MIT
URL:            https://git.pika-os.com/otter-shell/zoolander
Source0:        https://git.pika-os.com/api/v1/repos/otter-shell/zoolander/archive/80d956fb1d454033ec206aab70995e8c1f5a0b59.tar.gz#/zoolander-80d956fb1d454033ec206aab70995e8c1f5a0b59.tar.gz
# sha256: f3f9c5efd0eeae9130b2063ffba52e72c1116ede1cb53902cbd42f3a3dcd5bd8
Source1:        https://git.pika-os.com/api/v1/repos/otter-shell/zooland/archive/ebf59531f7afb15dfc5135700c7f5360406c0fcc.tar.gz#/zooland-ebf59531f7afb15dfc5135700c7f5360406c0fcc.tar.gz
# sha256: 1899640403ca4c43d4a431746168fb3bbc5d01e3bf24f664a90f435b6ac11b78
Source2:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-utils/archive/298bcb6c96137348d80924746f7da0de57140d93.tar.gz#/otter-utils-298bcb6c96137348d80924746f7da0de57140d93.tar.gz
# sha256: 5c3cab2975fefa4a758dd19f344b34f7491851f03f3b0c1c34947cfc58d3c632

# built by the otr toolchain over mold: no build-id note to link
%global debug_package %{nil}
%global _missing_build_ids_terminate_build 0
%global _build_id_links none

# Private lib provides
%global __provides_exclude_from ^%{_prefix}/lib/zoolander/.*$

ExclusiveArch:  x86_64

BuildRequires:  otr >= 0.2.11
BuildRequires:  pkgconfig(libpipewire-0.3)
BuildRequires:  git
BuildRequires:  gcc
BuildRequires:  make
BuildRequires:  libdrm-devel
BuildRequires:  libgbm-devel
BuildRequires:  libinput-devel
BuildRequires:  libseat-devel
BuildRequires:  libudev-devel
BuildRequires:  libxcb-devel
BuildRequires:  freetype-devel
BuildRequires:  harfbuzz-devel
BuildRequires:  fontconfig-devel
BuildRequires:  fribidi-devel
BuildRequires:  gdk-pixbuf2-devel
BuildRequires:  cairo-devel
BuildRequires:  libxkbcommon-devel >= 1.5.0
BuildRequires:  wayland-devel
BuildRequires:  xorg-x11-server-Xwayland
BuildRequires:  pkgconfig(vulkan)
BuildRequires:  libX11-devel

Requires:       xorg-x11-server-Xwayland
Requires:       libseat
Requires:       netcat
Requires:       kmscon
Requires:       kitty
Requires:       zoolander-settings-git
Conflicts:      zoolander
Recommends:     mesa-vulkan-drivers

%description
Zoolander is a Wayland compositor built on the sibling zooland library:
nested, headless and DRM backends, rootless Xwayland, a native overview,
spatial window layouts, server-side decorations and a local control socket.
Configured in Lua; see the bundled starter config and the project docs.
Built from the git snapshot for the Nexus repository.

%prep
tar -xzf %{SOURCE0}
tar -xzf %{SOURCE1}
tar -xzf %{SOURCE2}

%build
cd zoolander
sh vendor/fetch-luajit.sh
otr run -M otter_utils=../otter-utils/otr locales/generate.otr

mkdir -p otr-out
cd otr-out
otr build ../otr/native_main.otr --release --cpu baseline \
    -rpath '$ORIGIN/../lib/zoolander' -o zoolander
otr build ../otr/bell_player.otr ../otr/bell_audio_ffi.c --release --cpu baseline \
    --lib shared --pkg-config libpipewire-0.3 -I .. -o libzoolander_bell.so
otr build ../otr/audio_visualizer/capture_lib.otr ../otr/bell_audio_ffi.c ../otr/audio_visualizer/capture_ffi.c --release --cpu baseline \
    --lib shared --pkg-config libpipewire-0.3 -I .. -o libzoolander_audio_visualizer.so
otr build ../wsi/layer.otr --release --cpu baseline --lib shared \
    -l wayland-client -l xcb -l X11-xcb -o libVkLayer_zoolander_wsi.so
otr run ../wsi/manifest.otr -- %{_libdir}/libVkLayer_zoolander_wsi.so > zoolander_wsi.json

%install
cd zoolander/otr-out
install -D -m 0755 zoolander %{buildroot}%{_bindir}/zoolander
install -D -m 0644 libzoolander_bell.so %{buildroot}%{_prefix}/lib/zoolander/libzoolander_bell.so
install -D -m 0644 libzoolander_audio_visualizer.so %{buildroot}%{_prefix}/lib/zoolander/libzoolander_audio_visualizer.so
install -D -m 0644 libVkLayer_zoolander_wsi.so %{buildroot}%{_libdir}/libVkLayer_zoolander_wsi.so
install -D -m 0644 zoolander_wsi.json %{buildroot}%{_datadir}/vulkan/implicit_layer.d/zoolander_wsi.x86_64.json
install -D -m 0755 ../zoolanderctl %{buildroot}%{_bindir}/zoolanderctl
install -D -m 0755 ../debian/zoolander-session %{buildroot}%{_bindir}/zoolander-session
# F45 kmscon DRM master
cat > /tmp/zoolander-session-guard <<'ZSguard'
# Zoolander session identity (settings app checks this)
export XDG_CURRENT_DESKTOP=Zoolander
export XDG_SESSION_DESKTOP=Zoolander
if [ -z "${WAYLAND_DISPLAY:-}" ] && [ -z "${DISPLAY:-}" ] &&
   [ -n "${XDG_VTNR:-}" ] && [ "${ZOOLANDER_KMS_GUI:-}" != 1 ] &&
   command -v kmscon-launch-gui >/dev/null 2>&1 &&
   systemctl is-active --quiet "kmsconvt@tty${XDG_VTNR}.service" 2>/dev/null; then
    ZOOLANDER_KMS_GUI=1 exec kmscon-launch-gui "$0" "$@"
fi
ZSguard
awk '/^\/usr\/bin\/zoolander "\$@"/ && !done {while ((getline l < "/tmp/zoolander-session-guard") > 0) print l; done=1} {print}' \
    %{buildroot}%{_bindir}/zoolander-session > /tmp/zs.new
install -m 0755 /tmp/zs.new %{buildroot}%{_bindir}/zoolander-session
install -d %{buildroot}%{_datadir}/wayland-sessions
sed -e 's|^Exec=/usr/local/bin/.*|Exec=/usr/bin/zoolander-session|' -e 's|^TryExec=/usr/local/bin/.*|TryExec=/usr/bin/zoolander-session|' ../zoolander.desktop > %{buildroot}%{_datadir}/wayland-sessions/zoolander.desktop
install -D -m 0644 ../zoolander-portals.conf %{buildroot}%{_datadir}/xdg-desktop-portal/zoolander-portals.conf
otr run ../../otter-utils/otr/i18n_tool.otr -- desktop ../locales %{buildroot}%{_datadir}/wayland-sessions/zoolander.desktop
install -d %{buildroot}%{_datadir}/zoolander/config
install -m 0644 ../config/starter/*.lua %{buildroot}%{_datadir}/zoolander/config/
install -d %{buildroot}%{_datadir}/zoolander/sounds
install -m 0644 ../share/zoolander/sounds/*.wav %{buildroot}%{_datadir}/zoolander/sounds/
# Working terminal keybind, raw XKB keysym for Return
sed -i -e 's|zl.exec_command("otter-term")|zl.exec_command("kitty")|' \
       -e 's|zl.KEY_RETURN|0xff0d|' \
    %{buildroot}%{_datadir}/zoolander/config/keybinds.lua
# Drop Otter autostart block (otter-shell not packaged here)
sed -i '/-- Without a shell profile/,/^end$/d' %{buildroot}%{_datadir}/zoolander/config/init.lua


%files
%license zoolander/LICENSE
%doc zoolander/README.md
%caps(cap_sys_nice+ep) %{_bindir}/zoolander
%{_bindir}/zoolanderctl
%{_bindir}/zoolander-session
%{_datadir}/wayland-sessions/zoolander.desktop
%{_datadir}/xdg-desktop-portal/zoolander-portals.conf
%{_datadir}/zoolander/
%{_datadir}/vulkan/implicit_layer.d/zoolander_wsi.x86_64.json
%{_prefix}/lib/zoolander/
%{_libdir}/libVkLayer_zoolander_wsi.so

%post
if [ "$1" -eq 1 ]; then
    echo
    echo "  Zoolander installed."
    echo "  Documentation: https://docs.otter-shell.org/zoolander/overview"
    echo
fi

%changelog
* Wed Dec 30 2026 Ackerman-00 <no-reply> - 0.1.110+git20261230145057.80d956f-1
- Nightly sync with upstream main branch (Commit: 80d956f)
