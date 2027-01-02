"""Category vocabulary and classification rules for the client catalogue."""

import re

# The vocabulary matches the seven categories of upstream
# itsPLK/ps5-payloads-mirror (its payloads_v2.json and CONTRIBUTING.md), so the
# two catalogues never diverge. Upstream files each payload by its primary
# purpose, not by its transport or name token: System & Jailbreak is the
# jailbreak core itself (HENs, kstuff, kernel/FPKG patches), while account and
# generic system tweaks are Utilities & Tools; Loaders start payload chains or
# another OS (ELF loaders, autoloaders, Linux/Windows boot payloads); Games
# installs, mounts, dumps, patches or mods games; Files & Saves manages files,
# saves and storage; Networking & Servers transfers data or serves the network;
# Monitoring & Debugging observes, reports or diagnoses the console (debuggers,
# logs, telemetry, overlays, hardware diagnostics); anything unmatched lands in
# Utilities & Tools.
#
# Derivation is name-first: a payload whose name announces its kind (kstuff,
# ftpsrv, ps5debug, ...) is filed by that; otherwise the description is matched
# against the service phrases below (never the name again, so a name token
# cannot leak past a name rule into a text rule). Rules about payloads that
# modify, mount or patch games come before the broad catch-all. manual.toml's
# `category` overrides a rule when a repo's name and description carry too
# little to tell.
CATEGORY_LOADERS = "Loaders"
CATEGORY_SYSTEM = "System & Jailbreak"
CATEGORY_GAMES = "Games"
CATEGORY_FILES = "Files & Saves"
CATEGORY_NETWORK = "Networking & Servers"
CATEGORY_MONITORING = "Monitoring & Debugging"
CATEGORY_DEFAULT = "Utilities & Tools"
CATEGORY_NAMES = (CATEGORY_SYSTEM, CATEGORY_LOADERS, CATEGORY_GAMES, CATEGORY_FILES,
                  CATEGORY_NETWORK, CATEGORY_MONITORING, CATEGORY_DEFAULT)
CATEGORY_NAME_RULES = [
    (r"kstuff|kernel|jailbreak|\bjb\b|(?:eta|onion|nex|pizza)[-_ ]?hen\b|exploit|fself|npdrm|lapy",
     CATEGORY_SYSTEM),
    (r"elfldr|elf[-_ ]?(?:loader|launcher)|autoload|litejb|pswloader|linux[-_ ]?loader|plinux|payload[-_ ]?loader",
     CATEGORY_LOADERS),
    (r"gta|\bvice(?:city|hud|tuner|fx)?\b|leonida|rdr2|red[-_ ]?dead|\bvi\b|vimodloader|modloader|voice[-_ ]?loader"
     r"|qssr|framegen|fgng|mvfg|fpsunlock|60fps|lz4|game[-_ ]?compressor|dump[-_ ]?forge|dumper|shadowripper"
     r"|shadowmount|ps4mount|kraken|pkg[-_ ]?manager|patchdl|game[-_ ]?updater|ps[-_ ]?patch|cheatrunner",
     CATEGORY_GAMES),
    (r"file[-_ ]?(?:manager|explorer|browser)|fileden|bfpilot|ntfs[-_ ]?browser|\bhaul\b|savemgr"
     r"|save[-_ ]?(?:manager|mounter)|ps5save|memcard|disk[-_ ]?space|backup|unrar|7zip|wfm", CATEGORY_FILES),
    (r"ftpsrv|ftpd|zftpd|\bftp\b|websrv|shsrv|zsshd|\bsshd?\b|smbd?|dns|tailscale|upload|aria2|airplay"
     r"|sunshine|netblocker|remote[-_ ]?play", CATEGORY_NETWORK),
    (r"debug|gdbsrv|\bgdb\b|klogsrv|klog|exporter|homeassistant|hass[-_ ]?payload|prefbar|orangehud"
     r"|fps[-_ ]?monitor|heatline|thermal|ps5diag|devtools|memdbg|\bhud\b|\boverlay\b|netdis|monitor",
     CATEGORY_MONITORING),
]
CATEGORY_TEXT_RULES = [
    (r"save[-_ ]?(?:manager|backup|data|file|mounter|mount)|(?:ps[45](?:/ps5)?|games?|console)\b[^.]{0,24}?\bsaves\b"
     r"|file (?:manager|explorer|browser)|disk space|storage (?:usage|and file)|archive|unrar|7-?zip|memcard",
     CATEGORY_FILES),
    (r"performance (?:overlay|hud|monitor)|hardware (?:monitor|diagnostic)|live (?:system|hardware) monitoring"
     r"|prometheus|home assistant|\bmqtt\b|memory debug|debugger|crash report|\bgdb\b|klog"
     r"|temperatures?, (?:power|uptime|fps)|diagnosis|check-up", CATEGORY_MONITORING),
    (r"homebrew (?:enabler|environment)|jailbreak daemon|npdrm|fself", CATEGORY_SYSTEM),
    (r"elf loader|payload loader|autoloader|bootloader|custom uefi|elf payload launcher|webkit autoloader",
     CATEGORY_LOADERS),
    (r"fpkg|shadowmount|kraken|ps-patch-system|\bps4 games\b|installed titles"
     r"|game (?:discs?|dumps?|images|patcher|mounter)|sideload[^.]*libraries|(?:game|pkg|fpkg|disc|image)[- ]?mounter\b",
     CATEGORY_GAMES),
    (r"remote play|moonlight|sunshine|screen[- ]mirroring|dns (?:proxy|server|filtering)|telnet|ssh server"
     r"|smb2?/3?|smb \(|web server|http server|https? daemon|socket server|network diagnostics"
     r"|every network port|file sharing|tailscale|airplay", CATEGORY_NETWORK),
]


def derive_category(name: str, description: str) -> str:
    lowered = name.lower()
    for pattern, category in CATEGORY_NAME_RULES:
        if re.search(pattern, lowered):
            return category
    text = description.lower()
    for pattern, category in CATEGORY_TEXT_RULES:
        if re.search(pattern, text):
            return category
    return CATEGORY_DEFAULT
