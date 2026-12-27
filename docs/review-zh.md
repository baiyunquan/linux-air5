# Air 5 Linux 驱动复核 · 2026-12-27（v3 更新）

**v2（Run `52037191508`）已完成首次冷启动实机验收；v3 已据此移除无响应的 `QMI1`（原第 4 封补丁及通道 16/17），精简为 4 封补丁并重新提交 CI 构建。** 内核开发基线见 [sources.env](../sources.env)。

## 2026-12-27 v2 实机冷启动验收与 v3 精简结论

- **构建 `52037191508`（`854aab3`）**：`mhi-next arm64 gcc`、`net-next arm64 clang`、`CKB01 upstream USB initramfs` 全部通过，无 `UNVALIDATED-FIT.txt`，FIT SHA-256 `049459235058c99bf351fbbb0917a2ab772f1dd1091221290b48127f26a275cf`。
- **实机首启验证（1 次冷启动，已插中国移动卡）**：
  - `mhi-pci-generic` 正确匹配 `ckb01-sdx55`，`mhi0` 进入 `PM state: M0 / MHI state: M0 / EE: MISSION MODE`；GICv2m 共享向量 MSI 5/6（IRQ 66/67）持续正常增长（`13763/13775` → `16730/16666`）。
  - `mhi_hwip0` 默认 `DOWN`，`lo` 在 `network reload` 后保留 `127.0.0.1/8` + `169.254.10.1/32`；`169.254.10.2` ping 4/4（avg 1.96 ms）；`QMI14` 与 `qrtr://3` 返回一致 DMS 版本。
  - 第 3 封（`mhi_net` 延迟启停）：`mhi_hwip0` UP/DOWN 切换零内核告警，不影响 `IP_SW0`。
  - **第 4 封（`QMI1` 16/17）实测结论**：独立直连 `/dev/wwan0qmi1` 发送 CTL `Allocate CID (dms)` 在 8s/10s/15s 下全部超时，MSI 3（IRQ 64）计数维持 `110` 零增长。v3 已按原定判据删除 `mhi_wwan_ctrl.c` 补丁并从 `ckb01_sdx55_channels` 剔除 `QMI1(16/17)`，保留 10 条有效通道与 14 个事件环槽位（slot 3 仍被 `DIAG(5)` 使用）。
  - 双频 Wi-Fi（树莓派 4B `wlan0` 辅助）：`ath11k` 双频 4x4 MIMO（PR `#226` 同源 BDF）正常，2.4G CH1 HE20（`-19 dBm`、`72.2 Mbit/s`）与 5G CH36 HE80（`-24 dBm`、`433.3 Mbit/s`）均通。
  - 官方工具双栈蜂窝与客户端转发：`QMAPv5` + `mux 128` + `tethered`（`IP_HW0` 100/101 `state: 0x2`）路由器 IPv4/IPv6 ping & DNS 均通；树莓派 4B 经 5G Wi-Fi 强制转发至 `rmnet_data0` ping 5/5（`ttl=46`）、HTTPS `200 OK`，出口 IP 与有线网口不同（`rmnet_data0` 累计 RX 1.70 MB / TX 554 KB，零错零丢包）；测试后已干净拆除并还原 WDA，`dmesg` 无错误/告警/reset。
- **原生 DT（交付物 C）**：已新增 [series/dt-qcom/](../series/dt-qcom/) 4 封 RFC 补丁与 [.github/workflows/dt.yml](../.github/workflows/dt.yml)，Run `52047993865` 中 `dt_binding_check` 与 `W=1 CHECK_DTBS=y qcom/ipq8074-oppo-ckb01.dtb` 均零告警通过。
- **v3 本地自检**：三套 4 封队列已同步更新，无 `mhi_wwan_ctrl.c` 改动；`verify-series.py`、`tests/policy.py`（0 失败）与 `checkpatch --strict --no-signoff`（0 错误 0 警告 0 checks）全部通过。

## 历史记录：上一轮构建（51976063230）

[运行 51976063230](https://github.com/baiyunquan/linux-air5/actions/runs/51976063230) 的两个 Linux arm64 Image 已生成。两边的 C=2 都报告 sparse 不可用或版本过旧，未执行预期的静态检查。新版从固定提交构建 Sparse，检查内核的 checker-valid.sh 结果和六个源文件各自的 CHECK 行，缺项时发出警告并保存记录。

[固件任务](https://github.com/baiyunquan/linux-air5/actions/runs/51976063230/job/160701581778) 开始时可用约 16 GB。17:59:19 UTC 并行构建先报告 OpenSSL 失败，五秒后 runner 报剩余 0 MB，随后 linux-firmware 失败。重试时 /tmp 创建失败，scan.awk 明确报 No space left on device，到 18:15 才出现 APK 主机构建规则缺失。干净副本能生成 APK 规则。磁盘耗尽有直接证据，原日志无法独立判定 OpenSSL 的首个内部错误。

本轮在 GitHub 托管的固件构建机上清理未使用的 SDK，启用 OpenWrt 的 CONFIG_AUTOREMOVE。构建前后记录空间与 inode。普通失败保留第一次日志，再执行单线程详细构建。空间耗尽时保留原错误并停止重试。验证告警仍允许上传原始 ITB、可生成的 IMG 和日志。

## 特殊机型如何匹配

| 先例 | Air 5 的取舍 |
| --- | --- |
| [Surface Pro 11 的 SDX65](https://lists.openwall.net/linux-kernel/2026/12/02/299) 结合 DMI 和 PCI 覆盖默认布局。[维护者讨论](https://lists.openwall.net/linux-kernel/2026/12/02/677) 提到纯 DT 系统的扩展。 | CKB01 与 Foxconn 连子系统 ID 都相同。保留整机 oppo,ckb01 和 17cb:0306 / 17cb:010c 双重匹配。向 MHI 树投稿时可用已有 mhi_pci_dev_override 统一 DMI 和 DT 的最终 PCI 判断。其余两个基线尚无相同结构。 |
| [Quectel RM500Q-AE](https://github.com/torvalds/linux/commit/f6985f512f82757f4aad13bad87039c9190b1466) 的子系统 ID 17cb:5002 足以区分设备。 | 借鉴按设备描述数据选择通道参数的方法。不能按 17cb:0306 全局替换 SDX55 配置。 |
| [QDU100 的 no_m3](https://lists.openwall.net/linux-kernel/2026/09/23/406) 描述端点对低功耗状态的支持。 | MHI 树还能单独转换主机 PM 状态。CKB01 目前直接拒绝 suspend，影响整机休眠。需要将平台心跳约束、端点 M3 能力与复位政策分别举证。 |

## 从旧版复现到本轮修改

[隔离测试](../tests/policy.py) 从回放后的源码提取函数与 PM 状态表，使用主机 C 编译器和 [PCI、寄存器及锁的替身](../tests/policy.c) 运行。旧版按原函数签名运行有六项断言失败。新版在三套源码上均为零失败。测试覆盖控制流程，不模拟真实并发、DMA、硬件中断或超时。

- 对禁止复位的控制器写入 soc_reset 时，旧版会报告成功并回调致命错误，停止健康定时器。新版返回 -EOPNOTSUPP，内核直接调用也不会把健康链路置为故障。
- SYS_ERR 进入 RDDM 且没有转储缓冲区时，旧版只到 SYS_ERR_DETECT。新版让该平台进入故障处理并停止健康定时器。通过 mhi_tryset_pm_state 在 pm_lock 内转换，避免迟到的回调覆盖已禁用的控制器。
- 旧版模拟只分到 8 个向量时，把全局事件表改成了单中断，再提供 16 个向量也无法恢复。新版按表中最高编号 9 推导最少 10 个向量，分配不足时让探测失败。普通 PCI 设备保留原有回退。这里固定的是表内索引，GICv2m 的实际 SPI 仍由 Linux 分配。硬件能否单中断工作尚未测定。
- 通过 mhi_pci_dev_info 传递启动、恢复、网络准备和 MSI 策略，取消 probe 对 CKB01 配置对象指针的特殊判断。其他配置默认关闭这些选项。

## 仍须验证

1. 原厂 291 设备树与本轮 12 条通道的名称、方向、队列深度、事件环及 14 个槽位的大小、合并时间、MSI、通道、突发模式、硬件和卸载标志逐项比对一致。QMI0 在 Linux 名为 QMI。原厂 ER5/7 由客户端处理，Linux 由核心处理。原厂 ER10/11 优先级为 0，Linux 核心固定为 1。原厂仅 CH100 声明 db-mode-switch，主线宏对 CH100/101 均启用。复测空闲后上下行、MSI 计数和开关网卡。历史 GICv2m 对照实验只能证明中断路由的作用，尚不足以证明所有槽位都不可简化。
2. 记录三次冷启动和三次暖启动的首次执行环境。当前非 AMSS 返回 -EAGAIN，PCI 不保证自动重试。若实测仍在 PBL/SBL，应在安全阶段引入有界等待。[驱动模型](https://docs.kernel.org/driver-api/driver-model/driver.html) 对注册子设备后返回 -EPROBE_DEFER 有明确限制。
3. 先确认 IP_SW0 双向心跳、管理 ping/RPC、QMI14 和 QRTR 的 DMS。此时 IP_HW0 保持关闭。QMI1 必须单独查询，若无法证明用途，优先从投稿系列移除第 4 个提交和对应通道。再测 WDA、rmnet、WDS 与双向流量。保留自动复位禁用，使用隔离环境测试故障。
4. 对注册失败、分配失败、反复开关、卸载和迟到的 RX 回调做 lockdep/KASAN 测试，并安排 Foxconn 机型回归。原生 Qualcomm DTS、绑定与 GICv2m 路由需单独评审。
5. 本地已完成两树逐提交 ARM64 W=1 对象编译和 Sparse。net-next 上 ARM64 Clang、x86_64 GCC 的 allyesconfig 与 allmodconfig 四组相关对象通过。6.18.68 按固定 OpenWrt 补丁顺序回放，联合编译 MHI、WWAN、GICv2m、DWC 和 IRQ 对象通过。使用内核通用 ARM64 defconfig 时出现 RFKILL=m 提示，源于 OpenWrt 280-rfkill-stubs.patch 将该项改成 bool。[netdev 要求](https://docs.kernel.org/process/maintainer-netdev.html) 的完整宽配置构建仍需补齐。
6. 三套队列 checkpatch --strict --no-signoff 通过。主线两树打开签署检查时只报缺少人工签署。投稿前需按[工具生成内容指引](https://docs.kernel.org/process/generated-content.html) 披露生成范围和实测证据，由本人复核来源、按 [DCO 要求](https://docs.kernel.org/process/coding-assistants.html) 签署。已生成 MHI、WWAN、netdev 收件人列表，未发邮件或 PR。
