# Cudy TR3600 v1 刷机、双槽升级与救砖指南

> **务必确认硬件版本**：本指南仅适用于机身标签注明 **TR3600 1.0**（内部板号 `R126`）的设备。刷机全程保持供电稳定（建议使用原装或足功率 USB-C PD 电源，避免电脑 USB 口弱供电）。

---

## 一、官方固件文件准备

本仓库已在本地 gitignore 目录 `official-firmware/` 预先下载并校验了 Cudy 官方文件（详见 `official-firmware/SHA256SUMS` 与 [vendor/README.md](../vendor/README.md)）：

- **过渡中间固件**：`official-firmware/intermediate/cudy_tr3600-v1-sysupgrade_260715.bin`  
  SHA-256: `ba259ec55c3bd8fcd4b34660e629ad9542c815ed2bb4ec57bef8ff977771df90`
- **官方 2.5.19 出厂固件（仅用于 TFTP 救砖/回刷原厂）**：`official-firmware/stock-2.5.19/TR3600-R126-2.5.19-20260708-144409-sysupgrade.bin`  
  SHA-256: `11393f28ae5c580c234ca31d664f75d76a03c9bbdfa3a73eaec561ff6646e311`

> **⚠️ 重要警告**：原厂 2.5.19 固件前 **2 MiB（`2,099,364` 字节）** 是 Cudy 专有 OEM 签名头 + FIP（U-Boot），且元数据仅声明板型 `["R126"]`，**绝对不能**在 OpenWrt / ImmortalWrt 的 Web「刷写固件」中直接上传（更不要勾选强制刷入）。回刷原厂必须走下方第六节的 TFTP `recovery.bin` 流程。

---

## 二、从 Cudy 原厂系统首次刷入 ImmortalWrt

### 第 1 步：刷前准备

1. 如果路由器此前组建过 Cudy Mesh，**请先解除 Mesh 并将路由器恢复出厂设置**（原厂固件在 Mesh 状态下可能拦截中间固件并提示“无效文件”）。
2. 用网线将电脑连接到 TR3600 的 **LAN 口**。
3. 核对 `cudy_tr3600-v1-sysupgrade_260715.bin` 与本仓库 Release 产物 `immortalwrt-mediatek-filogic-cudy_tr3600-v1-squashfs-sysupgrade.bin` 的 SHA-256 校验和。

### 第 2 步：在原厂 Web 刷入官方中间固件

1. 登录 Cudy 原厂管理界面（通常为 `http://cudy.net` 或 `http://192.168.10.1`）。
2. 进入 **高级设置 / 常规设置 → 固件升级 → 本地升级**。
3. 上传官方中间固件 **`cudy_tr3600-v1-sysupgrade_260715.bin`** 并确认升级。
4. 等待约 2–3 分钟路由器自动重启，进入过渡 OpenWrt 系统（IP 通常为 `192.168.1.1`）。

### 第 3 步：在中间固件中检查分区与双槽状态（推荐）

通过 SSH 登录过渡系统（`ssh root@192.168.1.1`）确认硬件与双槽正常：

```sh
cat /tmp/sysinfo/board_name          # 应输出 cudy,tr3600-v1
cat /proc/mtd                        # 应包含 BL2 / backup / Factory / bdinfo / FIP / ubi
ubinfo -a                            # 应包含 u-boot-env / kernel / kernel2 / rootfs / rootfs2 / rootfs_data
fw_printenv dual_boot.current_slot dual_boot.slot_0_invalid dual_boot.slot_1_invalid
```

### 第 4 步：刷入本仓库 ImmortalWrt 固件

1. 在过渡系统 LuCI 页面进入 **系统 → 备份与升级 → 刷写新的固件**（或通过 SSH 上传到 `/tmp/`）。
2. 选择本仓库编译生成的 **`immortalwrt-mediatek-filogic-cudy_tr3600-v1-squashfs-sysupgrade.bin`**。
3. **取消勾选「保留当前配置」**（首次跨固件切换严禁保留旧配置，命令行等价于 `sysupgrade -n /tmp/...sysupgrade.bin`）。
4. 确认刷写并等待路由器重启（约 1–2 分钟）。

> 如升级页面提示镜像与设备不匹配，**切勿勾选强制刷入**，请立即核对文件名与 SHA-256。

---

## 三、从其他第三方 OpenWrt 固件迁移（真机实测路径）

如果路由器当前运行的是其他社区 OpenWrt 固件（例如基于 OpenWrt `main` + 单槽标准 `nand.sh` 的大体积固件，如 `opszhou/cudy-tr3600-openwrt`），**不必先费时 TFTP 回刷原厂再刷过渡固件**，按以下 3 步检查后可直接原地切换并恢复完整的 A/B 双槽结构：

### 第 1 步：SSH 检查当前双槽与 UBI 布局（必做）

登录当前 OpenWrt 路由器执行只读排查：

```sh
cat /proc/cmdline
fw_printenv dual_boot.current_slot dual_boot.slot_0_invalid dual_boot.slot_1_invalid rootfs_data_max
ubinfo -a | grep -E 'Volumes count|available|Name:|Size:'
```

重点核对以下 3 项：
1. **`dual_boot.current_slot=0`** 且 `/proc/cmdline` 中 `boot_param.boot_image_slot=0`：说明当前运行在槽 0（单槽 `nand.sh` 默认写槽 0，可以直接原地替换）。
   - 若 `dual_boot.current_slot=1`，则单槽 `nand.sh` 写槽 0 后仍会重启进槽 1，建议先切回原厂或确认目标槽一致。
2. **`rootfs_data_max=146911232`**（即原厂 `1157 LEBs / 140.1 MiB`）：确保 OpenWrt 标准 `nand.sh` 升级时会按原厂上限重建 `rootfs_data`，而不会用 `-m` 吃光全部空闲 LEB。
   - 若 `fw_printenv` 中没有该变量，刷机前先补上：`fw_setenv rootfs_data_max 146911232`。
3. **单槽大体积固件占满空间的典型现象**：如果旧固件 `rootfs` 过大（实测例如 `380 LEBs / 46.0 MiB`），会导致 UBI 剩余空间不足（例如仅剩 `200 LEBs / 24.2 MiB`）。此时**连 Cudy 官方 TFTP `recovery.bin` 也会因槽 1 放不下 `~29.6 MiB` 的原厂 `rootfs2` 而写入失败并重启回旧系统**——最快的解法正是先执行下面第 2 步，用本仓库精简固件把槽 0 瘦身到 `278 LEBs`（腾出约 `40.5 MiB` 空闲空间）。

### 第 2 步：在当前 OpenWrt 中直接刷入本仓库固件

1. 在当前 OpenWrt 的 LuCI「系统 → 备份与升级 → 刷写固件…」上传本仓库 **`immortalwrt-mediatek-filogic-cudy_tr3600-v1-squashfs-sysupgrade.bin`**。
2. **务必取消勾选「保留配置」**（命令行等价 `sysupgrade -n -v /tmp/immortalwrt-...-sysupgrade.bin`）。
3. 重启完成后，电脑有线口切回 **自动获取 IP（DHCP）**，访问 **`https://192.168.10.1`**（默认进入 **7Dollar 主题**；无线 SSID `Cudy-TR3600`，初始密码 `CudyTR3600!`）。

### 第 3 步：检查并补齐槽 1 的 `rootfs2` 卷（恢复完整 A/B 双槽）

SSH 登录新系统（`ssh root@192.168.10.1`），检查 UBI 卷是否齐全：

```sh
ubinfo -a | grep -E 'Volumes count|available|Name:|Size:'
```

如果此前尝试 TFTP 失败或旧固件导致缺少 `rootfs2` 卷，执行以下两行重建占位卷并标记槽 1 暂不可启动（防止 U-Boot 误切空槽）：

```sh
ubimkvol /dev/ubi0 -N rootfs2 -s 256KiB
fw_setenv dual_boot.slot_1_invalid 1
```

> **说明**：如果 `ubinfo -a` 中多出一个 `2 LEBs`（`248 KiB`）的 `provisioning` 卷，这是 OpenWrt 标准预留卷，不影响 U-Boot 与本仓库 `cudy-tr3600.sh` 双槽升级。  
> 补齐 `rootfs2` 后，此时 UBI 空闲余量约 **`335 LEBs`（`40.5 MiB`）**。如需把槽 1 也填成同一版本作为热备份，直接在 LuCI 勾选「保留配置」再刷一次本仓库同版固件即可自动写入槽 1 并切槽启动。

---

## 四、刷后真机验收清单

刷入完成重启后，通过 SSH 登录 `root@192.168.10.1` 运行以下只读验收命令（全部兼容 BusyBox `ash`，已于 `tr3600-v25.12.2` 真机实测通过）：

```sh
echo "=== SYSTEM ==="
cat /tmp/sysinfo/model /tmp/sysinfo/board_name
uname -r
grep -c '^processor' /proc/cpuinfo
free -h

echo "=== DUAL-SLOT & UBI ==="
cat /sys/module/boot_param/parameters/dual_boot /sys/module/boot_param/parameters/boot_image_slot
fw_printenv dual_boot.current_slot dual_boot.slot_0_invalid dual_boot.slot_1_invalid
ubinfo -a | grep -E 'Volumes count|available|Name:|Size:'

echo "=== FAN & SENSORS ==="
dmesg | grep -iE 'fan|pwm|thermal' | tail -n 15
head -n 1 /sys/class/hwmon/hwmon*/name

echo "=== MAC LAYOUT (LAN=+0, WAN=+1, 2.4G=+0, 5G=+0x10) & WIFI 7 ==="
ip -o link | grep -E 'eth0|eth1|phy0'
iw dev | grep -E 'Interface|addr|ssid|channel'
ethtool eth0 | grep -E 'Speed|Duplex|Link detected'

echo "=== HONK BTF & BPF ==="
ls -lh /sys/kernel/btf/vmlinux
grep ' /sys/fs/bpf ' /proc/mounts
```

### 真机验收参考基准（`tr3600-v25.12.2` 实测）

- **系统与硬件**：`Cudy TR3600 v1`（`cudy,tr3600-v1`），Linux **`6.12.121`**，2 核，可用内存 `~491 MiB`（512 MiB DDR4）。
- **双槽与容量**：`dual_boot=Y`，槽 0 占用 `kernel 48 LEBs + rootfs 230 LEBs = 278 LEBs`（低于 `324 LEBs` 安全上限），`rootfs_data` 为原厂 `1157 LEBs`（`140.1 MiB`），空闲 `~335 LEBs`（`40.5 MiB`）。
- **风扇与传感器**：5 个 `hwmon` 均正常拉起（`cpu_thermal`、`mdio_bus:01`、`pwmfan`、`mt7996_phy0.0`、`mt7996_phy0.1`），`dmesg` 无 `-EINVAL` 冲突报错。
- **MAC 地址布局**：LAN (`eth1`) = `base+0`、WAN (`eth0`) = `base+1`、2.4G (`phy0.0-ap0`) = `base+0`、5G (`phy0.1-ap0`) = **`base+0x10`**（与原厂固件完全一致）。
- **Honk 环境**：`/sys/kernel/btf/vmlinux` 约 **`3.8M`**，`bpffs` 已挂载于 `/sys/fs/bpf`；LuCI 中「Honk → 维护 → 系统检查」四项全绿。

---

## 五、后续日常升级（A/B 双槽机制）

本仓库固件内置 `cudy-tr3600.sh` 双槽安全升级逻辑与 `79_cudy_tr3600_overlay` / `81_cudy_tr3600_owner` 共享 overlay 归属保护：

1. 日常升级**总是写入当前未运行的非活动槽**（当前槽 0 → 写 `kernel2`/`rootfs2`；当前槽 1 → 写 `kernel`/`rootfs`）。
2. 写入前会校验 `boot_param` 与 `u-boot-env` 一致性及实时 UBI 可用 LEB 容量，并先把目标槽标为 `invalid=1`。
3. 写入 `rootfs` 和 `kernel` 后会逐字节回读并做 **SHA-256 校验**，全部通过才原子切换 `dual_boot.current_slot`。
4. 从本仓库同系列固件升级时可勾选「保留配置」；跨分支或跨大版本切换建议先导出 `/etc/honk/` 等关键配置再取消保留配置刷入。

---

## 六、回刷 Cudy 原厂 2.5.19 与 TFTP 救砖实战指南（含 macOS 避坑）

### 1. OpenWrt Failsafe 恢复模式（仅配置改错导致无法登录）

- 路由器上电后，待状态灯开始快速闪烁时按住 Reset 键进入 Failsafe；
- 电脑手动设静态 IP `192.168.10.2/24` 接 LAN 口（`eth1`），`ssh root@192.168.10.1` 执行 `firstboot && reboot`。

### 2. Cudy 官方 U-Boot TFTP 回刷原厂 / 救砖

以下参数已直接从 TR3600 官方 2.5.19 内嵌 U-Boot 二进制与设备树中核实，并经真机实测验证：

| 项目 | 精确参数 |
| --- | --- |
| **固件文件名** | 将原厂 2.5.19 复制并重命名为严格小写的 **`recovery.bin`**（U-Boot 固定执行 `tftpboot recovery.bin`） |
| **电脑（TFTP 服务端）IP** | 静态 IPv4 **`192.168.1.88`**，子网掩码 **`255.255.255.0`**（路由器 U-Boot 自身 IP 为 `192.168.1.112`） |
| **TFTP 端口** | **UDP `69`**（非其他自定义端口，如 `6969`） |
| **触发按键与时长** | 断电 → 按住 **Reset** 不放 → 通电 → 白灯每 0.5 秒闪烁，**持续按满至少 5 秒（`5000 ms`）** 后松开 |
| **网口顺序** | TR3600 U-Boot 设备树启用了两个网口（`ethernet@15110100` WAN 排第 1，`ethernet@15110200` LAN 排第 2），通常插 **LAN 口**即可；若长时间无请求可换插 **WAN 口**重试 |

> **正常现象说明**：松开 Reset 进入 U-Boot TFTP 等待阶段后，因为 Linux 内核尚未启动（`pwm-fan` 未接管），**风扇会持续全速转动**，这并非变砖；直接拔电重插（不按 Reset）仍会正常启动原系统。

### 3. macOS 实操步骤与踩坑清单（必看）

在 macOS 上执行 TFTP 恢复时，最容易浪费时间的 4 个坑如下：

1. **坑 1：UDP 69 端口被系统自带 `launchd` (`com.apple.tftpd`) 占用，或普通权限绑不上 69 端口**
   - 先检查是谁占着 69 端口：
     ```sh
     sudo lsof -nP -iUDP:69
     ```
   - **最快方案（直接借用系统 `tftpd`，根目录 `/private/tftpboot`）**：
     ```sh
     sudo cp official-firmware/stock-2.5.19/TR3600-R126-2.5.19-20260708-144409-sysupgrade.bin /private/tftpboot/recovery.bin
     sudo chmod 644 /private/tftpboot/recovery.bin
     # 如果 launchd 尚未托管 69 端口，先启动它：
     sudo launchctl load -F /System/Library/LaunchDaemons/tftp.plist
     # 本机自测确认能完整下载约 35 MiB（注意 macOS BSD tftp 不支持 Linux 的 -c 参数）：
     printf 'binary\nget recovery.bin /tmp/test_recovery.bin\nquit\n' | tftp 127.0.0.1 && ls -lh /tmp/test_recovery.bin && rm /tmp/test_recovery.bin
     ```
   - **若要改用第三方 TFTP 软件**：必须先卸载系统 `tftpd` 释放 69 端口，再用 **`sudo`** 运行软件并监听 **`0.0.0.0:69`**（macOS 非 root 无法绑定 `<1024` 端口）：
     ```sh
     sudo launchctl unload -F /System/Library/LaunchDaemons/tftp.plist
     ```
   - **刷完务必清理并关闭系统 `tftpd`**，避免 69 端口常驻暴露：
     ```sh
     sudo launchctl unload -F /System/Library/LaunchDaemons/tftp.plist
     sudo rm -f /private/tftpboot/recovery.bin
     ```

2. **坑 2：代理 TUN 虚拟网卡、防火墙与静态 IP 没切回 DHCP**
   - TFTP 期间**临时关闭 Clash / Mihomo 等代理的 TUN 模式**（`utun`）以及 **macOS 防火墙**，建议同时短暂关闭 Wi-Fi 让 `192.168.1.0/24` 流量只走有线网卡。
   - 刷机重启完成后，**务必把有线网卡 IPv4 改回 Using DHCP（自动获取）**——Cudy 原厂与本仓库固件的管理地址都是 **`192.168.10.1`**，不是 `192.168.1.x`。

3. **坑 3：`tcpdump` 只过滤 `udp port 69` 看不到后续传输和报错**
   - TFTP 只有第一条 `RRQ "recovery.bin"` 发往 69 端口，后续的 `OACK`、`DATA`、`ACK` 或 `ERROR` 全部走**服务端随机高位 UDP 端口**。
   - 正确抓包命令应按路由器 IP 过滤（把 `enX` 换成插网线后配了 `192.168.1.88` 的网卡名）：
     ```sh
     sudo tcpdump -i enX -n 'host 192.168.1.112' -c 30
     ```

4. **坑 4：TFTP 明明传完了 `recovery.bin`，重启却退回原 OpenWrt 且配置被清空**
   - 如果进原系统看到 `fw_printenv` 里已有 `fileaddr=482008a4`、`filesize=212c8f3`，说明 TFTP 传输已 100% 成功，但 U-Boot 写目标槽 `rootfs2` 时因**原 OpenWrt `rootfs` 体积过大（>324 LEBs）导致 UBI 剩余空间不足（<245 LEBs）**而中断回退。
   - **解法**：先按本文第三节刷入本仓库精简固件（将槽 0 瘦身至 `278 LEBs`，释放约 `335–340 LEBs / ~41 MiB` 空闲空间），之后再跑一次 TFTP `recovery.bin` 即可一次性成功回原厂。

### 4. RAM 恢复镜像

- 每次编译均会同步产出 `*-ram-recovery.itb`（不写闪存的 initramfs FIT 镜像），可供串口 U-Boot（UART0 `115200 8N1`）内存启动与底层排障使用。
