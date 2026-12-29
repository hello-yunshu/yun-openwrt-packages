# Yun OpenWrt Packages

**简体中文** · [English](README.en.md)

为 OpenWrt 24.10.8 与 25.12.6 构建的签名软件源：按版本和包架构发布，由 CI 自动构建、校验并部署，供 YunWrt 与独立 OpenWrt 设备使用。

[![Build unified OpenWrt feed candidate](https://github.com/hello-yunshu/yun-openwrt-packages/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/hello-yunshu/yun-openwrt-packages/actions/workflows/build.yml)
[![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-blue.svg)](LICENSE)

[软件源](https://hello-yunshu.github.io/yun-openwrt-packages/) · [安装说明](docs/INSTALL.md) · [支持策略](docs/SUPPORT.md) · [构建记录](https://github.com/hello-yunshu/yun-openwrt-packages/actions/workflows/build.yml)

## 安装

核对 `/etc/openwrt_release` 中的版本与 `DISTRIB_ARCH`，再按[安装说明](docs/INSTALL.md)校验并导入公钥。保留 OpenWrt 官方软件源，以便解析依赖。

| OpenWrt | 包管理器 | 软件源路径 |
| --- | --- | --- |
| 24.10.8 | `opkg` | `24.10.8/<package-arch>/` |
| 25.12.6 | `apk` | `25.12.6/<package-arch>/packages.adb` |

路径相对于[软件源首页](https://hello-yunshu.github.io/yun-openwrt-packages/)。APK 源直接指向 `packages.adb`。新安装请使用版本化路径；根路径 `<arch>/packages.adb` 保留兼容，由发布流水线在每次发布时自动镜像最新 apk 发行版，见 [x86_64](x86_64/README.md) 与 [aarch64_generic](aarch64_generic/README.md)。

## 软件包

<!-- AUTO:START -->
> **已发布** · 26 个软件包 · 源锁 `5075e647` · [构建 52529447787](https://github.com/hello-yunshu/yun-openwrt-packages/actions/runs/52529447787)

| 软件包 | 用途 | 版本 | 覆盖范围 |
| --- | --- | --- | --- |
| [luci-app-nginx-manager](https://github.com/hello-yunshu/luci-app-nginx-manager) | Nginx 站点、证书与日志管理 | 1.9.1 | 24.10 / 25.12 / 25.12 · 11 种架构 |
| [luci-app-cloudflare-ip](https://github.com/hello-yunshu/luci-app-cloudflare-ip) | Cloudflare IP 测速优选与节点更新 | 3.2.2 | 24.10 / 25.12 / 25.12 · 11 种架构 |
| [luci-app-upnp-nat-relay](https://github.com/hello-yunshu/luci-app-upnp-nat-relay) | 下游 UPnP 映射中继到上游 | 1.3.19 | 24.10 / 25.12 / 25.12 · 11 种架构 |
| [luci-app-openclash](https://github.com/vernesong/OpenClash) | 第三方 Clash / Mihomo LuCI 插件 | 0.48.002 | 24.10 / 25.12 / 25.12 · 11 种架构 |
| [luci-app-performance-manager-all](https://github.com/hello-yunshu/luci-app-performance-manager) | 网络性能测试与事务式调优 | 1.1.7 | 24.10 / 25.12 / 25.12 · 6 种架构 |
| [rill-runtime](https://github.com/hello-yunshu/rill-openwrt-packages) | Rill 通用运行时 | 1.10.0-r6 | 24.10 / 25.12 / 25.12 · 6 种架构 |
| [rill-runtime-manager](https://github.com/hello-yunshu/rill-openwrt-packages) | Rill Runtime 软件包管理 | 1.0.0 | 24.10 / 25.12 / 25.12 · 11 种架构 |
| [mosdns](https://github.com/sbwml/luci-app-mosdns) | DNS 分流与转发核心 | 5.3.4.1-r15 | 25.12 / 25.12 · 3 种架构 |
| [luci-app-mosdns](https://github.com/sbwml/luci-app-mosdns) | mosdns 的 LuCI 界面 | 1.7.15.3 | 25.12 / 25.12 · 3 种架构 |
| [cloudflare-ip-mark-exec](https://github.com/hello-yunshu/luci-app-cloudflare-ip) | CFI 默认硬依赖：Mark 协议能力执行器 | 3.2.2 | 24.10 / 25.12 / 25.12 · 11 种架构 |
| [kmod-tcp-bbr3](https://github.com/QiuSimons/OpenWrt-Add) | — | 1.0.0 | 24.10 / 25.12 / 25.12 · 1 种架构 |
| [vmlinux-btf](https://github.com/QiuSimons/OpenWrt-Add) | — | 6.12.122 | 24.10 / 25.12 / 25.12 · 1 种架构 |
| [system-addon](https://github.com/QiuSimons/OpenWrt-Add) | — | 1.0 | 24.10 / 25.12 / 25.12 · 1 种架构 |
| [flowcone](https://github.com/QiuSimons/OpenWrt-Add) | — | 0.2.11 | 24.10 / 25.12 / 25.12 · 1 种架构 |
| [nat6](https://github.com/QiuSimons/OpenWrt-Add) | — | 1.0.0 | 24.10 / 25.12 / 25.12 · 1 种架构 |
| [luci-app-flowcone](https://github.com/QiuSimons/OpenWrt-Add) | — | 26.363.20628~78518fc | 24.10 / 25.12 / 25.12 · 1 种架构 |
| [bandix](https://github.com/QiuSimons/OpenWrt-Add) | — | 0.12.12 | 24.10 / 25.12 / 25.12 · 1 种架构 |
| [luci-app-bandix](https://github.com/QiuSimons/OpenWrt-Add) | — | 0.12.12 | 24.10 / 25.12 / 25.12 · 1 种架构 |
| [vc100](https://github.com/QiuSimons/OpenWrt-Add) | — | 2026.12.28.062914 | 24.10 / 25.12 / 25.12 · 1 种架构 |
| [luci-app-vc100](https://github.com/QiuSimons/OpenWrt-Add) | — | 0.1.0 | 24.10 / 25.12 / 25.12 · 1 种架构 |
| [luci-app-arpbind](https://github.com/QiuSimons/OpenWrt-Add) | — | 26.363.20628~78518fc | 24.10 / 25.12 / 25.12 · 1 种架构 |
| [luci-app-ramfree](https://github.com/QiuSimons/OpenWrt-Add) | — | 26.363.20628~78518fc | 24.10 / 25.12 / 25.12 · 1 种架构 |
| [luci-app-aurora-config](https://github.com/QiuSimons/OpenWrt-Add) | — | 1.2.5 | 24.10 / 25.12 / 25.12 · 1 种架构 |
| [luci-theme-aurora](https://github.com/QiuSimons/OpenWrt-Add) | — | 1.4.4 | 24.10 / 25.12 / 25.12 · 1 种架构 |
| [luci-theme-vantage](https://github.com/QiuSimons/OpenWrt-Add) | — | 1.5.1 | 24.10 / 25.12 / 25.12 · 1 种架构 |
| [geo2txt](https://github.com/QiuSimons/OpenWrt-Add) | — | 1.0.1 | 24.10 / 25.12 / 25.12 · 3 种架构 |

*本表随发布自动更新；完整架构与资格矩阵见 [support-matrix.json](https://hello-yunshu.github.io/yun-openwrt-packages/support-matrix.json)。*
<!-- AUTO:END -->

## 发布与验证

每次发布从锁定上游 commit 构建完整矩阵，通过构建与签名门槛后部署到 GitHub Pages。自动发布门槛为 `build-verified`，只覆盖构建与签名身份；干净安装、升级与设备运行以对应验证记录为准。

[candidate.json](https://hello-yunshu.github.io/yun-openwrt-packages/candidate.json) · [验证进度](docs/QUALIFICATION-PROGRESS.md) · [构建说明](docs/BUILD.md) · [签名公钥](keys/README.md)

## 许可证

仓库条款见 [LICENSE](LICENSE)。各软件包保留各自的上游许可证。
