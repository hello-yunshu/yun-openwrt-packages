# Yun OpenWrt Packages

[简体中文](README.md) · **English**

Signed OpenWrt package feeds for 24.10.8 and 25.12.6: published by release and package architecture, built, verified, and deployed by CI for YunWrt and standalone OpenWrt devices.

[![Build unified OpenWrt feed candidate](https://github.com/hello-yunshu/yun-openwrt-packages/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/hello-yunshu/yun-openwrt-packages/actions/workflows/build.yml)
[![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-blue.svg)](LICENSE)

[Feed](https://hello-yunshu.github.io/yun-openwrt-packages/) · [Setup](docs/INSTALL.md) · [Support policy](docs/SUPPORT.md) · [Builds](https://github.com/hello-yunshu/yun-openwrt-packages/actions/workflows/build.yml)

## Install

Check the release and `DISTRIB_ARCH` in `/etc/openwrt_release`, then follow the [setup guide](docs/INSTALL.md) to verify and install the signing key. Keep the official OpenWrt feeds enabled so dependencies resolve.

| OpenWrt | Package manager | Feed path |
| --- | --- | --- |
| 24.10.8 | `opkg` | `24.10.8/<package-arch>/` |
| 25.12.6 | `apk` | `25.12.6/<package-arch>/packages.adb` |

Paths are relative to the [feed site](https://hello-yunshu.github.io/yun-openwrt-packages/). Point APK sources at `packages.adb` directly. Use the versioned paths for new installs; the bare `<arch>/packages.adb` path is kept working by mirroring the newest apk release on every publish, see [x86_64](x86_64/README.md) and [aarch64_generic](aarch64_generic/README.md).

## Packages

<!-- AUTO:START -->
> **Published** · 10 packages · source lock `e244e6e1` · [build 50575472118](https://github.com/hello-yunshu/yun-openwrt-packages/actions/runs/50575472118)

| Package | Purpose | Version | Coverage |
| --- | --- | --- | --- |
| [luci-app-nginx-manager](https://github.com/hello-yunshu/luci-app-nginx-manager) | Nginx sites, certificates, and logs | 1.8.14 | 24.10 / 25.12 · 7 archs |
| [luci-app-cloudflare-ip](https://github.com/hello-yunshu/luci-app-cloudflare-ip) | Cloudflare IP speed tests and endpoint updates | 3.2.0 | 24.10 / 25.12 · 7 archs |
| [luci-app-upnp-nat-relay](https://github.com/hello-yunshu/luci-app-upnp-nat-relay) | Relays downstream UPnP mappings upstream | 1.3.17 | 24.10 / 25.12 · 7 archs |
| [luci-app-openclash](https://github.com/vernesong/OpenClash) | Third-party Clash / Mihomo LuCI app | 0.48.002 | 24.10 / 25.12 · 7 archs |
| [luci-app-performance-manager-all](https://github.com/hello-yunshu/luci-app-performance-manager) | Network performance tests and transactional tuning | 1.1.3 | 24.10 / 25.12 · 6 archs |
| [rill-runtime](https://github.com/hello-yunshu/rill-openwrt-packages) | Shared Rill runtime | 1.10.0-r2 | 24.10 / 25.12 · 6 archs |
| [rill-runtime-manager](https://github.com/hello-yunshu/rill-openwrt-packages) | Manages Rill Runtime packages | 1.0.0 | 24.10 / 25.12 · 7 archs |
| [mosdns](https://github.com/sbwml/luci-app-mosdns) | DNS routing and forwarding core | 5.3.4.1-r15 | 25.12 · 2 archs |
| [luci-app-mosdns](https://github.com/sbwml/luci-app-mosdns) | LuCI interface for mosdns | 1.7.15.3 | 25.12 · 2 archs |
| [cloudflare-ip-mark-exec](https://github.com/hello-yunshu/luci-app-cloudflare-ip) | — | 3.2.0 | 24.10 / 25.12 · 2 archs |

*Updated automatically on every published feed; see [support-matrix.json](https://hello-yunshu.github.io/yun-openwrt-packages/support-matrix.json) for the full architecture and qualification matrix.*
<!-- AUTO:END -->

## Publishing and verification

Each publish builds the full matrix from locked upstream commits and deploys to GitHub Pages once the build and signing gates pass. The automatic publishing threshold is `build-verified`, which covers build and signing identity only; clean install, upgrade, and device runtime rely on their own qualification records.

[Build summary](https://hello-yunshu.github.io/yun-openwrt-packages/candidate.json) · [Qualification progress](docs/QUALIFICATION-PROGRESS.md) · [Build guide](docs/BUILD.md) · [Signing keys](keys/README.md)

## License

Repository terms are in [LICENSE](LICENSE). Each package keeps its own upstream license.
