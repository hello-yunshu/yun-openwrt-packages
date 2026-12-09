# aarch64_generic/ — 根目录兼容索引

这个目录不再是手工维护的 feed 副本。`build.yml` 的 `pages-artifact` 作业在每次发布时，会把最新 apk 发行版中
`aarch64_generic` 架构的索引与包镜像到 GitHub Pages 的根路径：

```
https://hello-yunshu.github.io/yun-openwrt-packages/aarch64_generic/packages.adb
```

镜像的 `packages.adb` 与版本化目录里是同一个已签名文件，所以根路径永远跟着发布走，不会落后于版本化目录。
新安装仍建议使用 `25.12.6/aarch64_generic/`，可用状态见 [支持矩阵](../docs/SUPPORT.md)。

这些包都是 `PKGARCH:=all`（包元数据 `arch: noarch`），但 `aarch64_generic` 的 `.apk` 由该架构构建任务单独
产出并签名，与 `x86_64/` 下的文件字节不同，不要混用。

## 为什么仓库里没有包文件

二进制由流水线产出并直接部署到 Pages；仓库只保留构建脚本、签名公钥与元数据。手工把 `*.apk` 提交到本目录
会让它与已发布的索引脱节，因此这里不再存放副本。
