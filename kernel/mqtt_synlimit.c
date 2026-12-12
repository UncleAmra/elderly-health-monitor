// SPDX-License-Identifier: GPL-2.0
/*
 * mqtt_synlimit - Netfilter connection rate limiter for the MQTT TLS port.
 *
 * Counts incoming TCP SYN packets (new connection attempts) to port 8883,
 * per source IPv4 address, in a fixed time window. When one source sends
 * more than `max_syn` SYNs inside `window_ms`, further SYNs from it are
 * dropped until the window ends, and the drop is logged to dmesg.
 *
 * Why: a flood of TLS handshakes is expensive for Mosquitto (each one costs
 * CPU for crypto). Dropping excess SYNs in the kernel stops the flood before
 * the broker ever sees it.
 *
 * Parameters (set at insmod time, readable in /sys/module/mqtt_synlimit/parameters/):
 *   port       TCP port to protect           (default 8883)
 *   max_syn    SYNs allowed per source/window (default 10)
 *   window_ms  window length in milliseconds  (default 1000)
 */
#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/netfilter.h>
#include <linux/netfilter_ipv4.h>
#include <linux/ip.h>
#include <linux/tcp.h>
#include <linux/skbuff.h>
#include <linux/jiffies.h>
#include <linux/spinlock.h>
#include <linux/hash.h>
#include <net/net_namespace.h>

MODULE_LICENSE("GPL");
MODULE_AUTHOR("Group 4");
MODULE_DESCRIPTION("Per-source SYN rate limit for the MQTT TLS port");

static unsigned short port = 8883;
module_param(port, ushort, 0444);
MODULE_PARM_DESC(port, "TCP destination port to protect");

static unsigned int max_syn = 10;
module_param(max_syn, uint, 0444);
MODULE_PARM_DESC(max_syn, "Max SYNs per source IP per window");

static unsigned int window_ms = 1000;
module_param(window_ms, uint, 0444);
MODULE_PARM_DESC(window_ms, "Window length in ms");

/*
 * Fixed-size table keyed by source IP. Two IPs that hash to the same slot
 * simply replace each other; that is good enough for a demo and keeps
 * memory use constant no matter how many fake source IPs an attacker uses.
 */
#define TABLE_BITS 8
#define TABLE_SIZE (1 << TABLE_BITS)

struct src_entry {
	__be32 saddr;
	unsigned long window_start; /* jiffies */
	unsigned int count;
	bool logged;                /* already logged a drop in this window */
};

static struct src_entry table[TABLE_SIZE];
static DEFINE_SPINLOCK(table_lock);

static atomic64_t total_syn = ATOMIC64_INIT(0);
static atomic64_t total_dropped = ATOMIC64_INIT(0);

static unsigned int synlimit_hook(void *priv, struct sk_buff *skb,
				  const struct nf_hook_state *state)
{
	struct iphdr *iph;
	struct tcphdr _tcph, *tcph;
	struct src_entry *e;
	unsigned long now = jiffies;
	unsigned long win = msecs_to_jiffies(window_ms);
	unsigned int count;
	bool drop = false, log_it = false;

	if (!skb)
		return NF_ACCEPT;

	iph = ip_hdr(skb);
	if (!iph || iph->protocol != IPPROTO_TCP)
		return NF_ACCEPT;

	tcph = skb_header_pointer(skb, iph->ihl * 4, sizeof(_tcph), &_tcph);
	if (!tcph)
		return NF_ACCEPT;

	/* Only new connection attempts: SYN set, ACK not set. */
	if (ntohs(tcph->dest) != port || !tcph->syn || tcph->ack)
		return NF_ACCEPT;

	atomic64_inc(&total_syn);

	spin_lock_bh(&table_lock);
	e = &table[hash_32((__force u32)iph->saddr, TABLE_BITS)];
	if (e->saddr != iph->saddr || time_after(now, e->window_start + win)) {
		/* new source in this slot, or the window expired: start over */
		e->saddr = iph->saddr;
		e->window_start = now;
		e->count = 0;
		e->logged = false;
	}
	e->count++;
	count = e->count;
	if (count > max_syn) {
		drop = true;
		if (!e->logged) {
			e->logged = true;
			log_it = true;
		}
	}
	spin_unlock_bh(&table_lock);

	if (!drop)
		return NF_ACCEPT;

	atomic64_inc(&total_dropped);
	/* One line per source per window, so the flood can't flood dmesg too. */
	if (log_it)
		pr_warn("mqtt_synlimit: DROP SYN from %pI4 to port %u (more than %u SYN in %u ms)\n",
			&iph->saddr, port, max_syn, window_ms);
	return NF_DROP;
}

static struct nf_hook_ops synlimit_ops = {
	.hook     = synlimit_hook,
	.pf       = NFPROTO_IPV4,
	.hooknum  = NF_INET_LOCAL_IN,   /* packets addressed to this machine */
	.priority = NF_IP_PRI_FIRST,
};

static int __init synlimit_init(void)
{
	int ret;

	if (max_syn == 0 || window_ms == 0) {
		pr_err("mqtt_synlimit: max_syn and window_ms must be > 0\n");
		return -EINVAL;
	}

	ret = nf_register_net_hook(&init_net, &synlimit_ops);
	if (ret) {
		pr_err("mqtt_synlimit: nf_register_net_hook failed (%d)\n", ret);
		return ret;
	}
	pr_info("mqtt_synlimit: loaded, port=%u max_syn=%u window_ms=%u\n",
		port, max_syn, window_ms);
	return 0;
}

static void __exit synlimit_exit(void)
{
	nf_unregister_net_hook(&init_net, &synlimit_ops);
	pr_info("mqtt_synlimit: unloaded, saw %lld SYN, dropped %lld\n",
		atomic64_read(&total_syn), atomic64_read(&total_dropped));
}

module_init(synlimit_init);
module_exit(synlimit_exit);
