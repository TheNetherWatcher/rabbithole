# RaBitQ: random rotation + 1-bit codes, an unbiased distance estimator with an error bound, vs product quantization

**Computer science · Algorithms/data structures · RaBitQ binary quantization for vector search · hard**

Interactive page: [index.html](index.html)

## 0b. Plain English first

<p class="dropcap">Picture a music app with a million songs. Each song is described by a long list of numbers, say 960 "taste sliders": how upbeat, how acoustic, how much it sounds like 1970s funk, and hundreds of less nameable things. To recommend songs, the app compares your list to every song's list and keeps the closest ones. Storing all those numbers exactly takes a lot of memory, and reading them all for every search is slow.</p>

The obvious shortcut is to save, for each slider, only "up or down": one yes/no answer instead of a precise number. That shrinks each song 32 times. The catch is that the yes/no version is a crude sketch, and crude in an unpredictable way: a song whose sliders happen to line up neatly with the yes/no grid is sketched well, while another is sketched badly, and you can't tell which is which.

RaBitQ fixes the unpredictability. Before sketching, it scrambles every song's sliders with the same secret random mixing recipe. After that scramble no song lines up neatly with the grid, so every sketch is off by almost exactly the same amount, about 20%. The app writes that amount down next to each sketch, divides it back out when scoring, and can even say how wrong a score might still be. Songs whose score could plausibly be in the top 10 get re-checked with the full numbers; the rest are skipped without ever being read.

### Everyday example

A tiny version with 8 sliders. One song's sliders, after the secret scramble, read: down, up, down, down, down, down, down, down. That is all the app stores, 8 yes/no answers (one byte), plus one note: "this sketch matches the real song 82%".

A listener arrives. Their taste is scrambled with the same recipe and rounded to 16 levels per slider: 7, 13, 10, 10, 3, 15, 7, 0. To score the song, the app adds up the listener's levels only where the song said "up" (just slider 2, level 13), does a little fixed arithmetic, and divides by the 82% note. The score comes out 0.88. The true similarity is 0.93: close.

With only 8 sliders the app's own error bar is wide (±0.5), so it would re-check this song with the full numbers. With 960 sliders the same error bar is about ten times narrower, and most songs are ruled out from the sketch alone.

**Now the same thing, technically.**

## 1. Bare-minimum context

- **Embedding / vector**: a list of D floats (D = 128 to 3,072 in practice) where distance means dissimilarity. 1M vectors at D=960 in float32 is 3.84 GB. [Faiss docs](https://github.com/facebookresearch/faiss/wiki)
- **ANN search**: approximate nearest neighbor; trade a bit of recall (fraction of true top-k found) for big speed. Measured as QPS at a recall target.
- **IVF**: inverted file index. k-means the data into clusters (e.g. 4,096), search only the `nprobe` clusters nearest the query.
- **Quantization**: replace each vector by a short code; compute approximate distances from codes; optionally **rerank** the best candidates with exact vectors.
- **Product quantization (PQ)**: split the vector into M chunks, k-means each chunk into 2^k centroids, store M centroid ids. [Jégou et al. 2011](https://ieeexplore.ieee.org/document/5432202)
- **Popcount / SIMD**: CPUs count set bits in a 64-bit word in one instruction; AVX2/AVX-512 shuffle instructions do 16-entry table lookups for 32–64 codes at once.

## 1b. Real-world context

### What it is, in one paragraph

RaBitQ (Gao & Long, SIGMOD 2024) compresses each D-dimensional vector to **D bits plus two floats**. It subtracts a cluster centroid, normalizes, applies a random orthogonal rotation, and keeps the sign of each rotated coordinate. At query time it estimates the inner product between the query and each stored vector from these bits with an estimator that is **unbiased** and has a **provable error bound** of order 1/√D. The bound is used to decide which candidates must be re-checked with full-precision vectors.

### Why it exists

Vector search at scale is memory-bound: a billion 1,024-d float32 vectors is 4 TB. Product quantization, the workhorse since 2011, compresses well but its error has no guarantee; the RaBitQ paper measures maximum relative distance errors around 100% for Faiss-style 4-bit fast-scan PQ on most datasets, and on one dataset (MSong) PQ-based IVF never got past ~60% recall even when re-ranking 2,500 candidates. Without an error bound, systems pick a rerank count by trial and error per dataset. RaBitQ gives a per-candidate error bar, so the rerank set is chosen by math, not tuning.

### Where it's used

<div class="grid">
<div class="gc"><b>Milvus 2.6+</b>: <code>IVF_RABITQ</code> index type, optional SQ8/FP16 refine stage. <a href="https://milvus.io/docs/ivf-rabitq.md" target="_blank" rel="noopener">docs</a></div>
<div class="gc"><b>Faiss</b>: <code>IndexIVFRaBitQ</code> appears in 1.11+ release notes; PQ fast-scan remains its classic path. <a href="https://github.com/facebookresearch/faiss" target="_blank" rel="noopener">repo</a></div>
<div class="gc"><b>LanceDB</b>: <code>IVF_RQ</code> index, <code>num_bits</code> default 1. <a href="https://docs.lancedb.com/indexing/quantization" target="_blank" rel="noopener">docs</a></div>
<div class="gc"><b>Elasticsearch / Lucene BBQ</b>: "Better Binary Quantization", built from RaBitQ's ideas: 1-bit docs, int4 queries, corrective floats; types <code>bbq_hnsw</code>, <code>bbq_flat</code>. <a href="https://www.elastic.co/search-labs/blog/better-binary-quantization-lucene-elasticsearch" target="_blank" rel="noopener">Elastic</a></div>
<div class="gc"><b>NVIDIA cuVS</b>: GPU IVF-RaBitQ build and search (arXiv 2602.23999). <a href="https://arxiv.org/abs/2602.23999" target="_blank" rel="noopener">paper</a></div>
<div class="gc"><b>RaBitQ-Library</b>: the authors' C++17 / Python (<code>rabitqlib</code>) library, Apache-2.0, IVF + HNSW + SymphonyQG, AVX2/AVX-512/NEON. <a href="https://github.com/VectorDB-NTU/RaBitQ-Library" target="_blank" rel="noopener">repo</a></div>
</div>

Weaviate ships "rotational quantization" (RQ) at 8 and 1 bits ([docs](https://docs.weaviate.io/weaviate/configuration/compression/rq-compression)), a rotate-then-quantize scheme in the same family; how closely its 1-bit mode follows RaBitQ is not stated in what I read. Qdrant and pgvector offer plain binary quantization (sign bits, Hamming distance, then rescore), not RaBitQ.

### How it's used

Milvus, verified against its docs:

```python
index_params.add_index(field_name="vec", index_type="IVF_RABITQ", metric_type="L2",
    params={"nlist": 1024, "refine": True, "refine_type": "SQ8"})
client.search(collection_name="docs", data=[q], limit=10,
    search_params={"params": {"nprobe": 128, "rbq_bits_query": 0, "refine_k": 1}})
```

Typical values: `nlist` 32–4,096 (default 128); `nprobe` default 8; `refine_k` 1–5 (multiplies how many candidates get re-scored); `rbq_bits_query` 0–8 (query precision; docs say 6 is fastest). Refinement is recommended when you need recall ≥ 0.9. Authors' library: `IvfIndex(dim, max_elements, num_clusters, nbits=4, metric="l2")`, `.build(data, centroids, assignments)`, `.search(queries, k=10, nprobe=5)`.

Integration pattern: keep 1–4-bit codes in RAM, full vectors (or SQ8) on SSD or a cheaper tier, rerank the few candidates whose error bar overlaps the current top-k.

### When to use it, when not

<div class="two">
<div class="use"><b>Use it when</b><ul><li>Memory dominates cost: 10M+ vectors, D ≥ ~256.</li><li>You want recall that does not depend on per-dataset rerank tuning.</li><li>Embeddings are high-dimensional and roughly isotropic after centering (most text/image models).</li></ul></div>
<div class="skip"><b>Skip it when</b><ul><li>D is small (≤ 64): the 1/√D error bar is too wide; Elastic requires D &gt; 64 for BBQ.</li><li>Everything fits in RAM as float16 and latency matters most: plain HNSW.</li><li>You need very high recall with no rerank tier: use multi-bit (Extended RaBitQ, SQ8).</li></ul></div>
</div>

Signs you picked wrong: recall plateaus no matter how high you push `nprobe`; rerank counts explode to hit 0.95 recall; tiny D.

### Who should care

Infra engineers sizing vector-DB memory; ML engineers building RAG retrieval; search engineers tuning recall vs latency; anyone paying for RAM per embedding.

## 2. The one-liner, and what it hides

> "RaBitQ stores the sign bit of each dimension, like binary quantization, but with a theoretical error bound."

What that sentence hides:

1. **Why a random rotation is required.** Without it, the sign pattern of a vector aligned with an axis is a terrible sketch, and the error depends on the data.
2. **Why naive sign codes are biased.** The corner nearest to a unit vector sits at cosine ≈ 0.80 from it in any high dimension, so raw estimates shrink by ~20% (the paper's ablation: slope 0.80 instead of 1.00).
3. **Why the query is not binarized.** Only the data side is 1 bit; the query keeps 4 bits, and that asymmetry is what makes the estimator nearly lossless on the query side.
4. **What the bound is actually for.** Not reporting accuracy, but deciding per candidate whether to fetch the full vector.
5. **What "1 bit" really costs.** D bits plus two floats per vector, plus a rotation matrix, plus a rerank tier somewhere.

## 3. The problem

<div class="pull"><b>~100%</b><span>maximum relative distance error of 4-bit fast-scan PQ/OPQ on most of the paper's six datasets. RaBitQ: at most ~40%.</span></div>

A distance between raw vectors `o_r` and `q_r` against a centroid `c` decomposes exactly:

<div class="eq">‖o<sub>r</sub> − q<sub>r</sub>‖² = ‖o<sub>r</sub> − c‖² + ‖q<sub>r</sub> − c‖² − 2·‖o<sub>r</sub> − c‖·‖q<sub>r</sub> − c‖·⟨o, q⟩<small>→ in plain terms: two norms you can store or compute once, and one inner product of unit vectors. Everything hard is estimating ⟨o, q⟩.</small></div>

**PQ's answer.** Split D into M sub-vectors, run k-means on each to get 2^k centroids (k = 8 by default), store M ids. At query time build M lookup tables of 2^k partial distances, then sum M table entries per code (asymmetric distance computation, ADC). Fast-scan PQ (Faiss `PQ32x4fs`, ScaNN) sets k = 4 so a 16-entry table fits in a SIMD register, quantizes table entries to uint8, and scores 32 codes per batch.

What breaks:

- **No guarantee.** Codebooks come from k-means, a heuristic. The error depends on how well the data's sub-spaces cluster. On MSong (D=420), fast-scan PQ/OPQ average relative error is 50–75% and max error goes past 200% (Fig. 3 of the paper).
- **Biased.** On GIST, OPQ fast-scan's estimated squared distance fits a line of slope 0.72 against the truth: systematic shrinkage, not just noise.
- **Rerank by guesswork.** With no error bar, IVF-PQ reranks a fixed 500 / 1,000 / 2,500 candidates. On MSong even 2,500 tops out near 60% recall.
- **Space.** The paper's PQ default is M = D/2, k = 8: 2D bits per vector. RaBitQ uses D.

![Distance-estimation error vs time per vector on six datasets. Green (RaBitQ) stays low on both average and maximum error; PQ/OPQ/LSQ fast-scan max error sits near or above 100%, beyond 200% on MSong and Word2Vec.](img/fig/rabitq-fig3-accuracy-time.png)
*Fig. 3, Gao & Long 2024, CC BY-NC-SA 4.0*

And end to end, inside an IVF index with reranking, look at the MSong panels: the PQ curves stall at low recall however many candidates they rerank, while RaBitQ reaches 90%+.

![End-to-end ANN search, QPS vs recall: IVF-RaBitQ (green) against IVF-OPQ fast-scan with fixed rerank counts of 500/1,000/2,500 and HNSW. On MSong the OPQ variants never pass ~60% recall.](img/fig/rabitq-fig4-qps.png)
*Fig. 4, Gao & Long 2024, CC BY-NC-SA 4.0*


## 4. Mental model

**Picture: snapping an arrow to the nearest corner of a cube.** A unit vector `o` is an arrow from the center of a sphere. The 2^D corners of the hypercube {±1/√D}^D also sit on that sphere. Sign-quantizing `o` means snapping it to the nearest corner `ō`. In high dimension, that corner is always about **37° away** (cos ≈ 0.80): the arrow never lands near a corner, because there are only 2^D corners and the sphere's surface is astronomically larger.

Now score a query arrow `q` against the corner instead of the arrow. Split `q` into a part along `o` and a part perpendicular to it. The along-part gets scaled by exactly cos(o, ō), which you can store. The perpendicular part picks up a small random wobble, positive or negative with equal chance, because the rotation made the direction of the corner's tilt random. Divide by the stored cosine and the scaling disappears; the wobble averages to zero.

![The geometry behind the estimator: o and q span a plane, e₁ is q's direction perpendicular to o, and the quantized vector ō sticks out of the plane; its shadow on o is ⟨ō,o⟩ ≈ 0.8.](img/fig/rabitq-fig1-projection.png)
*Fig. 1 (left), Gao & Long 2024, CC BY-NC-SA 4.0*

**Where the analogy breaks.** (1) In 2D or 3D the corner can be close (cos up to 1) or far; the "always 0.80" behavior is a high-dimensional concentration effect, so intuition from pictures is wrong about the spread. (2) The randomness is not in the data or the query; it is in the one rotation matrix P chosen at index time. "Unbiased" means averaged over the choice of P, not over queries. For a fixed P, some (o, q) pairs are consistently off by more than average; the error bar is a high-probability statement, not a worst case. (3) The wobble is not literally independent of everything: it is uniformly spread over D−1 perpendicular directions, which is why it shrinks as 1/√D.

## 5. The mechanism, traced

One vector and one query, D = 8 (toy size, so you can read every number). Real numbers from <code>rabitq_trace.py</code> in this folder (seed 7).



### Index time (once per vector)

```
c      = [-0.29,-0.10, 0.45, 0.57,-0.66,-0.40, 0.32,-1.00]   # IVF centroid
o_r    = [-0.75,-0.20, 1.71, 1.26,-0.99,-0.77, 0.07, 0.52]
‖o_r−c‖ = 2.214                                              # store (float)
o      = (o_r−c)/2.214 = [-0.21,-0.05,0.57,0.31,-0.15,-0.17,-0.11,0.69]
Pᵀo    = [-0.29, 0.02,-0.23,-0.27,-0.25,-0.13,-0.39,-0.75]   # random rotation
bits   = [0, 1, 0, 0, 0, 0, 0, 0]                            # sign → 1 byte
x̄     = (2·bits−1)/√8 ;  ō = P·x̄
⟨ō,o⟩ = 0.822                                                # store (float)
```

Stored per vector: **8 bits + 2 floats**. At D = 960 that is 120 bytes + 8 = 128 bytes versus 3,840 bytes raw: 30×.

### Query time (once per query per cluster)

```
q_r    = [-1.05,-0.41, 1.96, 1.18,-1.13,-1.55, 0.06, 0.21]
‖q_r−c‖ = 2.530
q'     = Pᵀq = [-0.29,-0.02,-0.19,-0.16,-0.54, 0.08,-0.35,-0.66]
v_l = −0.663, Δ = (v_r−v_l)/15 = 0.0494          # 4-bit scalar quantization
q̄     = [7, 13, 10, 10, 3, 15, 7, 0]             # randomized rounding
```

### Per candidate (the hot loop)

`⟨x̄, q'⟩` needs `Σ bits_i · q̄_i`. Split q̄ into 4 bit-planes q̄⁽⁰⁾…q̄⁽³⁾ (each a D-bit string) and compute

```
Σ bits·q̄ = Σ_j 2^j · popcount(bits AND q̄⁽ʲ⁾) = 1·1 + 2·0 + 4·1 + 8·1 = 13
⟨x̄,q'⟩ ≈ (2/√D)(Δ·13 + v_l·popcount(bits)) − (1/√D)(Δ·Σq̄ + D·v_l) = 0.724   (exact 0.738)
⟨o,q⟩ est = 0.724 / 0.822 = 0.882                                            (true 0.926)
‖o_r−q_r‖² est = 2.214² + 2.530² − 2·2.214·2.530·0.882 = 1.43                   (true 0.93)
```

Four AND+popcount passes over D bits: at D = 960, that is 4 × 15 64-bit words. The paper's Fig. 2 draws the same bit-plane split:

![Splitting the 4-bit query into four bit-planes: each plane is ANDed with the 1-bit data code and popcounted, then weighted by 2^j.](img/fig/rabitq-fig2-bitwise.png)
*Fig. 2, Gao & Long 2024, CC BY-NC-SA 4.0*

### The error bar and the rerank decision

```
half-width on ⟨o,q⟩ = ε0 · √(1−⟨ō,o⟩²)/⟨ō,o⟩ / √(D−1) = 1.9 · 0.693 / 2.646 = 0.50   (D = 8)
                                                    ≈ 0.043                         (D = 960)
```

The distance interval is the estimate ± 2·‖o_r−c‖·‖q_r−c‖·half-width. If its **lower end** is above the current k-th best exact distance, the candidate is dropped without touching the full vector. Otherwise it is reranked exactly. At D = 8 the interval is so wide nothing can be pruned, which is the point: the bound is honest about tiny D. At D = 960 it is ~12× tighter.

For a batch of candidates, RaBitQ reuses PQ's fast-scan: group 4 code bits into a nibble, look up a 16-entry table of partial sums in a SIMD register, 32 codes at a time. Same hardware trick, different math feeding it.


## 6. The math

**Setup.** o, q unit vectors in ℝ^D. P is a uniformly random orthogonal matrix. Codebook C = {P x : x ∈ {±1/√D}^D}. Code: ō = argmax_{y∈C} ⟨o, y⟩, so x̄ = sign(Pᵀo)/√D.

**Step 1: the size of ⟨ō, o⟩.**

<div class="eq">⟨ō, o⟩ = ⟨x̄, Pᵀo⟩ = (1/√D) · Σᵢ |(Pᵀo)ᵢ|<small>→ in plain terms: snapping to the sign pattern picks up the absolute value of every rotated coordinate.</small></div>

Pᵀo is a uniformly random unit vector, so each coordinate is ≈ N(0, 1/D) and E|N(0,1/D)| = √(2/(πD)). Summing D of them and dividing by √D:

<div class="eq">E⟨ō, o⟩ ≈ √(2/π) ≈ 0.798<small>→ in plain terms: the nearest corner is always ~37° off, for D = 10² to 10⁶ (the paper gives the exact Gamma-function form; it stays 0.798–0.800). My simulation: 0.798–0.799 at D = 128…1536.</small></div>

**Step 2: decompose q.** Write q = ⟨o,q⟩·o + √(1−⟨o,q⟩²)·e₁, where e₁ ⊥ o is a unit vector. Then (the paper's Lemma 3.1):

<div class="eq">⟨ō, q⟩ = ⟨ō, o⟩·⟨o, q⟩ + ⟨ō, e₁⟩·√(1 − ⟨o, q⟩²)<small>→ in plain terms: the code's score = (known shrink factor × the truth) + (a wobble term).</small></div>

**Step 3: why the wobble has mean zero.** Fix o and q. The rotation P is uniform, so given ⟨ō,o⟩, the part of ō perpendicular to o points in a uniformly random direction in the (D−1)-dimensional subspace ⊥ o. e₁ is a fixed unit vector in that subspace, so ⟨ō,e₁⟩ is symmetric around zero: E[⟨ō,e₁⟩ | ⟨ō,o⟩] = 0.

<div class="eq">⟨o, q⟩ ≈ ⟨ō, q⟩ / ⟨ō, o⟩ ,   E[ ⟨ō, q⟩ / ⟨ō, o⟩ ] = ⟨o, q⟩<small>→ in plain terms: divide by the stored shrink factor and the estimate is right on average. Skip the division and every score is 20% too small (the paper's estimator ablation: slope 0.80 vs 1.00).</small></div>

![Ablation of the division: ⟨ō,q⟩/⟨ō,o⟩ (red) tracks the truth with slope 1.00; the raw ⟨ō,q⟩ (blue) has slope 0.80.](img/fig/rabitq-fig11-estimator.png)
*appendix figure, estimator ablation, Gao & Long 2024, CC BY-NC-SA 4.0*

**Step 4: why the error is O(1/√D).** The perpendicular part of ō has length √(1−⟨ō,o⟩²) ≈ 0.60, spread uniformly over D−1 directions, so its projection on any fixed e₁ is ≈ N(0, (1−⟨ō,o⟩²)/(D−1)). The estimator's error is that projection times √(1−⟨o,q⟩²) / ⟨ō,o⟩:

<div class="eq">σ ≈ √(1−⟨o,q⟩²) · √(1−⟨ō,o⟩²) / ⟨ō,o⟩ / √(D−1) ≈ 0.75·√(1−⟨o,q⟩²) / √(D−1)<small>→ in plain terms: error ∝ 1/√D. Quadruple the dimension, halve the error. Check: my simulation at ⟨o,q⟩ ≈ 0.83 measured σ·√D = 0.41; the formula gives 0.75·0.56 = 0.42.</small></div>

**Step 5: the bound.** Concentration of measure on the sphere gives a sub-Gaussian tail:

<div class="eq">P( |⟨ō,q⟩/⟨ō,o⟩ − ⟨o,q⟩| &gt; ε₀ · √(1−⟨ō,o⟩²)/⟨ō,o⟩ / √(D−1) ) ≤ 2·exp(−c₀ ε₀²)<small>→ in plain terms: the interval half-width grows linearly in ε₀ while the failure probability falls like exp(−ε₀²). ε₀ = 1.9 gives near-perfect recall in the paper's experiments.</small></div>

**Why this form and not simpler.** Why divide by ⟨ō,o⟩ per vector instead of a global 0.8? Because ⟨ō,o⟩ itself fluctuates by ~1/√D between vectors; dividing by the global mean leaves that fluctuation as extra error. Why √(D−1) and not √D? The wobble lives in the D−1 dimensions perpendicular to o. Why can't you beat 1/√D with D bits? The paper argues (citing Alon & Klartag's lower bound for inner-product sketches) that no D-bit code achieves error better than O(1/√D) at constant failure probability, so RaBitQ is optimal in order for its space.

**Query quantization.** Rounding q' to B_q bits with randomized rounding keeps the estimate unbiased and adds error that shrinks like 2^−B_q; the paper shows B_q = Θ(log log D) suffices to make it negligible against the 1/√D term. B_q = 4 in practice.




## 7. Why it works

**The core insight:** quantization error is only dangerous when it is *unknown*. PQ's error is data-dependent and unmeasured. RaBitQ spends its randomness (one rotation) to make every vector's error statistically identical, measures the one data-dependent part (⟨ō,o⟩) and stores it, then gets a known error distribution for the rest.

Ablation, one piece at a time:

- **Remove the rotation.** Vectors aligned with axes (sparse-ish embeddings, a few dominant dimensions) snap to corners that are close for some and far for others, and the wobble is no longer zero-mean for a fixed pair. The bound's proof needs P uniform; without it you have plain sign binarization. Lucene's BBQ reportedly drops the rotation and relies on centering plus corrective terms and reranking ([Elastic](https://www.elastic.co/search-labs/blog/better-binary-quantization-lucene-elasticsearch)).
- **Remove the division by ⟨ō,o⟩.** Estimates shrink by 0.8 on average and by a vector-specific factor in particular. Ranking survives a global scale, but not a per-vector one, and the distance decomposition multiplies the error by 2‖o_r−c‖‖q_r−c‖. Simulation: bias −0.168 at ⟨o,q⟩ ≈ 0.83 at every D.
- **Remove centering.** Embeddings often share a large mean vector; without subtracting the centroid, o is nearly the same direction for every vector, the signs barely vary, and the codes carry little information. IVF centroids double as normalization centers, so this is free.
- **Binarize the query too.** Then both sides are sketches and you are back to SimHash-style Hamming angle estimates (Charikar 2002), which have higher variance. Keeping 4 query bits costs nothing in memory (one query) and only 4× the popcounts.
- **Drop the error bound.** You can still use the estimator, but you would rerank a fixed count like PQ. The bound is what turns the estimate into a pruning rule.

![Estimated vs true squared distance on GIST: RaBitQ's points sit on the diagonal (slope 1.00); OPQ fast-scan's fit has slope 0.72, a systematic underestimate.](img/fig/rabitq-fig7-unbiased.png)
*Fig. 7, Gao & Long 2024, CC BY-NC-SA 4.0*

## 8. Design knobs & alternatives

| Knob | Typical | Effect |
|---|---|---|
| Data bits per dim B | 1 (RaBitQ), 2–9 (Extended RaBitQ) | Error ∝ 2^−B/√D; memory D·B bits |
| Query bits B_q | 4 (paper), 0–8 in Milvus `rbq_bits_query` | Below ~3, query error dominates; Fig. 6 |
| ε₀ | 1.9 | Wider interval → more reranks, higher recall |
| IVF clusters | 4,096 (paper); `nlist` 32–4,096 | More clusters → better centering, more centroid distance work |
| nprobe | 8–128 | Recall vs QPS |
| Rotation | dense Haar O(D²) vs randomized Hadamard O(D log D) | Cost per query; proofs assume Haar |
| Rerank store | FP32 / FP16 / SQ8 | Memory tier for exact checks |

![Recall vs the interval parameter ε₀ on SIFT (D=128) and GIST (D=960): recall saturates near ε₀ ≈ 1.9, the default.](img/fig/rabitq-fig5-epsilon.png)
*Fig. 5, Gao & Long 2024, CC BY-NC-SA 4.0*
![Recall vs query bits B_q: a few bits are enough, which is why the query is kept at 4 bits rather than 1.](img/fig/rabitq-fig6-bq.png)
*Fig. 6, Gao & Long 2024, CC BY-NC-SA 4.0*

### Alternatives

- **PQ / OPQ (fast-scan)**: learned codebooks, very fast SIMD scoring, no guarantee, biased; competitive on easy data (SIFT, DEEP), collapses on hard data (MSong, Word2Vec max error >200%).
- **Scalar quantization SQ8 / int4**: per-dimension uniform quantization; 4× (SQ8) compression, simple, accurate; not 32×.
- **Plain binary quantization** (Qdrant, pgvector `binary_quantize`): signs, Hamming distance, no correction factors; needs heavy oversampling (guides suggest up to 80×, unverified).
- **ScaNN anisotropic quantization**: weights error parallel to the data vector more because it matters more for inner products (Guo et al. 2020).
- **LVQ** (Intel, PVLDB 2023): per-vector scaled scalar quantization tuned for graph indexes.

RaBitQ wins where guarantees matter and dimension is high. On easy, low-D data, the paper's own Fig. 3 shows fast-scan PQ/LSQ about as accurate per nanosecond.

## 9. Where it breaks

- **Low dimension.** The bar is 1.425/√(D−1) on ⟨o,q⟩. At D = 64 that is ±0.18, too wide to prune much. Elastic requires D &gt; 64 for BBQ.
- **1 bit is not "recall is fine".** Elastic's explainer reports recall@10 ≈ 0.83 for 1-bit codes on one dataset, ≈ 0.999 only after reranking ([Elastic](https://www.elastic.co/search-labs/blog/rabitq-explainer-101)). The bound guarantees honest error bars, not that the bars are small.
- **Norms amplify error.** The distance error is 2‖o_r−c‖‖q_r−c‖ × the inner-product error. Vectors far from their centroid (outliers, poorly clustered data, queries far from any centroid) get wide distance intervals. In the D=8 trace the inner product was off by 0.04 but the distance by 0.5.
- **"Unbiased" is over P.** One index uses one P. Specific pairs can be systematically off; the guarantee is per-estimate with probability, not uniform over all pairs. Union-bounding over a billion candidates is not what the theorem says.
- **Rotation cost.** Dense P is D² multiply-adds per query per centroid-normalized query: 921,600 FLOPs at D = 960. Fast Hadamard rotations are O(D log D) but the original proof assumes Haar-random P; a 2026 paper studies provable bounds under randomized Hadamard ([arXiv 2605.13810](https://arxiv.org/pdf/2605.13810), results not checked by me).
- **Fixed code length = D.** You cannot choose 0.5 bits/dim; "Quantization Meets Projection" (arXiv 2411.06158) attacks this.
- **Updates.** Codes depend on the cluster centroid; drifting data makes old centroids poor centers. The authors' library added IVF/HNSW add/remove in 0.5.x, but papers on streaming guarantees are thin.
- **Filtered search.** Restricting candidates by metadata changes which candidates are reranked; I found no analysis of bounds under filters.

<div class="callout mis"><b>Misconception:</b> "32× compression, so 32× faster." Reranking reads full vectors from a slower tier; if most candidates need rerank (small D, bad clusters), the end-to-end win shrinks or vanishes.</div>


## 10. In the wild

- **Milvus `IVF_RABITQ`**: follows the paper's IVF design but adds a separate refine store (SQ6/SQ8/FP16/BF16/FP32) and exposes query bits (`rbq_bits_query` 0–8). Docs note it relies on hardware popcount (AVX512-VPOPCNTDQ) for speed.
- **Lucene / Elasticsearch BBQ**: "developed from insights drawn from" RaBitQ; single centroid, int4 query, 1-bit docs, supports dot product / max inner product, which the original paper did not cover; Elastic reports ~95% memory reduction and needs 3–5× oversampling plus rescoring.
- **LanceDB `IVF_RQ`**: 1-bit default, dimension must be divisible by 8; their blog reports 96.2% recall@10 at 5 bits vs 74.8% for unrefined IVF_PQ (vendor benchmark).
- **Faiss**: `IndexIVFRaBitQ` alongside the long-standing PQ fast-scan path (`IVF1000(PQ32x4fs,Rflat)`); I could not confirm constructor details from official docs.
- **cuVS (NVIDIA)**: GPU IVF-RaBitQ; batched popcount maps to GPU integer units.
- **Authors' RaBitQ-Library**: IVF, HNSW and SymphonyQG graph integration, multi-bit codes, x86 and ARM SIMD.

Common deviation: production systems treat the error bound as a hint and still rerank a configured multiple of k against stored higher-precision vectors, rather than relying on the bound alone.

## 11. Frontier (what's new)

| Year | Work | Contribution |
|---|---|---|
| 2024 / SIGMOD 2025 | **Extended RaBitQ** ([arXiv 2409.09913](https://arxiv.org/abs/2409.09913)) | B bits per dimension; error falls as ~2^−B; authors claim asymptotic optimality in space vs error. Encoding cost grows with B. |
| SIGMOD 2025 | **SymphonyQG** ([ACM 10.1145/3709730](https://dl.acm.org/doi/10.1145/3709730)) | Co-designs RaBitQ codes with a graph index, fast-scan batched scoring on neighbor lists. |
| 2025 (SIGMOD 2026 per repo) | **SAQ** ([arXiv 2509.12086](https://arxiv.org/abs/2509.12086)) | PCA + dimension segments + DP bit allocation; reports up to 80% lower error and 80× faster encoding than Extended RaBitQ (self-reported). |
| 2026 | **IVF-RaBitQ on GPU** ([arXiv 2602.23999](https://arxiv.org/abs/2602.23999)) | GPU build/search, integrated into NVIDIA cuVS. |
| 2026 | **Jasper** ([arXiv 2601.07048](https://arxiv.org/abs/2601.07048)) | GPU Vamana graph + RaBitQ, streaming inserts/updates; reports up to 1.84× QPS over CAGRA (self-reported). |
| 2026 | **RaBitQ vs TurboQuant** ([arXiv 2604.19528](https://arxiv.org/abs/2604.19528)) | Symmetric re-run by the RaBitQ group: TurboQuant worse in most settings; same-GPU RaBitQ ~1.8× faster at D = 1536. Partisan source. |
| 2025 | **NVQ** ([arXiv 2509.18471](https://arxiv.org/abs/2509.18471)) | Learned per-vector non-uniform quantizers; lower reconstruction error than uniform. |

Trend: RaBitQ's ideas (random rotation + stored correction scalars + error-bound pruning) are spreading into KV-cache compression and GPU indexes, and the competition has moved to multi-bit regimes (3–5 bits) where the 1-bit bound is too loose.

## 11b. Open problems

- **Cheap rotations with the same guarantees.** Haar rotations are O(D²); everybody ships Hadamard-style O(D log D) transforms. Whether the full bound survives is studied (arXiv 2605.13810) but not settled in practice.
- **Multi-bit optimality vs encoding cost.** Extended RaBitQ claims optimal error per bit; SAQ claims much lower error and much faster encoding. Both are self-reported; no independent benchmark (ANN-Benchmarks / BigANN) run that I could find settles it.
- **Inner product on non-normalized data.** The theory is for unit vectors around a centroid; maximum inner product search with varying norms is handled by engineering (BBQ) more than proof.
- **Streaming.** Centroids drift; codes are relative to them. Re-encoding cost and bound validity under inserts/deletes are mostly library features, not theorems (cf. arXiv 2512.18335 for general theory).
- **End-to-end guarantees.** The bound is per distance estimate; turning it into a recall guarantee for an IVF or graph search (which also misses neighbors in unprobed clusters or unvisited nodes) remains open.
- **Fair benchmarking.** Many headline numbers in this space (SAQ, Jasper, vendor blogs, the TurboQuant dispute) come from interested parties.

## 12. Lineage

```
2002  SimHash (Charikar): sign(random projection) → Hamming ≈ angle
2011  ITQ (Gong & Lazebnik): learned rotation to minimize binarization error
2011  PQ + ADC (Jégou, Douze, Schmid): sub-space k-means codebooks
2013  OPQ (Ge et al.): learned rotation before PQ
2015+ PQ fast-scan (André et al.; Faiss PQx4fs): SIMD 16-entry LUTs
2020  ScaNN anisotropic VQ (Guo et al.): score-aware loss
2023  LVQ (Aguerrebere et al.): per-vector scaled scalar quantization
2024  RaBitQ (Gao & Long, SIGMOD): random rotation + sign + unbiased estimator + bound
2024  Extended RaBitQ: B bits, ~2^−B error
2025  SymphonyQG, BBQ in Lucene, Milvus IVF_RABITQ, SAQ
2026  GPU IVF-RaBitQ (cuVS), Jasper, RaBitQ vs TurboQuant
```

The key turn: ITQ and OPQ *learn* a rotation to fit the data; RaBitQ deliberately picks a *random* one, trading a little average accuracy for a provable, data-independent error distribution.

## 13. Hands-on (≤30 min)

`rabitq_demo.py` in this folder (needs only numpy) implements the encoder and estimator in ~40 lines and measures bias and spread at D = 128, 256, 960, 1536 with ⟨o,q⟩ ≈ 0.83:

```
D=  128  <o_bar,o> mean=0.799  RaBitQ bias=-0.0005 std=0.0364  naive bias=-0.1672  std*sqrt(D)=0.41
D=  256  <o_bar,o> mean=0.798  RaBitQ bias=+0.0008 std=0.0258  naive bias=-0.1671  std*sqrt(D)=0.41
D=  960  <o_bar,o> mean=0.798  RaBitQ bias=+0.0002 std=0.0133  naive bias=-0.1680  std*sqrt(D)=0.41
D= 1536  <o_bar,o> mean=0.798  RaBitQ bias=+0.0003 std=0.0107  naive bias=-0.1678  std*sqrt(D)=0.42
```

Read it: ⟨ō,o⟩ sits at √(2/π) for every D; the RaBitQ estimator is unbiased; the naive (undivided) estimate is 0.83 × (0.8 − 1) ≈ −0.17 off; σ·√D is constant, i.e. σ ∝ 1/√D, matching the formula 0.75·√(1−0.83²) = 0.42.

Experiments to try:

1. Replace the random rotation with the identity and feed it sparse vectors (e.g. 10 non-zero coordinates). Watch the bias appear.
2. Quantize q' to B_q = 1, 2, 4, 8 bits and see where the error stops shrinking.
3. Plot recall@10 on a real dataset (e.g. 100k sentence embeddings) with a fixed rerank count vs bound-driven rerank.

## 14. Question ladder

1. **Mechanism.** What exactly is stored per vector at D = 960, and how big is it?

   <details><summary>Answer</summary>A 960-bit sign code (120 bytes) plus two floats: ‖o_r − c‖ and ⟨ō, o⟩. About 128 bytes vs 3,840 bytes in float32, ~30×. The rotation matrix and centroids are shared.</details>

2. **Mechanism.** How is Σ bitsᵢ·q̄ᵢ computed when the query has 4 bits per dimension?

   <details><summary>Answer</summary>Split q̄ into four D-bit planes. For each plane j, AND with the code, popcount, multiply by 2^j, and sum. Four AND+popcount passes over D bits; batched scans use 16-entry SIMD lookup tables instead.</details>

3. **Mechanism.** How does RaBitQ decide whether to rerank a candidate?

   <details><summary>Answer</summary>It turns the inner-product interval into a distance interval via the norm decomposition. If the lower end exceeds the current k-th best exact distance, the candidate cannot be in the top-k with high probability and is skipped; otherwise its full vector is checked.</details>

4. **Why.** Why a random rotation instead of a learned one (ITQ, OPQ)?

   <details><summary>Answer</summary>A uniform rotation makes the perpendicular part of ō point in a uniformly random direction, which makes the wobble zero-mean and gives a data-independent error distribution. A learned rotation may lower average error but forfeits the proof.</details>

5. **Why.** Why divide by the per-vector ⟨ō, o⟩ rather than a global 0.8?

   <details><summary>Answer</summary>⟨ō, o⟩ fluctuates around 0.798 by ~1/√D between vectors. Using a global constant leaves that fluctuation as extra error that is correlated with the vector, hurting ranking.</details>

6. **Why.** Why keep the query at 4 bits rather than 1?

   <details><summary>Answer</summary>Query memory is irrelevant (one vector). With B_q = Θ(log log D) the query-side rounding error is negligible next to the 1/√D term; binarizing both sides adds a second sketch's noise, like SimHash.</details>

7. **Why.** Why does the bound have √(D − 1) rather than √D?

   <details><summary>Answer</summary>The wobble lives in the D − 1 dimensions perpendicular to o: ō's perpendicular component is spread uniformly over them, and its projection on e₁ has variance ∝ 1/(D − 1).</details>

8. **Counterfactual.** What happens if you skip centering on the IVF centroid?

   <details><summary>Answer</summary>Embeddings share a big mean; without subtracting it, all normalized vectors point nearly the same way, their sign codes are almost identical and carry little information, and the norm terms blow up the distance error.</details>

9. **Counterfactual.** You deploy RaBitQ on D = 32 vectors. What do you see?

   <details><summary>Answer</summary>Half-width ≈ 1.425·√(1−⟨o,q⟩²)/√31 ≈ up to 0.26 on ⟨o,q⟩. Almost no candidate can be pruned, so nearly everything is reranked and the speedup disappears.</details>

10. **Counterfactual.** What if you swap the dense random rotation for a randomized Hadamard transform?

   <details><summary>Answer</summary>Cost drops from O(D²) to O(D log D) per vector or query, and empirically it behaves similarly, but the original proof assumes a Haar-uniform rotation; whether the same bound holds is studied (arXiv 2605.13810) but not settled in practice.</details>

11. **Adversarial.** If an attacker knows the rotation P, how could they make RaBitQ look bad?

   <details><summary>Answer</summary>Craft o and q so that q's perpendicular direction e₁ aligns with ō's tilt away from o; then ⟨ō, e₁⟩ is maximal and the error sits at the edge or beyond the interval. The guarantee is over random P, not over adversarial pairs for a fixed P.</details>

12. **Adversarial.** Which data makes the distance intervals widest even at high D?

   <details><summary>Answer</summary>Outliers far from their centroid and queries far from any centroid: the distance error is 2·‖o_r−c‖·‖q_r−c‖ times the inner-product error, so large norms inflate the interval and force reranks.</details>

13. **Adversarial.** Why can recall plateau even when every distance estimate is within its bound?

   <details><summary>Answer</summary>The bound only covers candidates that were scanned. IVF misses neighbors in unprobed clusters, graph search misses unvisited nodes; those errors are outside the quantizer's guarantee.</details>

14. **Connection.** How does RaBitQ relate to SimHash (sign random projections)?

   <details><summary>Answer</summary>Both take signs after a random projection. SimHash compares two sign sketches (Hamming → angle); RaBitQ keeps the query at 4 bits, uses an orthogonal rotation, and stores a per-vector correction, giving an unbiased inner-product estimate with tighter error.</details>

15. **Connection.** What does RaBitQ share with fast-scan PQ?

   <details><summary>Answer</summary>The hardware path: 4-bit nibbles, 16-entry lookup tables in SIMD registers, 32 codes per batch. The numbers in the tables differ: RaBitQ's sum query values where bits are set; PQ's hold sub-centroid distances.</details>

16. **Connection.** How is the 1/√D error related to the Johnson–Lindenstrauss lemma?

   <details><summary>Answer</summary>Both come from concentration of measure on the sphere: a random direction's projection on a fixed unit vector has standard deviation ~1/√D, so inner products are preserved up to ~1/√k with k random dimensions or bits.</details>

17. **Open.** Is Extended RaBitQ or SAQ better at 3–5 bits?

   <details><summary>Answer</summary>Unsettled. Extended RaBitQ claims asymptotic optimality; SAQ reports up to 80% lower error and 80× faster encoding. Both are self-reported, and I found no independent ANN-Benchmarks/BigANN comparison.</details>

18. **Open.** Can per-distance bounds become an end-to-end recall guarantee?

   <details><summary>Answer</summary>Not yet. You would need to bound IVF probing misses or graph traversal misses as well, which depend on data geometry, not just the quantizer.</details>


## 15. Go deeper next

1. **Extended RaBitQ and multi-bit quantization**: how the codeword search works for B > 1 and why error falls like 2^−B.
2. **Johnson–Lindenstrauss and concentration on the sphere**: the probability tool behind every 1/√D bound here.
3. **Graph indexes (HNSW / Vamana / DiskANN) with compressed distances**: how quantized scoring changes graph traversal and when it causes missed neighbors.

## Sources

### Papers
- Gao & Long, "RaBitQ: Quantizing High-Dimensional Vectors with a Theoretical Error Bound for Approximate Nearest Neighbor Search", SIGMOD 2024. [arXiv 2405.12497](https://arxiv.org/abs/2405.12497) (CC BY-NC-SA 4.0)
- Extended RaBitQ, [arXiv 2409.09913](https://arxiv.org/abs/2409.09913)
- SymphonyQG, SIGMOD 2025, [ACM](https://dl.acm.org/doi/10.1145/3709730)
- SAQ, [arXiv 2509.12086](https://arxiv.org/abs/2509.12086)
- Jasper, [arXiv 2601.07048](https://arxiv.org/abs/2601.07048)
- IVF-RaBitQ on GPU, [arXiv 2602.23999](https://arxiv.org/abs/2602.23999)
- RaBitQ vs TurboQuant, [arXiv 2604.19528](https://arxiv.org/abs/2604.19528)
- Quantization Meets Projection, [arXiv 2411.06158](https://arxiv.org/pdf/2411.06158)
- Randomized Hadamard provable quantization, [arXiv 2605.13810](https://arxiv.org/pdf/2605.13810)
- NVQ, [arXiv 2509.18471](https://arxiv.org/abs/2509.18471)
- Streaming quantization, [arXiv 2512.18335](https://arxiv.org/abs/2512.18335)
- Aguerrebere et al., LVQ, [PVLDB 16](https://www.vldb.org/pvldb/vol16/p3433-aguerrebere.pdf)
- Jégou, Douze, Schmid, Product Quantization for Nearest Neighbor Search, TPAMI 2011, [IEEE](https://ieeexplore.ieee.org/document/5432202)
- Guo et al., Accelerating Large-Scale Inference with Anisotropic Vector Quantization (ScaNN), [arXiv 1908.10396](https://arxiv.org/abs/1908.10396)

### Code and docs
- [RaBitQ-Library](https://github.com/VectorDB-NTU/RaBitQ-Library), [rabitqlib on PyPI](https://pypi.org/project/rabitqlib/)
- [Milvus IVF_RABITQ](https://milvus.io/docs/ivf-rabitq.md)
- [Faiss FastScan wiki](https://github.com/facebookresearch/faiss/wiki/Fast-accumulation-of-PQ-and-AQ-codes-(FastScan))
- [LanceDB quantization](https://docs.lancedb.com/indexing/quantization)
- [Elasticsearch dense_vector](https://elastic.co/guide/en/elasticsearch/reference/current/dense-vector.html)
- [Qdrant quantization](https://qdrant.tech/documentation/guides/quantization/)
- [Weaviate RQ](https://docs.weaviate.io/weaviate/configuration/compression/rq-compression)
- [ScaNN algorithms](https://github.com/google-research/google-research/blob/master/scann/docs/algorithms.md)

### Articles
- [Elastic: Better Binary Quantization](https://www.elastic.co/search-labs/blog/better-binary-quantization-lucene-elasticsearch)
- [Elastic: RaBitQ explainer](https://www.elastic.co/search-labs/blog/rabitq-explainer-101)
- [LanceDB: RaBitQ quantization](https://www.lancedb.com/blog/feature-rabitq-quantization)
- [Extended RaBitQ summary (author)](https://dev.to/gaoj0017/extended-rabitq-an-optimized-scalar-quantization-method-83m)
- [AWS: pgvector binary quantization](https://aws.amazon.com/blogs/database/scale-pgvector-with-binary-quantization-on-amazon-aurora-postgresql/)
