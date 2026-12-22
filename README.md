# ImmortalWrt for Cudy TR3600 v1 (BE3600 Wi-Fi 7)

面向 **Cudy TR3600 1.0（板型 R126，MediaTek MT7987B + MT7990 Wi-Fi 7）** 的自动化 ImmortalWrt 固件构建与安全同步仓库。

本仓库直接跟踪官方 **[ImmortalWrt `openwrt-25.12`](https://github.com/immortalwrt/immortalwrt/tree/openwrt-25.12)（Linux 6.12 LTS）**，采用「**官方源码 + 模块化补丁层 + 自动上游安全同步**」架构，无独立滞后 fork，持续吸收官方路由安全补丁（内核、OpenSSL、hostapd、firewall4、Dropbear、dnsmasq 等）。

## 核心特性

| 模块 | 实现方案 |
| --- | --- |
| **上游基座** | 官方 `ImmortalWrt openwrt-25.12`（Linux 6.12 LTS，`apk` 包管理）+ 每周 GitHub Actions 自动安全同步 PR |
| **硬件适配** | 融合 Cudy 官方 R126 DTS/补丁、`aliveranme/immortalwrt-tr3600` 与 `mone714/immortalwrt-cudy_tr3000-tr3600` 实机修复：双核 MT7987B、512MB DDR4、双 2.5GbE（含 RTL8221B EEE 断流修复 `openwrt#25996`）、MT7990 Wi-Fi 7、USB 3.0 |
| **双槽防变砖** | 完整支持原厂 U-Boot **A/B 双槽 UBI 升级**（合入官方 `999-ubi-add-configurable-rootdev.patch`、写入前标记目标槽无效、UBI LEB 容量预检、rootfs/kernel SHA-256 读回校验、共享 `rootfs_data` 归属校验与 failsafe 兜底） |
| **默认主题** | **[7Dollar](https://github.com/itsmaiGe/luci-theme-7dollar)**（`luci-theme-7dollar`，卡片式首页、`⌘K` 快速搜索、5 套配色与深浅色自适应） |
| **透明代理** | **[openwrt-honk](https://github.com/kenzok8/openwrt-honk)**（`honk` + `luci-app-honk` + Doona 面板 + 官方 `v2ray-geoip`/`v2ray-geosite`），内核完整开启 `DEBUG_INFO_BTF`、`CGROUP_BPF`、`FUNCTION_TRACER`、`DYNAMIC_FTRACE`（支持原生 UDP 接收追踪不降级） |
| **散热风扇** | PWM0 硬件修复 + 无级温控曲线 LuCI 管理页（`luci-app-tr3600-fan`，支持安静/均衡/强力/全速预设与 2–8 点自定义，90°C 强制全速，95°C 内核级兜底） |
| **默认安全加固** | LAN `192.168.10.1`、LuCI HTTPS 强制跳转、SSH/ttyd/Ksmbd 仅绑定 LAN、首次启动加密 Wi-Fi（WPA2/WPA3-SAE）、严格 `firewall4`、内核 `sysctl` 防欺骗/防重定向/限制非特权 BPF、关闭冲突 Flow Offloading（保障 Honk eBPF 稳定分流） |

## 默认集成的可选服务（均可在编译时单独开关）

| 参数名 | 默认 | 内容 |
| --- | :---: | --- |
| `mlo_steering` | **开** | Wi-Fi 7 MLO 管理页（`luci-app-tr3600-mlo`）+ MT7987B 双核 RPS/RFS 转发优化（`tr3600-packet-steering`） |
| `sqm` | **开** | SQM 智能流控防卡顿（`luci-app-sqm` + CAKE） |
| `wireguard` | **开** | WireGuard VPN（`luci-proto-wireguard` + `wireguard-tools` + `kmod-wireguard`） |
| `usb_suite` | **开** | USB 上网（中兴 F40/F50 Pro、手机共享、USB 网卡）与断网自动切换 + USB 存储（ext4/FAT/exFAT/NTFS3 + `block-mount`） |
| `ddns` | **开** | 动态域名 DDNS（Cloudflare、阿里云、腾讯云 DNSPod v3） |
| `admin_tools` | **开** | 网页终端 `ttyd`（仅 LAN）+ 文件管理器 + 磁盘管理（不含 `btrfs-progs`） |
| `ksmbd` | **开** | Ksmbd Linux 6.12 内核原生 SMB3 局域网文件共享（仅 LAN、禁用 SMBv1、默认关闭按需启用，体积极小且 2.5G 吞吐更快） |
| `wol_upnp` | **开** | 网络唤醒 WoL + UPnP（默认安全模式且关闭，按需开启） |
| `tailscale` | 关 | Tailscale 异地组网（体积 ~10.6 MiB；内核依赖 `kmod-tun` 已内置，**强烈推荐刷机后一行 `apk` 装入 140 MiB 的 `rootfs_data`**） |
| `samba4` | 关 | Samba4 局域网文件共享（体积 ~10.4 MiB，如无特殊需求推荐使用默认内置的 `ksmbd`） |

> **双槽容量自动守护 & 140 MiB Overlay 合理利用**：TR3600 原厂 UBI 双槽中，单槽只读固件安全上限为 `324 LEB`（~39.2 MiB），但共享数据分区 `rootfs_data` 高达 **140.1 MiB**。固件默认开启 1 MiB SquashFS 块压缩并使用轻量内核级 `ksmbd`，真机实测单槽占用 **`278 LEB`**（`kernel 48 LEB + rootfs 230 LEB`），双槽之外仍保留充足空闲空间；需要 Tailscale 时，在路由器 SSH 中直接执行：
> ```sh
> apk update && apk add tailscale luci-app-tailscale-community
> ```
> 即可安装到 `rootfs_data`（所有内核依赖 `kmod-tun` 已内置，无内核版本不匹配问题）。

## 首次登录后（默认凭据与网络）

- **后台地址**：`https://192.168.10.1`（自签名 HTTPS 证书，首次访问在浏览器确认继续即可；访问 `http://192.168.10.1` 会自动跳转 HTTPS）
- **后台初始登录**：用户名 `root`，初始无密码 — **请第一时间在「系统 → 管理权」设置强密码**
- **默认 Wi-Fi**：2.4 GHz 与 5 GHz 均为 `Cudy-TR3600`，加密方式 **WPA2-PSK/WPA3-SAE (`sae-mixed`)**，初始密码 **`CudyTR3600!`** — **请首次登录后立即修改 Wi-Fi 密码**
- **启用 Honk**：打开「应用 / 服务 → Honk」，运行一次「维护 → 系统检查」（确认内核 6.12+、内置 `/sys/kernel/btf/vmlinux`、`bpffs`、`nfqueue` 全绿），完成引导并添加订阅/节点后启动即可进入 Doona 面板。

## 使用 GitHub Actions 云编译

1. 将本仓库推送到你的 GitHub 账号，进入仓库 **Actions** 页面启用工作流。
2. 选择 **Build Cudy TR3600 v1 Firmware** → 点击 **Run workflow**：
   - 勾选/取消所需可选服务；
   - 可选勾选 `use_latest_upstream` 直接使用 ImmortalWrt `openwrt-25.12` 官方最新提交编译（默认使用 `sources.json` 锁定提交）；
   - 默认勾选 `release` 将校验通过的固件、RAM 恢复镜像、`vmlinux-btf`、`manifest` 与 `SHA256SUMS` 发布至 Releases。
3. **自动安全同步**：工作流 **Sync Upstream ImmortalWrt 25.12 & Security Fixes** 每周一自动（也可随时手动触发）检查官方 `immortalwrt/immortalwrt`、`packages`、`luci`、`routing`、`telephony`、`video`、`luci-theme-7dollar` 与 `openwrt-honk` 的新提交，自动验证所有 TR3600 补丁无冲突后创建同步 PR，并高亮安全/CVE 相关提交。

## 本地 Linux 编译（Ubuntu 24.04 x86_64）

需要大小写敏感文件系统与至少 35 GB 可用磁盘空间：

```bash
sudo bash scripts/install-build-deps.sh

# 1. 可选：调整功能开关（默认全部开启）
python3 scripts/select_features.py --list
# 示例：python3 scripts/select_features.py --disable samba4

# 2. 准备官方 ImmortalWrt 25.12 源码、打补丁并生成 .config
python3 scripts/prepare.py
# 如需直接跟进官方最新提交：python3 scripts/prepare.py --latest

# 3. 运行双槽 preinit/upgrade 回归测试
bash tests/run-all.sh immortalwrt

# 4. 下载源码并编译
make -C immortalwrt -j8 download
make -C immortalwrt -j"$(nproc)"

# 5. 校验 DTB、BTF、双槽容量与文件完整性并输出到 dist/
python3 scripts/verify.py
```

## 目录结构

```text
.github/workflows/
  build.yml                   GitHub Actions 云编译与 Release 发布
  sync-upstream.yml           定期/手动同步官方 ImmortalWrt 25.12 与安全补丁
  verify-repo.yml             PR/Push 补丁与回归测试自检
patches/
  0001-*.patch                TR3600 v1 板级 DTS、EEE 修复、PWM0 风扇、官方双槽 UBI 内核补丁
  0002-*.patch                双槽 A/B 安全 sysupgrade 与共享 rootfs_data 归属校验
  0003-*.patch                Wi-Fi 首启拉起、mt76 14 信道扫描告警、非阻塞温度读取修复
package/
  luci-app-tr3600-fan/        无级温控曲线与 LuCI 设置页（独立无额外主题依赖）
  luci-app-tr3600-mlo/        Wi-Fi 7 MLO 管理页
  luci-app-tr3600-usb/        USB 网卡/手机共享/随身 Wi-Fi 与断网自动切换
  tr3600-packet-steering/     MT7987B 双核 RPS/RFS 包转发调优
files/                        首次启动安全加固、加密 Wi-Fi 默认值、7Dollar 主题、sysctl
scripts/                      select_features / prepare / verify / sync_upstream / audit_source
tests/                        仓库单测 + 23 项 preinit 回归 + 18 项双槽升级回归测试
vendor/                       Cudy 官方 Develop_files_for_TR3600 文本参考与哈希记录
official-firmware/            （本地已 gitignore）Cudy 官方 2.5.19 出厂固件与中间固件
docs/                         刷机/救砖指南与安全服务配置手册
```

## 详细文档

- [刷机、升级与救砖指南](docs/flashing-and-recovery.md)（含原厂 2.5.19 首次刷入、从第三方单槽大分区 OpenWrt 直接迁移、真机验收基线与 macOS TFTP 救砖避坑）
- [安全加固与服务配置说明](docs/security-and-services.md)（含 Honk、7Dollar、风扇曲线、USB 切换与各服务安全建议）
- [Cudy 官方参考文件与校验表](vendor/README.md)

## 致谢与参考

- [ImmortalWrt](https://github.com/immortalwrt/immortalwrt) 与 [OpenWrt](https://github.com/openwrt/openwrt)（PR #24581、PR #25860、Issue #25996）
- [Cudy TR3600 1.0 官方下载中心](https://www.cudy.com/zh-cn/pages/download-center/tr3600-1-0)
- [aliveranme/immortalwrt-tr3600](https://github.com/aliveranme/immortalwrt-tr3600)（双槽 A/B 升级机制、共享 overlay 保护、MLO 与包转发优化）
- [mone714/immortalwrt-cudy_tr3000-tr3600](https://github.com/mone714/immortalwrt-cudy_tr3000-tr3600)（RTL8221B EEE 修复、Wi-Fi/mt76 修复、无级温控曲线、USB 断网切换）
- [itsmaiGe/luci-theme-7dollar](https://github.com/itsmaiGe/luci-theme-7dollar)（7Dollar LuCI 主题）
- [kenzok8/openwrt-honk](https://github.com/kenzok8/openwrt-honk)（Honk eBPF 透明代理与 Doona Web 面板）
