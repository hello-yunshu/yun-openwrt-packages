# HANDOFF — YunWrt 25.12.7 feed 构建与发布触发

## 分支与合并记录

- PR: #12 `feat/absorb-openwrt-add-kernel-packages`
- main merge commit: `45e8ed5edf2cdac40d812753ad379cd03fd9ee5f`
- merge 后修复 commit: `d86a4d2`（`fix(feed): scope Rill runtime verification to supported releases`）
- PR 分支 CI 修复 commit:
  - `363befb` 增加 `yun-feed-publish` repository_dispatch 与统一输入解析
  - `04e9b0e` SDK swap 时忽略已退役的 Debian 11 `bullseye-security` 源
  - `3405e45` 清空挂载点 `/builder` 内容而不是删除挂载点
  - `1b861d0` 恢复生产 APK 签名公钥 `keys/yun-feed.rsa.pub`
- 未推送 tag，未创建 Release。

## 触发方式

- `event_type`: `yun-feed-publish`（`repository_dispatch` 只认默认分支 `main` 上的 workflow 文件）
- 同时保留原有 `upstream-release` 类型与 `workflow_dispatch` 的 `scope` / `publish` / `packages` 输入
- `client_payload` 字段：
  - `scope`: `available-only`（默认）或 `all-required`
  - `publish`: 布尔值，默认 `false`；仅显式为 `true` 才发布
  - `packages`: 逗号分隔包过滤，默认空（全部可用包）
- 与 `workflow_dispatch` 共用同一套 `refresh-locks` / `prepare` / `build-package` / `stage-candidate` / `build-indexes` / `pages-artifact` / `deploy-pages` 作业，没有复制构建逻辑
- `publish=true` 仍经过生产 `APK_PRIVATE_KEY` 签名与资格门禁，不跳过任何校验
- run 名称与 `prepare` 日志都会记录触发来源（`event_name`、`action`、`sender`、`ref`），并输出解析后的 `scope` / `publish` / `packages`
- 云端 agent 只需 `contents: write`（`POST /repos/{owner}/{repo}/dispatches`），不需要 `actions: write`

### 云端 agent 触发正式发布（publish=true）

```bash
printf '%s' '{"event_type":"yun-feed-publish","client_payload":{"scope":"available-only","publish":true,"packages":""}}' | gh api -X POST repos/hello-yunshu/yun-openwrt-packages/dispatches --input -
```

## 本机验证（publish=false）

实际验证成功的完整命令（使用本机 `gh` 凭据，仅需 `contents: write`）：

```bash
printf '%s' '{"event_type":"yun-feed-publish","client_payload":{"scope":"available-only","publish":false,"packages":"kmod-tcp-bbr3,vmlinux-btf"}}' | gh api -X POST repos/hello-yunshu/yun-openwrt-packages/dispatches --input -
```

- run: https://github.com/hello-yunshu/yun-openwrt-packages/actions/runs/50633708040
- 结果: `success`（head `d86a4d2`，event `repository_dispatch`）
- 观测到的 run 名称: `Build unified OpenWrt feed candidate (repository_dispatch by hello-yunshu)`
- `prepare` 日志: `trigger: event_name=repository_dispatch event_action=yun-feed-publish sender=hello-yunshu ref=refs/heads/main`，`resolved: scope=available-only publish=false packages=kmod-tcp-bbr3,vmlinux-btf`
- 通过的 job: `Track latest upstream releases`、`prepare`、`kmod-tcp-bbr3 / 25.12.7 / x86_64`、`vmlinux-btf / 25.12.7 / x86_64`、`Stage complete candidate for selected scope`；`publish=false` 时 `deploy-pages` 等发布作业被跳过，不更新 Pages

补充说明：全量 payload（`packages:""`）也已用同一命令成功触发 run
https://github.com/hello-yunshu/yun-openwrt-packages/actions/runs/50629114214 ，确认
`trigger` / `resolved` 日志正确且 12 个 Rill Runtime 导入 job 全部成功；因本次 PR 修改了
`build.yml` 导致全部历史构建缓存 key 失效，全矩阵约 100 个构建单元重建时间过长，在确认触发与
日志符合预期后取消该全量 run，改用上述定向 payload run 完成成功验证。正式发布时全量构建会走同样路径。

## 发布后需验证的 Pages 路径与期望版本

Pages 根地址: `https://hello-yunshu.github.io/yun-openwrt-packages/`

- 25.12.7 / x86_64 索引: `https://hello-yunshu.github.io/yun-openwrt-packages/25.12.7/x86_64/packages.adb`
- 根路径镜像索引: `https://hello-yunshu.github.io/yun-openwrt-packages/x86_64/packages.adb`
- `kmod-tcp-bbr3` APK: `https://hello-yunshu.github.io/yun-openwrt-packages/25.12.7/x86_64/kmod-tcp-bbr3-6.12.122.1.0.0-r4.apk`
- `vmlinux-btf` APK: `https://hello-yunshu.github.io/yun-openwrt-packages/25.12.7/x86_64/vmlinux-btf-6.12.122-r10.apk`
- 汇总与证据: `https://hello-yunshu.github.io/yun-openwrt-packages/candidate.json`、`support-matrix.json`、`source-lock.json`、`25.12.7/x86_64/SHA256SUMS`

期望版本：

- `kmod-tcp-bbr3`: `6.12.122.1.0.0-r4`
- `vmlinux-btf`: `6.12.122-r10`

发布成功后确认 `25.12.7/x86_64/packages.adb` 与 `SHA256SUMS` 同时包含以上两个 APK 且版本一致；随后可合并 YunWrt PR #1。
