#!/usr/bin/env python3
"""Compare patch queues and exercise the CKB01 OF+PCI override predicate."""
import re
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]


def patch_lines(path: Path):
    return [s for s in path.read_text().splitlines()
            if s.startswith(('+', '-')) and not s.startswith(('+++', '---'))]


def series(tree: str):
    patches = sorted((root / 'series' / tree).glob('*.patch'))
    assert [p.name[:4] for p in patches] == ['0001', '0002'], f'{tree}: expected 2 patches'
    return [patch_lines(p) for p in patches]


mhi_p1, mhi_p2 = series('mhi-next')
for target in ('net-next', 'openwrt-6.18'):
    t_p1, t_p2 = series(target)
    assert t_p1 == mhi_p1, f'{target}: patch 1 changed lines differ from mhi-next'

pm_added = '\n'.join(s[1:] for s in mhi_p1 if s.startswith('+'))
for required in ('mhi_dev_is_visible', '__ATTRIBUTE_GROUPS(mhi_dev);',
                 'mhi_cntrl->status_cb(mhi_cntrl, MHI_CB_SYS_ERROR);',
                 'queue_work(system_long_wq, &mhi_pdev->recovery_work);',
                 'PCI_ERS_RESULT_DISCONNECT'):
    assert required in pm_added, f'missing {required!r} in patch 1'
for forbidden in ('self_boot', 'mhi_report_fatal_error', 'MHI_PCI_DEV_FAULT',
                  'mhi_pci_report_fault', 'no_suspend'):
    assert forbidden not in pm_added, f'unexpected {forbidden!r} in patch 1'

for tree in ('mhi-next', 'net-next', 'openwrt-6.18'):
    _, p2 = series(tree)
    board = '\n'.join(s[1:] for s in p2 if s.startswith('+'))
    for forbidden in ('self_boot', 'defer_net_prepare', 'fixed_msi',
                      'mhi_report_fatal_error', 'MHI_PCI_DEV_FAULT',
                      'CKB01_EVENT', 'CKB01_OFFLOAD', '"QMI1"',
                      '.fw =', '.edl =', 'pm_runtime_forbid(&pdev->dev);'):
        assert forbidden not in board, f'{tree}: unexpected {forbidden!r} in patch 2'
    profile = re.search(r'static const struct mhi_pci_dev_info ckb01_sdx55_info.*?\n};', board, re.S)[0]
    for expected_line in ('.config = &modem_qcom_v2_mhiv_config,',
                          '.mru_default = 16384,',
                          '.no_m3 = true,',
                          '.no_suspend = true,',
                          '.no_auto_recovery = true,'):
        assert expected_line in profile, f'{tree}: missing {expected_line!r} in ckb01_sdx55_info'
    assert 'if (!mhi_pdev->no_m3)' in board, f'{tree}: missing no_m3 runtime PM guard'
    assert board.count('if (mhi_pdev->no_suspend)') == 2, f'{tree}: expected 2 no_suspend guards'
    assert 'mhi_pdev->no_suspend = info->no_suspend;' in board
    assert 'static const struct of_device_id mhi_pci_of_overrides[] = {' in board
    assert '.compatible = "oppo,ckb01",' in board
    assert 'info = override->info;' in board

    ids = re.search(r'static const struct pci_device_id ckb01_sdx55_override_ids.*?\n};', board, re.S)[0]
    ovr = re.search(r'static const struct mhi_pci_dev_override ckb01_sdx55_override.*?\n};', board, re.S)[0]
    tbl = re.search(r'static const struct of_device_id mhi_pci_of_overrides.*?\n};', board, re.S)[0]
    test = r'''
#include <assert.h>
#include <stddef.h>
#include <string.h>
#define PCI_VENDOR_ID_QCOM 0x17cb
#define PCI_DEVICE_SUB(v, d, sv, sd) v, d, sv, sd
struct pci_device_id { unsigned v, d, sv, sd; };
struct mhi_pci_dev_info { int tag; };
struct mhi_pci_dev_override {
	const struct pci_device_id *ids;
	const struct mhi_pci_dev_info *info;
};
struct of_device_id {
	char compatible[64];
	const void *data;
};
static const struct mhi_pci_dev_info foxconn_info = { 1 };
static const struct mhi_pci_dev_info ckb01_sdx55_info = { 2 };
static int pci_match_id(const struct pci_device_id *ids, const struct pci_device_id *p)
{
	return ids->v == p->v && ids->d == p->d && ids->sv == p->sv && ids->sd == p->sd;
}
''' + ids + '\n' + ovr + '\n' + tbl + r'''
static const void *mock_of_match(const char *machine, const struct of_device_id *matches)
{
	for (; matches->compatible[0]; matches++) {
		if (!strcmp(machine, matches->compatible))
			return matches->data;
	}
	return NULL;
}
int main(void)
{
	for (int mask = 0; mask < 32; mask++) {
		const char *machine = (mask & 1) ? "other,board" : "oppo,ckb01";
		struct pci_device_id dev = {0x17cb ^ (mask & 2), 0x306 ^ (mask & 4),
					    0x17cb ^ (mask & 8), 0x10c ^ (mask & 16)};
		const struct mhi_pci_dev_info *info = &foxconn_info;
		const struct mhi_pci_dev_override *override =
			mock_of_match(machine, mhi_pci_of_overrides);
		if (override && pci_match_id(override->ids, &dev))
			info = override->info;
		assert(info == (mask ? &foxconn_info : &ckb01_sdx55_info));
	}
	return 0;
}
'''
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'guard'
        subprocess.run(['cc', '-Wall', '-Werror', '-x', 'c', '-', '-o', exe],
                       input=test, text=True, check=True)
        subprocess.run([exe], check=True)

dt_patches = sorted((root / 'series' / 'dt-qcom').glob('*.patch'))
assert [p.name[:4] for p in dt_patches] == [f'{i:04}' for i in range(1, 5)]
dt_text = '\n'.join(p.read_text() for p in dt_patches)
for needle in ('"^oppo,.*":', '- oppo,ckb01', 'v2m0: v2m@0',
               'ipq8074-oppo-ckb01.dtb', 'msi-map = <0x0 &v2m0 0x0 0x1000>;',
               'qcom,qca8075-package', 'reset-gpios = <&tlmm 37 GPIO_ACTIVE_LOW>;',
               'reset-gpios = <&tlmm 58 GPIO_ACTIVE_LOW>;'):
    assert needle in dt_text, f'missing {needle!r} in dt-qcom series'

print('Three MHI 2-patch series verified (no_auto_recovery parity + OF override table + no_m3/no_suspend) and dt-qcom series verified. Checked 32 machine/PCI combinations per tree.')
