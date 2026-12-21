# Cudy TR3600 v1 官方参考资料

本目录保存来自 [Cudy TR3600 1.0 官方下载中心](https://www.cudy.com/zh-cn/pages/download-center/tr3600-1-0) 的开发参考文件（纯文本/DTS/内核补丁，与原包字节一致），作为本仓库设备树与双槽 UBI 分区布局的权威参考。

为避免 Git 仓库体积膨胀，官方二进制固件镜像不提交进版本库，本地已下载并保存在 `.gitignore` 忽略的 `official-firmware/` 目录中（供直接刷机与救砖使用）。

## 官方下载地址

- **TR3600 中间固件 + DTS + Patch (`Develop_files_for_TR3600.zip`)**  
  `https://www.cudy.com/cdn/shop/files/Develop_files_for_TR3600.zip?v=4621844316444592836`
- **TR3600 2.5.19 首个出厂固件 (`m_upgrade_TR3600-R126-2.5.19-20260708-144409-sysupgrade_79962.zip`)**  
  `https://d1jvyy13vm72kv.cloudfront.net/device/upgrade/m_upgrade_TR3600-R126-2.5.19-20260708-144409-sysupgrade_79962.zip`

## 文件与 SHA-256 校验表

### 已提交至本目录的文本/源码参考

| 路径 | 用途 | SHA-256 |
| --- | --- | --- |
| `Develop_files_for_TR3600/readme.txt` | 官方双槽 UBI 分区布局与内核参数说明 | `a4d745fa9d9ad5beaa2ee40bcbf057ef0f3b5ff91408fe7f9fadc8c6b40e6eb7` |
| `Develop_files_for_TR3600/999-ubi-add-configurable-rootdev.patch` | 官方双槽 UBI rootfs 与 `boot_param` 内核补丁 | `b5afa74d34ff2786aec41127363f539b036eef20192ee002555a9cdc53713665` |
| `Develop_files_for_TR3600/TR3600v1_dts/R126.dts` | 官方 R126 板级设备树 | `fd6e5d9b8b5733abdb312f461d34c22b9e121e9f76a7c6c61b9bcd682c95246a` |
| `Develop_files_for_TR3600/TR3600v1_dts/readme.txt` | DTS 目录说明 | `ff906f82fd40b88a5b4fa60547daed97c964ff4d5402211a8fca5c0acac8604d` |
| `Develop_files_for_TR3600/TR3600v1_dts/mt7987.dtsi` | 官方 MT7987 SoC DTSI | `f04c9bdc1ff304961ef4c4a24871455fa56ba1e2eea62688d827289dcd5dc711` |
| `Develop_files_for_TR3600/TR3600v1_dts/mt7987a.dtsi` | 官方 MT7987A DTSI | `dde0ddef68a345b1e48174835a291242f7f78c2a49135efc2f859fd1e555d528` |
| `Develop_files_for_TR3600/TR3600v1_dts/mt7987b.dtsi` | 官方 MT7987B 双核 DTSI | `36c7e7fa508bb13ffd047754b89730621efda4b27178c7805541676ba4786e96` |
| `Develop_files_for_TR3600/TR3600v1_dts/mt7987-netsys-gmac1-e2p5g-rtl8221.dtsi` | RTL8221B 2.5G WAN PHY 连接参考 | `5382d32b06e1cb9d2cc839780046afa368374b7dd9ce9204e6a2db743b529f95` |
| `Develop_files_for_TR3600/TR3600v1_dts/mt7987-netsys-gmac12.dtsi` | 双 GMAC 配置参考 | `682cb74eca1e0d585f64e3c6905d23c979aaec9d7cfbce82cd5c4d326039f53d` |
| `Develop_files_for_TR3600/TR3600v1_dts/mt7987-netsys-gmac123.dtsi` | MediaTek GMAC 参考 | `3fab22235aa88a5619ebad60b357c05d9dd36d5e91b68f649b962f7bedd80be9` |
| `Develop_files_for_TR3600/TR3600v1_dts/mt7987-pinctrl.dtsi` | 官方 Pinctrl 参考 | `14679e6f2f50755b25c7d6212f7b5687cece12e9f1dc3746521e0758d02cd266` |
| `Develop_files_for_TR3600/TR3600v1_dts/mt7987-spim-nand.dtsi` | 官方 SPI-NAND 参考 | `c040392f85b9e2ff6b7e379c286589f92b362142c7d19f730881252fcf436ed2` |

### 本地 `official-firmware/`（已 `.gitignore`）中的官方二进制包

| 文件 | 用途 | SHA-256 |
| --- | --- | --- |
| `Develop_files_for_TR3600.zip` | 官方开发文件压缩包（12.0 MiB） | `f4db83cea7f426c64568ee8e6922133abf052102f66d45b7e405672701e8646d` |
| `intermediate/cudy_tr3600-v1-sysupgrade_260715.bin` | **首次刷机必用**原厂过渡中间固件（13.5 MiB） | `ba259ec55c3bd8fcd4b34660e629ad9542c815ed2bb4ec57bef8ff977771df90` |
| `m_upgrade_TR3600-R126-2.5.19-20260708-144409-sysupgrade_79962.zip` | 官方 2.5.19 首个出厂固件压缩包（33.6 MiB） | `a3519776337f7e4638a9e5b0627605e7945c455704b1a74bb35f5cc3e7f18f31` |
| `stock-2.5.19/TR3600-R126-2.5.19-20260708-144409-sysupgrade.bin` | 官方 2.5.19 出厂固件（TFTP 救砖/回刷原厂用） | `11393f28ae5c580c234ca31d664f75d76a03c9bbdfa3a73eaec561ff6646e311` |

> **安全提示**：切勿在 ImmortalWrt 系统内使用 `sysupgrade` 直接刷入原厂 2.5.19 OEM 镜像；回刷原厂必须通过 Cudy TFTP 恢复流程操作。详细步骤见 [docs/flashing-and-recovery.md](../docs/flashing-and-recovery.md)。
