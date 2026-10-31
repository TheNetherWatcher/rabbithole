#!/usr/bin/env python3
"""Builds README.md (plain-markdown fallback) from dive.json + sections/*.html."""
import html, json, re, pathlib
D = pathlib.Path(__file__).resolve().parent
d = json.loads((D / "dive.json").read_text())

def md(h):
    h = re.sub(r"<(script|style)\b.*?</\1>", "", h, flags=re.S)
    h = re.sub(r'<div class="widget".*?</div>\s*</div>', "*(Interactive step-through in index.html.)*\n", h, flags=re.S)
    h = re.sub(r'<div data-guess="[^"]+"></div>', "", h)
    h = re.sub(r'<figure data-fig="([^"]+)"></figure>', lambda m: f"*[Figure: {d['figures'][m.group(1)]['caption']}]*\n", h)
    h = re.sub(r"<pre><code[^>]*>(.*?)</code></pre>", lambda m: "\n```\n" + html.unescape(m.group(1)) + "\n```\n", h, flags=re.S)
    def table(m):
        rows = re.findall(r"<tr>(.*?)</tr>", m.group(0), flags=re.S)
        out = []
        for i, r in enumerate(rows):
            cells = [re.sub(r"\s+", " ", c).strip() for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", r, flags=re.S)]
            out.append("| " + " | ".join(cells) + " |")
            if i == 0: out.append("|" + "---|" * len(cells))
        return "\n" + "\n".join(out) + "\n"
    h = re.sub(r"<table>.*?</table>", table, h, flags=re.S)
    h = re.sub(r'<div class="pull"><b>(.*?)</b><span>(.*?)</span></div>', r"> **\1** — \2\n", h)
    h = re.sub(r'<div class="eq">(.*?)<small>(.*?)</small></div>', r"\n> `\1`  \n> \2\n", h, flags=re.S)
    h = re.sub(r"<h3>(.*?)</h3>", r"\n#### \1\n", h)
    h = re.sub(r'<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>', r"[\2](\1)", h)
    h = re.sub(r"<li>", "- ", h); h = re.sub(r"</li>", "\n", h)
    h = re.sub(r"<(b|strong)>(.*?)</\1>", r"**\2**", h, flags=re.S)
    h = re.sub(r"<(i|em)>(.*?)</\1>", r"*\2*", h, flags=re.S)
    h = re.sub(r"<code>(.*?)</code>", r"`\1`", h)
    h = re.sub(r"<sub>(.*?)</sub>", r"_\1", h); h = re.sub(r"<sup>(.*?)</sup>", r"^\1", h)
    h = re.sub(r"<br\s*/?>", " ", h)
    h = re.sub(r"</(p|div|ul|ol|blockquote)>", "\n\n", h)
    h = re.sub(r"<[^>]+>", "", h)
    h = html.unescape(h)
    return re.sub(r"\n{3,}", "\n\n", h).strip()

m = d["meta"]
out = [f"# {m['title']}", "", f"**{m['subject']} · {m['domain']} · {m['topic']} · {m['depth']}** · {m['date']}", "",
       md(d["tldr"]), "", md(d["why"]), "", "Interactive version: [index.html](index.html)", ""]
for c in d["cards"]:
    out.append(f"## {c['kicker']} — {html.unescape(c['title'])}")
    if c.get("builtin") == "quiz":
        groups = {}
        for q in d["questions"]: groups.setdefault(q["type"], []).append(q)
        for t, qs in groups.items():
            out.append(f"\n#### {t}\n")
            for q in qs:
                out.append(f"- {md(q['q'])}\n  <details><summary>Answer</summary>{md(q['a'])}</details>")
    else:
        out.append(md((D / c["file"]).read_text()))
    out.append("")
(D / "README.md").write_text("\n".join(out) + "\n")
print(len("\n".join(out).split()), "words")
