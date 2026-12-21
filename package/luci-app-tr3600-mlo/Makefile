# SPDX-License-Identifier: GPL-2.0-only
include $(TOPDIR)/rules.mk

LUCI_TITLE:=LuCI Wi-Fi 7 management for the Cudy TR3600 v1
LUCI_DEPENDS:=+luci-mod-network +rpcd-mod-ucode +wifi-scripts +ucode-mod-fs +ucode-mod-nl80211 +ucode-mod-ubus

include $(TOPDIR)/feeds/luci/luci.mk

# call BuildPackage - OpenWrt buildroot signature
