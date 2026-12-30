#!/usr/bin/env bash
# Run at the root of the CI workspace against disposable checkouts.
set -euo pipefail
source sources.env
test "$(git -C openwrt rev-parse HEAD)" = "$OPENWRT_SHA"
test "$(git -C builder rev-parse HEAD)" = "$BUILDER_SHA"
dst=openwrt/target/linux/generic/backport-6.18
patches=(series/openwrt-6.18/*.patch)
test "${#patches[@]}" -eq 2
if ! grep -q 'oppo_ckb01' openwrt/package/firmware/ipq-wifi/Makefile; then
    git -C openwrt apply ../scripts/board-package.diff
fi
python3 builder/scripts/ckb01-bdf.py --output openwrt/package/firmware/ipq-wifi/src/board-oppo_ckb01.ipq8074
rm -f "$dst"/937-*.patch openwrt/target/linux/qualcommax/patches-6.18/0950-*.patch
idx=1
for p in "${patches[@]}"; do
    base="${p##*/}"
    name="${base#[0-9][0-9][0-9][0-9]-}"
    cp "$p" "$dst/$(printf '937-%02d-v7.4-%s' "$idx" "$name")"
    idx=$((idx + 1))
done

# Stage Air 5 modem packages from pinned builder for full hardware testing.
# Keep OpenWrt's upstream ckb01-heartbeat as the sole owner of
# /etc/init.d/ckb01-heartbeat to avoid package file conflicts.
mkdir -p openwrt/package/ckb01
for pkg in ckb01-modem luci-app-ckb01-modem ckb01-oem-tools; do
    rsync -a --delete "builder/packages/$pkg/" "openwrt/package/ckb01/$pkg/"
done
sed -i '/ckb01-heartbeat-init/d; /S14ckb01-heartbeat/d' openwrt/package/ckb01/ckb01-modem/Makefile
! grep -qE 'ckb01-heartbeat-init|S14ckb01-heartbeat' openwrt/package/ckb01/ckb01-modem/Makefile

# Provide cellular QMI interface defaults so S96ckb01-modem can bring up cellular
# automatically while keeping OpenWrt's default LAN/WAN layout intact.
install -d -m 0755 openwrt/files/etc/uci-defaults
cat <<'EOF' > openwrt/files/etc/uci-defaults/99-ckb01-modem
#!/bin/sh
# Configure cellular QMI interface and WAN zone membership for live testing.
. /lib/functions.sh

[ "$(board_name)" = "oppo,ckb01" ] || exit 0

uci -q batch <<'UCI'
	set network.cellular=interface
	set network.cellular.proto='ckb01_qmi'
	set network.cellular.apn='3gnet'
	set network.cellular.endpoint='4'
	set network.cellular.metric='10'
	set network.cellular.auto='0'
	set dhcp.cellular=dhcp
	set dhcp.cellular.interface='cellular'
	set dhcp.cellular.ignore='1'
	set dhcp.cellular.master='1'
	set dhcp.cellular.ndp='relay'
UCI

for zone in $(uci -q show firewall | sed -n 's/^firewall\.\([^=]*\)=zone$/\1/p'); do
	[ "$(uci -q get "firewall.$zone.name")" = "wan" ] || continue
	uci set "firewall.$zone.masq6=0"
	uci -q del_list "firewall.$zone.network=cellular"
	uci add_list "firewall.$zone.network=cellular"
done

uci commit network
uci commit dhcp
uci commit firewall
exit 0
EOF
chmod 0755 openwrt/files/etc/uci-defaults/99-ckb01-modem

sha256sum "$dst"/937-*.patch
