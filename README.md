# SoftBank Air Terminal 5 (OPPO CKB01) — Linux RFC

Private development queue for the embedded SDX55. The root repository
stores reviewable git-format-patch mailboxes and CI. Each replay creates
an independent Linux git repository with five commits. No worktrees,
automatic submissions, proprietary blobs or device dumps are needed in
this repository.

| Directory under series | Base | Role |
| --- | --- | --- |
| mhi-next | mani/mhi mhi-next 2e0e254f0963 | Primary MHI/WWAN review queue |
| net-next | netdev/net-next main 52ea7895c537 | Networking integration |
| openwrt-6.18 | 6.18.68 after OpenWrt generic patches | USB hardware test build |
| dt-qcom | mani/mhi mhi-next 2e0e254f0963 | Native DT bindings and ARM64 DTS RFC |

Exact revisions are in [sources.env](sources.env). Refresh the upstream
refs before posting. Review on the primary tree and regenerate the other
queues after rebasing. The queues have different context lines. CI compares
their additions and removals. Apply exactly one queue per tree.

See the [review and test record in Chinese](docs/review-zh.md) for the failure analysis,
comparison devices and outstanding hardware checks.

## Review order

1. Only accept AMSS at power-up on a self-booting modem.
2. Delegate recovery to a supervising platform. Reuse status_cb, keep the
   fatal transition inside MHI core and stop the PCI health timer.
3. Pair network channel preparation with interface open and stop where
   requested. Drain refill work and release partial frames on teardown.
4. Expose QMI1 separately. Verify this port on hardware before posting.
5. Select the profile only for oppo,ckb01 and 17cb:0306 / 17cb:010c.
   The earlier commits must be present first. Other Foxconn matches stay
   on their original path.

Hardware parameters come from the OPPO 291 device tree (local extracted FDT
SHA256 e6cb0aa6c051ade6bf318565db24a3f97b73aa26bc18eec116c2d0ef7b1db9ac)
and downstream OpenWrt 0950 at 6133451ada22. Keep 14 slot indices including
offload entries 8/12/13 and shared MSI vectors 5/6. Linux handles RX and
event priorities itself. The native Qualcomm DT binding and ARM64 DTS draft lives separately in
`series/dt-qcom` (vendor prefix, `arm/qcom.yaml`, `ipq8074.dtsi` GICv2m
label, and `ipq8074-oppo-ckb01.dts`), validated by `.github/workflows/dt.yml`
with `dt_binding_check` and `CHECK_DTBS=y`.

## Reproduce

Run in this repo with clang, LLVM, lld and the usual Linux build tools.

```sh
scripts/verify-series.py
scripts/replay.sh mhi-next ../linux-mhi-air5
scripts/replay.sh net-next ../linux-net-air5
python3 tests/policy.py ../linux-mhi-air5
python3 tests/policy.py ../linux-net-air5
root=$PWD
(cd ../linux-mhi-air5 && ARCH=arm64 LLVM=1 "$root/scripts/compile-series.sh" "$root/logs/mhi")
(cd ../linux-net-air5 && ARCH=arm64 LLVM=1 "$root/scripts/compile-series.sh" "$root/logs/net")
```

Use fresh paths. The compiler script switches commits in a disposable
checkout and ends at its detached tip. The named branch retains all five
commits. Use git format-patch -5 on that branch to review changes.

## CI and validation

The two Linux jobs build ARM64 baseline and per-commit affected objects
with W=1, run checkpatch, get_maintainer and sparse, then build Image.
The net-next job also exercises affected objects under allyesconfig and
allmodconfig. These selected-object runs leave full-tree broad-config
testing outstanding before formal submission. The bare Image artifacts
are for build validation only.

The third job stages the five backports in place of the previous 0950
patch in a fresh OpenWrt checkout. It uses the existing pinned builder
to supply the temporary ipq-wifi board package and stock feeds. No ART
is bundled. Use only the air5-usb artifact for external USB testing.
A verifier warning preserves the original FIT, attempts IMG packaging
and uploads logs. An unvalidated image requires inspection before use.

Before posting, collect three cold and three warm boots with matching
GICv2m routing, MSI activity, heartbeat traffic and control responses.
Keep IP_HW0 down until management ping/RPC and both QMI14 and QRTR DMS
work. Check WDA readback, rmnet and WDS traffic separately. Exercise
open/stop, allocation failures, unload and PM with lockdep and KASAN
on a test system. Never provoke a runtime reset on the live board.
Test a non-CKB01 Foxconn device separately. No hardware result for the
refactored series is claimed.

## Provenance and posting

OpenAI Codex was asked to turn the downstream CKB01 patch into separate
upstream changes, backport them and automate testing. It generated the
refactoring, changelogs, CI and local checks. Preserve this disclosure
and add actual test evidence in the cover letter. The human submitter
must review provenance, licensing, PM and lifetime semantics, arrange
cross-tree dependencies with MHI and netdev maintainers, and personally
certify the DCO. CI skips only the signoff requirement of checkpatch for
these private drafts. No email or PR is sent.
