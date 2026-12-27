#!/usr/bin/env bash
# Run from the OpenWrt checkout. Preserve the first failure across retries.
set -euo pipefail
mkdir -p ../logs
space() {
    df -h . /tmp
    df -i . /tmp
}
space | tee ../logs/disk-before.log
if make -j"$(nproc)" 2>&1 | tee ../logs/build.log; then
    exit 0
fi
space | tee ../logs/disk-failure.log
# Full filesystems can truncate tmp/.packageinfo and .packagedeps.
# Re-running make against those files can mask the original failure.
if grep -qiE 'No space left on device|Disk quota exceeded' ../logs/build.log ||
    df -Pk . /tmp | awk 'NR>1 && $4 < 1048576 {full=1} END {exit !full}' ||
    df -Pi . /tmp | awk 'NR>1 && $4 == 0 {full=1} END {exit !full}'; then
    echo '::error::Build storage exhausted or nearly full. Preserving the first error without retry.'
    exit 1
fi
make -j1 V=s 2>&1 | tee ../logs/retry.log
