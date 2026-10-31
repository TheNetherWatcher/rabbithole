#!/usr/bin/env python3
"""Hero emblem + card visuals (img/*.svg). Palette classes only."""
import pathlib
I = pathlib.Path(__file__).parent / "img"
def W(n, s): (I / n).write_text(s); print(n, len(s))

# hero: FIFO buffers of blocks draining into a memory bar; a load arc jumps past a queue
L1 = '<g class="layer" data-depth="0.05"><defs><pattern id="hdots" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1" class="f-line"/></pattern></defs><rect width="1200" height="320" fill="url(#hdots)"/></g>'
L2 = '<g class="layer" data-depth="0.12">' + '<rect x="120" y="236" width="960" height="34" rx="10" class="f-plain s-ok" stroke-width="2"/>' + \
     "".join(f'<rect x="{140+k*58}" y="244" width="46" height="18" rx="4" class="{"f-ok" if k in (3,7,11) else "f-panel"} s-line" stroke-width="1"/>' for k in range(16)) + '</g>'
q = ""
for r, (x0, n) in enumerate([(180, 5), (520, 3), (840, 4)]):
    q += f'<rect x="{x0-14}" y="90" width="{n*44+24}" height="64" rx="10" class="f-code s-line" stroke-width="1.5"/>'
    for k in range(n):
        cls = "f-hl s-warn" if k else "f-acc2 s-acc2"
        q += f'<rect x="{x0+k*44}" y="102" width="36" height="40" rx="5" class="{cls}" stroke-width="1.5"/>'
    q += f'<path d="M{x0+18} 154 L{x0+18} 230" class="s-mute flow" stroke-width="2" stroke-dasharray="4 6" fill="none"/>'
L3 = '<g class="layer" data-depth="0.2">' + q + '</g>'
L4 = '<g class="layer" data-depth="0.32"><path d="M640 232 C 600 150, 560 40, 470 60" class="s-acc draw" stroke-width="3" fill="none"/><circle cx="470" cy="60" r="7" class="f-acc pulse"/><rect x="532" y="102" width="36" height="40" rx="5" class="f-none s-acc blink" stroke-width="3"/></g>'
W("hero.svg", '<svg viewBox="0 0 1200 320" preserveAspectRatio="xMidYMid slice" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">' + L1 + L2 + L3 + L4 + '</svg>')

V = lambda body: f'<svg viewBox="0 0 160 100" xmlns="http://www.w3.org/2000/svg">{body}</svg>'
r = lambda x, y, w, h, c, rx=3: f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" class="{c}" stroke-width="1.5"/>'
t = lambda x, y, s, c="t-mute", a="start": f'<text x="{x}" y="{y}" class="{c}" text-anchor="{a}" style="font:11px system-ui,sans-serif">{s}</text>'
ln = lambda x1, y1, x2, y2, c="s-mute", extra="": f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" class="{c}" stroke-width="2" {extra}/>'
cards = {
 "plain": r(14, 20, 50, 30, "f-panel s-line") + r(96, 20, 50, 30, "f-panel s-line") + r(20, 56, 38, 16, "f-hl s-warn") + r(102, 56, 38, 16, "f-hl s-warn") + r(14, 80, 132, 14, "f-plain s-ok") + t(39, 40, "Ana", "t-ink", "middle") + t(121, 40, "Ben", "t-ink", "middle"),
 "ctx": "".join(r(14 + k * 36, 30, 28, 40, "f-panel s-line") for k in range(4)) + t(28, 86, "SC", a="middle") + t(64, 86, "MESI", a="middle") + t(100, 86, "OoO", a="middle") + t(136, 86, "fence", a="middle"),
 "world": "".join(r(12 + (k % 4) * 36, 18 + (k // 4) * 36, 30, 28, "f-panel s-line") for k in range(8)) + r(12, 18, 30, 28, "f-acc s-acc"),
 "onel": r(14, 34, 132, 30, "f-panel s-line") + t(80, 54, "only W→R", "t-ink", "middle") + ln(20, 76, 140, 76, "s-warn", 'stroke-dasharray="3 3"'),
 "problem": r(14, 20, 56, 26, "f-panel s-line") + r(90, 20, 56, 26, "f-panel s-line") + t(42, 37, "r0=0", "t-ink", "middle") + t(118, 37, "r1=0", "t-ink", "middle") + r(30, 62, 100, 22, "f-bad s-bad") + t(80, 77, "both in", "t-ink", "middle"),
 "model": r(14, 12, 132, 18, "f-panel s-line") + r(24, 38, 50, 26, "f-code s-line") + r(86, 38, 50, 26, "f-code s-line") + r(30, 44, 16, 14, "f-hl s-warn") + r(50, 44, 16, 14, "f-hl s-warn") + r(14, 74, 132, 18, "f-plain s-ok"),
 "mech": "".join(r(16 + k * 26, 30, 22, 30, "f-hl s-warn" if k < 3 else "f-code s-line") for k in range(5)) + '<path d="M120 76 C 100 92, 40 92, 24 64" class="s-acc" stroke-width="2" fill="none"/>' + r(140, 30, 10, 30, "f-ok"),
 "math": t(14, 30, "L&lt;L  L&lt;S  S&lt;S", "t-ink") + t(14, 56, "S&lt;L  ✗", "t-ink") + ln(14, 66, 146, 66, "s-line") + t(14, 88, "+ forwarding", "t-mute"),
 "why": "".join(r(18 + k * 34, 30, 26, 40, "f-plain s-ok" if k else "f-hl s-warn") for k in range(4)) + t(31, 86, "W→R", a="middle"),
 "knobs": r(14, 20, 132, 10, "f-code s-line") + r(14, 20, 60, 10, "f-acc") + r(14, 46, 132, 10, "f-code s-line") + r(14, 46, 100, 10, "f-acc2") + r(14, 72, 132, 10, "f-code s-line") + r(14, 72, 30, 10, "f-ok"),
 "breaks": '<path d="M14 70 L44 30 L74 70 L104 30 L134 70" class="s-bad" stroke-width="2.5" fill="none"/>' + r(60, 76, 40, 14, "f-bad"),
 "wild": "".join(r(14 + k * 34, 26, 28, 48, "f-panel s-line") for k in range(4)) + t(28, 86, "gcc", a="middle") + t(62, 86, "jvm", a="middle") + t(96, 86, "linux", a="middle") + t(130, 86, "arm", a="middle"),
 "frontier": ln(14, 60, 146, 60, "s-line") + "".join(f'<circle cx="{30+k*30}" cy="60" r="6" class="{"f-acc" if k > 2 else "f-mute"}"/>' for k in range(5)) + t(14, 86, "2022", ) + t(146, 86, "2025", a="end"),
 "open": '<circle cx="80" cy="46" r="26" class="f-none s-mute" stroke-width="2" stroke-dasharray="5 4"/>' + t(80, 54, "?", "t-ink", "middle"),
 "lineage": ln(14, 50, 146, 50, "s-line") + "".join(f'<circle cx="{20+k*30}" cy="50" r="5" class="f-acc2"/>' for k in range(5)) + t(20, 78, "1979", a="middle") + t(140, 78, "2020", a="middle"),
 "hands": r(14, 16, 132, 70, "f-code s-line") + t(22, 36, "$ ./sb sb", "t-ink") + t(22, 56, "99.5% 0/0", "t-mute") + r(22, 64, 8, 12, "f-acc blink"),
 "quiz": '<circle cx="80" cy="50" r="30" class="f-none s-line" stroke-width="6"/><path d="M80 20 A30 30 0 0 1 108 60" class="s-ok" stroke-width="6" fill="none"/>',
 "next": "".join(r(14 + k * 50, 34, 34, 30, "f-panel s-line") for k in range(3)) + ln(48, 49, 64, 49) + ln(98, 49, 114, 49),
 "sources": "".join(r(30 + k * 6, 20 + k * 6, 90, 56, "f-panel s-line") for k in range(3)),
}
for k, b in cards.items(): W(f"{k}.svg", V(b))
