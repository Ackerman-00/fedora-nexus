<div align="center">

<img src="https://upload.wikimedia.org/wikipedia/commons/thumb/3/3f/Fedora_logo.svg/330px-Fedora_logo.svg.png?_=20091128031656" width="80" />

<h1>fedora-nexus</h1>

<p>A self-updating RPM repository for Fedora, powered by COPR.</p>

[![Build](https://img.shields.io/github/actions/workflow/status/Ackerman-00/fedora-nexus/update-engine.yml?style=for-the-badge&label=AUTO-UPDATE&logo=github&logoColor=white)](https://github.com/Ackerman-00/fedora-nexus/actions)
&nbsp;
[![COPR](https://img.shields.io/badge/COPR-ackerman/nexus-0055CC?style=for-the-badge&logo=fedora)](https://copr.fedorainfracloud.org/coprs/ackerman/nexus/)

<p><sup>Recipes live in this repo · Built on COPR · Drop-in native RPM repo</sup></p>

</div>

---

## ⚡ Quick Setup

**① Enable the repository**

```bash
sudo dnf copr enable ackerman/nexus
```

**② Install a package**

```bash
sudo dnf install <package-name>
```

> **Supported releases:** Fedora 44, Fedora 45 and Rawhide (x86_64), exactly the
> three chroots this COPR builds (project API `chroot_repos`, checked
> 2026-12-03). Fedora 45 is the current stable release (announced 2026-11-03,
> end-of-life 2027-12-08 per endoflife.date/api/fedora.json); Fedora 44 is
> maintained (end-of-life 2027-06-02); Rawhide is Fedora 46
> (`fedora-release-46-0.1`). Fedora 43 reached end-of-life on 2026-12-02 and
> its chroot is disabled, so no new builds are published for it. If you are
> still on F43, upgrade to F44 or later. The COPR project follows Fedora
> branching automatically.

> **Packages Fedora already ships:** `ly` and `python-pydbus` were dropped
> from this repo on 2026-10-23 because Fedora itself provides them now
> (`ly` 1.5.0 and `python3-pydbus` with `Provides: python-pydbus`). Install
> those from Fedora; the older builds already published here still install
> for users who have them pinned.

---

## 📦 Packages

<details>
<summary>Click to expand — 76 packages</summary>

<br />

| Package | Description | Type |
|---------|-------------|:----:|
| `appmenu-glib-translator` | GLib menu translator for the AppMenu protocol | Git |
| `app2unit` | Launch desktop entries or commands as systemd user units | Git |
| `astal` | Building blocks for creating custom desktop shells (Git Snapshot) | Git |
| `astal-gjs` | Astal GJS package (Git Snapshot) | Git |
| `astal-gtk4` | Astal GTK4 bindings (Git Snapshot) | Git |
| `astal-io` | Astal I/O library (Git Snapshot) | Git |
| `astal-libs` | Astal libraries (Git Snapshot) | Git |
| `astal-lua` | Lua bindings for libastal (Git Snapshot) | Git |
| `awww` | Efficient animated wallpaper daemon for Wayland, controlled at runtime | Stable |
| `aylurs-gtk-shell` | A customizable and extensible shell (AGS) | Stable |
| `bibata-cursor-theme` | Open source, compact, and material designed cursor set | Stable |
| `caelestia-cli-mango` | The main control script for the Caelestia dotfiles (MangoWM) | Git |
| `caelestia-shell-mango` | Desktop shell for MangoWM | Git |
| `cascadia-code-nerd-fonts` | Cascadia Code patched with Nerd Fonts icons | Stable |
| `cline-desktop` | The agentic coding-capable IDE desktop app (Tauri) | Stable |
| `cliphist` | Wayland clipboard manager with support for multimedia | Stable |
| `concat` | Free and open source video editor (CapCut alternative) | Stable |
| `concord` | Feature-rich TUI client for Discord | Stable |
| `extension-manager` | Native tool for browsing and managing GNOME Shell Extensions | Stable |
| `fluxer` | Free and open source instant messaging and VoIP platform | Stable |
| `freebuff` | Free ad-supported coding agent for the terminal (`freebuff`, no menu entry) | Stable |
| `freebuff-desktop` | Freebuff Desktop, the graphical Electron agent (`freebuff-desktop`, owns the menu entry) | Stable |
| `ghostty` | Fast, feature-rich, cross-platform terminal emulator (Deb repackage) | Stable |
| `gpu-screen-recorder` | Shadowplay-like screen recorder for Linux (NVIDIA/AMD/Intel) | Stable |
| `hatter-icon-theme` | Hatter icon theme (multi-color variants, V4.0) | Stable |
| `hellwal` | Pywal-like color palette generator, but faster and in C | Stable |
| `helium-browser` | Private, fast, and honest web browser | Stable |
| `heroic-games-launcher` | Open source launcher for GOG, Epic, and Amazon Games | Stable |
| `hermes-agent-desktop` | Native desktop shell for Hermes Agent (Git snapshot) | Git |
| `lazyvim-git` | Neovim setup for lazy people (Git Snapshot) | Git |
| `libcava` | Fork of CAVA built as a shared library | Stable |
| `ladybird-unstable` | Ladybird browser built from git master (unstable) | Git |
| `localsend` | Open source cross-platform AirDrop alternative | Stable |
| `logseq` | Privacy-first, local-first knowledge management and collaboration platform | Stable |
| `luciole-git` | Native Wayland file manager using Noctalia rendering and controls (Git Snapshot) | Git |
| `mangowm` | Modern, lightweight, high-performance Wayland compositor built on dwl | Stable |
| `material-symbols-fonts` | Material Symbols variable icon font by Google | Git |
| `mixtapes` | Modern, Linux-first YouTube Music player (Git Snapshot) | Git |
| `matugen` | Material You color generation tool | Stable |
| `mpvpaper` | Video wallpaper program for wlroots based Wayland compositors | Stable |
| `nimbra` | A calm, fast email client (native Rust/GPUI; deb repackage) | Stable |
| `noctalia-greeter` | Minimal greetd login greeter matching Noctalia Shell (Git Snapshot) | Git |
| `nwg-look` | GTK3 settings editor adapted for the wlroots environment | Stable |
| `obsidian` | Knowledge base over a local folder of plain-text Markdown files | Stable |
| `opencad-studio` | Open-source 2D/3D CAD with native DWG/DXF support | Stable |
| `omnirush-desktop` | Electron desktop shell for omnirush.ai | Stable |
| `openchamber` | AI coding agent workspace (Electron) | Stable |
| `otr` | The Otr programming language toolchain | Stable |
| `openclaw-desktop` | OpenClaw companion app for the desktop (deb repackage; GTK3/WebKitGTK + bundled Bun runtime) | Stable |
| `opencode-desktop` | AI coding agent desktop app | Stable |
| `protonplus` | Modern compatibility tools manager | Stable |
| `qoder` | Agent workbench for human and AI software teams (deb-backed) | Stable |
| `materialyoucolor` | Material You color generation algorithms (pure Python + C++ quantizer); install as `python3-materialyoucolor` | Stable |
| `python-mprisify` | MPRIS D-Bus interface library for Python | Stable |
| `python-yt-dlp-ejs` | External JavaScript runtimes for yt-dlp | Stable |
| `python-yt-dlp-get-pot` | PO token provider plugin for yt-dlp | Stable |
| `python-yt-dlp-get-pot-rustypipe` | PO token provider plugin for yt-dlp using rustypipe-botguard | Stable |
| `python-ytmusicapi` | Unofficial API for YouTube Music | Stable |
| `rootapp` | Discord alternative for gaming communities and large online groups | Stable |
| `rustypipe-botguard` | YouTube Botguard challenge solver for PO token generation | Stable |
| `scenefx` | Drop-in wlroots scene API replacement with eye-candy effects | Stable |
| `sonora` | Native music streaming client | Stable |
| `splayer-next` | Cross-platform desktop music player with rich lyric support | Stable |
| `starship` | Minimal, blazing-fast, customizable prompt for any shell | Stable |
| `stoat-desktop` | Open source, user-first chat platform desktop client | Stable |
| `umbriel-git` | Wayland compositor with scrolling and dwindle layouts, built on wlroots + SceneFX (Git Snapshot) | Git |
| `vesktop` | Custom Discord client with Vencord preinstalled | Stable |
| `waypaper` | GUI wallpaper manager for Wayland and Xorg Linux systems | Stable |
| `whitesur-icon-theme` | WhiteSur macOS-like icon theme | Stable |
| `wlroots` | Modular Wayland compositor library | Stable |
| `xcur2png` | Convert X cursor files into PNG images (hyprcursor-util extract helper) | Stable |
| `xdg-desktop-portal-umbriel-git` | XDG Desktop Portal backend for Umbriel (Git Snapshot) | Git |
| `zen-browser` | Privacy-focused Firefox fork | Stable |
| `zig0.17` | Zig 0.17 toolchain, installable side by side with the distro zig as `zig0.17` | Stable |
| `zoolander-git` | Zoolander Wayland compositor, built from the git snapshot | Git |
| `zoolander-settings-git` | Graphical settings app for Zoolander (Otr toolchain) | Stable |

> `Git` packages track upstream HEAD and rebuild on every new commit.

</details>

---

## 🔄 Staying Updated

No extra steps — packages update with your system:

```bash
sudo dnf update --refresh
```

---

## 🛠 Troubleshooting

<details>
<summary><b>Repository not found</b></summary>
<br />
Verify the COPR is enabled:
<br /><br />
<pre>sudo dnf copr enable ackerman/nexus</pre>
</details>

<details>
<summary><b>Package not found</b></summary>
<br />
Only <code>x86_64</code> is currently supported. If a package is missing, it may be failing to build — check the
<a href="https://copr.fedorainfracloud.org/coprs/ackerman/nexus/">COPR project page</a>.
</details>

---

## 🤝 Contributing

Want a package added, or spotted something broken?

- **[Open an issue](https://github.com/Ackerman-00/fedora-nexus/issues/new)** — request a new package or report a build failure
- **[Submit a PR](https://github.com/Ackerman-00/fedora-nexus/pulls)** — add your own spec under `<package>/<package>.spec`
- **Package updates** are handled automatically by the workflow — no need to bump versions manually

---

<div align="center">

Made with 🖤 by [Ackerman-00](https://github.com/Ackerman-00) &nbsp;·&nbsp; Powered by [Fedora](https://fedoraproject.org)

</div>
