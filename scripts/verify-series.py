#!/usr/bin/env python3
"""Compare changed lines, then exercise the actual PCI predicate with stubs."""
import re
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]


def series(tree):
    patches = sorted((root / 'series' / tree).glob('*.patch'))
    assert [p.name[:4] for p in patches] == [f'{i:04}' for i in range(1, 3)]
    return [[s for s in p.read_text().splitlines()
             if s.startswith(('+', '-')) and not s.startswith(('+++', '---'))]
            for p in patches]


changes = series('mhi-next')
for target in ('net-next', 'openwrt-6.18'):
    assert changes == series(target), f'{target} changed lines differ'
pm, board = ['\n'.join(s[1:] for s in p if s.startswith('+'))
             for p in changes]
assert pm.index('write_lock_irqsave') < pm.index('MHI_PM_LD_ERR_FATAL_DETECT') < pm.index('write_unlock_irqrestore')
assert 'timer_shutdown(' in pm and 'PCI_ERS_RESULT_DISCONNECT' in pm
assert 'self_boot' not in pm
for forbidden in ('self_boot', 'defer_net_prepare', 'fixed_msi',
                  'CKB01_EVENT', 'CKB01_OFFLOAD', '"QMI1"', '.fw =', '.edl ='):
    assert forbidden not in board, f'unexpected {forbidden!r} in board patch'
profile = re.search(r'static const struct mhi_pci_dev_info ckb01_sdx55_info.*?\n};', board, re.S)[0]
for expected_line in ('.config = &modem_qcom_v2_mhiv_config,',
                      '.mru_default = 16384,',
                      '.no_m3 = true,',
                      '.no_auto_recovery = true,'):
    assert expected_line in profile, f'missing {expected_line!r} in ckb01_sdx55_info'
assert 'mhi_cntrl->no_auto_recovery = info->no_auto_recovery;' in board
assert 'pm_runtime_forbid(&pdev->dev);' in board
assert board.count('info = &ckb01_sdx55_info;') == 1
ids = re.search(r'static const struct pci_device_id ckb01_sdx55_ids.*?\n};', board, re.S)[0]
guard = re.search(r'if \(of_machine_is_compatible.*?info = &ckb01_sdx55_info;', board, re.S)[0]
test = r'''
#include <assert.h>
#include <string.h>
#define PCI_VENDOR_ID_QCOM 0x17cb
#define PCI_DEVICE_SUB(v, d, sv, sd) v, d, sv, sd
struct pci_device_id { unsigned v, d, sv, sd; };
static int pci_match_id(const struct pci_device_id *ids, const struct pci_device_id *p)
{
    return ids->v == p->v && ids->d == p->d && ids->sv == p->sv && ids->sd == p->sd;
}
#define of_machine_is_compatible(s) (!strcmp(machine, (s)))
''' + ids + r'''
int main(void)
{
    for (int mask = 0; mask < 32; mask++) {
        const char *machine = mask & 1 ? "other" : "oppo,ckb01";
        struct pci_device_id dev = {0x17cb ^ (mask & 2), 0x306 ^ (mask & 4),
                                    0x17cb ^ (mask & 8), 0x10c ^ (mask & 16)};
        const struct pci_device_id *pdev = &dev;
        int foxconn, ckb01_sdx55_info, *info = &foxconn;
        ''' + guard + r'''
        assert(info == (mask ? &foxconn : &ckb01_sdx55_info));
    }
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
print('Three MHI 2-patch series agree (modem_qcom_v2_mhiv_config 6-ring) and dt-qcom series verified. Checked 32 machine/PCI combinations.')
