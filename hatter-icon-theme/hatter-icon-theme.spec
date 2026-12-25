%global debug_package %{nil}

Name:           hatter-icon-theme
Version:        4.4
Release:        2%{?dist}
Summary:        Icon theme from Mibea/Hatter
License:        GPL-3.0-or-later
URL:            https://github.com/Mibea/Hatter
Source0:        https://github.com/Mibea/Hatter/archive/refs/tags/V4.4.tar.gz
# sha256: fa4dc873e12cd27812b61ccacb49709c0361e7f4781234f705a08207414122c1

BuildRequires:  bash
BuildRequires:  rsync
BuildRequires:  python3-pillow
BuildRequires:  findutils
BuildRequires:  coreutils
BuildRequires:  sed
BuildRequires:  gtk-update-icon-cache
Requires(post): gtk-update-icon-cache
Requires(postun): gtk-update-icon-cache

BuildArch:      noarch

%description
Hatter icon theme (V4.4 release), built from the upstream Hatter sources.
Ships the base theme, nine colour variants and nine Yaru colour variants.

%prep
%setup -q -n Hatter-4.4
find . -depth -name '* *' -exec bash -c 'for f; do mv -- "$f" "${f// /-}"; done' _ {} +

%build
bash ./build.sh --all --dest dist --version %{version} --whitespace fail

%install
install -d -m 0755 %{buildroot}%{_datadir}/icons
shopt -s nullglob
for t in dist/*/; do
    cp -a "$t" "%{buildroot}%{_datadir}/icons/$(basename "$t")"
done
shopt -u nullglob
for t in %{buildroot}%{_datadir}/icons/*/; do
    gtk-update-icon-cache -q "$t" 2>/dev/null || true
done

find %{buildroot} -name icon-theme.cache -delete
find %{buildroot} \( -path '*/resources/app-update.yml' -o -path '*/resources/package-type' \) -delete 2>/dev/null || true

%files
%license COPYING
%{_datadir}/icons/Hatter*/

%post
for t in %{_datadir}/icons/Hatter*/; do
    gtk-update-icon-cache -q "$t" 2>/dev/null || :
done
%postun
for t in %{_datadir}/icons/Hatter*/; do
    gtk-update-icon-cache -q "$t" 2>/dev/null || :
done

%changelog
* Fri Dec 25 2026 Ackerman-00 <no-reply> - 4.4-2
- Add python3-pillow BuildRequires and drop unused gtk3
* Fri Dec 25 2026 Ackerman-00 <no-reply> - 4.4-1
- Update to V4.4
