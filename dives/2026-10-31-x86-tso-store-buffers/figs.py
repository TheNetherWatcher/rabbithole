#!/usr/bin/env python3
"""Original diagrams for this dive (img/fig/own-*.svg). Palette classes only."""
import pathlib
F = pathlib.Path(__file__).parent / "img" / "fig"; F.mkdir(parents=True, exist_ok=True)
def T(x, y, s, cls="t-ink", size=13, anchor="start", weight=400, mono=False):
    fam = "ui-monospace,monospace" if mono else "system-ui,sans-serif"
    return f'<text x="{x}" y="{y}" class="{cls}" text-anchor="{anchor}" style="font:{weight} {size}px {fam}">{s}</text>'
def R(x, y, w, h, cls="f-panel s-line", rx=6, sw=1.5, extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" class="{cls}" stroke-width="{sw}" {extra}/>'
def svg(name, w, h, body, label):
    s = f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{label}">{body}</svg>'
    (F / name).write_text(s); print(name, len(s))
AH = '<defs><marker id="{id}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0L10,5L0,10z" class="f-mute"/></marker></defs>'

# 1. abstract machine
b = AH.format(id="m-ah")
for i, x in enumerate([60, 300, 540]):
    b += R(x, 20, 180, 50) + T(x + 90, 50, f"Thread {i}" if i < 2 else "Thread n", anchor="middle", weight=600)
    b += R(x + 20, 100, 140, 120, "f-code s-line")
    b += T(x + 90, 92, "FIFO write buffer", "t-mute", 12, "middle")
    for k in range(3):
        b += R(x + 32, 112 + k * 34, 116, 26, "f-hl s-warn", 4)
        b += T(x + 90, 130 + k * 34, ["W x=1", "W y=2", "W z=0"][k] if i == 0 else (["W y=1"] if i == 1 else ["W z=5"])[0], "t-ink", 12, "middle", mono=True) if (i == 0 or k == 0) else ""
    b += f'<line x1="{x+90}" y1="70" x2="{x+90}" y2="100" class="s-mute" stroke-width="1.5" marker-end="url(#m-ah)"/>'
    b += f'<line x1="{x+90}" y1="220" x2="{x+90}" y2="270" class="s-mute" stroke-width="1.5" marker-end="url(#m-ah)"/>'
    b += f'<path d="M{x+30} 70 C {x-10} 140, {x-10} 220, {x+40} 270" class="s-acc" fill="none" stroke-width="1.5" stroke-dasharray="5 4" marker-end="url(#m-ah)"/>'
b += T(510, 50, "· · ·", "t-mute", 18, "middle")
b += R(60, 272, 660, 56, "f-plain s-ok") + T(390, 305, "Shared memory  (one value per address; coherence makes the caches act like this)", anchor="middle")
b += T(22, 180, "reads: own buffer first,", "t-mute", 12) if False else ""
b += T(60, 352, "dashed: a read checks its own buffer first (newest match wins), else memory · solid: buffer drains oldest-first · LOCK'd ops take a global lock with an empty buffer", "t-mute", 12)
svg("own-tso-machine.svg", 780, 365, b, "x86-TSO abstract machine: threads with FIFO write buffers above a shared memory and a global lock")

# 2. SB event graph cycle
b = AH.format(id="c-ah")
nodes = {"a": (120, 70, "a: W x=1"), "b": (120, 230, "b: R y → 0"), "c": (520, 70, "c: W y=1"), "d": (520, 230, "d: R x → 0")}
for k, (x, y, s) in nodes.items():
    b += R(x - 80, y - 22, 160, 44, "f-panel s-line") + T(x, y + 5, s, anchor="middle", mono=True)
def arrow(x1, y1, x2, y2, cls, dash=""):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" class="{cls}" stroke-width="2" {dash} marker-end="url(#c-ah)"/>'
b += arrow(120, 92, 120, 206, "s-bad", 'stroke-dasharray="6 4"') + T(132, 152, "po (W→R): SC keeps,", "t-mute", 12) + T(132, 168, "TSO drops", "t-mute", 12)
b += arrow(520, 92, 520, 206, "s-bad", 'stroke-dasharray="6 4"') + T(508, 152, "po (W→R): SC keeps,", "t-mute", 12, "end") + T(508, 168, "TSO drops", "t-mute", 12, "end")
b += arrow(200, 222, 440, 88, "s-acc") + arrow(440, 238, 200, 82, "s-acc2")
b += f'<line x1="40" y1="290" x2="70" y2="290" class="s-acc" stroke-width="3"/>' + T(78, 295, "b read y before c wrote it (from-read)", "t-ink", 12)
b += f'<line x1="340" y1="290" x2="370" y2="290" class="s-acc2" stroke-width="3"/>' + T(378, 295, "d read x before a wrote it", "t-ink", 12)
b += T(320, 328, "SC keeps the dashed edges: a→b→c→d→a is a cycle, so no single order exists.", "t-ink", 13, "middle")
b += T(320, 348, "TSO drops them: the order b, d, a, c is valid, and both loads return 0.", "t-ink", 13, "middle")
svg("own-sb-cycle.svg", 640, 362, b, "SB litmus test as an event graph; the cycle exists only with the store-to-load program-order edges")

# 3. reordering matrix
rows = [("SC", ["no", "no", "no", "no", "yes"]), ("x86-TSO", ["yes", "no", "no", "no", "yes*"]), ("PSO", ["yes", "yes", "no", "no", "yes*"]),
        ("ARMv8 / RVWMO", ["yes", "yes", "yes", "yes", "yes*"]), ("POWER", ["yes", "yes", "yes", "yes", "no"])]
cols = ["W→R", "W→W", "R→R", "R→W", "multi-copy atomic"]
b = T(20, 30, "May the hardware reorder this pair (different addresses)?", weight=600, size=14)
cw = [150, 100, 100, 100, 100, 170]; xs = [20]
for w in cw[:-1]: xs.append(xs[-1] + w)
for j, c in enumerate(["model"] + cols):
    b += T(xs[j] + 8, 64, c, "t-mute", 12, weight=600)
for i, (m, v) in enumerate(rows):
    y = 76 + i * 40
    b += R(20, y, sum(cw), 34, "f-panel s-line", 4, 1)
    b += T(28, y + 22, m, weight=600)
    for j, val in enumerate(v):
        cls = "f-hl s-warn" if val == "yes" and j < 4 else ("f-plain s-ok" if j < 4 else "f-none s-line")
        if j < 4: b += R(xs[j + 1] + 8, y + 5, cw[j + 1] - 16, 24, cls, 4, 1)
        b += T(xs[j + 1] + cw[j + 1] / 2, y + 22, val, anchor="middle", mono=True)
b += T(20, 292, "* other-multi-copy-atomic: a core may see its own store early (forwarding); all other cores see it at once.", "t-mute", 12)
svg("own-reorder-matrix.svg", 760, 305, b, "Table of which access pairs SC, TSO, PSO, ARMv8 and POWER may reorder")

# 4. codegen table
rows = [("seq_cst store", "xchg %edi, x(%rip)", "stlr w0, [x8]", True), ("release store", "mov %edi, x(%rip)", "stlr w0, [x8]", False),
        ("seq_cst load", "mov x(%rip), %eax", "ldar w0, [x8]", False), ("seq_cst fence", "lock orl $0,-64(%rsp)", "dmb ish", True)]
b = T(20, 28, "Clang 21, -O2, same C11 source", weight=600, size=14)
b += T(200, 58, "x86-64", "t-mute", 12, weight=600) + T(470, 58, "AArch64", "t-mute", 12, weight=600)
for i, (op, x, a, cost) in enumerate(rows):
    y = 70 + i * 42
    b += R(20, y, 680, 36, "f-panel s-line", 4, 1) + T(30, y + 23, op, weight=600)
    b += R(196, y + 5, 256, 26, "f-hl s-warn" if cost else "f-code s-line", 4, 1) + T(206, y + 23, x, mono=True, size=12)
    b += R(466, y + 5, 220, 26, "f-code s-line", 4, 1) + T(476, y + 23, a, mono=True, size=12)
b += T(20, 256, "Highlighted: the only x86 instructions that cost anything; both restore the store→load order TSO leaves out.", "t-mute", 12)
svg("own-codegen.svg", 720, 270, b, "Compiler output for C11 atomics on x86-64 and AArch64")

# 5. measured results
data = [("SB, arm64 native", 50.8), ("SB, x86 under Rosetta (TSO)", 99.5), ("SB + seq_cst fence (both)", 0.0), ("MP (both)", 0.0)]
b = T(20, 28, "Forbidden-under-SC outcomes, 2,000,000 runs each, Apple M4 Pro", weight=600, size=14)
for i, (l, v) in enumerate(data):
    y = 50 + i * 46
    b += T(20, y + 22, l, size=13)
    b += R(260, y + 6, 400, 24, "f-code s-line", 4, 1)
    if v > 0: b += R(260, y + 6, 400 * v / 100, 24, "f-acc s-acc" if i else "f-acc2 s-acc2", 4, 1)
    b += T(670, y + 23, f"{v:.1f}%", mono=True)
b += T(20, 248, "Measured while writing this dive with code/litmus.c; rates depend heavily on the harness.", "t-mute", 12)
svg("own-litmus-results.svg", 730, 262, b, "Bar chart of litmus test results")
