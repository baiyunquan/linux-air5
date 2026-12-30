# SoftBank Air Terminal 5 (OPPO CKB01) — Linux RFC

Private development queue for the embedded SDX55. The root repository
stores reviewable git-format-patch mailboxes and CI. Each replay creates
an independent Linux git repository with two MHI commits (or four DT
commits under `series/dt-qcom`). No worktrees, automatic submissions,
proprietary blobs or device dumps are needed in this repository.

| Directory under series | Base | Role |
| --- | --- | --- |
| mhi-next | mani/mhi mhi-next 2e0e254f0963 | Primary MHI/WWAN review queue (2 patches) |
| net-next | netdev/net-next main 52ea7895c537 | Networking integration (2 patches) |
| openwrt-6.18 | 6.18.68 after OpenWrt generic patches | USB hardware test build (2 patches) |
| dt-qcom | mani/mhi mhi-next 2e0e254f0963 | Native DT bindings and ARM64 DTS RFC (4 patches) |

Exact revisions are in [sources.env](sources.env). Refresh the upstream
refs before posting. Review on the primary tree and regenerate the other
queues after rebasing. Apply exactly one queue per tree.

See the [review and test record in Chinese](docs/review-zh.md) for the
hardware verification record, baseband reverse-engineering evidence, and
upstream review rationale.

## Review order (MHI 2-patch series)

1. **Defer recovery of supervised links to the platform (`no_auto_recovery`)**:
   - Hides sysfs `soc_reset` via `.is_visible` and turns `mhi_soc_reset()` into
     a no-op when `no_auto_recovery` is set.
   - Fails `mhi_async_power_up()` instead of issuing `MHI_STATE_RESET` if the
     endpoint is already in `SYS_ERR`.
   - Routes `mhi_pm_sys_err_handler()` (and `MHI_EE_RDDM` without `rddm_image`)
     directly to `status_cb(MHI_CB_SYS_ERROR)` without queuing
     `DEV_ST_TRANSITION_SYS_ERR`.
   - Reuses `mhi-pci-generic`'s existing `recovery_work` -> `mhi_power_down(cntrl, false)`
     + `mhi_unprepare_after_power_down()` path (which skips `MHICTRL.RESET` in
     `MHI_PM_LD_ERR_FATAL_DETECT` while cleanly tearing down IRQs, tasklets, and
     child devices), then returns before PCI restore/power-up/function reset.
   - Skips reset/re-init in `mhi_pci_reset_prepare()`/`mhi_pci_reset_done()` and
     returns `PCI_ERS_RESULT_DISCONNECT` in `mhi_pci_error_detected()`.
   - Leaves `mhi_pci_shutdown()` untouched (`mhi_power_down(true)` places SDX55
     into `RESET`/`READY`, where `D3hot` is accepted without `SYS_ERR`).

2. **Add OPPO CKB01 SDX55 support (`pci_generic`)**:
   - Extends `mhi_pci_dev_override` with a generic `mhi_pci_of_overrides[]`
     table matching `"oppo,ckb01"` + `17cb:0306 / 17cb:010c` so Foxconn and
     generic `qcom-sdx55m` systems remain untouched.
   - Reuses upstream's standard 6-ring `modem_qcom_v2_mhiv_config` (dropping
     the custom 14-slot table, `self_boot`, `defer_net_prepare`, `mhi_net`
     changes, and `fixed_msi`).
   - Uses `mru_default = 16384` (matching CKB01's 512 MiB RAM, 8192 B `IP_SW0`
     MTU, and 16 KiB QMAPv5 aggregation ceiling).
   - Guards `pm_runtime_allow()` in `mhi_pci_status_cb()` with `!mhi_pdev->no_m3`
     (also fixing `qcom-qdu100`), and separates system sleep/hibernation into
     a local `pci_generic.c` `no_suspend` flag.

The native Qualcomm DT binding and ARM64 DTS draft lives separately in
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

## CI and validation

- `mhi-next arm64 gcc` and `net-next arm64 clang` build baseline and per-commit
  affected objects with `W=1`, run `verify-series.py`, `tests/policy.py`,
  `checkpatch.pl --strict --no-signoff`, `get_maintainer.pl`, and Sparse (`C=2`),
  then compile `Image` (plus `allyesconfig`/`allmodconfig` objects on `net-next`).
- `CKB01 upstream USB initramfs` stages the 2 backport patches onto OpenWrt
  6.18.68, installs the upstream `ipq-wifi-oppo_ckb01` BDF + `ckb01-heartbeat`
  together with the Air 5 modem packages (`ckb01-modem`, `luci-app-ckb01-modem`,
  `ckb01-oem-tools`) for full live cellular/UI testing, validates the resulting
  FIT/DTB/initramfs, and packages the single-partition USB test image.

## Hardware validation record

- **2026-12-30 (`exp/6ring-qcom-v1`, Linux 6.18.68 on live OPPO CKB01)**:
  - PCIe Gen3 x1 link-up, GICv2m 8-vector MSI allocation (`bhi` + 6 event rings),
    and 6-ring `M0 / MISSION MODE` startup with zero kernel errors or resets.
  - `IP_SW0` (`mhi_swip0`, `169.254.10.1/24`) bidirectional `ckb01-hb` heartbeat
    (6,134 RX / 6,118 TX packets, 0 errors, `169.254.10.2` ping 1.8–3.1 ms).
  - `QMI` (ch 14/15) DMS/UIM/NAS/WDA/WDS and `IPCR`/QRTR (`qrtr://3`) DMS match.
  - `IP_HW0` (ch 100/101) + `rmnet_data0` + QMAPv5: 13.6 MB sustained HTTP
    download (1,615 QMAPv5 DL frames / 10,004 deaggregated IP packets, >12 full
    ring wraps, 0 errors/drops) and post-WDS `mhi_hwip0 down/up` bounce (5/5
    ping pass, confirming `defer_net_prepare` is unnecessary).

## Provenance and posting

OpenAI Codex and Antigravity helped refactor the downstream CKB01 patch into
minimal upstream commits, backports, tests, and CI. Preserve this disclosure
and add full test evidence in the cover letter. The human submitter must review
provenance, licensing, PM/lifetime semantics, and personally certify the DCO.
CI skips only the signoff requirement of checkpatch for these private drafts.
No email or PR is sent automatically.
