# Air 5 Linux 驱动复核 · 2026-12-30（v5 主线化 3+5 补丁版）

**基于 v4 复核意见、2026-12-30 实机冷启动验证与 SDX55 基带反汇编证据，已将 MHI 队列重构为逻辑更清晰、并发与 DMA 生命周期封闭的 3 封补丁（v5），并将原生 Qualcomm DT 队列升级为 5 封补丁（新增 `LED_FUNCTION_SIM` 并对齐上游 DTS 规范）。** 内核开发基线见 [sources.env](../sources.env)。

## v4 → v5 核心修复与架构升级

### 交付物 A：MHI 3 封独立可编译/可二分补丁（`series/{mhi-next,net-next,openwrt-6.18}/`）

1. **Patch 1/3 — `bus: mhi: host: Support platform-managed recovery`**：
   - 将 `no_auto_recovery` 重命名为语义更精确的 `platform_managed_recovery`（在 kernel-doc 中写清平台接管故障恢复与复位、主机负责停机、正常解绑与 `pci_driver.shutdown` 仍按常规执行）。
   - **修复原子上下文睡眠隐患**：`mhi_ctrl_ev_task()`（softirq/tasklet）也能进入 `mhi_pm_sys_err_handler()`，因此将 `mhi_pci_status_cb()` 平台故障分支收敛为原子安全的 `mhi_pci_handle_platform_fault()`（仅 `test_and_set_bit(MHI_PCI_DEV_FAULT)` + 报错 + `queue_work()`），把 `pm_runtime_forbid()` 移至可睡眠的 `mhi_pci_platform_fault_cleanup()`（且在获取 `state_lock` 之外调用，避免锁序耦合）。
   - **封闭 probe / fault / remove 并发窗口**：引入 `mhi_pdev->state_lock` 串行化启动与停机（锁序严格为 `state_lock -> pm_mutex`）：`mhi_pci_probe()` 持锁完成 `mhi_async_power_up()`、`set_bit(STARTED)` 与仅在 `!MHI_PCI_DEV_FAULT` 时挂定时器；`err_unprepare` 与 `mhi_pci_remove()` 在持锁停机前调用 `disable_work_sync(&mhi_pdev->recovery_work)` 永久阻止晚到回调再入队；`health_check()` 在 `MHI_PCI_DEV_FAULT` 置位后立即退出。
   - **释放 DMA 内存前显式隔离总线主控**：在 `mhi_pci_platform_fault_cleanup()` 调用非优雅 `mhi_power_down(mhi_cntrl, false)` 与 `mhi_unprepare_after_power_down()` 前，对未断链设备先调用 `pci_clear_master(pdev)` 撤销 PCIe Bus Master DMA，避免跳过 `MHICTRL.RESET` 时端点继续访问已释放的环形缓冲。
   - **消除 PBL/EDL/PTHRU 重复回调与日志矛盾**：`mhi_intvec_threaded_handler()` 在 `platform_managed_recovery` 下对 `PBL`/`EDL`/`PTHRU` 跳过二次 `mhi_pm_sys_err_handler()`，同时保留配置了 `rddm_image` 时的 RDDM 转储路径；删除 `/* Nothing to do for now */`，`recovery_work` 在平台接管分支直接调用 `mhi_pci_platform_fault_cleanup()` 而不再打印 `"device recovery started"`。
   - **同步更新稳定 ABI**：同封更新 `Documentation/ABI/stable/sysfs-bus-mhi` 说明 `soc_reset` 在平台接管恢复控制器上不创建（不影响既有控制器）。

2. **Patch 2/3 — `bus: mhi: host: pci_generic: Support disabling system sleep`**：
   - 独立拆出 `pci_generic.c` 局部标志 `no_system_sleep`（区分系统睡眠、运行时 PM 与关机），在 `mhi_pci_suspend()` 与 `mhi_pci_freeze()`（同时对应冬眠 `dev_pm_ops.poweroff`）返回 `-EOPNOTSUPP`，不影响 `pci_driver.shutdown`。
   - **回退 v4 对 `MHI_CB_EE_MISSION_MODE` `pm_runtime_allow()` 的跨设备改动**：保留主线对 `qcom-qdu100` 及其他 `no_m3` 设备的原有运行时 PM 行为，避免在缺乏跨设备实测时引入行为回归。

3. **Patch 3/3 — `bus: mhi: host: pci_generic: Add OPPO CKB01 SDX55 support`**：
   - 对齐 `pci_generic.c` 局部命名规范：`mhi_oppo_ckb01_info`、`mhi_oppo_ckb01_override_ids`、`mhi_oppo_ckb01_override`、`mhi_pci_of_overrides[]`（保留 `.name = "ckb01-sdx55"` 与 `"oppo,ckb01"`）。
   - 提取清晰的 `mhi_pci_get_dev_info()` 辅助函数：先尝试 DMI+PCI 覆盖，未同时命中时继续尝试 OF+PCI 覆盖，最后回退原 PCI ID 表（防止 DMI 命中但 PCI 不符时遮挡 OF 覆盖）。
   - 精简提交说明：明确 `IPQ8072A` 平台、`17cb:0306 / 17cb:010c` 在 `mhi_pci_id_table[]` 中先命中 `mhi_foxconn_sdx55_info` 导致缺少 QMI/IP_SW0、以及 `mru_default = 16384` 对应 16 KiB QMAPv5 聚合上限。

### 交付物 C：Qualcomm 原生 DT 5 封补丁（`series/dt-qcom/`）

1. `0001`: `dt-bindings: leds: common: Add LED_FUNCTION_SIM`（新增 `#define LED_FUNCTION_SIM "sim"`，抄送 LED 维护者）。
2. `0002`: `dt-bindings: vendor-prefixes: Add OPPO`。
3. `0003`: `dt-bindings: arm: qcom: Document OPPO CKB01`。
4. `0004`: `arm64: dts: qcom: ipq8074: Label the GICv2m frame`。
5. `0005`: `arm64: dts: qcom: Add OPPO CKB01 board support`：改用 `function = LED_FUNCTION_SIM`、删除未引用标签 `phy8:`/`phy9:`、重命名 `pcie0_wake_state` / `mdio_default_state`、有其他属性的节点在末尾 `status = "okay";` 前补空行、补全 `Copyright` 与 `model = "OPPO CKB01 (SoftBank Air Terminal 5)"`、并在提交说明中如实列明 `msi-map` RID 范围、USB 供电轨与原生 DTB 尚未实机启动等 RFC 待核事项。

## 测试与验证升级

- `tests/policy.py` & `tests/policy.c`：改为提取内核真实的 `MHI_REG_ACCESS_VALID` 宏，覆盖 POR 启动期早发故障、启动失败回退、原子上下文禁睡断言、PBL/EDL/PTHRU 单次通知与重复中断去重、带/不带 `rddm_image` 的 RDDM、释放前 `pci_clear_master()`、静默断链 `health_check()`、`mhi_pci_remove()` 的 `disable_work_sync()` 永久关停、PCI AER/reset 回调、`no_system_sleep` 与 6 环 MSI 分配。
- `scripts/verify-series.py`：改为提取并编译运行三棵树中真实的 `mhi_pci_get_dev_info()` 与 `mhi_oppo_ckb01_info`，覆盖 DMI 命中+PCI 命中、DMI 命中+PCI 不符回落至 OF 命中、32 种 OF/PCI 组合及 Foxconn 回退，并验证 Patch 1/2 三树一致与 5 封 `dt-qcom`。

## 实机验证记录（OpenWrt Linux 6.18.68 回移，按版本分开记录）

- **2026-12-30 `exp/6ring-qcom-v1`（`2d59c98`，手动拨号验证）**：6 环 `M0 / MISSION MODE`、8 路 GICv2m MSI、`IP_SW0` 双向 `ckb01-hb` 心跳连续运行 11+ 分钟（RX 6,134 / TX 6,118，0 错 0 丢）、WDS 连通后执行 `ip link set mhi_hwip0 down && up` 链路抖动仍 5/5 连通、13,614,829 字节下载耗时 `10.02 s`（~10.9 Mbps，0 error / 0 drop）。
- **2026-12-30 v4 主分支（Run `52699398062` / `f467fb2`，含 `ckb01-modem`/`luci-app-ckb01-modem`/`ckb01-oem-tools`）**：`mhi_pci_of_overrides` 命中 `ckb01-sdx55`、`.is_visible` 隐藏 `soc_reset`、双向心跳 + OEM RPC + 6 环 `DIAG(4/5)` EFS HELLO（`bad_crc=0`）+ 5G NR SA n41 自动双栈、`13,614,829` 字节短时下载耗时 `2.11 s`（~51.6 Mbps，0 error / 0 drop）、`ifdown/ifup cellular` 1 秒恢复双栈。
- **尚未实机验证范围**：v5 固件待新 CI 构建完成上板回归；原生上游内核与 `ipq8074-oppo-ckb01.dtb`（`msi-map`）实机启动、lockdep/DEBUG_ATOMIC_SLEEP/KASAN 实核回归、额外 2 次冷启动 + 3 次暖启动 + 无卡 + 拔盘回退 + 原厂未改监护进程下的心跳验证、以及 `CONFIG_SUSPEND`/`HIBERNATION` 运行期路径均待补齐。
