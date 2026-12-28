# mosdns 与 luci-app-mosdns：为什么必须验内容才敢发布

## 问题

`mosdns-5.3.4-r15` 这个名字对应**两种互不兼容的构建**：

| | 上游（ImmortalWrt 默认 feed） | 本文采用的构建 |
| --- | --- | --- |
| 二进制大小 | 约 20.0 MB | 约 16.3 MB |
| `stats_api` | 无 | 有 |
| `adblock_set` | 无 | 有 |
| `ip_set` | 无 | 有 |
| `log.size` / `log.backups` | 报 `invalid keys` | 接受 |
| cache prefetch / dump | 无 | 有 |

`luci-app-mosdns` 是按第二种写的。装在第一种上，它不会报错，而是**静默降级**：

- `init.d` 生成的 `/var/etc/mosdns.json` 里含 `log.size` 和 `stats_api`，mosdns 加载即 FATAL，服务起不来；
- 即使绕过生成器改用手写配置，"统计""日志""规则"三个页面也拿不到任何数据——它们依赖 `stats_api` 暴露的 `/plugins/stats_collector/api/v1/*`。

包名、版本号、甚至文件大小都很接近，靠元数据**无法区分**。这正是它能在固件里潜伏很久的原因。

## 采用的来源

```json
"repository": "https://github.com/sbwml/luci-app-mosdns.git",
"path": "mosdns",              // 以及 "luci-app-mosdns"
"ref": "dbdd91ab8ac8b079b6a3ca1a48d99e970d17111b"
```

该 ref 是 tag `v5.3.4-r15` 指向的 commit，**不是 v5 分支 head**——`refresh-locks`
跟的是 tag，因此锁定值与发布出去的 apk 一一对应，不会随分支漂移。分支 head 通常
领先于 tag（含未发布的改动），锁它会让构建产物与已发布的二进制对不上。

该仓库在 `mosdns/patches/` 下有 30 个补丁（`100-`、`203-` 至 `221-`），关键几项：

| 补丁 | 作用 |
| --- | --- |
| 207 / 208 / 210 | `adblock_set` 数据库插件、hosts 格式支持、域名匹配 |
| 209 | `log.size` / `log.backups` 日志轮转 |
| 211 | 查询日志 |
| 213 / 214 | cache 主动预取 |
| 216 / 217 / 218 | `stats_api` 统计插件 |

`mosdns/Makefile` 本身不写补丁列表——OpenWrt 构建系统会自动应用 `patches/` 下全部 `*.patch`，所以只要从这个仓库编，补丁一定在。

## 发布范围

两个包都声明 `"releaseSeries": ["25.12"]`，只发布 APK 版本，且只在 `x86_64`、`aarch64_generic` 两个架构上。原因：

- `luci-app-mosdns` 的 `init.d` 与 `mosdns.uc` 按 25.12 的 apk / procd 行为维护；
- sbwml 的 `mosdns/Makefile` 要求 Go 1.25 以上，24.10 的工具链不保证满足；
- 只声明实际维护的两套架构，避免"声明了却从未验证"的假支持。

`build_matrix.py` 现在会尊重 `releaseSeries`（此前只有 `assemble_feed.py` 尊重它，两个脚本口径不一致会导致为不发布的版本白编一遍，并在工具链不足时让整条流水线失败）。

## 与 OpenWrt-Add 的版本号冲突

`qiusimons.github.io/OpenWrt-Add` 也发布 `mosdns-5.3.4-r15`，但那是**无补丁**构建（索引里 `installed-size: 20028808`），与本 feed 的补丁版同版本号、不同内容。apk 只比较版本字符串，同版本判「已满足」，既不替换也不提示——装到哪一份取决于 `/etc/apk/repositories` 的顺序。

本 feed 现有 8 个包里，与 OpenWrt-Add 撞名且撞版本的只有两个：

| 包 | 本 feed | OpenWrt-Add | 内容 |
|---|---|---|---|
| `mosdns` | 5.3.4-r15 | 5.3.4-r15 | 不同（本 feed 带 30 个补丁） |
| `luci-app-mosdns` | 1.7.15-r1 | 1.7.15-r1 | 不同（本 feed 带 UI 补丁） |

其余 6 个（nginx-manager、cloudflare-ip、upnp-nat-relay、openclash、performance-manager-all、rill-runtime-manager）在 OpenWrt-Add 里根本不存在，无需处理。

解决方式是在 `metadata/mainstream-support.json` 里声明 `"localRevision": "1"`，并在构建时现算本地版本。两种模式按上游源码类型区分：

| 包 | 模式 | 上游 | 本 feed | 上游下次发版后 |
|---|---|---|---|---|
| `luci-app-mosdns` | `version`（默认） | 1.7.15-r1 | 1.7.15.3-r1 | 1.7.16 → 自动变成 1.7.16.3 |
| `mosdns` | `release` | 5.3.4-r15 | 5.3.4.1-r15 | 5.3.5-r16 → 自动变成 5.3.5.1-r16 |

两种模式都把 Yun 修订号加到最终包版本的数字段；`release` 模式额外保留上游 `PKG_RELEASE`。`mosdns` 不能直接改全局 `PKG_VERSION`，因为它同时用于 `PKG_SOURCE_URL` 的 `v$(PKG_VERSION)` 和 `PKG_BUILD_DIR`。构建时保留 `PKG_VERSION=5.3.4` 与 `PKG_RELEASE=15`，只在 `Package/mosdns` 内覆盖最终 `VERSION:=5.3.4.1-r15`，因此源码下载、解压目录和 Go 构建路径都不受影响。

旧规则曾把上游 release 乘 100 再加本地序号，得到不美观的 `5.3.4-r1501`。该版本已经发布，所以不能简单改回较小的版本号。实测 apk 版本比较为 `5.3.4-r1501 < 5.3.4.1-r15`，设备可以正常升级；以后上游升到 `5.3.5-r1` 或 `5.3.4-r16`，也都能继续升级。`packageRelease` 与 `packageVersion` 一起锁在 `metadata/source-lock.json`，由同一个不可变 commit 解析并校验。

只存修订号、不写死完整版本，是为了让 `refresh-locks` 每 6 小时自动更新 `source-lock` 后，构建矩阵能直接算出新版本，不需要人工改 `metadata`。`validate_mainstream_support.py` 要求它是 1 起的正整数串，`localRevisionMode` 只能是 `version` 或 `release`；旧的 `localRelease` 与 `localVersion` 已废弃并在校验时报错。

**不能用 `-yun` 这类字母后缀**：实测 `apk version -t` 对 `1.7.15-yun1`、`1.7.15_r15yun`、`1.7.15-r15.yun1`、`1.7.15+yun1-r1`、`1:1.7.15-r1` 都不返回比较结果（无效版本）。apk 只接受数字/点与 `-rN`，本地标记只能写成数字位。

## LuCI 远端 DNS 预设与备用 DNS

从 `luci-app-mosdns-1.7.15.1` 起，`scripts/patch_luci_mosdns_ui.py` 会在编译前给 `Remote DNS server` 增加 `doh.pub` 与 `alidns` 两个 DoH 预设，并把默认值改为 `https://doh.pub/dns-query`。init 脚本里的缺省 `remote_dns` 也同步改为 `https://doh.pub/dns-query`，保证新装后即使没进过 LuCI 也不会生成不可达的 `tls://8.8.8.8` 上游。该字段仍是 DynamicList，可以手输其他 DoH。

从 `luci-app-mosdns-1.7.15.2` 起，补丁脚本在同一分区、紧挨 `Remote DNS server` 增加 `Remote DNS backup server`（UCI `remote_dns_backup`，同样是 DynamicList，没有默认值）。init 脚本在 `remote_dns_backup` 非空时生成独立的 `forward_remote_backup` 转发插件与 `forward_remote_backup_upstream` 序列，并把 `fallback.secondary` 指向该序列；列表为空时不生成任何新插件，`fallback.secondary` 仍是 `forward_remote_upstream`，fallback 相关生成结果与打补丁前一致。备份列表随其他选项保存在 `/etc/config/mosdns`（conffile），升级不会丢失。

从 `1.7.15.3-r1` 起，补丁同时把该词条写入 `po/templates/mosdns.pot` 与 `po/zh_Hans/mosdns.po`，简体中文为「远程 DNS 备用服务器」。仅修改 `.po` 不会自动更新上游 feed 的 `luci-i18n-mosdns-zh-cn`，所以本 feed 的 `luci-app-mosdns` 构建单元还会收集并发布同一次构建生成的中文语言包。其 `PKG_PO_VERSION` 由锁定源码提交的时间与短 SHA 确定性生成，并追加 `-r3`，避免 SDK 缺少 `.git` 时生成低于上游的 `0.*` 版本，也避免浅克隆取不到更早的 po 提交。构建后 `scripts/verify_mosdns_i18n.py` 会实际解包 APK 并检查 `.lmo` 同时包含英文 msgid 与 UTF-8 中文译文；语言包文件名、SHA-256 与该验证结果绑定到主包构建证据，缓存恢复和 feed 装配都会复核。

## 门禁

`scripts/verify_mosdns_binary.py` 在发布前解包并**实际运行**候选构建：

1. `stats_api`、`adblock_set`、`ip_set` 与 7 个基础插件必须能注册；
2. 带 `size`/`backups` 的 log 段必须被接受；
3. 起一个真实实例，确认命中 `adblock_set` 规则的查询返回 NXDOMAIN，且该查询被 `stats_api` 计入。

第 3 项的上游指向一个关闭的端口，所以整项检查**不依赖外网**：被拦截的域名不会外发，未拦截的也只会立刻失败，不会真的解析出去。

无法在本机执行的目标架构（跨架构构建）自动降级为静态断言：二进制里必须出现 `stats_api`、`adblock_set`、`ip_set`、`lazy_cache_ttl`、`prefetch` 这些标记。静态检查弱于实跑，但足以拦下"装错了构建"这一种失败——而这正是它要拦的那种。

门禁在 `build.yml` 的 `build-package` 作业内、签名验证之后、上传产物之前执行；失败即中断，坏包不会进入候选 feed。

## 升级

两条路径都是自动的，不需要人工改 `metadata/source-lock.json`：

- **上游发新 Release**：`refresh-locks` 每 6 小时取最新的非 draft/prerelease tag，`git ls-remote` peel 到 commit 后写入 `ref`，`packageVersion` 与 release 模式所需的 `packageRelease` 都取自该 commit 的 Makefile。本地修订由 `localRevision` 在构建时现算（5.3.4.1-r15 → 上游升到 5.3.5-r16 后自动变 5.3.5.1-r16），所以上游进位后设备能正常升级。
- **同一 tag 重建 Release**：若 commit 与 `PKG_RELEASE` 都不变，包版本也不变，apk 仍判「已满足」，需要设备端 `apk add --force-reinstall mosdns` 才换得掉。重建内容时必须递增本地 `localRevision` 或由上游递增 `PKG_RELEASE`，不能只依赖 commit 变化。

若上游引入新的必需插件，`verify_mosdns_binary.py` 的 `REQUIRED_PLUGINS` 要一起更新，否则新能力不会被保护。

## 已知限制

- **其他语言的 i18n 包不在本 feed**：本 feed 只随 `luci-app-mosdns` 发布简中语言包 `luci-i18n-mosdns-zh-cn`；其他语言仍由上游 feed 提供。上游若停止维护这些语言，对应界面会退回英文。
- **`geo2txt` 由本 feed 发布（25.12.6 的 x86_64 / aarch64_generic / aarch64_cortex-a53）**：它是 `luci-app-mosdns` 的硬依赖，源码取自 OpenWrt-Add 的 `apps/luci-app-mosdns/geo2txt`；OpenWrt 官方 feed 并不提供该包，OpenWrt-Add 也只发布 x86_64，所以 ARM 架构必须由本 feed 补齐，否则 `luci-app-mosdns` 无法解析依赖。
- **`v2ray-geoip`、`v2ray-geosite` 仍由 OpenWrt 官方 feed 提供**（25.12 的 base/packages feed 各架构均有）。
- **跨架构只做静态检查**：`aarch64_generic` 的构建没有在真实设备上跑过门禁的第 3 项。
