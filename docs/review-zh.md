# Air 5 Linux 驱动复核 · 2026-12-30（v6 减法精简 2+5 补丁版）

**在 v5 二次复核后执行减法收敛：撤下路由器上不可达且未经实测的 `no_system_sleep`，去掉仅覆盖部分路径的 `state_lock` 改用轻量位操作+屏障重调度，合并重复停机代码与日志，并修正 Patch 2 注释位置与 DT 0005 提交说明。** 内核开发基线见 [sources.env](../sources.env)。

## v5 → v6 减法精简与缺陷修正

### 交付物 A：MHI 回归 2 封极简补丁（`series/{mhi-next,net-next,openwrt-6.18}/`）

1. **Patch 1/2 — `bus: mhi: host: Support platform-managed recovery`**：
   - **保留 v5 全部实质收益**：`platform_managed_recovery` 命名与 `Documentation/ABI/stable/sysfs-bus-mhi` 同步更新；`status_cb` 原子安全（`MHI_PCI_DEV_FAULT` + `queue_work()`，把 `pm_runtime_forbid()` 留在可睡眠 worker）；`PBL`/`EDL`/`PTHRU` 单次通知且保留有 `rddm_image` 时的 RDDM 转储；释放内存前对未断链设备先调 `pci_clear_master()`；`remove()` 与 probe `err_unprepare` 使用 `disable_work_sync()`；回退 v4 对 `no_m3` 的 `pm_runtime_allow()` 改动。
   - **去掉半覆盖的 `state_lock`**：在 `mhi_pci_probe()` 置位 `MHI_PCI_DEV_STARTED` 后加 `smp_mb__after_atomic()`，若已置 `MHI_PCI_DEV_FAULT` 则补一次 `queue_work()` 并跳过 `mod_timer()`；完全不引入额外互斥锁、不改变其他设备的锁语义。
   - **去重与精简**：将 `reset_prepare` / `error_detected` 中重复的 3 行合为 `mhi_pci_platform_stop()`；一次故障仅打印一条 `dev_err("MHI stopped, platform recovery required\n")`；Commit Message 精简至聚焦“为什么”。

2. **撤下 `no_system_sleep`**：
   - OpenWrt 禁用 `CONFIG_SUSPEND`/`CONFIG_HIBERNATION`，该路径在 CKB01 无法实测且会阻断整机挂起；改在 Cover Letter 中作为已知硬件限制说明（SDX55 在 M0 下收 `D3hot` 会进 `SYS_ERR` 且依赖 `IP_SW0` 心跳）。

3. **Patch 2/2 — `bus: mhi: host: pci_generic: Add OPPO CKB01 SDX55 support`**：
   - 修正 `mhi_oppo_ckb01_info` 位置，放回 `/* Keep the list sorted based on the PID... */` 注释之前，确保该注释紧贴 `mhi_pci_id_table[]`。
   - 保留 `mhi_oppo_ckb01_*` 命名、`mhi_pci_of_overrides[]` 与 `mhi_pci_get_dev_info()`（DMI+PCI → OF+PCI → 原表回退）。

### 交付物 C：Qualcomm 原生 DT 5 封补丁（`series/dt-qcom/`）

- 保留 `0001` `LED_FUNCTION_SIM`、`0002` OPPO vendor prefix、`0003` `arm/qcom.yaml`、`0004` `v2m0:` 标签与 `0005` `ipq8074-oppo-ckb01.dts` 全部改进。
- 修正 `0005` 提交说明：移除不适合进入永久 git 历史的 `RFC status and open hardware checks` 段落（改在投稿时写于 `---` 下方或 Cover Letter），并将授权表述简化为 `Based on the author's OpenWrt DTS.`。

## 实机验证记录与待核项（OpenWrt Linux 6.18.68）

- **2026-12-30 v6 / v6.1 主分支（Run `52739512193` & `52739512299` / `b59eb99` + v6.1 `.name` 统一为 `oppo-ckb01`，双 CI 全绿 + 4 小时 17 分钟连续实机验收）**：
  - 连续运行 **4 小时 17 分钟**（`load 0.00`），`dmesg` 零 MHI/PCIe/QRTR/rmnet 报错；`mhi_pci_get_dev_info()` 命中 CKB01 覆盖项（实机运行镜为改名前 `ckb01-sdx55`，v6.1 仅非功能性统一为 `oppo-ckb01` 并补充 `disable_work_sync()` 提交说明）；`soc_reset` 完全隐藏。
  - **运行时 PM 关键实证**：`lspci -vvv -s 01:00.0` 证实端点宣称 `PME(D0+, D3hot+, D3cold+)`（即 `pci_pme_capable(pdev, PCI_D3hot)` 为真，必须设 `no_m3 = true` 才能阻止 `mhi_pci_probe()` 开启 autosuspend）；回退 `pm_runtime_allow()` 跨设备改动后，`0000:01:00.0` 在 `control = auto` 下保持 `runtime_status = active`，`runtime_active_time = 15,469,479 ms`、`runtime_suspended_time = 0 ms`，`ASPM Disabled`、`PCI-PM_L1.1-/L1.2-`。
  - **GICv2m MSI 实证**：`GICv2m: range[mem 0x0b00a000-0x0b00affc], SPI[448:479]`，`01:00.0` MSI `Count=8/32`、`Address=0x0b00a040`、`Data=0x01c8`、`Masking=ffffff80`；根端口 `IRQ 19`（`PCIe PME, aerdrv`）与 `IRQ 61–67`（`bhi` + 6 路 MHI 事件环）全部活跃；`mhi_swip0` 双向心跳累计 **RX `138,187` 包（8.36 MB）/ TX `144,426` 包（6.71 MB），0 error / 0 drop**（`ping 169.254.10.2` `1.35–1.62 ms`）；`ckb01-oem exec`、`DIAG(4/5)` EFS HELLO（`bad_crc=0`，IRQ 63 `828 → 832`）与 `QMI14`/`qrtr://3` DMS 均正常。
  - 蜂窝双栈 IPv4/IPv6（LTE B8，RSRP `-93 dBm`，SNR `7.2 dB`）0% 丢包；累计 `mhi_hwip0` RX **`32,052` 帧** / `rmnet_data0` RX **`83,114` 包**（含 5 秒下载 `+581` 帧 / `+3,340` 包），全程 0 error / 0 drop；`ifdown/ifup cellular` **1 秒恢复双栈在线**；5 GHz HE160、千兆 `lan`/`wan` 与 11 颗 LED 均正常。
- **2026-12-30 `exp/6ring-qcom-v1`（`2d59c98`）**：6 环 `M0 / MISSION MODE`、8 路 GICv2m MSI、`IP_SW0` 双向 `ckb01-hb` 心跳连续运行 11+ 分钟、WDS 后 `ip link set mhi_hwip0 down && up` 5/5 连通、13,614,829 字节下载 `10.02 s`（0 error / 0 drop）。
- **2026-12-30 v4 主分支（Run `52699398062` / `f467fb2`）**：5G NR SA n41 自动双栈、`13,614,829` 字节下载 `2.11 s`（~51.6 Mbps，0 error / 0 drop）、`ifdown/ifup cellular` 1 秒恢复。
- **投稿前待补齐（已写入本地 Cover Letter 草稿）**：额外 2 次冷启动 + 3 次暖启动 + 无卡 + 拔盘回退 + 原厂未改监护进程心跳证据、`LOCKDEP`/`DEBUG_ATOMIC_SLEEP`/`KASAN` 实核回归、原生上游内核 + `ipq8074-oppo-ckb01.dtb`（`msi-map`）实机启动、以及 USB PHY 供电轨 / GPIO59 上下拉 / `button-level` 硬件确认。
