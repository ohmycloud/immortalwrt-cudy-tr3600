#!/usr/bin/env bash
# Exercise TR3600 dual-slot UBI sysupgrade logic against a simulated UBI device.
# Usage: bash tests/test-upgrade.sh [immortalwrt-source-tree]
set -eu
cd "$(dirname "$0")/.."
root=${1:-immortalwrt}
root=$(cd "$root" && pwd)
upgrade=$root/target/linux/mediatek/filogic/base-files/lib/upgrade
base=$root/package/base-files/files/lib/upgrade
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

if busybox=$(command -v busybox 2>/dev/null); then
	mkdir "$work/bin"
	ln -s "$busybox" "$work/bin/gzip"
	ln -s "$busybox" "$work/bin/zcat"
	export PATH="$work/bin:$PATH"
fi

file_mode() {
	python3 -c 'import os, sys; print(oct(os.stat(sys.argv[1]).st_mode & 0o777)[2:])' "$1"
}

truncate_file() {
	python3 -c 'import sys; open(sys.argv[1], "r+b").truncate(int(sys.argv[2]))' "$1" "$2"
}

trim_tail() {
	python3 -c 'import sys; d = open(sys.argv[1], "rb").read(); open(sys.argv[2], "wb").write(d[:-int(sys.argv[3])])' "$1" "$2" "$3"
}

board_name() { echo cudy,tr3600-v1; }
source "$base/common.sh"
source "$upgrade/platform.sh"
sed -e '/^\. \/lib\/functions.sh$/d' -e "s|/sys/class/ubi|$work/ubi|g" \
	-e "s|/dev/\\$|$work/dev/\\$|g" "$base/nand.sh" > "$work/nand.sh"
source "$work/nand.sh"
sed -e "s|/sys/module/boot_param/parameters|$work/params|g" \
	-e "s|/sys/class/ubi|$work/ubi|g" -e "s|/dev/\\([$%]\\)|$work/dev/\\1|g" \
	-e "s|/tmp/tr3600-upgrade|$work/tr3600-upgrade|g" "$upgrade/cudy-tr3600.sh" > "$work/board.sh"
source "$work/board.sh"
if ! command -v hexdump >/dev/null; then
	hexdump() { od -An -N4 -tx1 | tr -d ' \n'; }
fi
if ! command -v sha256sum >/dev/null; then
	sha256sum() { shasum -a 256 "$@"; }
fi

dir=sysupgrade-cudy_tr3600-v1
mkdir -p "$work/$dir"
echo BOARD=cudy_tr3600-v1 > "$work/$dir/CONTROL"
printf '\xd0\x0d\xfe\xed' > "$work/$dir/kernel"
truncate_file "$work/$dir/kernel" 100
printf hsqs > "$work/$dir/root"
truncate_file "$work/$dir/root" 170
tar cf "$work/image" -C "$work" "$dir"
tar czf "$work/backup.tgz" -C "$work/$dir" CONTROL
platform_check_image "$work/image"
echo BOARD=other > "$work/$dir/CONTROL"
tar cf "$work/wrong-board" -C "$work" "$dir"
if platform_check_image "$work/wrong-board"; then exit 1; fi

find_mtd_index() { [[ $1 == ubi ]] && echo 6; }
fw_printenv() {
	[[ $1 == -c && $3 == -n ]] && cat "$envdir/$4" || return 1
	[[ $scenario != env-read-failure ]]
}
fw_setenv() {
	[[ $1 == -c && $(cat "$2") == "$work/dev/ubi0_0 0 0x80000 0x80000 1" ]] || return 1
	if [[ $3 == -s ]]; then
		[[ $4 == - && $(cat) == "$(printf 'dual_boot.slot_%s_invalid 0\ndual_boot.current_slot %s' "$to" "$to")" ]] || return 1
		[[ $scenario != commit-failure ]] || return 1
		echo 0 > "$envdir/dual_boot.slot_${to}_invalid"
		echo "$to" > "$envdir/dual_boot.current_slot"
		echo commit >> "$trace"
	else
		[[ $3 == "dual_boot.slot_${to}_invalid" && $4 == 1 ]] || return 1
		echo 1 > "$envdir/$3"
		echo invalidate >> "$trace"
	fi
}
ubirsvol() {
	local dev before after avail
	[[ $1 == "$work/dev/ubi0" && $2 == -N && $4 == -s ]] || return 1
	dev=$(nand_find_volume ubi0 "$3")
	before=$(cat "$work/ubi/$dev/reserved_ebs")
	after=$(( ($5 + 63) / 64 ))
	avail=$(( $(cat "$work/ubi/ubi0/avail_eraseblocks") + before - after ))
	(( avail >= 0 )) || return 1
	echo "$after" > "$work/ubi/$dev/reserved_ebs"
	echo "$avail" > "$work/ubi/ubi0/avail_eraseblocks"
	echo "resize $3" >> "$trace"
}
ubiupdatevol() {
	local dev=${1##*/} volume
	volume=$(cat "$work/ubi/$dev/name")
	[[ $(cat "$envdir/dual_boot.slot_${to}_invalid") == 1 ]] || return 1
	(( $(wc -c < "$2") <= 64 * $(cat "$work/ubi/$dev/reserved_ebs") )) || return 1
	command cp "$2" "$1" || return 1
	echo "write $volume" >> "$trace"
	if [[ $scenario == "bad-${2##*/}" ]]; then echo bad > "$1"; fi
}
mount() { [[ $1 == -t && $2 == ubifs && $3 == "$work/dev/ubi0_5" ]] && rmdir "$4" && ln -s "$shared" "$4"; }
umount() {
	[[ -L $1 ]] && unlink "$1" && mkdir "$1" || return 1
	echo unmount >> "$trace"
	[[ $scenario != unmount-failure ]]
}
cp() { [[ $scenario != copy-failure ]] && command cp "$@"; }
head() {
	command head "$@" || return 1
	[[ $scenario != read-error || ${3:-} != "$work/dev/$rdev" ]]
}
sync() { [[ $scenario != sync-failure ]]; }
nand_do_upgrade_failed() { echo 'Upgrade failed in the simulated device'; }

run_case() (
	scenario=$1
	from=$2
	to=$((1 - from))
	shared=$work/shared
	envdir=$work/env
	trace=$work/trace
	sys=$work/ubi
	params=$work/params
	mkdir -p "$work/dev" "$sys/ubi0" "$params" "$envdir" "$shared"
	: > "$trace"
	echo 6 > "$sys/ubi0/mtd_num"
	echo 0 > "$sys/ubi0/avail_eraseblocks"
	touch "$work/dev/ubi0"
	volumes=(u-boot-env kernel kernel2 rootfs rootfs2 rootfs_data)
	for i in "${!volumes[@]}"; do
		v=ubi0_$i
		mkdir -p "$sys/$v"
		echo "${volumes[i]}" > "$sys/$v/name"
		echo original > "$work/dev/$v"
		echo 64 > "$sys/$v/usable_eb_size"
	done
	kdev=ubi0_$((1 + to))
	rdev=ubi0_$((3 + to))
	kernel=${volumes[1+to]}
	rootfs=${volumes[3+to]}
	echo 2 > "$sys/$kdev/reserved_ebs"
	echo 3 > "$sys/$rdev/reserved_ebs"
	echo Y > "$params/dual_boot"
	echo "$from" > "$params/boot_image_slot"
	echo "$to" > "$params/upgrade_image_slot"
	echo "${volumes[1+from]}" > "$params/boot_kernel_part"
	echo "${volumes[3+from]}" > "$params/boot_rootfs_part"
	echo "$kernel" > "$params/upgrade_kernel_part"
	echo "$rootfs" > "$params/upgrade_rootfs_part"
	echo u-boot-env > "$params/env_part"
	echo rootfs_data > "$params/rootfs_data_part"
	echo "$from" > "$envdir/dual_boot.current_slot"
	echo 0 > "$envdir/dual_boot.slot_${from}_invalid"
	echo 0 > "$envdir/dual_boot.slot_${to}_invalid"
	marker=$shared/.tr3600-slot-$to
	echo prior > "$marker"
	echo preserved > "$shared/.tr3600-slot-$from"
	UPGRADE_BACKUP=$work/backup.tgz
	expected=success
	case $scenario in
		reset) UPGRADE_BACKUP= ;;
		grow-root) echo 4 > "$sys/$kdev/reserved_ebs"; echo 1 > "$sys/$rdev/reserved_ebs" ;;
		grow-kernel) echo 1 > "$sys/$kdev/reserved_ebs"; echo 4 > "$sys/$rdev/reserved_ebs" ;;
		no-space) echo 1 > "$sys/$kdev/reserved_ebs"; expected=preflight ;;
		slot-mismatch) echo "$from" > "$params/upgrade_image_slot"; expected=preflight ;;
		env-read-failure) expected=preflight ;;
		empty-backup) UPGRADE_BACKUP=$work/empty; touch "$UPGRADE_BACKUP"; expected=preflight ;;
		damaged-backup) UPGRADE_BACKUP=$work/damaged; trim_tail "$work/backup.tgz" "$UPGRADE_BACKUP" 4; expected=preflight ;;
		non-tar-backup) UPGRADE_BACKUP=$work/non-tar.gz; echo text | gzip > "$UPGRADE_BACKUP"; expected=preflight ;;
		marker-dir) rm "$marker"; mkdir "$marker"; expected=failure ;;
		bad-root|bad-kernel|read-error|copy-failure|sync-failure|unmount-failure|commit-failure) expected=failure ;;
	esac
	rc=0
	(platform_do_upgrade "$work/image") > "$work/result" 2>&1 || rc=$?
	[[ $(cat "$envdir/dual_boot.slot_${from}_invalid") == 0 ]]
	[[ $(cat "$work/dev/ubi0_$((1+from))") == original && $(cat "$work/dev/ubi0_$((3+from))") == original ]]
	[[ $(cat "$shared/.tr3600-slot-$from") == preserved ]]
	case $expected in
		success)
			[[ $rc == 0 && $(cat "$envdir/dual_boot.current_slot") == "$to" && $(cat "$envdir/dual_boot.slot_${to}_invalid") == 0 ]]
			[[ $(grep -v '^resize ' "$trace") == "$(printf 'invalidate\nwrite %s\nwrite %s\nunmount\ncommit' "$rootfs" "$kernel")" ]]
			cmp "$work/$dir/root" "$work/dev/$rdev"
			cmp "$work/$dir/kernel" "$work/dev/$kdev"
			[[ -f $marker && $(file_mode "$marker") == 600 ]]
			if [[ $scenario == reset ]]; then [[ ! -s $marker ]]; else cmp "$UPGRADE_BACKUP" "$marker"; fi ;;
		preflight)
			[[ $rc != 0 && ! -s $trace && $(cat "$envdir/dual_boot.slot_${to}_invalid") == 0 ]]
			[[ $(cat "$envdir/dual_boot.current_slot") == "$from" && $(cat "$marker") == prior ]] ;;
		failure)
			[[ $rc != 0 && $(cat "$envdir/dual_boot.current_slot") == "$from" && $(cat "$envdir/dual_boot.slot_${to}_invalid") == 1 ]]
			case $scenario in
				bad-root|read-error) [[ $(cat "$trace") == "$(printf 'invalidate\nwrite %s' "$rootfs")" ]] ;;
				marker-dir) [[ -d $marker && -z $(ls -A "$marker") ]] ;;
				copy-failure) [[ $(cat "$marker") == prior ]] ;;
			esac ;;
	esac
	[[ -z $(find "$shared" -name ".tr3600-slot-$to.*" -print -quit) ]]
	rm -r "$shared"
	echo "PASS upgrade/$scenario ($from -> $to)"
)

for scenario in backup reset grow-root grow-kernel no-space slot-mismatch env-read-failure \
	empty-backup damaged-backup non-tar-backup bad-root bad-kernel read-error marker-dir copy-failure \
	sync-failure unmount-failure commit-failure; do
	if [[ $scenario == reset || $scenario == grow-root ]]; then from=1; else from=0; fi
	run_case "$scenario" "$from"
done
