/* Host-only regression tests. No hardware, concurrent IRQs or sleeping locks. */
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <assert.h>
#include <sys/types.h>
typedef unsigned int u32;
typedef int irqreturn_t;
#define __maybe_unused __attribute__((unused))
#define __must_check
#define BIT(i) (1U << (i))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define unlikely(v) (v)
#define find_last_bit(p, n) (*(p) ? 63 - __builtin_clzl(*(p)) : (n))
#define max(a, b) ((a) > (b) ? (a) : (b))
#define trace_mhi_tryset_pm_state(c, s) assert(locked)
#define trace_mhi_intvec_states(c, e, s) assert(locked)
#define write_lock_irq(l) do { assert(!locked); locked = 1; } while (0)
#define write_unlock_irq(l) do { assert(locked); locked = 0; } while (0)
#define write_lock_irqsave(l, f) do { (f) = 0; write_lock_irq(l); } while (0)
#define write_unlock_irqrestore(l, f) do { (void)(f); write_unlock_irq(l); } while (0)
#define wake_up_all(w) do { assert(!locked); wakeups++; } while (0)
#define dev_dbg(d, ...) ((void)(d))
#define dev_warn(d, ...) ((void)(d))
#define dev_err(d, ...) ((void)(d))
#define pm_runtime_forbid(d) ((void)(d))
#define pm_runtime_allow(d) ((void)(d))
#define timer_shutdown(t) (shutdowns++)
#define test_and_set_bit(n, p) __atomic_exchange_n(p, 1, __ATOMIC_RELAXED)
#define to_pci_dev(d) (&pci)
#define pci_get_drvdata(p) (&priv)
#define to_mhi_device(d) ((struct mhi_device *)(d))
#define MHI_REG_ACCESS_VALID(s) ((s) == MHI_PM_M0)
#define mhi_get_mhi_state(c) MHI_STATE_SYS_ERR
#define mhi_get_exec_env(c) ((c)->ee)
#define mhi_is_active(c) true
#define mhi_uevent_notify(c, e) ((void)0)
#define mhi_queue_state_transition(c, t) (queued++)
#define mhi_write_reg(...) (resets++)
#define mhi_read_reg(c, r, o, v) (*(v) = 0)
#define IRQ_HANDLED 1
#define pci_alloc_irq_vectors(p, lo, hi, f) (budget < (int)(lo) ? -ENOSPC : budget)
#define devm_kcalloc(d, n, s, f) calloc(n, s)
#define devm_kzalloc_objs(d, type, n) calloc(n, sizeof(type))
#define pci_irq_vector(p, n) (n)
enum mhi_state { MHI_STATE_SYS_ERR };
enum mhi_ee_type { MHI_EE_AMSS, MHI_EE_RDDM, MHI_EE_PBL, MHI_EE_EDL, MHI_EE_PTHRU };
enum mhi_callback { MHI_CB_FATAL_ERROR, MHI_CB_SYS_ERROR, MHI_CB_EE_RDDM, MHI_CB_EE_MISSION_MODE };
struct device { int pad; };
struct device_attribute;
struct mhi_device { struct device dev; struct mhi_controller *mhi_cntrl; };
struct pci_dev { struct device dev; bool is_virtfn; };
struct mhi_pci_device { unsigned long status; };
struct mhi_event_config { u32 irq; };
struct mhi_controller_config { u32 num_events; struct mhi_event_config *event_cfg; };
struct mhi_controller {
	struct mhi_device *mhi_dev;
	bool no_auto_recovery, rddm_image;
	int pm_state, *irq;
	u32 nr_irqs;
	enum mhi_ee_type ee;
	void (*status_cb)(struct mhi_controller *, enum mhi_callback);
	void (*reset)(struct mhi_controller *);
};
static struct pci_dev pci;
static struct mhi_pci_device priv;
static int locked, shutdowns, wakeups, queued, resets, budget, failures;
#include "functions.h"

#define CHECK(expr) do { if (!(expr)) { printf("FAIL %s\n", #expr); failures++; } } while (0)
static struct mhi_controller c;
static struct mhi_device device = { .mhi_cntrl = &c };

static void start(bool supervised)
{
	assert(!locked);
	priv.status = shutdowns = wakeups = queued = resets = 0;
	c = (struct mhi_controller){ .mhi_dev = &device, .pm_state = MHI_PM_M0,
		.no_auto_recovery = supervised, .status_cb = mhi_pci_status_cb };
}

int main(void)
{
	struct mhi_event_config ev[14] = { [4] = {5}, [5] = {6}, [11] = {9} };
	struct mhi_controller_config cfg = { ARRAY_SIZE(ev), ev };

	start(true);
	CHECK(soc_reset_store(&device.dev, NULL, "1", 1) == -EOPNOTSUPP);
	mhi_soc_reset(&c);
	CHECK(c.pm_state == MHI_PM_M0 && !resets && !wakeups && !shutdowns);
	start(false);
	CHECK(soc_reset_store(&device.dev, NULL, "1", 1) == 1 && resets == 1);
	mhi_intvec_threaded_handler(0, &c);
	CHECK(queued == 1 && !shutdowns);

	for (int ee = MHI_EE_AMSS; ee <= MHI_EE_PTHRU; ee++) {
		start(true);
		c.ee = ee;
		mhi_intvec_threaded_handler(0, &c);
		CHECK(c.pm_state == MHI_PM_LD_ERR_FATAL_DETECT && shutdowns == 1 && wakeups);
		c.status_cb(&c, MHI_CB_FATAL_ERROR);
		CHECK(shutdowns == 1 && !queued && !resets && !locked);
	}
	start(true);
	c.pm_state = MHI_PM_DISABLE;
	mhi_report_fatal_error(&c);
	CHECK(c.pm_state == MHI_PM_DISABLE && !wakeups);

	start(true);
	budget = 8;
	CHECK(mhi_pci_get_irqs(&c, &cfg, true) == -ENOSPC);
	free(c.irq);
	budget = 16;
	CHECK(mhi_pci_get_irqs(&c, &cfg, true) == 0);
	CHECK(c.nr_irqs >= 10 && ev[4].irq == 5 && ev[5].irq == 6 && ev[11].irq == 9);
	free(c.irq);
	start(false);
	budget = 1;
	CHECK(mhi_pci_get_irqs(&c, &cfg, false) == 0 && c.nr_irqs == 1 && ev[4].irq == 0);
	free(c.irq);
	printf("Reset, SYS_ERR, RDDM, disabled PM, MSI reprobe and generic fallback: %d failures\n", failures);
	return failures != 0;
}
