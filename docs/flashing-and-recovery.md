# Cudy TR3600 v1 刷机、双槽升级与救砖指南

> **务必确认硬件版本**：本指南仅适用于机身标签注明 **TR3600 1.0**（内部板号 `R126`）的设备。刷机全程保持供电稳定（建议使用原装或足功率 USB-C PD 电源，避免电脑 USB 口弱供电）。

## 一、官方固件文件准备

本仓库已在本地 gitignore 目录 `official-firmware/` 预先下载并校验了 Cudy 官方文件（详见 `official-firmware/SHA256SUMS` 与 [vendor/README.md](../vendor/README.md)）：

- **过渡中间固件**：`official-firmware/intermediate/cudy_tr3600-v1-sysupgrade_260715.bin`  
  SHA-256: `ba259ec55c3bd8fcd4b34660e629ad9542c815ed2bb4ec57bef8ff977771df90`
- **官方 2.5.19 出厂固件（用于回刷原厂/TFTP 救砖）**：`official-firmware/stock-2.5.19/TR3600-R126-2.5.19-20260708-144409-sysupgrade.bin`  
  SHA-256: `11393f28ae5c580c234ca31d664f75d76a03c9bbdfa3a73eaec561ff6646e311`

## 二、从 Cudy 原厂系统首次刷入 ImmortalWrt

### 第 1 步：刷前准备

1. 如果路由器此前组建过 Cudy Mesh，**请先解除 Mesh 并将路由器恢复出厂设置**（原厂固件在 Mesh 状态下可能拦截中间固件并提示“无效文件”）。
2. 用网线将电脑连接到 TR3600 的 **LAN 口**。
3. 核对 `cudy_tr3600-v1-sysupgrade_260715.bin` 与本仓库编译产物 `*-cudy_tr3600-v1-squashfs-sysupgrade.bin` 的 SHA-256 校验和。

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
2. 选择本仓库编译生成的 **`openwrt-mediatek-filogic-cudy_tr3600-v1-squashfs-sysupgrade.bin`**。
3. **取消勾选「保留当前配置」**（首次跨固件切换严禁保留旧配置，命令行等价于 `sysupgrade -n /tmp/...sysupgrade.bin`）。
4. 确认刷写并等待路由器重启（约 1–2 分钟）。

> 如升级页面提示镜像与设备不匹配，**切勿勾选强制刷入**，请立即核对文件名与 SHA-256。

## 三、刷后验收清单

刷入完成重启后，连接 LAN 口或加密 Wi-Fi `Cudy-TR3600`（初始密码 `CudyTR3600!`，管理地址 `https://192.168.10.1`），建议通过 SSH 运行以下命令逐项确认：

```sh
# 1. 板型、双核 CPU、512 MiB 内存与内核版本（6.12.x）
cat /tmp/sysinfo/model /tmp/sysinfo/board_name
uname -r
nproc
head -n 3 /proc/meminfo

# 2. 双槽 A/B 启动参数与 UBI 卷
cat /sys/module/boot_param/parameters/dual_boot
cat /sys/module/boot_param/parameters/boot_image_slot
cat /sys/module/boot_param/parameters/upgrade_image_slot
fw_printenv dual_boot.current_slot dual_boot.slot_0_invalid dual_boot.slot_1_invalid
ubinfo -a

# 3. Honk 所需内核 BTF、bpffs、eBPF 模块
ls -lh /sys/kernel/btf/vmlinux
grep ' /sys/fs/bpf ' /proc/mounts
lsmod | grep -E 'sch_ingress|cls_bpf|veth|nft_queue'

# 4. 2.5G 网口、Wi-Fi 7 (MT7990) 与 PWM 风扇
ethtool eth0 | grep -E 'Speed|Duplex|Link detected'
ethtool eth1 | grep -E 'Speed|Duplex|Link detected'
iw phy | grep -E 'Wiphy|EHT'
cat /sys/class/thermal/thermal_zone0/temp
```

## 四、后续日常升级（A/B 双槽机制）

本仓库固件内置 `cudy-tr3600.sh` 双槽安全升级逻辑与 `79_cudy_tr3600_overlay` / `81_cudy_tr3600_owner` 共享 overlay 归属保护：

1. 日常升级**总是写入当前未运行的非活动槽**（当前槽 0 → 写 `kernel2`/`rootfs2`；当前槽 1 → 写 `kernel`/`rootfs`）。
2. 写入前会校验 `boot_param` 与 `u-boot-env` 一致性及实时 UBI 可用 LEB 容量，并先把目标槽标为 `invalid=1`。
3. 写入 `rootfs` 和 `kernel` 后会逐字节回读并做 **SHA-256 校验**，全部通过才原子切换 `dual_boot.current_slot`。
4. 从本仓库同系列固件升级时可勾选「保留配置」；跨分支或跨大版本切换建议先导出 `/etc/honk/` 等关键配置再取消保留配置刷入。

## 五、回刷 Cudy 原厂固件与救砖

> **重要警告**：Cudy 原厂 2.5.19 固件（`TR3600-R126-2.5.19-20260708-144409-sysupgrade.bin`）是带有 OEM 头的专用镜像，**不能**在 ImmortalWrt 的 `sysupgrade` 中直接刷入。

如需回刷原厂固件或从异常状态恢复：

1. **OpenWrt Failsafe 恢复模式**（配置改错导致无法登录）：
   - 路由器上电后，待状态灯开始快速闪烁时按住 Reset 键进入 Failsafe；
   - 电脑手动设静态 IP `192.168.10.2/24` 接 LAN 口（`eth1`），`ssh root@192.168.10.1` 执行 `firstboot && reboot`。
2. **Cudy 官方 TFTP 救砖 / 回刷原厂**：
   - 参考 [Cudy 官方 OpenWrt 恢复原厂指南](https://www.cudy.com/en-us/blogs/faq/how-to-recovery-the-cudy-router-from-openwrt-firmware-to-cudy-official-firmware)，使用本地已保存的官方出厂固件 `official-firmware/stock-2.5.19/TR3600-R126-2.5.19-20260708-144409-sysupgrade.bin` 通过 TFTP 恢复。
3. **RAM 恢复镜像**：
   - 每次编译均会同步产出 `*-ram-recovery.itb`（不写闪存的 initramfs FIT 镜像），可供串口 U-Boot 调试排查使用。
