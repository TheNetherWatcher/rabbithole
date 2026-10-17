# Generates img/*.svg, the story scrolly, and dive.json for this dive: python3 gen.py
import json, os
HERE = os.path.dirname(os.path.abspath(__file__))
def w(path, s):
    p = os.path.join(HERE, path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w').write(s)

# ---------- hero ----------
def hero():
    o = ['<svg viewBox="0 0 1200 320" preserveAspectRatio="xMidYMid slice" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">']
    o.append('<defs><pattern id="hd" width="28" height="28" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1.3" class="f-line"/></pattern></defs>')
    o.append('<g class="layer" data-depth="0.05"><rect width="1200" height="320" fill="url(#hd)" opacity=".7"/></g>')
    # CPU lanes with reader bars
    o.append('<g class="layer" data-depth="0.12">')
    lanes = [(100, [(80, 260), (420, 120), (700, 210)]), (150, [(120, 120), (330, 300), (760, 150)]),
             (200, [(60, 90), (230, 420), (720, 260)]), (250, [(180, 150), (400, 100), (610, 190), (860, 110)])]
    for y, bars in lanes:
        o.append(f'<line x1="60" y1="{y+14}" x2="1140" y2="{y+14}" class="s-line" stroke-width="1"/>')
        for x, ww in bars:
            o.append(f'<rect x="{x}" y="{y}" width="{ww}" height="26" rx="6" class="f-code s-line" stroke-width="1.5"/>')
    o.append('</g>')
    # unlink + GP end lines, wave of quiescent states
    o.append('<g class="layer" data-depth="0.22">')
    o.append('<line x1="560" y1="70" x2="560" y2="290" class="s-acc" stroke-width="3" stroke-dasharray="8 6"/>')
    o.append('<line x1="940" y1="70" x2="940" y2="290" class="s-ok" stroke-width="3"/>')
    o.append('<rect x="560" y="70" width="380" height="220" class="f-acc" opacity=".08"/>')
    for x, y in ((600, 113), (645, 163), (850, 213), (930, 263)):
        o.append(f'<circle cx="{x}" cy="{y}" r="9" class="f-ok"/>')
    o.append('</g>')
    o.append('<g class="layer" data-depth="0.3">')
    o.append('<rect x="560" y="188" width="380" height="26" rx="6" class="f-warn" opacity=".5"/>')
    o.append('<circle cx="940" cy="201" r="12" class="f-ok pulse"/>')
    o.append('<path d="M560 70 L560 290" class="s-acc flow" stroke-width="2" fill="none"/>')
    o.append('</g></svg>')
    return ''.join(o)

# ---------- card visuals (160x100) ----------
def lanes_glyph(extra=''):
    s = '<svg viewBox="0 0 160 100" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
    for i, (x, ww) in enumerate(((10, 70), (30, 50), (20, 100), (70, 40))):
        y = 14 + i * 20
        s += f'<rect x="{x}" y="{y}" width="{ww}" height="10" rx="3" class="f-code s-line"/>'
    s += '<line x1="60" y1="8" x2="60" y2="92" class="s-acc" stroke-dasharray="4 3" stroke-width="2"/>'
    return s + extra + '</svg>'

def svg(body): return '<svg viewBox="0 0 160 100" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">' + body + '</svg>'

visuals = {}
visuals['plain'] = svg('<rect x="14" y="30" width="50" height="40" rx="5" class="f-panel s-line"/><rect x="96" y="30" width="50" height="40" rx="5" class="f-hl s-acc"/><path d="M64 50 H96" class="s-acc flow" stroke-width="2" fill="none"/><circle cx="39" cy="50" r="7" class="f-mute"/><circle cx="121" cy="50" r="7" class="f-acc"/>')
visuals['ctx'] = svg(''.join(f'<rect x="{14+i*24}" y="{22+(i%2)*10}" width="18" height="{40-(i%2)*10}" rx="3" class="f-code s-line"/>' for i in range(6)))
visuals['world'] = svg('<rect x="12" y="18" width="136" height="64" rx="6" class="f-panel s-line"/><path d="M24 40 H70 M24 54 H110 M24 68 H60" class="s-mute" stroke-width="3" stroke-linecap="round"/><circle cx="128" cy="40" r="6" class="f-ok"/>')
visuals['onel'] = svg('<rect x="14" y="22" width="132" height="18" rx="4" class="f-hl s-warn"/><rect x="14" y="48" width="38" height="12" rx="3" class="f-code s-line"/><rect x="60" y="48" width="38" height="12" rx="3" class="f-code s-line"/><rect x="106" y="48" width="40" height="12" rx="3" class="f-code s-line"/><rect x="14" y="68" width="38" height="12" rx="3" class="f-code s-line"/>')
visuals['problem'] = svg('<rect x="14" y="14" width="70" height="14" rx="3" class="f-ok"/><rect x="14" y="40" width="130" height="14" rx="3" class="f-warn"/><rect x="14" y="66" width="20" height="14" rx="3" class="f-bad"/><text x="90" y="25" class="t-mute" font-size="10">read</text><text x="14" y="94" class="t-mute" font-size="10">free early = crash</text>')
visuals['model'] = svg('<circle cx="40" cy="50" r="18" class="f-code s-line"/><circle cx="80" cy="50" r="18" class="f-hl s-acc"/><circle cx="120" cy="50" r="18" class="f-panel s-line"/><path d="M58 50 H62 M98 50 H102" class="s-mute" stroke-width="2"/>')
visuals['mech'] = lanes_glyph('<circle cx="52" cy="19" r="4" class="f-ok"/><circle cx="102" cy="59" r="4" class="f-ok"/><line x1="120" y1="8" x2="120" y2="92" class="s-ok" stroke-width="2"/>')
visuals['math'] = svg('<rect x="14" y="14" width="40" height="72" rx="4" class="f-code s-line"/><rect x="60" y="14" width="40" height="72" rx="4" class="f-code s-line"/><rect x="106" y="14" width="40" height="72" rx="4" class="f-code s-line"/><rect x="18" y="62" width="32" height="20" rx="2" class="f-acc"/><rect x="64" y="62" width="32" height="20" rx="2" class="f-acc"/><rect x="110" y="30" width="32" height="52" rx="2" class="f-acc2"/>')
visuals['why'] = svg('<path d="M20 70 L60 70 L60 30 L100 30 L140 30" class="s-ok" stroke-width="3" fill="none"/><circle cx="60" cy="50" r="5" class="f-ok"/>')
visuals['knobs'] = svg(''.join(f'<line x1="{20+i*46}" y1="22" x2="{20+i*46}" y2="78" class="s-line" stroke-width="3"/><circle cx="{20+i*46}" cy="{34+i*16}" r="7" class="f-acc"/>' for i in range(3)))
visuals['breaks'] = svg('<path d="M10 70 L40 70 L40 24 L50 24 L50 70 L84 70 L84 24 L94 24 L94 70 L150 70" class="s-bad" stroke-width="2.5" fill="none"/><text x="14" y="90" class="t-mute" font-size="10">stall</text>')
visuals['wild'] = svg('<rect x="12" y="20" width="40" height="26" rx="4" class="f-acc"/><rect x="60" y="20" width="40" height="26" rx="4" class="f-acc2"/><rect x="108" y="20" width="40" height="26" rx="4" class="f-ok"/><rect x="12" y="54" width="136" height="26" rx="4" class="f-code s-line"/>')
visuals['frontier'] = svg('<path d="M14 80 H146" class="s-mute" stroke-width="2"/>' + ''.join(f'<circle cx="{26+i*30}" cy="80" r="5" class="f-acc"/><line x1="{26+i*30}" y1="80" x2="{26+i*30}" y2="{60-i*8}" class="s-acc" stroke-width="2"/>' for i in range(5)))
visuals['open'] = svg('<path d="M60 60 C60 30 100 30 100 52 C100 66 80 64 80 74" class="s-mute" stroke-width="4" fill="none" stroke-linecap="round"/><circle cx="80" cy="88" r="4" class="f-warn"/>')
visuals['lineage'] = svg('<path d="M14 70 L146 30" class="s-line" stroke-width="2"/>' + ''.join(f'<circle cx="{20+i*30}" cy="{68-i*8}" r="6" class="f-acc"/>' for i in range(5)))
visuals['hands'] = svg('<rect x="12" y="14" width="136" height="72" rx="5" class="f-code s-line"/><path d="M22 30 H62 M22 44 H90 M22 58 H50" class="s-ok" stroke-width="3" stroke-linecap="round"/><rect x="100" y="56" width="8" height="12" class="f-acc blink"/>')
visuals['quiz'] = svg('<circle cx="80" cy="50" r="32" class="f-none s-line" stroke-width="6"/><path d="M80 18 A32 32 0 0 1 112 50" class="f-none s-ok" stroke-width="6" fill="none"/><text x="73" y="58" class="t-ink" font-size="24">?</text>')
visuals['next'] = svg('<rect x="14" y="30" width="38" height="40" rx="5" class="f-panel s-line"/><rect x="62" y="30" width="38" height="40" rx="5" class="f-panel s-line"/><rect x="110" y="30" width="38" height="40" rx="5" class="f-panel s-line"/><path d="M52 50 H62 M100 50 H110" class="s-acc" stroke-width="2"/>')
visuals['sources'] = svg('<rect x="30" y="14" width="100" height="14" rx="3" class="f-code s-line"/><rect x="30" y="38" width="100" height="14" rx="3" class="f-code s-line"/><rect x="30" y="62" width="100" height="14" rx="3" class="f-code s-line"/>')
for k, v in visuals.items(): w(f'img/{k}.svg', v)
w('img/hero.svg', hero())

# ---------- own figures ----------
def fig_timeline():
    o = ['<svg viewBox="0 0 760 330" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Four CPUs with read-side sections, the unlink point and the grace period that ends when the last pre-existing reader finishes">']
    o.append('<style>.t{font:13px system-ui,sans-serif}.tb{font:700 13px system-ui,sans-serif}</style>')
    ys = [60, 120, 180, 240]
    for i, y in enumerate(ys):
        o.append(f'<text x="14" y="{y+18}" class="t t-mute">CPU {i}</text><line x1="70" y1="{y+13}" x2="740" y2="{y+13}" class="s-line"/>')
    bars = [(2, 100, 230, 'f-acc', 'old reader'), (1, 80, 110, 'f-code', None), (3, 130, 400, 'f-acc', 'old reader (slow)'), (4, 280, 90, 'f-ok', 'new reader')]
    o.append('<rect x="260" y="40" width="420" height="230" class="f-acc" opacity=".08"/>')
    # bars: (cpu idx, x, w)
    for ci, x, ww, cls, lab in [(0, 140, 200, 'f-acc', 'pre-existing reader'), (1, 120, 100, 'f-code', 'ended before unlink'), (2, 160, 430, 'f-acc', 'pre-existing reader (slow)'), (3, 300, 80, 'f-ok', 'reader after unlink')]:
        y = ys[ci]
        o.append(f'<rect x="{x}" y="{y}" width="{ww}" height="26" rx="6" class="{cls} s-line" opacity="{0.55 if cls=="f-acc" else 1}"/><text x="{x+8}" y="{y+18}" class="t t-ink">{lab}</text>')
    o.append('<line x1="260" y1="40" x2="260" y2="278" class="s-acc" stroke-width="3" stroke-dasharray="8 5"/><text x="266" y="32" class="tb t-ink">unlink: new readers can no longer see the old node</text>')
    o.append('<line x1="680" y1="40" x2="680" y2="278" class="s-ok" stroke-width="3"/><text x="520" y="298" class="tb t-ink">grace period ends: free is now safe</text>')
    for x, ci in ((350, 0), (230, 1), (680, 2), (400, 3)):
        o.append(f'<circle cx="{x}" cy="{ys[ci]+13}" r="8" class="f-ok s-ink"/>')
    o.append('<text x="266" y="318" class="t t-mute">green dots = quiescent state (context switch, idle, user mode)</text>')
    o.append('</svg>')
    return ''.join(o)

def fig_tree():
    o = ['<svg viewBox="0 0 760 330" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Tree RCU combining tree: root, two leaf rcu_node structures, eight CPUs and the qsmask bits">']
    o.append('<style>.t{font:13px system-ui,sans-serif}.tb{font:700 13px system-ui,sans-serif}.m{font:12px ui-monospace,monospace}</style>')
    o.append('<rect x="290" y="20" width="180" height="56" rx="8" class="f-hl s-acc" stroke-width="2"/><text x="380" y="42" text-anchor="middle" class="tb t-ink">root rcu_node</text><text x="380" y="62" text-anchor="middle" class="m t-mute">qsmask = 0b11 → 0b01 → 0b00</text>')
    for k, x in enumerate((110, 450)):
        o.append(f'<rect x="{x}" y="130" width="200" height="56" rx="8" class="f-panel s-line" stroke-width="2"/><text x="{x+100}" y="152" text-anchor="middle" class="tb t-ink">leaf rcu_node {k}</text><text x="{x+100}" y="172" text-anchor="middle" class="m t-mute">qsmask: 4 bits, one per CPU</text>')
        o.append(f'<path d="M{x+100} 130 L380 76" class="s-mute flow" stroke-width="2" fill="none"/>')
        for c in range(4):
            cx = x + 20 + c * 50
            o.append(f'<rect x="{cx-18}" y="250" width="40" height="36" rx="6" class="{"f-ok" if (k*4+c)%3 else "f-code"} s-line"/><text x="{cx+2}" y="273" text-anchor="middle" class="m t-ink">cpu{k*4+c}</text><path d="M{cx+2} 250 L{x+100} 186" class="s-line" stroke-width="1.5" fill="none"/>')
    o.append('<text x="14" y="312" class="t t-mute">Only the CPU that clears the LAST bit in a leaf touches the root: contention drops from N CPUs to N/16 leaves. Default leaf fanout 16.</text>')
    o.append('</svg>')
    return ''.join(o)

def fig_segcb():
    o = ['<svg viewBox="0 0 760 260" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="rcu_segcblist: four segments of one callback list">']
    o.append('<style>.t{font:13px system-ui,sans-serif}.tb{font:700 13px system-ui,sans-serif}.m{font:12px ui-monospace,monospace}</style>')
    segs = [('DONE', 'gp done, ready to run', 'f-ok', 4), ('WAIT', 'waiting for current GP', 'f-acc', 3), ('NEXT_READY', 'waits for next GP', 'f-acc2', 3), ('NEXT', 'just enqueued by call_rcu()', 'f-code', 2)]
    x = 20
    for name, d, cls, n in segs:
        ww = 40 + n * 38
        o.append(f'<rect x="{x}" y="80" width="{ww}" height="54" rx="8" class="{cls} s-line" opacity=".85"/>')
        for i in range(n):
            o.append(f'<rect x="{x+10+i*38}" y="96" width="28" height="22" rx="4" class="f-bg s-ink"/>')
        o.append(f'<text x="{x+6}" y="70" class="tb t-ink">{name}</text><text x="{x+6}" y="158" class="t t-mute">{d}</text>')
        x += ww + 14
    o.append('<text x="20" y="30" class="tb t-ink">One singly linked list per CPU, cut into 4 segments by tail pointers</text>')
    o.append('<text x="20" y="200" class="m t-mute">each segment carries its own gp_seq[], so CPUs can disagree on which GP is "current"</text>')
    o.append('<text x="20" y="226" class="t t-mute">call_rcu() appends at NEXT. rcu_do_batch() pops from DONE, at most blimit callbacks (or 3 ms) at a time.</text>')
    o.append('</svg>')
    return ''.join(o)

def fig_gpk():
    o = ['<svg viewBox="0 0 760 250" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Grace-period kthread loop: wait for start, init, force quiescent states, cleanup">']
    o.append('<style>.t{font:13px system-ui,sans-serif}.tb{font:700 13px system-ui,sans-serif}.m{font:12px ui-monospace,monospace}</style>')
    st = [('WAIT_GPS', 'sleep until a\ncall_rcu / sync\nasks for a GP'), ('INIT', 'rcu_gp_init:\nbump gp_seq,\nset qsmask bits'), ('WAIT_FQS / DOING_FQS', 'sleep a few jiffies,\nthen scan CPUs\nfor holdouts'), ('CLEANUP', 'rcu_gp_cleanup:\nadvance callbacks,\nwake CPUs')]
    x = 14
    for i, (n, d) in enumerate(st):
        o.append(f'<rect x="{x}" y="70" width="165" height="96" rx="9" class="{"f-hl" if i==2 else "f-panel"} s-line" stroke-width="2"/><text x="{x+82}" y="92" text-anchor="middle" class="tb t-ink">{n}</text>')
        for j, l in enumerate(d.split('\n')):
            o.append(f'<text x="{x+82}" y="{116+j*16}" text-anchor="middle" class="t t-mute">{l}</text>')
        if i < 3: o.append(f'<path d="M{x+165} 118 H{x+186}" class="s-acc" stroke-width="3" fill="none"/>')
        x += 186
    o.append('<path d="M380 70 C380 30 480 30 480 70" class="s-mute flow" stroke-width="2" fill="none"/><text x="430" y="26" text-anchor="middle" class="t t-mute">loop until root qsmask == 0</text>')
    o.append('<path d="M690 166 C690 220 100 220 100 166" class="s-mute" stroke-width="2" fill="none"/><text x="395" y="238" text-anchor="middle" class="t t-mute">for (;;)  one grace period at a time, forever (rcu_gp_kthread)</text>')
    o.append('</svg>')
    return ''.join(o)

w('img/fig/own-gp-timeline.svg', fig_timeline())
w('img/fig/own-tree.svg', fig_tree())
w('img/fig/own-segcblist.svg', fig_segcb())
w('img/fig/own-gp-kthread.svg', fig_gpk())

# ---------- story ----------
def rng(a=None, b=None, hl=None):
    s = ''
    if a: s += f' data-in="{a}"'
    if b: s += f' data-out="{b}"'
    if hl: s += f' data-hl="{hl}"'
    return s
S = []
def T(x, y, t, cls, a=None, b=None, anchor=None):
    an = f' text-anchor="{anchor}"' if anchor else ''
    S.append(f'<text x="{x}" y="{y}" class="{cls}"{an}{rng(a,b)}>{t}</text>')
S.append('<svg id="story-fig" viewBox="0 0 480 430" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Four CPUs, readers, an unlink line and a grace period that ends when the last old reader finishes">')
T(20, 26, 'Four CPUs, each running readers', 'sf-cap', 1, 2)
T(20, 26, 'Updater unlinks the old node', 'sf-cap', 2, 3)
T(20, 26, 'Who might still hold it? Old readers', 'sf-cap', 3, 4)
T(20, 26, 'Each CPU reports a quiescent state', 'sf-cap', 4, 5)
T(20, 26, 'Last report ends the grace period', 'sf-cap', 5, 6)
T(20, 26, 'Block, or queue a callback', 'sf-cap', 6, 7)
T(20, 26, 'One CPU never reports: stall', 'sf-cap', 7, 8)
Y = [60, 120, 180, 240]
for i, y in enumerate(Y):
    T(20, y + 18, f'CPU{i}', 'sf-id')
    S.append(f'<line x1="62" y1="{y+13}" x2="470" y2="{y+13}" class="s-line" stroke-width="1"/>')
def bar(ci, x, ww, cls, a=None, b=None, hl=None):
    S.append(f'<rect x="{x}" y="{Y[ci]}" width="{ww}" height="26" rx="6" class="{cls} s-line" stroke-width="1.5"{rng(a,b,hl)}/>')
bar(0, 80, 120, 'f-code', 1, None, '3 4 5')
bar(1, 70, 70, 'f-code', 1)
bar(2, 90, 150, 'f-code', 1, 7, '3 4 5')
bar(2, 90, 380, 'f-bad', 7)
bar(3, 190, 50, 'f-ok', 3)
T(160, 237, 'new, can’t see it', 'sf-lab', 3, 4, 'middle') if False else None
# unlink line
S.append(f'<line x1="150" y1="44" x2="150" y2="282" class="s-acc" stroke-width="3" stroke-dasharray="7 5"{rng(2)}/>')
T(156, 300, 'unlink', 'sf-big sf-a', 2, 4)
T(20, 330, 'Old readers (started before unlink)', 'sf-lab', 3, 4)
T(20, 352, 'may still hold the old node. New ones can’t.', 'sf-lab', 3, 4)
# gp band
S.append(f'<rect x="150" y="44" width="170" height="238" class="f-acc" opacity=".09"{rng(5,7)}/>')
S.append(f'<line x1="320" y1="44" x2="320" y2="282" class="s-ok" stroke-width="3"{rng(5,7)}/>')
T(326, 300, 'GP ends', 'sf-big', 5, 7)
# quiescent dots
for ci, x, a in ((1, 150, 4), (0, 215, 4), (3, 262, 4), (2, 320, 5)):
    S.append(f'<circle cx="{x}" cy="{Y[ci]+13}" r="8" class="f-ok s-ink"{rng(a,7)}/>')
T(20, 330, 'Quiescent state: a context switch, idle', 'sf-lab', 4, 5)
T(20, 352, 'or user mode proves “no old reader here”.', 'sf-lab', 4, 5)
T(20, 330, 'Last dot lights up: nobody can hold it.', 'sf-lab', 5, 6)
T(20, 352, 'Now freeing the old node is safe.', 'sf-lab', 5, 6)
# synchronize vs call_rcu
S.append(f'<rect x="150" y="330" width="170" height="16" rx="5" class="f-acc"{rng(6,7)}/>')
T(156, 343, 'synchronize_rcu(): sleeps', 'sf-badge', 6, 7)
S.append(f'<rect x="150" y="354" width="14" height="16" rx="4" class="f-acc2"{rng(6,7)}/>')
T(170, 367, 'call_rcu(): returns now, callback runs later', 'sf-lab', 6, 7)
T(20, 400, 'Same wait, two ways to spend it.', 'sf-lab', 6, 7)
# stall
T(20, 330, 'CPU2 loops in the kernel and never', 'sf-lab', 7, 8)
T(20, 352, 'switches: the GP can’t end, memory piles up.', 'sf-lab', 7, 8)
T(20, 400, 'RCU CPU stall warning fires.', 'sf-big sf-bad', 7, 8)
# final overlay
S.append(f'<rect x="0" y="0" width="480" height="430" class="f-bg" opacity=".97"{rng(8)}/>')
for (xx, yy, n, l) in ((30, 110, '0', 'read-side atomics or barriers'), (250, 110, '16', 'CPUs per leaf rcu_node (default)'), (30, 250, '10', 'callbacks per batch to start (blimit)'), (250, 250, '3 ms', 'cap on one callback batch')):
    T(xx, yy, n, 'sf-num', 8)
    T(xx, yy + 24, l, 'sf-lab', 8)
S.append('</svg>')
story_svg = ''.join(S).replace("T(160", "T(160")
steps = [
    '<p class="dropcap">A kernel keeps a list that many CPUs read all day: routing entries, file lookups, module lists. Each CPU walks it inside a short <b>read-side section</b>. Readers take no lock and write nothing. That is the whole point.</p>',
    '<p><b>An updater arrives.</b> It builds a new version, then flips one pointer so the list no longer reaches the old node. From this instant, any reader that starts will only ever see the new one.</p>',
    '<p><b>But the old node can’t be freed yet.</b> Readers that began <em>before</em> the flip may still be looking at it, mid-walk. A reader that began after the flip (green) can never reach it, so the updater doesn’t care about that one.</p>',
    '<p><b>How do you know old readers are done without asking them?</b> In classic RCU a reader can’t sleep. So if a CPU does a context switch, goes idle or returns to user space, it is provably not inside an old read section. That moment is a <b>quiescent state</b>.</p>',
    '<p><b>The grace period ends</b> when every CPU has passed through one after the unlink. The slow CPU2 decides when. Now nobody can hold the old node, and it can be freed.</p>',
    '<p><b>The updater has two choices.</b> <code>synchronize_rcu()</code> sleeps through the grace period, typically milliseconds. <code>call_rcu()</code> queues a callback and returns at once; the callback runs after the grace period ends.</p>',
    '<p><b>What if a CPU never reports?</b> A CPU stuck in a long loop in the kernel never passes through a quiescent state. The grace period can’t finish, every deferred free waits behind it and memory grows. The kernel prints an RCU stall warning.</p>',
    '<p><b>The trade.</b> Readers pay essentially nothing: no atomics, no barriers in the classic case. Updaters pay milliseconds of latency and a delayed free. Callbacks are drained in small batches so one CPU doesn’t freeze under a flood.</p>',
]
st = '''<style>
#story-fig .sf-cap{fill:var(--ink);font:700 17px var(--serif)}
#story-fig .sf-id{fill:var(--mute);font:600 11px var(--mono)}
#story-fig .sf-lab{fill:var(--ink);font:14px system-ui,sans-serif}
#story-fig .sf-big{fill:var(--ink);font:700 15px system-ui,sans-serif}
#story-fig .sf-a{fill:var(--accent)}#story-fig .sf-bad{fill:var(--bad)}
#story-fig .sf-badge{fill:var(--bg);font:700 11px var(--mono)}
#story-fig .sf-num{fill:var(--ink);font:700 34px var(--serif)}
</style>
<div class="scrolly">
<div class="scrolly-fig">''' + story_svg + '''</div>
<div class="scrolly-steps">
''' + '\n'.join(f'<div class="step">{s}</div>' for s in steps) + '''
</div>
</div>
'''
w('sections/story.html', st)

# ---------- dive.json ----------
cards = [
 dict(id='plain', group='Plain English', tone='plain', kicker='In everyday words', title='Tear down the old sign only after every shopper has left the aisle', visual='img/plain.svg', file='sections/00-plain.html',
      brief='<p>A shop swaps a price sign. Shoppers already reading the old one finish in peace; new shoppers see the new sign. The old sign is thrown out only once everyone who was looking has walked away.</p><p>RCU does that for computer memory, and readers never wait.</p>'),
 dict(id='ctx', group='Context', kicker='§1 · Prerequisites', title='Six things to know first', visual='img/ctx.svg', file='sections/01-context.html',
      brief='<ul><li><b>Read-mostly data</b> shared across many CPUs.</li><li><b>Locks and cache lines</b>: even a read lock bounces a line.</li><li><b>Context switch, idle, user mode</b> as scheduler events.</li></ul>'),
 dict(id='world', kicker='§1b · Real-world context', title='Used all over Linux, touched through six calls', visual='img/world.svg', file='sections/01b-real-world.html',
      brief='<p>Linux uses RCU in networking, VFS dentry lookups, the process list and module code. You touch <code>rcu_read_lock</code>, <code>rcu_dereference</code>, <code>rcu_assign_pointer</code>, <code>synchronize_rcu</code>, <code>call_rcu</code>, <code>kfree_rcu</code>.</p>'),
 dict(id='onel', group='Technical deep dive', kicker='§2 · The one-liner', title='“Wait for pre-existing readers” hides five things', visual='img/onel.svg', file='sections/02-one-liner.html',
      brief='<p>Later readers may outlive the wait. Nobody tracks readers: CPUs report instead. “Done” is per CPU, not global. Freeing is a separate step. And updaters still need their own lock.</p>'),
 dict(id='problem', kicker='§3 · The problem', title='A free racing a reader is a use-after-free, and locks cost every reader', visual='img/problem.svg', file='sections/03-problem.html',
      brief='<p>Readers dominate, so making each one lock hurts. Without a lock, the updater cannot tell when it may free. RCU moves all cost to the updater: <b>readers do no atomics</b>.</p>'),
 dict(id='model', kicker='§4 · Mental model', title='A grace period is a bus that waits for every old passenger', visual='img/model.svg', file='sections/04-mental-model.html',
      brief='<p>Readers are passengers boarded before the stop. The bus can’t leave the depot-cleanup until all have got off. Analogy breaks: nobody is ever counted, and later boarders never delay it.</p>'),
 dict(id='mech', kicker='§5 · Mechanism, traced', title='One list update, from unlink to free', visual='img/mech.svg', file='sections/05-mechanism.html',
      brief='<p>Unlink → start a grace period → each CPU hits a quiescent state → the combining tree clears bits up to the root → callbacks move DONE → freed. Interactive step-through inside.</p><p class="mini">Step-through inside.</p>', guess='later'),
 dict(id='math', kicker='§6 · The math', title='No equations, but one invariant and a wrap-safe counter', visual='img/math.svg', file='sections/06-math.html',
      brief='<p>The guarantee is an ordering rule: a reader that began before the grace period cannot end after it. Grace-period numbers are a counter whose low 2 bits hold phase, compared with wrap-safe arithmetic.</p>'),
 dict(id='why', kicker='§7 · Why it works', title='Non-blocking readers make “this CPU switched” prove “no old reader here”', visual='img/why.svg', file='sections/07-why-it-works.html',
      brief='<p>Pull out any piece and it breaks: readers that can sleep, publication without a release store, a free before the wait, or an updater without its own lock.</p>'),
 dict(id='knobs', kicker='§8 · Knobs & alternatives', title='Batch size, FQS timing, expedited, lazy, and other reclaim schemes', visual='img/knobs.svg', file='sections/08-knobs.html',
      brief='<p>Default batch limit <b>10</b> callbacks, 3 ms cap. Expedited grace periods trade CPU for latency. Lazy RCU trades latency for power. Alternatives: reader-writer locks, hazard pointers, epochs, SRCU.</p>', guess='blimit'),
 dict(id='breaks', kicker='§9 · Where it breaks', title='One stuck CPU blocks every free, and callbacks can flood', visual='img/breaks.svg', file='sections/09-where-it-breaks.html',
      brief='<p>A CPU that never reaches a quiescent state stalls the grace period for everyone. Callback floods trigger forced quiescent states. Modules must <code>rcu_barrier()</code> before unload.</p>', guess='stall'),
 dict(id='wild', kicker='§10 · In the wild', title='Tree RCU, preemptible RCU, NOCB, SRCU and Tasks RCU', visual='img/wild.svg', file='sections/10-in-the-wild.html',
      brief='<p>Linux ships several flavours under one idea: a combining tree for scale, preemptible readers for real-time, offloaded callbacks, SRCU for sleepable readers.</p>'),
 dict(id='frontier', group='Research edge', kicker='§11 · Frontier', title='Hazard pointers return to the kernel, and lazy RCU saves power', visual='img/frontier.svg', file='sections/11-frontier.html',
      brief='<p>Lazy RCU batches callbacks for power. A 2026 proposal adds hazard pointers beside RCU. Verified formal proofs and lazy-preempt work show active ground. Some claims here are flagged unverified.</p>'),
 dict(id='open', kicker='§11b · Open problems', title='What stays unsolved', visual='img/open.svg', file='sections/11b-open-problems.html',
      brief='<p>Fast reclamation versus bounded memory when a reader stalls. Callback floods under memory pressure. Making reclamation safe for virtualised CPUs. Proving general-purpose RCU correct on weak memory.</p>'),
 dict(id='lineage', kicker='§12 · Lineage', title='From DYNIX/ptx to Tree RCU', visual='img/lineage.svg', file='sections/12-lineage.html',
      brief='<p>Early read-mostly schemes → Linux RCU (2002) → preemptible RCU → Tree RCU for big machines → lazy and no-CB variants.</p>'),
 dict(id='hands', group='Practice & self-test', kicker='§13 · Hands-on', title='Simulate a grace period in 30 seconds', visual='img/hands.svg', file='sections/13-hands-on.html',
      brief='<p><code>python3 rcu_sim.py</code> shows grace-period length tracking the longest old reader, and a use-after-free appearing the moment you free early.</p>'),
 dict(id='quiz', builtin='quiz', kicker='§14 · Question ladder', title='Test yourself', visual='img/quiz.svg', brief='<p>20 questions from mechanism to open research. Reveal, then mark ✓ or ✗.</p>'),
 dict(id='next', group='Further', kicker='§15 · Go deeper next', title='Three dives that build on this', visual='img/next.svg', file='sections/15-go-deeper.html',
      brief='<p>Hazard pointers · the Linux memory model and <code>smp_mb__after_unlock_lock()</code> · SRCU and Tasks RCU.</p>'),
 dict(id='sources', kicker='Sources', title='Docs, code and papers', visual='img/sources.svg', file='sections/99-sources.html',
      brief='<p>Kernel docs, the kernel source I read at a pinned commit, LWN, plus a list of claims I could not verify.</p>'),
]
qs = []
def Q(t, q, a, sec): qs.append(dict(type=t, q=q, a=a, sec=sec))
Q('Mechanism', 'What exactly does a grace period wait for?', 'Every read-side critical section that was already running when the wait began. Sections that start later do not delay it.', 'onel')
Q('Mechanism', 'How does Tree RCU learn that a CPU is quiescent without asking it?', 'The CPU notices its own quiescent state (context switch, idle, user mode) and sets its bit off in its leaf rcu_node’s qsmask. Only the CPU that clears the last bit in a leaf reports upward. Holdouts are found by the GP kthread’s force-quiescent-state scan.', 'mech')
Q('Mechanism', 'Name the four segments of the per-CPU callback list in order.', 'DONE, WAIT, NEXT_READY, NEXT. call_rcu() appends at NEXT; callbacks in DONE are ready to run.', 'wild')
Q('Mechanism', 'What does rcu_do_batch() cap, and by how much by default?', 'Callbacks per call: blimit defaults to 10, rising with the backlog (pending >> rcu_divisor, divisor 7). When the limit exceeds 100 it also stops after about 3 ms (rcu_resched_ns).', 'knobs')
Q('Why', 'Why can classic RCU readers not block?', 'The proof that a context switch means “no old reader here” depends on readers never being switched out inside a section. If a reader could sleep, a context switch would prove nothing.', 'why')
Q('Why', 'Why does the update use rcu_assign_pointer() and not a plain store?', 'It is a store-release: it orders the initialisation of the new node before the pointer becomes visible. A reader that sees the pointer sees an initialised node.', 'why')
Q('Why', 'Why a combining tree instead of one global bitmask?', 'One mask would be a single contended cache line updated by every CPU each grace period. With leaf fanout 16, only one CPU per leaf ever touches the parent.', 'wild')
Q('Counterfactual', 'What breaks if call_rcu() callbacks ran immediately on enqueue?', 'You are back to freeing while old readers may still hold the node: a use-after-free.', 'problem')
Q('Counterfactual', 'What if the updater skips its own lock because readers are lock-free?', 'Two updaters can both unlink and both free the same node, or lose each other’s update. RCU only coordinates readers with updaters, not updaters with each other.', 'onel')
Q('Counterfactual', 'What if the kernel were non-preemptible and single-CPU?', 'synchronize_rcu() can be vacuous: with one online CPU and no preemption, the caller running is itself proof no reader is active (the rcu_blocking_is_gp() path in the source).', 'mech')
Q('Adversarial', 'How could someone stall every grace period in the system?', 'Keep one CPU in a read section or a non-preemptible loop with no quiescent state. The grace period cannot finish, deferred frees pile up, and an RCU stall warning appears.', 'breaks')
Q('Adversarial', 'How can a flood of call_rcu() hurt, and what does the kernel do?', 'Callbacks pile up behind slow grace periods and hold memory. When the queue exceeds the last-FQS count by qhimark (10,000) the kernel kicks the grace period and raises blimit to 10,000.', 'breaks')
Q('Adversarial', 'A module posts call_rcu() callbacks, then unloads. What goes wrong?', 'The callback code lives in the unloaded module. Stop posting (cancel timers first), then call rcu_barrier() before unloading. synchronize_rcu() does not wait for queued callbacks.', 'breaks')
Q('Connection', 'How is a grace period like a barrier, and how is it not?', 'It is a global ordering point, which is why the docs call it “smp_mb() on steroids”. But no CPU ever blocks at it except the updater.', 'why')
Q('Connection', 'How do hazard pointers differ from RCU for reclamation?', 'A reader publishes the exact pointer it is using. Reclaimers scan those announcements and free everything else. Memory stays bounded when a reader stalls, but each read costs a store and a barrier.', 'frontier')
Q('Connection', 'What does SRCU change?', 'Readers may sleep, so “context switch” no longer proves quiescence. Readers increment per-CPU counters tied to a given srcu_struct, and the grace period waits for those counters to balance.', 'wild')
Q('Open', 'Can one scheme give RCU-speed reads and bounded memory under stalled readers?', 'Contested. Hybrid proposals exist, but the claims I found were not independently verified.', 'open')
Q('Open', 'Can lazy callback batching and real-time latency coexist?', 'Lazy RCU uses roughly 10 s batching on nocb CPUs and call_rcu_hurry() as an escape. Where the right default sits is workload-dependent.', 'frontier')
Q('Open', 'What does it take to verify RCU on weak memory?', 'A proof that the ordering rule holds on relaxed hardware models. A PLDI 2025 paper reports one in Iris separation logic; I only saw its metadata.', 'open')
Q('Open', 'Should kfree_rcu() batching move out of the core and into the allocator?', 'Active design question; a 2026 RFC series exists but I could not confirm its merge status.', 'frontier')
guesses = {
 'cold': dict(q='In a non-preemptible Linux kernel, what does rcu_read_lock() cost a reader?', options=['One atomic increment', 'A full memory barrier', 'A spinlock acquire', 'Nothing: it generates no code'], answer=3,
              reveal='<p><b>Nothing.</b> In non-preemptible kernels it compiles to no code at all, and in preemptible ones it stays minimal. All the cost moves to whoever updates.</p>'),
 'later': dict(q='A reader starts one microsecond after the updater unlinks the old node. Does the grace period wait for it?', options=['Yes, it waits for all readers', 'No, only pre-existing readers', 'Only if on the same CPU', 'It depends on the lock'], answer=1,
               reveal='<p><b>No.</b> The reader started after the unlink, so it can never reach the old node. Grace periods wait only for readers that already existed.</p>'),
 'blimit': dict(q='By default, how many ready callbacks does a CPU invoke per batch when its queue is short?', options=['1', '10', '100', 'All of them'], answer=1,
                reveal='<p><b>10</b> (DEFAULT_RCU_BLIMIT in the source I read). It grows with the backlog and jumps to 10,000 under a flood.</p>'),
 'stall': dict(q='One CPU spins 30 s in a non-preemptible kernel loop. What does that block?', options=['Only that CPU’s tasks', 'Only RCU readers', 'Every grace period system-wide', 'Nothing'], answer=2,
               reveal='<p><b>Every grace period.</b> That CPU owes a quiescent state, so no free queued behind a new grace period can complete anywhere.</p>'),
}
figures = {
 'timeline': dict(original=True, file='img/fig/own-gp-timeline.svg', caption='Four CPUs: only readers that began before the unlink hold up the grace period.', source=None),
 'tree': dict(original=True, file='img/fig/own-tree.svg', caption='Eight CPUs, two leaf nodes and a root: quiescent-state reports combine as they climb.', source=None),
 'segcb': dict(original=True, file='img/fig/own-segcblist.svg', caption='One CPU’s callback list, cut into four segments by grace-period progress.', source=None),
 'gpk': dict(original=True, file='img/fig/own-gp-kthread.svg', caption='The grace-period kthread runs one grace period at a time, forever.', source=None),
}
for f in figures.values():
    if f['source'] is None: f.pop('source')
d = dict(meta=dict(title='RCU grace periods: quiescent states, Tree RCU, and call_rcu vs synchronize_rcu', short='RCU grace periods', subject='Computer science', domain='OS/kernels', topic='Linux RCU grace periods', depth='hard', date='2026-10-17'),
         hero='img/hero.svg', cold_open='sections/cold-open.html',
         story=dict(file='sections/story.html', kicker='The whole idea in 8 scrolls', title='How Linux frees memory that thousands of lock-free readers might still be using'),
         tldr='RCU lets readers walk shared data with <b>no lock and no atomics</b>. The updater swaps a pointer, then waits one <b>grace period</b>: until every CPU has passed a quiescent state, proving all pre-existing readers are done. Only then is the old copy freed.',
         why='<b>Why it matters:</b> read-mostly kernel structures scale to hundreds of CPUs because readers never write shared memory. Updaters pay with latency and deferred frees.',
         stats=[dict(v='0', l='atomics or barriers on the read side (classic RCU)'), dict(v='16', l='default CPUs per leaf rcu_node'), dict(v='10', l='callbacks per batch by default (blimit)'), dict(v='3 ms', l='cap on one callback batch'), dict(v='10,000', l='queued callbacks before the kernel kicks the grace period (qhimark)')],
         cards=cards, guesses=guesses, questions=qs, figures=figures)
w('dive.json', json.dumps(d, indent=1, ensure_ascii=False))
print('ok')
