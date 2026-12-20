# OpenWrt-Add 包吸纳清单与迁移顺序

本文记录 `QiuSimons/OpenWrt-Add` 的排查结论、YunWrt 实际依赖全集，以及把包迁入 `yun-openwrt-packages` 自有 feed 的两批计划。第一批只做内核强耦合包，其余按实际使用优先级排序，不一次全搬。

## 1. OpenWrt-Add 概况

- 仓库：`https://github.com/QiuSimons/OpenWrt-Add`，维护者 `QiuSimons`；`main` 分支，无根级 `LICENSE`/`COPYING` 文件，许可证按包在 Makefile 的 `PKG_LICENSE` 与源码目录声明（GPL/Apache-2.0/MIT/BSD/Proprietary 混合）。
- 结构：`apps/`（应用/驱动/工具配方）、`themes/`（LuCI 主题）、`legacy/`（Lua 旧架构）、`invasive/`（侵入式补丁）、`core/`（同步与容器构建脚本）、`certs/`（feed 公钥）、`.github/workflows/`（同步与构建部署）。
- 构建：`Update_PKG` 定时把 `packages.conf` 里的上游仓库同步进仓库；`build-feed.yml` 用 `git ls-remote --tags https://github.com/openwrt/openwrt.git | sort -V | tail -1` 解析最新 OpenWrt 版本，在 `openwrt/sdk` 容器里逐个编译 `.apk`。
- 部署：`core/scripts/generate_index.sh` 用 `apk mkndx --allow-untrusted --sign` 生成签名 `packages.adb`，再经 GitHub Pages 发布到 `https://qiusimons.github.io/OpenWrt-Add/<arch>/`。
- 失败频率（可见历史，GitHub 仅保留最近 3 天 workflow run）：12 次运行中 8 成功 / 2 失败 / 2 取消；本次 25.12.7 构建失败原因是 `docker.io/openwrt/sdk:x86_64-25.12.7: not found`，随后 Pages 未更新，线上索引仍为 2026-12-18 的 25.12.6 构建。
- 线上索引规模：x86_64 共 249 个包（2026-12-18 25.12.6 快照）。

## 2. 第一批：已迁入自有 feed 的内核强耦合包

| 包 | 来源 | 许可证 | 版本/跟版方式 | 自有 feed 状态 |
|---|---|---|---|---|
| `kmod-tcp-bbr3` | https://github.com/QiuSimons/OpenWrt-Add (apps/tcp-bbr3) ← https://github.com/hrimfaxi/tcp_bbr_modules @ c5c557584175b5fed8939bf91ec249aed158597d | Dual BSD/GPL | 固定 PKG_VERSION=1.0.0 / PKG_RELEASE=4；内核 ABI 随 SDK 自动生成 | 已加入 `metadata/source-lock.json`（pinned `fbbceb954a7db40968b8d6678843221c3d3f347d`），仅 25.12.7 / x86_64 |
| `vmlinux-btf` | https://github.com/QiuSimons/OpenWrt-Add (apps/vmlinux-btf) ← https://github.com/QiuSimons/vmlinux-btf | 源码头 GPL-3.0-or-later（Makefile PKG_LICENSE 为空） | PKG_VERSION=$(LINUX_VERSION) 跟随 SDK 内核；PKG_RELEASE=10 | 已加入 `metadata/source-lock.json`（pinned `fbbceb954a7db40968b8d6678843221c3d3f347d`），仅 25.12.7 / x86_64 |

说明：迁移采用 source-lock 引用上游仓库固定 commit 的方式，未改动上游 Makefile、版本号与许可证文件；构建、签名和索引全部走 `yun-openwrt-packages` 现有流水线与自有密钥。

## 3. 其余实际依赖（第二批，按使用优先级）

YunWrt x86_64 构建实际从 OpenWrt-Add 取 22 个包（15 个配方 + 7 个随 LuCI 配方生成的 zh-cn i18n 包）。除第一批 2 个内核包外，其余 20 个包如下：

| 优先级 | 包 | 配方路径 | 来源 | 许可证 | 版本/跟版方式 |
|---|---|---|---|---|---|
| P1 基础运行组件 | `system-addon` | `apps/system-addon` | https://github.com/QiuSimons/OpenWrt-Add (apps/system-addon) | GPLv3 | 固定 PKG_VERSION=1.0 / PKG_RELEASE=1 |
| P1 NAT/eBPF | `flowcone` | `apps/FlowCone/openwrt/flowcone` | https://github.com/QiuSimons/FlowCone (openwrt/flowcone) | GPL-3.0-or-later | PKG_VERSION=0.2.9 / PKG_RELEASE=1；源码默认跟 master，迁移时须锁 commit |
| P1 NAT/eBPF | `nat6` | `apps/FlowCone/openwrt/nat6` | https://github.com/QiuSimons/FlowCone (openwrt/nat6) | GPL-3.0-or-later | 固定 PKG_VERSION=1.0.0 / PKG_RELEASE=5 |
| P1 NAT/eBPF | `luci-app-flowcone`, `luci-i18n-flowcone-zh-cn` | `apps/FlowCone/openwrt/luci-app-flowcone` | https://github.com/QiuSimons/FlowCone (openwrt/luci-app-flowcone) | GPL-3.0-or-later | luci.mk findrev 派生（无显式 PKG_VERSION） |
| P1 流量统计 | `bandix` | `apps/openwrt-bandix/openwrt-bandix` | https://github.com/QiuSimons/OpenWrt-Add (apps/openwrt-bandix) ← https://github.com/timsaya/bandix | Apache-2.0 | 固定 PKG_VERSION=0.12.12 / PKG_RELEASE=1；下载上游 Release 预编译二进制（PKG_HASH=skip） |
| P1 流量统计 | `luci-app-bandix`, `luci-i18n-bandix-zh-cn` | `apps/luci-app-bandix/luci-app-bandix` | https://github.com/timsaya/luci-app-bandix | Apache-2.0 | 固定 PKG_VERSION=0.12.12 / PKG_RELEASE=5；i18n 随 PKG_PO_VERSION |
| P2 设备管理 | `vc100` | `apps/openwrt-vc100/vc100` | https://github.com/QiuSimons/openwrt-vc100 (vc100) | Proprietary | PKG_VERSION=$(VC100_VERSION) 来自 version.mk；镜像摘要锁定在 upstream.json |
| P2 设备管理 | `luci-app-vc100`, `luci-i18n-vc100-zh-cn` | `apps/openwrt-vc100/luci-app-vc100` | https://github.com/QiuSimons/openwrt-vc100 (luci-app-vc100) | MIT | 固定 PKG_VERSION=0.1.0 / PKG_RELEASE=8 |
| P2 网络工具 | `luci-app-arpbind`, `luci-i18n-arpbind-zh-cn` | `apps/luci-app-arpbind` | https://github.com/QiuSimons/OpenWrt-Add (apps/luci-app-arpbind) | 未在 Makefile 声明 | luci.mk findrev 派生（无显式 PKG_VERSION） |
| P2 系统工具 | `luci-app-ramfree`, `luci-i18n-ramfree-zh-cn` | `apps/luci-app-ramfree` | https://github.com/QiuSimons/OpenWrt-Add (apps/luci-app-ramfree) | 未在 Makefile 声明 | luci.mk findrev 派生（无显式 PKG_VERSION） |
| P3 主题外观 | `luci-app-aurora-config`, `luci-i18n-aurora-config-zh-cn` | `themes/luci-app-aurora-config` | https://github.com/eamonxg/luci-app-aurora-config | Apache-2.0 | 固定 PKG_VERSION=1.2.5 / PKG_RELEASE=20260920 |
| P3 主题外观 | `luci-theme-aurora` | `themes/luci-theme-aurora` | https://github.com/eamonxg/luci-theme-aurora | Apache-2.0 | 固定 PKG_VERSION=1.4.4 / PKG_RELEASE=20261209 |
| P3 主题外观 | `luci-theme-vantage`, `luci-i18n-vantage-theme-zh-cn` | `themes/luci-theme-vantage/luci-theme-vantage` | https://github.com/anothaDev/luci-theme-vantage | GPL-3.0-or-later OFL-1.1 | 固定 PKG_VERSION=1.4.0 / PKG_RELEASE=1 |

迁移注意：`flowcone` 的源码默认跟 `master`，迁移时需改为固定 commit 或随源树锁定；`luci-app-arpbind`/`luci-app-ramfree`/`luci-app-flowcone` 依赖 `luci.mk findrev` 派生版本，迁移时需固定派生版本或改为显式版本；`vc100` 为 Proprietary，保留 `upstream.json` 镜像摘要与许可证声明。

## 4. OpenWrt-Add 其余配方全量清单

下表覆盖 x86_64 索引中未被第一批/第二批选中的配方（含 i18n 子包），按仓库路径排序；迁移顺序默认排在 P4，等实际启用对应功能时再迁。

| 配方路径 | 提供的包（x86_64 索引） | 来源 | 许可证 | 版本/跟版方式 |
|---|---|---|---|---|
| `apps/MentoHUST-OpenWrt-ipk` | `mentohust` | OpenWrt-Add 仓库内 | 未在 Makefile 声明 | 固定 PKG_VERSION=0.3.1 / PKG_RELEASE=1 |
| `apps/OpenWrt-mihomo/luci-app-nikki` | `luci-app-nikki`, `luci-i18n-nikki-es`, `luci-i18n-nikki-ru` | OpenWrt-Add 仓库内 | 未在 Makefile 声明 | 固定 PKG_VERSION=1.27.0 / PKG_RELEASE= |
| `apps/OpenWrt-mihomo/mihomo-alpha` | `mihomo-alpha` | https://github.com/MetaCubeX/mihomo.git | GPL3.0+ | 固定 PKG_VERSION=2026.12.12 / PKG_RELEASE= |
| `apps/OpenWrt-mihomo/mihomo-meta` | `mihomo-meta` | https://github.com/MetaCubeX/mihomo.git | GPL3.0+ | 固定 PKG_VERSION=1.19.35 / PKG_RELEASE= |
| `apps/OpenWrt-mihomo/nikki` | `nikki` | OpenWrt-Add 仓库内 | GPL3.0+ | 固定 PKG_VERSION=2026.12.12 / PKG_RELEASE=1 |
| `apps/airconnect-openwrt/airconnect` | `airconnect` | https://github.com/philippe44/AirConnect.git | MIT | 固定 PKG_VERSION=1.12.4 / PKG_RELEASE=1 |
| `apps/airconnect-openwrt/luci-app-airconnect` | `luci-app-airconnect` | OpenWrt-Add 仓库内 | 未在 Makefile 声明 | 固定 PKG_VERSION=1.0.3 / PKG_RELEASE=1 |
| `apps/autorate/luci-app-sqm-autorate` | `luci-app-sqm-autorate`, `luci-i18n-sqm-autorate-ar`, `luci-i18n-sqm-autorate-bg`, `luci-i18n-sqm-autorate-bn`, `luci-i18n-sqm-autorate-ca`, `luci-i18n-sqm-autorate-cs`, `luci-i18n-sqm-autorate-da`, `luci-i18n-sqm-autorate-de`, `luci-i18n-sqm-autorate-el`, `luci-i18n-sqm-autorate-es`, `luci-i18n-sqm-autorate-fi`, `luci-i18n-sqm-autorate-fr`, `luci-i18n-sqm-autorate-he`, `luci-i18n-sqm-autorate-hi`, `luci-i18n-sqm-autorate-hu`, `luci-i18n-sqm-autorate-it`, `luci-i18n-sqm-autorate-ja`, `luci-i18n-sqm-autorate-ko`, `luci-i18n-sqm-autorate-mr`, `luci-i18n-sqm-autorate-ms`, `luci-i18n-sqm-autorate-no`, `luci-i18n-sqm-autorate-pl`, `luci-i18n-sqm-autorate-pt`, `luci-i18n-sqm-autorate-ro`, `luci-i18n-sqm-autorate-ru`, `luci-i18n-sqm-autorate-sk`, `luci-i18n-sqm-autorate-sv`, `luci-i18n-sqm-autorate-tr`, `luci-i18n-sqm-autorate-uk`, `luci-i18n-sqm-autorate-vi` | OpenWrt-Add 仓库内 | 未在 Makefile 声明 | 未声明 PKG_VERSION（迁移时锁定） |
| `apps/autorate/sqm-autorate` | `sqm-autorate` | OpenWrt-Add 仓库内 | 未在 Makefile 声明 | 固定 PKG_VERSION=0.1 / PKG_RELEASE=1 |
| `apps/autorate/tsping` | `tsping` | https://github.com/Lochnair/tsping | BSD-3-Clause | 固定 PKG_VERSION=0.2.3 / PKG_RELEASE=1 |
| `apps/homeproxy` | `luci-app-homeproxy` | https://github.com/immortalwrt/homeproxy | 未在 Makefile 声明 | 未声明 PKG_VERSION（迁移时锁定） |
| `apps/imm_pkg/3proxy` | `3proxy` | https://codeload.github.com/3proxy/3proxy/tar.gz/$(PKG_VERSION)? | 3proxy Apache-2.0 GPL-2.0-or-later LGPL-2.1-or-later | 固定 PKG_VERSION=0.9.5 / PKG_RELEASE=5 |
| `apps/imm_pkg/cpulimit` | `cpulimit` | https://codeload.github.com/denji/cpulimit/tar.gz/$(PKG_VERSION)? | 未在 Makefile 声明 | 固定 PKG_VERSION=0.3.2 / PKG_RELEASE=2 |
| `apps/imm_pkg/libcron` | `libcron` | https://github.com/PerMalmberg/libcron.git | MIT | 固定 PKG_VERSION=1.3.3 / PKG_RELEASE=1 |
| `apps/imm_pkg/quickjspp` | `libquickjs` | https://github.com/ftk/quickjspp.git | 未在 Makefile 声明 | 未声明 PKG_VERSION（迁移时锁定） |
| `apps/imm_pkg/sing-box` | `sing-box-tiny` | https://codeload.github.com/SagerNet/sing-box/tar.gz/v$(PKG_VERSION)? | GPL-3.0-or-later | 固定 PKG_VERSION=1.14.9 / PKG_RELEASE=1 |
| `apps/imm_pkg/subconverter` | `subconverter` | https://github.com/tindy2013/subconverter.git | GPL-3.0 | 动态版本（0.9.0~$(call version_abbrev,$(PKG_SOURCE_VERSION))） |
| `apps/imm_pkg/zerotier` | `luci-i18n-zerotier-ru`, `zerotier` | https://codeload.github.com/zerotier/ZeroTierOne/tar.gz/$(PKG_VERSION)? | MPL-2.0 | 固定 PKG_VERSION=1.16.2 / PKG_RELEASE=3 |
| `apps/lede_pkg/r8168` | `kmod-r8168` | https://github.com/openwrt/rtl8168/releases/download/$(PKG_VERSION) | GPLv2 | 固定 PKG_VERSION=8.056.02 / PKG_RELEASE=1 |
| `apps/localclash-luci/openwrt/luci-app-localclash` | `luci-app-localclash` | OpenWrt-Add 仓库内 | MIT | 固定 PKG_VERSION=0.117 / PKG_RELEASE=1 |
| `apps/luci-app-3cat` | `luci-app-3cat` | OpenWrt-Add 仓库内 | 未在 Makefile 声明 | 未声明 PKG_VERSION（迁移时锁定） |
| `apps/luci-app-ap-modem` | `luci-app-ap-modem` | OpenWrt-Add 仓库内 | 未在 Makefile 声明 | 固定 PKG_VERSION=1.0.5.20241208 / PKG_RELEASE=PKG_MAINTAINER:=jjm2473 <jjm2473@gmail.com> |
| `apps/luci-app-daeuniverse/dae` | `dae` | OpenWrt-Add 仓库内 | AGPL-3.0-only | 固定 PKG_VERSION=2026.12.18~dd083f8 / PKG_RELEASE=1 |
| `apps/luci-app-daeuniverse/honk` | `honk` | OpenWrt-Add 仓库内 | AGPL-3.0-only | 固定 PKG_VERSION=2026.12.18~91bf447 / PKG_RELEASE=1 |
| `apps/luci-app-daeuniverse/luci-app-daeuniverse` | `luci-app-daeuniverse` | OpenWrt-Add 仓库内 | 未在 Makefile 声明 | 固定 PKG_VERSION=2.0.1 / PKG_RELEASE=1 |
| `apps/luci-app-einat` | `luci-app-einat` | OpenWrt-Add 仓库内 | MIT | 未声明 PKG_VERSION（迁移时锁定） |
| `apps/luci-app-mosdns/geo2txt` | `geo2txt` | https://codeload.github.com/sbwml/geo2txt/tar.gz/$(PKG_VERSION)? | GPL-3.0 | 固定 PKG_VERSION=1.0.1 / PKG_RELEASE=1 |
| `apps/luci-app-mosdns/luci-app-mosdns` | `luci-app-mosdns` | OpenWrt-Add 仓库内 | 未在 Makefile 声明 | 固定 PKG_VERSION=1.7.15 / PKG_RELEASE=1 |
| `apps/luci-app-mosdns/mosdns` | `mosdns` | https://codeload.github.com/IrineSistiana/mosdns/tar.gz/v$(PKG_VERSION)? | GPL-3.0 | 固定 PKG_VERSION=5.3.4 / PKG_RELEASE=15 |
| `apps/luci-app-natmapt` | `luci-app-natmapt`, `luci-i18n-natmapt-cs`, `luci-i18n-natmapt-da`, `luci-i18n-natmapt-de`, `luci-i18n-natmapt-es`, `luci-i18n-natmapt-fr`, `luci-i18n-natmapt-it`, `luci-i18n-natmapt-lt`, `luci-i18n-natmapt-nl`, `luci-i18n-natmapt-pl`, `luci-i18n-natmapt-pt`, `luci-i18n-natmapt-ro`, `luci-i18n-natmapt-ru`, `luci-i18n-natmapt-sv`, `luci-i18n-natmapt-tr`, `luci-i18n-natmapt-vi` | https://github.com/muink/luci-app-natmapt | Apache-2.0 | 未声明 PKG_VERSION（迁移时锁定） |
| `apps/luci-app-partexp/luci-app-partexp` | `luci-app-partexp` | OpenWrt-Add 仓库内 | Apache-2.0 | 固定 PKG_VERSION=2.0.5 / PKG_RELEASE=20260318 |
| `apps/luci-app-taskplan/luci-app-taskplan` | `luci-app-taskplan` | OpenWrt-Add 仓库内 | GPL-2.0 | 固定 PKG_VERSION=3.0.0 / PKG_RELEASE=20260303 |
| `apps/luci-app-unblockneteasemusic` | `luci-app-unblockneteasemusic` | OpenWrt-Add 仓库内 | 未在 Makefile 声明 | 固定 PKG_VERSION=3.4 / PKG_RELEASE=1 |
| `apps/luci-app-uugamebooster` | `luci-app-uugamebooster` | OpenWrt-Add 仓库内 | Apache-2.0 | 未声明 PKG_VERSION（迁移时锁定） |
| `apps/luci-app-wechatpush` | `luci-app-wechatpush` | https://github.com/tty228/luci-app-wechatpush | 未在 Makefile 声明 | 固定 PKG_VERSION=3.6.13 / PKG_RELEASE=PKG_MAINTAINER:=tty228 <tty228@yeah.net> |
| `apps/luci-app-wrtbwmon/luci-app-wrtbwmon` | `luci-app-wrtbwmon` | OpenWrt-Add 仓库内 | Apache-2.0 | 固定 PKG_VERSION=2.0.13 / PKG_RELEASE= |
| `apps/luci-app-zerotier` | `luci-app-zerotier` | OpenWrt-Add 仓库内 | 未在 Makefile 声明 | 未声明 PKG_VERSION（迁移时锁定） |
| `apps/openwrt-einat-ebpf` | `einat-ebpf` | OpenWrt-Add 仓库内 | GPL-2.0-or-later GPL-2.0-only | 动态版本（$(PKG_UPSTREAM_VERSION)） |
| `apps/openwrt-natflow/natflow` | `kmod-natflow`, `natflow-boot` | https://codeload.github.com/ptpt52/natflow/tar.gz/$(PKG_REAL_VERSION)? | GPL-2.0 | 固定 PKG_VERSION=2026.12.14~8fde64a / PKG_RELEASE=1 |
| `apps/openwrt-natmapt` | `natmapt`, `natmapt-client-script-deluge`, `natmapt-client-script-transmission`, `natmapt-notify-script-pushbullet`, `natmapt-notify-script-pushover`, `natmapt-notify-script-telegram` | https://github.com/muink/openwrt-natmapt | MIT | 动态版本（$(PKG_UPSTREAM_VERSION)） |
| `apps/package_kernel_r8125` | `kmod-r8125` | https://github.com/sbwml/package_kernel_r8125 | GPLv2 | 固定 PKG_VERSION=9.018.00 / PKG_RELEASE=1 |
| `apps/tcp-bbrplus` | `kmod-tcp-bbrplus` | https://github.com/hrimfaxi/tcp_bbr_modules.git | Dual BSD/GPL | 固定 PKG_VERSION=1.0.0 / PKG_RELEASE=1 |
| `apps/trojan-plus` | `trojan-plus` | https://github.com/peter-tank/trojan-plus.git | GPL-3.0 | 固定 PKG_VERSION=10.0.3 / PKG_RELEASE=2 |
| `apps/uugamebooster` | `uugamebooster` | OpenWrt-Add 仓库内 | Proprietary | 未声明 PKG_VERSION（迁移时锁定） |
| `apps/v2ray-geodata` | `v2ray-geoip`, `v2ray-geosite` | OpenWrt-Add 仓库内 | 未在 Makefile 声明 | 动态版本（$(shell date "+%Y%m%d%H%M%S")） |
| `apps/wrtbwmon/wrtbwmon` | `wrtbwmon` | OpenWrt-Add 仓库内 | 未在 Makefile 声明 | 固定 PKG_VERSION=1.2.1 / PKG_RELEASE=3 |
| `legacy/openwrt_helloworld/mihomo-alpha` | `mihomo-alpha` | https://github.com/MetaCubeX/mihomo.git | GPL3.0+ | 固定 PKG_VERSION=2026.12.12 / PKG_RELEASE= |
| `legacy/openwrt_helloworld/mihomo-meta` | `mihomo-meta` | https://github.com/MetaCubeX/mihomo.git | GPL3.0+ | 固定 PKG_VERSION=1.19.35 / PKG_RELEASE= |
| `legacy/openwrt_helloworld/trojan-plus` | `trojan-plus` | https://github.com/peter-tank/trojan-plus.git | GPL-3.0 | 固定 PKG_VERSION=10.0.3 / PKG_RELEASE=2 |
| `legacy/openwrt_helloworld/vmlinux-btf` | `vmlinux-btf` | $(LINUX_SITE) | 未在 Makefile 声明 | 跟随 SDK 内核版本（LINUX_VERSION） |
| `themes/luci-app-argon-config` | `luci-app-argon-config`, `luci-i18n-argon-config-ar`, `luci-i18n-argon-config-de`, `luci-i18n-argon-config-es`, `luci-i18n-argon-config-fr`, `luci-i18n-argon-config-it`, `luci-i18n-argon-config-ja`, `luci-i18n-argon-config-ko`, `luci-i18n-argon-config-nl`, `luci-i18n-argon-config-pl`, `luci-i18n-argon-config-ru`, `luci-i18n-argon-config-tr`, `luci-i18n-argon-config-uk`, `luci-i18n-argon-config-vi` | https://github.com/jerrykuku/luci-app-argon-config | Apache-2.0 | 固定 PKG_VERSION=3.0.0 / PKG_RELEASE=20261016 |
| `themes/luci-app-graphite` | `luci-app-graphite` | https://github.com/Zakkaus/luci-app-graphite | Apache-2.0 | 未声明 PKG_VERSION（迁移时锁定） |
| `themes/luci-theme-argon` | `luci-theme-argon` | OpenWrt-Add 仓库内 | Apache-2.0 MIT | 固定 PKG_VERSION=3.2.2 / PKG_RELEASE=20261214 |
| `themes/luci-theme-argon/compat/luci-app-argon-config` | `luci-app-argon-config` | OpenWrt-Add 仓库内 | Apache-2.0 | 固定 PKG_VERSION=3.2.2 / PKG_RELEASE=20261214 |
| `themes/luci-theme-carbon` | `luci-i18n-carbon-de`, `luci-i18n-carbon-es`, `luci-i18n-carbon-fr`, `luci-i18n-carbon-it`, `luci-i18n-carbon-ja`, `luci-i18n-carbon-ko`, `luci-i18n-carbon-ru`, `luci-i18n-carbon-tr`, `luci-i18n-carbon-vi`, `luci-theme-carbon` | https://github.com/mrjoechen/luci-theme-carbon | Apache-2.0 | 固定 PKG_VERSION=1.2.4 / PKG_RELEASE=1 |
| `themes/luci-theme-edge` | `luci-theme-edge` | https://github.com/kiddin9/luci-theme-edge | Apache-2.0 | 未声明 PKG_VERSION（迁移时锁定） |
| `themes/luci-theme-graphite` | `luci-theme-graphite` | https://github.com/Zakkaus/luci-theme-graphite | Apache-2.0 | 未声明 PKG_VERSION（迁移时锁定） |
| `themes/luci-theme-vantage/luci-app-vantage` | `luci-app-vantage`, `luci-i18n-vantage-de`, `luci-i18n-vantage-fa`, `luci-i18n-vantage-ru` | OpenWrt-Add 仓库内 | GPL-3.0-or-later | 固定 PKG_VERSION=1.4.0 / PKG_RELEASE=1 |
| `themes/luci-theme-vantage/luci-app-vantage-aps` | `luci-app-vantage-aps`, `luci-i18n-vantage-aps-de`, `luci-i18n-vantage-aps-fa`, `luci-i18n-vantage-aps-ru` | OpenWrt-Add 仓库内 | GPL-3.0-or-later | 固定 PKG_VERSION=1.4.0 / PKG_RELEASE=1 |
| `themes/luci-theme-vantage/luci-app-vantage-tailscale` | `luci-app-vantage-tailscale`, `luci-i18n-vantage-tailscale-de`, `luci-i18n-vantage-tailscale-fa`, `luci-i18n-vantage-tailscale-ru` | OpenWrt-Add 仓库内 | GPL-3.0-or-later | 固定 PKG_VERSION=1.4.0 / PKG_RELEASE=1 |
| `themes/luci-theme-vantage/luci-app-vantage-traffic` | `luci-app-vantage-traffic`, `luci-i18n-vantage-traffic-de`, `luci-i18n-vantage-traffic-fa`, `luci-i18n-vantage-traffic-ru` | OpenWrt-Add 仓库内 | GPL-3.0-or-later | 固定 PKG_VERSION=1.4.0 / PKG_RELEASE=1 |
| `themes/luci-theme-vantage/luci-app-vantage-updater` | `luci-app-vantage-updater`, `luci-i18n-vantage-updater-de`, `luci-i18n-vantage-updater-fa`, `luci-i18n-vantage-updater-ru` | OpenWrt-Add 仓库内 | GPL-3.0-or-later | 固定 PKG_VERSION=1.4.0 / PKG_RELEASE=1 |

### 4.1 索引中存在但未匹配到独立配方的包

这些包由上级 Makefile 一次产出多个子包（如 3proxy、frpc/frps、部分 i18n），迁移时随所属配方整体处理：

| 包 | 版本 | origin |
|---|---|---|
| `3proxy-lib-pam` | 见索引 | 见所属配方 |
| `3proxy-lib-pcre` | 见索引 | 见所属配方 |
| `3proxy-lib-ssl` | 见索引 | 见所属配方 |
| `3proxy-lib-strings` | 见索引 | 见所属配方 |
| `3proxy-lib-traffic` | 见索引 | 见所属配方 |
| `3proxy-lib-transparent` | 见索引 | 见所属配方 |
| `3proxy-mod-ftppr` | 见索引 | 见所属配方 |
| `3proxy-mod-mycrypt` | 见索引 | 见所属配方 |
| `3proxy-mod-pop3p` | 见索引 | 见所属配方 |
| `3proxy-mod-proxy` | 见索引 | 见所属配方 |
| `3proxy-mod-smtpp` | 见索引 | 见所属配方 |
| `3proxy-mod-socks` | 见索引 | 见所属配方 |
| `3proxy-mod-tcppm` | 见索引 | 见所属配方 |
| `3proxy-mod-tlspr` | 见索引 | 见所属配方 |
| `3proxy-mod-udppm` | 见索引 | 见所属配方 |
| `frpc` | 见索引 | 见所属配方 |
| `frps` | 见索引 | 见所属配方 |
| `kmod-r8168-rss` | 见索引 | 见所属配方 |
| `luci-i18n-3cat-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-airconnect-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-ap-modem-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-argon-config-pt-br` | 见索引 | 见所属配方 |
| `luci-i18n-argon-config-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-argon-config-zh-tw` | 见索引 | 见所属配方 |
| `luci-i18n-arpbind-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-aurora-config-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-aurora-config-zh-tw` | 见索引 | 见所属配方 |
| `luci-i18n-bandix-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-bandix-zh-tw` | 见索引 | 见所属配方 |
| `luci-i18n-carbon-pt-br` | 见索引 | 见所属配方 |
| `luci-i18n-carbon-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-carbon-zh-tw` | 见索引 | 见所属配方 |
| `luci-i18n-daeuniverse-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-einat-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-einat-zh-tw` | 见索引 | 见所属配方 |
| `luci-i18n-flowcone-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-graphite-app-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-graphite-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-homeproxy-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-mosdns-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-natmapt-pt-br` | 见索引 | 见所属配方 |
| `luci-i18n-natmapt-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-natmapt-zh-tw` | 见索引 | 见所属配方 |
| `luci-i18n-nikki-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-nikki-zh-tw` | 见索引 | 见所属配方 |
| `luci-i18n-partexp-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-ramfree-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-sqm-autorate-pt-br` | 见索引 | 见所属配方 |
| `luci-i18n-sqm-autorate-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-sqm-autorate-zh-tw` | 见索引 | 见所属配方 |
| `luci-i18n-taskplan-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-uugamebooster-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-vantage-aps-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-vantage-tailscale-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-vantage-theme-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-vantage-traffic-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-vantage-updater-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-vantage-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-vc100-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-wechatpush-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-wrtbwmon-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-wrtbwmon-zh-tw` | 见索引 | 见所属配方 |
| `luci-i18n-zerotier-zh-cn` | 见索引 | 见所属配方 |
| `luci-i18n-zerotier-zh-tw` | 见索引 | 见所属配方 |
| `stuntman-client` | 见索引 | 见所属配方 |
| `stuntman-server` | 见索引 | 见所属配方 |
| `stuntman-testcode` | 见索引 | 见所属配方 |

## 5. 自维护成本与跟版策略

- 配方层：`metadata/mainstream-support.json` + `metadata/source-lock.json` 逐包登记；source-lock 记录不可变上游 commit，不复制/改写上游内容，保留 `PKG_VERSION`/`PKG_RELEASE`/`PKG_LICENSE`。OpenWrt-Add 类无逐包 Release 的上游默认 `track: head` 自动跟随；仅明确冻结的包使用 `track: pinned`。
- 构建层：25.12.7 的 ghcr SDK 镜像尚未发布，流水线在 `sdkSwap: true` 时复用 25.12.6 容器环境并解包官方 25.12.7 SDK tarball；kmod 由 SDK 的 `include/kernel.mk` 自动生成 `kernel=6.12.122~...` 依赖。
- 签名与索引：完全复用现有 `build-package` → `stage-candidate` → `build-indexes`（`apk mkndx --sign` 使用仓库 secret `APK_PRIVATE_KEY` 与 `keys/yun-feed.rsa.pub`），不改变签名密钥与索引流程。
- 架构范围：第一批仅声明 `x86_64` + `25.12.7`，避免铺开 7 架构矩阵；后续按需扩展 `architectures`/`releaseVersions`。
- 风险：上游 25.12.7 容器镜像未就绪需依赖 SDK tarball 交换；`flowcone`/LuCI 无显式版本的配方迁移时需先锁定版本；`bandix` 上游 `PKG_HASH=skip` 需在迁移时补校验或接受上游风险。

## 6. 第二批落地结果（13 配方 / 20 包）

第二批已全部登记进 `metadata/mainstream-support.json` 与 `metadata/source-lock.json`，统一 pinned 到 OpenWrt-Add commit `fbbceb954a7db40968b8d6678843221c3d3f347d`，仅声明 `25.12.7` / `x86_64`：

- 13 个配方：`system-addon`、`flowcone`、`nat6`、`luci-app-flowcone`、`bandix`、`luci-app-bandix`、`vc100`、`luci-app-vc100`、`luci-app-arpbind`、`luci-app-ramfree`、`luci-app-aurora-config`、`luci-theme-aurora`、`luci-theme-vantage`。
- 7 个 zh-cn i18n 侧包由所属 LuCI 配方同次编译产出，按 `languagePackage` 元数据校验 `.zh-cn.lmo` 后写入同一 feed：`luci-i18n-flowcone-zh-cn`、`luci-i18n-bandix-zh-cn`、`luci-i18n-vc100-zh-cn`、`luci-i18n-arpbind-zh-cn`、`luci-i18n-ramfree-zh-cn`、`luci-i18n-aurora-config-zh-cn`、`luci-i18n-vantage-theme-zh-cn`。
- 版本：`luci-app-flowcone`、`luci-app-arpbind`、`luci-app-ramfree` 上游无显式 `PKG_VERSION`，其 `luci.mk findrev` 派生值在锁定 commit 上计算后固定（`26.348.30763~1552e1e`、`26.300.26350~285881d`），构建时通过 `PKG_SRC_VERSION`/`PKG_PO_VERSION` 覆盖传入，不改上游 Makefile；其余包沿用上游显式版本。
- `flowcone` 源码不复制，随 OpenWrt-Add pinned commit 的 `apps/FlowCone` 源树构建（`FLOWCONE_SRC_DIR`），构建前安装 Rust stable + `x86_64-unknown-linux-musl` 目标。
- `vc100` 保留上游 `upstream.json` 镜像摘要校验（本地验证通过镜像拉取预置 SDK `dl` 缓存；CI 直连 Docker Hub）；`bandix` 保留上游 Release 预编译二进制。
- 工作流：`NO_DEPS=1` 避免编译运行时依赖（否则 `openssl-util`/`iproute2` 会拖入 `kernel/linux` 与 641 MB `linux-firmware`）；显式预置 `luci-base/host` 与 `csstidy/host`；`CONFIG_ALL=n` 关闭 SDK 默认全包选择；LuCI i18n 校验脚本 `scripts/verify_luci_i18n.py` 检查 APK 内 `*.zh-cn.lmo` 的 LMO 索引结构。

## 7. 上游自动跟踪（track 语义与无人值守链路）

### 7.1 `scripts/update_source_lock.py` 的 track 判定

`track` 的取值顺序：`source-lock.json` 条目的 `track` → `mainstream-support.json` 的 `track` → `_default_track()`（Rill 仓库或 `rillRuntime: manager-only` 为 `rill-release`，其余为 `release`）。每种分支的实际行为：

| `track` | 上游信号 | 锁定的 `ref` | 版本来源 | 自动/冻结 |
| --- | --- | --- | --- | --- |
| `release` | GitHub 最新非 draft、非 prerelease Release 的 `tag_name` | 该 tag peel 后的 commit | 该 commit 上 Makefile/`VERSION` | 自动 |
| `head` | 上游默认分支（`git ls-remote --symref <repo> HEAD` 动态解析，当前 OpenWrt-Add 为 `master`） | 默认分支上最后修改该包 `path`（或 `sourceRoot`，如 `flowcone` 用 `apps/FlowCone`）的 commit | 该 commit 上 Makefile；无 `PKG_VERSION` 的 LuCI 包按 `findrev` 规则派生 | 自动 |
| `rill-release` | Rill Runtime 最新稳定 `vX.Y.Z-rN` Release + 不可变 `qualification.json` | 资质清单声明的 `packageCommit` | 资质清单 `package.version` | 自动 |
| `pinned` | 不访问上游 | 保持原样 | 保持原样 | 冻结 |

- 每个锁条目都显式写入 `track` 与 `tracking`（`auto` 或 `frozen`），可直接区分自动跟踪与冻结；`rillRuntime` 同样标注。
- `head` 按“默认分支上最后修改该包路径的 commit”锁定，而不是把仓库 head 原样写入每个包：上游无关包的提交不会导致我们全部重编/重复发布；包路径一旦有新提交，`ref` 自动前移。
- 无显式 `PKG_VERSION` 的 LuCI 配方（`luci-app-flowcone`、`luci-app-arpbind`、`luci-app-ramfree`）按 `luci.mk` 的 `findrev` 格式 `YY.DDD.SSSSS~<7位sha>` 从该路径 commit 派生版本；i18n 侧包版本按元数据 `languagePackage.versionSource` 自动派生（`luci-findrev` / `luci-findrev-release` / `package-version-dot-release` / `package-version-release`），同时写入 `source-lock.json` 的 `languagePackageVersion` 并同步回 `mainstream-support.json`，无需人工改版本。
- `vmlinux-btf` 的 `PKG_VERSION:=$(LINUX_VERSION)` 由 `mainstream-support.json` 的 `releases[].kernelVersion` 提供 `LINUX_VERSION` 解析，不需要本地 SDK。
- OpenWrt-Add 没有逐包 Release（只有一个滚动 `latest-packages` Release 资产包，其 tag 指向旧 commit），因此不适合 `release` 轨道，统一使用 `head`。Rill canonical（`rill-runtime`、`rill-runtime-manager`）跟随 Rill 稳定 Release 的资质 commit，不用 branch head；其余 hello-yunshu/第三方包继续 `release`。

### 7.2 无人值守链路

1. `schedule`（每 6 小时）或 `repository_dispatch: upstream-release` 触发 `build.yml`。
2. `refresh-locks` 在 `main` 上运行 `update_source_lock.py --write`；有变化时跑单测并提交 `metadata/source-lock.json` + `metadata/mainstream-support.json`，输出 `changed=true`；无变化输出 `changed=false`。
3. `prepare`：自动触发仅在 `changed=true` 时继续构建、签名并发布；`changed=false` 直接跳过全部构建与 Pages 部署（不重复发布、不重复触发 YunWrt）。手动 `workflow_dispatch` / `yun-feed-publish` 不受此限制。
4. 构建成功才进入 `stage-candidate` → `build-indexes`（`apk mkndx --sign`，生产 `APK_PRIVATE_KEY`）→ `pages-artifact` → `deploy-pages`；`deploy-pages` 成功后才刷新 README 并 `repository_dispatch` 触发 YunWrt 构建。
5. 任一构建/索引/签名步骤失败时，`deploy-pages` 被跳过，GitHub Pages 保留上一次可用 feed；`failure-notice` 作业输出 `::error::` 并在 step summary 明确说明未部署、未触发 YunWrt。
