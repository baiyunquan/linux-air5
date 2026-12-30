#!/usr/bin/env python3
"""Verify patch parity and compile-test real override matching & profile fields."""
import re
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]


def patch_lines(path: Path):
    return [s for s in path.read_text().splitlines()
            if s.startswith(('+', '-')) and not s.startswith(('+++', '---'))]


def added_code(path: Path):
    return '\n'.join(s[1:] for s in patch_lines(path) if s.startswith('+'))


def series(tree: str):
    patches = sorted((root / 'series' / tree).glob('*.patch'))
    assert [p.name[:4] for p in patches] == ['0001', '0002', '0003'], (
        f'{tree}: expected 3 patches, got {[p.name for p in patches]}')
    return patches


# 1. Verify Patch 1 & Patch 2 parity across all three MHI queues.
mhi_patches = series('mhi-next')
for target in ('net-next', 'openwrt-6.18'):
    t_patches = series(target)
    assert patch_lines(t_patches[0]) == patch_lines(mhi_patches[0]), (
        f'{target}: patch 1 changed lines differ from mhi-next')
    assert patch_lines(t_patches[1]) == patch_lines(mhi_patches[1]), (
        f'{target}: patch 2 changed lines differ from mhi-next')

# Verify Patch 1 updates stable sysfs ABI alongside soc_reset visibility.
assert 'Documentation/ABI/stable/sysfs-bus-mhi' in mhi_patches[0].read_text()

# 2. Extract and compile-execute the real profile, override table, and
#    mhi_pci_get_dev_info() helper from Patch 3 of every tree.
for tree in ('mhi-next', 'net-next', 'openwrt-6.18'):
    p3 = series(tree)[2]
    board = added_code(p3)
    profile = re.search(
        r'static const struct mhi_pci_dev_info mhi_oppo_ckb01_info = \{.*?\n\};',
        board, re.S)[0]
    ids = re.search(
        r'static const struct pci_device_id mhi_oppo_ckb01_override_ids\[\] = \{.*?\n\};',
        board, re.S)[0]
    ovr = re.search(
        r'static const struct mhi_pci_dev_override mhi_oppo_ckb01_override = \{.*?\n\};',
        board, re.S)[0]
    tbl = re.search(
        r'static const struct of_device_id mhi_pci_of_overrides\[\] = \{.*?\n\};',
        board, re.S)[0]
    helper = re.search(
        r'static const struct mhi_pci_dev_info \*\nmhi_pci_get_dev_info\(.*?\n\}',
        board, re.S)[0]

    has_dmi = 'dmi_first_match' in helper
    test_src = f'''
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>

#define PCI_VENDOR_ID_QCOM 0x17cb
#define MHI_PCI_DEFAULT_BAR_NUM 0
#define PCI_DEVICE_SUB(v, d, sv, sd) v, d, sv, sd

typedef unsigned long kernel_ulong_t;

struct pci_device_id {{
	unsigned int v, d, sv, sd;
	kernel_ulong_t driver_data;
}};
struct pci_dev {{
	unsigned int v, d, sv, sd;
}};
struct mhi_controller_config {{ int tag; }};
struct mhi_pci_dev_info {{
	const struct mhi_controller_config *config;
	const char *name;
	const char *fw;
	const char *edl;
	bool edl_trigger;
	unsigned int bar_num;
	unsigned int dma_data_width;
	unsigned int mru_default;
	bool no_m3;
	bool no_system_sleep;
	bool platform_managed_recovery;
}};
struct mhi_pci_dev_override {{
	const struct pci_device_id *ids;
	const struct mhi_pci_dev_info *info;
}};
struct of_device_id {{
	char compatible[64];
	const void *data;
}};
struct dmi_system_id {{
	const char *sku;
	void *driver_data;
}};

static const struct mhi_controller_config modem_qcom_v2_mhiv_config = {{ 6 }};
static const struct mhi_pci_dev_info mhi_foxconn_sdx55_info = {{ .name = "foxconn-sdx55" }};
static const struct mhi_pci_dev_info mhi_qcom_sdx65_mbim_info = {{ .name = "qcom-sdx65-mbim" }};

static const struct pci_device_id mhi_qcom_sdx65_mbim_override_ids[] = {{
	{{ PCI_DEVICE_SUB(PCI_VENDOR_ID_QCOM, 0x0308, PCI_VENDOR_ID_QCOM, 0x0308) }},
	{{}}
}};
static const struct mhi_pci_dev_override mhi_qcom_sdx65_mbim_override = {{
	.ids = mhi_qcom_sdx65_mbim_override_ids,
	.info = &mhi_qcom_sdx65_mbim_info,
}};
static const struct dmi_system_id mhi_pci_dmi_overrides[] = {{
	{{ .sku = "surface-pro-11", .driver_data = (void *)&mhi_qcom_sdx65_mbim_override }},
	{{}}
}};

static const char *cur_dmi_sku;
static const char *cur_of_machine;

static const struct pci_device_id *
pci_match_id(const struct pci_device_id *ids, const struct pci_dev *pdev)
{{
	for (; ids->v; ids++) {{
		if (ids->v == pdev->v && ids->d == pdev->d &&
		    ids->sv == pdev->sv && ids->sd == pdev->sd)
			return ids;
	}}
	return NULL;
}}

static const struct dmi_system_id *
dmi_first_match(const struct dmi_system_id *list)
{{
	if (!cur_dmi_sku)
		return NULL;
	for (; list->sku; list++) {{
		if (!strcmp(cur_dmi_sku, list->sku))
			return list;
	}}
	return NULL;
}}

static bool of_machine_is_compatible(const char *compat)
{{
	return cur_of_machine && !strcmp(cur_of_machine, compat);
}}

static const void *
of_machine_get_match_data(const struct of_device_id *matches)
{{
	for (; matches->compatible[0]; matches++) {{
		if (of_machine_is_compatible(matches->compatible))
			return matches->data;
	}}
	return NULL;
}}

{profile}
{ids}
{ovr}
{tbl}
{helper}

int main(void)
{{
	/* Verify OPPO CKB01 profile semantics */
	assert(!strcmp(mhi_oppo_ckb01_info.name, "ckb01-sdx55"));
	assert(mhi_oppo_ckb01_info.config == &modem_qcom_v2_mhiv_config);
	assert(mhi_oppo_ckb01_info.bar_num == MHI_PCI_DEFAULT_BAR_NUM);
	assert(mhi_oppo_ckb01_info.dma_data_width == 32);
	assert(mhi_oppo_ckb01_info.mru_default == 16384);
	assert(mhi_oppo_ckb01_info.no_m3);
	assert(mhi_oppo_ckb01_info.no_system_sleep);
	assert(mhi_oppo_ckb01_info.platform_managed_recovery);
	assert(!mhi_oppo_ckb01_info.fw && !mhi_oppo_ckb01_info.edl && !mhi_oppo_ckb01_info.edl_trigger);

	/* All 32 OF compatible + PCI VID/PID/SubVID/SubPID combinations */
	struct pci_device_id foxconn_entry = {{
		.driver_data = (kernel_ulong_t)&mhi_foxconn_sdx55_info,
	}};
	cur_dmi_sku = NULL;
	for (int mask = 0; mask < 32; mask++) {{
		cur_of_machine = (mask & 1) ? "other,board" : "oppo,ckb01";
		struct pci_dev dev = {{
			0x17cb ^ (mask & 2), 0x0306 ^ (mask & 4),
			0x17cb ^ (mask & 8), 0x010c ^ (mask & 16),
		}};
		const struct mhi_pci_dev_info *info = mhi_pci_get_dev_info(&dev, &foxconn_entry);
		assert(info == (mask ? &mhi_foxconn_sdx55_info : &mhi_oppo_ckb01_info));
	}}

	/* Exercise DMI + PCI precedence and fall-through when DMI hits but PCI mismatches */
	if ({1 if has_dmi else 0}) {{
		struct pci_dev sdx65 = {{ 0x17cb, 0x0308, 0x17cb, 0x0308 }};
		struct pci_dev ckb01 = {{ 0x17cb, 0x0306, 0x17cb, 0x010c }};

		cur_dmi_sku = "surface-pro-11";
		cur_of_machine = "oppo,ckb01";
		/* DMI + PCI both match -> DMI override wins */
		assert(mhi_pci_get_dev_info(&sdx65, &foxconn_entry) == &mhi_qcom_sdx65_mbim_info);
		/* DMI matches machine, PCI mismatches -> must fall through to OF + PCI */
		assert(mhi_pci_get_dev_info(&ckb01, &foxconn_entry) == &mhi_oppo_ckb01_info);
		/* DMI matches machine, PCI mismatches, non-CKB01 OF -> Foxconn fallback */
		cur_of_machine = "other,board";
		assert(mhi_pci_get_dev_info(&ckb01, &foxconn_entry) == &mhi_foxconn_sdx55_info);
	}}

	return 0;
}}
'''
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'match'
        subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', '-Wno-unused-const-variable',
                        '-Wno-unused-function', '-x', 'c', '-', '-o', exe],
                       input=test_src, text=True, check=True)
        subprocess.run([exe], check=True)

# 3. Verify the 5-patch Qualcomm DT RFC series.
dt_patches = sorted((root / 'series' / 'dt-qcom').glob('*.patch'))
assert [p.name[:4] for p in dt_patches] == [f'{i:04}' for i in range(1, 6)], (
    f'dt-qcom: expected 5 patches, got {[p.name for p in dt_patches]}')
dt_text = '\n'.join(p.read_text() for p in dt_patches)
for needle in (
    '#define LED_FUNCTION_SIM "sim"',
    '"^oppo,.*":',
    '- oppo,ckb01',
    'v2m0: v2m@0',
    'ipq8074-oppo-ckb01.dtb',
    'function = LED_FUNCTION_SIM;',
    'msi-map = <0x0 &v2m0 0x0 0x1000>;',
    'qcom,qca8075-package',
    'reset-gpios = <&tlmm 37 GPIO_ACTIVE_LOW>;',
    'reset-gpios = <&tlmm 58 GPIO_ACTIVE_LOW>;',
):
    assert needle in dt_text, f'missing {needle!r} in dt-qcom series'
for stale in ('function = "sim";', 'phy8: ethernet-phy@8', 'phy9: ethernet-phy@9'):
    assert stale not in dt_text, f'stale {stale!r} still in dt-qcom series'

print('Three MHI 3-patch series (parity + mhi_pci_get_dev_info DMI/OF/PCI matrix) '
      'and 5-patch dt-qcom series verified.')
