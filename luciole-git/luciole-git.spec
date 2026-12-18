%global commit          bc3dab1cc8575fecc2048980fadfca94d58151f2
%global shortcommit    %(c=%{commit}; echo ${c:0:7})
%global gitdate         20261218143912

Name:           luciole-git
Version:        1.2.0^%{gitdate}git%{shortcommit}
Release:        1%{?dist}
Summary:        Native Wayland file manager using Noctalia rendering and controls

License:        MIT
URL:            https://github.com/noctalia-dev/luciole
Source0:        %{url}/archive/%{commit}/luciole-%{shortcommit}.tar.gz
# sha256: 7d2d5fbf5f05aada7c77480a39f96ecf9814266708de3eac888a482f23a52499

ExclusiveArch:  x86_64

BuildRequires:  gcc-c++ >= 16
BuildRequires:  meson >= 1.1
BuildRequires:  ninja-build
BuildRequires:  stb_image_resize2-devel
BuildRequires:  pkgconfig(wayland-protocols) >= 1.49
BuildRequires:  pkgconfig(wayland-scanner)
BuildRequires:  pkgconfig(wayland-client)
BuildRequires:  pkgconfig(wayland-egl)
BuildRequires:  pkgconfig(wayland-cursor)
BuildRequires:  pkgconfig(egl)
BuildRequires:  pkgconfig(glesv2)
BuildRequires:  pkgconfig(glib-2.0)
BuildRequires:  pkgconfig(gio-2.0) >= 2.76
BuildRequires:  pkgconfig(gio-unix-2.0) >= 2.76
BuildRequires:  pkgconfig(libcurl) >= 7.85
BuildRequires:  pkgconfig(libxml-2.0) >= 2.9
BuildRequires:  pkgconfig(freetype2)
BuildRequires:  pkgconfig(fontconfig)
BuildRequires:  pkgconfig(cairo)
BuildRequires:  pkgconfig(cairo-ft)
BuildRequires:  pkgconfig(pango) >= 1.50
BuildRequires:  pkgconfig(pangocairo)
BuildRequires:  pkgconfig(pangoft2)
BuildRequires:  pkgconfig(harfbuzz)
BuildRequires:  pkgconfig(xkbcommon)
BuildRequires:  pkgconfig(gdk-pixbuf-2.0) >= 2.42
BuildRequires:  pkgconfig(librsvg-2.0)
BuildRequires:  pkgconfig(libpng)
BuildRequires:  pkgconfig(libarchive)
BuildRequires:  pkgconfig(liblzma)
BuildRequires:  pkgconfig(libacl)
BuildRequires:  pkgconfig(tomlplusplus) >= 3.4
BuildRequires:  pkgconfig(nlohmann_json)

Requires:       dbus-daemon
Requires:       gvfs
Requires:       glib-networking
Requires:       glycin-loaders
Requires:       gsettings-desktop-schemas
Requires:       dconf
Requires:       shared-mime-info
Requires:       adwaita-icon-theme
Recommends:     ffmpeg-free
Recommends:     ffmpegthumbnailer
Recommends:     poppler-utils
Recommends:     7zip
Recommends:     bat
Recommends:     bubblewrap
Recommends:     xdg-terminal-exec
Recommends:     xdg-desktop-portal
Recommends:     gvfs-smb

Provides:       luciole = %{version}-%{release}
Conflicts:      luciole

%description
Luciole is a native Wayland file manager built on Noctalia rendering and
controls, with grid, list and Miller views, tabs, previews, GVfs network
locations and an xdg-desktop-portal file chooser backend. It needs no shell
or particular compositor. Compiled specifically for the Nexus repository
via automated Git snapshot.

%prep
%autosetup -n luciole-%{commit}

%build
%meson -Dtests=disabled -Dnative_optimizations=false -Dbuild_revision=%{shortcommit}
grep -q -- '-march=native' %{_vpath_builddir}/build.ninja && {
  echo 'ERROR: -march=native leaked into the build' >&2
  exit 1
}
%meson_build

%install
%meson_install

%files
%license %{_datadir}/licenses/luciole/LICENSE
%license %{_datadir}/luciole/assets/fonts/tabler-icons-license.txt
%doc README.md
%{_bindir}/luciole
%{_datadir}/luciole/assets/
%{_datadir}/dbus-1/services/dev.noctalia.luciole.FileManager1.service
%{_datadir}/dbus-1/services/org.freedesktop.impl.portal.desktop.luciole.service
%{_datadir}/xdg-desktop-portal/portals/luciole.portal
%{_datadir}/applications/dev.noctalia.luciole.desktop
%{_datadir}/applications/dev.noctalia.luciole-chooser.desktop
%{_datadir}/icons/hicolor/scalable/apps/dev.noctalia.luciole.svg
%{_datadir}/bash-completion/completions/luciole
%{_datadir}/zsh/site-functions/_luciole
%{_datadir}/fish/vendor_completions.d/luciole.fish

%changelog
* Fri Dec 18 2026 Ackerman-00 <no-reply> - 1.2.0^20261218143912gitbc3dab1-1
- Nightly sync with upstream main branch (Commit: bc3dab1)
