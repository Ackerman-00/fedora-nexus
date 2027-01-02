%global zsver    0.13.235
%global geo      0.13.228
%global utils    0.13.228
%global conf     0.13.228
%global render   0.13.228
%global wayland  0.13.232
%global theme    0.13.228
%global ui       0.13.229
%global desktop  0.13.233
%global layouts  0.13.230
%global config_types 0.13.228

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
# sha256: a23c02a615b4a93ee857b2fbf6f037b389a042eccb7592ea877fe56c3938cc03
Source1:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-geo/archive/v%{geo}.tar.gz#/otter-geo-v%{geo}.tar.gz
# sha256: a76e9c55b295a1a1f83d4d3def639262cb652e06b1378db516e8bd760fc83479
Source2:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-utils/archive/v%{utils}.tar.gz#/otter-utils-v%{utils}.tar.gz
# sha256: 8a86c036a29367628493e2a4a11f92513b644402ae3b0e311e14d6f7880b36b3
Source3:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-conf/archive/v%{conf}.tar.gz#/otter-conf-v%{conf}.tar.gz
# sha256: fe5f2d5f07b1ae496ca31c3f75fd010ab57307f81009f6b01b147ff7a894ba2e
Source4:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-render/archive/v%{render}.tar.gz#/otter-render-v%{render}.tar.gz
# sha256: ecd8f43c5763bd589b6bf61400b4e36d72d84110a4346cd7f18193614d16e2d9
Source5:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-wayland/archive/v%{wayland}.tar.gz#/otter-wayland-v%{wayland}.tar.gz
# sha256: 99af00ce2cce79f9efca3fce97503a7353c0dc9668b454e6a3a20c47cddde785
Source6:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-theme/archive/v%{theme}.tar.gz#/otter-theme-v%{theme}.tar.gz
# sha256: 553a32dd06480e6a5e9342051972abcd8e74a18406098ca97b7db39c38a301e2
Source7:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-ui/archive/v%{ui}.tar.gz#/otter-ui-v%{ui}.tar.gz
# sha256: 82c6787355dd36dbf31450b87f42a0f7c44405667b4d38e0c3af25aa8c992b80
Source8:        https://git.pika-os.com/api/v1/repos/otter-shell/otter-desktop/archive/v%{desktop}.tar.gz#/otter-desktop-v%{desktop}.tar.gz
# sha256: 5367ed84246e539863ad0dec24e0f181ab15f88fbe9359298cdf6a8f3acb9c4b
Source9:        LICENSE
# sha256: f115a091c7a4554849e153c0afa5c4ecf74de59ae017645263b76c1fe74df1c7
Source10:       https://git.pika-os.com/api/v1/repos/otter-shell/otter-layouts/archive/v%{layouts}.tar.gz#/otter-layouts-v%{layouts}.tar.gz
# sha256: e5b7e699a2e17dcc2b199a31ecaf9773727d974465c66f26cbd1f8abeae9978b
Source11:       https://git.pika-os.com/api/v1/repos/otter-shell/otter-config-types/archive/v%{config_types}.tar.gz#/otter-config-types-v%{config_types}.tar.gz
# sha256: 3e9d9c1da31310c306c7bae37c993b866dc8ce9dcf529a2117b4199729299ae8
# otr c-deps cache
Source12:       https://download.savannah.gnu.org/releases/freetype/freetype-2.14.3.tar.xz#/freetype-2.14.3.tar.xz
# sha256: 36bc4f1cc413335368ee656c42afca65c5a3987e8768cc28cf11ba775e785a5f
Source13:       https://github.com/harfbuzz/harfbuzz/archive/refs/tags/14.1.0.tar.gz#/harfbuzz-14.1.0.tar.gz
# sha256: 9deffe9dded3c367c7d08265fd0a64193fad505a362a4889d898568c1cd46812
Source14:       https://github.com/glennrp/libpng/archive/refs/tags/v1.6.57.tar.gz#/libpng-1.6.57.tar.gz
# sha256: 4cbb7b0746edc1683c9581b373365e955133b7f1243f171b7d1535b4415dfedb
Source15:       https://github.com/madler/zlib/archive/refs/tags/v1.3.2.tar.gz#/zlib-1.3.2.tar.gz
# sha256: b99a0b86c0ba9360ec7e78c4f1e43b1cbdf1e6936c8fa0f6835c0cd694a495a1
Source16:       https://github.com/zlib-ng/zlib-ng/archive/refs/tags/2.2.4.tar.gz#/zlib-ng-2.2.4.tar.gz
# sha256: a73343c3093e5cdc50d9377997c3815b878fd110bf6511c2c7759f2afb90f5a3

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
tar -xzf %{SOURCE10}
tar -xzf %{SOURCE11}
mkdir -p cdeps-cache
cp %{SOURCE12} %{SOURCE13} %{SOURCE14} %{SOURCE15} %{SOURCE16} cdeps-cache/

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
* Sat Jan 02 2027 Ackerman-00 <no-reply> - 0.13.235-2
- Fix config_types macro definition missing whitespace; update.sh regenerates
  the macro with a space separator for names longer than nine characters
* Sat Jan 02 2027 Ackerman-00 <no-reply> - 0.13.235-1
- Update the Otter sources to their newest tags (settings 0.13.235,
  geo 0.13.228, utils 0.13.228, conf 0.13.228, render 0.13.228,
  wayland 0.13.232, theme 0.13.228, ui 0.13.229, desktop 0.13.233,
  layouts 0.13.230, config-types 0.13.228; sha256 of every archive verified)
