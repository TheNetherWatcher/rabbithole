# GPTQ: Optimal Brain Surgeon for 4-bit weights — Hessian Cholesky, error feedback, lazy batches

**Computer science · ML/AI · GPTQ second-order post-training weight quantization · hard** · 2026-10-31

GPTQ stores LLM weights in 3–4 bits by rounding one column at a time and **pushing each rounding error onto the columns not yet rounded**, weighted by the inverse of the layer's input covariance. One shared column order plus a **Cholesky factor computed once** makes it fast enough to quantize **OPT-175B in 4.2 GPU-hours**.

**Why it matters:** decode reads every weight per token, so 4× fewer bytes means 3–4.5× faster tokens and models that fit on one GPU; GPTQ's error-feedback loop is still inside most state-of-the-art low-bit methods.

Interactive version: [index.html](index.html)

## In everyday words — Round one, carry the leftover to the next
#### Explain it simply

A big AI language model is mostly a huge list of numbers called weights, billions of them. Each weight is normally stored with 16 bits of precision. That makes the model too big for one graphics card and slow to run, because every word it writes means reading every weight from memory. Storing each weight in 4 bits makes the model 4× smaller and 3–4× faster to run. The catch: 4 bits allow only 16 distinct values, so every weight has to be rounded to the nearest allowed value.

Rounding each number on its own sounds harmless, but the small errors add up. Many weights work as a team on the same input, and if they all round the same way, the team's answer drifts badly. GPTQ rounds the weights one at a time and, after each one, nudges the weights it hasn't rounded yet to make up for the error it just made. Think of a cashier with no small coins who rounds your first item up by 20 cents and then rounds the next item down so the total still comes out right.

#### Everyday example

Three friends split a bill, and the restaurant only takes payments in 50-cent steps. Ana owes $0.30, Ben owes $0.30, and Cleo is owed $0.10 back. Rounding each person separately, Ana pays $0.50 and Ben pays $0.50: the restaurant gets $1.00, when the group only owes $0.50 in total ($0.30 + $0.30 − $0.10). That is 50 cents too much.

Now do it in order and carry the leftover. Ana pays $0.50, which is 20 cents more than she owed. Ben's amount is reduced to make up for it: he now owes about $0.11, which rounds to $0. Cleo's small refund rounds to nothing. Total paid: $0.50, exactly what the group owes. Nobody solved anything hard. They just went one at a time and passed the leftover down the line.

GPTQ does exactly this, with two upgrades. It knows how strongly each pair of "friends" overlap (Ana's and Ben's shares turn out to be 90% the same), and so how much of the leftover each one should absorb. And it does this for a 4096 × 4096 table of weights at once, in minutes.

**Now the same thing, technically.**

## §1 · Prerequisites — Six things to know first
- **Linear layer**: output `Y = W X`, with `W` of shape d_row × d_col (e.g. 4096 × 4096) and `X` holding one column per token. A transformer block has 6–7 of these (Q, K, V, O, up, gate, down). [Vaswani et al. 2017](https://arxiv.org/abs/1706.03762)

- **Uniform quantization**: a b-bit grid has 2^b levels `scale·(q − zero)`, q ∈ {0…2^b−1}. Scale and zero are chosen per row or per group of g weights. [Gholami et al. survey](https://arxiv.org/abs/2103.13630)

- **Post-training quantization (PTQ)**: quantize a trained model with a little calibration data and no retraining, as opposed to quantization-aware training.

- **Weight-only vs weight+activation**: GPTQ is weight-only (W4A16): weights are stored in 4 bits and expanded back to FP16 just before the multiply.

- **Hessian**: the matrix of second derivatives of a loss. For a quadratic loss it fully describes how errors in different weights interact.

- **Decode is memory-bound**: at batch 1, generating a token reads every weight once and does ~2 FLOPs per weight, so time ≈ bytes / memory bandwidth. [GPTQ §6](https://arxiv.org/abs/2210.17323)

## §1b · Real-world context — Where it runs and what you actually touch
#### What it is, in one paragraph

GPTQ (Frantar, Ashkboos, Hoefler, Alistarh; ICLR 2023) is a post-training method that turns a trained LLM's 16-bit weights into 3- or 4-bit integers, one linear layer at a time. For each layer it feeds ~128 sample sequences through the model, builds the layer's input covariance (its Hessian), and then rounds the weight matrix column by column. After each column it updates the not-yet-rounded columns to cancel the error just introduced. It needs no gradients and no retraining, and it quantized OPT-175B in 4.2 hours on one A100.

#### Why it exists

- **Memory**: OPT-175B in FP16 is ~350 GB, five 80 GB A100s just to hold it. At 3 bits it fits on one. ([GPTQ](https://arxiv.org/abs/2210.17323))

- **Speed**: decode reads every weight per token, so fewer bytes means faster tokens: 230 → 71 ms per token on A100 (3.24×), 589 → 130 ms on A6000 (4.53×), batch 1, OPT-175B at 3 bits.

- **Before**: round-to-nearest (RTN, as in ZeroQuant / LLM.int8's weight path) was fine at 8 bits and mostly fine at 4 bits for big models, but broke at 4 bits on some models (OPT-66B: 9.34 → 110 perplexity) and collapsed at 3 bits everywhere. Accurate methods like OBQ or AdaRound needed ~1 hour for a ResNet-50 and did not scale to billions of weights.

#### Where it's used

**Hugging Face Transformers**`GPTQConfig` quantizes on load; backend is GPT-QModel (AutoGPTQ is archived as of Apr 2025).

**vLLM**Serves GPTQ checkpoints Volta → Hopper, plus Intel GPU and x86 CPU; Marlin kernels for INT4 on Ampere+.

**Marlin kernel**FP16×INT4 matmul from IST-DASLab, near-ideal ~3.9× speedup up to batch 16–32 at group 128.

**ExLlamaV2 / EXL2**Mixed 2–8-bit format "based on the same optimization method as GPTQ", bit width chosen per layer.

**Hub checkpoints**Thousands of `*-GPTQ` repos (4-bit, g128) ship pre-quantized models for consumer GPUs.

**Descendants**QuIP, QuIP#, QTIP and MR-GPTQ for FP4 all keep GPTQ's error-feedback rounding as the inner step.

#### How it's used

From the Transformers docs: quantize on load with a calibration dataset, then save or push the result.

```
from transformers import AutoModelForCausalLM, AutoTokenizer, GPTQConfig

tokenizer = AutoTokenizer.from_pretrained("facebook/opt-125m")
gptq_config = GPTQConfig(bits=4, dataset="c4", tokenizer=tokenizer)
quantized_model = AutoModelForCausalLM.from_pretrained(
    "facebook/opt-125m", device_map="auto", quantization_config=gptq_config)
```

Typical knobs: `bits=4`, group size 128, 128 calibration samples of 2048 tokens, damping 1% of the mean Hessian diagonal, and act-order (quantize columns by decreasing activation magnitude). The reference repo's CLI is `python llama.py MODEL c4 --wbits 4 --true-sequential --act-order`. Quantization takes ~5 minutes for opt-350m on a free Colab GPU and ~4 hours for 175B on an A100.

I verified `bits`, `dataset`, `tokenizer` and `backend="marlin"` in the docs. Other parameter names (`group_size`, `desc_act`, `damp_percent`) are widely used but I didn't confirm them against the API reference.

#### When to use it, and when not

**Use GPTQ when**- you serve on NVIDIA GPUs at small batch, where decode is memory-bound
- you need 3–4 bits and RTN loses too much
- you can afford minutes to hours of one-time calibration

**Pick something else when**- you serve big batches (compute-bound): FP8 W8A8 on Hopper/Ada is near-lossless and uses tensor cores
- you run on CPU or Apple silicon: GGUF k-quants (Q4_K_M ≈ 4.9 bits/weight)
- you need 2 bits: QuIP# or QTIP
- your target domain differs a lot from the calibration text (math, code): AWQ is less sensitive to calibration data

#### Who should care

ML infra and serving engineers choosing a checkpoint format; people running local models on 24 GB cards; researchers building on second-order compression (pruning with SparseGPT uses the same machinery).

## §2 · The one-liner — "Second-order rounding" hides five things
"GPTQ rounds weights to 4 bits, but compensates the error using second-order information."

True, and it hides five things:

- **The loss isn't the model's loss.** GPTQ minimizes each layer's own output error ‖WX − ŴX‖² on calibration inputs, one layer at a time. The model-level objective never appears. Why this proxy works, and when it doesn't, is §7 and §9.

- **The "Hessian" is just the input covariance.** For that layer loss, H = 2XXᵀ. It doesn't depend on the weights at all, which is what makes the whole scheme cheap.

- **The speed-up came from giving up something.** The predecessor (OBQ) chose the best weight to quantize next. GPTQ throws that away and goes left to right. That one change turns O(d_row·d_col³) into O(d_col³): ~4000× less work on a 4096-wide layer.

- **Numerics nearly killed it.** Updating H⁻¹ thousands of times makes it indefinite on models above a few billion parameters. The fix is a Cholesky factor computed once, plus 1% damping.

- **It does not make math faster.** The model still multiplies in FP16. The speed-up is purely from moving 4× fewer bytes, so it shrinks as batch size grows.

## §3 · The problem — Rounding alone collapses at 3 bits
> **9.34 → 110** — OPT-66B WikiText2 perplexity after plain 4-bit rounding

By 2022, open models had reached 175B parameters (OPT-175B, BLOOM-176B). In FP16 that is ~350 GB. Inference needed 5 × A100-80GB or 8 × A6000 just to hold the weights, and every generated token streamed all 350 GB through memory.

#### What existed

- **Round-to-nearest (RTN)**: snap each weight to its row's min-max grid. Cost: zero. At 8 bits fine (LLM.int8, ZeroQuant). At 4 bits it is erratic and at 3 bits it collapses (table below).

- **Accurate layer-wise PTQ** (AdaRound, BRECQ, OBQ): solve for the rounding that minimizes layer output error. Excellent on ResNets and BERT, but OBQ costs O(d_row·d_col³) per layer: about 1 hour for a ResNet-scale model (GPTQ does it in under a minute), and the cubic term makes billion-parameter layers impractical.

- **Quantization-aware training**: retrain with fake-quant ops. Out of reach at 175B for almost everyone.

#### How bad rounding gets (WikiText2 perplexity, lower is better)

| Model | FP16 | RTN 4-bit | GPTQ 4-bit | RTN 3-bit | GPTQ 3-bit |
|---|---|---|---|---|---|
| OPT-1.3B | 14.63 | 48.17 | 15.47 | 1.3e4 | 20.97 |
| OPT-66B | 9.34 | 110 | 9.55 | 6.1e3 | 14.16 |
| OPT-175B | 8.34 | 10.54 | 8.37 | 7.3e3 | 8.68 |
| BLOOM-176B | 8.11 | 8.37 | 8.21 | 571 | 8.64 |

Source: GPTQ Tables 3–5. 4-bit and 3-bit here use per-row grids (no groups).

The figures below plot the same thing across model sizes: RTN's dotted line spikes wherever a model has awkward weights; GPTQ hugs the FP16 line.

*[Figure: OPT family at 4 bits: round-to-nearest spikes on some sizes (110 at 66B), while GPTQ tracks the FP16 curve.]*
*[Figure: BLOOM family at 3 bits: RTN collapses everywhere; GPTQ stays close to FP16 at large sizes.]*

#### The constraint that shaped the design

Whatever replaced RTN had to (1) need no gradients or retraining, (2) run on one GPU in hours for 10^11 weights, and (3) beat RTN by a wide margin at 3–4 bits. OBQ met (1) and (3) but missed (2) by about three orders of magnitude.

## §4 · Mental model — Floyd–Steinberg dithering, for weights
#### The picture: error diffusion for weights

If you have seen Floyd–Steinberg dithering, you already know GPTQ. To print a grey photo with only black and white dots, you threshold one pixel, then spread its leftover error to the neighbours that haven't been processed yet. The image as a whole keeps its tone even though every dot is wrong.

GPTQ is the same: process weight columns left to right, round, push the error into the columns to the right. The difference is *which* neighbours get the error and how much. Dithering uses fixed weights (7/16, 3/16, 5/16, 1/16). GPTQ computes them from the data: a column gets error in proportion to how correlated its input feature is with the one just rounded, read off a row of the inverse Hessian.

#### Where the analogy breaks

- **The neighbourhood is global.** Dithering spreads to 4 pixels. GPTQ spreads to every remaining column, because any two input features can be correlated.

- **It's optimal for a known objective.** Each step is the exact least-squares fix (an OBS update) for the layer's output error, not a heuristic.

- **Order matters, but less than you'd think.** In dithering, scan order is cosmetic. In GPTQ, late columns have few neighbours left to absorb their error. That's why act-order (quantize high-activation columns first) helps on outlier-heavy models.

- **"Perceived tone" is only a proxy.** Dithering is judged by eye. GPTQ is judged by layer output error on 128 calibration sequences, which is not the same as the model behaving the same (§9).

## §5 · Mechanism, traced — Three weights, one grid, two answers
#### Setup: one layer, as GPTQ sees it

GPTQ walks the model one transformer block at a time. For block ℓ it runs the 128 calibration sequences (2048 tokens each, from C4) through the *already-quantized* blocks 1…ℓ−1, captures the inputs X to each linear layer in block ℓ, and quantizes those layers. Then it moves on. Peak memory is one block plus its activations, which is how 175B fits on one 80 GB GPU.

For one linear layer with weight W (d_row × d_col) and inputs X (d_col × N tokens):

```
H    = 2·X·Xᵀ                          # d_col × d_col, same for every row of W
H   += 0.01 · mean(diag(H)) · I         # damping
U    = cholesky(inverse(H)).T           # upper triangular, computed once
for each block of 128 columns:
    for each column j in the block:
        q      = quant(W[:, j])         # round the whole column (all rows at once)
        err    = (W[:, j] - q) / U[j, j]
        W[:, j+1:block_end] -= err ⊗ U[j, j+1:block_end]   # fix the rest of the block now
        save err
    W[:, block_end:] -= Err_block · U[block, block_end:]   # one big update for everything to the right
```

*[Figure: The inner loop: build and factor the damped Hessian once, then quantize, scale the error, and fold it into the remaining columns.]*

#### Traced: one row, three weights

Take a tiny row w = [0.30, 0.30, −0.10] on a grid with step 0.5 (levels …, −0.5, 0, 0.5, …). Inputs 1 and 2 are 90% correlated, input 3 weakly correlated with both. The normalized Hessian and the factor GPTQ precomputes:

```
H = [[1.0, 0.9, 0.3],          U = chol(H⁻¹)ᵀ = [[2.320, -2.155,  0.166],
     [0.9, 1.0, 0.4],                           [0.000,  1.091, -0.436],
     [0.3, 0.4, 1.0]]                           [0.000,  0.000,  1.000]]
```

Layer output error for a choice ŵ is (w − ŵ)ᵀ H (w − ŵ). Step through it:

*(Interactive step-through in index.html.)*

Numbers from `trace_example.py` in this folder.

#### What happens in a real layer

The same loop runs on whole columns: `W[:, j]` has 4096 entries (one per output row), so "quantize column j" is a vector round and "update the rest" is a rank-1 update of a 4096 × (remaining) matrix. The paper's Figure 2 draws exactly this: the Cholesky factor of H⁻¹ on the left, the current block of 128 columns in the middle, and the columns to the right that receive the lazy update.

*[Figure: The real-layer version of the trace: the Cholesky factor of H⁻¹ (left) supplies the update row for the column being quantized inside the current block (right).]*

#### Grouping and act-order inside the loop

- **Groups**: with group size g = 128, each run of 128 input columns gets its own scale and zero per row. GPTQ computes them *when it reaches the group*, from the already-updated weights, so the grid fits the compensated values. Cost: ~0.15 extra bits per weight at g128 (FP16 scale + zero per 128 weights).

- **Act-order** (repo flag `--act-order`, not in the paper): permute columns by decreasing diag(H), i.e. input activation energy, before the loop and un-permute after. Big-activation columns get quantized first, while many columns remain to absorb their error. The repo reports it "dramatically improves accuracy on the OPT-66B outlier model." With groups it stores a `g_idx` map from column to group, which some kernels handle more slowly.

## §6 · The math — One Lagrange multiplier, one Cholesky factor
#### 1 · The layer objective and its Hessian

Symbols: W ∈ ℝ^d_row×d_col weights, X ∈ ℝ^d_col×N calibration inputs (N tokens), Ŵ the quantized weights. GPTQ solves

> `argmin_Ŵ ‖WX − ŴX‖²_F = Σ_rows r (w_r − ŵ_r) XXᵀ (w_r − ŵ_r)ᵀ`  
> → in plain terms: the loss splits into one independent quadratic per output row, and every row uses the same matrix XXᵀ.

Write δ = ŵ − w for one row. Its loss is δ XXᵀ δᵀ = ½ δ H δᵀ with

> `H = 2 X Xᵀ`  
> → in plain terms: the Hessian is just (twice) the covariance of the layer's inputs. It never involves the weights, so it is computed once per layer.

Why quadratic and not something fancier: the layer is linear, so the error is exactly quadratic in δ. There's no Taylor approximation at the layer level. The approximation lives one level up: assuming layer-wise output error is a good proxy for model loss.

#### 2 · The OBS step: quantize one weight, fix the others

Force weight q onto its grid point quant(w_q), i.e. δ_q = quant(w_q) − w_q, and let all other weights move freely. Minimize ½ δHδᵀ subject to e_qᵀδ = quant(w_q) − w_q. Lagrangian: ½ δHδᵀ + λ(e_qᵀδ − (quant(w_q) − w_q)). Setting the gradient to zero gives Hδ = −λe_q, so δ = −λH⁻¹e_q. The constraint fixes λ:

> `δ = − (w_q − quant(w_q)) / [H⁻¹]_qq · H⁻¹_:,q`  
> → in plain terms: move every other weight along column q of the inverse Hessian, scaled by the rounding error. Weights whose inputs correlate with input q move the most.

> `ΔL = (w_q − quant(w_q))² / (2 [H⁻¹]_qq)`  
> → in plain terms: the loss you can't avoid after rounding weight q. A large [H⁻¹]_qq means the other weights can easily stand in for q, so its error is cheap.

This is Hassibi & Stork's Optimal Brain Surgeon (1992) with "set to 0" replaced by "set to grid point". OBQ (Frantar, Singh, Alistarh 2022) applies it greedily: always quantize the weight with the smallest ΔL next.

#### 3 · Removing a weight from H⁻¹ without re-inverting

After weight q is fixed, the remaining problem needs the inverse Hessian of the other weights. One Gaussian-elimination step gets it in Θ(d_col²):

> `H⁻¹_−q = ( H⁻¹ − H⁻¹_:,q H⁻¹_q,: / [H⁻¹]_qq )_−q`  
> → in plain terms: a rank-1 correction (a Schur complement). It's exact, not an approximation.

OBQ does d_col of these per row, each Θ(d_col²), for d_row rows: **O(d_row·d_col³)**. Rows choose different greedy orders, so each row needs its own copy of H⁻¹.

#### 4 · GPTQ's three changes

**(a) One fixed order.** Quantize columns 1, 2, …, d_col in every row. Now the set of unquantized weights is the same for every row at every step, so there is *one* sequence of inverses H⁻¹_F shared by all rows. Cost: d_col updates × Θ(d_col²) once, plus applying each column's update to all rows:

> `O(d_row·d_col³) → O(max{d_row·d_col², d_col³})`  
> → in plain terms: for a 4096 × 4096 layer that is ~4096× less work. The paper argues the greedy order bought little on large layers, because greedy just postpones the high-error weights until few weights remain to absorb them.

**(b) Cholesky instead of repeated updates.** Applying formula 3 thousands of times in FP32 accumulates error, and H⁻¹_F can become indefinite (negative diagonal → wrong-sign updates). The paper says this "almost certainly occurs for at least a few layers" in models above a few billion parameters. The fix uses one observation: when quantizing column j, the algorithm only reads *row j* of H⁻¹_F, from the diagonal rightwards. Write H⁻¹ = UᵀU (Cholesky, U upper-triangular). Then

> `[H⁻¹_Fj]_j, j: = U_jj · U_j, j:`  
> → in plain terms: row j of U, scaled by its diagonal, is exactly what all those sequential eliminations would have produced. Compute U once with a stable routine and read it off.

Substituting into step 2's update gives the loop's two lines: e = (w_j − q_j) / U_jj, then w_>j −= e · U_j,>j. Damping λ = 1% of mean diag(H) added before inverting keeps the factorization well-defined when some inputs are (near) constant or perfectly correlated.

**(c) Lazy batch updates.** Each column's update touches the whole remaining matrix but does very few FLOPs per byte, so it is memory-bound. GPTQ applies updates eagerly only inside a block of B = 128 columns, collects the block's errors E (d_row × 128), and then does one matrix multiply for everything to the right:

> `W_:, >block −= E · U_block, >block`  
> → in plain terms: same arithmetic, but as one GEMM instead of 128 rank-1 updates. The paper reports about an order of magnitude speed-up on very large models.

#### 5 · The quantizer and group overhead

> `quant(x) = s · (clamp(⌊x/s⌉ + z, 0, 2^b − 1) − z),   s = (max − min)/(2^b − 1),   z = ⌊−min/s⌉`  
> → in plain terms: an asymmetric min-max grid per row (or per group). Groups of g weights each store an FP16 scale and a b-bit zero, about (16 + b)/g extra bits per weight: (16 + 4)/128 ≈ 0.16 at g128, matching the paper's ~0.15. Storing the zero in FP16 too, as some formats do, makes it 0.25.

## §7 · Why it works — Correlated inputs leave slack to hide errors in
#### The core insight

Rounding errors only matter through the layer's output, and the output only sees the weights through XXᵀ. When input features are correlated, many different weight vectors give nearly the same output. So there's slack: an error in one weight can be cancelled by moving others along the directions the inputs can't tell apart. RTN ignores that slack. GPTQ uses it greedily, one column at a time, with the exact least-squares correction.

The corollary is testable: **if the inputs are uncorrelated, GPTQ can't beat RTN**. With diagonal H, H⁻¹_:,q is zero off the diagonal, so the update moves nothing. The toy in §13 shows it: 5.2× lower output error than RTN with correlated inputs, 1.1× with independent ones.

#### Why the shortcuts don't cost accuracy

- **Fixed order**: greedy OBQ picks easy weights first, so the hardest weights come last, when almost nothing is left to absorb their error. On big layers the two effects roughly cancel. The paper's OBQ vs GPTQ comparison on small models (BERT, OPT-125M) shows close results.

- **Layer-wise proxy**: the method processes block ℓ using inputs from the already-quantized blocks before it, so each layer partly corrects for upstream error. The proxy is good enough at 4 bits on large models (+0.03 perplexity on OPT-175B) and noticeably worse at 3 bits on small ones.

- **Big models are easier**: wider layers mean more columns to share each error, and more redundancy in the inputs. That's why the 3-bit gap shrinks from +6.3 perplexity at OPT-1.3B to +0.34 at OPT-175B.

#### Ablation: remove each piece

| Remove | What breaks |
|---|---|
| Error feedback (update other weights) | You get RTN: OPT-175B 3-bit goes from 8.68 to ~7,300 perplexity. |
| Shared column order | Back to OBQ: per-row inverses, O(d_row·d_col³), infeasible at 175B. |
| Cholesky reformulation | Repeated Schur updates drift; H⁻¹ goes indefinite in some layers of multi-billion models, producing wrong-sign updates and blown-up weights. |
| Damping | Dead or duplicate input features make H singular; Cholesky fails or gives huge corrections. |
| Lazy batching | Same answer, ~10× slower on big models (memory-bound rank-1 updates). |
| Sequential block-by-block inputs | Each layer optimizes against inputs the quantized model will never see; errors compound across 96 layers. |

## §8 · Knobs & alternatives — Bits, group size, act-order, damping, calibration
#### The knobs

| Knob | Typical | Tradeoff |
|---|---|---|
| Bits | 4 (3 for big models) | 4-bit is near-lossless on large models; 3-bit costs 0.3–6 perplexity depending on size; 2-bit needs groups and still loses a lot. |
| Group size g | 128 | Smaller groups adapt the grid locally. OPT-175B 3-bit WikiText2: 8.68 (per-row) → 8.45 (g128); g1024 already gets most of it. Costs ~0.15 bits/weight at g128. |
| Act-order | on for outlier-heavy models | Big accuracy gains on some models (OPT-66B per the repo); with groups it needs a `g_idx` table, which some kernels read slower. |
| Damping | 1% of mean diag(H) | Too low: numerical failure. Too high: H looks diagonal and GPTQ degrades toward RTN. No published sensitivity study found. |
| Calibration set | 128 × 2048 tokens of C4 | Domain matters for GPTQ more than for AWQ or SmoothQuant (§9). |
| Symmetric vs asymmetric | asymmetric | Asymmetric fits skewed rows better; symmetric is cheaper to dequantize. |
| Block size B | 128 | Pure performance knob: same result, bigger B = fewer memory passes until GPU caches overflow. |

The paper's group-size ablation, on medium OPT models at 4 bits:

*[Figure: Smaller groups help medium OPT models at 4 bits; most of the gain arrives by g128.]*

#### Alternatives

- **RTN**: free, calibration-free, fine at 8 bits and for very large models at 4 bits. The baseline everything is compared to.

- **AWQ** (Lin et al., MLSys 2024 best paper): no error feedback. Find the ~1% of input channels with large activations, scale those weight columns up before rounding (and the activations down), then round to nearest. Cheaper, less sensitive to calibration domain, very fast kernels. Similar quality to GPTQ at 4 bits; QuIP# reports AWQ at 24.0 perplexity on Llama-2-7B at 3 bits, where it struggles.

- **SmoothQuant**: migrates activation outliers into weights for W8A8 (not weight-only). OPT-175B naive W8A8 averages 32.3% vs SmoothQuant 71.1% (FP16 71.6%).

- **GGUF k-quants** (llama.cpp): super-blocks of 256 with nested scales, optional importance matrix from calibration data; RTN-like search, no OBS feedback. ~4.9 bits/weight for Q4_K_M.

- **Incoherence + vector codebooks** (QuIP#, QTIP): rotate weights with random Hadamard transforms, then quantize groups of 8+ weights jointly, still with GPTQ-style feedback (LDLQ). Best at 2 bits.

- **FP8 / FP4 formats**: hardware-native on Hopper/Blackwell; FP8 W8A8 is near-lossless and helps at large batch, where weight-only INT4 doesn't.

**Why GPTQ won its moment**: it was the first method that was both accurate at 3–4 bits and fast enough to run on 175B models on one GPU, and it came with open code and kernels. Rotations and better codebooks have since beaten it at low bit widths, but most of them keep its error-feedback loop inside.

## §9 · Where it breaks — Outliers, small models, and calibration overfitting
#### Outlier features

Past ~6.7B parameters, transformers develop a handful of hidden dimensions with activations 10–100× larger than the rest, present in most layers and most tokens (Dettmers et al., LLM.int8()). For weight-only quantization they make H extremely skewed: a few columns dominate the output error, and a per-row min-max grid wastes levels. The figure shows outliers emerging as models get better (lower C4 perplexity):

*[Figure: Outlier features spread to all layers and most tokens as models get better (lower C4 perplexity), which is what skews the Hessian for weight quantization.]*

GPTQ copes better than RTN, since error from outlier columns gets pushed to other columns, but act-order and groups exist largely because of this. Rotation methods (QuIP#, QuaRot, SpinQuant) attack it head-on by spreading outliers across all dimensions.

#### Small models and low bits

3-bit GPTQ on OPT-125M: 27.65 → 53.85 perplexity; OPT-1.3B: 14.63 → 20.97. A 2025 study of Qwen3 reports bigger losses than older model families at the same bit width (e.g. Qwen3-8B C4 perplexity 10.4 → 23.8 with 3-bit AWQ g128), consistent with the idea that models trained on more tokens use their precision more fully. *Flag: from a single study.*

#### Calibration overfitting

GPTQ fits the layer to 128 sequences of calibration text. "Quantization Hurts Reasoning?" (COLM 2025) found the calibration domain affects GPTQ but barely affects other methods: on DeepSeek-R1-Distill-Qwen-1.5B at 3 bits (g128), GPTQ averaged **28.3** with WikiText2 calibration and **38.1** with math calibration (BF16: 48.7). AWQ moved only +1.8. On BLOOM-7B, calibrating on one dataset improved perplexity there and worsened it elsewhere (arXiv 2309.02784). The more exact the fit, the more it fits whatever you gave it.

#### Perplexity hides capability loss

- The same reasoning study: 3-bit GPTQ on the 8B Llama distill drops AIME-120 from 33.3 to 23.3 and GPQA-Diamond from 49.5 to 39.1. 4-bit losses were much smaller, roughly −0.4 to −3.9 points.

- Instruction following and hallucination detection degrade before perplexity shows it (Lee et al., IJCAI 2025, arXiv 2409.11055); in that study AWQ degraded less than GPTQ and FP8 was most robust.

- Trust benchmarks: 4-bit preserved trustworthiness on 13B Llama-2 / Vicuna; 3-bit caused significant drops (Hong et al., "Decoding Compressed Trust", 2024).

#### Numerical failure

Without Cholesky and damping, H⁻¹ goes indefinite in some layers of multi-billion models. Layers with dead inputs (all-zero features in X) make H singular. Implementations zero those columns or rely on damping; a too-small calibration set (N < d_col) guarantees a rank-deficient H.

#### Misconceptions

**"GPTQ makes inference compute faster."** No. Weights are expanded to FP16 before the multiply; the paper notes there's no FP16×INT4 hardware path. The win is bytes moved, which matters at small batch. At large batch the matmul becomes compute-bound and the dequant work can make W4A16 slower than FP16.

**"Same perplexity means same model."** Perplexity on WikiText2 is an average over easy tokens; reasoning chains, code and long contexts fail first.

**"GPTQ is optimal."** Each step is optimal given the earlier choices, and the overall result is a greedy approximation of an NP-hard integer least-squares problem. Better solvers exist (§11).

**Gotcha:** act-order + groups without static grouping makes kernels read scales through `g_idx` indirection; some backends silently fall back to slower paths.

## §10 · In the wild — int32-packed nibbles, g_idx and Marlin
#### Storage format (AutoGPTQ / GPT-QModel convention)

The paper doesn't specify a file format. The de facto one comes from AutoGPTQ's CUDA layer, now carried by GPT-QModel and read by vLLM and Transformers:

| Tensor | dtype | Shape | Meaning |
|---|---|---|---|
| `qweight` | int32 | (in/32·bits, out) | 8 × 4-bit values per int32, packed along the input dim, first value in the low bits |
| `scales` | fp16 | (⌈in/g⌉, out) | one scale per group per output |
| `qzeros` | int32 | (⌈in/g⌉, out/32·bits) | packed zero points, stored minus 1 (a long-standing quirk; unpacker adds 1 back) |
| `g_idx` | int32 | (in,) | input column → group; non-trivial when act-order permuted the columns |

Dequantize: `w = scales[g] · (q − zeros[g])`. 3-bit values straddle int32 boundaries, one reason 3-bit kernels are rare.

#### Kernels: where the speed actually comes from

A W4A16 kernel loads packed int4 weights from HBM, expands them to FP16 in registers, and feeds tensor cores. At batch 1 the time is set by bytes read:

*[Figure: Why weight-only quantization speeds up decode: per-token latency at batch 1 is bounded by weight bytes ÷ memory bandwidth.]*

- **Marlin** (IST-DASLab, Apache-2.0): FP16×INT4, near-ideal ~4× up to batch 16–32; best case 3.87× on A10 at g128. Needs compute capability ≥ 8.0; not tuned for Hopper. Transformers selects it with `backend="marlin"`; vLLM uses Marlin variants for GPTQ, AWQ, FP8 and FP4.

- **ExLlamaV2** (MIT, archived; successor ExLlamaV3): runs GPTQ checkpoints and its own EXL2, which uses the GPTQ procedure but picks 2–8 bits per layer to hit an average bit budget.

- **Paper's own kernel**: 3-bit OPT-175B at batch 1: A100 230 → 71 ms/token, A6000 589 → 130 ms/token.

#### How implementations deviate from the paper

- **Act-order** is in every implementation but not in the paper.

- **True-sequential** (`--true-sequential`): quantize Q/K/V, then feed their quantized outputs to compute inputs for O, then MLP, rather than all layers of a block from the same unquantized inputs.

- **Static groups**: compute group scales up front (before the permutation) so act-order checkpoints keep a trivial `g_idx` and fast kernels.

- **Asymmetric by default** in GPT-QModel; many early Hub checkpoints are symmetric.

- **Calibration data**: libraries let you pass your own strings; many users still default to C4 or WikiText2.

#### Ecosystem position

vLLM's support matrix: GPTQ runs Volta → Hopper plus Intel GPU and x86 CPU; AWQ Turing → Hopper; GGUF Volta → Hopper and AMD; FP8 W8A8 Ada, Hopper and AMD only. Local inference on CPUs and Macs is dominated by GGUF; GPU serving at 4 bits splits between GPTQ and AWQ checkpoints, both usually executed by Marlin-family kernels.

## §11 · Frontier — Rotate first, round jointly, keep the feedback
Since 2023 the frontier moved below 4 bits, and the main lesson is that **GPTQ's rounding loop survived; its inputs changed**. Rotate the weights first, quantize several weights jointly instead of one scalar at a time, and keep error feedback inside.

| Work | Contribution | Headline number |
|---|---|---|
| [AWQ](https://arxiv.org/abs/2306.00978) MLSys 2024 (best paper) | Protect ~1% salient channels by scaling, chosen from activation statistics; no reconstruction | W4A16 kernels + TinyChat; Llama-2-7B 4-bit 6.15 vs FP16 5.47 (ctx 2048, as reported in QuIP#) |
| [QuIP](https://arxiv.org/abs/2307.13304) NeurIPS 2023 | Incoherence processing (random orthogonal rotations) + LDLQ, which it shows is equivalent to GPTQ's rounding | Llama-2-70B 2-bit: 6.33 vs OPTQ 123.9 (FP16 3.32) |
| [QuIP#](https://arxiv.org/abs/2402.04396) ICML 2024 | Randomized Hadamard transform + E8 lattice codebook (8 weights jointly) + fine-tuning | Llama-2-70B 2-bit: 3.91 (FP16 3.12), ctx 4096 |
| [QTIP](https://arxiv.org/abs/2406.11235) NeurIPS 2024 | Trellis-coded quantization in >100 dimensions, decoded in ~2 instructions per weight | Llama-2-70B 2-bit 3.78, 3-bit 3.26 |
| [SpinQuant](https://arxiv.org/abs/2405.16406) ICLR 2025 | Learns the rotations (Cayley SGD) instead of drawing them at random | Llama-2-7B W4A4KV4: 2.9-point zero-shot gap; random rotations vary by up to 13 points |
| [MR-GPTQ](https://arxiv.org/abs/2509.23202) ICLR 2026 | GPTQ adapted to microscaled FP4 formats (MXFP4 / NVFP4) | Narrows the MXFP4 gap toward NVFP4 *(abstract-level claim)* |

#### Dissected: QuIP → QuIP#, incoherence

**Problem.** GPTQ-style rounding works badly when a few weights or a few Hessian directions are huge: the grid scale is set by outliers and the error lands where it hurts. **Mechanism.** Multiply W on both sides by random orthogonal matrices (U W Vᵀ) and transform H to match. The layer output is unchanged in exact arithmetic, but now every weight is a mix of many, so magnitudes are roughly Gaussian and no direction dominates ("incoherence"). QuIP proved its LDLQ rounding is the same as GPTQ's loop, then added the rotations; QuIP# replaced the Kronecker rotations with a fast randomized Hadamard transform (O(n log n)) and rounded groups of 8 weights to the E8 lattice, the densest packing in 8 dimensions.

*[Figure: QuIP#'s pipeline: randomized Hadamard incoherence, then E8-lattice rounding with GPTQ-style feedback, then fine-tuning.]*

Why lattices: once weights are near-Gaussian, the question is which codebook minimizes MSE per bit. The paper's comparison shows E8-based codebooks beat scalar grids at the same rate:

*[Figure: MSE of quantizing a Gaussian at each bitrate: E8-based codebooks beat scalar and lower-dimensional codebooks.]*

**Limits.** The inverse transforms run at inference time (a Hadamard per layer), and the authors call their fine-tuning "almost certainly not optimal".

#### Dissected: QTIP, trellis codes

**Problem.** Vector quantization gets better with dimension, but a codebook for d dimensions at 2 bits per weight has 2^2d entries: E8 at 2 bits is already 65,536 entries. **Mechanism.** Trellis-coded quantization (from communications) represents a long sequence of weights as a walk through a small state machine; each step emits one value and shifts in k new bits. Viterbi search finds the best walk, giving effective dimension in the hundreds at linear cost. QTIP's "bitshift trellis" makes each state's value computable from its index with a few instructions (no lookup table), so decode stays fast on GPUs.

*[Figure: A tiny bitshift trellis: each state can step only to states that share its low bits, so a walk encodes a long weight sequence with a few bits per step.]*

On Llama-2 it pulls 2-bit models close to the FP16 curve at equal memory:

*[Figure: Llama-2 perplexity vs total model size: QTIP 2-bit nearly lands on the FP16-at-equal-size line, ahead of QuIP# and AQLM.]*

**Limits** (from the paper): the pure lookup variant needs a 32 KB table, too large for GPU L1; the computed codes can't be fine-tuned; Hessian-based rounding underperformed on Llama 3.

#### Where the action moved

- **Hardware formats**: Blackwell's NVFP4 and OCP MXFP4 put 4-bit floats with block scales into tensor cores, so W4A4 can speed up compute, not just memory. A 2026 benchmark (arXiv 2601.09555) reports 8-bit MXFP essentially lossless and 4-bit still noticeably lossy *(snippet-level)*.

- **KV-cache quantization** for long contexts (KVQuant, rotation-based KV methods): weight memory is solved enough that cache memory now dominates at long context.

- **Evaluation**: the reasoning and calibration studies in §9 shifted the question from "what perplexity?" to "what breaks on hard tasks?"

Comparisons across papers use different context lengths (2048 vs 4096) and setups; e.g. AQLM on Llama-2-7B 2-bit is 6.93 in QuIP# and 6.64 in QTIP. Compare within a table, not across.

## §11b · Open problems — What nobody has settled
- **Is second-order rounding still worth it?** GPTQ crushes RTN on raw weights. But after good rotations, RTN gets much closer: QuaRot reports lossless 6- and 8-bit Llama-2 with plain RTN and no calibration, and OptRot (arXiv 2512.24124) argues that suitably transformed weights can occasionally make RTN beat GPTQ. Since most rotation papers use GPTQ as the final quantizer, rotation and rounding gains aren't cleanly separated. Hard because the two interact: rotations change H, which changes what feedback can do.

- **Calibration when you don't know the domain.** GPTQ's exact fit makes it sensitive to calibration text (28.3 → 38.1 on a reasoning model just by switching to math data). Mixed or self-generated calibration helps in some studies; there's no principled recipe. Hard because the "right" distribution is whatever users will send.

- **Better proxies than layer-wise MSE.** The objective ignores how errors propagate through attention and nonlinearities. Block-wise reconstruction and end-to-end fine-tuning (QuIP#, AQLM, PV-tuning) help but cost much more. No cheap objective is known to track downstream capability.

- **What breaks first, and how to measure it.** Conflicting results on whether quantized reasoning models produce longer outputs: "Quantization Hurts Reasoning?" says so in its body but not its abstract; a June 2026 preprint reports token inflation at INT3/INT4. I found no study of weight-only GPTQ/AWQ on long-context benchmarks like RULER.

- **Why outliers exist.** SmoothQuant and LLM.int8() document outlier channels; their cause (attention sinks, normalization, optimizer effects) is still debated, and quantization methods treat them as given.

- **Sub-3-bit without fine-tuning.** QTIP reaches 2-bit quality close to FP16 at equal memory on Llama-2, but on Llama 3 Hessian-based rounding did worse than expected. Whether newer, more heavily trained models are fundamentally less compressible is open.

## §12 · Lineage — Optimal Brain Surgeon (1992) → GPTQ → QTIP
```
1990  Optimal Brain Damage (LeCun et al.)     prune by diagonal Hessian saliency
1992  Optimal Brain Surgeon (Hassibi, Stork)  full inverse Hessian; prune 1 weight, update the rest
 ...  Floyd–Steinberg dithering (1976)        same error-diffusion idea, in images
2020  AdaRound (Nagel et al.)                 learn up/down rounding per weight, layer-wise
2021  BRECQ                                    block-wise reconstruction
2022  OBQ / Optimal Brain Compression          OBS for quantization, greedy per row, O(d_row·d_col³)
2022  LLM.int8(), ZeroQuant                    8-bit LLMs; outlier features; RTN baselines
2022  GPTQ (ICLR 2023)                         fixed order + Cholesky + lazy batches → 175B in 4 h
2023  SparseGPT                                same machinery for 50% pruning
2023  AWQ, SmoothQuant                         activation-aware scaling instead of feedback
2023  QuIP                                     incoherence rotations; LDLQ ≡ GPTQ rounding
2024  QuIP#, AQLM, QuaRot, QTIP, SpinQuant     Hadamard / learned rotations, vector & trellis codes
2025+ MR-GPTQ, NVFP4/MXFP4                      GPTQ adapted to hardware 4-bit floats
```

The through-line: a quadratic model of the loss, one weight fixed at a time, and the rest re-solved in closed form. GPTQ made it scale by sharing work across rows; its successors made the thing being rounded easier to round.

## §13 · Hands-on — GPTQ in 70 lines of numpy
Run GPTQ's Algorithm 1 on one synthetic layer in under a second, numpy only. The script is in this dive folder as `gptq_toy.py`.

```
python3 gptq_toy.py
# 4-bit  RTN rel. output error 0.0146   GPTQ 0.0028   ratio 5.2x
# 3-bit  RTN rel. output error 0.0647   GPTQ 0.0138   ratio 4.7x

python3 gptq_toy.py --corr 0.0
# 4-bit  RTN rel. output error 0.0146   GPTQ 0.0138   ratio 1.1x
# 3-bit  RTN rel. output error 0.0641   GPTQ 0.0603   ratio 1.1x
```

What it does: a 256 × 512 layer, 4096 calibration tokens whose features follow an AR(1) process with correlation `--corr`, plus 4 outlier channels scaled 20×. It quantizes with per-row min-max grids, once by RTN and once with damped-Hessian Cholesky feedback and 128-column lazy blocks, and reports relative output error ‖(W − Q)X‖² / ‖WX‖².

#### Things to try

- **Correlation is the fuel.** Sweep `--corr 0 0.5 0.9 0.99`. The GPTQ/RTN ratio grows with correlation; at 0 the inverse Hessian is diagonal and the update moves nothing.

- **Damping.** Change `damp=0.01` to 1e-6 and to 1.0 in `gptq()`. Large damping makes H look diagonal and GPTQ drifts toward RTN.

- **Calibration overfitting.** Compute the error on a second, freshly drawn X with a different `--seed` (or a different `--corr`) than the one used to build H. The gap is the toy version of §9's calibration problem.

- **Act-order.** Permute columns by decreasing `diag(H)` before the loop and un-permute after. The outlier channels move to the front; compare.

- **The 3-weight trace.** `python3 trace_example.py` prints every intermediate value of §5's example and checks it against brute force.

## §14 · Question ladder — Test yourself

#### Mechanism

- Why is the Hessian of GPTQ's layer objective the same for every row of W?
  <details><summary>Answer</summary>The loss is ‖WX − ŴX‖², which splits into one quadratic per row, (w−ŵ) XXᵀ (w−ŵ)ᵀ. The matrix XXᵀ depends only on the inputs, not on the row or the weights, so H = 2XXᵀ is shared.</details>
- In the 3-weight trace, why does w₂ move from 0.30 to 0.114 after w₁ is rounded?
  <details><summary>Answer</summary>w₁ was rounded up by 0.2. Inputs 1 and 2 are 90% correlated, so lowering w₂ cancels most of that extra output. The amount is −e·U₁₂ = −(−0.086)(−2.155) = −0.186.</details>
- What does the lazy batch update change: the result, the FLOPs, or the memory traffic?
  <details><summary>Answer</summary>Only memory traffic. The arithmetic is identical, but 128 rank-1 updates of the remaining matrix become one GEMM, which reads the big matrix once instead of 128 times.</details>
- How does GPTQ fit 175B into one 80 GB GPU while quantizing?
  <details><summary>Answer</summary>It processes one transformer block at a time: run calibration data through already-quantized blocks, capture this block's layer inputs, build each layer's H, quantize, move on. Only one block and its activations are resident.</details>

#### Why

- Why is a large [H⁻¹]_qq good news for weight q?
  <details><summary>Answer</summary>ΔL = (w_q − quant(w_q))² / (2[H⁻¹]_qq). Large [H⁻¹]_qq means the input to q is well explained by other inputs, so other weights can stand in for q and its rounding error is cheap.</details>
- Why does GPTQ use one left-to-right order instead of OBQ's greedy order?
  <details><summary>Answer</summary>A shared order means the unquantized set is the same for all rows at every step, so a single sequence of inverse Hessians serves the whole matrix. That cuts cost by about d_row. Accuracy loss is small because greedy postpones hard weights until few others remain to absorb them.</details>
- Why does GPTQ need a Cholesky factor rather than just applying the rank-1 inverse updates?
  <details><summary>Answer</summary>Thousands of sequential Schur updates accumulate floating-point error and can make H⁻¹ indefinite on multi-billion-parameter layers. The algorithm only ever reads row j of the current H⁻¹ from the diagonal on, which equals U_jj·U_{j,j:} for U = chol(H⁻¹)ᵀ, computed once stably.</details>
- Why does GPTQ speed up decode but not large-batch prefill?
  <details><summary>Answer</summary>At batch 1, time is set by reading weights (≈2 FLOPs per weight), so 4× fewer bytes ≈ 3–4× faster. At large batch the matmul is compute-bound, and weights are still multiplied in FP16 after dequantization, so there's no FLOP saving and dequant adds work.</details>

#### Counterfactual

- What happens to GPTQ if the inputs to a layer are uncorrelated?
  <details><summary>Answer</summary>H is diagonal, so H⁻¹_{:,q} is zero off the diagonal and the update moves no other weight: GPTQ reduces to RTN. The toy shows 1.1× instead of 5.2×.</details>
- What if you set damping to 100% of mean diag(H)?
  <details><summary>Answer</summary>H becomes dominated by the identity, the off-diagonal correlations shrink relative to the diagonal, and the updates become small: GPTQ drifts toward RTN. Too little damping risks a singular or indefinite H instead.</details>
- What if you computed H from the unquantized model's activations for every layer instead of sequentially?
  <details><summary>Answer</summary>Each layer would optimize for inputs the quantized model never produces. Upstream errors wouldn't be seen, so they'd compound across layers; sequential processing lets each layer partly compensate.</details>
- With act-order, why do the largest-activation columns go first rather than last?
  <details><summary>Answer</summary>Error from column j can only be absorbed by columns to its right. Quantizing the high-energy (outlier) columns first leaves the most columns available to absorb their large errors.</details>

#### Adversarial

- How could you make a GPTQ-quantized model look fine on perplexity but fail in deployment?
  <details><summary>Answer</summary>Calibrate on generic web text, evaluate on WikiText2, then deploy on math or code. GPTQ fits calibration data closely; the reasoning study saw 28.3 vs 38.1 average accuracy just from the calibration domain.</details>
- What layer property makes min-max grids waste most of their levels?
  <details><summary>Answer</summary>Outlier columns or weights: a few huge values set the grid range, so most weights fall into a few central levels. Groups, act-order and rotations (incoherence) all attack this.</details>
- Why does a calibration set smaller than d_col tokens guarantee trouble?
  <details><summary>Answer</summary>H = 2XXᵀ has rank ≤ N. With N < d_col it is singular, so only damping keeps the inverse defined, and the corrections in the null-space directions are arbitrary.</details>

#### Connection

- How is GPTQ related to Floyd–Steinberg dithering?
  <details><summary>Answer</summary>Both quantize sequentially and diffuse each error to unprocessed elements. Dithering uses fixed local weights; GPTQ uses data-derived weights from the inverse Hessian, spreading to every remaining column, optimal for the layer output error.</details>
- How does QuIP's LDLQ relate to GPTQ, and what did QuIP add?
  <details><summary>Answer</summary>QuIP shows its LDLQ adaptive rounding is equivalent to GPTQ's loop. It adds incoherence processing: random orthogonal rotations of W and H so no weight or direction dominates, which makes 2-bit rounding work.</details>
- Why does QTIP use trellis codes instead of a bigger lattice codebook?
  <details><summary>Answer</summary>Vector-quantization quality improves with dimension, but a codebook's size grows as 2^(bits·d). A trellis represents a long sequence as a walk through a small state machine, giving effective dimension >100 at linear cost and fast decode.</details>

#### Open

- After good rotations, is GPTQ's second-order feedback still necessary?
  <details><summary>Answer</summary>Unsettled. Rotations bring RTN much closer (QuaRot reports lossless 6–8-bit with RTN), and some work finds RTN occasionally beats GPTQ on transformed weights, but most rotation methods still use GPTQ as the final quantizer, so the contributions aren't cleanly separated.</details>
- What objective should replace layer-wise MSE?
  <details><summary>Answer</summary>Unknown. Layer MSE ignores how errors propagate through attention and nonlinearities and doesn't track hard-task capability. Block-wise reconstruction and end-to-end fine-tuning help but cost far more; no cheap proxy is known to predict downstream loss.</details>

## §15 · Go deeper next — Three dives that build on this
- **SparseGPT**: the same OBS + Cholesky + lazy-batch machinery used to prune 50–60% of weights in one shot, and why unstructured sparsity rarely speeds up GPUs while 2:4 sparsity does.

- **Incoherence processing and Hadamard rotations** (QuIP#, QuaRot, SpinQuant): why multiplying by a random orthogonal matrix makes weights and activations easy to quantize, and how the inverse transforms get fused into neighbouring layers.

- **Microscaling formats (MXFP4 / NVFP4)**: shared block exponents in tensor-core hardware, and what changes for GPTQ-style methods when the grid is non-uniform.

## Sources — Papers, code and docs
#### Papers

- Frantar, Ashkboos, Hoefler, Alistarh. [GPTQ: Accurate Post-Training Quantization for Generative Pre-trained Transformers](https://arxiv.org/abs/2210.17323). ICLR 2023. (CC BY 4.0)

- Frantar, Singh, Alistarh. [Optimal Brain Compression (OBQ)](https://arxiv.org/abs/2208.11580). NeurIPS 2022.

- Hassibi, Stork. [Second Order Derivatives for Network Pruning: Optimal Brain Surgeon](https://papers.nips.cc/paper_files/paper/1992/file/303ed4c69846ab36c2904d3ba8573050-Paper.pdf). NIPS 5, 1992.

- Dettmers et al. [LLM.int8()](https://arxiv.org/abs/2208.07339). NeurIPS 2022.

- Xiao et al. [SmoothQuant](https://arxiv.org/abs/2211.10438). ICML 2023.

- Lin et al. [AWQ](https://arxiv.org/abs/2306.00978). MLSys 2024.

- Chee et al. [QuIP](https://arxiv.org/abs/2307.13304). NeurIPS 2023.

- Tseng et al. [QuIP#](https://arxiv.org/abs/2402.04396). ICML 2024.

- Tseng et al. [QTIP](https://arxiv.org/abs/2406.11235). NeurIPS 2024.

- Liu et al. [SpinQuant](https://arxiv.org/abs/2405.16406). ICLR 2025.

- Ashkboos et al. [QuaRot](https://arxiv.org/abs/2404.00456). NeurIPS 2024.

- [Bridging the Gap Between Promise and Performance for Microscaling FP4 Quantization (MR-GPTQ)](https://arxiv.org/abs/2509.23202). ICLR 2026.

- [Quantization Hurts Reasoning? An Empirical Study on Quantized Reasoning Models](https://arxiv.org/abs/2504.04823). COLM 2025.

- Lee et al. [Exploring the Trade-Offs: Quantization Methods, Task Difficulty, and Model Size in LLMs](https://arxiv.org/abs/2409.11055). IJCAI 2025.

- Hong et al. [Decoding Compressed Trust](https://arxiv.org/abs/2403.15447). 2024.

- Jaiswal et al. [Compressing LLMs: The Truth is Rarely Pure and Never Simple](https://arxiv.org/abs/2310.01382). ICLR 2024.

- [On the impact of calibration data in post-training quantization and pruning](https://arxiv.org/abs/2309.02784). 2023.

- [An Empirical Study of Qwen3 Quantization](https://arxiv.org/abs/2505.02214). 2025.

- [OptRot](https://arxiv.org/abs/2512.24124). 2025.

- [MXFP post-training quantization benchmark](https://arxiv.org/abs/2601.09555). 2026.

#### Code and docs

- [IST-DASLab/gptq](https://github.com/IST-DASLab/gptq) (Apache-2.0), reference implementation, `--act-order`, `--true-sequential`

- [Transformers GPTQ guide](https://huggingface.co/docs/transformers/main/en/quantization/gptq)

- [GPT-QModel](https://github.com/ModelCloud/GPTQModel) · [AutoGPTQ](https://github.com/AutoGPTQ/AutoGPTQ) (archived Apr 2025; packing format in `qlinear_cuda.py`)

- [Marlin](https://github.com/IST-DASLab/marlin) FP16×INT4 kernel

- [ExLlamaV2](https://github.com/turboderp-org/exllamav2) · [llm-awq](https://github.com/mit-han-lab/llm-awq)

- [vLLM quantization support matrix](https://docs.vllm.ai/en/latest/features/quantization/index.html)

- [llama.cpp quantize README](https://github.com/ggml-org/llama.cpp/blob/master/tools/quantize/README.md) (k-quant bits per weight)

#### Not verified

- Transformers `GPTQConfig` parameter names beyond `bits`, `dataset`, `tokenizer`, `backend`.

- The repo's act-order numbers (e.g. OPT-66B 3-bit 14.16 → 9.95) were seen only in search snippets.

- Qwen3 per-size MMLU drops; MXFP4/NVFP4 and KV-cache quantization trend claims (abstract/snippet level).

- Output-length findings for quantized reasoning models conflict across sources.

