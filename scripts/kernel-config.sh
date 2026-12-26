#!/usr/bin/env bash
set -euo pipefail
: "${ARCH:=arm64}"
export ARCH
make "${1:-defconfig}"
opts=(PCI MHI_BUS MHI_BUS_PCI_GENERIC NET NETDEVICES GNSS WWAN MHI_WWAN_CTRL MHI_NET QRTR QRTR_MHI ETHERNET NET_VENDOR_QUALCOMM RMNET)
args=()
for opt in "${opts[@]}"; do args+=(-e "$opt"); done
scripts/config "${args[@]}" -d WERROR -d DEBUG_INFO -d DEBUG_INFO_BTF -d LOCALVERSION_AUTO
make olddefconfig
for opt in "${opts[@]}"; do
    grep -qx "CONFIG_$opt=y" .config || { echo "Missing $opt"; exit 1; }
done
