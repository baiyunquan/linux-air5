#!/usr/bin/env bash
# Run from a configured kernel checkout. C=2 can silently disable CHECK.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
source "$root/sources.env"
out=$1
mkdir -p "$out"

make_args=()
[[ -n "${KBUILD_OUTPUT:-}" ]] && make_args+=("O=$KBUILD_OUTPUT")
[[ -n "${KMAKE_CC:-}" ]] && make_args+=("CC=$KMAKE_CC")
[[ -n "${KMAKE_HOSTCC:-}" ]] && make_args+=("HOSTCC=$KMAKE_HOSTCC")

checker=""
if [[ -n "${SPARSE_CACHE_DIR:-}" && -x "$SPARSE_CACHE_DIR/$SPARSE_SHA/sparse" ]]; then
    if [[ "$(scripts/checker-valid.sh "$SPARSE_CACHE_DIR/$SPARSE_SHA/sparse" --arch=arm64 -mlittle-endian -m64)" == 1 ]]; then
        checker="$SPARSE_CACHE_DIR/$SPARSE_SHA/sparse"
        echo "Using cached Sparse $SPARSE_SHA"
    fi
fi

if [[ -z "$checker" ]]; then
    checker_dir=$(mktemp -d)
    trap 'rm -rf "$checker_dir"' EXIT
    git init -q "$checker_dir"
    git -C "$checker_dir" fetch -q --no-tags --depth=1 "$SPARSE_URL" "$SPARSE_SHA"
    git -C "$checker_dir" checkout -q --detach "$SPARSE_SHA"
    test "$(git -C "$checker_dir" rev-parse HEAD)" = "$SPARSE_SHA"
    # Build a host binary even when the kernel toolchain targets arm64.
    env -u ARCH -u LLVM -u CROSS_COMPILE -u CC -u HOSTCC -u KBUILD_OUTPUT \
        make -s -C "$checker_dir" -j"$(nproc)" sparse
    if [[ -n "${SPARSE_CACHE_DIR:-}" ]]; then
        mkdir -p "$SPARSE_CACHE_DIR/$SPARSE_SHA"
        cp "$checker_dir/sparse" "$SPARSE_CACHE_DIR/$SPARSE_SHA/sparse"
        checker="$SPARSE_CACHE_DIR/$SPARSE_SHA/sparse"
    else
        checker=$checker_dir/sparse
    fi
fi

echo "Sparse $SPARSE_SHA"
test "$(scripts/checker-valid.sh "$checker" --arch=arm64 -mlittle-endian -m64)" = 1
make -j"$(nproc)" "${make_args[@]}" CHECK="$checker" C=2 W=1 drivers/bus/mhi/host/ drivers/net/mhi_net.o \
    2>&1 | tee "$out/sparse.log"
for file in drivers/bus/mhi/host/{main,pm,init,pci_generic}.c drivers/net/mhi_net.c; do
    if ! awk -v f="$file" '$1 == "CHECK" && $NF == f {found=1} END{exit !found}' "$out/sparse.log"; then
        echo "Missing Sparse coverage for $file" >&2
        exit 1
    fi
done
if grep -E 'warning:|error:|not available or not up to date' "$out/sparse.log"; then exit 1; fi
