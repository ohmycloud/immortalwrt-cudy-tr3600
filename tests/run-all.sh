#!/usr/bin/env bash
# Run repository checks and (when an ImmortalWrt tree is supplied or present)
# TR3600 dual-slot preinit and sysupgrade regression tests.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "=== 1. Source audit ==="
python3 scripts/audit_source.py

echo "=== 2. Repository unit tests ==="
python3 -m unittest discover -s tests -v

src=${1:-immortalwrt}
if [ -d "$src/target/linux/mediatek/filogic/base-files/lib/upgrade" ] && \
   [ -f "$src/target/linux/mediatek/filogic/base-files/lib/upgrade/cudy-tr3600.sh" ]; then
	echo "=== 3. Dual-slot preinit regression tests ($src) ==="
	bash tests/test-preinit.sh "$src"
	echo "=== 4. Dual-slot sysupgrade regression tests ($src) ==="
	bash tests/test-upgrade.sh "$src"
else
	echo "=== Skipping preinit/upgrade regression tests (no patched source tree at '$src') ==="
fi
