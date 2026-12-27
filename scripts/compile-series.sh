#!/usr/bin/env bash
# Run in a disposable kernel checkout made by replay.sh.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
dest=$1
mkdir -p "$dest"
make_args=()
[[ -n "${KBUILD_OUTPUT:-}" ]] && make_args+=("O=$KBUILD_OUTPUT")
[[ -n "${KMAKE_CC:-}" ]] && make_args+=("CC=$KMAKE_CC")
[[ -n "${KMAKE_HOSTCC:-}" ]] && make_args+=("HOSTCC=$KMAKE_HOSTCC")
cfg=${KBUILD_OUTPUT:+$KBUILD_OUTPUT/}.config

tip=$(git rev-parse HEAD)
patches=("$root/series/${TREE:-mhi-next}"/*.patch)
base=$(git rev-parse "HEAD~${#patches[@]}")
mapfile -t commits < <(git rev-list --reverse "$base..$tip")
objects=(drivers/bus/mhi/host/ drivers/net/mhi_net.o)
git switch --detach "$base"
"$root/scripts/kernel-config.sh"
cp "$cfg" "$dest/config"
for revision in "$base" "${commits[@]}"; do
    git switch --detach "$revision"
    echo "::group::W=1 $revision"
    make -j"$(nproc)" "${make_args[@]}" W=1 "${objects[@]}" 2>&1 | tee "$dest/$revision.log"
    echo "::endgroup::"
done
test "$(git rev-parse HEAD)" = "$tip"
