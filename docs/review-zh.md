# Air 5 Linux 驱动复核 · 2026-12-30（v4 主线化 2 补丁精简版）

**基于 2026-12-30 实机冷启动验证（`exp/6ring-qcom-v1`）与 SDX55 基带反汇编证据，已将 2 补丁 6 环方案正式合入 `main`，并完成 5 项面向 LKML 审核的架构重构。** 内核开发基线见 [sources.env](../sources.env)。

## 2026-12-30 `exp/6ring-qcom-v1` 实机验证结论（Linux 6.18.68）

- **PCIe / GICv2m / 6 环 MHI**：`0000:01:00.0` (`17cb:0306` / `17cb:010c`) 准确命中 `ckb01-sdx55`；GICv2m 分配 8 路 MSI（IRQ 61 `bhi` + IRQ 62..67 6 个事件环）；`MHI_CFG: 0x2060080`（`NHWER=2, NER=6, NUMCH=128`）；直接以 `PM state: M0 / Device: Active / EE: MISSION MODE` 稳定运行，证明可彻底删除 `self_boot`、14 环自定义表和 `fixed_msi`。
- **控制面与监护心跳**：`IP_SW0`（ch 46/47，`mhi_swip0`）双向 `ckb01-hb` 心跳连续运行 11+ 分钟无重启（RX 6,134 / TX 6,118 包，0 错 0 丢，`ping 169.254.10.2` 1.80–3.09 ms）；`QMI`（ch 14/15）与 `IPCR`/QRTR（`qrtr://3`）均返回一致 MPSS 版本。
- **数据面压测与链路抖动（证明可删除 `defer_net_prepare`）**：
  - WDA `raw-ip + QMAPv5`（`ep-type=pcie, ep-iface-number=4`, `dl-max-datagrams=20`, `dl-datagram-max-size=16384`）+ `rmnet_data0`（`mux_id 128`）+ WDS 拨号成功。
  - 在 WDS 连通后执行 `ip link set mhi_hwip0 down && up` 链路抖动，随后 `ping -I rmnet_data0 223.5.5.5` 5/5 通过（37.5–45.2 ms），未触发 GSI CH 0 冻结。
  - 经 `rmnet_data0` 连续下载 **13,614,829 字节（~13.0 MiB）**（10.02 s，~10.9 Mbps）：`mhi_hwip0` RX `39 → 1,615` 帧（128 槽 Burst 下行环回绕 12+ 圈），`rmnet_data0` RX `40 → 10,004` 包，硬件 MSI IRQ 66/67 正常递增至 `2,996 / 1,432`，**全程 0 error / 0 drop**，无 RM500Q-AE 类 Burst 下行卡死现象；压测后拆除会话 `dmesg` 零告警。

## v4 面向 LKML 审核的 5 项重构

1. **移除新导出 API `mhi_report_fatal_error`，直接复用 `mhi_power_down(cntrl, false)`**：
   - `mhi_pm_sys_err_handler()`（及无 `rddm_image` 的 `MHI_EE_RDDM`）在 `no_auto_recovery` 下仅回调 `status_cb(MHI_CB_SYS_ERROR)`，不再入队 `DEV_ST_TRANSITION_SYS_ERR`；
   - `mhi_pci_status_cb()` 入队 `recovery_work`，复用主线既有的 `timer_delete` + `mhi_power_down(mhi_cntrl, false)`（`graceful=false` 切入 `MHI_PM_LD_ERR_FATAL_DETECT`，`mhi_pm_disable_transition()` 跳过 `MHICTRL.RESET`，同时干净停止所有 IRQ、tasklet 并注销子设备，不留僵尸网卡）+ `mhi_unprepare_after_power_down()`，随后提前返回，跳过 PCI restore / power-up / function reset；
   - `mhi_pci_error_detected()` 清理后直接返回 `PCI_ERS_RESULT_DISCONNECT`，`mhi_pci_reset_prepare()`/`mhi_pci_reset_done()` 跳过 `mhi_soc_reset()` 与重初始化；Patch 1 精简至 63 行且 `checkpatch --strict` 零错误零警告。
2. **电源管理与 `no_auto_recovery` 解耦**：
   - 在 `mhi_pci_status_cb(MHI_CB_EE_MISSION_MODE)` 补上 `if (!mhi_pdev->no_m3) pm_runtime_allow(&pdev->dev);`（一并修复主线 `qcom-qdu100` 遗漏，删去 `probe` 中多余的 `pm_runtime_forbid()`；若正式向 LKML 投稿时偏好独立 `Fixes:` 补丁，该 2 行可无痛单拆）；
   - 系统休眠/冬眠拦截拆为 `pci_generic.c` 内部局部标志 `no_suspend`（不污染 `include/linux/mhi.h`），依据基带反汇编实证：SDX55 在 MHI `M0` 下收 `D3hot` 会立刻进入 `SYS_ERR`，而进入 M3 或 freeze 会打断 `IP_SW0` 心跳触发看门狗整板掉电。
3. **以通用 `mhi_pci_of_overrides[]` 表取代单板硬编码 `if`**：
   - 沿用主线已为 Surface Pro 5G 建立的 `struct mhi_pci_dev_override`，紧邻 `mhi_pci_dmi_overrides[]` 增加 `mhi_pci_of_overrides[]`（`mhi-next`/`net-next` 使用 `of_machine_get_match_data()`，`openwrt-6.18` 回退循环 `of_machine_is_compatible()`）。
   - 若维护者更偏好按 PCIe 槽位挂 `&pcie0_port0` 子节点匹配 `pdev->dev.of_node`，Cover Letter 中已说明可切换（权衡点为需额外引入 PCI MHI DT binding）。
4. **sysfs `soc_reset` 使用 `.is_visible` 隐藏**：
   - 在 `init.c` 中用带 `.is_visible = mhi_dev_is_visible` 的 `mhi_dev_group` + `__ATTRIBUTE_GROUPS(mhi_dev)` 在 `no_auto_recovery` 时隐藏 `soc_reset`，同时保留 `mhi_soc_reset()` 的 2 行内核态安全防线。
5. **`mhi_pci_shutdown()` 确认无需绕过 + Commit Message 完备举证**：
   - 核对 SDX55 `mhi_sm_pcie_event_manager` 后确认 `RESET(0)` / `READY(1)` 均允许 `D3hot`，因此主线 `mhi_pci_shutdown()`（`mhi_power_down(true)` 后进 `D3hot`）天然安全；
   - Commit Message 预先说明了撞 ID 原因（`17cb:0306 / 17cb:010c`）、`mru_default = 16384` 取值依据（512 MiB 路由、`IP_SW0` 8192 B MTU、16 KiB QMAPv5）及不复用 `mhi_qcom_sdx55_info` 的理由。

## CI 固件实测集成

- `CKB01 upstream USB initramfs` 任务在保留主线 `ipq-wifi-oppo_ckb01` BDF 与 `ckb01-heartbeat`（双向 `ckb01-hb`）的同时，从固定 `BUILDER_SHA` 同步构建 `ckb01-modem`、`luci-app-ckb01-modem` 与 `ckb01-oem-tools`（移除 `ckb01-modem` 中与 `ckb01-heartbeat` 冲突的重复 init 脚本）并注入 `cellular` 接口默认配置，便于开机直接完成 LuCI 蜂窝控制台、自动拨号、5G/LTE 信号与 DIAG 完整实测。

## 历史验证与待办

- **原生 DT（交付物 C）**：[series/dt-qcom/](../series/dt-qcom/) 4 封 RFC 补丁与 [.github/workflows/dt.yml](../.github/workflows/dt.yml) 已在 Run `52047993865` 中通过 `dt_binding_check` 与 `W=1 CHECK_DTBS=y`。
- **正式投稿前仍需补齐**：额外 2 次冷启动与 3 次暖启动首次 EE 记录、lockdep/KASAN 生命周期验证、非 CKB01 Foxconn 回归确认，以及提交人亲自复核 DCO 签署。
