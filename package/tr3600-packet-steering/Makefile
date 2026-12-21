# SPDX-License-Identifier: GPL-2.0-only
include $(TOPDIR)/rules.mk

PKG_NAME:=tr3600-packet-steering
PKG_RELEASE:=1
PKG_VERSION:=1.0
PKG_LICENSE:=GPL-2.0-only

include $(INCLUDE_DIR)/package.mk

define Package/tr3600-packet-steering
  SECTION:=net
  CATEGORY:=Network
  TITLE:=Receive flow steering for the Cudy TR3600 v1
  DEPENDS:=+netifd
  PKGARCH:=all
endef

define Build/Compile
endef

define Package/tr3600-packet-steering/install
	$(INSTALL_DIR) $(1)/usr/libexec/platform
	$(INSTALL_BIN) ./files/packet-steering.sh $(1)/usr/libexec/platform/packet-steering.sh
endef

$(eval $(call BuildPackage,tr3600-packet-steering))
