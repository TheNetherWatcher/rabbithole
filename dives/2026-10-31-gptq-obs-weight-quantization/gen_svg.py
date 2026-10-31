#!/usr/bin/env python3
"""Generates hero, card visuals, the scroll-story SVG and original figures for this dive."""
import pathlib

D = pathlib.Path(__file__).resolve().parent
IMG = D / "img"
(IMG / "fig").mkdir(parents=True, exist_ok=True)


def save(name, body, vb="0 0 160 100"):
    (IMG / name).write_text(f'<svg viewBox="{vb}" xmlns="http://www.w3.org/2000/svg">{body}</svg>\n')


# ---------- hero: a weight matrix, columns snapping to a grid left to right, error flowing right ----------
def hero():
    g = []
    g.append('<defs><pattern id="hdots" width="22" height="22" patternUnits="userSpaceOnUse">'
             '<circle cx="2" cy="2" r="1.3" class="f-line"/></pattern></defs>')
    g.append('<g class="layer" data-depth="0.05"><rect width="1200" height="320" fill="url(#hdots)"/>'
             + "".join(f'<line x1="60" y1="{y}" x2="1140" y2="{y}" class="s-line" stroke-width="1" opacity=".6"/>'
                       for y in range(80, 281, 25)) + '</g>')
    # matrix of bars: quantized columns (left) sit exactly on grid lines; unquantized drift
    import math
    cells = []
    cols, rows = 24, 6
    for c in range(cols):
        x = 120 + c * 40
        for r in range(rows):
            y0 = 92 + r * 32
            v = math.sin(c * 1.7 + r * 2.3) * 0.5 + math.cos(c * 0.6 - r) * 0.4
            if c < 10:
                h = round(v * 2) / 2 * 12
                cls = "f-acc"
            elif c < 14:
                h = v * 12
                cls = "f-acc2"
            else:
                h = v * 12
                cls = "f-mute"
            cells.append(f'<rect x="{x}" y="{y0 + 12 - max(h, 0):.1f}" width="26" height="{abs(h) + 2:.1f}" rx="3" class="{cls}" opacity=".85"/>')
    g.append('<g class="layer" data-depth="0.14">' + "".join(cells) + '</g>')
    # the active column + error arrows sweeping right
    g.append('<g class="layer" data-depth="0.24">'
             '<rect x="512" y="80" width="34" height="200" rx="6" class="f-none s-acc pulse" stroke-width="3"/>'
             + "".join(f'<path d="M548 {108 + r * 32} C 620 {96 + r * 32}, 700 {120 + r * 32}, 1100 {108 + r * 32}" '
                       f'class="f-none s-acc2 flow" stroke-width="2" opacity=".7"/>' for r in range(0, 6, 2))
             + '</g>')
    g.append('<g class="layer" data-depth="0.32">'
             '<path d="M90 70 L90 290 M90 70 L80 82 M90 70 L100 82" class="f-none s-mute" stroke-width="2"/>'
             '<circle cx="1110" cy="160" r="14" class="f-acc2 blink"/></g>')
    (IMG / "hero.svg").write_text('<svg viewBox="0 0 1200 320" preserveAspectRatio="xMidYMid slice" '
                                  'xmlns="http://www.w3.org/2000/svg">' + "".join(g) + '</svg>\n')


def cards():
    # plain: a jar of marbles being moved into slots, leftover carried over
    save("plain.svg", "".join(f'<rect x="{12 + i * 28}" y="54" width="22" height="30" rx="4" class="f-panel s-line" stroke-width="1.2"/>' for i in range(5))
         + "".join(f'<circle cx="{23 + i * 28}" cy="{76 - k * 8}" r="3.5" class="f-acc"/>' for i, n in enumerate([2, 3, 1, 2, 3]) for k in range(n))
         + '<path d="M30 40 C 50 22, 70 22, 90 40" class="f-none s-acc2 draw" stroke-width="2"/><path d="M86 34 L91 41 L83 42" class="f-none s-acc2" stroke-width="2"/>'
         + '<text x="60" y="18" class="t-mute" font-size="9" text-anchor="middle">carry the leftover</text>')
    save("ctx.svg", "".join(f'<rect x="{14 + c * 22}" y="{16 + r * 22}" width="18" height="18" rx="3" class="{"f-acc" if (r + c) % 3 == 0 else "f-panel"} s-line" stroke-width="1"/>' for r in range(4) for c in range(4))
         + '<text x="112" y="40" class="t-mute" font-size="11">W·X</text><path d="M108 56 H148" class="s-mute draw" stroke-width="1.5"/><text x="112" y="74" class="t-mute" font-size="11">int4</text>')
    save("world.svg", "".join(f'<rect x="{10 + i * 37}" y="30" width="30" height="40" rx="5" class="f-panel s-{c}" stroke-width="1.5"/><text x="{25 + i * 37}" y="55" class="t-mute" font-size="8" text-anchor="middle">{t}</text>'
                              for i, (t, c) in enumerate([("HF", "acc"), ("vLLM", "acc2"), ("Marlin", "ok"), ("EXL2", "warn")])))
    save("onel.svg", '<rect x="14" y="30" width="132" height="22" rx="5" class="f-panel s-line"/><text x="80" y="45" class="t-mute" font-size="9" text-anchor="middle">"round smarter"</text>'
         + "".join(f'<path d="M{30 + i * 25} 54 V{70 + (i % 2) * 8}" class="s-acc draw" style="--d:{i}" stroke-width="1.5"/><circle cx="{30 + i * 25}" cy="{74 + (i % 2) * 8}" r="4" class="f-acc2"/>' for i in range(5)))
    save("problem.svg", '<path d="M14 86 H150 M14 86 V10" class="s-mute" stroke-width="1"/>'
         + '<path d="M20 70 L50 74 L80 76 L110 78 L145 79" class="f-none s-ok draw" stroke-width="2"/>'
         + '<path d="M20 60 L50 30 L70 72 L95 78 L115 12 L145 70" class="f-none s-bad draw" stroke-width="2" stroke-dasharray="3 3"/>'
         + '<text x="118" y="10" class="t-mute" font-size="9">RTN</text><text x="118" y="94" class="t-mute" font-size="9">GPTQ</text>')
    save("model.svg", '<rect x="12" y="20" width="60" height="60" rx="6" class="f-panel s-line"/>'
         + "".join(f'<rect x="{18 + i * 13}" y="{32 + (i % 3) * 12}" width="9" height="9" rx="2" class="f-acc"/>' for i in range(4))
         + '<path d="M78 50 H96" class="s-acc2 flow" stroke-width="2"/><rect x="100" y="20" width="48" height="60" rx="6" class="f-panel s-acc2" stroke-width="1.5"/>'
         + '<text x="124" y="54" class="t-mute" font-size="9" text-anchor="middle">budget</text>')
    save("mech.svg", "".join(f'<rect x="{14 + c * 26}" y="{14 + r * 24}" width="20" height="18" rx="3" class="{"f-acc" if c < 2 else ("f-acc2" if c == 2 else "f-mute")}" opacity="{1 if c < 3 else .5}"/>' for r in range(3) for c in range(5))
         + '<rect x="64" y="10" width="28" height="74" rx="4" class="f-none s-acc pulse" stroke-width="2"/><path d="M94 90 H150" class="s-acc2 flow" stroke-width="2"/>')
    save("math.svg", '<path d="M14 86 H150 M80 86 V10" class="s-mute" stroke-width="1"/>'
         + '<path d="M18 20 Q 80 150 142 20" class="f-none s-acc draw" stroke-width="2"/><circle cx="80" cy="85" r="0" class="f-acc"/>'
         + '<circle cx="66" cy="78" r="4" class="f-acc2 pulse"/><text x="100" y="40" class="t-mute" font-size="10">½δᵀHδ</text>')
    save("why.svg", '<ellipse cx="80" cy="50" rx="62" ry="22" transform="rotate(-28 80 50)" class="f-none s-acc" stroke-width="2"/>'
         + '<ellipse cx="80" cy="50" rx="36" ry="12" transform="rotate(-28 80 50)" class="f-none s-acc" stroke-width="1.2" opacity=".6"/>'
         + '<circle cx="80" cy="50" r="3" class="f-ink"/><circle cx="108" cy="50" r="4" class="f-bad"/><circle cx="94" cy="30" r="4" class="f-ok"/>')
    save("knobs.svg", "".join(f'<line x1="{24 + i * 38}" y1="20" x2="{24 + i * 38}" y2="80" class="s-line" stroke-width="3"/><circle cx="{24 + i * 38}" cy="{30 + (i * 17) % 45}" r="7" class="f-acc s-ink" stroke-width="1"/><text x="{24 + i * 38}" y="95" class="t-mute" font-size="8" text-anchor="middle">{t}</text>'
                              for i, t in enumerate(["bits", "group", "damp", "order"])))
    save("breaks.svg", '<path d="M14 86 H150" class="s-mute" stroke-width="1"/>'
         + "".join(f'<rect x="{18 + i * 14}" y="{86 - h}" width="10" height="{h}" rx="2" class="{"f-bad" if h > 50 else "f-mute"}"/>' for i, h in enumerate([8, 10, 7, 9, 72, 8, 11, 6, 64, 9]))
         + '<text x="80" y="14" class="t-mute" font-size="9" text-anchor="middle">outlier channels</text>')
    save("wild.svg", '<rect x="14" y="22" width="132" height="56" rx="6" class="f-code s-line"/>'
         + "".join(f'<rect x="{20 + i * 16}" y="34" width="12" height="12" rx="2" class="f-acc" opacity="{.4 + .07 * i}"/>' for i in range(8))
         + '<text x="80" y="66" class="t-mute" font-size="9" text-anchor="middle">8 × int4 → int32</text>')
    save("frontier.svg", '<path d="M14 60 H150" class="s-mute" stroke-width="1.5"/>'
         + "".join(f'<circle cx="{22 + i * 26}" cy="60" r="5" class="{c}"/><text x="{22 + i * 26}" y="{44 if i % 2 else 82}" class="t-mute" font-size="8" text-anchor="middle">{t}</text>'
                   for i, (t, c) in enumerate([("GPTQ", "f-mute"), ("AWQ", "f-mute"), ("QuIP", "f-acc"), ("QuIP#", "f-acc"), ("QTIP", "f-acc2"), ("FP4", "f-ok")])))
    save("open.svg", '<circle cx="80" cy="50" r="30" class="f-none s-line" stroke-width="2" stroke-dasharray="4 4"/><text x="80" y="60" class="t-ink" font-size="30" text-anchor="middle">?</text>')
    save("lineage.svg", "".join(f'<rect x="{6 + i * 38}" y="40" width="32" height="20" rx="4" class="f-panel s-{"acc" if i == 2 else "line"}" stroke-width="1.5"/><text x="{22 + i * 38}" y="54" class="t-mute" font-size="8" text-anchor="middle">{t}</text>'
                                for i, t in enumerate(["OBS'92", "OBQ'22", "GPTQ", "QuIP#"]))
         + "".join(f'<path d="M{38 + i * 38} 50 H{44 + i * 38}" class="s-mute" stroke-width="1.5"/>' for i in range(3)))
    save("hands.svg", '<rect x="12" y="16" width="136" height="68" rx="6" class="f-code s-line"/><text x="20" y="36" class="t-mute" font-size="9" font-family="monospace">$ python3 gptq_toy.py</text>'
         + '<text x="20" y="54" class="t-ink" font-size="9" font-family="monospace">4-bit RTN .0146</text><text x="20" y="70" class="t-ink" font-size="9" font-family="monospace">GPTQ .0028 5.2x</text><rect x="104" y="62" width="6" height="10" class="f-acc blink"/>')
    save("quiz.svg", '<circle cx="80" cy="50" r="32" class="f-none s-line" stroke-width="6"/><path d="M80 18 A32 32 0 0 1 108 66" class="f-none s-acc draw" stroke-width="6"/><text x="80" y="56" class="t-ink" font-size="18" text-anchor="middle">?</text>')
    save("next.svg", "".join(f'<path d="M20 50 L{120} {20 + i * 30}" class="s-acc draw" style="--d:{i}" stroke-width="1.5"/><circle cx="125" cy="{20 + i * 30}" r="6" class="f-acc2"/>' for i in range(3)) + '<circle cx="20" cy="50" r="7" class="f-acc"/>')
    save("sources.svg", "".join(f'<rect x="{30 + i * 6}" y="{20 + i * 8}" width="80" height="50" rx="4" class="f-panel s-line" stroke-width="1.2"/>' for i in range(3)) + '<path d="M52 56 H118 M52 64 H104" class="s-mute" stroke-width="1.5"/>')


def story():
    """8-step scroll story: one row of 8 weights, RTN vs GPTQ, then many rows, then the headline."""
    w = [0.30, 0.30, -0.10, 0.62, 0.58, -0.35, 0.12, -0.44]
    rtn = [round(v * 2) / 2 for v in w]
    # a GPTQ-style sequence of (updated value, quantized) for the drawing; error-compensated values
    upd = [0.30, 0.114, -0.04, 0.70, 0.36, -0.28, 0.20, -0.52]
    gq = [0.5, 0.0, 0.0, 0.5, 0.5, -0.5, 0.0, -0.5]
    out = []
    out.append('<style>#story-fig .sf-cap{fill:var(--ink);font:700 17px var(--serif)}'
               '#story-fig .sf-lab{fill:var(--mute);font:14px system-ui,sans-serif}'
               '#story-fig .sf-big{fill:var(--ink);font:700 30px var(--serif)}'
               '#story-fig .sf-mid{fill:var(--ink);font:600 15px system-ui,sans-serif}</style>')
    out.append('<svg id="story-fig" viewBox="0 0 480 430" xmlns="http://www.w3.org/2000/svg" role="img" '
               'aria-label="One row of eight weights rounded alone versus rounded with GPTQ error feedback">')
    caps = [(1, 2, "One row of a layer: 8 weights"), (2, 4, "Round-to-nearest: each weight alone"),
            (4, 7, "GPTQ: round one, fix the rest"), (7, 8, "Same order, every row")]
    for a, b, t in caps:
        out.append(f'<text x="20" y="28" class="sf-cap" data-in="{a}" data-out="{b}">{t}</text>')
    base = 200
    # grid lines at 0.5 steps
    for k in (-1, 0, 1):
        y = base - k * 0.5 * 220
        out.append(f'<line x1="30" y1="{y}" x2="450" y2="{y}" class="s-line" stroke-width="{1.5 if k == 0 else 1}" stroke-dasharray="{"" if k == 0 else "4 4"}" data-out="7"/>')
        out.append(f'<text x="452" y="{y + 4}" class="sf-lab" data-out="7">{k * 0.5:+.1f}</text>')
    X0, DX = 50, 50
    for i, v in enumerate(w):
        x = X0 + i * DX
        h = v * 220
        out.append(f'<rect x="{x}" y="{base - max(h, 0):.1f}" width="30" height="{abs(h):.1f}" rx="3" class="f-mute" opacity=".55" data-out="7"/>')
        r = rtn[i] * 220
        out.append(f'<rect x="{x + 4}" y="{base - max(r, 0) - 1:.1f}" width="22" height="{abs(r) + 2:.1f}" rx="2" class="f-bad" opacity=".8" data-in="2" data-out="4"/>')
        # gptq: updated target outline appears column by column at step 5, quantized fills at 5/6
        u = upd[i] * 220
        step = 4 if i == 0 else (5 if i < 4 else 6)
        out.append(f'<rect x="{x}" y="{base - max(u, 0):.1f}" width="30" height="{abs(u):.1f}" rx="3" class="f-none s-acc2" stroke-width="2" stroke-dasharray="3 2" data-in="{step}" data-out="7"/>')
        g = gq[i] * 220
        out.append(f'<rect x="{x + 4}" y="{base - max(g, 0) - 1:.1f}" width="22" height="{abs(g) + 2:.1f}" rx="2" class="f-acc" data-in="{step}" data-out="7"/>')
    out.append('<path d="M84 140 C 110 110, 130 130, 150 180" class="f-none s-acc2" stroke-width="2.5" data-in="4" data-out="5"/>'
               '<path d="M144 172 L151 182 L156 170" class="f-none s-acc2" stroke-width="2.5" data-in="4" data-out="5"/>')
    out.append('<text x="20" y="330" class="sf-mid" data-in="1" data-out="2">grey = full-precision value, grid = what 4 bits can store</text>')
    out.append('<text x="20" y="330" class="sf-mid" data-in="2" data-out="3">red = nearest grid point. Each error is small.</text>')
    out.append('<text x="20" y="330" class="sf-mid" data-in="3" data-out="4">But inputs 1 and 2 carry the same signal: both rounded up.</text>')
    out.append('<text x="20" y="352" class="sf-lab" data-in="3" data-out="4">output error 0.19 (in units of the input variance)</text>')
    out.append('<text x="20" y="330" class="sf-mid" data-in="4" data-out="5">w₁ rounds up by 0.2, so w₂ is pushed down to 0.11</text>')
    out.append('<text x="20" y="330" class="sf-mid" data-in="5" data-out="6">each weight rounds its updated value, then passes its error on</text>')
    out.append('<text x="20" y="330" class="sf-mid" data-in="6" data-out="7">output error on the first 3: 0.02, 9.5× lower than RTN</text>')
    # many rows: step 7
    for r in range(6):
        y = 70 + r * 36
        for c in range(8):
            cls = "f-acc" if c < 5 else "f-mute"
            out.append(f'<rect x="{50 + c * 46}" y="{y}" width="36" height="26" rx="4" class="{cls}" opacity="{1 if c < 5 else .45}" data-in="7" data-out="8"/>')
    out.append('<rect x="276" y="62" width="44" height="222" rx="6" class="f-none s-acc2" stroke-width="3" data-in="7" data-out="8"/>')
    out.append('<text x="20" y="330" class="sf-mid" data-in="7" data-out="8">one inverse-Hessian factor serves all 4096 rows</text>')
    out.append('<text x="20" y="352" class="sf-lab" data-in="7" data-out="8">column 6 of every row is quantized at once, as a vector op</text>')
    # final
    out.append('<rect x="0" y="0" width="480" height="430" class="f-bg" opacity=".97" data-in="8"/>')
    for i, (v, l) in enumerate([("4.2 h", "to quantize OPT-175B on one A100"), ("+0.03", "WikiText2 perplexity at 4 bits (175B)"),
                                ("3.24×", "faster decode, 5 GPUs → 1"), ("7300 → 8.68", "3-bit perplexity: RTN vs GPTQ")]):
        y = 80 + i * 88
        out.append(f'<text x="40" y="{y}" class="sf-big" data-in="8">{v}</text><text x="40" y="{y + 26}" class="sf-lab" data-in="8">{l}</text>')
    out.append('</svg>')
    steps = [
        '<p class="dropcap">A linear layer is a matrix. Take one row: 8 weights, each a 16-bit number. To store it in 4 bits, every weight has to land on one of 16 grid levels. Here the grid step is 0.5 so you can see it.</p>',
        '<p><b>The obvious way.</b> Round each weight to its nearest level. Every individual error is at most half a step, so this looks safe. It is called round-to-nearest, or RTN.</p>',
        '<p><b>Why it fails.</b> Errors do not stay individual. Inputs 1 and 2 are 90% correlated, so the layer sees w₁ + w₂ ≈ 0.6. RTN stores 1.0. On real models this compounds: OPT-175B at 3 bits goes from perplexity 8.3 to about <b>7,300</b>.</p>',
        '<p><b>The GPTQ move.</b> Quantize column 1, measure its error, then shift the not-yet-quantized weights to cancel it. How much each one moves comes from the inverse Hessian of the layer, built from 128 sample inputs.</p>',
        '<p><b>Error feedback.</b> w₂ is now 0.11, so it rounds to 0. Together, 0.5 + 0 is much closer to 0.6 than 1.0 was. Each column passes its leftover error to the columns on its right.</p>',
        '<p><b>The result.</b> Same grid, same bits, different choices. On this toy the output error drops from 0.19 to 0.02, which is the exact best possible answer. Brute force over all 125 combinations finds the same one.</p>',
        '<p><b>The scale trick.</b> The older method (OBQ) picked a greedy order per row, so every row needed its own inverse-Hessian updates. GPTQ uses one left-to-right order for all rows, so one Cholesky factor serves the whole matrix, and work drops by a factor of the row count.</p>',
        '<p><b>What that buys.</b> A 175-billion-parameter model is quantized in hours with almost no loss, and decode gets faster because each token reads 4× fewer bytes.</p>',
    ]
    html = (out[0] + '\n<div class="scrolly">\n<div class="scrolly-fig">' + "\n".join(out[1:]) + '</div>\n<div class="scrolly-steps">\n'
            + "\n".join(f'<div class="step">{s}</div>' for s in steps) + '\n</div>\n</div>\n')
    (D / "sections" / "story.html").write_text(html)


def own_figs():
    # decode is memory-bound: bytes per token for a 70B model at different bit widths
    bars = [("FP16", 140, "f-mute"), ("INT8", 70, "f-acc2"), ("INT4 g128", 37.2, "f-acc"), ("3-bit", 26.3, "f-ok")]
    s = ['<svg viewBox="0 0 720 300" xmlns="http://www.w3.org/2000/svg">',
         '<text x="20" y="28" class="t-ink" font-size="16" font-weight="700">Bytes read per decoded token, 70B-parameter model</text>']
    for i, (l, v, c) in enumerate(bars):
        y = 60 + i * 52
        s.append(f'<text x="20" y="{y + 24}" class="t-mute" font-size="14">{l}</text>')
        s.append(f'<rect x="120" y="{y}" width="{v * 3.8:.0f}" height="34" rx="5" class="{c}"/>')
        s.append(f'<text x="{128 + v * 3.8:.0f}" y="{y + 23}" class="t-ink" font-size="14">{v:g} GB</text>')
    s.append('<text x="20" y="284" class="t-mute" font-size="13">At ~2 TB/s of HBM, that is the floor on per-token latency at batch 1: ~70 ms FP16 vs ~19 ms INT4.</text></svg>')
    (IMG / "fig" / "own-bytes-per-token.svg").write_text("\n".join(s) + "\n")

    # the per-column loop, drawn as a pipeline
    s = ['<svg viewBox="0 0 820 230" xmlns="http://www.w3.org/2000/svg">']
    boxes = [("H = 2XXᵀ + λI", "from 128 × 2048 tokens"), ("U = chol(H⁻¹)ᵀ", "computed once"),
             ("q = quant(w_j)", "per column j"), ("e = (w_j − q)/U_jj", "scaled error"),
             ("w_{>j} −= e·U_j,>j", "fold into the rest")]
    for i, (a, b) in enumerate(boxes):
        x = 14 + i * 162
        cls = "s-acc" if i >= 2 else "s-line"
        s.append(f'<rect x="{x}" y="60" width="146" height="78" rx="8" class="f-panel {cls}" stroke-width="2"/>')
        s.append(f'<text x="{x + 73}" y="96" class="t-ink" font-size="14" text-anchor="middle">{a}</text>')
        s.append(f'<text x="{x + 73}" y="120" class="t-mute" font-size="12" text-anchor="middle">{b}</text>')
        if i < 4:
            s.append(f'<path d="M{x + 148} 99 H{x + 160}" class="s-mute" stroke-width="2"/>')
    s.append('<path d="M738 140 V180 H400 V140" class="f-none s-acc2" stroke-width="2" stroke-dasharray="5 4"/>')
    s.append('<text x="570" y="200" class="t-mute" font-size="12" text-anchor="middle">next column (block of 128, then one lazy update to the rest)</text>')
    s.append('<text x="14" y="34" class="t-ink" font-size="16" font-weight="700">GPTQ inner loop (Algorithm 1)</text></svg>')
    (IMG / "fig" / "own-gptq-loop.svg").write_text("\n".join(s) + "\n")


hero()
cards()
story()
own_figs()
print("ok")
