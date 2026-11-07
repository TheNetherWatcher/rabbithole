#!/usr/bin/env python3
"""Toy eBPF-verifier bounds tracker: tnum + unsigned range per register.

Mirrors the kernel's tnum.c (tnum_and, tnum_add, tnum_range, tnum_intersect)
and the bounds sync in verifier.c, on a 64-bit toy. Pure Python, no kernel.
Run: python3 verifier_sim.py
"""
from dataclasses import dataclass, replace

U64 = (1 << 64) - 1


@dataclass(frozen=True)
class Tnum:
    v: int  # bits known to be 1
    m: int  # bits unknown (mask); invariant: v & m == 0

    def __str__(self):
        return f"(value=0x{self.v:x}, mask=0x{self.m:x})"


def tconst(c):
    return Tnum(c & U64, 0)


def tnum_and(a, b):
    alpha, beta = a.v | a.m, b.v | b.m
    v = a.v & b.v
    return Tnum(v, alpha & beta & ~v & U64)


def tnum_add(a, b):
    sv = (a.v + b.v) & U64
    sm = (a.m + b.m) & U64
    sigma = (sm + sv) & U64
    chi = sigma ^ sv
    mu = (chi | a.m | b.m) & U64
    return Tnum(sv & ~mu & U64, mu)


def tnum_intersect(a, b):
    v = a.v | b.v
    mu = a.m & b.m
    return Tnum(v & ~mu & U64, mu)


def tnum_range(lo, hi):
    delta = (1 << (lo ^ hi).bit_length()) - 1
    return Tnum(lo & ~delta & U64, delta)


@dataclass
class Reg:
    name: str
    t: Tnum
    umin: int
    umax: int

    def sync(self):
        # Like __update_reg_bounds: tnum and range refine each other.
        self.umin = max(self.umin, self.t.v)
        self.umax = min(self.umax, self.t.v | self.t.m)
        self.t = tnum_intersect(self.t, tnum_range(self.umin, self.umax))

    def show(self):
        return f"{self.name}: umin={self.umin} umax={self.umax} tnum={self.t}"


def and_const(r, c):
    r.t = tnum_and(r.t, tconst(c))
    r.sync()
    return r


def add_const(r, c):
    r.t = tnum_add(r.t, tconst(c))
    r.umin += c
    r.umax += c
    r.sync()
    return r


def branch_gt(r, k):
    """`if r > k goto taken` (unsigned). Returns (taken, fallthrough) states."""
    taken = replace(r, name=r.name + "*taken")
    taken.umin = max(taken.umin, k + 1)
    taken.sync()
    fall = replace(r, name=r.name + "*fall")
    fall.umax = min(fall.umax, k)
    fall.sync()
    return taken, fall


def map_access_ok(off_reg, size, value_size):
    """Byte range [off, off+size) must fit in the map value for every off."""
    worst_end = off_reg.umax + size
    return worst_end <= value_size, worst_end


def ctx_len():
    # u32 ctx->len, zero-extended: nothing known except the 32-bit range.
    return Reg("r2", Tnum(0, 0xFFFFFFFF), 0, 0xFFFFFFFF)


def scenario(title, steps, size=1, value_size=64):
    print(f"\n== {title}")
    r = ctx_len()
    print("  " + r.show())
    for label, fn in steps:
        r = fn(r)
        print(f"  {label:<22}-> {r.show()}")
    ok, end = map_access_ok(r, size, value_size)
    verdict = "ACCEPT" if ok else "REJECT"
    print(f"  access {size}B at map_value+{r.name}: worst end {end} vs value_size {value_size} -> {verdict}")


def main():
    scenario(
        "A: mask the index, no branch",
        [("r3 = r2 & 0x3f", lambda r: and_const(replace(r, name="r3"), 0x3F))],
    )
    scenario(
        "B: mask, then +1 (off-by-one)",
        [
            ("r3 = r2 & 0x3f", lambda r: and_const(replace(r, name="r3"), 0x3F)),
            ("r3 += 1", lambda r: add_const(r, 1)),
        ],
    )
    scenario(
        "C: branch check, no mask",
        [("if r2 > 63 (fall)", lambda r: branch_gt(r, 63)[1])],
    )
    scenario(
        "D: no check at all",
        [],
    )
    print("\nKernel log text differs; this only shows the bound arithmetic.")


if __name__ == "__main__":
    main()
