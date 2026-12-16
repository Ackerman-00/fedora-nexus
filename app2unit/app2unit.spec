%global commit          78519f3ab22bee2721e25a11e25f5c3b71be1fd9
%global shortcommit     %(c=%{commit}; echo ${c:0:7})
%global gitdate         20261215144203

Name:           app2unit
Version:        1.5.3^%{gitdate}git%{shortcommit}
Release:        1%{?dist}
Summary:        Launch desktop entries or commands as systemd user units

License:        GPL-3.0-only
URL:            https://github.com/Vladimir-csp/app2unit
Source0:        %{url}/archive/%{commit}.tar.gz

BuildArch:      noarch
BuildRequires:  make
BuildRequires:  scdoc
BuildRequires:  gzip

Requires:       systemd
Requires:       xdg-terminal-exec
Requires:       xdg-utils

%description
Launch Desktop Entries (or arbitrary commands) as Systemd user units, and do it
fast. Performs a function similar to uwsm's app subcommand, but without the
costly startup of Python interpreter. If run on a fast shell (such as dash) with
system stored on an SSD, overhead can be as short as ~0.03s.

%prep
%autosetup -n app2unit-%{commit}

%build
%make_build

%install
%make_install prefix=%{_prefix}

find %{buildroot} \( -path '*/resources/app-update.yml' -o -path '*/resources/package-type' \) -delete 2>/dev/null || true

%files
%license LICENSE
%doc README.md
%{_bindir}/app2unit
%{_bindir}/app2unit-open
%{_bindir}/app2unit-open-scope
%{_bindir}/app2unit-open-service
%{_bindir}/app2unit-term
%{_bindir}/app2unit-term-scope
%{_bindir}/app2unit-term-service
%{_mandir}/man1/app2unit.1*

%changelog
* Wed Dec 16 2026 Ackerman-00 <no-reply> - 1.5.3^20261215144203git78519f3-1
- Nightly sync with upstream master branch (Commit: 78519f3)
