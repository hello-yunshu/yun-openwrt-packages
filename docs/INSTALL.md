# Yun 软件源安装说明

1. 查看[在线构建状态](https://hello-yunshu.github.io/yun-openwrt-packages/candidate.json)和设备版本、架构对应的索引，确认目标包已发布。保留 OpenWrt 官方源以安装依赖。
2. 检查对应包的验证记录。自动发布门槛 `build-verified` 覆盖构建与签名身份。`build-install-qualified` 还验证依赖解析、干净安装和升级。`device-runtime-qualified` 进一步验证设备或目标环境中的运行行为。详见[验证进度](QUALIFICATION-PROGRESS.md)。
3. 用 `/etc/openwrt_release` 中的 `DISTRIB_ARCH` 替换下文的 `<package-arch>`，例如 `x86_64`、`aarch64_cortex-a53` 或 `mipsel_24kc`。新安装一律使用版本化路径。

## OpenWrt 24.10.8 (IPK / opkg)

opkg 按 usign 公钥 ID 在 `/etc/opkg/keys` 中查找受信任的公钥。请以该 ID 作为公钥文件名。

```sh
set -eu
KEY_ID=e58db45ab792599d
mkdir -p /etc/opkg/keys
wget -O "/etc/opkg/keys/$KEY_ID" \
  "https://raw.githubusercontent.com/hello-yunshu/yun-openwrt-packages/main/keys/yun-openwrt-feed-usign.pub"
printf '%s  %s\n' '0aba6fd7125bc4f66226104e88e7decd288246864c7e47a3751ac8d1030fe714' \
  "/etc/opkg/keys/$KEY_ID" | sha256sum -c -
usign -F -p "/etc/opkg/keys/$KEY_ID"
test "$(usign -F -p "/etc/opkg/keys/$KEY_ID")" = "$KEY_ID"

grep -qE '^[[:space:]]*option[[:space:]]+check_signature[[:space:]]*$' /etc/opkg.conf || \
  echo 'option check_signature' >> /etc/opkg.conf
echo 'src/gz yun-openwrt https://hello-yunshu.github.io/yun-openwrt-packages/24.10.8/<package-arch>/' \
  >> /etc/opkg/customfeeds.conf
opkg update
```

使用 `opkg install luci-app-cloudflare-ip` 安装 Cloudflare IP，使用 `opkg install luci-app-performance-manager-all` 安装 Performance Manager。升级软件包可使用 `opkg upgrade <包名>`。

## OpenWrt 25.12.6 (APK / apk-tools)

```sh
set -eu
mkdir -p /etc/apk/keys /etc/apk/repositories.d
wget -O /etc/apk/keys/yun-feed.rsa.pub \
  https://raw.githubusercontent.com/hello-yunshu/yun-openwrt-packages/main/keys/yun-feed.rsa.pub
printf '%s  %s\n' '78ca0069e07903f303ff04f598bedd8749e152487735e3b53662864c28591df2' \
  /etc/apk/keys/yun-feed.rsa.pub | sha256sum -c -
echo 'https://hello-yunshu.github.io/yun-openwrt-packages/25.12.6/<package-arch>/packages.adb' \
  > /etc/apk/repositories.d/yun-openwrt.list
apk update
```

使用 `apk add luci-app-cloudflare-ip` 安装 Cloudflare IP，使用 `apk add luci-app-performance-manager-all` 安装 Performance Manager。升级软件包可使用 `apk upgrade <包名>`。

## 在 LuCI 中管理 Rill Runtime

Performance Manager 的统一包依赖软件源中的共享 Stable 包 `rill-runtime`。Cloudflare IP 在 Native 模式下可独立运行，需要 Rill 辅助排序时再安装 Runtime。

安装前若检测到既有 Runtime，请先检查其软件包归属和数据，再处理依赖或冲突。LuCI 的 Runtime 面板支持查看共享 Runtime、刷新已配置的可信源，以及在满足兼容条件时安装或升级。更新需符合设备上各消费者的兼容声明。面板依赖系统已导入的公钥和软件源配置。

从旧源迁移时，请先确认依赖 `rill-runtime-preview` 的插件已兼容 Stable，再通过包管理器迁移到 `rill-runtime`。迁移完成后移除旧 Rill 软件源条目，旧公钥保留到该源的软件包均已移除。多个源同时提供同名 Runtime 时，面板会拒绝执行包操作。
