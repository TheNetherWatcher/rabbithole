# eBPF verifier: abstract interpretation over register types and tnum/range bounds, state pruning, bounded loops, and the CVE bug class

`Computer science · OS/kernels · eBPF verifier · hard` · 2026-11-07

> Before an eBPF program runs in the kernel, the verifier **walks every path** tracking each register as a type plus a bit pattern and ranges. It rejects any path that could go out of bounds, and only finishes within its **1,000,000-instruction** budget because it **prunes** paths whose state is contained in one already proven safe.

**Why it matters:** it is the only thing between user-supplied code and kernel memory in Cilium, Falco, Katran and sched_ext, and every soundness bug in it has been a potential root exploit.

Interactive page: [index.html](index.html). Hands-on script: [verifier_sim.py](verifier_sim.py).


## 0b. Plain English first: An inspector reads every robot's manual before it enters the airport

Imagine a busy airport that lets outside contractors bring their own robots into the secure zone behind security, to sort bags faster. The airport can't watch every robot every second, and one rogue robot wandering onto a runway would be a disaster. So before any robot gets in, an inspector reads its complete instruction manual and checks one thing: is there *any* sequence of events, any combination of bag sizes and flight numbers, in which this robot would walk somewhere it isn't allowed, or never stop walking? If the inspector can't rule that out, the robot stays outside. No exceptions, no "it worked in testing." 

The inspector doesn't follow one real day of bags. They follow every possible day at once, using rough notes instead of exact values: "the bag weight is somewhere between 0 and 32 kg", "this flight number is even". When the manual says "if the bag is over 23 kg, take it to the heavy belt", the inspector splits their notes into two worlds, one where the bag is heavy and one where it isn't, and keeps going in both. To stop the worlds multiplying forever, whenever they reach a spot they've already checked with notes that were at least as loose as their current ones, they stop: anything that was safe then is safe now. 

That inspector is the **eBPF verifier**. The robots are small programs people load into the Linux kernel to filter network traffic, trace performance, or enforce security policy, running at full speed with no sandbox around them. The verifier is the only thing standing between those programs and the kernel's memory. 

### Everyday example 

A network program receives a packet and wants to keep a count of packets per "type", where the type is one byte read from the packet header. It keeps its counters in a small table with 64 slots. 
 
1. First it checks the packet is at least 14 bytes long. The inspector notes: "past this check, bytes 0 to 13 exist." 
2. It reads byte 13. The inspector notes: "this value is some number from 0 to 255; I don't know which." 
3. It keeps only the lowest 6 bits of that byte. The inspector notes: "now it's some number from 0 to 63." 
4. It asks for the table. The table might not exist, so the program checks "is it there?" before using it. The inspector notes: "past this check, the table exists." 
5. It adds one to slot number "type". The inspector checks: the largest possible slot is 63, the table has 64 slots, so this is in bounds on every path. **Approved.** 
 

If the programmer had written "type + 1" by mistake, the largest possible slot would be 64, one past the end. The inspector would reject the program before it ever ran, even though most real packets would never hit that case. 

**Now the same thing, technically.**


## 1. Prerequisites: Six things to know first

- **eBPF bytecode**: a small 64-bit RISC instruction set. 11 registers (R0–R10; R10 is a read-only frame pointer), a 512-byte stack, 8-byte instructions. Clang compiles restricted C to it (`clang -target bpf`). [ISA spec](https://docs.kernel.org/bpf/standardization/instruction-set.html) 
- **Hooks**: programs attach to events (XDP for packets at the driver, kprobes/tracepoints for tracing, cgroup and LSM hooks for policy). Each hook type gets a different context struct in R1 and a different set of allowed helpers. [program types](https://docs.ebpf.io/linux/program-type/) 
- **Maps and helpers**: maps are kernel-side key/value stores shared with user space; helpers and kfuncs are kernel functions a program may call, which the verifier trusts. [kfuncs doc](https://docs.kernel.org/bpf/kfuncs.html) 
- **Abstract interpretation**: run a program on *sets* of values (described compactly, e.g. as intervals) instead of concrete values, so one run covers every input. Sound means "the set always contains the real value". [PREVAIL paper §2](https://VBPF.github.io/assets/prevail-paper.pdf) 
- **Bit-level reasoning**: two's-complement wraparound, zero-extension of 32-bit results into 64-bit registers, and why `x & 0x3f` is always ≤ 63. 
- **JIT**: after verification the kernel translates bytecode to native x86-64/arm64 code; there is no runtime bounds check, which is why the static proof has to be right.


## 1b. Real-world context: Every packet in Cilium, Katran and Cloudflare's DDoS filter passed through it first

### What it is, in one paragraph 

The eBPF verifier is the part of the Linux kernel that decides whether a user-supplied eBPF program may be loaded. It runs once, at load time, inside the `bpf(BPF_PROG_LOAD)` system call. It walks every execution path of the program, tracking what each register and stack slot could hold (a type such as "pointer into packet" or "plain number", plus bounds on the number), and refuses the program if any path could read uninitialized data, dereference memory outside an object, leak a kernel pointer to an unprivileged user, call a helper with the wrong arguments, or fail to terminate. Accepted programs are JIT-compiled and run with no runtime checks. 

### Why it exists 

Before eBPF, extending the kernel meant a kernel module: native code with full privileges, where one bad pointer panics the machine and every module is trusted forever. Classic BPF (1992) was safe but tiny: no loops, two registers, packet filtering only. Alexei Starovoitov's 2014 eBPF posting (["bpf: add eBPF verifier"](https://www.lkml.org/lkml/2014/7/18/137)) wanted a general-purpose instruction set fast enough to replace kernel code paths, which meant JIT-compiled native speed. The only way to give native speed and kernel safety together is to prove safety *before* running. The verifier is that proof engine. What it costs not to have it: either back to modules (crash risk, no upgrades without reboots for many teams) or a runtime sandbox with per-access checks, which networking at 10–100 Gb/s can't afford. 

### Where it's used  

**Cilium**Kubernetes networking and kube-proxy replacement; its docs note it "is regularly adjusting to satisfy the verifier's requirements" ([Isovalent](https://isovalent.com/blog/post/ebpf-yes-its-turing-complete/)). 

**Meta Katran**XDP layer-4 load balancer in front of Meta's services; every packet goes through a verified program at the driver. 

**Cloudflare**XDP-based DDoS mitigation drops attack packets before the network stack sees them. 

**Falco, Tetragon**Runtime security: syscall and LSM tracing. Falco's issue tracker is full of verifier-log debugging (e.g. [#1850](https://github.com/falcosecurity/libs/issues/1850)). 

**bpftrace / BCC**Ad-hoc tracing: one-liners compile to eBPF and must pass the verifier on every host kernel. 

**sched_ext (Linux 6.12)**CPU schedulers written as BPF programs; the verifier is what makes loading a scheduler at runtime acceptable. 

**Android**Per-app network traffic accounting and firewalling run as eBPF programs loaded at boot. 

**systemd**cgroup device and IP firewall policies are compiled to cgroup BPF programs.  

### How it's used 

Nobody calls the verifier directly; it runs inside program load. With libbpf's generated skeleton: 

```
struct minimal_bpf *skel = minimal_bpf__open();   // parse the ELF object
int err = minimal_bpf__load(skel);                 // bpf(BPF_PROG_LOAD) → verifier runs here
if (err) { /* rejected: read the verifier log */ }
minimal_bpf__attach(skel);                         // only verified programs reach a hook
```
 

([libbpf-bootstrap minimal.c](https://github.com/libbpf/libbpf-bootstrap/blob/master/examples/c/minimal.c).) The raw syscall takes `log_level`, `log_buf` and `log_size`; level 1 prints the failing path, level 2 every instruction's register state. `bpftool prog load prog.o /sys/fs/bpf/p` does the same from a shell, and the kernel's `veristat` tool reports instructions processed and states per program, which is how teams track how close they are to the limit. A rejection ends with a statistics line like this one from Falco: 

```
cannot access ptr member ops with moff 0 in struct bpf_map with off 0 size 4
processed 10 insns (limit 1000000) max_states_per_insn 0 total_states 1 peak_states 1 mark_read 1
```
 

### When to use it, when not to  

**Use eBPF (and live with the verifier) when**

- you need per-packet or per-event logic in the kernel at native speed;
- you need to load and update logic without rebooting or shipping a module;
- the logic is bounded: parse, look up, count, decide.
 

**Don't, when**

- the logic needs unbounded loops, recursion, or large dynamic allocation;
- you'd spend more time restructuring code to satisfy the verifier than the feature is worth (Rex's authors document this "language–verifier gap");
- it can live in user space (Wasm, a sidecar) without a latency problem.
  

Sign you picked wrong: your team keeps adding `& MASK`, `#pragma unroll`, `barrier_var()` or inline asm only to make the verifier happy, and the program breaks on each new clang or kernel version. 

### Who should care 
 
- **Platform / networking engineers** writing XDP, tc or cgroup programs, who hit rejections daily. 
- **Observability and security tooling authors** (Falco, Tetragon, bpftrace) who ship one binary to many kernel versions with different verifier behaviour. 
- **Kernel security teams**: verifier soundness bugs have been repeatedly turned into local privilege escalation and container escape. 
- **PL and verification researchers**: it is the most widely deployed abstract interpreter guarding a security boundary.


## 2. The one-liner: "It checks programs are safe" hides a path-by-path simulation

> "The verifier checks that an eBPF program is safe before the kernel runs it." 

True, and it hides almost everything interesting: 
 
1. **"Checks" means simulates every path, symbolically.** It is not a type checker over source code; it is a path-sensitive abstract interpreter over bytecode, and its cost is the number of paths, not the number of instructions. That is why the limit is 1,000,000 *processed* instructions while unprivileged programs may only be 4,096 instructions long. (§5, §6) 
2. **What it knows about a number is two approximations at once**: a bit pattern with unknown bits (a "tnum") and signed/unsigned min/max ranges, in 64- and 32-bit flavours, which constantly refine each other. Most verifier CVEs are a wrong answer in that arithmetic. (§6, §9) 
3. **It only finishes because it forgets.** State pruning stops exploring a path when its state is contained in one already proven safe, and precision tracking decides which numbers can be forgotten. Pruning is where both its speed and some of its worst bugs come from. (§7, §9) 
4. **"Safe" is narrow.** It means "this bytecode respects the verifier's model of memory and helpers". Helpers, kfuncs, the JIT and speculative execution are outside that proof. (§9) 
5. **It rejects safe programs on purpose.** Sound over-approximation means false rejections, and developers rewrite correct code until the verifier can see why it's correct. (§8, §11b)


## 3. The problem: Native speed in the kernel leaves no room for runtime checks

**0 runtime checks**in a JIT-compiled eBPF program: every bounds check that matters must be proven before it runs 

The constraint that forces this design: eBPF programs run in kernel context, often in the hottest paths there are (per packet in the NIC driver for XDP, per syscall for tracing), JIT-compiled to native code. At 100 Gb/s with 64-byte packets the budget is about 6.7 ns per packet, a few dozen instructions. There is no room for a sandbox that checks every load and store, and no recovery if a store lands in the wrong place: the kernel has no memory protection from itself. 

So the kernel needs a yes/no answer to "can this program, on any input, do something unsafe?" before running it. In general that question is undecidable (Rice's theorem). The verifier makes it decidable by restricting the program and accepting false rejections: 
 
- **Termination**: originally, no back-edges at all (loops rejected by a DAG check). Since Linux 5.3, bounded loops are allowed only because the verifier can simulate every iteration within its budget. 
- **Size**: 4,096 instructions for unprivileged programs (`BPF_MAXINSNS`); privileged programs are bounded by the 1,000,000 processed-instruction complexity limit (`BPF_COMPLEXITY_LIMIT_INSNS`, "yes. 1M insns", raised from 4K/128K around Linux 5.2 per [ebpf.io](https://docs.ebpf.io/linux/concepts/verifier/); Isovalent dates it 5.4, so treat the exact version as uncertain). 
- **Memory model**: every pointer carries a type (context, stack, map value, packet, BTF object) and only the operations defined for that type are allowed; pointer + pointer becomes a plain scalar that can't be dereferenced. 
- **Branch budget**: at most 8,192 pending branch states on the exploration stack (`BPF_COMPLEXITY_LIMIT_JMP_SEQ`), and unprivileged loads give up when more than 64 stored states pile up at one instruction (`BPF_COMPLEXITY_LIMIT_STATES`). 
 

The naive alternative, exhaustively executing on concrete inputs, is hopeless: a packet program depends on up to 1,500 bytes of input, 2^12000 possibilities. Even symbolic path enumeration blows up: 30 independent `if`s give 2^30 ≈ 10^9 paths. The verifier has to cover all of them, in milliseconds, inside a syscall.


> **Guess first:** 17 independent ifs, 10 instructions per arm, no pruning. Roughly how many instructions must the verifier walk?
>
> <details><summary>Answer</summary>**~2.6 million**: 10 × (2 + 4 + … + 2¹⁷). Past the 1M limit. With pruning at every join it's ~340 (§6).</details>


> **Guess first:** For a privileged program, what is the hard limit on instructions the verifier may process during one load?
>
> <details><summary>Answer</summary>**1,000,000** (`BPF_COMPLEXITY_LIMIT_INSNS`, "yes. 1M insns"). 4,096 is the length cap for unprivileged programs. Processed instructions count every path, so a short program can still hit it.</details>


## 4. Mental model: A pessimistic accountant photocopies the ledger at every if

**The model: a pessimistic accountant walking a choose-your-own-adventure book.** Every register is a ledger entry that says not "this is 7" but "this is a number between 0 and 63 whose low bit is 0" or "this is a pointer 14 bytes into a packet that's known to be at least 14 bytes long". At every `if` the accountant photocopies the ledger, writes the branch's consequence into each copy ("in this copy, len ≤ 63"), and follows both stories. At every memory access they check the worst case in the ledger, not the likely case. At chapter starts they keep a stack of old ledgers that were already proven fine; if every entry of the current ledger lies *inside* the matching entry of an old one, they close the book on this path. 

```
             if len > 63
            /           \
   ledger A: len∈[64,∞)  ledger B: len∈[0,63]
        drop               idx = len; read table[idx]   ✓ worst case 63 < 64
                                         │
                       later prune point: ledger B ⊆ stored ledger? → stop
```
 

### Where the analogy breaks 
 
- **The ledger is not one approximation, it is several stacked** (tnum, u64 range, s64 range, u32 range, s32 range), and they disagree until a sync step reconciles them. A human accountant writes one number range; the verifier's bugs live in the reconciliation. 
- **"Inside an old ledger" is not plain set inclusion.** Numbers that never fed a pointer or bounds decision are marked imprecise and treated as "anything", so two very different ledgers can count as equivalent. That is what makes pruning effective, and getting the "which numbers mattered" bookkeeping wrong produced CVE-2023-2163. 
- **The accountant never sees the real data**, but the CPU later executes speculatively down paths the ledger said were impossible. The ledger is right about architectural execution and silent about speculative execution, which is why there are separate Spectre mitigations. 
- **The accountant trusts the book's footnotes.** Helper and kfunc calls are summarized by declared signatures; if a helper's contract is wrong (CVE-2021-4204), the ledger is wrong while the walk is perfect.


## 5. The mechanism, traced: One XDP program, 18 instructions, every register state

Where the verifier sits on the load path, before the JIT and before any hook can fire: 

![The load path: clang emits bytecode, libbpf relocates it, and inside bpf(BPF_PROG_LOAD) the verifier walks every path before the kernel rewrites and JIT-compiles it. Rejection returns a log and an error code.](img/fig/own-pipeline.svg)
*The load path: clang emits bytecode, libbpf relocates it, and inside bpf(BPF_PROG_LOAD) the verifier walks every path before the kernel rewrites and JIT-compiles it. Rejection returns a log and an error code.* (original diagram) 

One XDP program, traced the way the verifier walks it. It reads byte 13 of the packet, masks it to 6 bits, looks up a 64-byte map value and reads one byte at that offset (the plain-English example, as bytecode). Register states are written in the style of the verifier log at `log_level=2`, simplified: `var_off=(value; mask)` is the tnum, `r=14` on a packet pointer means "14 bytes past this pointer are proven to exist".

**The trace, step by step** (the page has a Back/Next step-through):

| # | Instruction | Verifier state after | What happens |
|---|---|---|---|
| 1 | `0: r6 = r1` | `R1=ctx() R6=ctx() R10=fp0` | Entry: R1 holds the context pointer (struct xdp_md*), R10 the read-only frame pointer. Every other register is NOT_INIT: reading one now is an immediate rejection. Copy ctx to R6 because helper calls clobber R1–R5; R6–R9 survive calls. |
| 2 | `1: r2 = *(u32 *)(r6 +0)   ; ctx->data; 2: r3 = *(u32 *)(r6 +4)   ; ctx->data_end` | `R2=pkt(off=0,r=0) R3=pkt_end()` | Context accesses are checked against a per-program-type table (is_valid_access). Offset 0 of xdp_md becomes a **PTR_TO_PACKET**, offset 4 a **PTR_TO_PACKET_END**. r=0: zero bytes are proven readable yet. |
| 3 | `3: r4 = r2; 4: r4 += 14` | `R4=pkt(off=14,r=0)` | Pointer + constant is allowed on packet pointers; the offset is tracked exactly. No access happened, so nothing is checked yet. |
| 4 | `5: if r4 > r3 goto drop` | `taken:  (drop path pushed on the stack); fall:   R2=pkt(off=0,r=14) R4=pkt(off=14,r=14)` | A comparison of pkt against pkt_end is special-cased: on the fall-through path data+14 ≤ data_end, so every packet pointer sharing R2's id gets **r=14**. The taken path is pushed onto the exploration stack (push_stack) to be walked later. |
| 5 | `6: r7 = *(u8 *)(r2 +13)` | `R7=scalar(umin=0,umax=255,var_off=(0x0; 0xff))` | check_packet_access: offset 13 + size 1 = 14 ≤ r=14 ✓. The loaded byte is a SCALAR_VALUE: nothing known except that the top 56 bits are zero, so tnum mask 0xff and range [0, 255]. |
| 6 | `7: r7 &= 63` | `R7=scalar(umin=0,umax=63,var_off=(0x0; 0x3f))` | tnum_and keeps only bits that could be 1 in both operands: mask 0xff & 0x3f = 0x3f. reg_bounds_sync then derives umax = value\|mask = 63 from the tnum. No branch needed: the AND alone bounds it. |
| 7 | `8: *(u32 *)(r10 -4) = 0; 9: r2 = r10; 10: r2 += -4` | `fp-4=0000 R2=fp(off=-4)` | The key lives on the stack. The store marks stack bytes fp-4..fp-1 as initialized; the helper will read them, and reading uninitialized stack would be rejected. |
| 8 | `11: r1 = map[counts] ll; 12: call bpf_map_lookup_elem` | `R0=map_value_or_null(id=1,ks=4,vs=64)  R1–R5=NOT_INIT` | check_helper_call verifies R1 is a map pointer and R2 points to 4 initialized bytes (key_size=4). The return type is **PTR_TO_MAP_VALUE_OR_NULL**: dereferencing it now is illegal. After the call R1–R5 are scrubbed; R7 survives. |
| 9 | `13: if r0 == 0 goto drop` | `fall: R0=map_value(off=0,ks=4,vs=64)` | The null check converts the type on the non-null branch (mark_ptr_or_null_regs), and every copy with the same id converts too. Pointer arithmetic on the _OR_NULL type before this point was exactly CVE-2022-23222. |
| 10 | `14: r0 += r7` | `R0=map_value(off=0,vs=64,umax=63,var_off=(0x0; 0x3f))` | Pointer + bounded scalar: allowed on map values. The pointer inherits R7's bounds as a variable offset. For unprivileged loaders this is also where Spectre masking (sanitize_ptr_alu) is emitted. |
| 11 | `15: r1 = *(u8 *)(r0 +0)` | `check: umax 63 + off 0 + size 1 = 64 ≤ value_size 64` | check_map_access tests the worst case: ✓ accepted. Had line 7 been followed by `r7 += 1`, umax would be 64 and 64+1 > 64: ✗ invalid access to map value, even though only one input value in 256 triggers it. |
| 12 | `16: r0 = 2   ; XDP_PASS; 17: exit` | `R0=2` | At exit R0 must be initialized and in the allowed return range for the hook. This path is done. The verifier pops the next pending state (the two drop branches) and walks those, then checks for leaked references and reports the totals: processed insns, states, peak states. |

### The walk itself 

```
bpf_check()
  check_cfg()              # DAG/CFG pass: reachability, find prune points, back-edges
  do_check_common()
    state = initial (R1=ctx, R10=fp, rest NOT_INIT)
    loop:
      if insn is a prune point and bpf_is_state_visited(state): goto pop   # pruned
      do_check one insn:   check_alu_op / check_mem_access / check_helper_call / check_cond_jmp_op
      processed++ ; if processed > 1,000,000: reject "too complex"
      conditional jump: is_branch_taken()? follow one side : push_stack(other side), refine both
      exit: pop:  state = pop_stack() or done
```
 

It is a depth-first walk with an explicit stack of pending branch states. The checkers named above are real functions in `kernel/bpf/verifier.c`; pruning and its state comparison (`states_equal`, `regsafe`, `stacksafe`) were split out into `kernel/bpf/states.c` in the current tree. 

### Branches are where knowledge is created 

Arithmetic only ever loses information. Conditional jumps are where the verifier gains it. For `if r7 > 63 goto L` the verifier makes two copies of the state and narrows each (`regs_refine_cond_op`): the taken copy gets umin = 64, the fall-through copy gets umax = 63, and then each copy's tnum and other ranges are re-synced from the new bound. If one side is impossible given the current bounds (`is_branch_taken`, e.g. testing `r7 > 100` when umax is 63) that side is never explored. Dead-branch elimination is a pruning tool in its own right: newer kernels also use the tnum to decide `JEQ/JNE` against constants ([Chaignon's pruning timeline](https://pchaigno.github.io/ebpf/2026/01/20/state-pruning-timeline.html)). 

### Pruning: stopping early without missing a path 

At prune points (jump targets and some call sites found by the CFG pass), the verifier stores a checkpoint of the state. When it later arrives at the same instruction with a new state, it compares against each stored one. If every live register and stack slot in the new state is "contained" in the old one, everything reachable from here was already checked from a looser state, so this path is pruned. Containment (`regsafe`) means: same pointer type and offset; for scalars, the new range and tnum lie inside the old ones; and registers that are dead (never read again) are ignored entirely (`clean_verifier_state`). 

The subtle part is **precision tracking** (since Linux 5.3). Most scalars never influence safety: a counter that's incremented and written back to a map doesn't matter whatever its value. Such scalars are left *imprecise*, and an imprecise scalar in the old state matches any scalar in the new state. Only when a scalar is used in a way that affects safety (pointer arithmetic, a helper size argument, a bounds-relevant compare) does the verifier call `mark_chain_precision`, which backtracks through the instruction history and marks every register and stack slot that fed into it as precise, in the current state and in earlier checkpoints. Get that backtracking wrong and the verifier prunes a path that actually reached an unsafe state; see §9. 

### Loops 

Bounded loops (Linux 5.3+) are verified by walking them: each iteration is new instructions processed, until either the loop exit condition becomes provably taken from the tracked bounds or a back-edge state is pruned against an earlier iteration's checkpoint. A loop of 1,000 iterations with a 50-instruction body costs ~50,000 of the 1M budget; nest two and you're out. Two escape hatches avoid unrolling: `bpf_loop(nr, callback, ctx, 0)` (5.17) verifies the callback once with an unknown index and runs up to 2^23 iterations at runtime; open-coded iterators such as `bpf_iter_num_new/next/destroy` (6.4) let the verifier converge the loop body by comparing iterator states loosely, so the body is verified a small number of times instead of N.


> **Guess first:** idx is in [0, 63]; someone writes idx + 1 and reads 1 byte from a 64-byte map value. Only 1 input in 256 overflows. What happens?
>
> <details><summary>Answer</summary>**Rejected at load.** The verifier checks the worst case (umax 64 + 1 > 64). It never inserts bounds checks for this; there is no runtime check at all in JITed code.</details>


## 6. The math: Adding numbers with unknown bits: carries make bits unknown

### 1. A tnum is a set of numbers 

A tnum is a pair (v, m) of 64-bit words with v & m = 0. Bit i is known 1 if v_i = 1, known 0 if v_i = m_i = 0, and unknown if m_i = 1. The set it stands for (its concretization γ): 

γ(v, m) = { x ∈ [0, 2^64) : x & ~m = v }, |γ(v, m)| = 2^popcount(m)  
→ in plain terms: fix the known bits, let the masked bits be anything. (0x0; 0x3f) is {0, 1, …, 63}; (0x4; 0x38) is {4, 12, 20, …, 60}, the numbers ≡ 4 mod 8 below 64. 

An abstract operation op^# is **sound** if, for all a ∈ γ(A) and b ∈ γ(B), a op b ∈ γ(A op^# B). The verifier only ever needs soundness; precision (a small result set) decides how many safe programs it accepts. 

### 2. Deriving tnum_add (why it isn't just "OR the masks") 

The tempting rule is result mask = m_A | m_B. It's wrong because unknown bits generate unknown carries that ripple into known bits. Take A = (0x0; 0x3f) = [0, 63] and B = (0x1; 0) = {1}. ORing masks says the result is (0x1; 0x3f), whose largest member is 63, but 63 + 1 = 64 = 0x40 sets bit 6. Unsound. 

The kernel's rule (`kernel/bpf/tnum.c`): 

sv = v_A + v_B sm = m_A + m_B Σ = sv + sm χ = Σ ⊕ sv  
μ = χ | m_A | m_B result = (sv & ~μ, μ)  
→ in plain terms: sv is the smallest possible sum (all unknown bits 0), Σ is the largest (all unknown bits 1). Any bit where those two extremes differ must have been touched by a carry, so it's unknown, along with any bit that was unknown going in. 

Why does comparing just the two extremes catch every carry? Write any member as a = v_A + a', b = v_B + b' with a' ⊆ m_A, b' ⊆ m_B as bit sets. Then a + b = sv + (a' + b') with 0 ≤ a' + b' ≤ sm. Adding a number in [0, sm] to sv can only change bit positions at or below the highest bit where sv and sv + sm differ, because a carry chain that reaches beyond that position would need a larger addend. So every sum lies in the interval [sv, Σ], and every bit above the highest set bit of χ is the same across the whole sum set. The kernel goes further and leaves a lower bit known when it is in neither χ nor an input mask; showing that this finer rule never drops a reachable sum takes a bit-by-bit carry argument. Vishwanathan, Shachnai, Narayana and Nagarakatte proved it sound and maximally precise for all 64-bit inputs (CGO 2022, "Sound, Precise, and Fast Abstract Interpretation with Tristate Numbers"), the same group whose Agni tool later checked the whole range analysis ([CAV 2023](https://people.cs.rutgers.edu/~sn349/papers/agni-cav2023.pdf)). 

Worked: A = (0; 0x3f), B = (1; 0). sv = 1, sm = 0x3f, Σ = 0x40, χ = 0x41, μ = 0x41 | 0x3f = 0x7f, result (0; 0x7f) = [0, 127]. True answer: [1, 64]. Sound, loose by about 2×; the interval domain will tighten it (next). 

![tnum_add on (0; 0x3f) + 1, bit by bit: the minimum sum and maximum sum differ in bits 0 and 6, and together with the input mask that makes bits 0–6 unknown.](img/fig/own-tnumadd.svg)
*tnum_add on (0; 0x3f) + 1, bit by bit: the minimum sum and maximum sum differ in bits 0 and 6, and together with the input mask that makes bits 0–6 unknown.* (original diagram) 

### 3. Why two domains, and how they refine each other 

Each scalar also carries intervals [umin, umax] (u64), [smin, smax] (s64) and the same pair for the low 32 bits. Each domain sees things the other can't:      

| Fact | tnum | interval |
|---|---|---|
| x ∈ [0, 1500] (after `if x > 1500`) | (0; 0x7ff) = [0, 2047], loose | [0, 1500], exact |
| x = y & 0x3c (a multiple of 4) | (0; 0x3c), exact | [0, 60], loses alignment |
| x = (y & 0x3f) + 1 | (0; 0x7f) = [0, 127] | [1, 64], exact |
 

Alignment matters because the verifier checks aligned access in strict mode and because pointer arithmetic on packets must stay within proven-good offsets. The product of the two domains is tightened by `reg_bounds_sync`: 

umin ← max(umin, v), umax ← min(umax, v | m), t ← t ⊓ tnum_range(umin, umax)  
→ in plain terms: the smallest number with these known bits is v (all unknowns 0), the largest is v | m (all unknowns 1), so the interval can't be wider than that; and the interval's own bounds pin down any high bits that min and max share. 

tnum_range(lo, hi) keeps the bits above the highest bit where lo and hi differ and makes the rest unknown: with χ = lo ⊕ hi and δ = 2^⌈log₂(χ+1)⌉ − 1, it returns (lo & ~δ, δ). On the [1, 64] example: χ = 65, δ = 127, so the tnum stays (0; 0x7f) while umax = 64 is what proves or fails the bounds check. The same sync also moves facts between signed and unsigned (if smin ≥ 0 then the signed range is also the unsigned range) and between 32 and 64 bits (if the upper 32 bits are known zero, the u32 range equals the u64 range). Each of those cross-domain transfers is a rule someone wrote by hand, which is why §9 is mostly about them. 

### 4. Why the cost is paths, and what pruning buys 

Let a program be k sequential "diamonds" (an `if` whose two arms rejoin) of b instructions each. Without pruning the verifier walks every path: 

processed ≈ b · (2^1 + 2^2 + … + 2^k) ≈ b · 2^k+1  
→ in plain terms: each diamond doubles the number of live paths, so the work doubles per `if`. With b = 10 and k = 17, that's already about 2.6 million, over the 1M limit. 

If the two arms leave states that compare equal at the join (say they only differ in an imprecise scalar), the second arrival is pruned and the cost becomes linear: 

processed ≈ 2b · k  
→ in plain terms: each diamond is walked once per arm and the paths never multiply. 17 diamonds cost about 340 instructions instead of 2.6 million. 

Reality sits between: precise scalars that differ per arm (a length checked differently on two paths) defeat pruning and push you back toward 2^k. That's the "program is too large / BPF program is too complex" rejection.  diamonds k = **17** share of joins that prune = **0%    

Toy model: at each join, the given share of live paths is pruned against a stored state. Real pruning depends on which registers are live and precise.


> **Guess first:** tnum (value 0x0, mask 0x3f) = {0..63}, plus the constant 1. What tnum does the kernel compute?
>
> <details><summary>Answer</summary>**(0x0; 0x7f)** = [0, 127]. 63 + 1 = 64 sets bit 6, so a carry can reach it; tnum_add marks every bit where the min sum (1) and max sum (64) differ. (0x1; 0x3f) would be unsound.</details>


## 7. Why it works: Sound steps, no merging, and pruning by containment

**The core insight:** safety is a property of every reachable state, and the set of reachable states can be over-approximated compactly enough to enumerate. The verifier never proves "this program is correct"; it proves "every state this program can reach is inside a set I've checked, and no state in that set does anything unsafe". Three properties make that work: 
 
1. **Soundness of every transfer function**: each ALU op, load, helper summary and branch refinement maps a superset of the real values to a superset of the real results. Composed along a path, the final abstract state still contains the real one. 
2. **Path sensitivity**: state is copied at branches, never merged (no "join" of the two arms into a wider interval as a classic abstract interpreter would do). That's what lets a bounds check on one path prove the access on the same path. Merging would forget that `len ≤ 63` only holds on the fall-through arm. 
3. **Subsumption-based pruning**: since safety is monotone (if every state in a set S is safe, every state in a subset of S is safe), a new state contained in an already-verified one needs no further exploration. That is the only thing standing between path sensitivity and 2^k blow-up. 
 

![Pruning by containment: the checkpoint stored at instruction 9 was proven safe for R7 in [0, 63], so a later path arriving with R7 in [8, 15] stops there.](img/fig/own-prune.svg)
*Pruning by containment: the checkpoint stored at instruction 9 was proven safe for R7 in [0, 63], so a later path arriving with R7 in [8, 15] stops there.* (original diagram) 

### Ablations: remove one piece, see what breaks           

| Remove | What happens |
|---|---|
| tnum (keep only intervals) | Masking-based bounds (`x & 0x3f`) still work via the AND interval rule, but alignment is lost: `x & ~3` then pointer add can't prove 4-byte alignment; shifts and ORs lose most information. |
| intervals (keep only tnum) | Every bound check rounds up to a power of two: `if len > 1500` proves only len ≤ 2047, so accesses into a 1,500-byte buffer fail. Huge false-rejection rate. |
| 32-bit subregister bounds | Programs compiled with ALU32 (`-mcpu=v3` or `-mattr=+alu32`) emit `w`-register ops whose results are zero-extended; without separate 32-bit ranges every such op wipes the 64-bit bounds. (Adding them in 5.7 also introduced CVE-2021-3490 and CVE-2021-31440.) |
| path sensitivity (join at merges) | The classic "check then use" idiom fails whenever the check and the use are separated by any merge point. PREVAIL gets away with joins because its relational Zone domain remembers `data_end − ptr ≥ 14` as a relation, at higher cost per state. |
| pruning | Exponential: real Cilium programs would blow through 1M processed instructions immediately. |
| precision tracking | Pruning still works but rarely fires: two states differing in an irrelevant counter don't match, so loops and diamonds re-explore. Processed-instruction counts on large programs go up by multiples. |
| liveness | Dead registers with stale values block matches; same effect as above. |
| pointer type tags | Nothing stops `*(u64*)(scalar)` (arbitrary kernel read) or leaking a pointer value to user space through a map. |


## 8. Design knobs & alternatives: Masks, loop styles and splitting are how authors fit the budget

### Knobs the kernel exposes          

| Knob | Value | Tradeoff |
|---|---|---|
| `BPF_COMPLEXITY_LIMIT_INSNS` | 1,000,000 processed | Bounds load time (a worst-case load takes on the order of seconds). Raise it and a malicious loader can burn CPU inside a syscall; lower it and real programs fail. |
| `BPF_MAXINSNS` | 4,096 (unprivileged program length) | Keeps unprivileged verification cheap; privileged programs are limited only by complexity. |
| `BPF_COMPLEXITY_LIMIT_JMP_SEQ` | 8,192 pending branches | Caps memory for the DFS stack. |
| `BPF_COMPLEXITY_LIMIT_STATES` | 64 states per instruction (unprivileged) | Gives up early when pruning isn't converging instead of hoarding checkpoints. |
| `kernel.unprivileged_bpf_disabled` | 0 / 1 / 2 | 1 = off until reboot, 2 = off but admin can re-enable. Distros (e.g. Red Hat) default to off; upstream added a Kconfig default-off option in 2021. |
| `log_level` 1/2/4 | failing path / every insn / stats | Level 2 logs on big programs run to megabytes; the log buffer size itself can make a load fail with ENOSPC. |
| Spectre hardening | on for unprivileged | Masking (`sanitize_ptr_alu`) rejects some pointer patterns outright; a 2025 series by Luis Gerhorst instead inserts speculation barriers, trading rejections for 0–62% overhead on measured workloads. |
 

### Knobs the program author turns 
 
- **Masking vs branching**: `idx &= 63` gives the verifier a bound with no new path; `if (idx > 63) return` adds a path but gives an exact non-power-of-two bound. 
- **Loop style**: unrolled (`#pragma unroll`, big code), bounded loop (verified per iteration), `bpf_loop` (verified once, callback overhead per iteration), open-coded iterator (verified to convergence, no callback). 
- **Splitting**: tail calls (`bpf_tail_call`) and BPF-to-BPF subprograms reset or isolate verification so each piece fits the budget; global (non-static) functions are verified once against their BTF signature instead of per call site. 
- **Hiding values from clang**: `barrier_var(x)` or inline asm to stop the compiler from rewriting a bounds check into a form the verifier can't follow (e.g. checking a copy in a different register). 
 

### Alternatives and why this design won (so far)        

| Approach | Example | Why not (in Linux) |
|---|---|---|
| Runtime sandbox with bounds checks | Wasm, SFI | A check per access and a trap path; fine in user space, too slow and too complex for per-packet kernel hooks. |
| Non-path-sensitive abstract interpretation with relational domains | PREVAIL (PLDI 2019), used by eBPF for Windows | More precise for loops (widening), polynomial time, but heavier per state; Linux kept its path-sensitive design and grew precision features instead. |
| Safe language + small runtime, no verifier | Rex (ATC 2025), Rust | Moves trust to the Rust compiler and needs unsafe in its kernel crate; termination needs a runtime watchdog. Active research, not upstream. |
| Proof-carrying code | BCF (SOSP 2025) | User space finds the proof, kernel checks it. Keeps the kernel checker small; needs a proof format and a checker in-kernel. |
| Kernel modules | — | No safety at all; signed modules only establish who wrote it. |
 

The path-sensitive design won because it is simple to explain per instruction ("here is the state, here is why this access fails"), needs no loop invariants from the user, and was incrementally extensible. The price is that its precision features (precision tracking, liveness, iterator convergence) are all heuristics layered on to keep path explosion at bay.


## 9. Where it breaks: One wrong bounds rule has repeatedly meant root

Two failure directions, with very different consequences: **false accept** (an unsafe program loads, a kernel exploit) and **false reject** (a safe program won't load, a developer-productivity tax). 

### False accepts: the CVE pattern 

Almost every verifier exploit has the same shape: get the verifier to believe a scalar is in a small range while at runtime it's large, add it to a map-value pointer, read or write outside the map, overwrite a kernel structure. The "believe a small range" step is a soundness bug in one transfer function or one cross-domain sync rule.          

| CVE | Year | Bug |
|---|---|---|
| CVE-2020-8835 | 2020 | 32-bit bounds derived incorrectly for JMP32 ops; fixed for the signed case, the unsigned case survived into the next CVE. |
| CVE-2021-3490 | 2021 | ALU32 AND/OR/XOR didn't update 32-bit bounds when both operands' low 32 bits were known (introduced 5.7/5.10, fixed 5.13-rc4 by 049c4e13714e). Public LPE exploits. |
| CVE-2021-31440 | 2021 | `__reg_combine_64_into_32()` derived 32-bit bounds from u64 bounds independently (ZDI, Manfred Paul). Used for root and a Kubernetes container escape. |
| CVE-2021-4204 | 2022 | Missing argument checks on ringbuf submit/discard helpers: not range math, a helper-contract hole. |
| CVE-2022-23222 | 2022 | Pointer arithmetic allowed on `*_OR_NULL` types: add an offset to a maybe-NULL pointer, the null check then "converts" a non-null bogus pointer. |
| CVE-2023-2163 | 2023 | Unsound path pruning: precision wasn't propagated correctly, so a state was pruned as "equivalent" when the pruned path actually reached an unsafe access (Google; fix 71b547f56124). |
| CVE-2024-41003 | 2024 | Branch refinement corrupted a temporary "fake" register used when comparing against a constant. |
 

The CVE-2021-31440 mechanism, step by step (from the [ZDI write-up](https://www.zerodayinitiative.com/blog/2021/5/26/cve-2021-31440-an-incorrect-bounds-calculation-in-the-linux-kernel-ebpf-verifier)): 

![CVE-2021-31440: deriving 32-bit bounds from u64 bounds one at a time gave [1, 2³²−1], but 2³² has low 32 bits equal to 0, outside the claimed range.](img/fig/own-cve31440.svg)
*CVE-2021-31440: deriving 32-bit bounds from u64 bounds one at a time gave [1, 2³²−1], but 2³² has low 32 bits equal to 0, outside the claimed range.* (source: [Zero Day Initiative, "CVE-2021-31440: An Incorrect Bounds Calculation in the Linux Kernel eBPF Verifier"](https://www.zerodayinitiative.com/blog/2021/5/26/cve-2021-31440-an-incorrect-bounds-calculation-in-the-linux-kernel-ebpf-verifier), write-up, original diagram) 

Take a 64-bit register with umin = 1 and umax = 2^32. The buggy rule looked at each bound separately: umin = 1 fits in 32 bits, so it became the 32-bit minimum; umax doesn't fit, so the 32-bit maximum became 2^32 − 1. The 32-bit view was therefore [1, 2^32 − 1]. But 2^32 has low 32 bits equal to 0, so the real 32-bit value can be 0, outside the claimed range. A 32-bit move then copies the bad 32-bit bounds into a fresh 64-bit register, and from there the attacker builds a scalar the verifier thinks is constant while it is not. One wrong boundary rule, full kernel read/write. 

### False accepts outside range math 
 
- **Speculation**: the verifier proves architectural safety only. Spectre v1 against verified code was the original reason for pointer masking; Kirzner and Morrison ([USENIX Security 2021](https://www.usenix.net/system/files/sec21-kirzner.pdf)) showed "speculative type confusion", where a mispredicted branch makes verified code treat a scalar as a pointer, which bounds masking alone doesn't stop. Spectre-BHI (2022) used unprivileged eBPF as its main known gadget source. 
- **Trusted helpers and kfuncs**: the verifier checks call arguments against declared signatures; a wrong signature or a buggy helper is outside the proof. 
- **Model bugs in other verifiers too**: PREVAIL had CVE-2026-53671, where writes through a context-typed base register were modeled as no-ops ([OSV](https://osv.dev/vulnerability/CVE-2026-53671)). 
 

### False rejects 
 
- **Compiler transformations**: clang rewrites `if (i < n) a[i]` into a check on one register and an access through a copy; the verifier links copies with ids but not every pattern, so a correct check "doesn't count". 
- **Non-relational domains**: the verifier tracks each register alone. "i < n and n ≤ 64" where n is a variable proves nothing about i unless the bound reaches i through a branch on i itself. 
- **Path explosion**: correct programs hit 1M processed instructions. Developers split programs or add artificial masks. 
- **Version drift**: a program accepted by kernel X rejected by kernel X−1 (missing precision feature) or X+1 (a soundness fix tightened a rule). Rex's authors catalogued such workarounds as the "language–verifier gap": 
 

![The language-verifier gap: developers check their code against the language's contract (p), but the kernel verifier checks bytecode against its own (q), and its errors come back without a source-level explanation.](img/fig/rex-gap.png)
*The language-verifier gap: developers check their code against the language's contract (p), but the kernel verifier checks bytecode against its own (q), and its errors come back without a source-level explanation.* (source: [Jia et al., "Safe and usable kernel extensions with Rex", USENIX ATC 2025](https://arxiv.org/abs/2502.18832), Fig. 1, CC BY 4.0) 

### Misconceptions 

**"Verified means it can't crash the kernel."** It means the bytecode is safe relative to the verifier's model. Helpers, kfuncs, the JIT, and speculative paths are trusted or separately mitigated. 

**"Bounded loops are free now."** Each iteration is processed instructions against the 1M budget unless you use `bpf_loop` or an iterator. 

**"The error message tells you the bug."** It tells you where the proof failed, often far from where the information was lost. A 2026 study found 47% of reproduced rejections returned only `EINVAL` without a specific message and one error string mapped to up to 9 different root causes. 

**Unprivileged eBPF** is off by default on major distros, which removes most attackers' ability to reach verifier bugs, but anything with `CAP_BPF` (many observability agents and containers granted it) still can.


> **Guess first:** Which bug class accounts for most eBPF verifier privilege-escalation CVEs?
>
> <details><summary>Answer</summary>**Wrong bounds tracking**: CVE-2020-8835, CVE-2021-3490, CVE-2021-31440 all had the verifier believe a range the CPU could leave. Pruning (CVE-2023-2163) and pointer types (CVE-2022-23222) are the runners-up.</details>


## 10. In the wild: Linux forks at every branch; PREVAIL merges and widens

**Linux kernel verifier**The reference. Path-sensitive, non-relational (per-register tnum + intervals), pruning with precision and liveness. ~24k lines in `verifier.c` plus `states.c`, `liveness.c`, `tnum.c`; 265 / 203 / 186 commits touched `verifier.c` in 2023 / 2024 / 2025 (GitHub API, path-filtered). 

**PREVAIL (eBPF for Windows)**Deviates by design: an abstract interpreter with joins and widening over a relational Zone domain (constraints like x − y ≤ c), so loops get invariants instead of unrolling. Runs in user space as part of the Windows eBPF toolchain. 

**Cilium**Ships huge programs (datapath for policy, NAT, load balancing) and runs a verifier-complexity CI across kernel versions; templates are compiled per endpoint so constants fold and branches disappear before verification. 

**libbpf / CO-RE**Relocates struct field offsets to the running kernel's BTF before load, so one object verifies on many kernels; the verifier then checks BTF-typed pointers (`PTR_TO_BTF_ID`) by field type. 

**sched_ext**Leans on newer verifier features: kfuncs, open-coded iterators, arena memory, and the verifier's reference tracking to ensure tasks dispatched are tasks owned. 

**uBPF / rbpf**User-space eBPF VMs (used by DPDK-style and blockchain runtimes); most use a much simpler verifier or none, plus runtime checks, since they control the VM.  

### How the real verifier deviates from the textbook version 
 
- **No joins, ever.** Textbook abstract interpretation merges states at control-flow joins and widens at loops. The Linux verifier forks at every branch and relies on pruning instead; loops "converge" only via state equivalence. 
- **Precision is lazy and backward.** Scalars start imprecise and are made precise on demand by backtracking (`mark_chain_precision`), an unusual demand-driven twist on forward analysis. 
- **Lots of special cases.** Packet pointer vs packet_end comparisons, map-value-or-null id tracking, register id linking (copies share bounds after a check), spill/fill tracking of scalars on the stack, sub-register zero-extension. Each was added because real compiled programs needed it. 
- **The verifier also rewrites code.** After verification it patches instructions: inlines some helpers, converts context accesses to real struct offsets, inserts zero-extensions and Spectre masks. So the program that runs is not byte-for-byte the program that was checked; that rewriting is trusted too.


## 11. Frontier: Prove the verifier, extend it with proofs, or contain it

Active work pulls in three directions: **prove the verifier right**, **make it accept more**, and **replace or contain it**.            

| Work | Venue | Contribution |
|---|---|---|
| NEAT: Fixing latent unsound abstract operators (Shachnai, Vishwanathan, Narayana, Nagarakatte) | SAS 2024 | Finds and patches unsound value-tracking operators, extending the Agni approach. [link](https://link.springer.com/chapter/10.1007/978-3-031-74776-2_15) |
| Validating the eBPF verifier via state embedding (Sun, Su) | OSDI 2024 | Embeds the verifier's claimed abstract state as runtime assertions in the program, so fuzzing catches any execution that leaves it. [pdf](https://www.usenix.org/system/files/osdi24-sun-hao.pdf) |
| Approximation Enforced Execution (Sun, Su) | USENIX Security 2025 | Treats the verifier as untrusted: instruments programs to stay inside its approximations at runtime. 4.5× smaller trusted base, 1.2% runtime and 4.8% size overhead on average. [link](https://www.usenix.org/conference/usenixsecurity25/presentation/sun-hao) |
| Prove It to the Kernel: BCF (Sun, Su) | SOSP 2025, best paper | Proof-guided refinement: when a check fails due to imprecision, user space proves the refined condition with cvc5 and the kernel checks the proof. Posted upstream as an RFC in Nov 2025. [RFC](https://patchew.org/linux/20251106125255.1969938-1-hao.sun@inf.ethz.ch) |
| Rex (Jia et al.) | USENIX ATC 2025 | Drops the verifier: extensions in safe Rust, with a runtime that handles panics, stack limits and termination. [arXiv](https://arxiv.org/abs/2502.18832) |
| Comparing abstract operators via differential synthesis; Vayu operator synthesis | 2025 (LNCS / ACM workshop) | Automatically compare and synthesize tnum/interval operators for precision, not just soundness. [link](https://link.springer.com/chapter/10.1007/978-3-032-07106-4_7) · [link](https://dl.acm.org/doi/10.1145/3748355.3748361) |
| bpfix: diagnostic gap in verifier rejections | arXiv 2026 | Study of 235 reproduced rejections; reconstructs where the proof was lost from the log. [arXiv](https://arxiv.org/abs/2607.02748) |
| Heimdall | arXiv 2026 | LLM-driven migration of libbpf C programs to Aya Rust with Z3-checked equivalence: 109 of 115 programs formally proven equivalent. [arXiv](https://arxiv.org/abs/2605.25411) |
| "Making Sense of State Pruning" (Tardy, Chaignon) | LPC 2025 | Maps the pruning machinery and its history; pruning-related code is a large slice of the verifier. [session](https://lpc.events/event/19/sessions/235/) |
 

### Dissected: BCF (SOSP 2025) 

**Problem.** The verifier's per-register domains can't express relations ("i < n and n ≤ len") or rule out infeasible paths, so it rejects safe programs. Making the in-kernel analysis relational or SMT-backed would make it slow and huge, which is a security problem in itself. 

**Mechanism.** When a check is about to fail (e.g. potential out-of-bounds), the kernel tracks the symbolic suffix of the path that led there, forms the refinement condition ("this path is infeasible" or "this offset is < size"), and returns it to the loader. User space runs an SMT solver (cvc5), and if the condition holds, sends back a proof. The kernel checks the proof with a ~5,000-line checker in a linear scan, then resumes analysis with the refined state. The RFC's example proof had 715 steps (17,244 bytes); the authors say an 8 MB proof checks in about 3 s. The solver is untrusted: a bad proof just fails the check. 

**Results and limits.** I could not verify the paper's accepted-program counts from a primary source, so I'm not quoting them. Open questions in the RFC discussion: the size of the trusted checker, proof size limits, and whether the load path should depend on a user-space solver. 

### Dissected: Approximation Enforced Execution (USENIX Security 2025) 

**Problem.** Verifier soundness bugs keep happening (§9), and range tracking is most of the verifier's logic. You can't fix every operator. 

**Mechanism.** Instead of trusting the verifier's claim that a register is in [lo, hi], AEE instruments the program so that at runtime, any value leaving the verifier's approximation is caught and the execution is terminated before it can be used for a memory access. A soundness bug becomes a stopped program instead of an exploit. 

**Results.** Trusted code shrinks 4.5×; average runtime overhead 1.2%, binary size +4.8% (self-reported, on the USENIX abstract page). **Limits**: it contains bugs rather than removing them, the cost is paid on every execution, and it doesn't address false rejections. 

### Upstream direction 

Alexei Starovoitov has argued for making Rust-compiled BPF programs pass the verifier, separating its two jobs (catching programmer errors, which could move into rustc, versus being the security boundary, which stays in the kernel), with loop widening as the main verifier change needed ([LWN](https://lwn.net/Articles/1075067/), LPC 2026). On the Spectre side, Luis Gerhorst's 2025 series falls back to speculation barriers instead of rejecting programs that masking can't cover. 

Rex's own architecture shows the "replace the verifier" end of the spectrum, for contrast with the pipeline in §5: 

![Rex replaces the verifier: safe Rust is checked by a trusted compiler toolchain, and a kernel runtime handles termination, panics and stack unwinding.](img/fig/rex-overview.png)
*Rex replaces the verifier: safe Rust is checked by a trusted compiler toolchain, and a kernel runtime handles termination, panics and stack unwinding.* (source: [Jia et al., "Safe and usable kernel extensions with Rex", USENIX ATC 2025](https://arxiv.org/abs/2502.18832), Fig. 4, CC BY 4.0)


## 11b. Open problems: Nobody can prove the verifier sound, and its errors stump models

### 1. Is the verifier sound? Nobody can say yes. 

Agni checks the range-analysis operators against their concrete semantics with SMT across kernel versions and reported 5.13–5.19 sound for what it models. But the full verifier (pruning, precision backtracking, liveness, helper models, id tracking, code rewriting) has no machine-checked proof, and CVE-2023-2163 was a pruning bug, outside any operator-level check. **Why it's hard:** the verifier is ~29k lines of C changing ~200 times a year; a proof would have to track a moving target written in a language without a formal semantics for the kernel's dialect. Competing answers: verify pieces (Agni/NEAT), fuzz against the claimed states (state embedding, OSDI 2024), or stop trusting it (AEE). 

### 2. Precision vs complexity 

Every precision gain (relations between registers, path feasibility) costs either per-state work or more states. Relational domains like PREVAIL's handle loops better but are heavier; BCF moves the heavy part to user space but needs an in-kernel proof checker. **Contested:** whether the kernel should ever depend on an external solver at load time, even an untrusted one. 

### 3. Should the verifier be the language? 

The "language–verifier gap": developers write C or Rust with a mental contract from the language, and the verifier enforces a different contract on bytecode, after the compiler has transformed it. Positions: 
 
- **Keep the verifier, teach it Rust idioms** (Starovoitov, LWN 2026): the verifier remains the security boundary; programmer-error checks can move into the compiler. 
- **Drop the verifier, trust safe Rust plus a runtime** (Rex, ATC 2025): fewer false rejections, but trusts rustc and needs unsafe in the kernel crate and a runtime watchdog for termination. 
- **Verified compilation** (BeePL, 2025): a typed language whose compiler is correct by construction for the properties the verifier cares about. 
 

### 4. Unprivileged eBPF 

Should non-root users be able to load programs at all? Starovoitov and Borkmann argued for a single knob plus `CAP_BPF`; Lutomirski and Cook argued for locking interfaces down. In practice distros turned it off by default after the 2021 CVE wave. The open question is whether the verifier can ever be trusted enough (plus Spectre mitigations cheap enough) to turn it back on. 

### 5. Speculation 

The verifier models architectural execution. Modelling speculative execution would mean exploring mispredicted paths too, multiplying states. Current mitigations are masks and barriers, and each new transient-execution class (type confusion, BHI) found a gap. No one has a verifier that is sound under a speculative semantics at Linux scale. 

### 6. Diagnostics and repair 

The verifier reports where the proof failed, not where it was lost. The bpfix study measured how bad that is, and how much it hurts automated repair: three open-weight LLMs (Qwen3.6, GLM 5.2, Qwen2.5) fixed 0–37% of 75 rejection tasks in one shot from the raw log, and 11–21 points more with a localized diagnostic. 

![Repair success on 75 verifier-rejection tasks: raw log vs a localized bpfix diagnostic, one try vs one failure-informed retry, for three open-weight models.](img/fig/bpfix-bench.png)
*Repair success on 75 verifier-rejection tasks: raw log vs a localized bpfix diagnostic, one try vs one failure-informed retry, for three open-weight models.* (source: ["Characterizing and Bridging the Diagnostic Gap in eBPF Verifier Rejections", arXiv 2026](https://arxiv.org/abs/2607.02748), Fig. 6, CC BY 4.0) 

Making the verifier explain itself without bloating it is open; the proposals so far all post-process the log.


> **Guess first:** Given only the raw verifier log, what share of 75 real rejections did open-weight LLMs repair in one try (2026 study)?
>
> <details><summary>Answer</summary>**0–37%** (Qwen2.5 0%, Qwen3.6 29.3%, GLM 5.2 37.3%). A localized diagnostic added 11–21 points. The log says where the proof failed, not where it was lost.</details>


## 12. Lineage: From cBPF and proof-carrying code to proof offload

```
1977  Cousot & Cousot: abstract interpretation
1992  McCanne & Jacobson: BSD Packet Filter (cBPF) — 2 regs, forward jumps only, trivially safe
1996  Necula & Lee: Proof-carrying code (load untrusted code if it carries a checkable proof)
  │
2014  Starovoitov: eBPF ISA + verifier (Linux 3.18): 11 regs, maps, helpers, DAG-only control flow
2017  Edward Cree: tnums for variable offsets (Linux 4.14)
2018  Spectre: pointer masking / sanitize_ptr_alu in the verifier
2019  1M processed-insn limit (~5.2); bounded loops + precision tracking (5.3)
2019  PREVAIL (PLDI): abstract interpretation with Zone domain → eBPF for Windows
2020  32-bit subregister bounds (5.7) → CVE-2021-3490 / -31440 wave
2020  Jitterbug (OSDI): verified BPF JITs
2021  Unprivileged BPF off by default (distros; upstream Kconfig option)
2022  bpf_loop (5.17); CGO: tnum ops proven sound and optimal
2023  Open-coded iterators (6.4); Agni (CAV): range analysis checked across 16 kernels
2024  NEAT (SAS); state embedding (OSDI); sched_ext merged (6.12)
2025  BCF (SOSP), AEE (USENIX Sec), Rex (ATC); pruning/liveness split into states.c / liveness.c
2026  bpfix, Heimdall; Rust-first verifier discussion (LPC)
```
 

**Evolved from:** cBPF's "safe by construction" (so small nothing can go wrong) and proof-carrying code's idea that the kernel should check, not trust. **What it is:** a path-sensitive abstract interpreter with a non-relational domain, tuned by a decade of special cases. **What came after (or alongside):** relational verifiers (PREVAIL), verified-component work (Agni, Jitterbug), proof offload (BCF), runtime containment (AEE), and language-based replacements (Rex, BeePL). 

Version numbers for 4.14 (tnums), 5.3, 5.17, 6.4 are from kernel history as I know it and the research notes; the 1M-limit version is uncertain between 5.2 and 5.4 across sources.


## 13. Hands-on: Run the bound arithmetic in plain Python, no kernel needed

### Part A (any OS, 5 min): the bound arithmetic, in Python 

`verifier_sim.py` in this dive folder reimplements `tnum_and`, `tnum_add`, `tnum_range`, `tnum_intersect` and the bounds sync, then checks a 1-byte read from a 64-byte map value in four variants. No kernel needed. 

```
python3 verifier_sim.py
```
 

```
== A: mask the index, no branch
  r3 = r2 & 0x3f        -> r3: umin=0 umax=63 tnum=(value=0x0, mask=0x3f)
  access 1B at map_value+r3: worst end 64 vs value_size 64 -> ACCEPT
== B: mask, then +1 (off-by-one)
  r3 += 1               -> r3: umin=1 umax=64 tnum=(value=0x0, mask=0x7f)
  access 1B at map_value+r3: worst end 65 vs value_size 64 -> REJECT
== C: branch check, no mask
  if r2 > 63 (fall)     -> r2*fall: umin=0 umax=63 tnum=(value=0x0, mask=0x3f)
  access ... -> ACCEPT
== D: no check at all   -> worst end 4294967296 -> REJECT
```
 

Things to try: change the mask to `0x3c` and watch the tnum keep alignment while the range says [0, 60]; add a `branch_gt(r, 1500)` and see the tnum round up to 0x7ff while umax stays 1500; write `tnum_or` wrongly (e.g. drop `& ~mu`) and find an input that breaks soundness. 

### Part B (Linux box, 25 min): watch the real verifier 

```
// idx.bpf.c — clang -O2 -g -target bpf -c idx.bpf.c -o idx.bpf.o
#include <linux/bpf.h>
#include <bpf/bpf_helpers.h>
struct { __uint(type, BPF_MAP_TYPE_ARRAY); __uint(max_entries, 1);
         __type(key, __u32); __type(value, char[64]); } counts SEC(".maps");
SEC("xdp") int idx(struct xdp_md *ctx) {
    unsigned char *data = (void *)(long)ctx->data, *end = (void *)(long)ctx->data_end;
    if (data + 14 > end) return XDP_PASS;
    __u32 key = 0; char *v = bpf_map_lookup_elem(&counts, &key);
    if (!v) return XDP_PASS;
    __u8 i = data[13] & 63;     /* change to (data[13] & 63) + 1 to see the rejection */
    v[i]++;
    return XDP_PASS;
}
char LICENSE[] SEC("license") = "GPL";
```
 

```
sudo bpftool -d prog load idx.bpf.o /sys/fs/bpf/idx   # -d prints the verifier log
sudo rm /sys/fs/bpf/idx
```
 

Look for the `var_off=(0x0; 0x3f)` on the masked register and the final `processed N insns` line. With the `+ 1` variant, the load fails with an "invalid access to map value" message that quotes value_size 64. Clang may fold or reorder the arithmetic; if the rejection doesn't appear, compile with `-O1` or inspect with `llvm-objdump -d`. 

Part B is untested here (this dive was built on macOS); Part A's output above is real.


## 14. Question ladder: Test yourself


**Mechanism**

1. What does the verifier know about a byte loaded from a packet, and how is it written in the log?
2. Why does the trace copy ctx from R1 into R6 at the start?
3. What changes at a comparison of a packet pointer against data_end?
4. What does mark_chain_precision do and when is it called?
5. How does bpf_loop avoid unrolling?

**Why**

6. Why keep both a tnum and intervals instead of one domain?
7. Why is tnum_add not just 'OR the two masks'?
8. Why does the Linux verifier never merge states at control-flow joins?
9. Why is the limit expressed in processed instructions rather than program length?

**Counterfactual**

10. What would break if precision tracking were removed but pruning kept?
11. What if the verifier had only intervals and no tnum?
12. Suppose 32-bit subregister bounds had never been added. Would CVE-2021-31440 exist? What would we lose?

**Adversarial**

13. Sketch the generic exploit pattern for a verifier bounds bug.
14. How can a pruning bug be exploitable when every individual check is right?
15. Why does a correct verifier not stop Spectre-style attacks through eBPF?

**Connection**

16. How does PREVAIL's approach differ from Linux's, and what does it buy?
17. How is BCF related to proof-carrying code (1996)?
18. What does AEE trade compared to fixing verifier bugs?

**Open**

19. What would a machine-checked soundness proof of the Linux verifier have to cover beyond the range operators?
20. Should Rust replace the verifier for kernel extensions?

### Answers

<details><summary>1. What does the verifier know about a byte loaded from a packet, and how is it written in the log?</summary>

A SCALAR_VALUE with umin 0, umax 255 and tnum (0x0; 0xff): the top 56 bits are known zero, the low 8 unknown. The log prints it as var_off=(0x0; 0xff) next to the bounds.

</details>

<details><summary>2. Why does the trace copy ctx from R1 into R6 at the start?</summary>

Helper calls clobber R1–R5 (they become NOT_INIT after the call). R6–R9 are callee-saved, so values needed after a call must live there.

</details>

<details><summary>3. What changes at a comparison of a packet pointer against data_end?</summary>

On the branch where ptr+14 ≤ data_end, every packet pointer sharing that id gets range r=14, so later loads at offsets below 14 are proven in bounds.

</details>

<details><summary>4. What does mark_chain_precision do and when is it called?</summary>

When a scalar starts to matter for safety (pointer arithmetic, a size argument), it walks backward through the instruction history and marks every register or stack slot that contributed to it as precise, in the current and earlier checkpoint states, so pruning compares them exactly.

</details>

<details><summary>5. How does bpf_loop avoid unrolling?</summary>

The callback is verified once with an unknown iteration index; the runtime calls it up to 2²³ times. The loop body never gets walked N times.

</details>

<details><summary>6. Why keep both a tnum and intervals instead of one domain?</summary>

tnum captures bit facts (alignment, masks) intervals can't; intervals capture non-power-of-two bounds (≤ 1500) a tnum rounds up to 2047. reg_bounds_sync lets each tighten the other.

</details>

<details><summary>7. Why is tnum_add not just &#x27;OR the two masks&#x27;?</summary>

Unknown low bits can produce carries into known higher bits. (0; 0x3f) + 1 can be 64, which sets bit 6; ORing masks would claim bit 6 is 0. Comparing min sum and max sum finds every carry-affected bit.

</details>

<details><summary>8. Why does the Linux verifier never merge states at control-flow joins?</summary>

Merging would widen ranges and lose path-specific facts, so a bounds check on one arm would no longer prove the access after the join. Path sensitivity plus pruning keeps those facts at the cost of more states.

</details>

<details><summary>9. Why is the limit expressed in processed instructions rather than program length?</summary>

Cost is paths × path length. A short program with many independent branches can need millions of steps; the 1M cap bounds load-time CPU regardless of program size.

</details>

<details><summary>10. What would break if precision tracking were removed but pruning kept?</summary>

Pruning would rarely fire: states differing in irrelevant counters wouldn't match, loops and diamonds would re-explore, and big programs would hit the 1M limit. Correctness is unaffected; acceptance drops.

</details>

<details><summary>11. What if the verifier had only intervals and no tnum?</summary>

Alignment proofs vanish (x & ~3 is no longer known 4-aligned) and shifts/ORs lose information, so strict-alignment and some packet-offset programs fail. Most mask-based bounds still work through the AND interval rule.

</details>

<details><summary>12. Suppose 32-bit subregister bounds had never been added. Would CVE-2021-31440 exist? What would we lose?</summary>

That specific bug lives in __reg_combine_64_into_32, so no. But every ALU32 op (common with -mcpu=v3) would wipe the 64-bit bounds, causing many false rejections.

</details>

<details><summary>13. Sketch the generic exploit pattern for a verifier bounds bug.</summary>

Find a sequence where the verifier's range for a scalar is narrower than the real value (often 0 vs 1), multiply or shift it into a large offset the verifier believes is 0, add it to a map-value pointer, then read/write out of bounds into adjacent kernel objects to get arbitrary R/W.

</details>

<details><summary>14. How can a pruning bug be exploitable when every individual check is right?</summary>

If a path is pruned against a stored state that wasn't actually a superset (because a scalar that mattered was left imprecise), the unsafe continuation of that path is never walked. CVE-2023-2163 was this.

</details>

<details><summary>15. Why does a correct verifier not stop Spectre-style attacks through eBPF?</summary>

It proves architectural safety only. A mispredicted branch can execute code with values the verifier proved impossible, leaving cache traces; that's why masking, barriers and unprivileged-off defaults exist.

</details>

<details><summary>16. How does PREVAIL&#x27;s approach differ from Linux&#x27;s, and what does it buy?</summary>

PREVAIL is a classic abstract interpreter with joins, widening and a relational Zone domain (x − y ≤ c). It handles loops via invariants in polynomial time and remembers relations like data_end − ptr ≥ 14 across merges, at higher per-state cost.

</details>

<details><summary>17. How is BCF related to proof-carrying code (1996)?</summary>

Same split: untrusted party produces a proof, the kernel only checks it. BCF applies it on demand, only where the verifier's own analysis is too imprecise, with cvc5 producing proofs and a ~5k-line in-kernel checker.

</details>

<details><summary>18. What does AEE trade compared to fixing verifier bugs?</summary>

It enforces the verifier's approximations at runtime, so a soundness bug terminates the program instead of enabling an exploit: 4.5× smaller trusted base, ~1.2% runtime overhead, but the cost is paid on every execution and false rejects remain.

</details>

<details><summary>19. What would a machine-checked soundness proof of the Linux verifier have to cover beyond the range operators?</summary>

Pruning and state equivalence, precision backtracking, liveness, register id linking, helper/kfunc models, post-verification rewriting, and the 32/64-bit sync rules, all on a codebase changing ~200 times a year.

</details>

<details><summary>20. Should Rust replace the verifier for kernel extensions?</summary>

Contested. Rex says yes with a runtime for termination and panics; Starovoitov argues the verifier must stay as the security boundary while programmer-error checks move to rustc. Trusting rustc and unsafe kernel crates is the sticking point.

</details>


## 15. Go deeper next: JIT verification, relational domains, speculation

1. **BPF JIT correctness and Jitterbug**: the verifier proves the bytecode safe; the JIT must preserve that. Jitterbug (OSDI 2020) specifies and checks JITs with Serval, and its authors found and fixed real bugs in several in-kernel JITs. 
2. **Relational abstract domains (Zones, Octagons) and widening**: the PREVAIL approach to loops, and the domain Linux would need to accept "i < n ≤ len" programs. 
3. **Speculative type confusion and transient-execution-aware analysis**: what it would take for a static checker to be sound under speculation (Kirzner & Morrison 2021, and the barrier-based mitigations of 2025).


## Sources: Papers, kernel source, advisories

### Papers 
 
- Gershuni et al., "Simple and Precise Static Analysis of Untrusted Linux Kernel Extensions" (PREVAIL), PLDI 2019 — [pdf](https://VBPF.github.io/assets/prevail-paper.pdf) 
- Vishwanathan, Shachnai, Narayana, Nagarakatte, "Verifying the Verifier: eBPF Range Analysis Verification" (Agni), CAV 2023 — [pdf](https://people.cs.rutgers.edu/~sn349/papers/agni-cav2023.pdf) · [code](https://github.com/bpfverif/agni/) 
- Shachnai et al., "Fixing Latent Unsound Abstract Operators in the eBPF Verifier", SAS 2024 — [link](https://link.springer.com/chapter/10.1007/978-3-031-74776-2_15) 
- Sun & Su, "Validating the eBPF Verifier via State Embedding", OSDI 2024 — [pdf](https://www.usenix.org/system/files/osdi24-sun-hao.pdf) 
- Sun & Su, "Approximation Enforced Execution of Untrusted Linux Kernel Extensions", USENIX Security 2025 — [link](https://www.usenix.org/conference/usenixsecurity25/presentation/sun-hao) 
- Sun & Su, "Prove It to the Kernel: Precise Extension Analysis via Proof-Guided Abstraction Refinement" (BCF), SOSP 2025 — [ACM](https://dl.acm.org/doi/10.1145/3731569.3764796) · [RFC cover letter](https://lkml.iu.edu/2511.0/06798.html) 
- Jia et al., "Safe and usable kernel extensions with Rex", USENIX ATC 2025 — [arXiv](https://arxiv.org/abs/2502.18832) 
- "Comparing the Precision of Abstract Operators in the eBPF Verifier Using Differential Synthesis", 2025 — [link](https://link.springer.com/chapter/10.1007/978-3-032-07106-4_7); "Automatic Synthesis of Abstract Operators for eBPF" (Vayu), 2025 — [link](https://dl.acm.org/doi/10.1145/3748355.3748361) 
- "Characterizing and Bridging the Diagnostic Gap in eBPF Verifier Rejections" (bpfix), 2026 — [arXiv](https://arxiv.org/abs/2607.02748) 
- "Heimdall: Formally Verified Automated Migration of Legacy eBPF Programs to Rust", 2026 — [arXiv](https://arxiv.org/abs/2605.25411) 
- "BeePL: Correct-by-compilation kernel extensions", 2025 — [arXiv](https://arxiv.org/abs/2507.09883) 
- Kirzner & Morrison, "An Analysis of Speculative Type Confusion Vulnerabilities in the Wild", USENIX Security 2021 — [pdf](https://www.usenix.net/system/files/sec21-kirzner.pdf) 
- Nelson et al., "Specification and verification in the field: Applying formal methods to BPF just-in-time compilers in the Linux kernel" (Jitterbug), OSDI 2020 
 

### Code and docs 
 
- Linux kernel: [verifier.c](https://github.com/torvalds/linux/blob/master/kernel/bpf/verifier.c), [tnum.c](https://github.com/torvalds/linux/blob/master/kernel/bpf/tnum.c), [Documentation/bpf/verifier.rst](https://github.com/torvalds/linux/blob/master/Documentation/bpf/verifier.rst) 
- [BPF design Q&A](https://docs.kernel.org/bpf/bpf_design_QA.html) · [kfuncs](https://docs.kernel.org/bpf/kfuncs.html) · [ISA](https://docs.kernel.org/bpf/standardization/instruction-set.html) 
- [ebpf.io verifier concept](https://docs.ebpf.io/linux/concepts/verifier/) · [bpf_iter_num_new](https://docs.ebpf.io/linux/kfuncs/bpf_iter_num_new/) 
- [libbpf-bootstrap minimal.c](https://github.com/libbpf/libbpf-bootstrap/blob/master/examples/c/minimal.c) 
- [falcosecurity/libs#1850](https://github.com/falcosecurity/libs/issues/1850) (verifier log sample) 
- [2014 eBPF verifier posting](https://www.lkml.org/lkml/2014/7/18/137) 
 

### Articles, talks, advisories 
 
- [Chaignon, state pruning timeline](https://pchaigno.github.io/ebpf/2026/01/20/state-pruning-timeline.html) · [LPC 2025 "Making Sense of State Pruning"](https://lpc.events/event/19/sessions/235/) 
- [Isovalent: eBPF, yes it's Turing complete](https://isovalent.com/blog/post/ebpf-yes-its-turing-complete/) 
- [LWN: Rust-first BPF verifier discussion](https://lwn.net/Articles/1075067/) 
- [ZDI: CVE-2021-31440](https://www.zerodayinitiative.com/blog/2021/5/26/cve-2021-31440-an-incorrect-bounds-calculation-in-the-linux-kernel-ebpf-verifier) · [Red Hat: CVE-2021-3490](https://access.redhat.com/security/cve/cve-2021-3490) · [oss-sec: CVE-2022-23222](https://seclists.org/oss-sec/2022/q1/49) · [oss-sec: CVE-2021-4204](https://seclists.org/oss-sec/2022/q2/175) 
- [Google: CVE-2023-2163](https://bughunters.google.com/blog/6303226026131456/a-deep-dive-into-cve-2023-2163-how-we-found-and-fixed-an-ebpf-linux-kernel-vulnerability) · [PT: CVE-2024-41003](https://dbugs.ptsecurity.com/vulnerability/PT-2024-4768) · [OSV: CVE-2026-53671 (PREVAIL)](https://osv.dev/vulnerability/CVE-2026-53671) 
- [Gerhorst: Mitigate Spectre v1 using barriers (RFC)](https://lkml.iu.edu/hypermail/linux/kernel/2502.3/01874.html) · [Phoronix: Spectre-BHI](https://www.phoronix.com/news/Spectre-BHI-Linux-Mitigations) 
- [netdev: disallow unprivileged BPF by default](https://lists.openwall.net/netdev/2021/10/27/370)
