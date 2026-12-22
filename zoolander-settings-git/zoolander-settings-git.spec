%global zsver    0.13.129
%global geo      0.13.129
%global utils    0.13.129
%global conf     0.13.129
%global render   0.13.138
%global wayland  0.13.138
%global theme    0.13.138
%global ui       0.13.135
%global desktop  0.13.133

%global debug_package %{nil}
%global _missing_build_ids_terminate_build 0
%global _build_id_links none

Name:           zoolander-settings-git
Version:        %{zsver}
Release:        2%{?dist}
Summary:        Graphical settings app for the Zoolander compositor

License:        MIT
URL:            https://docs.otter-shell.org/zoolander/configuring/settings-app.md
Provides:       zoolander-settings = %{version}-%{release}
Conflicts:      zoolander-settings
Source0:        https://git.pika-os.com/api/v1/repos/otter-shell/zoolander-settings/archive/v%{zsver}.tar.gz#/zoolander-settings-v%{zsver}.tar.gz
# sha256: d364271d58dcfd8b7bc34f0d105545193bc2ce872c3f05e4a0ff5fcd21bb006b
Source1:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-geo/archive/v%{geo}.tar.gz#/otter-geo-v%{geo}.tar.gz
# sha256: e5855a508a3e5af97a0a09f93760ec45c8f4da13d188672f0e402ffed0335c14
Source2:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-utils/archive/v%{utils}.tar.gz#/otter-utils-v%{utils}.tar.gz
# sha256: 14617e1fe2394dc629968a7782bbf6f6e55f95132f950ddde0d7da575c10608f
Source3:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-conf/archive/v%{conf}.tar.gz#/otter-conf-v%{conf}.tar.gz
# sha256: 8bfc3ee0dc1a5f5fd959ef53d37bf16ee7662360fb6368be6cae6da0f6e07f88
Source4:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-render/archive/v%{render}.tar.gz#/otter-render-v%{render}.tar.gz
# sha256: 1877cdf00bdde3e447224b55c4524d78cf9ff083bf87f2bd423ab80f8f5d7dad
Source5:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-wayland/archive/v%{wayland}.tar.gz#/otter-wayland-v%{wayland}.tar.gz
# sha256: 69f1a84f78fa1d453c333ecc118fd540b5c7a62af642d729a133439e737078d7
Source6:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-theme/archive/v%{theme}.tar.gz#/otter-theme-v%{theme}.tar.gz
# sha256: 8d6cbd88575956478a65ae8508c7f68bb4a3643303bac005d79406c8a335d50b
Source7:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-ui/archive/v%{ui}.tar.gz#/otter-ui-v%{ui}.tar.gz
# sha256: f20d11e7592eae4681a926b98427c60c01d7ea19a07a7a41913a21e1b13ed3c5
Source8:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-desktop/archive/v%{desktop}.tar.gz#/otter-desktop-v%{desktop}.tar.gz
# sha256: e757f9d5cc880f7a1100505906241e25c702a457e3448262cd2061bf38371c7b
Source9:        LICENSE
# sha256: f115a091c7a4554849e153c0afa5c4ecf74de59ae017645263b76c1fe74df1c7
# otr c-deps cache
Source10:       https://download.savannah.gnu.org/releases/freetype/freetype-2.14.3.tar.xz#/freetype-2.14.3.tar.xz
# sha256: 36bc4f1cc413335368ee656c42afca65c5a3987e8768cc28cf11ba775e785a5f
Source11:       https://github.com/harfbuzz/harfbuzz/archive/refs/tags/14.1.0.tar.gz#/harfbuzz-14.1.0.tar.gz
# sha256: 9deffe9dded3c367c7d08265fd0a64193fad505a362a4889d898568c1cd46812
Source12:       https://github.com/glennrp/libpng/archive/refs/tags/v1.6.57.tar.gz#/libpng-1.6.57.tar.gz
# sha256: 4cbb7b0746edc1683c9581b373365e955133b7f1243f171b7d1535b4415dfedb
Source13:       https://github.com/madler/zlib/archive/refs/tags/v1.3.2.tar.gz#/zlib-1.3.2.tar.gz
# sha256: b99a0b86c0ba9360ec7e78c4f1e43b1cbdf1e6936c8fa0f6835c0cd694a495a1
Source14:       https://github.com/zlib-ng/zlib-ng/archive/refs/tags/2.2.4.tar.gz#/zlib-ng-2.2.4.tar.gz
# sha256: a73343c3093e5cdc50d9377997c3815b878fd110bf6511c2c7759f2afb90f5a3
Source15:       https://www.unicode.org/Public/16.0.0/ucd/BidiTest.txt#/BidiTest.txt
# sha256: 93e5eb9d88ca89dcf895f5576486a3363762ad2aa8f2db2fa56fe60cb82b9520
Source16:       https://www.unicode.org/Public/16.0.0/ucd/BidiCharacterTest.txt#/BidiCharacterTest.txt
# sha256: d04a51a90052dcd71c4e91ee5b3a9d973ee35c12406b5a99875ac8163c8f2804

ExclusiveArch:  x86_64 aarch64

BuildRequires:  otr
BuildRequires:  gcc
BuildRequires:  pkgconfig(xkbcommon)
BuildRequires:  pkgconfig(freetype2)
BuildRequires:  pkgconfig(harfbuzz)
BuildRequires:  pkgconfig(fontconfig)
BuildRequires:  pkgconfig(fribidi)
BuildRequires:  pkgconfig(libpng)
BuildRequires:  zlib-devel
BuildRequires:  wayland-devel

Requires:       zoolander-git
Requires:       rsms-inter-fonts

%description
The graphical settings app for Zoolander, built on the Otr toolchain. It edits
the compositor's Lua config in place, validates it with a running Zoolander and
reloads on Apply. The Otter library sources are vendored into this package and
statically linked; no separate sibling packages are needed.

%prep
# Sibling source layout
tar -xzf %{SOURCE0}
tar -xzf %{SOURCE1}
tar -xzf %{SOURCE2}
tar -xzf %{SOURCE3}
tar -xzf %{SOURCE4}
tar -xzf %{SOURCE5}
tar -xzf %{SOURCE6}
tar -xzf %{SOURCE7}
tar -xzf %{SOURCE8}
mkdir -p cdeps-cache
cp %{SOURCE10} %{SOURCE11} %{SOURCE12} %{SOURCE13} %{SOURCE14} %{SOURCE15} %{SOURCE16} cdeps-cache/

%build
cd zoolander-settings
# Baseline CPU
export OTR_CDEPS_CACHE=%{_builddir}/cdeps-cache
DESTDIR=%{_builddir}/staging OTR_CPU=baseline otr run otr/build.otr -- install \
    --prefix %{_prefix} --cpu baseline

%install
cp -a %{_builddir}/staging/usr %{buildroot}/
install -D -m 0644 %{SOURCE9} %{buildroot}%{_licensedir}/zoolander-settings-git/LICENSE

%files
%license %{_licensedir}/zoolander-settings-git/LICENSE
%{_bindir}/zoolander-settings
%{_datadir}/applications/
%{_datadir}/icons/hicolor/

%post
if [ "$1" -eq 1 ]; then
    echo
    echo "  zoolander-settings installed."
    echo "  Documentation: https://docs.otter-shell.org/zoolander/overview"
    echo
fi

%changelog
* Tue Dec 22 2026 Ackerman-00 <no-reply> - 0.13.129-2
- Update the Otter sources to their newest tags (settings 0.13.129,
  geo 0.13.129, utils 0.13.129, conf 0.13.129, render 0.13.138,
  wayland 0.13.138, theme 0.13.138, ui 0.13.135, desktop 0.13.133;
  sha256 of every archive verified)
