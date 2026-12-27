#!/usr/bin/env python3
"""Compare changed lines, then exercise the actual PCI predicate with stubs."""
import re
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]


def series(tree):
    patches = sorted((root / 'series' / tree).glob('*.patch'))
    assert [p.name[:4] for p in patches] == [f'{i:04}' for i in range(1, 6)]
    return [[s for s in p.read_text().splitlines()
             if s.startswith(('+', '-')) and not s.startswith(('+++', '---'))]
            for p in patches]


changes = series('mhi-next')
for target in ('net-next', 'openwrt-6.18'):
    assert changes == series(target), f'{target} changed lines differ'
boot, pm, net, ctrl, board = ['\n'.join(s[1:] for s in p if s.startswith('+'))
                              for p in changes]
assert 'current_ee != MHI_EE_AMSS' in boot
assert pm.index('write_lock_irqsave') < pm.index('MHI_PM_LD_ERR_FATAL_DETECT') < pm.index('write_unlock_irqrestore')
assert 'timer_shutdown(' in pm and 'PCI_ERS_RESULT_DISCONNECT' in pm
assert 'mhi_net_unprepare(' in net and net.count('cancel_delayed_work_sync(&dev->rx_refill)') == 2
assert '"QMI1", .driver_data = WWAN_PORT_QMI' in ctrl
profile = re.search(r'static const struct mhi_pci_dev_info ckb01_sdx55_info.*?\n};', board, re.S)[0]
for flag in ('self_boot', 'no_auto_recovery', 'defer_net_prepare', 'fixed_msi'):
    assert f'.{flag} = true,' in profile
    if flag != 'fixed_msi':
        assert f'mhi_cntrl->{flag} = info->{flag};' in board
assert 'mhi_pci_get_irqs(mhi_cntrl, mhi_cntrl_config, info->fixed_msi)' in board
assert '.fw =' not in board and '.edl =' not in board
channels = re.findall(r'MHI_CHANNEL_CONFIG_(\w+)\((\d+), "(\w+)", (\d+), (\d+)\)', board)
expected = []
for name, ul, er, dl_er in [('DIAG', 4, 1, 3), ('QMI', 14, 1, 2), ('QMI1', 16, 3, 3),
                            ('IPCR', 20, 2, 2), ('IP_SW0', 46, 4, 5), ('IP_HW0', 100, 6, 7)]:
    hw = ul == 100
    expected += [('HW_UL' if hw else 'UL', str(ul), name, '512' if hw else '64', str(er)),
                 ('HW_DL' if hw else 'DL', str(ul+1), name, '1024' if hw else '64', str(dl_er))]
assert channels == expected
rings = re.findall(r'^\s*CKB01_(?:EVENT|OFFLOAD)\((.+)\),', board, re.M)
assert len(rings) == 14 and [rings[i] for i in (8, 12, 13)] == ['102', '107', '108']
assert [int(r.split(', ')[2]) for r in rings if ',' in r] == [1, 2, 3, 4, 5, 6, 5, 6, 7, 8, 9]
assert 'CTRL' in rings[0] and board.count('info = &ckb01_sdx55_info;') == 1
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
print('Three MHI/net series agree and dt-qcom series verified. Checked 12 channels, 14 slots and 32 machine/PCI combinations.')
