Name:           python3-materialyoucolor
Version:        3.1.2
Release:        1%{?dist}
Summary:        Material You color generation algorithms (pure Python + C++ quantizer)

License:        MIT
URL:            https://pypi.org/project/materialyoucolor/
# sha256: a064ffa02b651094d00d021015c67510977e0cb8e4cc171ee85ea33245b76c4f
# sha256: a064ffa02b651094d00d021015c67510977e0cb8e4cc171ee85ea33245b76c4f
Source0:        https://files.pythonhosted.org/packages/e4/36/b7597f5b5dfc5c78ca12f745b357f15fb98e9da95128767def1eb91f4941/materialyoucolor-3.1.2.tar.gz

BuildRequires:  python3-devel
BuildRequires:  pyproject-rpm-macros
BuildRequires:  gcc-c++
BuildRequires:  python3-pybind11
BuildRequires:  pybind11-devel
BuildRequires:  python3-build
BuildRequires:  python3-pip
BuildRequires:  python3-installer
BuildRequires:  python3-wheel
BuildRequires:  python3-setuptools

Requires:       python3-pillow

%description
Material You color generation algorithms in Python. Used by caelestia-cli-mango
for generating dynamic color schemes from wallpapers. The quantizer is a C++
pybind11 extension for speed, with a pure-Python fallback.

%prep
%autosetup -n materialyoucolor-%{version}

%build
%pyproject_wheel

%install
%pyproject_install
%pyproject_save_files materialyoucolor

find %{buildroot} \( -path '*/resources/app-update.yml' -o -path '*/resources/package-type' \) -delete 2>/dev/null || true

%files -f %{pyproject_files}
%doc README.md
%license LICENSE

%changelog
* Fri Dec 25 2026 Ackerman-00 <no-reply> - 3.1.2-1
- Auto-update to upstream PyPI release 3.1.2
