# x86-TSO store buffers: why a store can be "passed" by a later load

## 0. Topic card

`Computer science · Hardware/architecture · x86-TSO, store buffers, store→load reordering, fences · hard`

## 0b. Plain English first

**Explain it simply.** Picture two office workers, Ana and Ben, sharing one whiteboard. Each has an outbox tray on their desk. When Ana wants to write something on the whiteboard, she doesn't walk over right away: she drops a note in her outbox and carries on working, and a runner later copies the notes onto the board, oldest first. That makes Ana fast, because she never waits for the walk. But when Ana *looks* at the whiteboard, she sees only what is already up there. Her own notes still sitting in her tray aren't visible to Ben, and Ben's tray isn't visible to her.

Every modern x86 processor core works this way. The outbox tray is called a **store buffer**. It lets a core keep running after it writes to memory, instead of stalling for tens of cycles while the write travels to the cache. The catch: a core's write can sit privately in its tray while the same core goes on to read something else from shared memory. To the rest of the machine, that read looks like it happened *before* the write, even though the program said write first.

**Everyday example.** Ana and Ben share one meeting room. The rule is: put up your "I want the room" sign, then check whether the other person's sign is up; if it isn't, take the room. Ana drops "Ana wants the room" in her outbox and immediately glances at the board: no Ben sign. Ben, at the same moment, drops "Ben wants the room" in his outbox and glances: no Ana sign. Both signs are still sitting in outboxes. Both walk into the room. The rule was sound; the outboxes broke it. The fix is a rule that says "empty your outbox before you look": that is a **fence**.

Now the same thing, technically.

## 1. Bare-minimum context

- **Sequential consistency (SC)**: every thread's operations happen in program order, interleaved into one global order. Lamport, 1979. The model programmers assume by default. ([Lamport 1979](https://www.microsoft.com/en-us/research/publication/make-multiprocessor-computer-correctly-executes-multiprocess-programs/))
- **Memory model**: the contract saying which values a load may return when several cores read and write shared memory.
- **Cache coherence (MESI)**: keeps every cache's copy of one line consistent. A core must own a line exclusively (an RFO, "read for ownership") before it may write it. Coherence is per-address; ordering across *different* addresses is the memory model's job.
- **Out-of-order core**: executes instructions as their inputs are ready, then *retires* them in program order. Stores cannot write the cache until retirement, because they might be on a mispredicted path.
- **Litmus test**: a 2–4 thread snippet plus an outcome; the question is whether the model allows it. ([herdtools7 / diy](https://github.com/herd/herdtools7))
- **Fence / barrier**: an instruction that forbids some reordering across it (`MFENCE`, a `LOCK`-prefixed instruction, ARM `DMB`).

## 1b. Real-world context (where, how, why)

**What it is, in one paragraph.** x86-TSO ("total store order") is the memory model of every Intel and AMD x86 processor. It equals sequential consistency with one exception: a load may complete before an earlier store *to a different address* becomes visible to other cores. The physical cause is the per-core FIFO store buffer. Owens, Sarkar and Sewell formalised it in 2009 as an abstract machine with exactly that buffer, and proved it equivalent to an axiomatic TSO model in the style of SPARC v8. ([TPHOLs 2009 paper](https://www.cl.cam.ac.uk/~pes20/weakmemory/x86tso-paper.tphols.pdf))

**Why it exists.** A store that misses in L1 needs exclusive ownership of the line first. That takes tens of cycles from L2/L3 and hundreds from another socket or DRAM. Without a buffer, the core would stall on every such store. The buffer also has to exist for speculation anyway: a store can't touch the cache until it retires. Letting *retired* stores keep sitting in the buffer, while later loads proceed, is nearly free performance. The price is the one reordering TSO allows. Intel's own manual states it as: "Reads may be reordered with older writes to different locations but not with older writes to the same location." (Intel SDM rule as quoted in Owens et al. §2.3, principle P4.)

**Where it's used.**

| System | Role the store-load rule plays there |
|---|---|
| Every x86 CPU (Intel Skylake: 56 store-buffer entries; Golden Cove: 114) | The hardware itself; buffer size bounds how many stores can be in flight ([WikiChip](https://en.wikichip.org/wiki/intel/microarchitectures/skylake%20(server)), [Wikipedia: Golden Cove](https://en.wikipedia.org/wiki/Golden_Cove)) |
| C/C++ compilers (GCC, Clang) | Map C++11 atomics to x86: only `seq_cst` stores/fences emit a locked instruction, everything else is a plain `MOV` |
| JVM (HotSpot) | A Java `volatile` store needs a StoreLoad barrier after it; on x86 that is a locked instruction or `MFENCE` ([JSR-133 Cookbook](https://gee.cs.oswego.edu/dl/jmm/cookbook.html)) |
| Linux kernel | `smp_mb()` is the only barrier that orders a prior store against a later load; `smp_load_acquire`/`smp_store_release` don't ([memory-barriers.txt](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/memory-barriers.txt)) |
| Apple Rosetta 2 | Apple Silicon has a hardware TSO mode so translated x86 code keeps x86 ordering without a fence on every access (the hands-on below exploits this) |
| RISC-V `Ztso` | Optional extension defining RVTSO as a delta from the weak RVWMO model, so x86-style code can be ported or emulated cheaply |
| Lock-free libraries (hazard pointers, Dekker-style flags, seqlocks) | Exactly the code that breaks if the StoreLoad fence is left out |

**How it's used.** Practitioners never touch the store buffer directly. They pick a memory order and the compiler picks the instruction. What Clang 21 emits for the same C11 source (compiled during this dive):

```c
atomic_store(&x, v);                                   // x86: xchg  %edi, x(%rip)     ARM: stlr w0,[x8]
atomic_store_explicit(&x, v, memory_order_release);    // x86: mov   %edi, x(%rip)     ARM: stlr w0,[x8]
atomic_load(&x);                                       // x86: mov   x(%rip), %eax     ARM: ldar w0,[x8]
atomic_thread_fence(memory_order_seq_cst);             // x86: lock orl $0,-64(%rsp)   ARM: dmb ish
```

On x86 the `seq_cst` store is the only one that costs anything, because it's the only one that needs the StoreLoad order TSO doesn't give for free. The fence is a locked OR to a dead stack slot, not `MFENCE`.

**When to use it / when not.** Reach for a `seq_cst` store or full fence only when a thread writes one location and then must read a *different* location that another thread writes, and correctness depends on at least one of them seeing the other (Dekker, Peterson, hazard-pointer publish-then-recheck, "set flag then check if someone is sleeping"). For publish/consume patterns (write data, then flag; read flag, then data) release/acquire is enough and is free on x86. A sign you picked wrong: a lock-free algorithm that works on a single core and fails under load, or `seq_cst` everywhere with a hot `xchg` in the profile.

**Who should care.** Anyone writing lock-free code, synchronisation primitives, kernels, JIT/compiler backends, emulators (x86-on-ARM), or porting x86 code to ARM, where previously hidden ordering bugs appear.

## 2. The one-liner — and what it hides

> "x86 is strongly ordered; only stores can be reordered after loads."

What it hides:

1. **Which direction.** It is a *later load* passing an *earlier store* to a different address (W→R). Store→store, load→load and load→store stay ordered.
2. **Same address is different.** A core always sees its own latest buffered store (store-to-load forwarding). So the reordering is invisible to single-threaded code.
3. **Why fences cost tens of cycles.** A fence or locked instruction must wait for the whole buffer to drain to L1, so its cost depends on how many store misses are pending.
4. **Loads still execute out of order.** The core *speculatively* runs loads early and replays them if another core invalidates the line before retirement. Load→load order is an illusion maintained in hardware.
5. **`LFENCE`/`SFENCE` don't help.** For ordinary write-back memory they're no-ops in the model; only `MFENCE` or a `LOCK`ed instruction orders store-then-load.

## 3. The problem

Lamport's SC is the obvious contract, but enforcing it literally means a core can't let a load run until every earlier store is globally visible. A store miss costs an RFO: roughly 15–20 cycles to L2, 40–80 to L3, a few hundred to DRAM or a remote socket (typical ranges, not from one source). With one store every few instructions, stalling on each would cut throughput by large factors.

So hardware gave every core a private FIFO store buffer: stores retire into it, drain to L1 in order, and later loads go ahead. This is invisible to a single thread (forwarding makes it read its own stores) and to most multi-threaded code. It breaks one family of algorithms: those that **write my flag, then read yours**.

Intel's manual, as quoted in the x86-TSO paper (Example 7-3, "Loads May be Reordered with Older Stores"):

```
proc 0:  MOV [x] ← 1
         MOV EAX ← [y]
proc 1:  MOV [y] ← 1
         MOV EBX ← [x]
Allowed: EAX = 0 ∧ EBX = 0
```

Under SC, at least one store is first in the global order, so at least one load sees 1. Under TSO both loads can see 0: each store is still in its own buffer when the other core's load reads memory. Dekker's and Peterson's mutual-exclusion entry protocols are exactly this pattern, so on x86 both threads can enter the critical section.

The second problem was documentary. Before 2008–09, Intel's and AMD's manuals described "processor ordering" in informal prose that was ambiguous, and in places too weak or contradicted by real hardware. That is what pushed Owens, Sarkar and Sewell to give x86 a precise model that matched both the vendors' litmus examples and observed behaviour.

## 4. Mental model

**Picture:** each core has a private conveyor belt (FIFO) between itself and one shared memory. Writes go on the belt; the belt delivers them in order, whenever it likes. Reads first look at your own belt (newest matching entry wins), then at memory. A fence means "stop until your belt is empty." A locked instruction means "grab the global lock, empty your belt, do the read-modify-write directly on memory, empty again, release."

That is exactly the x86-TSO abstract machine:

- "p can write v to its write buffer for address a at any time."
- "p can read v from its write buffer for address a if p is not blocked and has v as the newest write to a in its buffer."
- "p can read v from memory at address a if p is not blocked, has no buffered writes to a, and the memory does contain v at a."
- "if p is not blocked, it can silently dequeue the oldest write from its write buffer to memory."
- "if p's write buffer is empty, it can execute an MFENCE."

**Where the picture breaks.**

- Real hardware has no single shared memory: it has per-core caches with a coherence protocol. The model works because coherence makes the L1s behave like one memory once a store has left the buffer: x86 stores become visible to all other cores at once (multi-copy atomic for other cores).
- Loads in real cores are not executed in order. They run speculatively early; the core snoops invalidations and replays a load (a "memory-ordering machine clear") if its line was stolen before it retired. The model hides this; it shows up only as performance.
- The real buffer is finite (56 entries on Skylake). The model's buffer is unbounded; a full buffer just stalls the core.
- Non-temporal stores, write-combining memory and string ops are weaker than the model. Intel's rules list them as exceptions to "writes are not reordered with other writes."

## 5. The mechanism, traced

One run of the SB test on two cores, x and y in different cache lines, both initially 0 in memory and in nobody's buffer. Assume each line currently lives in the *other* core's cache (the worst case for the stores).

```
            Core 0                         Core 1
 t0   ST [x]=1 → SB0: [x=1]          ST [y]=1 → SB1: [y=1]
      (RFO for line x issued;         (RFO for line y issued;
       ~40+ cycles to complete)        ~40+ cycles)
 t1   LD [y]: SB0 has no y →          LD [x]: SB1 has no x →
      read cache/memory: y = 0        read cache/memory: x = 0
      EAX = 0                         EBX = 0
 t2   both loads retire. Both stores are still in their buffers.
 t3   RFO completes, SB0 drains:      RFO completes, SB1 drains:
      memory x = 1                    memory y = 1
 final: EAX = 0, EBX = 0   ← impossible under SC, legal under TSO
```

The step-by-step version, in the abstract machine's terms:

| Step | Event (TSO rule) | SB0 | SB1 | Memory x,y | EAX | EBX |
|---|---|---|---|---|---|---|
| 0 | init | – | – | 0,0 | – | – |
| 1 | P0 write x=1 into its buffer | x=1 | – | 0,0 | – | – |
| 2 | P1 write y=1 into its buffer | x=1 | y=1 | 0,0 | – | – |
| 3 | P0 reads y: no y in SB0 → memory | x=1 | y=1 | 0,0 | 0 | – |
| 4 | P1 reads x: no x in SB1 → memory | x=1 | y=1 | 0,0 | 0 | 0 |
| 5 | SB0 drains (dequeue oldest) | – | y=1 | 1,0 | 0 | 0 |
| 6 | SB1 drains | – | – | 1,1 | 0 | 0 |

**With MFENCE** after each store: step 3 can't happen until SB0 is empty, so x=1 is in memory before P0 reads y. Whichever core's fence finishes second is guaranteed to see the other's store. The outcome 0/0 disappears.

**Store forwarding** (same address): if P0 instead did `ST [x]=1; LD [x]`, the load hits SB0's newest x entry and returns 1, even though memory still holds 0. A core never sees its own stores out of order.

**What real cores add.** A load can't simply skip ahead if an older store's address isn't known yet: maybe they alias. Cores predict "no alias" (memory disambiguation), run the load early, and check when the store address resolves; on a mismatch they flush and re-execute. That prediction is what *Speculative Store Bypass* (Spectre variant 4, CVE-2018-3639) abuses: the load transiently reads a stale value it should have gotten forwarded from the store.

## 6. The math

A TSO execution is a set of memory events with two orders:

- `<p` **program order**: per thread, the order instructions appear.
- `<m` **memory order**: one total order over all events, the order they hit shared memory.

SC demands `<m` respect all of `<p`. TSO (SPARC v8 style, which Owens et al. prove equivalent to the x86-TSO buffer machine) demands only:

<div class="eq">L₁ &lt;<sub>p</sub> L₂ ⇒ L₁ &lt;<sub>m</sub> L₂ &nbsp;&nbsp; L &lt;<sub>p</sub> S ⇒ L &lt;<sub>m</sub> S &nbsp;&nbsp; S₁ &lt;<sub>p</sub> S₂ ⇒ S₁ &lt;<sub>m</sub> S₂<br><small>→ in plain terms: load→load, load→store and store→store program order is kept globally. The fourth pair, store→load, is missing.</small></div>

Fences put the missing edge back:

<div class="eq">S &lt;<sub>p</sub> F &lt;<sub>p</sub> L ⇒ S &lt;<sub>m</sub> L<br><small>→ in plain terms: a store before an MFENCE (or locked op) hits memory before any load after it.</small></div>

And the value rule, which is where the store buffer lives:

<div class="eq">val(L) = val( max<sub>&lt;m</sub> { S : addr(S) = addr(L) ∧ (S &lt;<sub>m</sub> L ∨ S &lt;<sub>p</sub> L) } )<br><small>→ in plain terms: a load returns the latest store to its address that is either already in memory, or earlier in its own thread. The second option is store forwarding: your own pending store counts even if it is not in memory yet.</small></div>

**Why this form.** Drop the `S <p L` disjunct and a thread could read an older value than its own last write: single-threaded code would break. Add `S <p L ⇒ S <m L` and you're back at SC, which would forbid the buffer. The value rule's "or earlier in my own thread" is precisely what lets a store be in the buffer (not yet in `<m`) yet visible to its own core.

**Checking SB.** Events: a = W x 1, b = R y, c = W y 1, d = R x, with a <p b and c <p d. For EAX = EBX = 0 we need b <m c (b reads y before c writes it) and d <m a. Under SC, a <m b and c <m d too, giving a <m b <m c <m d <m a: a cycle, so no total order exists. Under TSO the W→R edges a→b and c→d aren't required, so the order b, d, a, c (both reads first, then both writes) is a valid total order. With a fence, a <m b and c <m d come back and the cycle returns.

Of the four (EAX, EBX) outcomes, SC allows 3 and TSO allows all 4.

**How big must the buffer be?** Little's law: entries in flight = store rate × time each spends in the buffer. At 1 store/cycle and ~50 cycles to drain a store that misses to L3, you need ~50 entries to never stall. Skylake has 56, Golden Cove 114. (This is a back-of-envelope sizing argument, not a vendor statement; real drain times vary a lot.)

**Fence cost.** A fence waits for the buffer to drain, so its latency ≈ time to retire every pending store: near-free with an empty buffer, hundreds of cycles behind a pending DRAM miss. uops.info's isolated measurements: `MFENCE` throughput 33 cycles on Skylake, 38 on Alder Lake-P, ~58 on Zen 4; `XCHG m64,r64` throughput 18 on Skylake and 17 on Alder Lake-P. ([MFENCE](https://www.uops.info/html-instr/MFENCE.html), [XCHG](https://www.uops.info/html-instr/XCHG_M64_R64.html))

## 7. Why it works

The core insight: **store→load is the only reordering that buys a lot and breaks little.**

- It buys a lot because stores are the slow side (RFO, cache misses) and nothing in the same thread depends on a store finishing, only on its *value*, which forwarding provides.
- It breaks little because most synchronisation is "publish then flag" (store→store) and "check flag then read" (load→load). Both remain ordered on x86, so release/acquire costs nothing.

Ablation:

- **Remove FIFO drain** (let buffers drain out of order) → store→store reordering → you get PSO (SPARC partial store order). Message passing breaks: a reader sees the flag before the data.
- **Remove forwarding** → a thread reads stale values of its own writes; every store then needs to drain before a later load to the same address: a huge stall.
- **Remove the single shared memory** (let a store become visible to some cores before others) → IRIW ("independent reads of independent writes") can disagree on the order of two writes. POWER allows that; x86 doesn't.
- **Remove load→load ordering** (ARM/POWER do) → message passing needs an acquire on the reader side.
- **Remove the buffer entirely** → SC, at the cost of stalling on every store miss.

## 8. Design knobs & alternatives

| Model | W→R | W→W | R→R / R→W | Multi-copy atomic | Who |
|---|---|---|---|---|---|
| SC | ordered | ordered | ordered | yes | MIPS R10000 (with speculation), textbooks |
| TSO | **reorders** | ordered | ordered | other-MCA | x86, SPARC TSO, RISC-V Ztso, Apple TSO mode |
| PSO | reorders | **reorders** | ordered | other-MCA | SPARC PSO |
| ARMv8 / RVWMO | reorders | reorders | reorders | other-MCA (since the 2017 ARMv8 revision) | Arm, RISC-V |
| POWER | reorders | reorders | reorders | **no** | IBM POWER |

Knobs inside an x86 core:

- **Store buffer depth** (42 → 56 → 114 entries over Broadwell → Skylake → Golden Cove): deeper hides longer misses and more bursty store streams, but a fence then has more to drain.
- **Which barrier**: `MFENCE` also orders non-temporal and write-combining stores and `CLFLUSH`, so it is heavier than strictly needed for ordinary memory. Compilers use `XCHG` for `seq_cst` stores and `lock or $0,(%rsp)` for `seq_cst` fences (seen in Clang 21 output above). The JSR-133 cookbook notes "any lock-prefixed instruction can be used as a StoreLoad barrier".
- **Where to put the fence**: C++ `seq_cst` mapping puts it on the store (`XCHG`) so loads stay plain `MOV`. Loads are far more common than stores, so that is the cheaper side.

Alternatives to paying for the fence:

- **Asymmetric fences**: the fast path skips the fence and the slow path forces the other thread to serialise. On Linux that's `membarrier()`, which hazard-pointer and RCU-style libraries use. Trades a cheap common case for an expensive rare one.
- **Avoid store-then-load-other-location** entirely: use a single atomic read-modify-write (CAS on one word) instead of two flags.

## 9. Where it breaks

- **Dekker / Peterson with plain variables.** Both threads in the critical section. Needs a StoreLoad fence between "set my flag" and "read yours".
- **Acquire/release is not enough for SB.** A release store followed by an acquire load to a different location may still reorder. This is the most common misconception among people who learned "x86 is strong, use acquire/release".
- **`volatile` in C/C++ is not a fence.** It stops compiler reordering of volatile accesses, but emits plain `MOV`s, so the hardware still reorders.
- **`LFENCE` and `SFENCE` don't fix SB.** In x86-TSO they're no-ops for ordinary memory; `LFENCE` is useful as a speculation barrier (Spectre), `SFENCE` for non-temporal stores.
- **Non-temporal stores (`MOVNT*`) and WC memory** are weakly ordered even on x86; a publish via NT store needs `SFENCE` before the flag.
- **Speculative Store Bypass (CVE-2018-3639)**: the disambiguation predictor lets a load transiently skip an older store to the same address, and the stale value leaks via cache timing. The architectural model is intact; the microarchitecture isn't.
- **Porting x86 → ARM.** Code that "worked" relied on free load→load and store→store order. On ARM, message passing without acquire/release breaks. Emulators (Rosetta, FEX, Windows on Arm x86 emulation) must either add barriers or use a hardware TSO mode.
- **Fence cost under contention.** Agner Fog: "A LOCK prefix typically costs more than a hundred clock cycles, even on single-processor systems." That figure is from older cores and contended cases; uops.info's isolated modern numbers are 17–18 cycles throughput for `XCHG`. Both are right for their conditions, so measure in context.

## 10. In the wild

- **GCC/Clang**: `seq_cst` store → `XCHG`; `seq_cst` fence → `lock or` on a stack slot; acquire/release/relaxed → `MOV`. cppreference: on x86, `atomic_thread_fence` issues "no CPU instructions" except for `seq_cst`.
- **HotSpot JVM**: volatile store = `MOV` + StoreLoad barrier, implemented as a locked add on the stack rather than `MFENCE`, following the cookbook's guidance that locked ops are preferable.
- **Linux**: `smp_mb()` is the full barrier; `smp_store_mb()` "assigns the value to the variable and then inserts a full memory barrier after it" — the Dekker idiom used by wait/wake paths (set state, then check condition).
- **Apple Silicon + Rosetta 2**: a per-thread hardware TSO mode, so translated x86 binaries keep x86 ordering. The hands-on below shows an x86 binary on an M4 behaving exactly like x86-TSO.
- **RISC-V Ztso**: an ISA-level TSO option so x86-heavy software can be ported or translated without fences everywhere.
- **Kotlin, Java, C++ test suites**: litmus runners (LitmusKt, jcstress) run SB/MP tests on real hardware to catch compiler mapping bugs.

## 11. Frontier (what's new)

x86-TSO itself is settled: the 2009 model has held up and Intel's manuals were rewritten to match. Active work moved to (a) speculation-aware models, (b) testing compilers and languages against hardware models, (c) machine-checked architecture semantics, and (d) teaching and automating weak-memory reasoning. The 2024–26 output specifically on x86 store buffers is thin; these are the recent pieces found:

- **Su & Colvin, "Weak Memory Model Formalisms: Introduction and Survey"** — arXiv 2025, Concurrency and Computation: Practice and Experience 2026. Survey of operational, axiomatic and other formalisms using simplified x86 as the running example. [arXiv:2508.04115](https://arxiv.org/abs/2508.04115) (CC BY 4.0)
- **Smith, "Detecting speculative data flow vulnerabilities using weakest precondition reasoning"** — TASE 2025. Weakest-precondition analysis for Spectre-STL (speculative store bypass) and Spectre-PSF, checked against prior litmus tests. [arXiv:2504.19128](https://arxiv.org/abs/2504.19128)
- **Lochmelis et al., "LitmusKt: Concurrency Stress Testing for Kotlin"** — FSE 2025 Demo. A litmus DSL run on Kotlin/Native and JVM; found compiler bugs since fixed. [arXiv:2501.07472](https://arxiv.org/abs/2501.07472)
- **Jain & Purandare, "Assessing LLMs in Comprehending and Verifying Concurrent Programs across Memory Models"** — arXiv 2025. LLMs struggle with TSO/PSO verification on 25 litmus tests (small evaluation). [arXiv:2501.14326](https://arxiv.org/abs/2501.14326)
- **Linux kernel memory model OOTA RFC** (Jan 2025): proposes ruling out out-of-thin-air values by axiom in the kernel model. [LKML](https://lkml.iu.edu/hypermail/linux/kernel/2501.1/01175.html)
- Anchor (2022): **Ponce-de-León & Kinder, "Cats vs. Spectre"**, IEEE S&P 2022: an axiomatic model of speculative store forwarding in the herd/cat framework. [arXiv:2108.13818](https://arxiv.org/abs/2108.13818)

Unverified leads: a Cambridge "Archsem" 2025 manuscript (mechanised Arm-A/RISC-V semantics, [PDF](https://www.cl.cam.ac.uk/~pes20/Stuff/2025-archsem-paper.pdf)), and an ACM TOPLAS paper on parametrised verification for eTSO (DOI 10.1145/3776680), whose details couldn't be confirmed.

## 11b. Open problems

- **Out-of-thin-air in C++.** The C++ standard only says implementations "should" not produce OOTA values; Boehm's [P1217](https://wg21.link/P1217) argues this was never meaningfully prohibited. Forbidding load→store reordering everywhere would fix it but costs ARM/POWER performance; the promising semantics (Lahav et al.) rule it out at the price of a complex model. Still open for C++.
- **Hardware runs as evidence.** Litmus tests on real chips show only what the chip does, not everything the model allows, so they're weak evidence for compiler correctness ([arXiv:2310.12337](https://arxiv.org/abs/2310.12337)). That conflicts with common practice of validating models by hardware runs.
- **Speculation + memory models.** Spectre-STL shows the architectural model isn't the whole security story. Axiomatic (Cats vs. Spectre) and weakest-precondition (Smith) approaches coexist without a reconciled standard.
- **Fence cost isn't a number.** It depends on pending misses, contention and microarchitecture. There is no agreed benchmark, which makes "strong vs weak model" performance arguments hard to settle.
- **Translation layers.** x86-on-ARM emulators either need hardware TSO (Apple) or must insert barriers conservatively; doing it minimally and soundly is an active engineering problem.

## 12. Lineage

- **1979** Lamport defines sequential consistency.
- **1991–92** SPARC v8 defines TSO and PSO formally; Sindhu et al.'s axioms.
- **1990s–2000s** x86 "processor ordering" described informally in Intel/AMD manuals; ambiguous and partly wrong.
- **2007–08** Intel's memory-ordering white paper and SDM rev-29 litmus examples (including Example 7-3).
- **2009** Owens, Sarkar, Sewell: x86-TSO (TPHOLs), store-buffer machine ≡ axiomatic TSO; CACM 2010 version.
- **2011** C++11 / C11 memory model; Batty et al. formalise it and the x86 mapping.
- **2017–18** ARMv8 becomes other-multi-copy-atomic; Pulte et al. POPL 2018.
- **2018** Speculative Store Bypass (Spectre v4).
- **2020** Apple M1 ships a hardware TSO mode for Rosetta 2.
- **2022–25** Speculation-aware models (Cats vs. Spectre, Smith 2025), language litmus testing (LitmusKt), surveys (Su & Colvin).

## 13. Hands-on (≤30 min)

`code/litmus.c` runs the SB test (and an MP test) two million times with two threads and counts forbidden-under-SC outcomes. x, y, and the result slots each sit on their own 128-byte line.

```bash
cc -O2 -pthread code/litmus.c -o sb                 # native
cc -O2 -pthread -arch x86_64 code/litmus.c -o sb_x86   # Apple Silicon: x86 code under Rosetta (TSO mode)
./sb sb 2000000; ./sb sb-fence 2000000; ./sb mp 2000000
```

Results on an Apple M4 Pro, measured while writing this dive:

| Binary | SB (no fence) | SB + `seq_cst` fence | MP |
|---|---|---|---|
| native arm64 | 1,015,973 / 2,000,000 (50.8%) | 0 | 0 |
| x86_64 under Rosetta (hardware TSO) | 1,989,118 / 2,000,000 (99.5%) | 0 | 0 |

What to see:

- SB's "impossible" 0/0 isn't rare: in a tight loop where both stores miss, it is the *common* case. Per-run rates depend heavily on the harness; an earlier run with x and y on one cache line gave 99.96% natively.
- One `seq_cst` fence drives it to zero on both models.
- MP stayed at 0 even natively. ARM *allows* it, but this harness on this core didn't show it; absence in a test isn't proof of a guarantee (see open problems).

Extend it: compile with `-S -target x86_64-linux-gnu` and confirm the fence becomes `lock orl $0,-64(%rsp)`; replace the fence with `memory_order_release`/`acquire` and watch SB come back.

## 14. Question ladder

**Mechanism**
1. In the SB test, at the moment Core 0 reads y, where exactly is the value x=1?
2. What does a load check first, and what happens if it finds a match?
3. Why must a fence wait for *all* buffered stores, not just ones to the address it cares about?
4. How does an x86 core keep loads in order while executing them out of order?

**Why**
5. Why did hardware architects pick store→load as the one allowed reordering?
6. Why do compilers put the `seq_cst` cost on the store (`XCHG`) rather than on the load?
7. Why is `lock or $0,(%rsp)` used as a fence instead of `MFENCE`?

**Counterfactual**
8. If store buffers drained out of order, which common pattern breaks first?
9. If there were no store-to-load forwarding, what would single-threaded code see?
10. If x86 allowed IRIW, what would change for programmers?

**Adversarial**
11. Write a Peterson lock trace on x86 where both threads enter.
12. How does Speculative Store Bypass leak data without violating x86-TSO?
13. A colleague "fixes" Dekker with `SFENCE`. What happens?

**Connection**
14. How does TSO relate to C++ `memory_order_seq_cst` vs `acq_rel`?
15. What breaks when x86 code is translated to ARM without a TSO mode?
16. How does Linux's `smp_store_mb()` connect to the wait/wake pattern?

**Open**
17. Can a language model rule out out-of-thin-air values without penalising ARM/POWER?
18. How should we measure the "cost of a fence" so model comparisons are fair?

### Answers

<details><summary>1</summary>In Core 0's store buffer. The store has retired but hasn't drained to L1, typically because the RFO for line x hasn't completed. No other core can see it.</details>

<details><summary>2</summary>Its own store buffer, newest matching entry first. On a match it takes that value (store-to-load forwarding) and doesn't read memory. With no match it reads cache/memory.</details>

<details><summary>3</summary>The buffer is FIFO and the fence's promise is about all prior stores versus all later loads, across any addresses. Also, the hardware can't know which address another thread will look at.</details>

<details><summary>4</summary>Loads execute speculatively early; the core tracks the lines they read and, if another core invalidates one before the load retires, it flushes and replays (a memory-ordering machine clear). Architecturally loads appear in order.</details>

<details><summary>5</summary>Stores are the slow side (ownership misses), nothing in the same thread needs a store to be globally visible (only its value, which forwarding provides), and the common sync patterns, publish-then-flag and check-then-read, don't depend on W→R order.</details>

<details><summary>6</summary>Loads outnumber stores, so one expensive instruction per seq_cst store and a plain MOV for every seq_cst load is cheaper overall. Either placement restores the store→load edge.</details>

<details><summary>7</summary>Any locked instruction drains the buffer and orders like a full barrier for ordinary memory. MFENCE additionally orders weakly-ordered memory types and is slower in isolation (uops.info: 33 vs ~18 cycles throughput on Skylake). The stack slot is private, so there's no contention.</details>

<details><summary>8</summary>Message passing: write data, then flag. A reader could see flag=1 and stale data. That's the PSO model.</details>

<details><summary>9</summary>A load after a store to the same address would return the old memory value until the buffer drained, unless the core stalled. Either correctness breaks or every such pair stalls.</details>

<details><summary>10</summary>Two readers could disagree on the order of two independent writes. Reasoning about "the" order of writes would stop working; algorithms that rely on a global write order (e.g., some consensus-style flags) would need fences on the reader side, as on POWER.</details>

<details><summary>11</summary>T0: flag0=1 (buffered); turn=1 (buffered); read flag1 → 0 from memory → enter. T1: flag1=1 (buffered); turn=0 (buffered); read flag0 → 0 → enter. Both in. Fix: a full fence after the stores, before the reads.</details>

<details><summary>12</summary>The predictor lets a load run before an older store's address resolves. If they actually alias, the load transiently gets the old value; it's squashed and re-executed, so the architectural result is correct, but the transient value can be used to touch a cache line that leaks it via timing.</details>

<details><summary>13</summary>Nothing changes. SFENCE orders stores against stores (relevant for NT stores); it doesn't stop a later load from completing before the buffered store drains. Use MFENCE or a locked op.</details>

<details><summary>14</summary>acq/rel are free on x86 (plain MOV) because TSO already gives R→R, R→W and W→W. seq_cst adds the W→R edge, so seq_cst stores (or fences) cost a locked instruction.</details>

<details><summary>15</summary>Everything that relied on free ordering: message passing without acquire/release, double-checked init, flag polling. Emulators must insert barriers on ordinary loads/stores, or run in a hardware TSO mode.</details>

<details><summary>16</summary>A waiter sets its state (store) then checks the condition (load); the waker sets the condition then checks the waiter state. That's SB; without a full barrier both can miss each other and the waiter sleeps forever. smp_store_mb() puts the full barrier after the store.</details>

<details><summary>17</summary>Open. Forbidding load→store reordering is simple but costs performance on weak hardware; semantic approaches (promising semantics) exclude OOTA but are complex and haven't been adopted into C++.</details>

<details><summary>18</summary>Open. Fence cost depends on buffer occupancy, pending misses, contention and core design. Isolated microbenchmarks (uops.info) and contended application traces give very different numbers.</details>

## 15. Go deeper next

1. **Memory disambiguation and store-to-load forwarding stalls** — how the load/store queues predict aliasing, partial-overlap penalties, and Spectre v4.
2. **The C++11 memory model and out-of-thin-air** — release sequences, `seq_cst` total order, and the promising semantics.
3. **Hazard pointers and membarrier()** — the main real-world case where a StoreLoad fence is on the hot path, and how asymmetric fences remove it.

## Sources

**Papers**
- Owens, Sarkar, Sewell, "A Better x86 Memory Model: x86-TSO", TPHOLs 2009 — https://www.cl.cam.ac.uk/~pes20/weakmemory/x86tso-paper.tphols.pdf · tech report https://www.cl.cam.ac.uk/techreports/UCAM-CL-TR-745.pdf · DOI https://doi.org/10.1007/978-3-642-03359-9_27
- Sewell et al., "x86-TSO: a rigorous and usable programmer's model for x86 multiprocessors", CACM 2010 — https://dl.acm.org/doi/10.1145/1785414.1785443
- Lamport, "How to Make a Multiprocessor Computer That Correctly Executes Multiprocess Programs", 1979 — https://www.microsoft.com/en-us/research/publication/make-multiprocessor-computer-correctly-executes-multiprocess-programs/
- Pulte et al., "Simplifying ARM Concurrency", POPL 2018 — https://research-repository.st-andrews.ac.uk/handle/10023/12179
- Ponce-de-León & Kinder, "Cats vs. Spectre", S&P 2022 — https://arxiv.org/abs/2108.13818
- Su & Colvin, survey, 2025 — https://arxiv.org/abs/2508.04115
- Smith, TASE 2025 — https://arxiv.org/abs/2504.19128
- Lochmelis et al., LitmusKt, FSE 2025 — https://arxiv.org/abs/2501.07472
- Jain & Purandare, 2025 — https://arxiv.org/abs/2501.14326
- Hardware litmus vs compilers — https://arxiv.org/abs/2310.12337
- Boehm, P1217 — https://wg21.link/P1217

**Code / docs**
- Linux memory-barriers.txt — https://raw.githubusercontent.com/torvalds/linux/master/Documentation/memory-barriers.txt
- JSR-133 Cookbook — https://gee.cs.oswego.edu/dl/jmm/cookbook.html
- C/C++11 mappings to processors — https://www.cl.cam.ac.uk/~pes20/cpp/cpp0xmappings.html
- cppreference atomic_thread_fence — https://www.cppreference.com/c/atomic/atomic_thread_fence
- uops.info MFENCE — https://www.uops.info/html-instr/MFENCE.html · XCHG — https://www.uops.info/html-instr/XCHG_M64_R64.html
- Agner Fog instruction tables — https://www.agner.org/optimize/instruction_tables.pdf
- herdtools7 — https://github.com/herd/herdtools7
- Arm on LDAPR/RCpc — https://developer.arm.com/community/arm-community-blogs/b/tools-software-ides-blog/posts/enabling-rcpc-in-gcc-and-llvm
- LKML OOTA RFC — https://lkml.iu.edu/hypermail/linux/kernel/2501.1/01175.html

**Articles**
- WikiChip Skylake — https://en.wikichip.org/wiki/intel/microarchitectures/skylake%20(server)
- Wikipedia Golden Cove — https://en.wikipedia.org/wiki/Golden_Cove
- Just Software Solutions, Intel memory ordering and C++ — https://www.justsoftwaresolutions.co.uk/threading/intel-memory-ordering-and-c++-memory-model.html
