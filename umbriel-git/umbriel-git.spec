%global commit          c11876453ff379ff13d19bcaef02ce205c0003cc
%global shortcommit     %(c=%{commit}; echo ${c:0:7})
%global gitdate         20261211050722

%global _lto_cflags %{nil}

Name:           umbriel-git
Version:        1.0.0^%{gitdate}git%{shortcommit}
Release:        2%{?dist}
Summary:        Wayland compositor with scrolling and dwindle layouts

License:        MIT
URL:            https://github.com/noctalia-dev/umbriel
Source0:        %{url}/archive/%{commit}/umbriel-%{shortcommit}.tar.gz

ExclusiveArch:  x86_64 aarch64

BuildRequires:  gcc-c++
BuildRequires:  git
BuildRequires:  meson >= 1.3
BuildRequires:  ninja-build
BuildRequires:  systemd-rpm-macros
BuildRequires:  pkgconfig(libsystemd) >= 243
BuildRequires:  pkgconfig(wlroots-0.20) >= 0.20.2
BuildRequires:  pkgconfig(wayland-scanner)
BuildRequires:  pkgconfig(wayland-server) >= 1.24
BuildRequires:  pkgconfig(wayland-client)
BuildRequires:  pkgconfig(wayland-protocols) >= 1.47
BuildRequires:  pkgconfig(xkbcommon) >= 1.10.0
BuildRequires:  pkgconfig(libinput) >= 1.29
BuildRequires:  pkgconfig(libei-1.0) >= 1.3
BuildRequires:  pkgconfig(libeis-1.0) >= 1.3
BuildRequires:  pkgconfig(pixman-1) >= 0.43.0
BuildRequires:  pkgconfig(libdisplay-info) >= 0.3.0
BuildRequires:  pkgconfig(libdrm) >= 2.4.129
BuildRequires:  pkgconfig(glib-2.0)
BuildRequires:  pkgconfig(cairo)
BuildRequires:  pkgconfig(pangocairo)
BuildRequires:  pkgconfig(tomlplusplus)
BuildRequires:  pkgconfig(nlohmann_json)
BuildRequires:  pkgconfig(egl)
BuildRequires:  pkgconfig(glesv2)
BuildRequires:  pkgconfig(gbm)
BuildRequires:  pkgconfig(jemalloc)
BuildRequires:  pkgconfig(lcms2)
BuildRequires:  pkgconfig(xcb)
BuildRequires:  pkgconfig(xcb-shape)
BuildRequires:  pkgconfig(xcb-icccm)
BuildRequires:  pkgconfig(xcb-ewmh)
BuildRequires:  pkgconfig(xcb-randr)
BuildRequires:  pkgconfig(xcb-render)
BuildRequires:  pkgconfig(libudev)

Requires:       xorg-x11-server-Xwayland%{?_isa}
Requires:       xdg-desktop-portal-umbriel-git
Requires:       mesa-dri-drivers
Requires:       mesa-libEGL
Requires:       xdg-desktop-portal
Recommends:     xdg-desktop-portal-gtk
Requires:       systemd
Recommends:     dinit
Requires:       dbus-daemon
Requires:       dbus-tools
Requires:       kmscon
Recommends:     liberation-fonts

Provides:       umbriel = %{version}-%{release}
Provides:       wayland-compositor
Conflicts:      umbriel

%description
Umbriel is a Wayland compositor designed for daily use, with scrolling and
dwindle layouts, per-output workspaces, window rules, blur, shadows, and
fluid animations. Built in C++23 on wlroots and the Noctalia SceneFX fork,
with X11 support from wlroots' native Xwayland integration (requires the
Xwayland binary on PATH) and portal screen capture and sharing
by xdg-desktop-portal-umbriel.
Compiled specifically for the Nexus repository via automated Git snapshot.

%prep
%autosetup -n umbriel-%{commit}
# F45 kmscon DRM master
cat > /tmp/umbriel-kmscon-block <<'KMSBLOCK'

# F45 kmscon DRM master
if [ -z "${WAYLAND_DISPLAY:-}" ] && [ -z "${DISPLAY:-}" ] &&
   [ -z "${WAYLAND_SOCKET:-}" ] && [ -n "${XDG_VTNR:-}" ] &&
   [ "${UMBRIEL_KMS_GUI:-}" != 1 ] &&
   command -v kmscon-launch-gui >/dev/null 2>&1 &&
   systemctl is-active --quiet "kmsconvt@tty${XDG_VTNR}.service" 2>/dev/null; then
    UMBRIEL_KMS_GUI=1 exec kmscon-launch-gui "$0" "$@"
fi
KMSBLOCK
sed -i '1r /tmp/umbriel-kmscon-block' data/start-umbriel.in
sh -n data/start-umbriel.in

%build
%meson -Db_lto=true -Dtests=disabled -Dharness=disabled \
    -Dtracy=disabled -Djemalloc=enabled -Dlcms2=enabled -Dinit=both
%meson_build

%install
%meson_install

find %{buildroot} \( -path '*/resources/app-update.yml' -o -path '*/resources/package-type' \) -delete 2>/dev/null || true
%post
%systemd_user_post umbriel.service

%preun
%systemd_user_preun umbriel.service

%postun
%systemd_user_postun umbriel.service

%files
%license LICENSE
%doc README.md
%{_bindir}/umbriel
%{_bindir}/start-umbriel
%dir %{_datadir}/umbriel
%config(noreplace) %{_datadir}/umbriel/config.toml
%{_datadir}/umbriel/effects/
%{_datadir}/wayland-sessions/umbriel.desktop
%{_userunitdir}/umbriel.service
%{_userunitdir}/umbriel-session.target
%{_userunitdir}/umbriel-shutdown.target
%{_prefix}/lib/dinit.d/user/umbriel
%{_prefix}/lib/dinit.d/user/umbriel-session

%changelog
* Fri Dec 11 2026 Ackerman-00 <no-reply> - 1.0.0^20261211050722gitc118764-2
- Recommend xdg-desktop-portal-gtk: upstream umbriel-portals.conf routes
  default and FileChooser fallback to gtk, which no spec declared before

* Fri Dec 11 2026 Ackerman-00 <no-reply> - 1.0.0^20261211050722gitc118764-1
- Nightly sync with upstream main branch (Commit: c118764)
