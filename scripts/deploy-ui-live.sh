#!/usr/bin/env bash
# Hot-deploy the TR3600 7Dollar UI polish, overflow menu, fan/USB view tweaks,
# and uhttpd cgi-io symlink fix onto a running TR3600 without rebuilding firmware.
# Usage: bash scripts/deploy-ui-live.sh [root@192.168.10.1]
set -euo pipefail

ROUTER="${1:-root@192.168.10.1}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PATCH="$ROOT/patches-ext/luci-theme-7dollar/0001-tr3600-7dollar-polish-and-overflow-menu.patch"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "1/4 Backing up original 7Dollar files on $ROUTER (if not already backed up)..."
ssh "$ROUTER" '
  [ -f /usr/share/ucode/luci/template/themes/7dollar/header.ut.orig ] || \
    cp /usr/share/ucode/luci/template/themes/7dollar/header.ut /usr/share/ucode/luci/template/themes/7dollar/header.ut.orig
  [ -f /www/luci-static/resources/menu-7dollar.js.orig ] || \
    cp /www/luci-static/resources/menu-7dollar.js /www/luci-static/resources/menu-7dollar.js.orig
'

echo "2/4 Pulling original 7Dollar templates and applying polish patch locally..."
mkdir -p "$TMP/ucode/template/themes/7dollar" "$TMP/htdocs/luci-static/resources"
scp -O -q "$ROUTER:/usr/share/ucode/luci/template/themes/7dollar/header.ut.orig" \
  "$TMP/ucode/template/themes/7dollar/header.ut"
scp -O -q "$ROUTER:/www/luci-static/resources/menu-7dollar.js.orig" \
  "$TMP/htdocs/luci-static/resources/menu-7dollar.js"

(
  cd "$TMP"
  git init -q
  git apply "$PATCH"
)

if command -v node >/dev/null 2>&1; then
  node --check "$TMP/htdocs/luci-static/resources/menu-7dollar.js"
fi

echo "3/4 Uploading polished CSS/JS assets to $ROUTER..."
scp -O -q "$ROOT/files/www/luci-static/7dollar/tr3600-polish.css" \
  "$ROUTER:/www/luci-static/7dollar/tr3600-polish.css"
scp -O -q "$TMP/ucode/template/themes/7dollar/header.ut" \
  "$ROUTER:/usr/share/ucode/luci/template/themes/7dollar/header.ut"
scp -O -q "$TMP/htdocs/luci-static/resources/menu-7dollar.js" \
  "$ROUTER:/www/luci-static/resources/menu-7dollar.js"
scp -O -q "$ROOT/package/luci-app-tr3600-fan/files/www/luci-static/resources/view/system/tr3600-fan.js" \
  "$ROUTER:/www/luci-static/resources/view/system/tr3600-fan.js"
scp -O -q "$ROOT/package/luci-app-tr3600-usb/files/www/luci-static/resources/view/system/tr3600-usb.js" \
  "$ROUTER:/www/luci-static/resources/view/system/tr3600-usb.js"

echo "4/4 Fixing uhttpd no_symlinks for cgi-io (Package Manager / File Manager) and clearing LuCI cache..."
ssh "$ROUTER" '
  uci set uhttpd.main.no_symlinks=0
  uci commit uhttpd
  /etc/init.d/uhttpd restart
  rm -rf /tmp/luci-indexcache* /tmp/luci-modulecache/
'

echo "Done! Hard-refresh your browser (Cmd+Shift+R / Ctrl+Shift+R) at https://192.168.10.1"
