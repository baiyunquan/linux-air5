# SoftBank Air Terminal 5 (OPPO CKB01) — Linux RFC

Private development queue for the embedded SDX55. The root repository
stores reviewable git-format-patch mailboxes and CI. Each replay creates
an independent Linux git repository with two MHI commits (or five DT
commits under `series/dt-qcom`). No worktrees, automatic submissions,
proprietary blobs or device dumps are needed in this repository.

| Directory under series | Base | Role |
| --- | --- | --- |
| mhi-next | mani/mhi mhi-next 2e0e254f0963 | Primary MHI/WWAN review queue (2 patches) |
| net-next | netdev/net-next main 52ea7895c537 | Networking integration (2 patches) |
| openwrt-6.18 | 6.18.68 after OpenWrt generic patches | USB hardware test build (2 patches) |
| dt-qcom | mani/mhi mhi-next 2e0e254f0963 | Native DT bindings and ARM64 DTS RFC (5 patches) |

Exact revisions are in [sources.env](sources.env). Refresh the upstream
refs before posting (including rebasing `dt-qcom` onto the target
Qualcomm `for-next` tree). Review on the primary tree and regenerate the
other queues after rebasing. Apply exactly one queue per tree.

See the [review and test record in Chinese](docs/review-zh.md) for the
hardware verification record, baseband reverse-engineering evidence, and
upstream review rationale.

## Review order (MHI 2-patch series, v6)

1. **Support platform-managed recovery (`platform_managed_recovery`)**:
   - Hides sysfs `soc_reset` via `.is_visible`, updates
     `Documentation/ABI/stable/sysfs-bus-mhi`, and retains an in-kernel
     no-op guard in `mhi_soc_reset()`.
   - Fails `mhi_async_power_up()` with `-EIO` instead of writing
     `MHI_STATE_RESET` if the endpoint is already in `SYS_ERR`.
   - Routes `SYS_ERR` (and `MHI_EE_RDDM` when `rddm_image` is not set)
     directly to `status_cb(MHI_CB_SYS_ERROR)` without queuing
     `DEV_ST_TRANSITION_SYS_ERR`, avoids duplicate `SYS_ERROR` after
     `MHI_CB_FATAL_ERROR` in `PBL`/`EDL`/`PTHRU`, and preserves RDDM dump
     handling when `rddm_image` is configured.
   - Keeps `mhi_pci_status_cb()` atomic-safe (`MHI_PCI_DEV_FAULT` +
     `queue_work()` without calling `pm_runtime_forbid()` in IRQ/tasklet
     context), orders `MHI_PCI_DEV_STARTED` against `MHI_PCI_DEV_FAULT`
     with `smp_mb__after_atomic()` and re-queues cleanup if a fault
     arrived during power-up, revokes bus mastering via
     `pci_clear_master()` on connected links before
     `mhi_power_down(false)` + `mhi_unprepare_after_power_down()`, and
     uses `disable_work_sync()` on unbind and probe error unwind.
   - Stops MHI via a shared `mhi_pci_platform_stop()` helper in
     `mhi_pci_reset_prepare()` and `mhi_pci_error_detected()`, skipping
     driver-initiated `mhi_soc_reset()` / re-init, while leaving normal
     unbind, `pci_driver.shutdown`, and existing `no_m3` runtime PM
     behavior untouched.

2. **Add OPPO CKB01 SDX55 support (`mhi_oppo_ckb01_info`)**:
   - Reuses `struct mhi_pci_dev_override` with `mhi_pci_of_overrides[]`
     and `mhi_pci_get_dev_info()` (trying DMI+PCI first, then OF+PCI,
     then the PCI ID table fallback) so `oppo,ckb01` + `17cb:0306 /
     17cb:010c` selects `modem_qcom_v2_mhiv_config` without affecting
     Foxconn or generic `qcom-sdx55m` systems.
   - Configures `mru_default = 16384` (matching CKB01's 16 KiB QMAPv5
     aggregation ceiling and 8192-byte `IP_SW0` MTU), `no_m3 = true`,
     and `platform_managed_recovery = true`.
   - Known limitation for the cover letter: system suspend/hibernation is
     not supported on this router CPE (the SDX55 enters `SYS_ERR` on
     `D3hot` in M0 and supervises the host over `IP_SW0`); this is
     intentionally omitted from the driver series rather than adding an
     untested system-sleep quirk.

The native Qualcomm DT binding and ARM64 DTS draft lives separately in
`series/dt-qcom` (`LED_FUNCTION_SIM`, `vendor-prefixes.yaml`,
`arm/qcom.yaml`, `ipq8074.dtsi` `v2m0` label, and
`ipq8074-oppo-ckb01.dts`), validated by `.github/workflows/dt.yml` with
`dt_binding_check` and `CHECK_DTBS=y`.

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

- `mhi-next arm64 gcc` and `net-next arm64 clang` build baseline and each
  commit independently with `W=1`, run `verify-series.py`,
  `tests/policy.py`, `checkpatch.pl --strict --no-signoff`,
  `get_maintainer.pl`, and Sparse (`C=2`), then compile `Image` (plus
  `allyesconfig`/`allmodconfig` objects on `net-next`).
- `CKB01 upstream USB initramfs` stages the 2 backport patches onto
  OpenWrt 6.18.68, installs the upstream `ipq-wifi-oppo_ckb01` BDF +
  `ckb01-heartbeat` together with the Air 5 modem packages
  (`ckb01-modem`, `luci-app-ckb01-modem`, `ckb01-oem-tools`) for full
  live cellular/UI testing, validates the resulting FIT/DTB/initramfs,
  and packages the single-partition USB test image.

## Hardware validation record and RFC cover-letter notes

- **2026-12-30 (`exp/6ring-qcom-v1` and v4 `f467fb2`, OpenWrt Linux 6.18.68 on live OPPO CKB01)**:
  - PCIe Gen3 x1 link-up, GICv2m 8-vector MSI allocation (`bhi` + 6 event
    rings), and 6-ring `M0 / MISSION MODE` startup with zero kernel
    errors or resets.
  - `IP_SW0` (`mhi_swip0`, `169.254.10.1/24`) bidirectional `ckb01-hb`
    heartbeat, `ckb01-oem` RPC, `QMI` (ch 14/15) and `IPCR`/QRTR
    (`qrtr://3`) DMS match, and `DIAG` (ch 4/5, ER 1) EFS HELLO.
  - `IP_HW0` (ch 100/101) + `rmnet_data0` + QMAPv5: 13.6 MB downloads on
    `exp/6ring-qcom-v1` (10.02 s, plus post-WDS `mhi_hwip0 down/up`
    bounce) and v4 `f467fb2` (2.11 s / ~51.6 Mbps on 5G NR SA n41, plus
    `ifdown/ifup cellular` 1 s reconnect), 0 errors/drops.
- **Open RFC items (put below `---` or in the cover letter when posting)**:
  - Native upstream kernel boot with `ipq8074-oppo-ckb01.dtb` (`msi-map`,
    serial console, USB, PCIe enumeration, GICv2m IRQ allocation, and
    mainline MDIO PHY probe).
  - Hardware confirmation of USB PHY power rails (currently fixed
    `always-on`/`boot-on` regulators), GPIO59 `pcie0_wake` pull direction
    (`bias-pull-up` vs `bias-pull-down` in factory FDT), and `button-level`
    idle pull-up/debounce.
  - System suspend/hibernation unsupported on CKB01 (known limitation).

## Provenance and posting

OpenAI Codex and Antigravity helped refactor the downstream CKB01 patch
into minimal upstream commits, backports, tests, and CI. Preserve this
disclosure and add full test evidence in the cover letter. The human
submitter must review provenance, licensing, PM/lifetime semantics, and
personally certify the DCO. CI skips only the signoff requirement of
checkpatch for these private drafts. No email or PR is sent automatically.
