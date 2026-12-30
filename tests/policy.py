#!/usr/bin/env python3
"""Run selected functions from a replayed Linux tree against mock PCI and MMIO."""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

host = Path(sys.argv[1]) / 'drivers/bus/mhi/host'
tests = Path(__file__).resolve().parent


def extract(name, pattern):
    text = (host / name).read_text()
    found = re.search(pattern, text, re.M | re.S)
    if not found:
        raise ValueError(f'{name}: missing {pattern}')
    return found[0]


parts = [
    extract('internal.h', r'^enum mhi_pm_state \{.*?^};'),
    extract('internal.h', r'^#define MHI_PM_DISABLE\s+BIT\(0\).*?^#define MHI_PM_LD_ERR_FATAL_DETECT\s+BIT\(12\)'),
    extract('internal.h', r'^#define MHI_REG_ACCESS_VALID\(pm_state\).*?MHI_PM_FW_DL_ERR\)\)\)'),
    extract('internal.h', r'^struct mhi_pm_transitions \{.*?^};'),
    extract('pm.c', r'^static const struct mhi_pm_transitions dev_state_transitions\[\].*?^};'),
]
for src, names in [
    ('pm.c', ['mhi_tryset_pm_state', 'mhi_pm_sys_err_handler']),
    ('pci_generic.c', [
        'mhi_pci_handle_platform_fault', 'mhi_pci_platform_fault_cleanup',
        'mhi_pci_status_cb', 'mhi_pci_recovery_work', 'health_check',
        'mhi_pci_remove', 'mhi_pci_reset_prepare', 'mhi_pci_reset_done',
        'mhi_pci_error_detected', 'mhi_pci_suspend',
        'mhi_pci_freeze', 'mhi_pci_get_irqs',
    ]),
    ('main.c', ['mhi_soc_reset', 'mhi_intvec_threaded_handler']),
    ('init.c', ['mhi_dev_is_visible']),
]:
    for name in names:
        parts.append(extract(src, rf'^[a-z][\w *]+ {name}\(.*?^}}'))

with tempfile.TemporaryDirectory() as temp:
    d = Path(temp)
    (d / 'functions.h').write_text('\n\n'.join(parts))
    subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', '-I', temp,
                    tests / 'policy.c', '-o', d / 'policy'], check=True)
    subprocess.run([d / 'policy'], check=True)
