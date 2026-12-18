%global abi_ver 0.20
%global liftoff_ver 0.5.0

Name:           wlroots
Version:        0.20.3
Release:        4%{?dist}
Summary:        A modular Wayland compositor library

%global tag     %(v='%{version}'; echo "${v//'~'/-}")

License:        MIT
URL:            https://gitlab.freedesktop.org/wlroots/wlroots
Source0:        %{url}/-/releases/%{tag}/downloads/%{name}-%{tag}.tar.gz
Source1:        %{url}/-/releases/%{tag}/downloads/%{name}-%{tag}.tar.gz.sig
Source2:        https://emersion.fr/.well-known/openpgpkey/hu/dj3498u4hyyarh35rkjfnghbjxug6b19#/gpgkey-0FDE7BE0E88F5E48.gpg
Source3:        examples.meson.build

Patch:          Revert-layer-shell-error-on-0-dimension-without-anch.patch
Patch1:         libinput-switch-default.patch

BuildRequires:  gcc
BuildRequires:  glslang
BuildRequires:  gnupg2
BuildRequires:  openpgpverify
BuildRequires:  meson >= 1.3

BuildRequires:  (pkgconfig(libliftoff) >= %{liftoff_ver} with pkgconfig(libliftoff) < 0.6)
BuildRequires:  pkgconfig(egl)
BuildRequires:  pkgconfig(gbm) >= 21.1
BuildRequires:  pkgconfig(glesv2)
BuildRequires:  pkgconfig(hwdata)
BuildRequires:  pkgconfig(lcms2)
BuildRequires:  pkgconfig(libdisplay-info) >= 0.2.0
BuildRequires:  pkgconfig(libdrm) >= 2.4.129
BuildRequires:  pkgconfig(libinput) >= 1.21.0
BuildRequires:  pkgconfig(libseat) >= 0.2.0
BuildRequires:  pkgconfig(libudev)
BuildRequires:  pkgconfig(pixman-1) >= 0.46.0
BuildRequires:  pkgconfig(vulkan) >= 1.2.182
BuildRequires:  pkgconfig(wayland-client) >= 1.24.0
BuildRequires:  pkgconfig(wayland-protocols) >= 1.47
BuildRequires:  pkgconfig(wayland-scanner) >= 1.24.0
BuildRequires:  pkgconfig(wayland-server) >= 1.24.0
BuildRequires:  pkgconfig(x11-xcb)
BuildRequires:  pkgconfig(xcb)
BuildRequires:  pkgconfig(xcb-composite)
BuildRequires:  pkgconfig(xcb-dri3)
BuildRequires:  pkgconfig(xcb-errors)
BuildRequires:  pkgconfig(xcb-ewmh)
BuildRequires:  pkgconfig(xcb-icccm)
BuildRequires:  pkgconfig(xcb-present)
BuildRequires:  pkgconfig(xcb-render)
BuildRequires:  pkgconfig(xcb-renderutil)
BuildRequires:  pkgconfig(xcb-res)
BuildRequires:  pkgconfig(xcb-shm)
BuildRequires:  pkgconfig(xcb-xfixes) >= 1.15
BuildRequires:  pkgconfig(xcb-xinput)
BuildRequires:  pkgconfig(xkbcommon) >= 1.8.0
BuildRequires:  pkgconfig(xwayland)
Requires:       libliftoff%{?_isa} >= %{liftoff_ver}

%description
%{summary}.

%package        devel
Summary:        Development files for %{name}
Requires:       %{name}%{?_isa} == %{version}-%{release}
Recommends:     pkgconfig(xcb-icccm)
Suggests:       gcc
Suggests:       meson >= 0.58.0
Suggests:       pkgconfig(wayland-egl)

%description    devel
Development files for %{name}.

%prep
%{openpgpverify} --keyring='%{SOURCE2}' --signature='%{SOURCE1}' --data='%{SOURCE0}'
%autosetup -N -n %{name}-%{tag}
%autopatch -p1 -M99

%build
MESON_OPTIONS=(
    -Dexamples=false
    -Dbackends=drm,libinput,x11
    -Drenderers=gles2,vulkan
    -Dallocators=gbm,udmabuf
    -Dsession=enabled
    -Dcolor-management=enabled
    -Dlibliftoff=enabled
    -Dxwayland=enabled
    -Dxcb-errors=enabled
)

%{meson} "${MESON_OPTIONS[@]}"
%{meson_build}

%install
%{meson_install}
install -pm0644 -Dt '%{buildroot}/%{_pkgdocdir}/examples' examples/*.[ch]
install -pm0644 -D '%{SOURCE3}' '%{buildroot}/%{_pkgdocdir}/examples/meson.build'

find %{buildroot} \( -path '*/resources/app-update.yml' -o -path '*/resources/package-type' \) -delete 2>/dev/null || true
%check
%{meson_test}

%files
%license LICENSE
%doc README.md
%{_libdir}/libwlroots-%{abi_ver}.so

%files  devel
%doc %{_pkgdocdir}/examples
%{_includedir}/wlroots-%{abi_ver}/wlr
%{_libdir}/pkgconfig/wlroots-%{abi_ver}.pc

%changelog
* Fri Dec 18 2026 Ackerman-00 <no-reply> - 0.20.3-4
- Declare pkgconfig(x11-xcb) BuildRequires explicitly (official spec parity)

* Thu Dec 17 2026 Ackerman-00 <no-reply> - 0.20.3-3
- Patch libinput switch handling for libinput 1.33 (rawhide): default case so
  LIBINPUT_SWITCH_CAMERA_LENS_COVER does not fail -Werror=switch

* Thu Dec 17 2026 Ackerman-00 <no-reply> - 0.20.3-2
- Add pkgconfig(wayland-scanner) >= 1.24.0 floor from upstream wayland_kwargs

* Wed Dec 16 2026 Ackerman-00 <no-reply> - 0.20.3-1
- Update to upstream 0.20.3; layer-shell patch re-verified against the new tree
