#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only

mode="${1:-1}"
flows="$(uci -q get 'network.@globals[0].steering_flows')"
# Keep the existing per-device CPU assignment and opt in to RFS only when
# the administrator configures a nonzero per-queue flow count in LuCI or UCI.
case "$flows" in
	''|*[!0-9]*) flows=0 ;;
esac
# Strip leading zeros so the shell and ucode both read the count as decimal.
flows="${flows#"${flows%%[!0]*}"}"
flows="${flows:-0}"
[ "$mode" != 0 ] || flows=0

# The kernel needs both a global socket table and per-queue tables.
# Size the former for several queues and bound its size on this 512 MiB board.
if [ "$flows" -gt 0 ] 2>/dev/null; then
	[ "$flows" -le 4096 ] || flows=4096
	table=4096
	while [ "$table" -lt "$((flows * 4))" ]; do
		table=$((table * 2))
	done

	sock_flows=/proc/sys/net/core/rps_sock_flow_entries
	if [ -w "$sock_flows" ] && [ "$(cat "$sock_flows")" -lt "$table" ]; then
		printf '%s\n' "$table" > "$sock_flows"
	fi
else
	flows=0
fi

exec /usr/libexec/network/packet-steering.uc -l "$flows" "$mode"
