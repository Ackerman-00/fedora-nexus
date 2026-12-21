%global debug_package %{nil}

Name:           whitesur-icon-theme
Version:        2026.09.10
Release:        4%{?dist}
Summary:        WhiteSur macOS-like icon theme
License:        GPL-3.0-or-later
URL:            https://github.com/vinceliuice/WhiteSur-icon-theme
Source0:        https://github.com/vinceliuice/WhiteSur-icon-theme/archive/refs/tags/2026-09-10.tar.gz

BuildArch:      noarch
BuildRequires:  bash
BuildRequires:  coreutils
BuildRequires:  sed
BuildRequires:  gtk-update-icon-cache
Requires(post): gtk-update-icon-cache

%description
WhiteSur macOS-like icon theme (2026-09-10 release), packaged from upstream git.

%prep
%setup -q -n WhiteSur-icon-theme-2026-09-10

%build

%install
install -d -m 0755 %{buildroot}%{_datadir}/icons
bash ./install.sh --dest %{buildroot}%{_datadir}/icons --theme all 2>&1 || bash ./install.sh --dest %{buildroot}%{_datadir}/icons 2>&1

find %{buildroot} -name icon-theme.cache -delete
find %{buildroot} \( -path '*/resources/app-update.yml' -o -path '*/resources/package-type' \) -delete 2>/dev/null || true

%files
%license COPYING
%{_datadir}/icons/WhiteSur*

%post
gtk-update-icon-cache -q %{_datadir}/icons/WhiteSur 2>/dev/null || :
# secondary colors have their own cache
for t in %{_datadir}/icons/WhiteSur*; do gtk-update-icon-cache -q "$t" 2>/dev/null || :; done

%changelog
* Mon Dec 21 2026 Ackerman-00 <no-reply> - 2026.09.10-4
- Drop prebuilt icon-theme.cache so the %post-generated cache is not owned

* Mon Dec 21 2026 Ackerman-00 <no-reply> - 2026.09.10-3
- Declare Requires(post) gtk-update-icon-cache for %post scriptlet

* Sat Nov 14 2026 Ackerman-00 <no-reply> - 2026.09.10-2
- Move the in-app updater strip into %install

* Sat Nov 07 2026 Ackerman-00 <no-reply> - 2026.09.10-1
- Initial import
