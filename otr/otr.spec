Name:           otr
Version:        0.2.9
Release:        1%{?dist}
Summary:        The Otr programming language toolchain

License:        MIT
URL:            https://git.pika-os.com/general-packages/otr
Source0:        https://git.pika-os.com/api/v1/repos/general-packages/otr/archive/v0.2.9.tar.gz#/otr-v0.2.9.tar.gz
# sha256: e91b8093e7d7a915d20d07eb0a1db272aa3a6b149fa9dc62bf1087d172dd8d64

# bundled toolchain libs stay private
%global __provides_exclude_from ^%{_libdir}/%{name}/.*$
%global __requires_exclude_from ^%{_libdir}/%{name}/.*$
# bundled LLVM/mold payload: foreign ELF, no build-id note to link
%global debug_package %{nil}
%global _missing_build_ids_terminate_build 0
%global _build_id_links none
# the payload ships AArch64 archives and stubs the host strip cannot read
%global __strip /bin/true

ExclusiveArch:  x86_64
# bundled LLVM payload is upstream-built against glibc 2.44 (Fedora 45+)
Requires:       glibc >= 2.44

BuildRequires:  ca-certificates
BuildRequires:  curl
BuildRequires:  dpkg
BuildRequires:  gcc-c++
BuildRequires:  libzstd-devel
BuildRequires:  python3
BuildRequires:  tar
BuildRequires:  xz
BuildRequires:  zlib-devel

%description
Self-contained toolchain for the Otr language: the compiler and language
server, the standard library, a bundled clang toolchain, the TPDE fast
backend and the mold linker. Otter Shell is built with it.

%prep
%autosetup -n otr
# host WAF refuses the default curl UA
sed -i 's|curl -sfL --retry 3|curl -sfL --retry 3 -A "Mozilla/5.0 (X11; Linux x86_64)"|' tools/bootstrap.sh
# Fedora baseline: upstream ships x86-64-v3 code
sed -i 's/"x86_64_v3"/"baseline"/' build.otr
sed -i 's/-march=x86-64-v3/-march=x86-64/' tools/tpde/build.sh tools/llvm/bundle.sh
# snapshot: debian pool dropped glibc arm64
grep -q 'glibc/libc6_2.44-3_arm64.deb' tools/libc/bundle.sh
grep -q 'glibc/libc6-dev_2.44-3_arm64.deb' tools/libc/bundle.sh
sed -i 's|"$debian/g/glibc/libc6_2.44-3_arm64.deb"|"https://snapshot.debian.org/archive/debian/20261005T090935Z/pool/main/g/glibc/libc6_2.44-3_arm64.deb"|' tools/libc/bundle.sh
sed -i 's|"$debian/g/glibc/libc6-dev_2.44-3_arm64.deb"|"https://snapshot.debian.org/archive/debian/20261005T090935Z/pool/main/g/glibc/libc6-dev_2.44-3_arm64.deb"|' tools/libc/bundle.sh
grep -q 'snapshot.debian.org/archive/debian/20261005T090935Z/pool/main/g/glibc/libc6_2.44-3_arm64.deb' tools/libc/bundle.sh
grep -q 'snapshot.debian.org/archive/debian/20261005T090935Z/pool/main/g/glibc/libc6-dev_2.44-3_arm64.deb' tools/libc/bundle.sh

%build
sh tools/bootstrap.sh > /tmp/otr-boot-path
OTR_BOOT=$(cat /tmp/otr-boot-path)
"$OTR_BOOT" run build.otr -- install --out out --boot "$OTR_BOOT"
out/bin/otr version | grep -qx "otr %{version}"

%install
install -d -m 0755 %{buildroot}%{_libdir}/otr/bin %{buildroot}%{_libdir}/otr/lib %{buildroot}%{_libdir}/otr/libexec/otr %{buildroot}%{_bindir}
cp -a out/bin/otr %{buildroot}%{_libdir}/otr/bin/
cp -a out/lib/libotr-tpde.so out/lib/otr %{buildroot}%{_libdir}/otr/lib/
cp -a out/libexec/otr/mold %{buildroot}%{_libdir}/otr/libexec/otr/
echo "otr v%{version}" > %{buildroot}%{_libdir}/otr/COMMIT
mkdir -p %{buildroot}%{_bindir}
ln -s $(realpath --relative-to=%{buildroot}%{_bindir} %{buildroot}%{_libdir}/otr/bin/otr) %{buildroot}%{_bindir}/otr

%files
# upstream archive ships no LICENSE file; debian/copyright carries the grant
%license debian/copyright
%doc README.md
%{_bindir}/otr
%{_libdir}/otr/

%changelog
* Fri Dec 18 2026 Ackerman-00 <no-reply> - 0.2.9-1
- Update to version 0.2.9
