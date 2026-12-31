#!/usr/bin/env bash
# Create a new standalone kernel checkout. Never modify a pre-existing tree.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
source "$root/sources.env"
case "$1" in
    mhi-next) url=$MHI_URL; ref=$MHI_REF; base=$MHI_SHA ;;
    net-next) url=$NET_URL; ref=$NET_REF; base=$NET_SHA ;;
    dt-qcom)  url=$QCOM_URL; ref=$QCOM_REF; base=$QCOM_SHA ;;
    *) exit 2 ;;
esac
mkdir "$2"
cd "$2"
git init -q
git remote add origin "$url"
git fetch --no-tags --depth=1 origin "$base" ||
    git fetch --no-tags --depth=1 origin "refs/heads/$ref" ||
    git fetch --no-tags --depth=1 https://github.com/torvalds/linux.git "$base"
git switch -c "air5-$1" "$base"
test "$(git rev-parse HEAD)" = "$base"
git -c user.name='Air5 CI' -c user.email='ci@localhost' am "$root/series/$1/"*.patch
git log --oneline -5
