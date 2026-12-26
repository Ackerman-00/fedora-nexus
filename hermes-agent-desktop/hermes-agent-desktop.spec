%global debug_package %{nil}
# bundled sonames stay private
%global __requires_exclude_from ^/opt/HermesDesktop/.*$
%global __provides_exclude_from ^/opt/HermesDesktop/.*$
%global __brp_mangle_shebangs_exclude_from ^/opt/HermesDesktop/.*$
%global commit          4f19896848cf7d09d934ec99c12f1c2e6c7de6ec
%global shortcommit     %(c=%{commit}; echo ${c:0:7})
%global gitdate         20261224193034
%global tag             v1.1.1

Name:           hermes-agent-desktop
# epoch 1: stable-tag re-pin
Epoch:          1
Version:        1.1.1^%{gitdate}git%{shortcommit}
Release:        4%{?dist}
Summary:        Native desktop shell for Hermes Agent
License:        MIT
URL:            https://github.com/NousResearch/hermes-agent
Source0:        https://github.com/NousResearch/hermes-agent/archive/%{commit}.tar.gz
# sha256:  a9048560355b4ab52b4929cda78390a6798ad1b75307d037516359d313ddd40e
Source1:        https://nodejs.org/download/release/v26.15.1/node-v26.15.1-linux-x64.tar.xz
# sha256:  382e7f8a496c242fcfa2063d23d7904cb5b0629a6cb059e26548f047511e41ae
Source2:        https://registry.npmjs.org/@pnpm/exe.linux-x64/-/exe.linux-x64-12.15.0.tgz
# sha256:  402f7045b1e0587acb1542f18d38afbccb6babf3c7451394e6fb3d9f0160c6ca
Patch0:         harden-hud-modifier-monitor.patch
Source3:        hermes-agent-desktop-rpmlintrc

ExclusiveArch:  x86_64

BuildRequires:  binutils
BuildRequires:  desktop-file-utils
BuildRequires:  gcc
BuildRequires:  gcc-c++
BuildRequires:  git
BuildRequires:  libX11-devel
BuildRequires:  libXi-devel
BuildRequires:  libatomic
BuildRequires:  make
BuildRequires:  python3
BuildRequires:  tar
BuildRequires:  xz
BuildRequires:  zstd

Requires:       gtk3
Requires:       nss
Requires:       libX11.so.6()(64bit)
Requires:       libXi.so.6()(64bit)
Requires:       libXss.so.1()(64bit)
Requires:       libnotify.so.4()(64bit)
Requires:       at-spi2-core
Requires:       xdg-utils
Requires:       libXtst.so.6()(64bit)
Requires:       libuuid.so.1()(64bit)
Requires:       libsecret-1.so.0()(64bit)
Requires:       libasound.so.2()(64bit)
Requires:       libcups.so.2()(64bit)
Requires:       mesa-libgbm
Requires:       libdrm.so.2()(64bit)
Requires:       hicolor-icon-theme
Recommends:     libappindicator-gtk3
Requires(post): gtk-update-icon-cache
Requires(postun): gtk-update-icon-cache
Requires(posttrans): gtk-update-icon-cache

%description
Hermes Agent desktop: chat sessions, background agent work, file browsing and
management, integrated terminal/browser, previews, sessions, memory and skills.
This package is built from the latest upstream stable tag. On first launch the
app bootstraps its agent runtime into the user profile, as upstream does.

%prep
%autosetup -n hermes-agent-%{commit} -p1
# Nexus-owned updates
grep -q "updateMechanism: commitBuild ? 'external' : updateMechanism" apps/desktop/scripts/write-build-stamp.mjs
sed -i "s|updateMechanism: commitBuild ? 'external' : updateMechanism,|updateMechanism: 'external',|" apps/desktop/scripts/write-build-stamp.mjs
grep -q "Updates are managed by the package owner outside this app" apps/desktop/electron/updater/external.ts
sed -i "s|Updates are managed by the package owner outside this app|Updates are managed by the ackerman/nexus COPR package|" apps/desktop/electron/updater/external.ts
mkdir -p .git .tools/node .tools/pnpm .tools/home .tools/cache
tar -xJf %{SOURCE1} -C .tools/node --strip-components=1
tar -xzf %{SOURCE2} -C .tools/pnpm
export PATH="$PWD/.tools/node/bin:$PWD/.tools/pnpm/package:$PATH"
export HOME="$PWD/.tools/home" XDG_CACHE_HOME="$PWD/.tools/cache"
export pnpm_config_store_dir="$PWD/.tools/pnpm-store" pnpm_config_state_dir="$PWD/.tools/pnpm-state"
export pnpm_config_update_notifier=false
unset NODE_OPTIONS ELECTRON_OVERRIDE_DIST_PATH ELECTRON_MIRROR HERMES_DESKTOP_VARIANT HERMES_PAYLOAD_TAG HERMES_BUILD_COMMIT || true
node --version
pnpm --version
pin=$(node -p 'require("./pm/lock.json").packages.pnpm.version')
if [ "$pin" != "12.15.0" ]; then
    echo "ERROR: upstream pins pnpm $pin (pm/lock.json), spec bundles 12.15.0: update Source2 and its sha256 pin" >&2
    exit 1
fi
pnpm --dir apps/desktop pkg set "version=$(printf %s %{tag} | sed 's/^v//')"

%build
export PATH="$PWD/.tools/node/bin:$PWD/.tools/pnpm/package:$PATH"
export HOME="$PWD/.tools/home" XDG_CACHE_HOME="$PWD/.tools/cache"
export pnpm_config_store_dir="$PWD/.tools/pnpm-store" pnpm_config_state_dir="$PWD/.tools/pnpm-state"
export pnpm_config_update_notifier=false
export GITHUB_SHA="%{commit}" GITHUB_REF_NAME="%{tag}"
unset NODE_OPTIONS ELECTRON_OVERRIDE_DIST_PATH ELECTRON_MIRROR HERMES_DESKTOP_VARIANT HERMES_BUILD_COMMIT HERMES_PAYLOAD_TAG || true
ELECTRON_SKIP_BINARY_DOWNLOAD=1 pnpm install --frozen-lockfile --trust-lockfile --prod=false --ignore-scripts
pnpm_config_trust_lockfile=true npm_config_nodedir="$PWD/.tools/node" pnpm --filter '{./apps/desktop}...' rebuild node-pty
pnpm --filter hermes run build
node scripts/build/electron-runtime.mjs --source .
cd apps/desktop
node scripts/run-electron-builder.mjs --linux --dir --publish never
cd ../..

%install
appdir=apps/desktop/release/linux-unpacked
if [ ! -d "$appdir" ]; then
    echo "ERROR: electron-builder did not produce release/linux-unpacked" >&2
    exit 1
fi
if [ ! -f "$appdir/resources/app.asar" ] || [ ! -d "$appdir/resources/app.asar.unpacked" ] || [ ! -f "$appdir/resources/install-stamp.json" ]; then
    echo "ERROR: electron-builder output is missing required app resources" >&2
    find "$appdir/resources" -maxdepth 1 -printf '%M %p\n' >&2 || true
    exit 1
fi
for entry in "$appdir"/resources/*; do
    case "${entry##*/}" in
        app.asar|app.asar.unpacked|install-stamp.json|icon.ico|app-update.yml|default_app.asar) ;;
        *)
            echo "ERROR: unexpected electron-builder resource ${entry##*/}: install it or allowlist it in the spec" >&2
            exit 1
            ;;
    esac
done
install -d %{buildroot}/opt/HermesDesktop %{buildroot}%{_bindir}
install -Dpm0644 LICENSE %{buildroot}%{_licensedir}/%{name}/LICENSE
cp -a "$appdir"/* %{buildroot}/opt/HermesDesktop/
install -Dpm0644 apps/desktop/assets/icon.png %{buildroot}%{_datadir}/icons/hicolor/512x512/apps/hermes-agent-desktop.png

cat > %{buildroot}%{_bindir}/hermes-agent-desktop <<'WRAPPER_EOF'
#!/bin/sh
export HERMES_DESKTOP_IS_PACKAGED=1
exec /opt/HermesDesktop/Hermes "$@"
WRAPPER_EOF
chmod 755 %{buildroot}%{_bindir}/hermes-agent-desktop

install -d %{buildroot}%{_datadir}/applications
cat > %{buildroot}%{_datadir}/applications/hermes-agent-desktop.desktop <<'DESKTOP_EOF'
[Desktop Entry]
Type=Application
Name=Hermes
GenericName=AI Agent Client
Comment=Desktop UI for Hermes Agent (chat, voice, files, settings)
Exec=hermes-agent-desktop %U
Terminal=false
Categories=Development;
Keywords=AI;Agent;Chat;Assistant;
MimeType=x-scheme-handler/hermes;
Icon=hermes-agent-desktop
StartupWMClass=Hermes
DESKTOP_EOF

find %{buildroot} \( -path '*/resources/app-update.yml' -o -path '*/resources/package-type' \) -delete 2>/dev/null || true

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/hermes-agent-desktop.desktop
python3 -c "
import json, sys
stamp = json.load(open('%{buildroot}/opt/HermesDesktop/resources/install-stamp.json'))
assert stamp.get('updateMechanism') == 'external', stamp
assert stamp.get('commit') == '%{commit}', stamp
assert stamp.get('payload') == 'bootstrap', stamp
"
test ! -e %{buildroot}/opt/HermesDesktop/resources/app-update.yml
grep -q '\.flex{' %{buildroot}/opt/HermesDesktop/resources/app.asar.unpacked/dist/assets/main-*.css

%post
/bin/touch --no-create %{_datadir}/icons/hicolor >/dev/null 2>&1 || :
/usr/bin/gtk-update-icon-cache -q %{_datadir}/icons/hicolor >/dev/null 2>&1 || :

%postun
case "$1" in
    0)
        /bin/touch --no-create %{_datadir}/icons/hicolor >/dev/null 2>&1
        /usr/bin/gtk-update-icon-cache -q %{_datadir}/icons/hicolor >/dev/null 2>&1 || :
        ;;
esac

%posttrans
/usr/bin/gtk-update-icon-cache -q %{_datadir}/icons/hicolor >/dev/null 2>&1 || :

%files
/opt/HermesDesktop/
%attr(4755, root, root) /opt/HermesDesktop/chrome-sandbox
%license %{_licensedir}/%{name}/LICENSE
%{_bindir}/hermes-agent-desktop
%{_datadir}/applications/hermes-agent-desktop.desktop
%{_datadir}/icons/hicolor/512x512/apps/hermes-agent-desktop.png

%changelog
* Sat Dec 26 2026 Ackerman-00 <no-reply> - 1:1.1.1^20261224193034git4f19896-4
- Normalize changelog shortcommit to the 7-character %{shortcommit} expansion

* Sat Dec 26 2026 Ackerman-00 <no-reply> - 1:1.1.1^20261224193034git4f19896-3
- Do not set HERMES_PAYLOAD_TAG: it makes electron-builder run git for-each-ref for the release manifest, which fails in a tarball tree (COPR 11597492); the desktop version comes from package.json instead

* Sat Dec 26 2026 Ackerman-00 <no-reply> - 1:1.1.1^20261224193034git4f19896-2
- Apply the hud-modifier patch at strip level 1; autosetup default missed the a/ prefix

* Sat Dec 26 2026 Ackerman-00 <no-reply> - 1:1.1.1^20261224193034git4f19896-1
- Update to upstream stable tag v1.1.1 (was pinned to v0.23.6 by a v0-only tag filter in update.sh)
- Stamp the release commit (GITHUB_SHA) and desktop version 1.1.1 instead of the fallback zero commit and 0.0.0
- Build with a clean environment and pinned Node 26.15.1/pnpm 12.15.0, install scripts off, node-pty rebuilt explicitly
- Pass distro CFLAGS/LDFLAGS to the hud-modifier helper, allowlist electron-builder resources, add %check for desktop file, stamp, updater manifest and renderer CSS
- Desktop entry uses the upstream product name Hermes with StartupWMClass and hermes:// handler; tray indicator is a recommendation
