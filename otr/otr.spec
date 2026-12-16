Name:           otr
Version:        0.2.8
Release:        2%{?dist}
Summary:        The Otr programming language toolchain

License:        MIT
URL:            https://git.pika-os.com/general-packages/otr
Source0:        https://git.pika-os.com/api/v1/repos/general-packages/otr/archive/v%{version}.tar.gz#/otr-v%{version}.tar.gz
# sha256: c6ab24d4863885ce1744fb732a9cc2cc2aa46205db8cba0cee7e8d282e2ee731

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
* Wed Dec 16 2026 Ackerman-00 <no-reply> - 0.2.8-2
- Fetch arm64 glibc debs from the Debian snapshot: the live pool dropped
  2.44-3 (HTTP 404 in bundle.sh); snapshot copies hash-identical to the pins

* Sun Dec 13 2026 Ackerman-00 <no-reply> - 0.2.8-1
- Update to 0.2.8: upstream snapshots the arm64 musl-dev fetch (Debian pool
  dropped it), so the pool-repoint sed is deleted as expired; the other
  %prep seds still match at this pin
