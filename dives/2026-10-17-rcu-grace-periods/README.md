# RCU grace periods: quiescent states, Tree RCU, and call_rcu vs synchronize_rcu

**Subject:** Computer science · **Domain:** OS/kernels · **Topic:** Linux RCU grace periods · **Depth:** hard · **Date:** 2026-10-17

The full, interactive version is `index.html` (built from `dive.json` + `sections/`). This file is the plain-markdown summary; source of truth for prose is `sections/*.html`.

## Plain English

A shop swaps a price sign. Shoppers already reading the old one finish; new shoppers see the new one; the old sign is binned once everyone who was looking has walked on. RCU does this for shared memory: readers take no lock, the updater publishes a new version, waits one *grace period*, then frees the old.

Example: a route list `A → B → C`, four cores, core 2 mid-read on B. B is unlinked (`A → C`), stays allocated until all four cores have passed a quiescent state, then is freed.

## Technical summary

- **Guarantee:** a read-side section that began before a grace period has ended by the time it ends. Later readers can't see the old node.
- **Why it works:** classic RCU readers can't block, so a context switch, idle or user mode on a CPU proves no old reader is there. Readers execute no atomics or barriers (none generated in non-preemptible kernels).
- **Tree RCU:** per-CPU `rcu_data` → leaf `rcu_node` (fanout 16) → root; `->qsmask` bits cleared on quiescent states; root mask zero ends the grace period. 64 leaves × 16 = 1,024 CPUs.
- **Grace-period kthread** (`kernel/rcu/tree.c`): `rcu_gp_init` → `rcu_gp_fqs_loop` (sleep `jiffies_till_first_fqs`, scan holdouts every `jiffies_till_next_fqs`) → `rcu_gp_cleanup`.
- **Callbacks:** per-CPU `rcu_segcblist` with DONE / WAIT / NEXT_READY / NEXT segments. `rcu_do_batch()` runs `max(blimit=10, pending >> 7)` at a time, capped at 3 ms (`rcu_resched_ns`). Above `qhimark` = 10,000 queued, the kernel kicks the grace period and uses blimit 10,000.
- **`synchronize_rcu()`** sleeps (or goes expedited); **`call_rcu()`** queues and returns; **`kfree_rcu()`** is the usual free. `rcu_barrier()` is needed before module unload.
- **Breaks:** CPUs that never reach a quiescent state stall every grace period; callback floods; use after `rcu_read_unlock()`.
- **Frontier:** lazy RCU (~10 s batching, 5–10% idle power in the patch), hazard-pointer proposal (LWN 1084015), lazy-preempt prep (LWN 1011770). HP-BRCU, EpochPOP, a PLDI 2025 proof and 2026 kvfree_rcu RFCs are **unverified** here.

## Hands-on

`python3 rcu_sim.py`: toy model; grace-period length follows the slowest CPU, and freeing at the unlink instant would hit 11 live readers per update at 16 CPUs with 500 µs reads.

## Question ladder

20 questions with answers live in `dive.json` (`questions`) and the quiz card in `index.html`.

## Go deeper next

Hazard pointers · the Linux memory model and `smp_mb__after_unlock_lock()` · SRCU and Tasks RCU.

## Sources

Kernel docs (whatisRCU, Data-Structures, stallwarn); Linux source read at HEAD `58161ea` (`kernel/rcu/tree.c`, `tree.h`, `srcutree.c`); LWN 1084015, 1011770, 988638; PLDI 2025 DOI 10.1145/3729246 (metadata only). Unverified list is in the sources card.
