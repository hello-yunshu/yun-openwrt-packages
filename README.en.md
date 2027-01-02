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
> **Published** · 26 packages · source lock `565442fb` · [build 53260429790](https://github.com/hello-yunshu/yun-openwrt-packages/actions/runs/53260429790)

| Package | Purpose | Version | Coverage |
| --- | --- | --- | --- |
| [luci-app-nginx-manager](https://github.com/hello-yunshu/luci-app-nginx-manager) | Nginx sites, certificates, and logs | 1.9.1 | 24.10 / 25.12 / 25.12 · 11 archs |
| [luci-app-cloudflare-ip](https://github.com/hello-yunshu/luci-app-cloudflare-ip) | Cloudflare IP speed tests and endpoint updates | 3.2.2 | 24.10 / 25.12 / 25.12 · 11 archs |
| [luci-app-upnp-nat-relay](https://github.com/hello-yunshu/luci-app-upnp-nat-relay) | Relays downstream UPnP mappings upstream | 1.3.20 | 24.10 / 25.12 / 25.12 · 11 archs |
| [luci-app-openclash](https://github.com/vernesong/OpenClash) | Third-party Clash / Mihomo LuCI app | 0.48.002 | 24.10 / 25.12 / 25.12 · 11 archs |
| [luci-app-performance-manager-all](https://github.com/hello-yunshu/luci-app-performance-manager) | Network performance tests and transactional tuning | 1.1.8 | 24.10 / 25.12 / 25.12 · 6 archs |
| [rill-runtime](https://github.com/hello-yunshu/rill-openwrt-packages) | Shared Rill runtime | 1.10.0-r6 | 24.10 / 25.12 / 25.12 · 6 archs |
| [rill-runtime-manager](https://github.com/hello-yunshu/rill-openwrt-packages) | Manages Rill Runtime packages | 1.0.0 | 24.10 / 25.12 / 25.12 · 11 archs |
| [mosdns](https://github.com/sbwml/luci-app-mosdns) | DNS routing and forwarding core | 5.3.4.1-r15 | 25.12 / 25.12 · 3 archs |
| [luci-app-mosdns](https://github.com/sbwml/luci-app-mosdns) | LuCI interface for mosdns | 1.7.15.3 | 25.12 / 25.12 · 3 archs |
| [cloudflare-ip-mark-exec](https://github.com/hello-yunshu/luci-app-cloudflare-ip) | CFI default hard dependency: Mark capability executor | 3.2.2 | 24.10 / 25.12 / 25.12 · 11 archs |
| [kmod-tcp-bbr3](https://github.com/QiuSimons/OpenWrt-Add) | — | 1.0.0 | 24.10 / 25.12 / 25.12 · 1 archs |
| [vmlinux-btf](https://github.com/QiuSimons/OpenWrt-Add) | — | 6.12.122 | 24.10 / 25.12 / 25.12 · 1 archs |
| [system-addon](https://github.com/QiuSimons/OpenWrt-Add) | — | 1.0 | 24.10 / 25.12 / 25.12 · 1 archs |
| [flowcone](https://github.com/QiuSimons/OpenWrt-Add) | — | 0.2.11 | 24.10 / 25.12 / 25.12 · 1 archs |
| [nat6](https://github.com/QiuSimons/OpenWrt-Add) | — | 1.0.0 | 24.10 / 25.12 / 25.12 · 1 archs |
| [luci-app-flowcone](https://github.com/QiuSimons/OpenWrt-Add) | — | 26.363.20628~78518fc | 24.10 / 25.12 / 25.12 · 1 archs |
| [bandix](https://github.com/QiuSimons/OpenWrt-Add) | — | 0.12.12 | 24.10 / 25.12 / 25.12 · 1 archs |
| [luci-app-bandix](https://github.com/QiuSimons/OpenWrt-Add) | — | 0.12.12 | 24.10 / 25.12 / 25.12 · 1 archs |
| [vc100](https://github.com/QiuSimons/OpenWrt-Add) | — | 2026.12.28.062914 | 24.10 / 25.12 / 25.12 · 1 archs |
| [luci-app-vc100](https://github.com/QiuSimons/OpenWrt-Add) | — | 0.1.0 | 24.10 / 25.12 / 25.12 · 1 archs |
| [luci-app-arpbind](https://github.com/QiuSimons/OpenWrt-Add) | — | 26.363.20628~78518fc | 24.10 / 25.12 / 25.12 · 1 archs |
| [luci-app-ramfree](https://github.com/QiuSimons/OpenWrt-Add) | — | 26.363.20628~78518fc | 24.10 / 25.12 / 25.12 · 1 archs |
| [luci-app-aurora-config](https://github.com/QiuSimons/OpenWrt-Add) | — | 1.2.6 | 24.10 / 25.12 / 25.12 · 1 archs |
| [luci-theme-aurora](https://github.com/QiuSimons/OpenWrt-Add) | — | 1.4.7 | 24.10 / 25.12 / 25.12 · 1 archs |
| [luci-theme-vantage](https://github.com/QiuSimons/OpenWrt-Add) | — | 1.5.3 | 24.10 / 25.12 / 25.12 · 1 archs |
| [geo2txt](https://github.com/QiuSimons/OpenWrt-Add) | — | 1.0.1 | 24.10 / 25.12 / 25.12 · 3 archs |

*Updated automatically on every published feed; see [support-matrix.json](https://hello-yunshu.github.io/yun-openwrt-packages/support-matrix.json) for the full architecture and qualification matrix.*
<!-- AUTO:END -->

## Publishing and verification

Each publish builds the full matrix from locked upstream commits and deploys to GitHub Pages once the build and signing gates pass. The automatic publishing threshold is `build-verified`, which covers build and signing identity only; clean install, upgrade, and device runtime rely on their own qualification records.

[Build summary](https://hello-yunshu.github.io/yun-openwrt-packages/candidate.json) · [Qualification progress](docs/QUALIFICATION-PROGRESS.md) · [Build guide](docs/BUILD.md) · [Signing keys](keys/README.md)

## License

Repository terms are in [LICENSE](LICENSE). Each package keeps its own upstream license.
