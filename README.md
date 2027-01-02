<p align="center">
  <img src="docs/icon.svg" width="72" height="72" alt="PS5 Payloads Atlas">
</p>

<h1 align="center">PS5 Payloads Atlas</h1>

<p align="center" ><em>One link. Every PS5 payload. Straight from their authors.</em></p>

<p align="center">
  <a href="https://lucaszhongsj.github.io/ps5-payloads-atlas/"><img src="https://img.shields.io/badge/Website-Browse%20the%20catalogue%20%E2%86%92-0071e3?style=for-the-badge" alt="Website — Browse the catalogue"></a>
</p>

**PS5 Payloads Atlas** is a community-maintained catalogue of PS5 payloads for
[ps5-payload-manager](https://github.com/itsPLK/ps5-payload-manager). Browse it on the
website, or add its source URL to Payload Manager. No binaries are hosted by the atlas:
every entry links to its author's upstream release.

## Add to Payload Manager in 2 steps

1. Open [the website](https://lucaszhongsj.github.io/ps5-payloads-atlas/) and click
   **Copy Source URL**. Direct is selected by default; users in mainland China with slow
   access can switch to the Mirror.
2. In Payload Manager: **Settings → Manage Sources → Add Source**, then paste it.

> List stays empty? Enable third-party payload repositories in Payload Manager Settings,
> then refresh the source.

| Source | URL |
| --- | --- |
| **Direct** | `https://lucaszhongsj.github.io/ps5-payloads-atlas/payloads.json` |
| **Mirror** (mainland China) | `https://cdn.jsdelivr.net/gh/lucaszhongsj/ps5-payloads-atlas@main/payloads-cn.json` |

The Direct source is served directly from GitHub, synced with upstream every 6 hours.
The Mirror is the same catalogue via jsDelivr, with release downloads routed through a
public proxy; it may lag up to 12 hours. The proxy is a third party outside this project's
control and can see download requests, including the client's address; every routed
entry carries a SHA-256 that Payload Manager verifies, and entries without a checksum
stay direct.

## On the website

- **Search, filter and sort** — search by name, author, repository or description, filter
  by category, and sort by payload, author, category or last update.
- **Copy the source URL in one click** — Direct, or Mirror for users in mainland China.
- **Verify before you install** — expand any entry for its filename, SHA-256 (when the
  upstream release publishes one), upstream source and update time in your timezone.

<p align="center">
  <img src="docs/screenshot.png" height="400" alt="PS5 Payloads Atlas on desktop in dark theme — the catalogue with the Games filter, search and an expanded payload entry">
  <img src="docs/screenshot-mobile.png" height="400" alt="PS5 Payloads Atlas on mobile in dark theme — the same catalogue, filter, search and expanded payload entry">
  &emsp;&emsp;
  <img src="docs/screenshot-light.png" height="400" alt="PS5 Payloads Atlas on desktop in light theme — the catalogue with the Games filter, search and an expanded payload entry">
  <img src="docs/screenshot-mobile-light.png" height="400" alt="PS5 Payloads Atlas on mobile in light theme — the same catalogue, filter, search and expanded payload entry">
</p>

*Screenshots of the live website in dark and light themes; entries and counts change over time.*

## FAQ

- **Missing a payload?** Only `.elf` release assets are listed. A repository whose latest
  release ships none does not appear; request it in an issue.
- **Two similar entries?** Each upstream repository is its own entry, so forks appear
  separately.
- **Where do checksums come from?** From the upstream release, as published by its
  author. The atlas never computes them.

## Contributing

[![ps5-payloads-atlas](https://github.com/lucaszhongsj/ps5-payloads-atlas/actions/workflows/ps5-payloads-atlas.yml/badge.svg?branch=main)](https://github.com/lucaszhongsj/ps5-payloads-atlas/actions/workflows/ps5-payloads-atlas.yml)

- Suggest a repository, or report an entry that is wrong or outdated, through the
[issue templates](https://github.com/lucaszhongsj/ps5-payloads-atlas/issues/new/choose).
- Maintainer documentation lives in [docs/MAINTAINING.md](docs/MAINTAINING.md).

The catalogue data is MIT licensed; each payload keeps its own upstream license. Install
third-party content at your own risk.
