%global debug_package %{nil}
%global __requires_exclude_from ^/opt/Heroic/.*$
%global __provides_exclude_from ^/opt/Heroic/.*$

%global legendary_version 0.21.1
%global gogdl_version 1.3.0
%global nile_version 1.2.0
%global comet_version 0.2.0

Name:           heroic-games-launcher
Version:        2.22.4
Release:        6%{?dist}
Summary:        Open source launcher for GOG, Epic, and Amazon Games (Nexus Optimized)

License:        GPL-3.0-only AND MIT AND BSD-3-Clause
URL:            https://github.com/Heroic-Games-Launcher/HeroicGamesLauncher

# sha256: 18627a88654a727f298c0342fc803cc783e27f467a097fc2b0db7ba1391dd16b
Source0:        %{url}/releases/download/v%{version}/Heroic-%{version}-linux-x86_64.rpm
Source1:        %{url}/raw/v%{version}/COPYING

ExclusiveArch:  x86_64

BuildRequires:  cpio
BuildRequires:  desktop-file-utils

Requires:       alsa-lib
Requires:       atk
Requires:       at-spi2-core
Requires:       cups-libs
Requires:       gtk3
Requires:       libnotify
Requires:       libuuid
Requires:       libXtst
Requires:       mesa-libgbm
Requires:       nss
Requires:       libXScrnSaver
Requires:       libxcb
Requires:       libXcomposite
Requires:       libXdamage
Requires:       libXrandr
Requires:       libX11.so.6()(64bit)
Requires:       libXext.so.6()(64bit)
Requires:       libXfixes.so.3()(64bit)
Requires:       libdrm
Requires:       hicolor-icon-theme
Requires:       libappindicator-gtk3
Requires:       xdg-utils

Recommends:     gamemode
Recommends:     mangohud

Provides:       heroic = %{version}-%{release}
Provides:       bundled(comet) = %{comet_version}
Provides:       bundled(gogdl) = %{gogdl_version}
Provides:       bundled(legendary) = %{legendary_version}
Provides:       bundled(nile) = %{nile_version}

%description
Heroic is a Free and Open Source Epic, GOG, and Amazon Prime Games launcher.
Packaged exclusively for the Nexus repository. This version bypasses bloated source compilation by natively extracting the upstream RPM, injecting a custom Wayland rendering wrapper, and stripping unnecessary static binaries.

%prep
%setup -c -T
rpm2cpio %{SOURCE0} | cpio -idmv

%build

%install

install -d -m 0755 %{buildroot}/opt/Heroic
cp -a opt/Heroic/* %{buildroot}/opt/Heroic/

install -d -m 0755 %{buildroot}%{_datadir}
cp -a usr/share/applications %{buildroot}%{_datadir}/
cp -a usr/share/icons %{buildroot}%{_datadir}/

sed -i 's|^Exec=.*|Exec=/usr/bin/heroic %U|' %{buildroot}%{_datadir}/applications/heroic.desktop

install -d -m 0755 %{buildroot}%{_bindir}
cat <<-'EOF' > %{buildroot}%{_bindir}/heroic
#!/bin/sh
if [ "$XDG_SESSION_TYPE" = "wayland" ] || [ -n "$WAYLAND_DISPLAY" ]; then
    export ELECTRON_OZONE_PLATFORM_HINT="auto"
fi
exec /opt/Heroic/heroic "$@"
EOF
chmod 0755 %{buildroot}%{_bindir}/heroic

find %{buildroot}/opt/Heroic -type f -name "*.a" -delete

install -Dpm 0644 %{SOURCE1} %{buildroot}%{_licensedir}/%{name}/COPYING

find %{buildroot} \( -path '*/resources/app-update.yml' -o -path '*/resources/package-type' \) -delete 2>/dev/null || true

%files
%license %{_licensedir}/%{name}/COPYING
%{_bindir}/heroic
%{_datadir}/applications/*.desktop
%{_datadir}/icons/hicolor/*/apps/*.*
/opt/Heroic/
%attr(4755, root, root) /opt/Heroic/chrome-sandbox

%changelog
* Thu Dec 17 2026 Ackerman-00 <no-reply> - 2.22.4-6
- Declare direct NEEDED sonames of /opt/Heroic/heroic that no Requires named:
  libX11.so.6, libXext.so.6, libXfixes.so.3 (readelf -d proof)

* Sat Nov 14 2026 Ackerman-00 <no-reply> - 2.22.4-5
- Move the in-app updater strip into %install

* Thu Nov 12 2026 opencode-agent[bot] <41898282+opencode-agent[bot]@users.noreply.github.com> - 2.22.4-4
- Point the menu entry at the /usr/bin/heroic wrapper so the Wayland
  ELECTRON_OZONE_PLATFORM_HINT shim actually applies from the menu; it
  previously exec'd /opt/Heroic/heroic and bypassed the wrapper.
- Drop Requires: python3 and Requires: which; the bundled legendary,
  gogdl, nile, comet and vulkan-helper binaries are static builds with
  no consumer for either.

* Sun Nov 08 2026 Ackerman-00 <no-reply> - 2.22.4-3
- Pin Source0 sha256 (hunt pins finding); update.sh now recomputes it on bump and wipes %changelog on version bump per policy
* Tue Oct 20 2026 opencode-agent[bot] <41898282+opencode-agent[bot]@users.noreply.github.com> - 2.22.4-2
- Ship the upstream GPL-3.0 COPYING text (Source1, same v2.22.4 tag as
  Source0); the vendored upstream RPM carries no license file.

* Thu Oct 15 2026 Ackerman-00 <no-reply> - 2.22.4-1
- Auto-update to upstream release v2.22.4

* Fri Oct 02 2026 opencode-agent[bot] <41898282+opencode-agent[bot]@users.noreply.github.com> - 2.22.3-3
- Fix startup crash: ship chrome-sandbox as %attr(4755, root, root) so the
  Electron SUID sandbox helper is configured correctly (was 0755 ->
  FATAL abort for every non-root launch; verified under xvfb before/after).
* Sat Sep 19 2026 Ackerman-00 <no-reply> - 2.22.3-2
- Correct bundled(legendary) Provides to 0.21.1 (what the 2.22.3 artifact
  actually ships; verified via `legendary --version` inside the upstream RPM)

* Wed Sep 16 2026 Ackerman-00 <no-reply> - 2.22.3-1
- Auto-update to upstream release v2.22.3

* Tue Sep 15 2026 Ackerman-00 <no-reply> - 2.22.2-1
- Auto-update to upstream release v2.22.2

* Sun Aug 09 2026 Ackerman-00 <no-reply> - 2.22.1-4
- Update to upstream 2.22.1 (the auto-updater bumped Version without a
  changelog entry; Release continues from the already-published 2.22.1-3
  so the upgrade path is not broken)
- Refresh bundled() Provides to what the 2.22.1 artifact actually ships:
  legendary 0.21.0, gogdl 1.3.0, nile 1.2.0 (comet unchanged at 0.2.0)

* Sun Aug 02 2026 Ackerman-00 <no-reply> - 2.22.0-3
- Add missing runtime Requires declared by the upstream RPM (at-spi2-core,
  libnotify, libuuid, libXtst, xdg-utils)

* Sun Aug 02 2026 Ackerman-00 <no-reply> - 2.22.0-2
- Drop nonexistent umu-launcher Recommends and replace nonexistent falcond with
  gamemode in the native gaming ecosystem Recommends

* Wed Apr 15 2026 Nexus Bot <no-reply> - 2.22.0-1
- Initial Repackaged Wayland-Optimized Build via Upstream RPM
