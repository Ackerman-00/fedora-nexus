Name:           starship
Version:        1.28.0
Release:        1%{?dist}
Summary:        Minimal, blazing-fast, and customizable prompt for any shell (Nexus Optimized)

License:        ISC
URL:            https://github.com/starship/starship
# sha256:  e9446b85b4cccba158637bbd2b1106d80a85b129f5f3b86605993963174271be
Source0:        %{url}/archive/refs/tags/v%{version}.tar.gz

ExclusiveArch:  x86_64

BuildRequires:  cargo
BuildRequires:  rust
BuildRequires:  rust-srpm-macros
BuildRequires:  gcc

%description
Starship is the minimal, blazing-fast, and infinitely customizable prompt for any shell.
Packaged exclusively for the Nexus repository via automated GitHub release tracking.

%prep
%autosetup -n %{name}-%{version}

%build
export CARGO_NET_OFFLINE=false
export RUSTFLAGS="%{build_rustflags}"
cargo build --release --locked

%install
install -Dpm0755 target/release/starship %{buildroot}%{_bindir}/starship

install -d -m 0755 %{buildroot}%{bash_completions_dir}
install -d -m 0755 %{buildroot}%{zsh_completions_dir}
install -d -m 0755 %{buildroot}%{fish_completions_dir}

%{buildroot}%{_bindir}/starship completions bash > %{buildroot}%{bash_completions_dir}/starship
%{buildroot}%{_bindir}/starship completions zsh > %{buildroot}%{zsh_completions_dir}/_starship
%{buildroot}%{_bindir}/starship completions fish > %{buildroot}%{fish_completions_dir}/starship.fish

find %{buildroot} \( -path '*/resources/app-update.yml' -o -path '*/resources/package-type' \) -delete 2>/dev/null || true

%files
%license LICENSE
%{_bindir}/starship
%{bash_completions_dir}/starship
%{zsh_completions_dir}/_starship
%{fish_completions_dir}/starship.fish

%changelog
* Sun Dec 06 2026 Ackerman-00 <no-reply> - 1.28.0-1
- Update to version 1.28.0
