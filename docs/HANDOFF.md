# 交接说明：OpenWrt-Add 第二批吸纳

## 分支与提交

- 本批分支：`feat/absorb-openwrt-add-second-batch`（基于 `origin/main`）。
  - 代码/工作流提交（含全部 13 配方、`NO_DEPS=1` 与 i18n 校验改动）：`4a40676b9ef4db00c8270269f76b6e768c3fcd4e`。
  - 本 HANDOFF 文档随后以独立 commit 提交，分支最新 head 以 `git rev-parse HEAD` / PR 页面为准。
- 第一批 PR：`hello-yunshu/yun-openwrt-packages#12`（已合并，merge commit `45e8ed5edf2cdac40d812753ad379cd03fd9ee5f`，包含 25.12.7 内核包 `kmod-tcp-bbr3`、`vmlinux-btf` 与第一批流水线）。
- 本批 PR：由本地有权限 agent 基于 `feat/absorb-openwrt-add-second-batch` 创建/合并；分支内容为 13 配方 / 20 包的第二批吸纳与 `NO_DEPS=1` 构建修复。
- YunWrt PR：`hello-yunshu/YunWrt#1`（分支 `fix/25.12.7-self-maintained-feed`，head `622e71daa800afc50be68ba91a765b97d95f6754`，OPEN，尚未合并）。

## 触发方式（workflow_dispatch）

在 `hello-yunshu/yun-openwrt-packages` 仓库触发 `Build unified OpenWrt feed candidate`（`.github/workflows/build.yml`）：

- 选择分支：合并前用 `feat/absorb-openwrt-add-second-batch`，合并后用 `main`。
- 输入项：
  - `scope`: `available-only`（默认；全部 source-lock 已锁定包）。
  - `publish`: `true`（才会走生产 `APK_PRIVATE_KEY` 签名并部署 Pages、刷新 README、触发 YunWrt）。
  - `packages`: 留空（完整发布）。填逗号分隔包名只做定向验证，候选为 partial-candidate，`deploy-pages` 会被跳过，不会发布。
- `publish=true` 时 `build-package` 会用仓库 secret `APK_PRIVATE_KEY` 生成签名密钥并校验其公钥等于 `keys/yun-feed.rsa.pub`；`build-indexes` 用同一私钥执行 `apk mkndx --sign`。不要用本地临时密钥替代生产签名。
- 本次本地验证使用临时 EC 测试密钥（不提交），仅用于验证流程，不属于发布。

## 发布后验证

1. 检查 Pages 路径：
   - `https://hello-yunshu.github.io/yun-openwrt-packages/25.12.7/x86_64/packages.adb`
   - `https://hello-yunshu.github.io/yun-openwrt-packages/source-lock.json`
   - `https://hello-yunshu.github.io/yun-openwrt-packages/support-matrix.json`
   - `https://hello-yunshu.github.io/yun-openwrt-packages/candidate.json`
2. `candidate.json` 应为 `status: publishable-candidate` 且 `publishable: true`。
3. 用生产公钥 `keys/yun-feed.rsa.pub` 校验 `packages.adb` 签名，并确认 25.12.7/x86_64 索引包含以下 22 个包及版本：
   - `kmod-tcp-bbr3-6.12.122.1.0.0-r4`
   - `vmlinux-btf-6.12.122-r10`
   - `system-addon-1.0-r1`
   - `flowcone-0.2.9-r1`
   - `nat6-1.0.0-r5`
   - `luci-app-flowcone-26.348.30763~1552e1e`
   - `luci-i18n-flowcone-zh-cn-26.348.30763~1552e1e`
   - `bandix-0.12.12-r1`
   - `luci-app-bandix-0.12.12-r5`
   - `luci-i18n-bandix-zh-cn-26.300.26350~285881d-r5`
   - `vc100-2026.12.16.134554-r1`
   - `luci-app-vc100-0.1.0-r8`
   - `luci-i18n-vc100-zh-cn-0.1.0.8`
   - `luci-app-arpbind-26.300.26350~285881d`
   - `luci-i18n-arpbind-zh-cn-26.300.26350~285881d`
   - `luci-app-ramfree-26.300.26350~285881d`
   - `luci-i18n-ramfree-zh-cn-26.300.26350~285881d`
   - `luci-app-aurora-config-1.2.5-r20260920`
   - `luci-i18n-aurora-config-zh-cn-26.300.26350~285881d`
   - `luci-theme-aurora-1.4.4-r20261209`
   - `luci-theme-vantage-1.4.0-r1`
   - `luci-i18n-vantage-theme-zh-cn-1.4.0-r1`
4. 确认 `update-readme` 与 `trigger-yunwrt` job 成功（若未配置 `YUNWRT_DISPATCH_TOKEN`，trigger 只告警不触发，需要手动触发 YunWrt）。

## 合并顺序

1. `yun-openwrt-packages#12`（第一批）已合并，无需重复操作。
2. 合并本批 `feat/absorb-openwrt-add-second-batch` 到 `main`（或先在该分支触发验证后再合并；正式发布应基于合并后的 `main`）。
3. 在 `main` 上运行 `workflow_dispatch`：`scope=available-only`、`publish=true`、`packages=`（留空），等待 `deploy-pages` 成功，按上节验证 Pages 25.12.7/x86_64 feed 与 22 个包版本。
4. feed 上线后，再合并 `hello-yunshu/YunWrt#1`（`fix/25.12.7-self-maintained-feed`）。
5. 合并/重跑 YunWrt 构建，确认日志中 22 个包均显示 `Installing <包名>` 且来自自有 feed；校验 `YunWrt-25.12.7.sha256sum`。

## 需要 `actions:write` 的操作清单（按顺序）

1. 推送并创建/确认第二批 PR（分支 `feat/absorb-openwrt-add-second-batch`），评审后合并到 `main`。
2. 在 `main` 触发 `workflow_dispatch`：`scope=available-only`、`publish=true`、`packages=`（空）；确认使用生产 `APK_PRIVATE_KEY` 并完成 Pages 部署。
3. 验证 Pages：`25.12.7/x86_64/packages.adb`、`candidate.json`（publishable）、22 个包版本与签名。
4. 合并 `hello-yunshu/YunWrt#1`。
5. 触发/重跑 YunWrt 构建并验证自有 feed 安装与 `YunWrt-25.12.7.sha256sum`。

约束：不发布 Release、不打 tag。

## 本地验证结果（临时测试密钥，非发布）

- 15 个配方 / 22 个包全部用 25.12.7 SDK 编译并签名成功，无失败包；临时 EC 测试密钥仅用于本地，不提交。
- 本地 feed：`/tmp/local-feed/25.12.7/x86_64/packages.adb`（sha256 `426a64219becd735f6660e6094efcf7357488a3ee425fb09c6afc30a6353d701`），含 22 个包；另有 25.12.6 自有 feed 的本地镜像用于验证构建。
- 完整 YunWrt 构建：`BUILD_RC=0`，`openwrt_version=25.12.7`、`kernel_version=6.12.122~4ccadfe0a10b67abfe7925d582844108-r1`；build-log `feed_index_sha256` 与本地 `packages.adb` 一致。
- 构建日志确认 19 个包由自有 feed 安装（`Installing <包名> (<版本>)`），与本地 feed 访问日志的 19 次 APK 下载一致：`kmod-tcp-bbr3`、`vmlinux-btf`、`system-addon`、`flowcone`、`nat6`、`luci-app-flowcone`、`bandix`、`luci-app-bandix`、`luci-app-arpbind`、`luci-app-ramfree`、`luci-app-aurora-config`、`luci-theme-aurora`、`luci-theme-vantage`，以及 6 个 `luci-i18n-*-zh-cn` 侧包。
- 差异说明：`vc100`、`luci-app-vc100`、`luci-i18n-vc100-zh-cn` 已产出并在 25.12.7/x86_64 feed 中，但当前 YunWrt profile 的 `PACKAGES` 列表未引用它们（`upstream/yaof` 与 `overlay/` 中无 `vc100` 引用），因此构建 manifest 为 19 个 OpenWrt-Add 包；feed 侧 22 个包齐全。
- 产物与校验（已复制到 YunWrt 工作区 `build/artifact/`，build-log 在 `build-log/20261220T140723Z-cc48e9c.json`）：
  - `9af02e33b7c6b26630923717e31d2f2e9a3ce3e61b127f52f8530faddefca6b7  YunWrt-x86-64-25.12.7-2026-12-20-ext4-combined-efi.img.gz`
  - `d7ee37cc9909670f3947a8d2feb40ddb973788ac3b5cbeb7c553307d1d0cd3c0  YunWrt-x86-64-25.12.7-2026-12-20-squashfs-combined-efi.img.gz`
  - `002266909d070e95b312f14af9555f17521c18e19c41a503542335e187e49ac6  YunWrt-x86-64-25.12.7-2026-12-20-ext4-combined-efi.vhdx.gz`
  - `sha256sum -c YunWrt-25.12.7.sha256sum` 三项全部 OK。
- 本地环境备注：沙箱无法直连 Docker Hub，`vc100` 通过镜像拉取后按 `upstream.json` 的 sha256/大小校验预置 SDK `dl` 缓存（CI 直连 Docker Hub）；沙箱对官方/Pages 大文件下载偶发截断，已用本地镜像与重试规避，不属于包构建失败。
