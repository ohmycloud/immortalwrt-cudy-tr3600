# 安全加固与内置服务配置指南

## 一、默认安全加固基线

本固件在首启阶段通过 `/etc/board.d/99-tr3600-defaults`、`/etc/sysctl.d/99-tr3600-security.conf` 与 `/etc/uci-defaults/99-tr3600-hardening` 应用以下加固策略（仅在首次初始化时写入一次，不覆盖管理员后续修改）：

1. **管理面最小暴露原则**
   - **LuCI**：启用 `luci-ssl-openssl`（HTTPS）并自动将 HTTP 重定向至 HTTPS；开启 `rfc1918_filter` 防 DNS Rebinding，禁止目录浏览（保留 `no_symlinks=0` 以兼容 `cgi-io` 符号链接，保障软件包管理、备份导出与文件管理器上传/下载正常）。
   - **SSH (`dropbear`)**：仅绑定 `lan` 接口，关闭 `GatewayPorts`。建议首次登录后在「系统 → 管理权 → SSH 密钥」添加公钥，随后关闭密码登录。
   - **网页终端 (`ttyd`)**：仅监听 `@lan`，切勿映射到公网。
   - **Honk API / Doona**：默认仅监听 `127.0.0.1:9527`（由 LuCI 反代/鉴权访问）或可信 LAN，Clash API 默认关闭且密钥独立存放在权限 `0600` 的 `/etc/honk/secrets.dae`。
2. **无线首启安全**
   - 默认不广播开放热点；首启即启用 `sae-mixed`（WPA2-PSK/WPA3-SAE 混合兼容模式），默认 SSID `Cudy-TR3600`，初始密码 `CudyTR3600!`。请首次登录后立即更换。
3. **防火墙与内核加固**
   - `firewall4` 默认启用 `synflood_protect=1`、`drop_invalid=1`，WAN 入站与转发均为 `REJECT`。
   - 为避免绕过 Honk 的 eBPF tc 钩子，默认关闭 `flow_offloading` 与 `flow_offloading_hw`。
   - 内核 `sysctl` 禁用 ICMP 重定向与源路由、启用 `tcp_syncookies`、启用宽松反向路径过滤 `rp_filter=2`（兼容多 WAN 切换 / WireGuard / Tailscale / Honk）、限制 `kptr_restrict`、`dmesg_restrict` 与非特权 BPF（`unprivileged_bpf_disabled=1`），开启 `bpf_jit_harden=1`。
4. **持续同步官方安全更新**
   - `sources.json` 仅锁定官方 `ImmortalWrt openwrt-25.12` 主干与官方 feeds（外加 `luci-theme-7dollar` 与 `openwrt-honk`）。
   - `sync-upstream.yml` 每周自动拉取上游提交并标记含 `CVE`、`openssl`、`hostapd`、`firewall`、`kernel`、`dropbear`、`dnsmasq`、`mt76` 等关键词的安全变更，确认补丁无冲突后自动创建 PR。
   - 构建镜像时已禁用无公开源的自定义 feed，路由器内可直接执行 `apk update` 检查官方安全包状态（注：内核模块 `kmod-*` 须随固件重新编译更新）。

---

## 二、核心服务使用建议

### 1. 7Dollar 默认主题

- 首次登录即默认启用 7Dollar，提供总览卡片、`⌘K` / `Ctrl+K` 全局搜索及按场景分组菜单（设备 / Wi-Fi / 上网 / 安全 / 应用 / 系统）。
- 可在 **系统 → 外观与首页** 切换 5 套配色（陶土/青瓷/雾蓝/暮紫/石墨）、深浅模式及按需开启「应用卡片」。

### 2. Honk 透明代理与 Doona 面板

- 进入 **服务 / 应用 → Honk**：
  1. 先到 **维护 → 系统检查**，确认以下四项全绿：内核 `6.12+`、内置内核 BTF `/sys/kernel/btf/vmlinux`、`bpffs` 已挂载、`nft_queue` 可用。
  2. 完成初次引导并在 **配置** 页填入订阅或节点后点击启动。
  3. 服务就绪后即可点击 **打开 Doona** 进行节点测速、分组与路由/DNS 管理。
- **避免冲突**：请勿同时在路由器上启用 OpenClash、AdGuardHome 或 https-dns-proxy 抢占 DNS / 流量。

### 3. 风扇无级温控（`luci-app-tr3600-fan`）

- 位置：**系统 → 风扇控制**。
- 内置安静、均衡（默认）、强力、全速四种预设，支持 2–8 个温控点拖动调节。
- 无论怎么调整曲线，CPU 达到 **90°C** 时守护进程强制全速；若用户态服务异常退出，内核热区在 **95°C** 自动接管兜底保护。

### 4. Wi-Fi 7 MLO 与 2.5G 转发优化

- **网络 → Wi-Fi 7 / MLO**（`luci-app-tr3600-mlo`）可查看和配置多链路聚合（MLO），建议开启 WPA3-SAE。
- `tr3600-packet-steering` 已在默认配置中开启 `packet_steering=1`，自动在双核 Cortex-A53 上分配软中断与接收流。
- **25.12 多 AP 漫游（802.11r/k/v）提示**：25.12 搭载的 `hostapd` 2.12-devel 已移除废弃参数 `bss_transition` / `ieee80211v` / `wnm_sleep_mode`（BSS Transition 默认常开）。手动配置漫游时只需设置 `ieee80211r` / `ft_psk_generate_local` / `mobility_domain` / `ieee80211k`，切勿在 `/etc/config/wireless` 中写入 `option ieee80211v '1'`，否则会导致 AP 启动失败。

### 5. USB 上网与断网自动切换（`luci-app-tr3600-usb`）

- 位置：**系统 → USB 管理** / **状态 → USB 状态**。
- 支持中兴 F40 / F50 Pro 等 5G 随身 Wi-Fi、Android/iPhone USB 共享以及 RTL8152 USB 网卡，插入后自动作为备用 WAN，有线 WAN 断网时约 20 秒内自动切换，恢复后自动回切。

### 6. 推荐可选服务的安全启用方式

| 服务 | 默认状态 | 推荐配置要点 |
| --- | --- | --- |
| **SQM QoS** | 已安装，待配置 | 在「网络 → SQM QoS」选择 WAN 接口（`eth0`），队列规则选 `cake` + `piece_of_cake.qos`，将上下行带宽设为实测值的 90–95% |
| **WireGuard** | 已安装，按需建接口 | 在「网络 → 接口 → 添加新接口」选择 WireGuard，使用独立密钥对并合理配置防火墙区域 |
| **Tailscale** | 未内置（`kmod-tun` 已就绪） | 利用 140 MiB 的 `rootfs_data` 安装：`apk update && apk add tailscale luci-app-tailscale-community`，随后执行 `service tailscale enable && service tailscale start && tailscale up` |
| **DDNS** | 已安装，待配置 | 优先使用最小权限 API Token（如 Cloudflare Zone DNS Edit），避免使用全局 API Key |
| **Ksmbd (SMB3)** | 已安装，默认关闭 | Linux 6.12 内核原生 SMB3 服务，已加固为仅限 `lan`、禁用 SMBv1 与 Guest IPC；插盘挂载后在 LuCI 添加共享与密码再启用 |
| **WoL / UPnP** | WoL 可随时用；UPnP 默认关闭 | UPnP 已强制开启 `secure_mode=1`（仅允许客户端为自身 IP 映射端口），仅在确有游戏主机/P2P 需求时启用 |
