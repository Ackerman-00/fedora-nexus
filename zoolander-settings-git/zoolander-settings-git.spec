%global zsver    0.13.75
%global geo      0.13.45
%global utils    0.13.61
%global conf     0.13.73
%global render   0.13.57
%global wayland  0.13.77
%global theme    0.13.50
%global ui       0.13.82
%global desktop  0.13.82

%global debug_package %{nil}
%global _missing_build_ids_terminate_build 0
%global _build_id_links none

Name:           zoolander-settings-git
Version:        %{zsver}
Release:        3%{?dist}
Summary:        Graphical settings app for the Zoolander compositor

License:        MIT
URL:            https://docs.otter-shell.org/zoolander/configuring/settings-app.md
Provides:       zoolander-settings = %{version}-%{release}
Conflicts:      zoolander-settings
Source0:        https://git.pika-os.com/api/v1/repos/otter-shell/zoolander-settings/archive/v%{zsver}.tar.gz#/zoolander-settings-v%{zsver}.tar.gz
# sha256: 6db45a477b7bac665ecec60e4b227049ec91ca8b4576250a7d88dbf5f68b64a2
Source1:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-geo/archive/v%{geo}.tar.gz#/otter-geo-v%{geo}.tar.gz
# sha256: 306b9fbe64e6b9e7d06d80dd358453d107d1298274a216532b73dadf77f84ddd
Source2:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-utils/archive/v%{utils}.tar.gz#/otter-utils-v%{utils}.tar.gz
# sha256: cb0832446a377de6a960d423728c1dfc28a7103924ec07fadb2d361e9bc8e4c6
Source3:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-conf/archive/v%{conf}.tar.gz#/otter-conf-v%{conf}.tar.gz
# sha256: f59a89ceb08e106834272aede3ec27307912ef126915510c3486dcf5e57226de
Source4:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-render/archive/v%{render}.tar.gz#/otter-render-v%{render}.tar.gz
# sha256: f93e998e7dcc7a2962434348bcba741fb78d856ae23ba685cebfcf1d8ea0e28d
Source5:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-wayland/archive/v%{wayland}.tar.gz#/otter-wayland-v%{wayland}.tar.gz
# sha256: 84e9b6b91e6baec2560a069b6a5522e6eb9b461276fded14b7ec4eb20144a90a
Source6:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-theme/archive/v%{theme}.tar.gz#/otter-theme-v%{theme}.tar.gz
# sha256: 02f9244c7d6ba25ac3ee495e96c705166f7e5c2355b28244d228992a2423c6d7
Source7:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-ui/archive/v%{ui}.tar.gz#/otter-ui-v%{ui}.tar.gz
# sha256: e1a3ef764de4681c34316868246cd8aef5fb55ef737eabb88c4b3e2d7b97ac89
Source8:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-desktop/archive/v%{desktop}.tar.gz#/otter-desktop-v%{desktop}.tar.gz
# sha256: 96abd56285a1bbc2998b231c2e5241ab3592df39d855adf49bbb1457dd6b60ca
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
* Sat Dec 12 2026 Ackerman-00 <no-reply> - 0.13.75-3
- Stage the c-deps cache under the builddir in %prep instead of
  pointing OTR_CDEPS_CACHE at the sources dir (rpmlint E:
  use-of-RPM_SOURCE_DIR)
* Sat Dec 12 2026 Ackerman-00 <no-reply> - 0.13.75-2
- Seed the otr c-deps archives (freetype, harfbuzz, libpng, zlib,
  zlib-ng, UAX #9 data) as pinned Sources and pass them through
  OTR_CDEPS_CACHE, so the build never fetches at build time
  (rawhide build 11477608 died on a curl reset during fetch.sh)
* Sat Dec 12 2026 Ackerman-00 <no-reply> - 0.13.75-1
- Update the Otter sources to their newest tags (settings 0.13.75,
  geo 0.13.45, utils 0.13.61, conf 0.13.73, render 0.13.57,
  wayland 0.13.77, theme 0.13.50, ui 0.13.82, desktop 0.13.82;
  sha256 of every archive verified)
