"""Generates sections/story.html (scroll story), img/hero.svg, card glyphs and
img/fig/own-key-layout.svg. Palette classes only; no hex colours."""
import math, os

HERE = os.path.dirname(os.path.abspath(__file__))
out = []
def a(s): out.append(s)

def ell(cx, cy, rx, ry, rot, cls, extra=''):
    return (f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" '
            f'transform="rotate({rot} {cx} {cy})" class="{cls}" {extra}/>')

# ---------- story figure ----------
X0, Y0, TS = 20, 50, 60            # 4x4 tiles of 60 viewBox px, each = 16x16 pixels
P = (120, 135)                     # traced pixel, tile id 5
RED = (95, 120, 55, 24, 20)
YEL = (145, 150, 42, 30, 0)
BLU = (150, 110, 60, 16, -35)
RED_TILES = [0, 1, 2, 4, 5, 6]

a('<svg id="story-fig" viewBox="0 0 480 430" xmlns="http://www.w3.org/2000/svg" role="img" '
  'aria-label="A screen cut into 16 tiles, three overlapping Gaussians, their sorted keys and one pixel being blended front to back">')
caps = [(1, 2, 'A scene is millions of soft 3D blobs'),
        (2, 3, 'Naive: every pixel checks every blob'),
        (3, 4, 'Cut the screen into 16×16-pixel tiles'),
        (4, 5, 'Copy each blob into every tile it touches'),
        (5, 6, 'One radix sort: by tile, then by depth'),
        (6, 7, 'Each pixel blends its tile list, near first'),
        (7, 8, 'Opaque enough? Stop early'),
        (8, 9, 'The catch: one depth per blob'),
        ]
for i, o, t in caps:
    a(f'<text x="20" y="28" class="sf-cap" data-in="{i}" data-out="{o}">{t}</text>')

# screen + blobs (always visible)
a(f'<rect x="{X0}" y="{Y0}" width="{4*TS}" height="{4*TS}" rx="6" class="f-panel s-line" stroke-width="1.5"/>')
a(ell(*BLU, 'f-acc2', 'opacity=".55"'))
a(ell(*YEL, 'f-warn', 'opacity=".6"'))
a(ell(*RED, 'f-bad', 'opacity=".55"'))
# far blobs only visible in step 1-2 to suggest "millions"
for k, (cx, cy, rx, ry, r) in enumerate([(60, 240, 22, 9, 40), (220, 80, 18, 10, -20), (230, 250, 26, 12, 10),
                                         (50, 70, 12, 7, 0), (205, 270, 10, 6, 30), (250, 170, 14, 8, 70)]):
    a(ell(cx, cy, rx, ry, r, 'f-mute', 'opacity=".35"'))

# step 2: rays from every pixel (naive)
a('<g data-in="2" data-out="3">')
for gx in range(6):
    for gy in range(6):
        a(f'<circle cx="{X0+20+gx*40}" cy="{Y0+20+gy*40}" r="2.5" class="f-ink"/>')
a('</g>')
a('<text x="280" y="96" class="sf-lab" data-in="2" data-out="3">2 M pixels</text>')
a('<text x="280" y="120" class="sf-lab" data-in="2" data-out="3">× 3 M blobs</text>')
a('<text x="280" y="150" class="sf-big sf-bad" data-in="2" data-out="3">= 6 × 10¹² tests</text>')
a('<text x="280" y="176" class="sf-lab" data-in="2" data-out="3">per frame. Hopeless.</text>')

# tile grid from step 3
a('<g data-in="3">')
for i in range(1, 4):
    a(f'<line x1="{X0+i*TS}" y1="{Y0}" x2="{X0+i*TS}" y2="{Y0+4*TS}" class="s-ink" stroke-width="1.2" opacity=".55"/>')
    a(f'<line x1="{X0}" y1="{Y0+i*TS}" x2="{X0+4*TS}" y2="{Y0+i*TS}" class="s-ink" stroke-width="1.2" opacity=".55"/>')
for t in range(16):
    a(f'<text x="{X0+(t%4)*TS+5}" y="{Y0+(t//4)*TS+15}" class="sf-id">t{t}</text>')
a('</g>')
a('<text x="280" y="96" class="sf-lab" data-in="3" data-out="4">1080p → 120 × 68</text>')
a('<text x="280" y="120" class="sf-lab" data-in="3" data-out="4">= 8160 tiles,</text>')
a('<text x="280" y="144" class="sf-lab" data-in="3" data-out="4">256 pixels each,</text>')
a('<text x="280" y="168" class="sf-lab" data-in="3" data-out="4">one GPU thread</text>')
a('<text x="280" y="192" class="sf-lab" data-in="3" data-out="4">block per tile.</text>')

# step 4: red's tiles highlighted + key chips
a('<g data-in="4" data-out="5">')
for t in RED_TILES:
    a(f'<rect x="{X0+(t%4)*TS+2}" y="{Y0+(t//4)*TS+2}" width="{TS-4}" height="{TS-4}" rx="4" class="f-none s-bad" stroke-width="3"/>')
a('</g>')
a('<text x="280" y="70" class="sf-lab sf-bad" data-in="4" data-out="5">red blob, depth 2.0</text>')
for k, t in enumerate(RED_TILES):
    y = 84 + k * 30
    a(f'<g data-in="4" data-out="5"><rect x="280" y="{y}" width="180" height="24" rx="5" class="f-code s-bad" stroke-width="1.5"/>'
      f'<text x="290" y="{y+17}" class="sf-cell">tile {t} | 2.0 → red</text></g>')
a('<text x="280" y="280" class="sf-lab" data-in="4" data-out="5">1 blob → 6 copies (keys)</text>')

# step 5-7: sorted list for tile 5
rows = [('tile 4 | …', 'f-code s-line', 0), ('tile 5 | 2.0 red', 'f-code s-bad', 1), ('tile 5 | 5.0 yellow', 'f-code s-warn', 2),
        ('tile 5 | 9.0 blue', 'f-code s-acc2', 3), ('tile 5 | 11 grey', 'f-code s-mute', 4), ('tile 5 | 14 green', 'f-code s-ok', 5),
        ('tile 6 | …', 'f-code s-line', 6)]
for txt, cls, k in rows:
    y = 70 + k * 30
    hl = ' data-hl="6"' if k in (1, 2, 3, 4) else ''
    a(f'<g data-in="5" data-out="8"><rect x="280" y="{y}" width="180" height="24" rx="5" class="{cls}" stroke-width="1.5"{hl}/>'
      f'<text x="290" y="{y+17}" class="sf-cell">{txt}</text></g>')
a('<rect x="280" y="220" width="180" height="24" rx="5" class="f-bg" opacity=".7" data-in="7" data-out="8"/>')
a('<text x="300" y="237" class="sf-lab sf-bad" data-in="7" data-out="8">skipped</text>')
a('<text x="280" y="290" class="sf-lab" data-in="5" data-out="6">ranges[5] = [start, end)</text>')
a(f'<g data-in="6" data-out="8"><rect x="{X0+TS+2}" y="{Y0+TS+2}" width="{TS-4}" height="{TS-4}" rx="4" class="f-none s-acc" stroke-width="3"/>'
  f'<circle cx="{P[0]}" cy="{P[1]}" r="5" class="f-ink"/><circle cx="{P[0]}" cy="{P[1]}" r="9" class="f-none s-ink pulse" stroke-width="1.5"/></g>')

# T bar (steps 6-7)
bx, by, bw = 20, 330, 440
a(f'<g data-in="6" data-out="8"><text x="{bx}" y="{by-10}" class="sf-lab">pixel colour, built front to back</text>'
  f'<rect x="{bx}" y="{by}" width="{bw}" height="30" rx="5" class="f-code s-line"/>')
x = bx
for frac, cls, lab in [(0.60, 'f-bad', '60%'), (0.20, 'f-warn', '20%'), (0.18, 'f-acc2', '18%'), (0.02, 'f-mute', '')]:
    w = frac * bw
    a(f'<rect x="{x:.1f}" y="{by}" width="{w:.1f}" height="30" class="{cls}" opacity=".85"/>')
    if lab:
        a(f'<text x="{x+6:.1f}" y="{by+21}" class="sf-badge">{lab}</text>')
    x += w
a('</g>')
a(f'<text x="{bx}" y="{by+58}" class="sf-lab" data-in="6" data-out="7">T: 1 → 0.40 → 0.20 → 0.02 → 0.0002</text>')
a(f'<text x="{bx}" y="{by+58}" class="sf-big sf-a" data-in="7" data-out="8">T &lt; 10⁻⁴ → pixel done; tile exits when all 256 are</text>')

# step 8: popping
a('<g data-in="8" data-out="9">')
a('<rect x="270" y="50" width="200" height="250" rx="8" class="f-bg s-line" stroke-width="1.2"/>')
a('<text x="282" y="76" class="sf-lab">frame 1: red centre nearer</text>')
a('<rect x="282" y="86" width="60" height="40" rx="4" class="f-acc2" opacity=".8"/><rect x="306" y="96" width="60" height="40" rx="4" class="f-bad" opacity=".9"/>')
a('<text x="282" y="172" class="sf-lab">frame 2: camera turns 2°,</text>')
a('<text x="282" y="192" class="sf-lab">blue centre now nearer</text>')
a('<rect x="306" y="206" width="60" height="40" rx="4" class="f-bad" opacity=".8"/><rect x="282" y="196" width="60" height="40" rx="4" class="f-acc2" opacity=".9"/>')
a('<text x="282" y="282" class="sf-big sf-bad">whole overlap flips: pop</text>')
a('</g>')
a(f'<text x="{bx}" y="{by+20}" class="sf-lab" data-in="8" data-out="9">Order is per blob centre and per tile, not per pixel.</text>')
a(f'<text x="{bx}" y="{by+46}" class="sf-lab" data-in="8" data-out="9">Fixes: per-pixel resorting, ray tracing, sort-free blending.</text>')

# step 9: headline
a('<g data-in="9"><rect x="0" y="0" width="480" height="430" class="f-bg" opacity=".97"/>'
  '<text x="30" y="60" class="sf-cap">Same scenes, same quality class</text>'
  '<text x="30" y="130" class="sf-num">134 FPS</text><text x="210" y="130" class="sf-lab">3DGS, Mip-NeRF360 scenes</text>'
  '<text x="30" y="190" class="sf-num sf-bad">0.06 FPS</text><text x="210" y="190" class="sf-lab">Mip-NeRF360 itself</text>'
  '<text x="30" y="250" class="sf-num">41 min</text><text x="210" y="250" class="sf-lab">training vs ~48 h</text>'
  '<text x="30" y="310" class="sf-num sf-b">734 MB</text><text x="210" y="310" class="sf-lab">the price: memory per scene</text>'
  '<text x="30" y="380" class="sf-lab">All from one global sort and an early exit.</text></g>')
a('</svg>')
svg = '\n'.join(out)

steps = [
    '<p class="dropcap">3D Gaussian Splatting stores a scene as <b>millions of soft, stretched, see-through blobs</b> (Gaussians), each with a position, shape, opacity and colour. A typical outdoor scene ends up with 1–5 million of them. To draw a frame, every pixel needs the blobs in front of it, in the right order.</p>',
    '<p><b>The naive way.</b> Ask every pixel to test every blob and sort the hits by distance. At 1080p that is 2 million pixels times 3 million blobs: trillions of tests per frame. Ray-marching methods like NeRF are slow for a similar reason: hundreds of network queries per pixel, 0.06 frames per second for Mip-NeRF360.</p>',
    '<p><b>The trick starts with tiles.</b> Cut the screen into 16×16-pixel squares. At 1080p that is 8160 tiles. Each tile becomes one GPU thread block, with one thread per pixel. Now a pixel only has to care about blobs that touch its tile.</p>',
    '<p><b>Duplicate.</b> Each blob is projected to a 2D ellipse, boxed at 3 standard deviations, and copied once for every tile the box overlaps. Each copy gets a 64-bit key: <b>tile number in the high bits, depth in the low bits</b>. The red blob here becomes 6 keys.</p><p>In practice the sort sees 5–50× more entries than there are blobs.</p>',
    '<p><b>Sort once.</b> One GPU radix sort over all the keys puts them in tile order, and inside each tile in near-to-far order, for every tile at the same time. A quick pass records where each tile\'s run starts and ends. No per-pixel lists, no atomics.</p>',
    '<p><b>Blend.</b> The tile\'s 256 threads stream its list through shared memory, nearest first. Each pixel adds <code>colour × α × T</code>, where T is the light still getting through, then shrinks T.</p><p>Red takes 60%, yellow 20%, blue 18%: T falls 1 → 0.4 → 0.2 → 0.02.</p>',
    '<p><b>Stop early.</b> When T drops below 10⁻⁴, nothing behind can move the colour by even 0.03 of one 8-bit step, so the pixel stops. When all 256 pixels have stopped, the whole tile quits. This is where most of the speed comes from.</p>',
    '<p><b>The price.</b> Each blob gets <i>one</i> depth (its centre) and each tile one order. Turn the camera a little, two overlapping blobs swap places in the list, and every pixel in their overlap changes colour at once: <b>popping</b>. The fixes, from per-pixel resorting to ray tracing to sort-free blending, are the research frontier.</p>',
    '<p>Result on Mip-NeRF360 scenes: <b>134 FPS</b> at equal-or-better quality than a method that ran at <b>0.06 FPS</b>, trained in ~41 minutes instead of ~48 hours. The cost is memory: <b>734 MB</b> per scene. The cards below take each piece apart.</p>',
]
story = f'''<style>
#story-fig .sf-cap{{fill:var(--ink);font:700 17px var(--serif)}}
#story-fig .sf-id{{fill:var(--mute);font:600 11px var(--mono)}}
#story-fig .sf-lab{{fill:var(--ink);font:15px system-ui,sans-serif}}
#story-fig .sf-big{{fill:var(--ink);font:700 15px system-ui,sans-serif}}
#story-fig .sf-a{{fill:var(--accent)}}#story-fig .sf-b{{fill:var(--accent2)}}#story-fig .sf-bad{{fill:var(--bad)}}
#story-fig .sf-cell{{fill:var(--ink);font:700 13px var(--mono)}}
#story-fig .sf-badge{{fill:var(--bg);font:700 13px var(--mono)}}
#story-fig .sf-num{{fill:var(--ink);font:700 32px var(--serif)}}
</style>
<div class="scrolly">
<div class="scrolly-fig">{svg}</div>
<div class="scrolly-steps">
{chr(10).join(f'<div class="step">{s}</div>' for s in steps)}
</div>
</div>
'''
open(os.path.join(HERE, 'sections/story.html'), 'w').write(story)

# ---------- hero ----------
h = ['<svg viewBox="0 0 1200 320" preserveAspectRatio="xMidYMid slice" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">',
     '<defs><pattern id="hdots" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1" class="f-line"/></pattern></defs>',
     '<g class="layer" data-depth="0.05"><rect width="1200" height="320" fill="url(#hdots)"/></g>']
import random
random.seed(7)
cls = ['f-acc', 'f-acc2', 'f-warn', 'f-bad', 'f-ok']
g = ['<g class="layer" data-depth="0.14">']
for i in range(46):
    cx, cy = random.uniform(80, 1120), random.uniform(70, 270)
    rx, ry = random.uniform(14, 60), random.uniform(5, 18)
    g.append(f'<ellipse cx="{cx:.0f}" cy="{cy:.0f}" rx="{rx:.0f}" ry="{ry:.0f}" transform="rotate({random.uniform(-60,60):.0f} {cx:.0f} {cy:.0f})" class="{random.choice(cls)}" opacity="{random.uniform(.18,.45):.2f}"/>')
g.append('</g>')
h += g
# tile grid over right-centre region, a few lit tiles
g = ['<g class="layer" data-depth="0.22">']
gx0, gy0, s = 420, 64, 48
for i in range(8):
    for j in range(4):
        lit = (i, j) in [(2, 1), (3, 1), (2, 2), (3, 2), (4, 2)]
        c = 'f-none s-acc' if lit else 'f-none s-line'
        g.append(f'<rect x="{gx0+i*s}" y="{gy0+j*s}" width="{s-4}" height="{s-4}" rx="5" class="{c}" stroke-width="{2.5 if lit else 1.2}"/>')
g.append(f'<ellipse cx="{gx0+3.5*s:.0f}" cy="{gy0+2*s:.0f}" rx="88" ry="34" transform="rotate(-15 {gx0+3.5*s:.0f} {gy0+2*s:.0f})" class="f-acc pulse" opacity=".5"/>')
g.append('</g>')
h += g
# sorted key strip (front layer) flowing to the right
g = ['<g class="layer" data-depth="0.32">']
for k in range(12):
    x = 70 + k * 30
    hgt = 18 + (k % 4) * 10
    g.append(f'<rect x="{x}" y="{270-hgt}" width="22" height="{hgt}" rx="3" class="{cls[k//3 % 5]}" opacity=".8"/>')
g.append('<path d="M 440 262 C 600 262 700 290 1130 262" class="s-acc flow" fill="none" stroke-width="2.5" stroke-dasharray="6 8"/>')
# transmittance decay curve
pts = ' '.join(f'{860+i*12},{80+130*(1-math.exp(-i*0.45)):.0f}' for i in range(22))
g.append(f'<polyline points="{pts}" class="s-acc2 draw" fill="none" stroke-width="3"/>')
g.append('</g></svg>')
h += g
open(os.path.join(HERE, 'img/hero.svg'), 'w').write('\n'.join(h))

# ---------- card glyphs (160x100) ----------
S = lambda body: f'<svg viewBox="0 0 160 100" xmlns="http://www.w3.org/2000/svg">{body}</svg>'
E = lambda cx, cy, rx, ry, r, c, o=.6: f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" transform="rotate({r} {cx} {cy})" class="{c}" opacity="{o}"/>'
grid = ''.join(f'<rect x="{20+i*30}" y="{12+j*30}" width="28" height="28" rx="3" class="f-none s-line"/>' for i in range(4) for j in range(3))
cards = {
 'plain': S(E(60, 50, 34, 18, 20, 'f-bad') + E(85, 55, 26, 22, 0, 'f-warn') + E(100, 45, 36, 12, -30, 'f-acc2') + '<circle cx="82" cy="52" r="4" class="f-ink"/>'),
 'ctx': S(''.join(f'<rect x="16" y="{12+k*15}" width="{60+((k*37)%60)}" height="9" rx="3" class="f-line"/>' for k in range(6)) + '<circle cx="130" cy="50" r="18" class="f-none s-acc" stroke-width="2"/>'),
 'world': S('<rect x="14" y="20" width="60" height="44" rx="5" class="f-panel s-line"/><rect x="86" y="20" width="60" height="44" rx="5" class="f-panel s-line"/>' + E(44, 42, 18, 9, 20, 'f-acc') + E(116, 42, 18, 9, -20, 'f-acc2') + '<text x="16" y="84" class="t-mute">viewer</text><text x="88" y="84" class="t-mute">.spz/.ply</text>'),
 'onel': S('<rect x="14" y="40" width="132" height="20" rx="5" class="f-code s-line"/>' + ''.join(f'<circle cx="{30+k*26}" cy="80" r="5" class="f-warn"/>' for k in range(5))),
 'problem': S('<text x="12" y="28" class="t-mute">NeRF</text><rect x="12" y="34" width="6" height="12" rx="2" class="f-bad"/><text x="12" y="70" class="t-mute">3DGS</text><rect x="12" y="76" width="136" height="12" rx="2" class="f-ok"/><text x="24" y="45" class="t-ink">0.06 fps</text><text x="100" y="72" class="t-ink">134</text>'),
 'model': S(grid + '<rect x="51" y="43" width="26" height="26" rx="3" class="f-none s-acc" stroke-width="2.5"/>'),
 'mech': S(grid + E(70, 50, 34, 14, 20, 'f-bad', .5) + ''.join(f'<rect x="{140}" y="{14+k*13}" width="14" height="10" rx="2" class="f-code s-bad"/>' for k in range(6))),
 'math': S('<path d="M10 85 C 50 85 60 15 80 15 C 100 15 110 85 150 85" class="s-acc" fill="none" stroke-width="2.5"/><line x1="80" y1="15" x2="80" y2="88" class="s-mute" stroke-dasharray="3 3"/><text x="96" y="30" class="t-mute">e^(−½dᵀΣ⁻¹d)</text>'),
 'why': S(''.join(f'<rect x="{14+k*14}" y="30" width="12" height="40" rx="2" class="{["f-bad","f-warn","f-acc2","f-ok"][k//3]}"/>' for k in range(10))),
 'knobs': S(''.join(f'<line x1="20" y1="{25+k*25}" x2="140" y2="{25+k*25}" class="s-line" stroke-width="3"/><circle cx="{40+k*35}" cy="{25+k*25}" r="7" class="f-acc"/>' for k in range(3))),
 'breaks': S(E(65, 50, 34, 14, 15, 'f-bad', .7) + E(95, 50, 34, 14, -15, 'f-acc2', .7) + '<text x="60" y="90" class="t-ink">pop!</text>'),
 'wild': S('<rect x="14" y="16" width="132" height="68" rx="6" class="f-panel s-line"/><rect x="14" y="16" width="132" height="12" rx="6" class="f-line"/>' + E(80, 58, 30, 14, 10, 'f-ok')),
 'frontier': S('<line x1="10" y1="60" x2="150" y2="60" class="s-line" stroke-width="2"/>' + ''.join(f'<circle cx="{20+k*26}" cy="60" r="6" class="{"f-acc" if k > 2 else "f-mute"}"/>' for k in range(6)) + '<text x="10" y="84" class="t-mute">2023</text><text x="120" y="84" class="t-mute">2026</text>'),
 'open': S('<text x="58" y="70" class="t-ink" style="font-size:50px">?</text>' + E(40, 40, 18, 8, 20, 'f-acc2', .4) + E(120, 60, 18, 8, -20, 'f-warn', .4)),
 'lineage': S('<path d="M15 70 L 145 30" class="s-line" stroke-width="2"/>' + ''.join(f'<circle cx="{15+k*32.5}" cy="{70-k*10}" r="6" class="f-acc2"/>' for k in range(5)) + '<text x="10" y="92" class="t-mute">1990</text><text x="118" y="22" class="t-mute">2026</text>'),
 'hands': S('<rect x="14" y="14" width="132" height="72" rx="6" class="f-code s-line"/><text x="22" y="38" class="t-ink">$ python3</text><text x="22" y="56" class="t-mute">15.7x dup</text><text x="22" y="74" class="t-mute">58 blended</text>'),
 'quiz': S('<circle cx="80" cy="50" r="32" class="f-none s-line" stroke-width="6"/><path d="M80 18 A32 32 0 0 1 110 62" class="s-ok" fill="none" stroke-width="6"/><text x="70" y="56" class="t-ink">21</text>'),
 'next': S(''.join(f'<rect x="{14+k*48}" y="34" width="40" height="32" rx="5" class="f-panel s-acc"/>' for k in range(3)) + '<path d="M56 50 h8 M104 50 h8" class="s-acc" stroke-width="2"/>'),
 'sources': S(''.join(f'<rect x="{30+k*8}" y="{20+k*6}" width="80" height="54" rx="4" class="f-panel s-line"/>' for k in range(3))),
}
for k, v in cards.items():
    open(os.path.join(HERE, f'img/{k}.svg'), 'w').write(v)

# ---------- original diagram: key layout ----------
d = ['<svg viewBox="0 0 760 230" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="64-bit sort key: tile id in high bits, float depth bits in low bits">',
     '<style>.kl{font:14px system-ui,sans-serif}.km{font:700 13px ui-monospace,monospace}</style>',
     '<text x="20" y="28" class="kl t-ink" style="font-weight:700">One sort key per (Gaussian, tile) pair</text>',
     '<rect x="20" y="50" width="340" height="56" rx="6" class="f-acc2" opacity=".25"/><rect x="20" y="50" width="340" height="56" rx="6" class="f-none s-acc2" stroke-width="2"/>',
     '<rect x="360" y="50" width="380" height="56" rx="6" class="f-warn" opacity=".25"/><rect x="360" y="50" width="380" height="56" rx="6" class="f-none s-warn" stroke-width="2"/>',
     '<text x="34" y="74" class="km t-ink">bits 63…32: tile id = ty·tiles_x + tx</text>',
     '<text x="34" y="96" class="km t-mute">only ⌈log₂ #tiles⌉ of them non-zero</text>',
     '<text x="374" y="74" class="km t-ink">bits 31…0: IEEE-754 bits of view z</text>',
     '<text x="374" y="96" class="km t-mute">z &gt; 0.2, so float order = uint order</text>',
     '<text x="20" y="140" class="kl t-ink">G7 (z = 2.0) in tile 1:</text><text x="200" y="140" class="km t-ink">0x00000001_40000000 → value 7</text>',
     '<text x="20" y="164" class="kl t-ink">G3 (z = 5.0) in tile 1:</text><text x="200" y="164" class="km t-ink">0x00000001_40A00000 → value 3</text>',
     '<text x="20" y="188" class="kl t-ink">G7 (z = 2.0) in tile 2:</text><text x="200" y="188" class="km t-ink">0x00000002_40000000 → value 7</text>',
     '<text x="20" y="216" class="kl t-mute">Radix sort over bits 0 … 32+⌈log₂ #tiles⌉ → grouped by tile, near-to-far inside each tile.</text>',
     '</svg>']
os.makedirs(os.path.join(HERE, 'img/fig'), exist_ok=True)
open(os.path.join(HERE, 'img/fig/own-key-layout.svg'), 'w').write('\n'.join(d))
print('ok', len(story), 'story bytes;', os.path.getsize(os.path.join(HERE, 'img/hero.svg')), 'hero bytes')
