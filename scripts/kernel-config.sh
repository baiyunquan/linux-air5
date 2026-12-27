#!/usr/bin/env bash
set -euo pipefail
: "${ARCH:=arm64}"
export ARCH
make_args=()
[[ -n "${KBUILD_OUTPUT:-}" ]] && make_args+=("O=$KBUILD_OUTPUT")
[[ -n "${KMAKE_CC:-}" ]] && make_args+=("CC=$KMAKE_CC")
[[ -n "${KMAKE_HOSTCC:-}" ]] && make_args+=("HOSTCC=$KMAKE_HOSTCC")
cfg=${KBUILD_OUTPUT:+$KBUILD_OUTPUT/}.config

make "${make_args[@]}" "${1:-defconfig}"
opts=(PCI MHI_BUS MHI_BUS_PCI_GENERIC NET NETDEVICES GNSS WWAN MHI_WWAN_CTRL MHI_NET QRTR QRTR_MHI ETHERNET NET_VENDOR_QUALCOMM RMNET)
args=()
for opt in "${opts[@]}"; do args+=(-e "$opt"); done
scripts/config --file "$cfg" "${args[@]}" -d WERROR -d DEBUG_INFO -d DEBUG_INFO_BTF -d LOCALVERSION_AUTO
make "${make_args[@]}" olddefconfig
for opt in "${opts[@]}"; do
    grep -qx "CONFIG_$opt=y" "$cfg" || { echo "Missing $opt"; exit 1; }
done
