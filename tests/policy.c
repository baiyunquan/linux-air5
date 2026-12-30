/* Host-only regression tests. No hardware, concurrent IRQs or sleeping locks. */
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <assert.h>
#include <sys/types.h>

typedef unsigned int u32;
typedef unsigned short umode_t;
typedef int irqreturn_t;
typedef int pci_ers_result_t;
typedef unsigned int pci_channel_state_t;

#define __maybe_unused __attribute__((unused))
#define __must_check
#define BIT(i) (1U << (i))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define unlikely(v) (v)
#define container_of(ptr, type, member) ((type *)((char *)(ptr) - offsetof(type, member)))
#define find_last_bit(p, n) (*(p) ? 63 - __builtin_clzl(*(p)) : (n))
#define max(a, b) ((a) > (b) ? (a) : (b))
#define roundup_pow_of_two(v) ({ u32 _x = (v) ? (v) - 1 : 0; _x ? (1U << (32 - __builtin_clz(_x))) : 1U; })
#define trace_mhi_tryset_pm_state(c, s) assert(locked)
#define trace_mhi_intvec_states(c, e, s) assert(locked)
#define write_lock_irq(l) do { assert(!locked); locked = 1; } while (0)
#define write_unlock_irq(l) do { assert(locked); locked = 0; } while (0)
#define wake_up_all(w) do { assert(!locked); wakeups++; } while (0)
#define dev_dbg(d, ...) ((void)(d))
#define dev_info(d, ...) ((void)(d))
#define dev_warn(d, ...) ((void)(d))
#define dev_err(d, ...) ((void)(d))
#define pm_runtime_forbid(d) (rt_forbids++)
#define pm_runtime_allow(d) (rt_allows++)
#define pm_runtime_disable(d) (rt_disables++)
#define timer_delete(t) (timer_deletes++)
#define mod_timer(t, exp) (timer_mods++)
#define jiffies 0UL
#define HEALTH_CHECK_PERIOD 200UL
#define MHI_POST_RESET_DELAY_MS 2000
#define msleep(ms) (sleeps++)
#define queue_work(wq, w) ((void)(wq), (void)(w), work_queued++)
#define flush_work(w) ((void)(w))
#define set_bit(bit, p) ((*(p)) |= BIT(bit))
#define test_and_clear_bit(bit, p) ({ unsigned long _old = (*(p)) & BIT(bit); (*(p)) &= ~BIT(bit); _old != 0; })
#define to_pci_dev(d) (&pci)
#define pci_get_drvdata(p) (&priv)
#define dev_get_drvdata(d) (&priv)
#define kobj_to_dev(k) ((struct device *)(k))
#define to_mhi_device(d) ((struct mhi_device *)(d))
#define MHI_REG_ACCESS_VALID(s) ((s) == MHI_PM_M0)
#define mhi_get_mhi_state(c) MHI_STATE_SYS_ERR
#define mhi_get_exec_env(c) ((c)->ee)
#define mhi_is_active(c) true
#define mhi_uevent_notify(c, e) ((void)0)
#define mhi_queue_state_transition(c, t) (st_queued++)
#define mhi_write_reg(...) (resets++)
#define mhi_read_reg(c, r, o, v) (*(v) = 0)
#define mhi_power_down(c, graceful) do { (void)(c); power_downs++; last_graceful = (graceful); } while (0)
#define mhi_unprepare_after_power_down(c) ((void)(c), unprepares++)
#define mhi_prepare_for_power_up(c) ((void)(c), power_ups++, 0)
#define mhi_sync_power_up(c) ((void)(c), power_ups++, 0)
#define mhi_pci_is_alive(c) ((void)(c), true)
#define pci_set_power_state(p, s) (pci_restores++)
#define pci_load_saved_state(p, s) (pci_restores++)
#define pci_restore_state(p) (pci_restores++)
#define pci_try_reset_function(p) (pci_resets++, 0)
#define pci_disable_device(p) (pci_disables++)
#define __mhi_pci_suspend(d, f) (suspends++, 0)
#define mhi_pci_runtime_suspend(d) (suspends++, 0)
#define IRQ_HANDLED 1
#define PCI_D0 0
#define PCI_IRQ_MSIX 1
#define PCI_IRQ_MSI 2
#define pci_alloc_irq_vectors(p, lo, hi, f) (budget < (int)(lo) ? -ENOSPC : budget)
#define devm_kcalloc(d, n, s, f) calloc(n, s)
#define devm_kzalloc_objs(d, type, n) calloc(n, sizeof(type))
#define pci_irq_vector(p, n) (n)

enum {
	pci_channel_io_normal = 0,
	pci_channel_io_frozen = 1,
	pci_channel_io_perm_failure = 2,
};
enum {
	PCI_ERS_RESULT_RECOVERED = 1,
	PCI_ERS_RESULT_NEED_RESET = 2,
	PCI_ERS_RESULT_DISCONNECT = 3,
};
enum mhi_pci_device_status { MHI_PCI_DEV_STARTED, MHI_PCI_DEV_SUSPENDED };
enum mhi_state { MHI_STATE_SYS_ERR };
enum mhi_ee_type { MHI_EE_AMSS, MHI_EE_RDDM, MHI_EE_PBL, MHI_EE_EDL, MHI_EE_PTHRU };
enum mhi_callback { MHI_CB_FATAL_ERROR, MHI_CB_SYS_ERROR, MHI_CB_EE_RDDM, MHI_CB_EE_MISSION_MODE };

struct kobject { int pad; };
struct attribute { umode_t mode; };
struct device_attribute { struct attribute attr; };
struct device { int pad; };
struct work_struct { int pad; };
struct timer_list { int pad; };
struct pci_saved_state;
struct mhi_device { struct device dev; struct mhi_controller *mhi_cntrl; };
struct pci_dev { struct device dev; bool is_virtfn; };
struct mhi_event_config { u32 irq; };
struct mhi_controller_config { u32 num_events; struct mhi_event_config *event_cfg; };
struct mhi_controller {
	struct device *cntrl_dev;
	struct mhi_device *mhi_dev;
	bool no_auto_recovery, rddm_image;
	int pm_state, *irq;
	u32 nr_irqs;
	enum mhi_ee_type ee;
	void (*status_cb)(struct mhi_controller *, enum mhi_callback);
	void (*reset)(struct mhi_controller *);
};
struct mhi_pci_device {
	struct mhi_controller mhi_cntrl;
	struct pci_saved_state *pci_state;
	struct work_struct recovery_work;
	struct timer_list health_check_timer;
	unsigned long status;
	bool no_m3;
	bool no_suspend;
};

static int system_long_wq;
static struct pci_dev pci;
static struct mhi_pci_device priv;
static struct mhi_device device = { .mhi_cntrl = &priv.mhi_cntrl };
static struct device_attribute dev_attr_soc_reset = { .attr = { .mode = 0200 } };
static struct device_attribute dev_attr_serial_number = { .attr = { .mode = 0444 } };

static int locked, wakeups, st_queued, work_queued, resets, budget, failures;
static int rt_forbids, rt_allows, rt_disables, timer_deletes, timer_mods;
static int power_downs, unprepares, power_ups, pci_restores, pci_resets;
static int pci_disables, sleeps, suspends;
static bool last_graceful;

void mhi_soc_reset(struct mhi_controller *mhi_cntrl);
#include "functions.h"

#define CHECK(expr) do { if (!(expr)) { printf("FAIL %s\n", #expr); failures++; } } while (0)

static void start(bool supervised, bool no_m3, bool no_suspend)
{
	assert(!locked);
	wakeups = st_queued = work_queued = resets = 0;
	rt_forbids = rt_allows = rt_disables = timer_deletes = timer_mods = 0;
	power_downs = unprepares = power_ups = pci_restores = pci_resets = 0;
	pci_disables = sleeps = suspends = 0;
	last_graceful = true;
	priv = (struct mhi_pci_device){
		.mhi_cntrl = {
			.cntrl_dev = &pci.dev,
			.mhi_dev = &device,
			.pm_state = MHI_PM_M0,
			.no_auto_recovery = supervised,
			.status_cb = mhi_pci_status_cb,
		},
		.status = BIT(MHI_PCI_DEV_STARTED),
		.no_m3 = no_m3,
		.no_suspend = no_suspend,
	};
}

int main(void)
{
	struct mhi_event_config ev[6] = { {1}, {2}, {3}, {4}, {5}, {6} };
	struct mhi_controller_config cfg = { ARRAY_SIZE(ev), ev };

	/* 1. sysfs soc_reset visibility & mhi_soc_reset guard */
	start(true, true, true);
	CHECK(mhi_dev_is_visible((struct kobject *)&device.dev, &dev_attr_soc_reset.attr, 0) == 0);
	CHECK(mhi_dev_is_visible((struct kobject *)&device.dev, &dev_attr_serial_number.attr, 0) == 0444);
	mhi_soc_reset(&priv.mhi_cntrl);
	CHECK(!resets && !work_queued && !power_downs);

	start(false, false, false);
	CHECK(mhi_dev_is_visible((struct kobject *)&device.dev, &dev_attr_soc_reset.attr, 0) == 0200);
	mhi_soc_reset(&priv.mhi_cntrl);
	CHECK(resets == 1);

	/* 2. no_m3 runtime PM allow guard in status_cb */
	start(true, true, true);
	mhi_pci_status_cb(&priv.mhi_cntrl, MHI_CB_EE_MISSION_MODE);
	CHECK(rt_allows == 0);
	start(false, false, false);
	mhi_pci_status_cb(&priv.mhi_cntrl, MHI_CB_EE_MISSION_MODE);
	CHECK(rt_allows == 1);

	/* 3. SYS_ERR / RDDM / fatal EE -> recovery_work -> clean non-graceful teardown without reset */
	for (int ee = MHI_EE_AMSS; ee <= MHI_EE_PTHRU; ee++) {
		start(true, true, true);
		priv.mhi_cntrl.ee = ee;
		mhi_intvec_threaded_handler(0, &priv.mhi_cntrl);
		CHECK(priv.mhi_cntrl.pm_state == MHI_PM_SYS_ERR_DETECT);
		CHECK(st_queued == 0 && work_queued >= 1 && wakeups >= 1 && !resets && !locked);
		mhi_pci_recovery_work(&priv.recovery_work);
		CHECK(timer_deletes == 1 && power_downs == 1 && !last_graceful && unprepares == 1);
		CHECK(pci_restores == 0 && power_ups == 0 && pci_resets == 0 && timer_mods == 0);
		/* Second invocation is a safe no-op */
		mhi_pci_recovery_work(&priv.recovery_work);
		CHECK(power_downs == 1 && unprepares == 1 && pci_restores == 0 && pci_resets == 0);
	}

	/* Non-supervised SYS_ERR keeps upstream state-transition queue */
	start(false, false, false);
	priv.mhi_cntrl.ee = MHI_EE_AMSS;
	mhi_intvec_threaded_handler(0, &priv.mhi_cntrl);
	CHECK(st_queued == 1 && work_queued == 0);

	/* 4. PCI reset_prepare / reset_done / error_detected */
	start(true, true, true);
	mhi_pci_reset_prepare(&pci);
	CHECK(power_downs == 1 && !last_graceful && unprepares == 1 && resets == 0 && sleeps == 0);
	mhi_pci_reset_done(&pci);
	CHECK(pci_restores == 0 && power_ups == 0 && timer_mods == 0);

	start(true, true, true);
	CHECK(mhi_pci_error_detected(&pci, pci_channel_io_frozen) == PCI_ERS_RESULT_DISCONNECT);
	CHECK(power_downs == 1 && !last_graceful && unprepares == 1 && pci_disables == 0);
	CHECK(mhi_pci_error_detected(&pci, pci_channel_io_frozen) == PCI_ERS_RESULT_DISCONNECT);
	CHECK(power_downs == 1);

	/* 5. Orthogonal no_suspend guard */
	start(true, true, true);
	CHECK(mhi_pci_suspend(&pci.dev) == -EOPNOTSUPP && rt_disables == 0 && suspends == 0);
	CHECK(mhi_pci_freeze(&pci.dev) == -EOPNOTSUPP && power_downs == 0);
	start(true, true, false);
	CHECK(mhi_pci_suspend(&pci.dev) == 0 && rt_disables == 1 && suspends == 1);
	CHECK(mhi_pci_freeze(&pci.dev) == 0 && power_downs == 1 && last_graceful);

	/* 6. 6-ring MSI allocation */
	start(true, true, true);
	budget = 0;
	CHECK(mhi_pci_get_irqs(&priv.mhi_cntrl, &cfg) == -ENOSPC);
	free(priv.mhi_cntrl.irq);
	budget = 8;
	CHECK(mhi_pci_get_irqs(&priv.mhi_cntrl, &cfg) == 0);
	CHECK(priv.mhi_cntrl.nr_irqs == 7 && ev[0].irq == 1 && ev[5].irq == 6);
	free(priv.mhi_cntrl.irq);
	start(false, false, false);
	budget = 1;
	CHECK(mhi_pci_get_irqs(&priv.mhi_cntrl, &cfg) == 0 && priv.mhi_cntrl.nr_irqs == 1 &&
	      ev[0].irq == 0 && ev[5].irq == 0);
	free(priv.mhi_cntrl.irq);

	printf("Visibility, reset, SYS_ERR, RDDM, PCI ERS, no_m3, no_suspend and 6-ring MSI: %d failures\n",
	       failures);
	return failures != 0;
}
