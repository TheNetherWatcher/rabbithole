#!/usr/bin/env python3
"""Generates sections/story.html: one sticky SVG + 9 scroll steps."""
import pathlib
OUT = pathlib.Path(__file__).parent / "sections" / "story.html"
E = []
def add(s, i=None, o=None, hl=None):
    a = (f' data-in="{i}"' if i else "") + (f' data-out="{o}"' if o else "") + (f' data-hl="{hl}"' if hl else "")
    E.append(s.replace("/>", a + "/>", 1) if s.endswith("/>") and ">" not in s[:-2].split("<", 2)[-1][:0] and s.count("<") == 1 else s.replace(">", a + ">", 1))
def rect(x, y, w, h, cls, rx=8, **k): add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" class="{cls}" stroke-width="1.5"/>', **k)
def text(x, y, s, cls, anchor="start", **k): add(f'<text x="{x}" y="{y}" class="{cls}" text-anchor="{anchor}">{s}</text>', **k)
def path(d, cls, **k): add(f'<path d="{d}" class="{cls}" fill="none" stroke-width="2.5" marker-end="url(#st-ah)"/>', **k)

# captions (top) per step range
caps = [(1, 2, "Two cores, one shared memory"), (2, 3, "Writing straight to memory = waiting"),
        (3, 4, "Park the write in a buffer, keep going"), (4, 5, "A core reads its own parked writes"),
        (5, 6, "Both cores read before either write lands"), (6, 7, "0 and 0: impossible in program order"),
        (7, 8, "A fence: empty the buffer before reading"), (8, 9, "What a fence costs"), (9, 10, "x86-TSO in four numbers")]
for i, o, c in caps: text(20, 28, c, "sf-cap", i=i, o=o)

# cores
rect(20, 48, 200, 58, "f-panel s-line", hl="4 5 6"); text(34, 70, "Core 0", "sf-lab")
text(34, 94, "x = 1 ; r0 = y", "sf-code")
rect(260, 48, 200, 58, "f-panel s-line", hl="5 6"); text(274, 70, "Core 1", "sf-lab")
text(274, 94, "y = 1 ; r1 = x", "sf-code")
# stall clock (step 2)
rect(20, 120, 200, 90, "f-hl s-warn", i=2, o=3); text(120, 152, "stalled", "sf-big", "middle", i=2, o=3)
text(120, 178, "~40–80 cycles for", "sf-lab", "middle", i=2, o=3); text(120, 198, "an L3 ownership miss", "sf-lab", "middle", i=2, o=3)
# store buffers (from 3)
text(20, 134, "store buffer 0", "sf-id", i=3); rect(20, 140, 200, 48, "f-code s-line", i=3, hl="7")
text(260, 134, "store buffer 1", "sf-id", i=5); rect(260, 140, 200, 48, "f-code s-line", i=5)
rect(30, 148, 70, 32, "f-hl s-warn", 5, i=3, o=7); text(65, 170, "x=1", "sf-cell", "middle", i=3, o=7)
rect(270, 148, 70, 32, "f-hl s-warn", 5, i=5, o=8); text(305, 170, "y=1", "sf-cell", "middle", i=5, o=8)
# memory
rect(20, 290, 440, 84, "f-plain s-ok"); text(34, 312, "shared memory", "sf-lab")
rect(70, 324, 140, 38, "f-panel s-line", 6, hl="7"); text(140, 350, "x = 0", "sf-cell", "middle", o=7); text(140, 350, "x = 1", "sf-cell", "middle", i=7)
rect(270, 324, 140, 38, "f-panel s-line", 6); text(340, 350, "y = 0", "sf-cell", "middle")
# step 4: forwarding arrow
path("M100 164 C 160 150, 170 120, 160 108", "s-acc2", i=4, o=5); text(170, 136, "reads x → 1", "sf-small", i=4, o=5)
# step 5-6: both read 0 from memory
path("M330 322 C 300 260, 200 220, 160 108", "s-acc", i=5, o=7); path("M150 322 C 180 260, 300 220, 360 108", "s-acc", i=5, o=7)
text(120, 250, "r0 = y = 0", "sf-small", i=5, o=7); text(300, 250, "r1 = x = 0", "sf-small", i=5, o=7)
rect(110, 214, 260, 40, "f-bad s-bad", 8, i=6, o=7); text(240, 240, "both 0: both take the lock", "sf-inv", "middle", i=6, o=7)
# step 7: fence drain
path("M65 190 C 65 240, 120 280, 130 322", "s-ok", i=7, o=8); text(80, 230, "MFENCE: drain first", "sf-small", i=7, o=8)
path("M140 322 C 200 260, 300 200, 360 108", "s-acc", i=7, o=8); text(270, 250, "r1 = x = 1", "sf-small", i=7, o=8)
# step 8: cost bars
rect(20, 210, 440, 70, "f-bg s-line", 8, i=8, o=9)
text(34, 234, "MFENCE  33 cycles (Skylake)", "sf-small", i=8, o=9); rect(250, 224, 199, 12, "f-acc2", 3, i=8, o=9)
text(34, 262, "XCHG     18 cycles", "sf-small", i=8, o=9); rect(250, 252, 108, 12, "f-acc", 3, i=8, o=9)
# step 9: big numbers overlay
rect(0, 40, 480, 390, "f-bg", 0, i=9); E[-1] = E[-1].replace("/>", ' opacity=".97"/>')
for k, (v, l) in enumerate([("1 of 4", "access pairs x86 may reorder: store→load"), ("56 → 114", "store-buffer entries, Skylake → Golden Cove"),
                            ("33 cyc", "one MFENCE, isolated (uops.info)"), ("99.5%", "SB runs ending 0/0, x86 code in our test")]):
    text(30, 100 + k * 84, v, "sf-num", i=9); text(30, 126 + k * 84, l, "sf-lab", i=9)
# status line
for i, o, s in [(1, 2, "x = y = 0 to start"), (2, 3, "every store miss stalls the core"), (3, 4, "the store retired; memory still says x = 0"),
                (4, 5, "store-to-load forwarding: own writes are never missed"), (5, 6, "other cores can't see into a buffer"),
                (6, 7, "Dekker, Peterson: mutual exclusion broken"), (7, 8, "at least one core now sees a 1"), (8, 9, "compilers use XCHG / lock or, not MFENCE")]:
    text(240, 410, s, "sf-stat", "middle", i=i, o=o)

style = """<style>
#story-fig .sf-cap{fill:var(--ink);font:700 17px var(--serif)}
#story-fig .sf-id{fill:var(--mute);font:600 12px var(--mono)}
#story-fig .sf-lab{fill:var(--ink);font:15px system-ui,sans-serif}
#story-fig .sf-small{fill:var(--ink);font:14px system-ui,sans-serif}
#story-fig .sf-stat{fill:var(--mute);font:italic 14px system-ui,sans-serif}
#story-fig .sf-code{fill:var(--ink);font:14px var(--mono)}
#story-fig .sf-cell{fill:var(--ink);font:700 15px var(--mono)}
#story-fig .sf-big{fill:var(--ink);font:700 18px system-ui,sans-serif}
#story-fig .sf-inv{fill:var(--bg);font:700 14px system-ui,sans-serif}
#story-fig .sf-num{fill:var(--ink);font:700 28px var(--serif)}
</style>"""
steps = [
 '<p class="dropcap">Two processor cores share one memory. Core 0 will set <b>x = 1</b> and then read <b>y</b>; Core 1 will set <b>y = 1</b> and then read <b>x</b>. Run those four steps in any order you like and at least one core reads a 1.</p>',
 '<p><b>The slow way.</b> Before a core may write a cache line it must own it. If another core has it, getting it takes tens of cycles from L3 and hundreds from DRAM. A core that waited for every write would spend much of its time stalled.</p>',
 '<p><b>The key idea.</b> Every x86 core puts finished writes in a private first-in, first-out <b>store buffer</b> and moves on. The buffer drains to memory in order, whenever the cache line arrives.</p>',
 '<p>The core itself is never fooled: a read checks its own buffer first and takes the newest matching write. That is <b>store-to-load forwarding</b>, and it keeps single-threaded code exactly correct.</p>',
 '<p><b>The catch.</b> Other cores can\'t see into the buffer. Core 1 parks y = 1 too. Each core then reads the other\'s variable from memory, where both are still 0.</p>',
 '<p>Both read <b>0</b>. No ordering of the program text produces that, which is why it\'s "forbidden" under sequential consistency. A Dekker or Peterson lock built from exactly these steps lets both threads in.</p>',
 '<p><b>The fix.</b> <code>MFENCE</code>, or any <code>LOCK</code>-prefixed instruction, makes a core wait until its buffer is empty before it reads. Whichever core fences second is now guaranteed to see the other\'s write.</p>',
 '<p><b>The price.</b> A fence waits for every pending write, so it costs more when stores are missing in cache. Isolated, uops.info measures <code>MFENCE</code> at 33 cycles on Skylake and <code>XCHG</code> at 18, so compilers emit <code>XCHG</code> for <code>seq_cst</code> stores and a locked <code>OR</code> for fences.</p>',
 '<p>That one rule (a later read may pass an earlier write to a different address) is the whole difference between x86-TSO and sequential consistency. Everything else stays ordered.</p>',
]
svg = ('<svg id="story-fig" viewBox="0 0 480 430" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Two cores with store buffers above shared memory, showing the store-buffering litmus test">'
       '<defs><marker id="st-ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0L10,5L0,10z" class="f-mute"/></marker></defs>'
       + "\n".join(E) + "</svg>")
OUT.write_text(style + '\n<div class="scrolly">\n<div class="scrolly-fig">' + svg + '</div>\n<div class="scrolly-steps">\n'
               + "\n".join(f'<div class="step">{s}</div>' for s in steps) + "\n</div>\n</div>\n")
print(len(OUT.read_text()))
