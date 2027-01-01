# ps5-payloads-atlas

An aggregated catalogue of `.elf` payloads for
[ps5-payload-manager](https://github.com/itsPLK/ps5-payload-manager)'s
[custom repository format](https://github.com/itsPLK/ps5-payload-manager/blob/main/CUSTOM_REPOSITORIES.md).
No binaries are hosted here: every entry links to an upstream release and belongs to
its author. The catalogue data here is MIT licensed; each payload keeps its own
upstream license. Install third-party content at your own risk.

Repository lists are mirrored from
[ps5-payloads-mirror](https://github.com/itsPLK/ps5-payloads-mirror),
[ps5upload](https://github.com/phantomptr/ps5upload) and
[PLDMGR_JSON](https://github.com/RDX-Sci01/PLDMGR_JSON); the rest is curated in
`sources/manual/`.

[![ps5-payloads-atlas](https://github.com/lucaszhongsj/ps5-payloads-atlas/actions/workflows/ps5-payloads-atlas.yml/badge.svg?branch=main)](https://github.com/lucaszhongsj/ps5-payloads-atlas/actions/workflows/ps5-payloads-atlas.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

## Quick start

Open the console's Payload Manager dashboard from a phone or PC browser. Sources are
managed there, not on the console itself.

1. Go to **Settings → Manage Sources → Add Source**.
2. Paste `https://lucaszhongsj.github.io/ps5-payloads-atlas/payloads.json`.
3. If the list stays empty, enable third-party payload repositories in Settings.

> **Users in mainland China:** add this source instead of the one above —
> `https://cdn.jsdelivr.net/gh/lucaszhongsj/ps5-payloads-atlas@main/payloads-cn.json`.
> It is the same catalogue with GitHub release downloads routed through a public
> proxy that every build probes and picks from several candidates. The proxy is a
> third party outside this project's control and can see download requests,
> including the client's address; every routed entry carries a SHA-256 that Payload
> Manager verifies, so a tampered download fails the install, and entries without a
> checksum stay direct. jsDelivr caches the catalogue for up to 12 hours.

A CI job rebuilds the catalogue from upstream releases every 6 hours.

## Payloads

The full catalogue as of the last scheduled build:

<!-- STATS_START -->
**181 records** — Categories: Utilities & Tools 73, Games 35, Networking & Servers 22, Monitoring & Debugging 18, Files & Saves 14, System & Jailbreak 11, Loaders 8. **Icons:** 179/181 payloads (98.9%), 144 distinct in 872,163 bytes.
<!-- STATS_END -->
<!-- PAYLOADS_START -->
| Source | Version | Category | Description | Updated |
| --- | --- | --- | --- | --- |
| [theghostonline1/007-first-light-ps5](https://github.com/theghostonline1/007-first-light-ps5) | `v0.4.2` | Games | 007 First Light online on a jailbroken PS5, with the whole backend inside the payload. No PC needed. | `2026-12-28` |
| [andrew-dll/aniketoshen_2.0](https://github.com/andrew-dll/aniketoshen_2.0) | `v2.1.3` | System & Jailbreak | AniketosHEN 2.1 — Discord: https://discord.gg/xFGK9vnve6 | `2026-12-25` |
| [elmonomalva0/any-pad-ps5](https://codeberg.org/elmonomalva0/any-pad-ps5) | `v0.9.5-beta` | Utilities & Tools | Free your PS5 from the DualSense | `2026-10-15` |
| [blitzaceking-ux/anyace-ps5](https://github.com/blitzaceking-ux/anyace-ps5) | `v0.9.3-beta` | Utilities & Tools | Any controller on a jailbroken PS5: DualShock 4, Xbox, Switch Pro, 8BitDo, 2.4G dongles and any Bluetooth/USB… | `2026-11-17` |
| [porhe911/app-title](https://github.com/porhe911/app-title) | `v0.2.17` | Utilities & Tools | Standalone PS5 ELF payload for game and application title IDs, configurable placement and colours, and a Medi… | `2026-11-26` |
| [tsuramatsu1/apr-emu-updater](https://github.com/tsuramatsu1/apr-emu-updater) | `v2.0.6` | Games | PS5 payload that keeps APR Emu up to date on installed titles, from a web interface on the console. | `2026-08-29` |
| [bestpig/backpork](https://github.com/bestpig/backpork) | `0.1` | Games | Lets you sideload system libraries into PS5 games | `2026-05-01` |
| [itsblurf/bfpilot](https://github.com/itsblurf/bfpilot) | `v0.5.2` | Files & Saves | Lightweight PS5 file manager \| browser based | `2026-12-27` |
| [itsblurf/bfplayer](https://github.com/itsblurf/bfplayer) | `v0.1.0-alpha.44` | Utilities & Tools | A PS5 media and video player that also functions as a complete media library, with support for subtitles, mul… | `2026-07-31` |
| [xxd3v3l0p3rxx/blackwiresmb](https://github.com/xxd3v3l0p3rxx/blackwiresmb) | `v0.3.0-beta.3` | Networking & Servers | PS5 - PC SMB share. | `2026-10-29` |
| [jpemendonca/bluebird](https://github.com/jpemendonca/bluebird) | `v1.0.0` | Utilities & Tools | Bluetooth audio for your PS5, simple and light. Plug a USB adapter, pair your speaker or headphones, and play. | `2026-11-13` |
| [0xz3n0x/bluev](https://github.com/0xz3n0x/bluev) | `v0.5.0` | Utilities & Tools | Bluetooth audio for PS5: stream the console's sound to Bluetooth speakers and headphones | `2026-11-10` |
| [miladrtx/breeze](https://github.com/miladrtx/breeze) | `v1.9.2` | Utilities & Tools | Custom fan curve for the PS5: a payload with a web panel and a home screen app. Live CPU and GPU temps, 24-ho… | `2026-12-25` |
| [ramalhoboss/browserps5](https://github.com/ramalhoboss/browserps5) | `v1.0.0-rc17` | Utilities & Tools | A real, full web browser for the PS5: a port of current WebKit with the JavaScript JIT, drawn on the console'… | `2026-11-19` |
| [grimmtroll2285-dot/callione](https://github.com/grimmtroll2285-dot/callione) | `v2.0.5` | Games | 🎮 One PS5. One dashboard. System FPKGs, Kraken & ShadowMount — together in CALLiONE. By SirenaGoloviy. | `2026-12-16` |
| [notmaj0r/cheatrunner](https://github.com/notmaj0r/cheatrunner) | `v0.18.2` | Games | A web-based Cheats & Patches for PS5! | `2026-12-27` |
| [stonedmodder/chronicloader-ps5-payload](https://github.com/stonedmodder/chronicloader-ps5-payload) | `0.1` | Utilities & Tools | Payload Updater & autoload.txt manager | `2026-04-08` |
| [b4ckd0orl/davinci-core](https://github.com/b4ckd0orl/davinci-core) | `v1.0.1` | Games | DAVVINCI-CORE-PS5-payload | `2026-11-30` |
| [x-f1reball-x/dualsense-turbo](https://github.com/x-f1reball-x/dualsense-turbo) | `1.0.0` | Utilities & Tools | Turbo and macros for the real DualSense on jailbroken PS5, configured from a web page. | `2026-11-06` |
| [x-f1reball-x/elf-launcher](https://github.com/x-f1reball-x/elf-launcher) | `v2.1.8` | Loaders | Home screen and browser ELF payload launcher for a jailbroken PS5. | `2026-12-25` |
| [ps5-payload-dev/elfldr](https://github.com/ps5-payload-dev/elfldr) | `v0.28` | Loaders | An ELF loader for jailbroken PS5s that accepts payloads on port 9021 | `2026-11-20` |
| [gronedwaffel/etahen-11.00-13.60](https://github.com/gronedwaffel/etahen-11.00-13.60) | `v2.5B-14x-experimental.1` | System & Jailbreak | Unofficial etaHEN 2.5B unified PS5 11.00-13.60 port: Toolbox, plugins and PS4/PS5 FPS. Original etaHEN by Lig… | `2026-12-21` |
| [fggstore/fgg-playpods](https://github.com/fggstore/fgg-playpods) | `1.0` | Utilities & Tools | Hear your PS5 on any Bluetooth headset — game audio and system sounds streamed over the console's own Bluetoo… | `2026-09-26` |
| [menfis911/fgg-playpods-gui](https://github.com/menfis911/fgg-playpods-gui) | `v0.1.5` | Utilities & Tools | AudioBridge — GUI: PS5 Bluetooth A2DP Web GUI, based on FGG-PlayPods by FathiGhanem. | `2026-10-06` |
| [reallesiedd/fileden](https://github.com/reallesiedd/fileden) | `v0.0.2` | Files & Saves | File manager for jailbroken PS5: browse, copy, move, ZIP / 7z / RAR, game icons and a web UI, with PS5 system… | `2026-12-26` |
| [rawalakshay/fps-monitor-panel](https://github.com/rawalakshay/fps-monitor-panel) | `v1.0.0` | Monitoring & Debugging | — | `2026-11-11` |
| [drakmor/ftpsrv](https://github.com/drakmor/ftpsrv) | `1.16.1-ng` | Networking & Servers | A simple FTP server for jailbroken PS4s and PS5s | `2026-12-23` |
| [ps5-payload-dev/ftpsrv](https://github.com/ps5-payload-dev/ftpsrv) | `v0.23` | Networking & Servers | An FTP server for jailbroken PS4s and PS5s | `2026-12-17` |
| [ruinelson/ftpsrv-streamextract](https://github.com/ruinelson/ftpsrv-streamextract) | `1.0.1` | Networking & Servers | A simple FTP server for jailbroken PS4s and PS5s | `2026-10-21` |
| [earthonion/garlic-savemgr](https://github.com/earthonion/garlic-savemgr) | `v2.0.21` | Files & Saves | A Local Save Manager for your PS5 | `2027-01-01` |
| [earthonion/garlic-worker](https://github.com/earthonion/garlic-worker) | `v1.7.15` | Files & Saves | Help decrypt, encrypt, and resign PS4/PS5 saves | `2026-12-28` |
| [ps5-payload-dev/gdbsrv](https://github.com/ps5-payload-dev/gdbsrv) | `v0.9` | Monitoring & Debugging | A simple GDB server for jailbroken PS4s and PS5s | `2026-08-03` |
| [kh-mitya/ghostcontrol-8bitdo](https://github.com/kh-mitya/ghostcontrol-8bitdo) | `v0.8.1` | Utilities & Tools | Xbox controllers on a jailbroken PS5 via the 8BitDo USB Adapter 2 or by wire, as virtual DualSense pads. Ligh… | `2026-12-29` |
| [lowbit/gt7-enhanced-edition](https://github.com/lowbit/gt7-enhanced-edition) | `v1.2.0` | Games | Gran Turismo 7 offline on a jailbroken PS5: online to offline career converter, fairer prizes, automatic back… | `2026-12-30` |
| [mixiaodiao/gta6-voice-loader](https://github.com/mixiaodiao/gta6-voice-loader) | `v0.9.26.1214.2` | Games | PS5 中文语音加载器 v0.9.26.1214.2：支持警讯/主角/其他语音独立开关，含源码、ELF、构建与 pack 工具。4.00–13.60 指定固件实验适配，详见兼容性说明。不含游戏或配音素材。 | `2026-12-14` |
| [p1c4ss0/guardian-ps5](https://github.com/p1c4ss0/guardian-ps5) | `v2.2.2` | Utilities & Tools | On-console PS5 family dashboard with daily playtime limits, game approvals and optional suspension. | `2027-01-01` |
| [dang3rzone/haul](https://github.com/dang3rzone/haul) | `v2.4.3` | Files & Saves | PS5 game storage and file manager for jailbroken consoles. See every game on every drive, move them safely be… | `2026-12-27` |
| [x-f1reball-x/hearbridge-ps5](https://github.com/x-f1reball-x/hearbridge-ps5) | `v1.5.3` | Utilities & Tools | Play PS5 game audio on any Bluetooth headphones or earbuds. Payload for jailbroken PS5 | `2026-12-25` |
| [disco-trooper/hush](https://github.com/disco-trooper/hush) | `v1.1.1` | Utilities & Tools | Turns off the PlayStation 5's continuous recent-gameplay recording. With nothing encoded, there is nothing fo… | `2026-11-04` |
| [stupiditytries/kabuki-ps5](https://github.com/stupiditytries/kabuki-ps5) | `v0.2.0-rc.1` | Utilities & Tools | Kabuki: a native ShellUI control-centre overlay for the PS5 that homebrew can add tiles to | `2026-10-17` |
| [kacperfr/kacpers-ps5-account-activator](https://github.com/kacperfr/kacpers-ps5-account-activator) | `v2.2.0-14.xx` | Utilities & Tools | All-in-one offline PS5 Account Activator & NP Fake Sign-in payload for firmware 14.00-14.42 (14.23 tested) | `2026-12-28` |
| [mortyzip/keepawake](https://github.com/mortyzip/keepawake) | `v1.5.0` | Utilities & Tools | — | `2026-10-10` |
| [ps5-payload-dev/klogsrv](https://github.com/ps5-payload-dev/klogsrv) | `v0.9` | Monitoring & Debugging | A socket server for jailbroken PS4s and PS5s that redirects /dev/klog to sockets connected on port 3232 | `2026-08-03` |
| [quer3q/kraken-mount](https://github.com/quer3q/kraken-mount) | `v0.6.5` | Games | Minimalist PS5/PS4 game mounter and Library manager | `2026-12-31` |
| [drakmor/kstuff-lite](https://github.com/drakmor/kstuff-lite) | `1.2-dr-test1` | System & Jailbreak | — | `2026-05-31` |
| [echostretch/kstuff-lite](https://github.com/echostretch/kstuff-lite) | `v1.11` | System & Jailbreak | — | `2026-09-21` |
| [echostretch/kstuff-ng](https://github.com/echostretch/kstuff-ng) | `v1.06` | System & Jailbreak | — | `2026-12-27` |
| [fenix46/kstuff-ng-14.xx](https://github.com/fenix46/kstuff-ng-14.xx) | `v0.2.0` | System & Jailbreak | PS5 14.xx kstuff-ng (history from mja00/kstuff-ng feat/14.00-no-tf) | `2027-01-01` |
| [pharaoh2k/kstuff-ng-p2k](https://github.com/pharaoh2k/kstuff-ng-p2k) | `v1.06-p2k.5` | System & Jailbreak | — | `2027-01-01` |
| [aydencharles/kylin-core-release](https://github.com/aydencharles/kylin-core-release) | `v2.0.0-community-lite` | Games | kylin-core-release | `2026-10-01` |
| [lowbit/leonida-enhanced-edition](https://github.com/lowbit/leonida-enhanced-edition) | `v3.4.0` | Games | GTA VI fixes and quality of life payload for jailbroken PS5. Only tested, working features. | `2026-12-30` |
| [zizc3/liveshell](https://github.com/zizc3/liveshell) | `v1.7.0` | Utilities & Tools | Animated backgrounds for PS5 home screen. | `2026-11-11` |
| [lilpez/lpz-framegen](https://github.com/lilpez/lpz-framegen) | `v2.0` | Games | Frame generation for PPSA38500 on a jailbroken PS5: 30 -> 60 FPS with MihawkGen + Guard and Lossless Scaling! | `2026-12-16` |
| [seregonwar/memdbg](https://github.com/seregonwar/memdbg) | `nightly-20261112-g6e31144` | Monitoring & Debugging | MemDBG is a high-performance memory debugging and inspection suite designed for PlayStation 4 and PlayStation… | `2026-11-13` |
| [drakmor/nanodns](https://github.com/drakmor/nanodns) | `0.4a` | Networking & Servers | Playstation 4/5 DNS proxy server | `2026-12-25` |
| [gasb07/neoenabler](https://github.com/gasb07/neoenabler) | `v0.9.2` | Games | Allows PS4 games with no PS4 Pro Support to receive patches via illusionyy's ps-patch-system that can unlock… | `2027-01-01` |
| [prastegar/netblocker](https://github.com/prastegar/netblocker) | `v0.10.1` | Networking & Servers | PS5 DNS filtering and network diagnostics | `2026-12-31` |
| [itsjokerzz/nexhen](https://github.com/itsjokerzz/nexhen) | `v1.50` | System & Jailbreak | A homebrew enabler for PS4 and PS5 with various features built from the ground up thanks to open source proje… | `2026-12-25` |
| [zerodayofficial/noupdate](https://github.com/zerodayofficial/noupdate) | `v1.0.0` | Utilities & Tools | — | `2026-11-21` |
| [earthonion/np-fake-signin](https://git.etawen.dev/earthonion/np-fake-signin) | `v1.4` | Utilities & Tools | — | `2026-10-02` |
| [earthonion/np-fake-signin](https://github.com/earthonion/np-fake-signin) | `v1.5` | Utilities & Tools | Sets PSN state to "signed in" on PS4/PS5 | `2026-12-25` |
| [theghostonline1/nuvio-ps5](https://github.com/theghostonline1/nuvio-ps5) | `v1.9.2` | Utilities & Tools | Nuvio as a PS5 app, with a native 4K HDR player built for the console's own video hardware. | `2026-12-28` |
| [jpemendonca/omnipad-ce](https://github.com/jpemendonca/omnipad-ce) | `v1.7.7` | Utilities & Tools | Play with Xbox, 8BitDo, Switch Pro and many other controllers on a jailbroken PS5. USB, 2.4 GHz dongles and B… | `2026-12-28` |
| [diegobarbosaa/omnipad-ps5](https://github.com/diegobarbosaa/omnipad-ps5) | `v1.0.4-hotfix1` | Utilities & Tools | Universal controller engine & Web Dashboard for PlayStation 5 (FW 7.00 - 13.60) | `2026-10-06` |
| [aydencharles/onionhen](https://github.com/aydencharles/onionhen) | `v1.1.0` | System & Jailbreak | Yet another toolbox for jailbroken PS5 | `2026-12-29` |
| [jamesst20/openleonidamenu](https://github.com/jamesst20/openleonidamenu) | `v0.8.1-menu` | Games | — | `2027-01-01` |
| [marcelorsdd/openpsapp](https://github.com/marcelorsdd/openpsapp) | `v0.3.6` | Utilities & Tools | PS5 homebrew: trophy and playtime tracker for jailbroken consoles, PlayStation App style, with a Media-tab ti… | `2026-12-30` |
| [0xz3n0x/orangehud](https://github.com/0xz3n0x/orangehud) | `v1.2.0` | Monitoring & Debugging | MangoHud-style in-game performance HUD for jailbroken PlayStation 5 consoles. | `2026-12-07` |
| [saawant12/orbit-play-ps5](https://github.com/saawant12/orbit-play-ps5) | `v0.8.1` | Networking & Servers | Remote Play for jailbroken PS5s on Mac, Windows and Linux. Play at home without PSN sign-in, or away from hom… | `2026-11-15` |
| [newheath/pbz-fg](https://github.com/newheath/pbz-fg) | `v0.4.3` | Utilities & Tools | Frame Generation for Phantom Blade Zero on PS5 (built on ps5-fgng). | `2026-12-31` |
| [michele-m-media/pizza-hen](https://github.com/michele-m-media/pizza-hen) | `v2.00` | System & Jailbreak | — | `2026-08-25` |
| [nakashiko/plancia](https://github.com/nakashiko/plancia) | `v0.22` | Utilities & Tools | Your PS5's bridge: space, files, homebrew catalogue, versions and crash diagnostics in one page (homebrew pay… | `2027-01-01` |
| [ghost1372/playtime](https://github.com/ghost1372/playtime) | `v1.0.0` | Utilities & Tools | A PS5 ELF payload that serves a web page listing every installed game, shows how long each one has been playe… | `2026-10-24` |
| [plabs5/plinux5-ng](https://github.com/plabs5/plinux5-ng) | `v0.1.0` | Loaders | PS5 Linux for high FW's (8.xx, 9.xx, 10.xx, 11.xx, 12.xx, 13.xx) | `2026-10-14` |
| [itsblurf/poords4](https://github.com/itsblurf/poords4) | `v0.3.0` | Utilities & Tools | Use a wireless DualShock 4 in native PS5 games on jailbroken consoles. | `2026-12-20` |
| [x1nons/prefbar](https://github.com/x1nons/prefbar) | `v0.4.2` | Monitoring & Debugging | Standalone PS5 Performance Overlay | `2026-12-26` |
| [notmaj0r/prosperomgr](https://github.com/notmaj0r/prosperomgr) | `v1.2.2` | Utilities & Tools | All-In-One manager for your PS5! | `2026-12-27` |
| [darkatek7/prosperosunshine](https://github.com/darkatek7/prosperosunshine) | `v1.0.0` | Networking & Servers | Native Sunshine-compatible Moonlight game-stream host for the PS5 | `2026-12-30` |
| [illusionyy/ps-patch-system](https://github.com/illusionyy/ps-patch-system) | `48007192576` | Games | App patching system for PS4/PS5 | `2026-12-08` |
| [mounirhero/ps-play](https://github.com/mounirhero/ps-play) | `2.1` | Utilities & Tools | — | `2026-08-15` |
| [gasb07/ps4mount](https://github.com/gasb07/ps4mount) | `v0.8.1` | Games | Allows for PKG games on USB external devices to mount on jailbroken PS5s without installing on internal stora… | `2026-12-30` |
| [eladharels/ps5-60fps](https://github.com/eladharels/ps5-60fps) | `v1.0.0` | Games | — | `2026-10-16` |
| [mangoscango/ps5-account-tools](https://github.com/mangoscango/ps5-account-tools) | `v1.4` | Utilities & Tools | — | `2026-12-30` |
| [rodri0x/ps5-airplay](https://github.com/rodri0x/ps5-airplay) | `v0.1.2` | Networking & Servers | AirPlay screen-mirroring receiver for jailbroken PS5: mirror an iPhone, iPad or Mac to your TV with sound, as… | `2026-10-14` |
| [echostretch/ps5-app-dumper](https://github.com/echostretch/ps5-app-dumper) | `v2.10` | Games | — | `2026-10-03` |
| [owendswang/ps5-aria2](https://github.com/owendswang/ps5-aria2) | `v1.37.0-3` | Networking & Servers | aria2 for PS5 | `2026-10-05` |
| [consolecenterstudio/ps5-backup-center](https://github.com/consolecenterstudio/ps5-backup-center) | `v3.3.0` | Files & Saves | Back up, compare and sync PS5 games, saves, apps and DLC between two PS5s, USB drives, a NAS, and Switch / Sw… | `2026-12-05` |
| [xxbneutzernamexx/ps5-cleanup](https://github.com/xxbneutzernamexx/ps5-cleanup) | `v2.0` | Utilities & Tools | Clean up a jailbroken PS5 like new, no reinstall. | `2026-12-31` |
| [coru182/ps5-control-hub](https://github.com/coru182/ps5-control-hub) | `v0.29` | Utilities & Tools | Mouse and keyboard support for unsupported PS5 games | `2026-12-31` |
| [kerrdec97/ps5-date-time-sync](https://github.com/kerrdec97/ps5-date-time-sync) | `v1.1.0` | Utilities & Tools | Standalone PS5 payload that automatically restores the system date and time using public NTP servers. | `2026-12-29` |
| [igorwojda/ps5-disk-space-analyzer](https://github.com/igorwojda/ps5-disk-space-analyzer) | `v1.7.0` | Files & Saves | Disk Space Analyzer for PS5 | `2026-12-31` |
| [iziman127/ps5-dualsense-deadzone](https://github.com/iziman127/ps5-dualsense-deadzone) | `v0.1` | Utilities & Tools | Deadzone filter for a drifting DualSense on a jailbroken PS5 | `2026-10-14` |
| [erickdavestech/ps5-dualsense-overlay](https://github.com/erickdavestech/ps5-dualsense-overlay) | `v1.0.1` | Monitoring & Debugging | On-screen DualSense controller overlay for a PS5 running homebrew. GPL-3.0 derivative of Common FPS for PS5. | `2026-10-04` |
| [quer3q/ps5-dump-forge](https://github.com/quer3q/ps5-dump-forge) | `v0.7.4` | Games | A toolkit for working with PS5/PS4 game dumps. Cross-platform - including the PS5 itself. | `2027-01-01` |
| [marice/ps5-exporter](https://github.com/marice/ps5-exporter) | `v0.3.2` | Monitoring & Debugging | Prometheus exporter payload for a jailbroken PS5: temperatures, uptime, storage and ShadowMountPlus game stat… | `2026-12-09` |
| [owendswang/ps5-fan-control](https://github.com/owendswang/ps5-fan-control) | `v0.3` | Utilities & Tools | Small PS5 daemon keeps applying fan temperature threshold. | `2026-08-09` |
| [swordpdf/ps5-fgng](https://github.com/swordpdf/ps5-fgng) | `v1.0.1` | Games | FGNG (FrameGen NextGeneration): frame generation for PS5 and PS5 Pro. 30 → 60, 40 → 120 and 60 → 120, set fro… | `2027-01-01` |
| [juma-sayeh/ps5-file-explorer](https://github.com/juma-sayeh/ps5-file-explorer) | `v0.2.1` | Files & Saves | Browser-based PS5 file explorer payload | `2026-06-19` |
| [dsancalm/ps5-force-120hz](https://github.com/dsancalm/ps5-force-120hz) | `v2.2.1` | Games | Payload ELF independiente para PS5 (jailbreak) que solo fuerza 120Hz en juegos. Fork reducido de ps-patch-sys… | `2026-12-31` |
| [hadobedo/ps5-freesync-vrr-unlock](https://github.com/hadobedo/ps5-freesync-vrr-unlock) | `v1.3.9` | Utilities & Tools | Unlocks PS5 VRR for FreeSync monitors over HDMI 2.0(b) + VRR on FW 5.00 and older. | `2026-12-26` |
| [gcoding97/ps5-game-compressor](https://github.com/gcoding97/ps5-game-compressor) | `v1.1.1` | Games | Standalone PS5 payload for compressing, unpacking, validating, and repairing ShadowMountPlus-mounted games | `2026-10-02` |
| [theghostonline1/ps5-game-updater](https://github.com/theghostonline1/ps5-game-updater) | `v1.1.2` | Games | Update your installed PS5 games in a few taps, on the console. Finds the newest official update for each game… | `2026-12-12` |
| [phynix88/ps5-hass-payload](https://github.com/phynix88/ps5-hass-payload) | `v0.4.2` | Monitoring & Debugging | PS5 payload (jailbroken consoles) that connects the console to Home Assistant: state, apps with covers, launc… | `2026-11-07` |
| [junmoxiaoqiu/ps5-heatline](https://github.com/junmoxiaoqiu/ps5-heatline) | `v0.1.1` | Monitoring & Debugging | Live hardware and game-performance monitor for jailbroken PS5: temperatures, fan, power, clocks, CPU/RAM/stor… | `2026-11-19` |
| [heydemoura/ps5-hltb](https://github.com/heydemoura/ps5-hltb) | `v0.3.1` | Utilities & Tools | PS5 native home-screen HowLongToBeat Main Story completion times | `2027-01-01` |
| [natkokrasevac/ps5-hltb](https://github.com/natkokrasevac/ps5-hltb) | `v1.3.1` | Utilities & Tools | A PS5 ELF payload that tracks and edits console play time, displays interactive stats, and automatically sync… | `2026-12-06` |
| [eduruiz/ps5-home](https://github.com/eduruiz/ps5-home) | `v0.2.0` | Utilities & Tools | Automatically finds the web pages running on a jailbroken PS5 and lists them in one page, with icons and favo… | `2026-12-18` |
| [make-it-goddamn-work/ps5-home-recorder](https://github.com/make-it-goddamn-work/ps5-home-recorder) | `v1.0.0` | Utilities & Tools | Full-screen PS5 recording from a payload - 15-60 fps with audio. | `2026-11-18` |
| [marice/ps5-homeassistant](https://github.com/marice/ps5-homeassistant) | `v0.3.0` | Monitoring & Debugging | Your jailbroken PS5 as a Home Assistant device: a payload that publishes temperatures, power, FPS and the gam… | `2026-10-23` |
| [erickdavestech/ps5-hud-dualsense-overlay](https://github.com/erickdavestech/ps5-hud-dualsense-overlay) | `v1.0.0` | Monitoring & Debugging | PS5 HUD and DualSense Controller Overlay: on-screen performance HUD and DualSense controller overlay for PS5… | `2026-10-05` |
| [itsplk/ps5-lapy-jb-daemon](https://github.com/itsplk/ps5-lapy-jb-daemon) | `v1.2` | System & Jailbreak | Standalone homebrew jailbreak daemon for PS5. Mimics etaHEN's jailbreak-on-demand API. Multi-firmware (3.00 t… | `2026-06-02` |
| [ps5-linux/ps5-linux-loader](https://github.com/ps5-linux/ps5-linux-loader) | `v2.6` | Loaders | Linux payload implementing HV exploits to run a custom bootloader | `2026-12-28` |
| [edigax/ps5-litejb](https://github.com/edigax/ps5-litejb) | `v1.0.3` | Loaders | 100% Offline PS5 homescreen WebKit autoloader (3.00–13.60) with Wobkot Relapse, Poops fallback & Payload Mana… | `2026-12-10` |
| [theghostonline1/ps5-lz4-compression](https://github.com/theghostonline1/ps5-lz4-compression) | `v1.6.6` | Games | Shrink PS5 games on the console itself with LZ4 asset packs and .ffpfsc compression. | `2026-12-28` |
| [darkatek7/ps5-mcp](https://github.com/darkatek7/ps5-mcp) | `v0.5.0` | Utilities & Tools | Let Claude (or any MCP client) see a jailbroken PS5's screen and press its buttons: virtual-controller payloa… | `2026-12-25` |
| [yahballon/ps5-media-gallery-payload](https://github.com/yahballon/ps5-media-gallery-payload) | `v0.1.3` | Utilities & Tools | Your PS5 Screenshots & Clips Browse your console's captured moments, organized by game. | `2026-10-14` |
| [strongt1me/ps5-medic-ui-tool](https://github.com/strongt1me/ps5-medic-ui-tool) | `v0.7.1` | Monitoring & Debugging | PS5 Medic: check-up, plain-language diagnosis and safe repair for jailbroken PS5 consoles | `2026-12-25` |
| [heydemoura/ps5-memcard](https://github.com/heydemoura/ps5-memcard) | `v0.6.0` | Files & Saves | PS5 payload that mirrors every save to a USB drive under /memcard and imports them into any profile from a we… | `2026-12-29` |
| [eladharels/ps5-netdis](https://github.com/eladharels/ps5-netdis) | `v1.0.0` | Monitoring & Debugging | — | `2026-10-16` |
| [abcde6543/ps5-ntfs-browser](https://github.com/abcde6543/ps5-ntfs-browser) | `v1.4.0` | Files & Saves | PS5-NTFS-BROWSER | `2026-11-23` |
| [knutwurst/ps5-patchdl](https://github.com/knutwurst/ps5-patchdl) | `v0.3.22` | Games | Official updates for your PS5 and PS4 games, from any browser. PatchDL runs on the PS5, finds the newest upda… | `2027-01-01` |
| [corgan2222/ps5-payload-manager](https://github.com/corgan2222/ps5-payload-manager) | `v0.7.8` | Utilities & Tools | A modern, web-based dashboard to easily manage, import, and automatically load payloads on your PS5. | `2026-12-12` |
| [itsplk/ps5-payload-manager](https://github.com/itsplk/ps5-payload-manager) | `v0.6.7` | Utilities & Tools | A modern, web-based dashboard to easily manage, import, and automatically load payloads on your PS5. | `2026-12-29` |
| [itsplk/ps5-pkg-manager](https://github.com/itsplk/ps5-pkg-manager) | `v1.5.2` | Games | A clean and intuitive package manager for PS5 | `2026-12-29` |
| [gowithme-club/ps5-playtime-tracker](https://github.com/gowithme-club/ps5-playtime-tracker) | `v1.7.0` | Utilities & Tools | PS5 playtime and trophy tracker for jailbroken consoles: hours played and sessions in PS5, PS4 and homebrew g… | `2026-12-31` |
| [rdx-sci01/ps5-questlamp](https://github.com/rdx-sci01/ps5-questlamp) | `v0.3.4` | Utilities & Tools | A native PlayStation 5 game information and statistics overlay | `2027-01-01` |
| [natedogg118/ps5-seqmgr](https://github.com/natedogg118/ps5-seqmgr) | `v1.0.0` | Utilities & Tools | Web-based payload sequencer, config editor, and game launcher for jailbroken PS5 consoles | `2026-12-28` |
| [marice/ps5-signal](https://github.com/marice/ps5-signal) | `v0.2.1` | Utilities & Tools | PS5 background payload that plays beep tunes and LED colour patterns for homebrew, through a small HTTP API o… | `2026-10-20` |
| [marice/ps5-smbd](https://github.com/marice/ps5-smbd) | `v0.3.0` | Networking & Servers | The PS5's /data and /mnt as Windows shares (SMB2/3), from a payload | `2026-11-01` |
| [maksio2019/ps5-spotify-card](https://github.com/maksio2019/ps5-spotify-card) | `v0.7.0` | Utilities & Tools | Spotify in the PS5's own music card on jailbroken consoles, no PSN needed | `2026-12-30` |
| [manos555555/ps5-suite](https://github.com/manos555555/ps5-suite) | `v8.3.4` | Networking & Servers | All-in-one companion for a jailbroken PS5: files, games, PKG install, Remote Play (Windows and Android), trop… | `2026-12-31` |
| [owendswang/ps5-syslang](https://github.com/owendswang/ps5-syslang) | `v0.3` | Utilities & Tools | PS5 payload for switching the ShellUI system language. | `2026-10-19` |
| [xvvulcanvx/ps5-tabshifter](https://github.com/xvvulcanvx/ps5-tabshifter) | `v1.4.0` | Utilities & Tools | Standalone PS5 on-console payload to move apps between Games/Media tabs and hide offline PSN bloatware (Unive… | `2026-11-13` |
| [holdmysocks/ps5-tailscale](https://github.com/holdmysocks/ps5-tailscale) | `v0.7.6` | Networking & Servers | Tailscale for jailbroken PS5: reach the console over your tailnet for Remote Play and stream to it with Moonl… | `2026-12-03` |
| [neokuze/ps5-tailscale](https://github.com/neokuze/ps5-tailscale) | `1.0.0` | Networking & Servers | Tailscale for jailbroken PS5: reach the console over your tailnet for Remote Play | `2026-10-10` |
| [blaze414/ps5-theme](https://github.com/blaze414/ps5-theme) | `v2.05` | Utilities & Tools | Custom home-screen themes for jailbroken PS5 consoles (etaHEN plugin or standalone payload): backgrounds, ico… | `2026-12-17` |
| [jlozde/ps5-thermal-doctor](https://github.com/jlozde/ps5-thermal-doctor) | `v0.2.3` | Monitoring & Debugging | — | `2026-11-08` |
| [tiancheng91/ps5-unicontroller](https://github.com/tiancheng91/ps5-unicontroller) | `v0.2.0` | Utilities & Tools | Universal Controller Support for PS5 | `2026-11-22` |
| [fiqiri-arifi/ps5-usb-vol-max](https://github.com/fiqiri-arifi/ps5-usb-vol-max) | `v1.0.0` | Utilities & Tools | PS5 payload that fixes quiet USB headsets and UAC1 DACs by raising FreeBSD /dev/mixer* playback channels from… | `2026-12-21` |
| [windystrife/ps5-vicefx](https://github.com/windystrife/ps5-vicefx) | `v1.1.2` | Games | ViceFX: FSR4 upscaling and frame generation for GTA VI on PS5 (fork of Swordpdf/ps5-mvfg) | `2026-12-24` |
| [owendswang/ps5-web-browser-fullscreen](https://github.com/owendswang/ps5-web-browser-fullscreen) | `v0.1b` | Utilities & Tools | Make PS5 web browser opens in fullscreen mode. | `2026-11-10` |
| [owendswang/ps5-web-file-manager](https://github.com/owendswang/ps5-web-file-manager) | `v1.19` | Files & Saves | A file manager for PS5 with a web UI. | `2026-12-30` |
| [itsplk/ps5-webkit-autoloader](https://github.com/itsplk/ps5-webkit-autoloader) | `v0.9.1` | Loaders | An automated payload loader for exploited PS5 consoles | `2026-12-29` |
| [mjasadi72/ps5-wled-ambient](https://github.com/mjasadi72/ps5-wled-ambient) | `v1.0.1` | Utilities & Tools | Ambient light (ambilight) for a jailbroken PS5: captures the screen on the console and drives WLED over DDP —… | `2026-12-19` |
| [techsociology/ps5_appcache_remove](https://github.com/techsociology/ps5_appcache_remove) | `v1.0.1` | Utilities & Tools | A PS5 payload that wipes WebKit browser cache, cookies, appcache, localstorage, and resource-load-statistics… | `2026-12-23` |
| [griches/ps5_devtools](https://github.com/griches/ps5_devtools) | `v0.1.0` | Monitoring & Debugging | Crash reports and memory graphs for homebrew on a jailbroken PS5: a resident payload that records every crash… | `2026-10-14` |
| [techsociology/ps5_download_manager](https://github.com/techsociology/ps5_download_manager) | `v0.1.1` | Utilities & Tools | Web-based download manager payload for jailbroken PS5: queues, resume, multi-connection downloads and a link… | `2026-12-23` |
| [junleb/ps5console](https://github.com/junleb/ps5console) | `6.5.1` | Utilities & Tools | PS5 Console 一体化 PS5 本地控制中心，将游戏挂载、存档管理、USB 手柄兼容、FTP、风扇温控和 ELF 管理整合到一个 Payload 与 Web UI 中。 当前项目用于已具备 Payload 运行… | `2026-08-31` |
| [pharaoh2k/ps5debug-ng](https://github.com/pharaoh2k/ps5debug-ng) | `1.3.5` | Monitoring & Debugging | PS5 debugger payload - userland TCP wire-protocol server hosted inside SceShellCore. GPL-3. | `2026-12-28` |
| [tojala1998/ps5diag](https://github.com/tojala1998/ps5diag) | `v1.0.1` | Monitoring & Debugging | Read-only PlayStation 5 hardware diagnostics, live system monitoring, and DxDiag-style reporting for jailbrok… | `2026-10-25` |
| [lazyboy6791/ps5homescreenmanager](https://github.com/lazyboy6791/ps5homescreenmanager) | `v2.5` | Utilities & Tools | It only does everything on your PS5 home screen. Create Folders; Custom Fonts, Themes, Music, Avatars, Tile I… | `2026-12-24` |
| [heni0xyz/ps5save](https://github.com/heni0xyz/ps5save) | `v4` | Files & Saves | USB save backup utility for jailbroken PS5’s | `2026-11-29` |
| [atreus04-gg/ps5tailscale](https://github.com/atreus04-gg/ps5tailscale) | `v1.0.3-beta` | Networking & Servers | PS5 instance of tailscale | `2026-10-08` |
| [phantomptr/ps5upload](https://github.com/phantomptr/ps5upload) | `v14.0.25` | Networking & Servers | Send games, apps and homebrew to a jailbroken PS5, and manage the console from your computer, phone or browse… | `2027-01-01` |
| [chongchonghaoman/psstats](https://github.com/chongchonghaoman/psstats) | `v0.3.4` | Utilities & Tools | PSStats — Sync PS5 playtime, 4-grade trophies & library covers via TV QR pairing to a Light/Dark/PlayStation… | `2026-12-31` |
| [mr-native/pswloader](https://github.com/mr-native/pswloader) | `v1.4.4` | Loaders | Native Windows 11 on PS5 | `2027-01-01` |
| [armanate/rdr2-60fps-runtime-patcher](https://github.com/armanate/rdr2-60fps-runtime-patcher) | `v2.0` | Games | Unlocks 60 FPS in Red Dead Redemption 2 (PS4, v1.32) on a jailbroken PS5. | `2026-10-11` |
| [elripalda/recompstore](https://github.com/elripalda/recompstore) | `v4.0.3` | Utilities & Tools | RecompStore: the free homebrew app store for jailbroken PS5. Installs and updates recompiled game ports, emul… | `2026-12-28` |
| [earthonion/remoteplay_unlock](https://github.com/earthonion/remoteplay_unlock) | `latest-testing` | Networking & Servers | — | `2026-11-02` |
| [drakmor/shadowmountplus](https://github.com/drakmor/shadowmountplus) | `1.17beta13b` | Games | Automated background auto-mounter payload for jailbroken PS5 consoles. Detects, mounts, and installs game bac… | `2026-12-24` |
| [muhammad939/shadowripper](https://github.com/muhammad939/shadowripper) | `v1.0.3` | Games | A PS5 homebrew ELF payload to rip game discs and installed titles to an exFAT USB drive with SHA-256 verifica… | `2026-12-07` |
| [ps5-payload-dev/shsrv](https://github.com/ps5-payload-dev/shsrv) | `v0.20` | Networking & Servers | A simple telnet-like shell server for jailbroken PS5s that accepts connections on port 2323 | `2026-08-03` |
| [abhi245y/spotless](https://github.com/abhi245y/spotless) | `v0.2.0-beta` | Utilities & Tools | Your music. Your console. No PSN required. Independent Spotify integration research for PS5. | `2026-10-20` |
| [natkokrasevac/store-autoloader](https://github.com/natkokrasevac/store-autoloader) | `v0.9.1` | Loaders | — | `2026-12-28` |
| [icepuente/tailscale-ps5](https://github.com/icepuente/tailscale-ps5) | `v0.1.0` | Networking & Servers | Tailscale on a jailbroken PS5: a native tsnet node via a patched Go runtime, plus elfldr over your tailnet | `2026-11-04` |
| [bizkut/unrar-ps5](https://github.com/bizkut/unrar-ps5) | `v1.4.0` | Files & Saves | PS5 UnRAR payload for extracting homebrew archives | `2026-06-18` |
| [zizc3/vi-patch](https://github.com/zizc3/vi-patch) | `v1.9.5` | Games | VI patches for PS5 | `2026-12-07` |
| [clippy95/vi.qssr](https://github.com/clippy95/vi.qssr) | `b12` | Games | Quick Spectral Super Resolution for Grand Theft Auto VI on PS5. | `2026-12-31` |
| [vyouweiyou/vicehud-native](https://github.com/vyouweiyou/vicehud-native) | `v0.14.0` | Games | Offline PS5 native 4K HUD & supplementary subtitles for GTA VI: Police Radio, NPC (bar/overhead), Radio DJ &… | `2027-01-01` |
| [hsgod/vicetuner](https://github.com/hsgod/vicetuner) | `v2.4.4` | Games | Unlock FPS/FrameGen/VRR LFC and explore Vice City in a different way on jailbroken PS5, better than ever befo… | `2026-12-27` |
| [flashierpeak/vimodloader](https://github.com/flashierpeak/vimodloader) | `beta-0.36.2` | Games | Runs PC mods for GTA VI on PS5, as they are. Beta. | `2027-01-01` |
| [ps5-payload-dev/websrv](https://github.com/ps5-payload-dev/websrv) | `v0.34` | Networking & Servers | A web server for jailbroken PS5s that accepts connections on port 8080 | `2026-08-03` |
| [hsgod/welcomehub](https://github.com/hsgod/welcomehub) | `v2.0.3` | Utilities & Tools | Enable Welcome Hub [10.00-13.60] on jailbroken PS5 [.elf] | `2026-12-16` |
| [ghost1372/welcomehubactivator](https://github.com/ghost1372/welcomehubactivator) | `v1.4.0` | Utilities & Tools | A PS5 ELF payload that enables the Welcome Hub. | `2026-12-26` |
| [owendswang/wfm-7zip-helper](https://github.com/owendswang/wfm-7zip-helper) | `v26.06-1` | Files & Saves | A separate extraction helper based on 7zip for PS5 Web File Manager. | `2026-12-23` |
| [epinorr/y2jb-update-blocker](https://github.com/epinorr/y2jb-update-blocker) | `v1.0.2` | Utilities & Tools | A PlayStation 5 payload for blocking YouTube update metadata | `2026-10-18` |
| [megacadedev/yetanothercontrollerenabler](https://github.com/megacadedev/yetanothercontrollerenabler) | `v0.0.1` | Utilities & Tools | YetAnotherControllerEnabler is a homebrew payload for a PS5. It lets a controller from another console play o… | `2026-10-04` |
| [mastershivnath007/ytps5-sponsorblock](https://github.com/mastershivnath007/ytps5-sponsorblock) | `v1.4.0` | Utilities & Tools | YouTube ad blocker + SponsorBlock for the official PS5 video app (jailbroken FW 8.20). One ELF via Payload Ma… | `2026-12-14` |
| [tonitsu-oss/ytune](https://github.com/tonitsu-oss/ytune) | `v0.3.3` | Utilities & Tools | Best way to use youtube music on your Ps5 | `2026-12-27` |
| [seregonwar/zftpd](https://github.com/seregonwar/zftpd) | `v1.9.0` | Networking & Servers | Zero-copy FTP/HTTP Daemon compatible with all POSIX systems | `2026-12-30` |
| [jinxcase000/zsshd](https://github.com/jinxcase000/zsshd) | `v0.8.1` | Networking & Servers | Minimal PS5 SSH server payload: root shell, built-in commands, scripting/automation, post-quantum KEX | `2026-11-07` |
<!-- PAYLOADS_END -->
`Source` links to the upstream repository; `Updated` is that release's publish date.

## Notes

- **Missing a payload?** Only `.elf` release assets are listed. A repo whose latest
  release ships none does not appear; request it in an issue.
- **Two similar entries?** `source`, the repository, is the identity. Forks are
  separate payloads.
- **Install names.** `filename` is the client's install key: lowercase and globally
  unique. When two entries ship the same name, the loser installs under its `id`.
- **Disappearing entries?** A failed fetch keeps the last good record. A repo that
  never resolved waits outside the catalogue and returns by itself once it resolves.
- **Checksums.** Copied from the upstream release: the API digest when present, or
  the release's own `SHA256SUMS` / `.sha256` file. Never computed here.
- **Prereleases.** The newest stable release wins; releases marked pre-release are
  skipped unless a repo opts in with `track_prerelease = true` in `manual.toml`.
  Drafts never ship.
- **Icons.** A repository's bundled icon file (`assets/icon0.png` and similar)
  is preferred, falling back to the GitHub owner avatar; non-GitHub sources can
  use a matching GitHub author login. Images are converted into compact data
  URIs in `icons.json`, keyed by content hash so identical images share one entry.

## Maintaining

`sources/` is the only writable surface. `manual/` holds everything a human edits;
`mirror/` belongs to the collector.

| File | Meaning | Written by |
| --- | --- | --- |
| `sources/manual/additional.json` | repos nobody else lists | owner |
| `sources/manual/manual.toml` | corrections to a listed repo | owner |
| `sources/mirror/mirror.toml` | which repository each mirror copies | owner |
| `sources/mirror/*.json` | snapshots of upstream lists | `collect` |

Layers merge in a fixed order: additional, then manual, then mirrors alphabetically.
Curated answers land before mirrored copies. Every file under `sources/` is kept in
dictionary order (case-insensitive); the build refuses an unsorted file.

- **Add a repo.** One url line in `additional.json`. A JSON there holds url strings
  only; any judgement belongs in the TOML beside it.
- **Correct a repo.** Add a table keyed by the repo url to `manual.toml`.
  `asset_pattern = '^that-one\.elf$'` picks the asset (`re.search`, case-insensitive).
  `skip = true` removes it from every source, with the reason in a comment above the
  table. `track_prerelease = true` lets a newer pre-release win, for a repo whose
  meaningful releases are pre-releases. `category` overrides the derived category
  with one of `System & Jailbreak`, `Loaders`, `Games`, `Files & Saves`,
  `Networking & Servers`, `Monitoring & Debugging` or `Utilities & Tools`. An empty
  table is rejected, and a correction nothing else lists is warned about and skipped.
- **Mirror another list.** Add a table keyed by their repository to `mirror.toml`,
  with `url` pointing at its list, then run `collect`. The snapshot lands as
  `<repo>.json`, named after the key's repo segment in lowercase. `collect` never
  deletes and refuses to shrink a mirror by more than 30% in one run; `--force`
  accepts that on purpose.

### Pipeline

| Command | Does |
| --- | --- |
| `python scripts/atlas.py collect` | refresh mirror snapshots (network) |
| `python scripts/atlas.py build` | observe releases, shape `payloads.json` (network) |
| `python scripts/atlas.py build --offline` | re-shape from `build/releases.json`, no network |
| `python scripts/atlas.py icons` | prefer a repo-bundled icon or owner avatar, write `icons.json` and attach `icon_key` entries (network; needs Pillow) |
| `python scripts/atlas.py render` | regenerate the blocks in this page (idempotent) |
| `python scripts/atlas.py mirror` | probe the proxy candidates, write `payloads-cn.json` (network) |
| `python scripts/atlas.py site` | package `_site/` for Pages |

Requires Python 3.11+ (`tomllib`) and an authenticated `gh` CLI for `build`. Tests:
`python3 -m unittest discover -s tests` (no network).

### Audit signal

`build` also reports the items a person may need to act on: an `asset_pattern`
that matches nothing, an asset choice left ambiguous, or a correction whose repo
no other source lists. None of them block a publication; they are printed as a
GitHub warning naming each repo, so a scheduled run that drifted shows up marked
in the Actions list.

`python scripts/atlas.py render` regenerates exactly two blocks in this file from
`payloads.json`, each fenced by a pair of HTML-comment markers: the record count
between `STATS_START` and `STATS_END` (inventory, categories and icon coverage), and the whole payload table between
`PAYLOADS_START` and `PAYLOADS_END`. Do not edit anything inside either pair by
hand — the next scheduled build overwrites it. Everything outside them (this page's
prose, the Quick start steps, the Maintaining tables) is hand-written, survives
`render` unchanged, and is meant to be edited here.

