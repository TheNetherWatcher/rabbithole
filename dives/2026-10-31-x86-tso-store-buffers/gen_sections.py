#!/usr/bin/env python3
"""Split README.md into card fragments (sections/*.html) and splice in parts/ widgets and figures."""
import pathlib, re, markdown

HERE = pathlib.Path(__file__).parent
md = (HERE / "README.md").read_text()

# heading prefix -> output file
MAP = {
    "0b.": "00-plain.html", "1.": "01-context.html", "1b.": "01b-real-world.html",
    "2.": "02-one-liner.html", "3.": "03-problem.html", "4.": "04-mental-model.html",
    "5.": "05-mechanism.html", "6.": "06-math.html", "7.": "07-why-it-works.html",
    "8.": "08-knobs.html", "9.": "09-where-it-breaks.html", "10.": "10-in-the-wild.html",
    "11.": "11-frontier.html", "11b.": "11b-open-problems.html", "12.": "12-lineage.html",
    "13.": "13-hands-on.html", "15.": "15-go-deeper.html", "Sources": "99-sources.html",
}
# (file, text that the block must contain, html inserted after that block)
FIG = lambda f: f'<figure data-fig="{f}"></figure>'
PART = lambda p: (HERE / "parts" / p).read_text()
INSERT = [
    ("01b-real-world.html", "How it's used.", FIG("codegen")),
    ("03-problem.html", "What was broken", ""),
    ("04-mental-model.html", "That is exactly the x86-TSO abstract machine", FIG("machine")),
    ("05-mechanism.html", "One run of the SB test", PART("mech-widget.html")),
    ("06-math.html", "Of the four (EAX, EBX) outcomes", FIG("cycle")),
    ("08-knobs.html", "Knobs inside an x86 core", FIG("matrix")),
    ("13-hands-on.html", "What to see", FIG("results")),
]
PULL = {
    "03-problem.html": '<div class="pull"><b>0 / 0</b><span>both loads miss both stores: forbidden under SC, legal on every x86 chip</span></div>',
    "06-math.html": '<div class="pull"><b>33 cycles</b><span>MFENCE throughput on Skylake (uops.info), the price of putting the missing edge back</span></div>',
}

secs = re.split(r"^## ", md, flags=re.M)[1:]
out = HERE / "sections"; out.mkdir(exist_ok=True)
for s in secs:
    head, _, body = s.partition("\n")
    key = next((k for k in MAP if head.startswith(k + " ") or head == k), None)
    if not key:
        continue
    fn = MAP[key]
    if key == "13.":
        body = body.replace("### Answers", "")
    h = markdown.markdown(body, extensions=["tables", "fenced_code", "md_in_html"])
    h = h.replace("<h3>", "<h3>")
    # blocks are top-level elements separated by newlines in markdown output
    blocks = re.split(r"\n(?=<(?:p|ul|ol|pre|table|div|blockquote|h3)[ >])", h)
    for f, needle, ins in INSERT:
        if f == fn and ins:
            for i, b in enumerate(blocks):
                if needle in b:
                    blocks[i] = b + "\n" + ins
                    break
            else:
                raise SystemExit(f"anchor not found: {f}: {needle}")
    h = "\n".join(blocks)
    if fn in PULL:
        h = PULL[fn] + "\n" + h
    if fn == "00-plain.html":
        h = h.replace("<p>", '<p class="dropcap">', 1)
        h = h.replace("<p>Now the same thing, technically.</p>", '<p class="mini"><b>Now the same thing, technically.</b></p>')
    h = re.sub(r'<a href="(http[^"]+)">', r'<a href="\1" target="_blank" rel="noopener">', h)
    # misconception bullets in the one-liner become a callout
    if fn == "02-one-liner.html":
        h = h.replace("<blockquote>", '<blockquote class="pullq">')
    (out / fn).write_text(h + "\n")
    print(fn, len(h))
