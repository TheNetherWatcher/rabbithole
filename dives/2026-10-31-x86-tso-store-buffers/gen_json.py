#!/usr/bin/env python3
"""Writes dive.json; question ladder is parsed from README.md so the two never drift."""
import json, pathlib, re
H = pathlib.Path(__file__).parent
md = (H / "README.md").read_text()
lad = md.split("## 14. Question ladder")[1].split("## 15.")[0]
qs_part, ans_part = lad.split("### Answers")
qs, group = [], None
for line in qs_part.splitlines():
    m = re.match(r"\*\*(\w+)\*\*", line)
    if m: group = m.group(1)
    m = re.match(r"(\d+)\. (.+)", line)
    if m: qs.append((group, m.group(2)))
ans = re.findall(r"<summary>(\d+)</summary>(.*?)</details>", ans_part, re.S)
code = lambda s: re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
SEC = {1: "mech", 2: "mech", 3: "math", 4: "model", 5: "why", 6: "knobs", 7: "knobs", 8: "why", 9: "why", 10: "why",
       11: "breaks", 12: "breaks", 13: "breaks", 14: "world", 15: "breaks", 16: "wild", 17: "open", 18: "open"}
questions = [{"type": g, "q": code(q), "a": code(a.strip()), "sec": SEC[i + 1]} for i, ((g, q), (_, a)) in enumerate(zip(qs, ans))]

def card(id, kicker, title, file, brief, **k):
    c = {"id": id, "kicker": kicker, "title": title, "visual": f"img/{id}.svg", "brief": brief}
    if file: c["file"] = f"sections/{file}"
    c.update(k); return c

cards = [
 card("plain", "In everyday words", "Writes wait in an outbox; reads don't", "00-plain.html",
      "<p>Each core drops its writes in a private outbox and keeps working. Its reads look at the shared board, where the outbox notes haven't landed yet. Two people who each post a sign and then check for the other's can both miss.</p>", group="Plain English", tone="plain"),
 card("ctx", "§1 · Bare-minimum context", "Six ideas you need first", "01-context.html",
      "<p>Sequential consistency, cache coherence (a core must own a line before writing it), out-of-order cores that retire in order, litmus tests, and fences.</p>", group="Context"),
 card("world", "§1b · Real-world context", "Every x86 chip, and every compiler targeting one, lives by this rule", "01b-real-world.html",
      "<p>Intel and AMD cores, GCC/Clang atomics, the JVM's <code>volatile</code>, Linux <code>smp_mb()</code>, Rosetta 2 and RISC-V Ztso. On x86 only a <code>seq_cst</code> store or fence costs an instruction: <code>XCHG</code> or <code>lock or</code>.</p>"),
 card("onel", "§2 · The one-liner", "\"x86 is strongly ordered\" hides one big exception", "02-one-liner.html",
      "<ul><li>A later load may pass an earlier store to a <b>different</b> address.</li><li>Same address: forwarding hides it.</li><li><code>LFENCE</code>/<code>SFENCE</code> don't fix it; <code>MFENCE</code> or <code>LOCK</code> does.</li></ul>", group="Technical deep dive"),
 card("problem", "§3 · The problem", "Dekker's lock lets both threads in on x86", "03-problem.html",
      "<p>Intel's own Example 7-3 allows <b>EAX = EBX = 0</b>: each store is still buffered when the other core's load reads memory. SC forbids it; every mutual-exclusion protocol of the form \"set my flag, read yours\" breaks.</p>", guess="pair"),
 card("model", "§4 · Mental model", "A FIFO conveyor belt per core, one shared memory", "04-mental-model.html",
      "<p>Writes go on your belt; reads check your belt first, then memory; the belt drains oldest-first; a fence waits for an empty belt. That's exactly the x86-TSO abstract machine. Real cores add speculative loads and a 56–114-entry finite buffer.</p>"),
 card("mech", "§5 · The mechanism, traced", "Both loads finish before either store drains", "05-mechanism.html",
      "<p>Store x=1 → buffer. Store y=1 → buffer. Each load misses its own buffer and reads 0 from memory. Then the buffers drain. With <code>MFENCE</code>, the second core to fence sees a 1.</p><p class=\"mini\">Step-through with a fence toggle inside.</p>", guess="fwd"),
 card("math", "§6 · The math", "TSO = SC minus one program-order edge", "06-math.html",
      "<p>TSO keeps L→L, L→S and S→S in the global memory order and drops <b>S→L</b>. A load returns the latest store to its address that is in memory <i>or</i> earlier in its own thread. Of four SB outcomes, SC allows 3, TSO all 4.</p>", guess="outcomes"),
 card("why", "§7 · Why it works", "It drops the one ordering that costs the most and breaks the least", "07-why-it-works.html",
      "<p>Stores are slow (ownership misses) and nothing in the same thread waits on their visibility. Publish-then-flag and check-then-read stay ordered, so release/acquire is free on x86.</p>"),
 card("knobs", "§8 · Design knobs & alternatives", "Compilers fence with XCHG, not MFENCE", "08-knobs.html",
      "<p>x86-TSO sits between SC and PSO/ARM/POWER. Store buffers grew from 42 to 114 entries. Measured in isolation, <code>MFENCE</code> takes 33 cycles on Skylake and <code>XCHG</code> 18, so <code>seq_cst</code> stores use <code>XCHG</code> and fences use <code>lock or</code>.</p>", guess="fence"),
 card("breaks", "§9 · Where it breaks", "Acquire/release, volatile and SFENCE all fail to fix it", "09-where-it-breaks.html",
      "<p>Only a full fence or a locked instruction orders store→load. NT stores are weaker still. Speculative Store Bypass (CVE-2018-3639) leaks through the disambiguation predictor, and x86→ARM ports expose hidden ordering bugs.</p>", guess="acqrel"),
 card("wild", "§10 · In the wild", "XCHG in GCC/Clang, locked adds in HotSpot, smp_mb() in Linux", "10-in-the-wild.html",
      "<p>Real toolchains avoid <code>MFENCE</code> and fence only where a store must be ordered before a later load. Apple Silicon runs x86 code in a hardware TSO mode; RISC-V offers Ztso.</p>"),
 card("frontier", "§11 · Frontier", "x86-TSO is settled; the action moved to speculation and testing", "11-frontier.html",
      "<p>2022–25 work: speculative store-forwarding models (Cats vs. Spectre; Smith, TASE 2025), language litmus testing (LitmusKt, FSE 2025), a 2025 formalism survey, LLMs vs memory models.</p>", group="Research edge"),
 card("open", "§11b · Open problems", "Out-of-thin-air and the meaning of 'fence cost'", "11b-open-problems.html",
      "<p>C++ still can't cleanly forbid OOTA values; hardware litmus runs can't prove what a model allows; no agreed way to measure fence cost.</p>"),
 card("lineage", "§12 · Lineage", "Lamport 1979 → SPARC TSO → x86-TSO 2009 → Apple TSO mode", "12-lineage.html",
      "<p>From sequential consistency, through SPARC's formal TSO, Intel's informal \"processor ordering\", to Owens/Sarkar/Sewell's 2009 model, C++11, ARMv8's MCA revision, and Spectre v4.</p>"),
 card("hands", "§13 · Hands-on", "Run SB two million times on your own machine", "13-hands-on.html",
      "<p>On an M4 Pro: <b>50.8%</b> of native arm64 runs and <b>99.5%</b> of x86-under-Rosetta runs ended 0/0; one fence made it 0.</p>", group="Practice & self-test"),
 {"id": "quiz", "builtin": "quiz", "kicker": "§14 · Question ladder", "title": "Test yourself", "visual": "img/quiz.svg",
  "brief": f"<p>{len(questions)} questions from mechanism to open problems. Mark each ✓ or ✗.</p>"},
 card("next", "§15 · Go deeper next", "Disambiguation, the C++ model, asymmetric fences", "15-go-deeper.html",
      "<p>Three adjacent dives that build on this one.</p>", group="Further"),
 card("sources", "Sources", "Papers, docs, and measurements", "99-sources.html", "<p>Primary sources first: the x86-TSO paper, Intel's rules, uops.info, kernel docs.</p>"),
]
guesses = {
 "cold": {"q": "Out of two million runs of this x86 code, what share ended with both threads reading 0?", "min": 0, "max": 100, "step": 1, "unit": "%",
          "answer": [90, 100], "start": 5,
          "reveal": "<p><b>99.5%</b>. The \"impossible\" outcome was the normal one: both writes were still in store buffers when both reads ran. (Measured on an Apple M4 Pro running x86 code under Rosetta's hardware TSO mode; native ARM gave 50.8%.)</p>"},
 "pair": {"q": "Which of these pairs (earlier → later, different addresses) may an x86 core reorder?",
          "options": ["load → load", "store → store", "store → later load", "load → later store"], "answer": 2,
          "reveal": "<p><b>Store → later load</b>, and only that. Intel: \"Reads may be reordered with older writes to different locations.\"</p>"},
 "fwd": {"q": "Core 0 runs x = 1; r = x. Another core never touches x. Can r be 0?",
         "options": ["Yes, often", "Yes, rarely", "Never"], "answer": 2,
         "reveal": "<p><b>Never.</b> A load checks its own store buffer first and takes the newest matching write (store-to-load forwarding). The reordering is only visible to <i>other</i> cores.</p>"},
 "outcomes": {"q": "SB has four possible (EAX, EBX) results. How many does sequential consistency allow?", "min": 0, "max": 4, "step": 1, "unit": "",
              "answer": 3, "tol": 0, "start": 2,
              "reveal": "<p><b>3</b>: (0,1), (1,0), (1,1). (0,0) needs a cycle in the memory order. TSO allows all 4.</p>"},
 "fence": {"q": "What does Clang emit on x86 for a seq_cst thread fence?",
           "options": ["MFENCE", "LFENCE; SFENCE", "lock orl $0,(stack)", "nothing"], "answer": 2,
           "reveal": "<p><b><code>lock orl $0,-64(%rsp)</code></b>: any locked instruction drains the store buffer, and isolated it's cheaper than <code>MFENCE</code> (uops.info: 33 cycles for MFENCE on Skylake vs 18 for XCHG).</p>"},
 "acqrel": {"q": "Does making Dekker's flag store a release and the flag load an acquire fix it on x86?",
            "options": ["Yes", "No", "Only on AMD"], "answer": 1,
            "reveal": "<p><b>No.</b> Release/acquire compile to plain <code>MOV</code> on x86 and say nothing about a store followed by a load of a different location. You need <code>seq_cst</code> (XCHG) or a full fence.</p>"},
}
figures = {
 "codegen": {"original": True, "file": "img/fig/own-codegen.svg", "caption": "What Clang 21 emits for the same C11 atomics on x86-64 and AArch64; only the highlighted x86 instructions cost anything."},
 "machine": {"original": True, "file": "img/fig/own-tso-machine.svg", "caption": "The x86-TSO abstract machine: a FIFO write buffer per hardware thread above one shared memory.",
             "source": {"cite": "Owens, Sarkar, Sewell, \"A Better x86 Memory Model: x86-TSO\", TPHOLs 2009", "url": "https://www.cl.cam.ac.uk/~pes20/weakmemory/x86tso-paper.tphols.pdf", "figure": "§3.1"}},
 "cycle": {"original": True, "file": "img/fig/own-sb-cycle.svg", "caption": "SB as an event graph: with the store→load program-order edges there is a cycle, so (0,0) is impossible under SC; TSO drops those edges."},
 "matrix": {"original": True, "file": "img/fig/own-reorder-matrix.svg", "caption": "Which access pairs each memory model lets hardware reorder."},
 "results": {"original": True, "file": "img/fig/own-litmus-results.svg", "caption": "Our SB/MP litmus runs on an Apple M4 Pro, native and as x86 code under Rosetta."},
}
d = {
 "meta": {"title": "x86-TSO store buffers: store→load reordering, Dekker breakage, fence cost", "short": "x86-TSO store buffers",
          "subject": "Computer science", "domain": "Hardware/architecture", "topic": "x86-TSO and the store buffer", "depth": "hard", "date": "2026-10-31"},
 "hero": "img/hero.svg", "cold_open": "sections/cold-open.html",
 "story": {"file": "sections/story.html", "kicker": "The whole idea in 9 scrolls", "title": "Why x86 lets a later read pass an earlier write"},
 "tldr": "Every x86 core parks finished writes in a private FIFO <b>store buffer</b> and keeps going. Its own reads see them (forwarding); other cores don't until they drain. So a later load can pass an earlier store to a different address: the <b>only</b> reordering x86-TSO allows, and the reason Dekker-style locks need <b>MFENCE or a LOCK'd instruction</b>.",
 "why": "<b>Why it matters:</b> it decides which atomics cost an instruction on x86 (only <code>seq_cst</code> stores and fences), and which lock-free code silently breaks.",
 "stats": [{"v": "1 of 4", "l": "access-pair orders x86 may break (W→R)"}, {"v": "114", "l": "store-buffer entries, Golden Cove"},
           {"v": "33", "l": "cycles per MFENCE, Skylake (uops.info)"}, {"v": "99.5%", "l": "SB runs ending 0/0 in our x86 test"}],
 "cards": cards, "guesses": guesses, "questions": questions, "figures": figures,
}
(H / "dive.json").write_text(json.dumps(d, indent=1, ensure_ascii=False))
print(len(questions), "questions")
