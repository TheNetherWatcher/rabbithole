# Serializable Snapshot Isolation (SSI): rw-antidependency cycles, dangerous structures, PostgreSQL predicate locks and false aborts

**Computer science · Databases/storage · Serializable Snapshot Isolation · hard** · 2026-10-31

## Plain English first

Picture a hospital rule: *at least one doctor must be on call tonight*. Alice and Bob are both on call and both feel sick. At the same moment, each opens the roster app, sees "2 doctors on call", decides it is safe to leave, and taps "go off call". The app checked the rule both times. Both checks passed. Nobody is on call.

Most databases use a trick called *snapshot isolation*: each person works on a private photo of the data taken when they started, and the database only stops two people from changing **the same** row. Alice and Bob changed **different** rows, so nothing stopped them. Serializable Snapshot Isolation keeps the photos (so reads stay fast and never wait) but adds a cheap note-taking step: it remembers who *read* what. When it sees two people who each read something the other then changed, it cancels one of them and asks them to retry. On retry, Bob sees "1 doctor on call" and the app refuses.

**Everyday example.** 9:00:00 Alice's request starts and counts on-call doctors: 2. 9:00:01 Bob's request starts and also counts: 2 (Alice hasn't saved yet). 9:00:02 Alice marks herself off call and saves; it succeeds. 9:00:03 Bob marks himself off call and tries to save. The database notices: Bob read Alice's row, which Alice has since changed, and Alice read Bob's row, which Bob is now changing. Neither could have gone "first" in a one-at-a-time world. Bob's save is rejected with "please retry". Bob retries, counts 1, and the app says "you can't leave".

Now the same thing, technically.

## 1. Bare-minimum context

- **Transaction isolation**: what a transaction may see of concurrent transactions. *Serializable* means the result equals some one-at-a-time order. ([Berenson et al. 1995](https://www.cs.umb.edu/~poneil/iso.pdf))
- **MVCC**: rows keep multiple versions tagged with the writing transaction id (`xmin`/`xmax` in PostgreSQL), so readers read old versions instead of waiting.
- **Snapshot isolation (SI)**: each transaction reads from a snapshot taken at its start; two concurrent transactions may not both write the same item (*first-committer-wins*). ([Berenson §4.2](https://www.cs.umb.edu/~poneil/iso.pdf))
- **Dependency (serialization) graph**: nodes are transactions, edges are ordering constraints implied by conflicting operations; serializable ⇔ no cycle. ([Fekete et al. 2005](https://dsf.berkeley.edu/cs286/papers/ssi-tods2005.pdf))
- **Three edge kinds**: *wr* (T2 read T1's write), *ww* (T2 overwrote T1's write), *rw-antidependency* (T1 read a version that T2 later replaced).
- **Two-phase locking (S2PL)**: the classic way to get serializability: readers take shared locks and block writers. Correct, but reads block.

## 1b. Real-world context

**What it is.** SSI is a concurrency-control algorithm that runs ordinary snapshot isolation and, on the side, records read/write overlaps between concurrent transactions. When the overlaps form a specific pattern (two consecutive *rw-antidependencies*), it aborts one transaction. The result is full serializability with SI's main property intact: readers never block writers and writers never block readers.

**Why it exists.** SI became the default "strong" level in Oracle, PostgreSQL (pre-9.1 `SERIALIZABLE`), SQL Server's snapshot mode and many others because it is fast and never blocks reads. But SI is not serializable: it allows *write skew*. Before SSI you had two bad options: (a) switch to S2PL and accept that reads block writes (in PostgreSQL's RUBiS benchmark S2PL served **208 req/s vs 435** for SI), or (b) hand-audit every transaction pair and add `SELECT ... FOR UPDATE` or dummy writes to "materialize" conflicts ([Fekete 2005 §5](https://dsf.berkeley.edu/cs286/papers/ssi-tods2005.pdf)). Option (b) does not survive a growing codebase.

**Where it's used.**

- **PostgreSQL ≥ 9.1**: The production implementation. `SERIALIZABLE` = SSI; `REPEATABLE READ` = plain SI. Built by Kevin Grittner and Dan Ports ([VLDB 2012](https://arxiv.org/abs/1208.4179)).
- **pg_dump**: `--serializable-deferrable` takes a `SERIALIZABLE READ ONLY DEFERRABLE` snapshot so a dump is consistent with every serial order.
- **CockroachDB**: `SERIALIZABLE` is the default, but via timestamp ordering + read refresh, not SSI. Same "retry on 40001" contract. ([docs](https://www.cockroachlabs.com/docs/stable/transactions))
- **FoundationDB**: Strict serializability via optimistic read/write-range conflict checks at commit; 5 s transaction limit. A cousin of SSI's "detect, don't block". ([dev guide](https://apple.github.io/foundationdb/developer-guide.html))
- **Contrast: MySQL InnoDB, Oracle, TiDB**: InnoDB `SERIALIZABLE` = locking reads; Oracle `SERIALIZABLE` and TiDB are snapshot isolation that allows write skew. ([MySQL](https://dev.mysql.com/doc/refman/8.0/en/innodb-transaction-isolation-levels.html), [TiDB](https://docs.pingcap.com/tidb/stable/transaction-isolation-levels))

**How it's used.** You never touch SIREAD locks directly. You pick the level and write a retry loop:

```sql
BEGIN ISOLATION LEVEL SERIALIZABLE;
SELECT count(*) FROM doctors WHERE shift = 'night' AND on_call;   -- 2
UPDATE doctors SET on_call = false WHERE id = 1;
COMMIT;   -- may fail: SQLSTATE 40001 "could not serialize access ..."
```

```python
for attempt in range(5):
    try:
        with conn:                      # BEGIN ... COMMIT
            run_transaction(conn)
        break
    except psycopg2.errors.SerializationFailure:   # SQLSTATE 40001
        time.sleep(0.01 * 2 ** attempt)            # back off, then rerun from the top
```

Knobs that matter (PostgreSQL 18 defaults, read from a live server): `default_transaction_isolation` (`read committed`), `max_pred_locks_per_transaction` (**64**), `max_pred_locks_per_relation` (**−2**, meaning "promote to relation when one relation holds more than 64/2 locks"), `max_pred_locks_per_page` (**2**). Declare read-only work `READ ONLY`, and long reports `READ ONLY DEFERRABLE`.

- Use SSI when: correctness depends on invariants spanning rows ("≥1 on call", "balance across accounts ≥ 0", "no overlapping bookings"), the code base is too large to audit transaction pairs by hand, and the workload is read-heavy or low-contention.
- Skip it when: one hot row is written by everyone (abort storms; use `SELECT ... FOR UPDATE` or a queue), transactions are long and wide (huge SIREAD footprint, seq-scan relation locks), or the client cannot retry (fire-and-forget batch jobs without idempotency).

**Who should care.** Backend engineers writing check-then-act logic (booking, inventory, quotas, on-call rotas). DBAs tuning `max_pred_locks_*` after "out of shared memory" or abort spikes. Anyone writing a distributed database that claims "serializable", because the Jepsen record (below) shows how often the claim fails.

## 2. The one-liner, and what it hides

> "SSI is snapshot isolation plus abort-on-cycle."

What that hides:

1. **It never builds or searches the full graph.** It looks only for a local pattern (a transaction with an rw edge in *and* an rw edge out). A theorem says that pattern is in every SI cycle; the converse is false, so some aborts are unnecessary.
2. **Reads must leave marks that outlive the reader.** A SIREAD lock must persist after the reading transaction commits, until every transaction concurrent with it has finished. That is unlike any normal lock.
3. **Granularity is a correctness-vs-memory dial.** Tuple locks get promoted to page and relation locks to fit in shared memory; coarser locks mean more false aborts but never fewer true ones.
4. **Read-only transactions are not automatically safe.** Under SI a pure reader can witness a state no serial order produces (the read-only anomaly), so they need tracking too, unless they run on a provably safe snapshot.
5. **The application must retry.** SSI moves the cost from "reads block" to "some commits fail with 40001". No retry loop, no serializability.

## 3. The problem

> **0** doctors left on call after two "safe" concurrent transactions under snapshot isolation (verified on PostgreSQL 18.4, REPEATABLE READ).

Snapshot isolation forbids *dirty reads*, *non-repeatable reads* and *lost updates*. That is enough to pass the ANSI SQL definition of `SERIALIZABLE` under a loose reading, which is why Oracle shipped SI under that name. Berenson et al. (1995) showed it is not serializable and named the culprit **A5B, write skew**.

**Write skew, Fekete et al.'s bank version** (TODS 2005, Example 1.2): accounts X = 70, Y = 80, constraint X + Y > 0. T1 and T2 each read both balances, then T1 withdraws 100 from X and T2 withdraws 100 from Y.

```
R1(X0,70) R2(X0,70) R1(Y0,80) R2(Y0,80) W1(X1,−30) C1 W2(Y2,−20) C2
```

Both commit. X + Y = −50. First-committer-wins never fires because the write sets {X} and {Y} are disjoint.

*Figure (skew): Write skew on a timeline: both transactions read X and Y from the same snapshot, write different items, and both commit, leaving X + Y = −50. (see the HTML page)*

**The read-only anomaly** (Fekete, O'Neil, O'Neil 2004; Ports & Grittner's batch version). Tables `control(batch)` and `receipts(batch, amount)`. NEW-RECEIPT reads the current batch *x* and inserts a receipt tagged *x*. CLOSE-BATCH increments the batch to *x+1*. REPORT reads the batch (*x+1*) and totals all receipts of batch *x*. Interleave: NEW-RECEIPT reads *x*; CLOSE-BATCH commits *x+1*; REPORT runs, prints batch *x* total and commits; NEW-RECEIPT then commits a receipt for *x*. The printed report is now wrong forever, though NEW-RECEIPT and CLOSE-BATCH alone are serializable (NEW-RECEIPT before CLOSE-BATCH). Adding a transaction that **only reads** created the cycle.

*Figure (batch): The read-only anomaly as a dependency cycle: REPORT →rw NEW-RECEIPT →rw CLOSE-BATCH →wr REPORT. NEW-RECEIPT is the pivot; CLOSE-BATCH commits first. (see the HTML page)*

**The forcing constraint.** Serializability normally comes from S2PL, where readers block writers. SI was adopted precisely to stop that blocking. So the target is: serializable, no read locks that block, cost near SI. The two prior escape hatches both failed in practice:

| Approach | Cost |
|---|---|
| S2PL (readers take shared locks) | RUBiS: **208 req/s, 0.76% failures** vs SI 435 req/s ([Ports 2012 §8.3](https://arxiv.org/abs/1208.4179)) |
| Static analysis + materialized conflicts ([Fekete 2005](https://dsf.berkeley.edu/cs286/papers/ssi-tods2005.pdf)) | Must enumerate every transaction program and re-check on each change; works for TPC-C (proven to have no dangerous structure), not for an evolving app |
| SI as-is | Silent invariant violations: write skew, phantoms over predicates, read-only anomalies |

## 4. Mental model

**Library with sticky notes.** Everyone reads from photocopies made when they walked in (snapshots). When you read a page you leave a sticky note on the original: "Bob read this". When someone edits an original that carries a note, the librarian draws an arrow from the note-writer to the editor: "Bob's view is now stale relative to Alice". Arrows alone are fine; that is just ordering (Bob goes before Alice). The librarian intervenes only when one person has an arrow coming *in* and another going *out*: someone is stale relative to them, and they are stale relative to someone else. That middle person is the *pivot*, and stopping one of the people involved (normally the pivot) breaks any possible loop.

**Where the analogy breaks.**
- Sticky notes stay on the page after the reader leaves the library, until everyone who was inside at the same time has left. Real libraries clear notes on exit.
- If you read a whole shelf the librarian may replace your notes with one note on the shelf, or on the whole floor (granularity promotion). Now your arrows are drawn to people who edited pages you never read.
- The librarian doesn't check that the arrows actually close a loop. Two arrows in a row is enough. That is the price of cheap bookkeeping.
- Some edits don't need notes at all: if an edit is already visible as "newer than your photocopy" when you read (the MVCC version tells you), the arrow is drawn from the version metadata.

## 5. The mechanism, traced

One run of the doctors example on PostgreSQL in `SERIALIZABLE`. Table `doctors(id, shift, on_call)`, index on `shift`, rows 1 (Alice) and 2 (Bob), both night shift, both on call.

```
time  T1 (Alice)                         T2 (Bob)                          SSI bookkeeping
 t1   BEGIN; snapshot S1                                                   T1 active
 t2   SELECT count(*) ... night → 2                                        SIREAD(T1): tuple r1, r2 + index leaf page
 t3                                      BEGIN; snapshot S2                T2 active
 t4                                      SELECT count(*) ... night → 2     SIREAD(T2): tuple r1, r2 + index leaf page
 t5   UPDATE ... id=1 (r1 → r1')                                           write hits SIREAD(T2) on r1 → edge T2 →rw T1
 t6                                      UPDATE ... id=2 (r2 → r2')        write hits SIREAD(T1) on r2 → edge T1 →rw T2
 t7   COMMIT  ✓                                                            T1 has in(T2) & out(T2); T2 likewise
 t8                                      COMMIT  ✗ 40001                   T2 = pivot with T1 (=T3) already committed → abort T2
 t9                                      retry: count → 1, app refuses     invariant holds
```

Step by step, what the server actually does:

1. **Read (t2).** The executor's index scan visits the btree leaf page holding `'night'` and the two heap tuples. `PredicateLockPage` / `PredicateLockTID` add SIREAD locks for T1 in a dedicated shared-memory hash table. They block nobody.
2. **Conflict-in on write (t5).** Before T1 writes a new version of r1, `CheckForSerializableConflictIn` looks up SIREAD locks on r1 (and on its page and relation, since locks may have been promoted). It finds T2's lock, so it records an rw-antidependency **T2 → T1**: T2 read a version that T1 is replacing, so in any serial order T2 must come before T1.
3. **Conflict-out on read.** The symmetric case: if T1 had committed its write *before* T2's read, T2's visibility check would see a newer version it may not read (its `xmin` is invisible to S2) and record T2 → T1 from the MVCC data alone, no lock needed.
4. **Second edge (t6).** T2 writes r2, which carries T1's SIREAD lock → **T1 → T2**. Now each transaction has an rw edge in and an rw edge out: a dangerous structure.
5. **Commit ordering (t7).** PostgreSQL does not abort at t6. A dangerous structure T_in → T_pivot → T_out only matters if T_out commits first. T1 commits; at that instant T1 is T_out for the structure T1 → T2 → T1.
6. **Abort (t8).** T2 tries to commit. `PreCommit_CheckForSerializationFailure` sees T2 is a pivot whose T_out (T1) has committed, so T2 fails with SQLSTATE 40001. Victim rule: abort the pivot if it hasn't committed, because a retried pivot gets a new snapshot that includes T1's write and cannot form the same structure.
7. **Cleanup.** T1's SIREAD locks survive T1's commit until T2 (and every other transaction overlapping T1) finishes. Old committed transactions are summarized into the `pg_serial` SLRU so memory stays bounded.

*Figure (dangerous): The dangerous structure SSI looks for: a pivot T2 with a concurrent rw edge in and out, where T3 commits first. In the doctors run T1 and T3 are the same transaction. (see the HTML page)*

## 6. The math

**Setup.** A history *H* under SI: each transaction *Tᵢ* has a start (snapshot) time *s(Tᵢ)* and commit time *c(Tᵢ)*. *Tᵢ* and *Tⱼ* are **concurrent** if their intervals overlap: s(Tᵢ) < c(Tⱼ) and s(Tⱼ) < c(Tᵢ). The dependency graph DSG(H) has an edge Tᵢ → Tⱼ for each conflict:

<p align="center"><b>Tᵢ →<sup>wr</sup> Tⱼ ⇒ c(Tᵢ) < s(Tⱼ)    Tᵢ →<sup>ww</sup> Tⱼ ⇒ c(Tᵢ) < s(Tⱼ)    Tᵢ →<sup>rw</sup> Tⱼ ⇒ c(Tⱼ) > s(Tᵢ)</b></p>

→ in plain terms: a reader only sees versions committed before its snapshot, and first-committer-wins forbids concurrent overwrites, so wr and ww edges always point from an earlier-committed transaction to a later-started one. Only rw edges can join two concurrent transactions.

Why the third has that form: Tᵢ read version *x<sub>k</sub>* and Tⱼ installed the next version. If Tⱼ had committed before s(Tᵢ), Tᵢ's snapshot would include Tⱼ's version and it would not have read the older one. So c(Tⱼ) > s(Tᵢ).

**Theorem (Fekete et al. 2005, Thm 2.1; Adya).** *Every cycle in DSG(H) of an SI history contains three consecutive transactions T1 → T2 → T3 where both edges are rw-antidependencies, T1 is concurrent with T2, T2 is concurrent with T3, and T3 commits first among all transactions in the cycle* (T1 = T3 allowed).

**Derivation.** Take a cycle and let T3 be the transaction in it that commits first. Let T2 be its predecessor in the cycle (edge T2 → T3).

1. If T2 →ʷʳ T3 or T2 →ʷʷ T3, then c(T2) < s(T3) < c(T3), so T2 commits before T3. Contradicts "T3 commits first". So **T2 →ʳʷ T3**.
2. From rw: c(T3) > s(T2). And c(T2) > c(T3) > s(T3) by choice of T3. So the intervals overlap: **T2 ∥ T3**.
3. Let T1 be T2's predecessor. If T1 →ʷʳ T2 or →ʷʷ, then c(T1) < s(T2) < c(T3) (from step 2). T1 commits before T3: contradiction, unless T1 = T3, but then c(T3) < s(T2), contradicting T2 ∥ T3. So **T1 →ʳʷ T2**, and the same interval argument gives **T1 ∥ T2**. ∎

→ in plain terms: walk backwards from whoever committed first. The edge into them can't be "they read my committed data" (that person would have committed earlier still), so it must be "they read something I overwrote". Same argument one more step back. Two rw edges in a row are unavoidable.

**What SSI checks instead of the cycle.** At runtime track, per transaction, the set of rw edges in and out. Abort-candidate condition:

<p align="center"><b>∃ T1, T3 : T1 →<sup>rw</sup> T2 →<sup>rw</sup> T3, T1 ∥ T2, T2 ∥ T3, c(T3) ≤ min(c(T1), c(T2))</b></p>

→ in plain terms: a pivot T2 with a concurrent reader-of-its-writes on one side and a concurrent writer-over-its-reads on the other, where the "out" side committed first. Cahill's original used just two bits per transaction (inConflict, outConflict) and skipped the commit-order test; PostgreSQL keeps the edge lists so it can test commit order, which removes many false positives.

**Why it's a sufficient, not necessary, test.** The theorem says cycle ⇒ structure. SSI aborts on structure, so it never misses a cycle. But a structure need not close: T1 → T2 → T3 with no path from T3 back to T1 is serializable (order T1, T2, T3), and SSI may still abort. Detecting actual cycles (PSSI-style) requires tracking wr and ww edges too, which Ports & Grittner rejected as too costly; their paper cites a reported abort-rate reduction of **up to 40%** for cycle testing (unverified by me).

**Cost model of granularity.** Let a transaction read *r* tuples spread over *p* pages of one relation. Memory for SIREAD locks ≈ r entries until promotion: past `max_pred_locks_per_page` (2) tuples on a page → 1 page lock; past 64/2 = 32 page/tuple locks on a relation → 1 relation lock. A later write by a concurrent transaction to any of the *P* pages of that relation now creates an rw edge with probability ≈ 1 (relation lock) instead of ≈ (rows it actually read)/(rows in relation). → in plain terms: promotion trades O(r) memory for O(1), and converts "conflicts on what you read" into "conflicts on everything near what you read".

*Figure (promotion): SIREAD lock promotion in PostgreSQL: more than 2 tuple locks on one page become a page lock; more than 32 locks on one relation (64 ÷ 2) become a relation lock. Each step widens what counts as a conflict. (see the HTML page)*

## 7. Why it works

**Core insight.** Only rw-antidependencies between *concurrent* transactions can appear in an SI cycle's critical spot, and those are exactly the edges SI's own machinery already almost sees: the write side is a write SI already processes; the read side is a read SI already does against a snapshot. Adding a non-blocking marker on reads is the only new information needed.

**Ablation.**
- **Remove SIREAD locks** → you only see rw edges where the write committed before the read (from MVCC version checks). The doctors case (both reads first) goes undetected → write skew is back.
- **Release SIREAD locks at commit** (like normal locks) → T1 reads r2, commits, then concurrent T2 writes r2: the edge T1 → T2 is lost. Locks must outlive the holder until all concurrent transactions finish.
- **Drop the commit-order test** (Cahill's 2-bit version) → still correct, more aborts: structures whose T_out commits last can't be part of a cycle under SI.
- **Abort an arbitrary member instead of the pivot** → still correct, but an immediate retry may hit the same structure again. Ports & Grittner's rule (wait until T_out commits; abort pivot T2 if uncommitted; else abort T1) guarantees the retry can't fail for the same reason, because the retry starts after T_out committed and so sees its writes.
- **Treat read-only transactions like any other** → correct but wasteful. A read-only T can only be T1 (it has no writes, so it can't have rw-in) and the structure needs T_out to commit before T1's snapshot. If no such T_out exists when T starts (a *safe snapshot*), T can drop all SIREAD locks and can never fail. Ports reports 90% of `DEFERRABLE` transactions found a safe snapshot within 6 s, all within 20 s.

## 8. Design knobs & alternatives

| Knob | Effect | Trade-off |
|---|---|---|
| Lock granularity (tuple / page / relation) | Precision of rw-edge detection | Memory vs false aborts; seq scans always lock the relation |
| `max_pred_locks_per_transaction` (64) | Size of the shared lock table (× `max_connections`) | Too small → early promotion or "out of shared memory" |
| `max_pred_locks_per_relation` (−2) / `_per_page` (2) | Promotion thresholds | Higher = fewer false aborts, more RAM |
| Edge representation: 2 bits vs lists | Cahill bits are O(1); lists enable commit-order test and safe snapshots | Lists cost memory; summarized to `pg_serial` |
| Victim policy | Pivot-first, after T_out commits | Guarantees safe retry; delays the abort to commit time |
| `READ ONLY` / `DEFERRABLE` | Read-only optimization, safe snapshots | `DEFERRABLE` may block at start (seconds) |

**Alternatives.**

| Scheme | How it gets serializability | Who uses it | Versus SSI |
|---|---|---|---|
| S2PL | Shared read locks block writers | MySQL InnoDB `SERIALIZABLE`, classic DBs | No false aborts from snapshots, but reads block: RUBiS 208 vs 422 req/s |
| Plain SI + manual `FOR UPDATE` | Programmer materializes conflicts | Oracle, TiDB, PostgreSQL `REPEATABLE READ` | Fast; correctness depends on human audits |
| OCC with read-set validation | Check at commit that nothing read was overwritten | FoundationDB, Silo-style in-memory engines | Checks *any* overwritten read (one rw edge), not two: simpler, aborts more under write contention |
| Timestamp ordering + read refresh | Reads leave timestamps; writers push their commit timestamp, readers try to "refresh" | CockroachDB | Distributed-friendly; retries when refresh fails |
| Cycle testing (PSSI) | Track all edge kinds, abort only on real cycles | Research | Fewer aborts, more tracking cost |
| Serial Safety Net (SSN) and extended SSN | Certifier over any MVCC CC using commit-order stamps | Research (ESSN 2025) | Generalizes the "local check" idea |

*Figure (rubis): RUBiS (85% read-only) on PostgreSQL: SSI keeps 97% of snapshot isolation's throughput; strict two-phase locking keeps 48% and fails 25× more often than SSI. (see the HTML page)*

Why SSI won in PostgreSQL: it reused SI's MVCC and added a separate non-blocking lock manager, kept read-only work almost free, and measured **< 7%** overhead versus SI ([Ports & Grittner 2012](https://arxiv.org/abs/1208.4179)).

## 9. Where it breaks

**False positives you will actually see** (all verified on PostgreSQL 18.4 with `write_skew.py` in this folder):
- Two transactions touching **disjoint rows** far apart in the index: both commit.
- The same disjoint rows but **on the same btree leaf page**: one gets 40001. The index-scan SIREAD lock is page-granular, and the non-HOT update inserts an index entry into that page. (My explanation of the mechanism; the outcome is measured.)
- Same disjoint rows with a **forced sequential scan**: one gets 40001. A seq scan takes a relation-level SIREAD lock, so any write to the table conflicts.

> **Gotcha.** The planner decides your abort rate. A query that flips from index scan to seq scan (stale statistics, a missing index, a small table) silently goes from tuple locks to a relation lock. The PostgreSQL docs suggest raising `max_pred_locks_*` and preferring index scans when 40001s spike.

**Other failure modes.**
- **Hot spots.** Ten transactions doing check-then-insert against the same counter row abort each other repeatedly. SSI turns contention into retries, and retries add load: a direct route into a [metastable retry storm](../2026-10-03-metastable-failures/).
- **Memory pressure.** Long-running serializable transactions keep SIREAD state (theirs and that of every committed overlapping transaction) alive; PostgreSQL summarizes it to `pg_serial`, which costs precision and I/O.
- **"Idle in transaction".** A session that opened a serializable transaction and walked away keeps everyone's SIREAD locks pinned. README-SSI lists guaranteed safe retry as incomplete because it would require aborting such idle transactions.
- **Unique-violation surprise.** The docs warn that a unique-key violation can surface where a serial order would have produced a serialization failure if transactions don't check for existence first. Treat it as retryable when it may be concurrency-caused.
- **Mixed isolation levels.** SSI only protects transactions running at `SERIALIZABLE`. One `READ COMMITTED` writer in the mix is invisible to the tracking, and the invariant can break again.
- **Replicas.** Hot-standby replicas could not run `SERIALIZABLE` queries when SSI landed; read-only transactions on a standby need a safe snapshot the primary doesn't ship. Check your version's docs.

**Implementation bugs are real.** Jepsen's PostgreSQL 12.3 analysis (2020) found **G2-item** anomalies (anti-dependency cycles) under `SERIALIZABLE`, six in a two-minute run, all involving a freshly inserted row whose conflict was attributed to the wrong transaction. It affected releases back to 9.5 and was fixed in the August 2020 minor releases ([Jepsen](https://jepsen.io/analyses/postgresql-12.3)). Jepsen's MySQL 8.0.34 on AWS RDS analysis (Dec 2023) found G-single and G2-item at `SERIALIZABLE` in fault-free clusters ([Jepsen](https://jepsen.io/analyses/mysql-8.0.34)).

> **Misconception.** "Read-only transactions can't cause anomalies under SI." False: Fekete, O'Neil & O'Neil (2004) showed a read-only transaction can observe a state no serial order allows (the batch/report example in §3).

> **Misconception.** "`SELECT ... FOR UPDATE` is equivalent to serializable." It fixes the specific rows you lock, not predicates: rows that don't exist yet (phantoms) and checks you forgot to lock stay exposed. Elle reportedly found write skew in TiDB even with `FOR UPDATE` ([Kingsbury & Alvaro 2020](https://arxiv.org/abs/2003.10554)).

## 10. In the wild

- **PostgreSQL (9.1, 2011 → today).** The reference SSI. Deviations from the papers: its own SIREAD lock manager separate from the heavyweight lock manager; multi-granularity locks with promotion; edge lists instead of 2 bits; commit-order and read-only optimizations; safe snapshots and `DEFERRABLE`; summarization of old transactions into the `pg_serial` SLRU; integration with two-phase commit and subtransactions ([Ports & Grittner 2012](https://arxiv.org/abs/1208.4179), [README-SSI](https://github.com/postgres/postgres/blob/master/src/backend/storage/lmgr/README-SSI)).
- **pg_dump.** Uses `SERIALIZABLE READ ONLY DEFERRABLE` for consistent dumps; parallel dump (`-j`) has the leader take the deferrable snapshot and workers import it.
- **CockroachDB.** Serializable by default; not SSI internally (hybrid-logical-clock timestamps, a timestamp cache for reads, read refresh). Auto-retries on the server only while results fit in a 16 KiB buffer; beyond that clients get 40001 ([docs](https://www.cockroachlabs.com/docs/stable/transactions)).
- **FoundationDB.** OCC with resolver-checked read/write conflict ranges, strict serializability, 5 s max transaction age; `snapshot` reads opt a read out of conflict checking ([dev guide](https://apple.github.io/foundationdb/developer-guide.html)).
- **YugabyteDB.** YSQL `SERIALIZABLE` is lock-based in DocDB (reads take locks), not SSI ([docs](https://docs.yugabyte.com/preview/architecture/transactions/isolation-levels/)).
- **"Serializable" that isn't.** Oracle's `SERIALIZABLE` is SI (ORA-08177 on ww conflicts only); TiDB documents that its SI allows write skew.

## 11. Frontier (what's new)

The SSI algorithm itself is settled: no 2024–2026 paper I found changes Cahill/Ports. Active work moved to **checking** whether systems really deliver the isolation they claim, **proving** protocols correct, and **choosing** isolation per transaction.

- **VeriStrong** (Cai, Liu, Wei, Chen, Pan; arXiv Nov 2025, accepted to VLDB 2026). Black-box verifier for serializability and SI using *hyper-polygraphs* and SMT; reports large speedups over prior checkers. [arXiv:2511.14067](https://arxiv.org/abs/2511.14067)
- **Boomslang: Making Transaction Isolation Checking Practical** (Zhang, Mu, Tan; arXiv Apr 2026). Framework for checking isolation on arbitrary key-value operations without DB internals. [arXiv:2604.20587](https://arxiv.org/abs/2604.20587)
- **VerIso** (Ghasemirad, Liu, Sprenger, Multazzu, Basin; PVLDB 18(5), 2025). First Isabelle/HOL framework for verifying isolation of transaction protocols; proves strict serializability for S2PL+2PC and finds counterexamples to TAPIR's claim. [arXiv:2503.06284](https://arxiv.org/abs/2503.06284)
- **Extended Serial Safety Net** (Kitazawa, Ito, Yoshida, Shioi; arXiv Nov 2025). A more permissive SSN certifier: commits more transactions while preserving multiversion serializability, i.e. fewer false aborts in SSI's spirit. [arXiv:2511.22956](https://arxiv.org/abs/2511.22956)
- **TxnSails** (Zhuang et al.; arXiv Feb 2025). Middle tier that picks an isolation level per transaction with a learned model and validates across level switches; benchmarks against PostgreSQL `SERIALIZABLE`. [arXiv:2502.00991](https://arxiv.org/abs/2502.00991)
- **Background checkers these build on:** Elle (VLDB 2020, [arXiv:2003.10554](https://arxiv.org/abs/2003.10554)), PolySI (VLDB 2023, [arXiv:2301.07313](https://arxiv.org/abs/2301.07313)), Viper (EuroSys 2023), Cobra (OSDI 2020).

## 11b. Open problems

- **False-abort rate vs bookkeeping cost.** The local test aborts structures that never close. Exact cycle detection needs wr/ww edges and graph search on the commit path. Nobody has a scheme that is both near-exact and as cheap as SSI's in a production engine; ESSN and PSSI are points on that curve.
- **Distributed SSI.** SIREAD locks are a shared-memory structure. Across shards they become a distributed conflict-tracking problem with clock skew and partial failures; production distributed databases chose OCC or timestamp ordering instead. I found no recent primary source on distributed SSI specifically: treat it as open.
- **Predicate locks on indexes.** Page-granular index locks are coarse, and index types without predicate-lock support fall back to whole-index locks. Precise next-key/gap locking without blocking is unsolved in PostgreSQL's design.
- **Should `SERIALIZABLE` be the default?** CockroachDB says yes and pushes retries onto clients. PostgreSQL keeps `READ COMMITTED`. The argument hinges on whether apps will write retry loops; there is no consensus or good empirical study.
- **Trusting the claim.** Jepsen keeps finding "serializable" systems that aren't (PostgreSQL 2020, MySQL/RDS 2023). Black-box checking is NP-hard in general for serializability and SI; VeriStrong and Boomslang push the practical limit, but checkers still need workloads designed to recover version order.

## 12. Lineage

```
1976  Eswaran et al.         two-phase locking, predicate locks
1995  Berenson et al.        "A Critique of ANSI SQL Isolation Levels": defines SI, names write skew (A5B)
1999  Adya (thesis)          generalized isolation via dependency graphs (G0, G1, G2…)
2004  Fekete, O'Neil, O'Neil read-only transaction anomaly under SI
2005  Fekete et al. (TODS)   two-consecutive-rw theorem; static "dangerous structure" analysis; TPC-C safe under SI
2008  Cahill, Röhm, Fekete   SSI: detect the structure at runtime with SIREAD locks (SIGMOD)
2011  PostgreSQL 9.1         first production SSI (Grittner & Ports)
2012  Ports & Grittner       VLDB paper: read-only opts, safe snapshots, summarization, < 7% vs SI
2020  Jepsen / Elle          black-box anomaly checking finds G2-item in PostgreSQL SERIALIZABLE
2023+ PolySI, Viper, VerIso, VeriStrong, Boomslang, ESSN, TxnSails
```

## 13. Hands-on (≤30 min)

`write_skew.py` (in this folder) reproduces SI write skew, the SSI abort, and two kinds of false positive on a scratch PostgreSQL. Output from PostgreSQL 18.4:

```
1) REPEATABLE READ (= snapshot isolation in PostgreSQL)
  A sees 2 on call, B sees 2 on call
  A COMMIT ok
  B COMMIT ok
  night doctors still on call: 0
2) SERIALIZABLE (= SSI)
  A sees 2 on call, B sees 2 on call
  A COMMIT ok
  B COMMIT -> SQLSTATE 40001: ERROR:  could not serialize access due to read/write dependencies among transactions
  night doctors still on call: 1
3) SERIALIZABLE, disjoint rows far apart in the index (day3 vs day1500)
  A's SIREAD locks: [('SIReadLock', 'page', 1), ('SIReadLock', 'tuple', 1)]
  outcome: A ok, B ok
4) SERIALIZABLE, disjoint rows on the same index leaf page (day3 vs day4)
  A's SIREAD locks: [('SIReadLock', 'page', 1), ('SIReadLock', 'tuple', 1)]
  outcome: A ok, B 40001
5) SERIALIZABLE, disjoint rows far apart, forced seq scan (relation SIREAD lock)
  A's SIREAD locks: [('SIReadLock', 'relation', 1)]
  outcome: A ok, B 40001
```

Run it:

```bash
initdb -D /tmp/pgssi -U postgres && pg_ctl -D /tmp/pgssi -o "-p 55432 -k ''" start
pip install psycopg2-binary
DSN="host=127.0.0.1 port=55432 user=postgres dbname=postgres" python3 write_skew.py
```

Things to try:
1. Set the table's `fillfactor` to 50 so updates become HOT (no new index entry). Does case 4 stop aborting?
2. Make B commit *before* A updates. Which edge does SSI find, and from which mechanism (SIREAD lock or MVCC visibility)?
3. Add a third read-only session that reads after A commits and before B writes. Recreate the batch/report anomaly at `REPEATABLE READ`, then run it with `SERIALIZABLE READ ONLY DEFERRABLE`.
4. Query `pg_locks WHERE mode = 'SIReadLock'` after A commits: the locks are still there while B runs.

## 14. Question ladder

**Mechanism**

1. Exactly when does PostgreSQL record the edge T2 →rw T1 in the doctors example?
2. How can SSI detect an rw-antidependency without any SIREAD lock?
3. Why must a SIREAD lock survive its owner's commit?
4. What is a safe snapshot, and what does a read-only transaction gain from one?

**Why**

5. Why can't a wr edge be the edge into the first-committing transaction of a cycle?
6. Why does PostgreSQL prefer to abort the pivot rather than T1 or T3?
7. Why does PostgreSQL wait for commit instead of aborting as soon as a dangerous structure appears?
8. Why does a sequential scan take a relation-level SIREAD lock rather than locking every tuple it reads?

**Counterfactual**

9. What if SSI used Cahill's two flags (inConflict/outConflict) instead of edge lists?
10. What if one writer in the doctors app ran at READ COMMITTED while the other used SERIALIZABLE?
11. If Alice and Bob each updated a shared row on_call_count instead of their own rows, would SI catch it?
12. Case 4 of the hands-on aborts on disjoint rows sharing an index leaf page. What change might stop that, and why?

**Adversarial**

13. How would you design a workload that makes SSI abort much more than 2PL would?
14. What does Jepsen's 2020 PostgreSQL finding (G2-item under SERIALIZABLE) tell you about relying on the level?
15. Can a long-idle session hurt other SERIALIZABLE transactions without holding any normal locks?

**Connection**

16. How is FoundationDB's OCC related to SSI?
17. How does an SSI abort storm relate to metastable failures?
18. Why is the read-only anomaly impossible under 2PL but possible under SI?

**Open**

19. Why hasn't anyone shipped exact cycle detection instead of SSI's conservative test?
20. What would make SSI hard to distribute across shards?

### Answers

<details><summary>1. Exactly when does PostgreSQL record the edge T2 →rw T1 in the doctors example?</summary>

When T1 executes its UPDATE of row 1: CheckForSerializableConflictIn finds T2's SIREAD lock on that tuple (or its page/relation) and records that T2 read a version T1 is replacing.

</details>

<details><summary>2. How can SSI detect an rw-antidependency without any SIREAD lock?</summary>

If the writer committed before the reader read, the reader's MVCC visibility check meets a newer version it may not see (its xmin isn't in the snapshot). That alone proves reader →rw writer.

</details>

<details><summary>3. Why must a SIREAD lock survive its owner's commit?</summary>

A concurrent transaction may later write that item; the edge reader → writer only appears at that write. If the mark vanished at commit, the edge (and the cycle) would be missed. It can be dropped once every transaction overlapping the reader has finished.

</details>

<details><summary>4. What is a safe snapshot, and what does a read-only transaction gain from one?</summary>

A snapshot for which no concurrent read-write transaction can become T_out of a structure with this reader as T1. On it, the read-only transaction takes no SIREAD locks and can never fail. DEFERRABLE waits until such a snapshot exists (90% within 6 s in Ports & Grittner).

</details>

<details><summary>5. Why can't a wr edge be the edge into the first-committing transaction of a cycle?</summary>

T_i →wr T_j means T_j read T_i's committed write, so c(T_i) < s(T_j) < c(T_j): T_i committed earlier, contradicting that T_j committed first.

</details>

<details><summary>6. Why does PostgreSQL prefer to abort the pivot rather than T1 or T3?</summary>

Aborting happens only after T3 commits. A retried pivot takes a new snapshot that includes T3's writes, so it can't re-form the same rw edge to T3. Aborting T1 could also work but is reserved for when the pivot already committed.

</details>

<details><summary>7. Why does PostgreSQL wait for commit instead of aborting as soon as a dangerous structure appears?</summary>

Under SI a structure T1 → T2 → T3 can only lie on a cycle if T3 commits first. If T1 or T2 commits before T3, there is no cycle through it, so aborting early would waste work.

</details>

<details><summary>8. Why does a sequential scan take a relation-level SIREAD lock rather than locking every tuple it reads?</summary>

It reads every row anyway, so tuple locks would cost memory proportional to the table, and new rows inserted later (phantoms) must also conflict. One relation lock covers both.

</details>

<details><summary>9. What if SSI used Cahill's two flags (inConflict/outConflict) instead of edge lists?</summary>

Still correct, but it can't check commit order (which partner committed first) or support safe-snapshot and summarization logic that needs specific partners, so false aborts go up.

</details>

<details><summary>10. What if one writer in the doctors app ran at READ COMMITTED while the other used SERIALIZABLE?</summary>

The READ COMMITTED transaction takes no SIREAD locks and is not checked, so its reads and writes don't create tracked edges. Write skew can happen again: SSI only guarantees serializability among SERIALIZABLE transactions.

</details>

<details><summary>11. If Alice and Bob each updated a shared row on_call_count instead of their own rows, would SI catch it?</summary>

Yes: both write the same row, so first-committer-wins aborts the second. That is the 'materialize the conflict' fix from Fekete et al. 2005: turn a predicate dependency into a ww conflict.

</details>

<details><summary>12. Case 4 of the hands-on aborts on disjoint rows sharing an index leaf page. What change might stop that, and why?</summary>

Make the updates HOT (lower fillfactor, update only non-indexed columns): no new index entry is inserted into the locked leaf page, so the page-level SIREAD lock isn't hit. Try fillfactor = 50.

</details>

<details><summary>13. How would you design a workload that makes SSI abort much more than 2PL would?</summary>

Many short transactions doing seq-scan reads on one table plus writes to it, or check-then-insert on one hot key. Relation-level SIREAD locks plus constant writes create rw edges both ways; with retries this can snowball into a retry storm.

</details>

<details><summary>14. What does Jepsen's 2020 PostgreSQL finding (G2-item under SERIALIZABLE) tell you about relying on the level?</summary>

The algorithm is sound but the implementation can miss edges: there, conflicts on freshly inserted rows were attributed to the wrong transaction. Invariants that matter deserve constraints or tests, and black-box checkers like Elle exist for this.

</details>

<details><summary>15. Can a long-idle session hurt other SERIALIZABLE transactions without holding any normal locks?</summary>

Yes. Its open transaction keeps the SIREAD state of everything that overlapped it alive, which consumes the predicate-lock table, forces summarization into pg_serial, and coarsens conflict detection for everyone.

</details>

<details><summary>16. How is FoundationDB's OCC related to SSI?</summary>

Both detect read-write conflicts instead of blocking. FDB aborts if any key range a transaction read was written by a transaction committing in between (a single rw edge into a committed writer); SSI waits for two consecutive rw edges, so it aborts less.

</details>

<details><summary>17. How does an SSI abort storm relate to metastable failures?</summary>

Each 40001 triggers a retry, which adds load and more overlapping transactions, which create more rw edges and more aborts. That positive feedback loop is the sustaining effect behind metastable failures; backoff and admission control break it.

</details>

<details><summary>18. Why is the read-only anomaly impossible under 2PL but possible under SI?</summary>

Under 2PL REPORT's shared locks would block CLOSE-BATCH or NEW-RECEIPT, forcing an order. Under SI REPORT reads a snapshot that includes CLOSE-BATCH but not NEW-RECEIPT, an order no serial schedule produces once NEW-RECEIPT commits.

</details>

<details><summary>19. Why hasn't anyone shipped exact cycle detection instead of SSI's conservative test?</summary>

It needs wr and ww edges too, plus graph search on the commit path under concurrency, which costs memory and latency. The reported abort reduction (up to ~40% for PSSI) hasn't justified that cost in a production engine. Open trade-off.

</details>

<details><summary>20. What would make SSI hard to distribute across shards?</summary>

SIREAD locks and edge lists live in one node's shared memory. Across shards you need to ship read sets, agree on commit order with skewed clocks, and keep marks alive across failures; production systems chose OCC or timestamp ordering instead.

</details>

## 15. Go deeper next

1. **Adya's generalized isolation levels (G0/G1/G2, G-single) and how Elle infers them from black-box histories**: the theory SSI's theorem lives in, and how Jepsen finds bugs.
2. **CockroachDB's timestamp cache and read refresh**: serializability across shards without SIREAD locks, and the clock-skew assumptions it rests on.
3. **Silo / OCC in in-memory engines (epoch-based commit, read-set validation)**: the single-node alternative that wins at high core counts.

## Sources

**Papers**
- Berenson, Bernstein, Gray, Melton, O'Neil, O'Neil. *A Critique of ANSI SQL Isolation Levels.* SIGMOD 1995. https://www.cs.umb.edu/~poneil/iso.pdf · https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/tr-95-51.pdf
- Fekete, Liarokapis, O'Neil, O'Neil, Shasha. *Making Snapshot Isolation Serializable.* ACM TODS 30(2), 2005. https://dsf.berkeley.edu/cs286/papers/ssi-tods2005.pdf · https://dl.acm.org/doi/abs/10.1145/1071610.1071615
- Cahill, Röhm, Fekete. *Serializable Isolation for Snapshot Databases.* SIGMOD 2008. https://dl.acm.org/doi/10.1145/1376616.1376690 (not read directly; details via Ports & Grittner)
- Ports, Grittner. *Serializable Snapshot Isolation in PostgreSQL.* PVLDB 5(12), 2012. https://arxiv.org/abs/1208.4179
- Kingsbury, Alvaro. *Elle: Inferring Isolation Anomalies from Experimental Observations.* VLDB 2020. https://arxiv.org/abs/2003.10554
- Huang et al. *Efficient Black-box Checking of Snapshot Isolation in Databases* (PolySI). VLDB 2023. https://arxiv.org/abs/2301.07313
- Ghasemirad et al. *VerIso.* PVLDB 18(5), 2025. https://arxiv.org/abs/2503.06284
- Cai et al. *VeriStrong.* VLDB 2026. https://arxiv.org/abs/2511.14067
- Zhang, Mu, Tan. *Making Transaction Isolation Checking Practical.* 2026. https://arxiv.org/abs/2604.20587
- Kitazawa et al. *Extended Serial Safety Net.* 2025. https://arxiv.org/abs/2511.22956
- Zhuang et al. *TxnSails.* 2025. https://arxiv.org/abs/2502.00991

**Code & docs**
- PostgreSQL docs, Transaction Isolation (13.2.3). https://www.postgresql.org/docs/current/transaction-iso.html
- PostgreSQL 9.1 release notes. https://www.postgresql.org/docs/9.1/release-9-1.html
- README-SSI. https://github.com/postgres/postgres/blob/master/src/backend/storage/lmgr/README-SSI
- predicate.c. https://github.com/postgres/postgres/blob/master/src/backend/storage/lmgr/predicate.c
- CockroachDB transactions. https://www.cockroachlabs.com/docs/stable/transactions
- FoundationDB developer guide. https://apple.github.io/foundationdb/developer-guide.html
- MySQL InnoDB isolation levels. https://dev.mysql.com/doc/refman/8.0/en/innodb-transaction-isolation-levels.html
- TiDB isolation levels. https://docs.pingcap.com/tidb/stable/transaction-isolation-levels
- YugabyteDB isolation levels. https://docs.yugabyte.com/preview/architecture/transactions/isolation-levels/

**Analyses & articles**
- Jepsen, PostgreSQL 12.3. https://jepsen.io/analyses/postgresql-12.3
- Jepsen, MySQL 8.0.34. https://jepsen.io/analyses/mysql-8.0.34
- pgsql-hackers SSI benchmark thread (2011). https://www.postgresql.org/message-id/4E9308380200002500041D03%40gw.wicourts.gov

**Couldn't verify**
- Cahill 2008 full text and its own benchmarks (paywalled/blocked; summarized via Ports & Grittner).
- The "up to 40%" abort reduction of cycle testing (PSSI) is quoted from Ports & Grittner, not checked at the source.
- Ports & Grittner's "10–20% CPU overhead for tracking read dependencies" applies to a specific configuration I did not pin down.
- The same-leaf-page explanation for case 4 of the hands-on is my reasoning; the abort itself is measured.
