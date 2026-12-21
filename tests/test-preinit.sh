#!/usr/bin/env bash
# Exercise OpenWrt's preinit dispatcher with TR3600 shared overlay ownership hooks
# without touching any flash device.
# Usage: bash tests/test-preinit.sh [immortalwrt-source-tree]
set -eu
cd "$(dirname "$0")/.."
root=${1:-immortalwrt}
root=$(cd "$root" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
base=$root/package/base-files/files/lib
board=$root/target/linux/mediatek/filogic/base-files/lib/preinit/79_cudy_tr3600_overlay
owner=$root/target/linux/mediatek/filogic/base-files/lib/preinit/81_cudy_tr3600_owner

sed -e "s|/sys/module/boot_param/parameters/boot_image_slot|$tmp/slot|" \
	-e 's|\. /lib/upgrade/nand.sh|:|' \
	-e "s|/tmp/tr3600-overlay|$tmp/mount|" \
	-e "s|/tmp/failsafe|$tmp/failsafe|" "$board" > "$tmp/board"
sed "s|/tmp/\.failsafe|$tmp/lock|g; s|/tmp/sysupgrade|$tmp/sysupgrade|g" \
	"$base/preinit/40_run_failsafe_hook" > "$tmp/failsafe-hook"
sed -e "s|/sys/module/boot_param/parameters/boot_image_slot|$tmp/slot|" \
	-e "s|/proc/mounts|$tmp/mounts|" \
	"$owner" > "$tmp/owner-hook"

run_case() (
	set +eu
	local scenario=$1 fixture="$tmp/$1" trace="$tmp/$1.trace" mock_mount_done=
	mkdir -p "$fixture/upper"
	echo 0 > "$tmp/slot"
	echo old > "$fixture/upper/old-settings"
	export TR3600_OWNER_FILE="$fixture/upper/.tr3600-owner"
	case "$scenario" in
		state-failure) touch "$fixture/.tr3600-slot-0" ;;
		invalid-marker) mkdir "$fixture/.tr3600-slot-0" ;;
		backup-marker) printf 'backup\n' > "$fixture/.tr3600-slot-0" ;;
		owner-current|ram-overlay) echo 0 > "$TR3600_OWNER_FILE" ;;
		invalid-owner) echo broken > "$TR3600_OWNER_FILE" ;;
		foreign-owner|foreign-owner-slot1)
			if [[ $scenario == foreign-owner-slot1 ]]; then echo 1 > "$tmp/slot"; fi
			echo "$((1 - $(cat "$tmp/slot")))" > "$TR3600_OWNER_FILE"
			echo stale > "$fixture/sysupgrade.tgz"
			echo stale > "$fixture/upper/sysupgrade.tgz"
			;;
		reset-marker)
			touch "$fixture/.tr3600-slot-0"
			echo stale > "$fixture/upper/sysupgrade.tgz"
			;;
		retry-backup)
			echo 1 > "$TR3600_OWNER_FILE"
			echo backup > "$fixture/.tr3600-slot-0"
			;;
		rollback-pending|rollback-staging|upgrade-staged)
			echo 0 > "$TR3600_OWNER_FILE"
			echo backup > "$fixture/.tr3600-slot-1"
			[[ $scenario != rollback-pending ]] || ln -s 1 "$fixture/.fs_state"
			if [[ $scenario == rollback-staging ]]; then
				ln "$fixture/.tr3600-slot-1" "$fixture/sysupgrade.tgz"
			else
				echo stale > "$fixture/sysupgrade.tgz"
			fi
			;;
	esac
	board_name() { if [[ $scenario == other-board ]]; then echo other; else echo cudy,tr3600-v1; fi; }
	nand_find_ubi() { echo ubi0; }
	nand_find_volume() { echo ubi0_5; }
	mount() {
		[[ $scenario != mount-failure && $scenario != disabled && $scenario != handler-returned ]] &&
			rmdir "$4" && ln -s "$fixture" "$4"
	}
	umount() {
		[[ $scenario != unmount-failure ]] && unlink "$1" && mkdir "$1"
	}
	mv() { [[ $scenario != state-failure && $scenario != owner-write-failure ]] && command mv "$@"; }
	cat() {
		if [[ $scenario == owner-read-failure && $mock_mount_done == y && $1 == "$TR3600_OWNER_FILE" ]]; then
			return 1
		fi
		command cat "$@"
	}
	lock() { :; }
	sleep() { echo halted >> "$trace"; exit 72; }
	recovery_probe() { echo recovery >> "$trace"; touch "$tmp/sysupgrade"; }
	mount_root() {
		echo mount_root >> "$trace"
		case $scenario in
			ram-overlay) echo 'overlayfs:/tmp/root / overlay rw,relatime 0 0' ;;
			readonly-root) echo '/dev/root / squashfs ro,relatime 0 0' ;;
			*) echo 'overlayfs:/overlay / overlay rw,relatime 0 0' ;;
		esac > "$tmp/mounts"
		if [[ $scenario == owner-read-failure ]]; then
			printf '1\n' > "$TR3600_OWNER_FILE"
			mock_mount_done=y
		fi
		if [[ $scenario == retry-backup ]]; then
			cudy_tr3600_prepare_overlay || exit 1
		fi
		if [[ $(readlink "$fixture/.fs_state") == 1 ]]; then
			rm -f "$fixture"/.tr3600-slot-{0,1} "$TR3600_OWNER_FILE" "$fixture/upper/old-settings" "$fixture/.fs_state"
		fi
		if [[ -f $fixture/sysupgrade.tgz ]]; then
			command mv "$fixture/sysupgrade.tgz" "$fixture/upper/sysupgrade.tgz"
		fi
	}
	rm -f "$tmp/sysupgrade" "$tmp/failsafe"
	source "$base/functions/preinit.sh"
	boot_hook_init preinit_main
	boot_hook_init failsafe
	boot_hook_init preinit_mount_root
	INITRAMFS=
	[[ $scenario != initramfs ]] || INITRAMFS=1
	pi_preinit_no_failsafe=
	[[ $scenario != disabled ]] || pi_preinit_no_failsafe=y
	source "$tmp/failsafe-hook"
	source "$tmp/board"
	source "$base/preinit/80_mount_root"
	source "$tmp/owner-hook"
	boot_hook_add failsafe recovery_probe
	if [[ $scenario == handler-returned ]]; then run_failsafe_hook() { return 0; }; fi
	boot_run_hook preinit_main
	echo continued >> "$trace"
)

for scenario in normal other-board initramfs backup-marker reset-marker owner-current foreign-owner foreign-owner-slot1 invalid-owner retry-backup rollback-pending rollback-staging upgrade-staged mount-failure state-failure owner-write-failure owner-read-failure ram-overlay readonly-root invalid-marker unmount-failure disabled handler-returned; do
	status=0
	run_case "$scenario" || status=$?
	case "$scenario" in
		normal|other-board|backup-marker|reset-marker|owner-current|foreign-owner*|retry-backup|rollback-*|upgrade-staged)
			expected=$'mount_root\ncontinued'; [[ $status == 0 ]] ;;
		initramfs) expected=continued ;;
		owner-write-failure|owner-read-failure|ram-overlay|readonly-root) expected=$'mount_root\nrecovery'; [[ -f $tmp/failsafe ]] ;;
		disabled|handler-returned) expected=halted; [[ $status == 72 ]] ;;
		*) expected=recovery; [[ -f $tmp/failsafe ]] ;;
	esac
	[[ $(cat "$tmp/$scenario.trace") == "$expected" ]]
	if [[ $scenario == state-failure ]]; then [[ -f $tmp/$scenario/.tr3600-slot-0 ]]; fi
	case "$scenario" in
		backup-marker|retry-backup)
			[[ ! -e "$tmp/$scenario/upper/old-settings" ]]
			[[ $(cat "$tmp/$scenario/upper/sysupgrade.tgz") == backup ]]
			[[ ! -e "$tmp/$scenario/.tr3600-slot-0" ]]
			;;
		foreign-owner*|reset-marker|rollback-pending)
			[[ ! -e "$tmp/$scenario/upper/old-settings" && ! -e "$tmp/$scenario/upper/sysupgrade.tgz" ]]
			;;
		rollback-staging)
			[[ -f "$tmp/$scenario/upper/old-settings" && ! -e "$tmp/$scenario/upper/sysupgrade.tgz" ]]
			[[ $(cat "$tmp/$scenario/.tr3600-slot-1") == backup ]]
			;;
		*)
			[[ -f "$tmp/$scenario/upper/old-settings" ]]
			;;
	esac
	case "$scenario" in
		normal|owner-current|ram-overlay|backup-marker|reset-marker|foreign-owner*|retry-backup|rollback-*|upgrade-staged)
			[[ $(cat "$tmp/$scenario/upper/.tr3600-owner") == "$(cat "$tmp/slot")" ]]
			;;
		invalid-owner) [[ $(cat "$tmp/$scenario/upper/.tr3600-owner") == broken ]] ;;
		owner-read-failure) [[ $(cat "$tmp/$scenario/upper/.tr3600-owner") == 1 ]] ;;
		*)
			[[ ! -e "$tmp/$scenario/upper/.tr3600-owner" ]]
			;;
	esac
	printf 'PASS preinit/%s\n' "$scenario"
done
