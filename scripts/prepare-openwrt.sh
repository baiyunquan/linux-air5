#!/usr/bin/env bash
# Run at the root of the CI workspace against disposable checkouts.
set -euo pipefail
source sources.env
test "$(git -C openwrt rev-parse HEAD)" = "$OPENWRT_SHA"
test "$(git -C builder rev-parse HEAD)" = "$BUILDER_SHA"
dst=openwrt/target/linux/qualcommax/patches-6.18
old=$dst/0950-bus-mhi-host-support-self-booted-ckb01-sdx55.patch
echo "2c18b81235cb2b322a47d36e674d527d63b700dbfd267c5e1199fb4c9cc60994  $old" | sha256sum -c -
patches=(series/openwrt-6.18/*.patch)
test "${#patches[@]}" -eq 4
git -C openwrt apply ../scripts/board-package.diff
python3 builder/scripts/ckb01-bdf.py --output openwrt/package/firmware/ipq-wifi/src/board-oppo_ckb01.ipq8074
for p in "${patches[@]}"; do
    cp "$p" "$dst/0950-${p##*/}"
done
rm "$old"
sha256sum "$dst"/0950-*.patch
