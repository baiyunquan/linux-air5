#!/usr/bin/env bash
# Run in a disposable kernel checkout made by replay.sh.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
dest=$1
mkdir -p "$dest"
tip=$(git rev-parse HEAD)
base=$(git rev-parse HEAD~5)
mapfile -t commits < <(git rev-list --reverse "$base..$tip")
objects=(drivers/bus/mhi/host/ drivers/net/mhi_net.o drivers/net/wwan/mhi_wwan_ctrl.o)
git switch --detach "$base"
"$root/scripts/kernel-config.sh"
cp .config "$dest/config"
for revision in "$base" "${commits[@]}"; do
    git switch --detach "$revision"
    echo "::group::W=1 $revision"
    make -j"$(nproc)" W=1 "${objects[@]}" 2>&1 | tee "$dest/$revision.log"
    echo "::endgroup::"
done
test "$(git rev-parse HEAD)" = "$tip"
