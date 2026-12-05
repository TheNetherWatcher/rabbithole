# 3D Gaussian Splatting: tile binning, depth-key radix sort, front-to-back alpha blending with early termination

**Computer science · Graphics/GPU · 3DGS tile rasterizer · Depth: hard · 2026-12-05**

---

## 0b. Plain English first

**Explain it simply.** Imagine recreating a photo of a garden using a few million translucent coloured stickers, each a soft, stretched blob. To show the garden from any angle, you lay the stickers on a window pane in the right order: the ones closest to you go on top. Where a pixel is already fully covered by close stickers, you don't bother with the ones behind it.

Doing that for a 1080p window, 100+ times a second, is the hard part. 3D Gaussian Splatting (3DGS) splits the window into small 16×16-pixel squares and gives each square to its own team of painters. Every sticker is listed in each square it overlaps; one giant sort puts every square's list in near-to-far order at once; then each team paints its square front to back and stops early when the square is opaque.

**Everyday example.** One pixel of a leaf. Three stickers overlap it: a red one 2 m away that is 60% opaque, a yellow one 5 m away (50%), a blue one 9 m away (90%). Paint nearest first. Red takes 60% of the pixel; 40% of the light still gets through. Yellow takes half of what is left: 20%, leaving 20%. Blue takes 90% of that: 18%, leaving 2%. The pixel is 60% red, 20% yellow, 18% blue and 2% background. A fourth sticker at 99% opacity would leave 0.02%, and anything behind that is skipped: it could not change the colour you see.

Now the same thing, technically.

---

## 1. Bare-minimum context

- **Radiance field / novel-view synthesis**: from posed photos with known camera poses, learn a scene that renders new viewpoints. NeRF (2020) does it with an MLP queried along rays; slow. ([3DGS paper §2](https://arxiv.org/abs/2308.04079))
- **Structure-from-Motion (SfM)**: COLMAP recovers camera poses and a sparse point cloud from photos; 3DGS starts from those points.
- **Alpha compositing ("over" operator)**: C = Σ cᵢ αᵢ Tᵢ with transmittance Tᵢ = Π_{j<i}(1−αⱼ); order matters.
- **Gaussian covariance**: a 3×3 positive semi-definite matrix Σ that stretches and rotates a blob; its projection to the screen is a 2×2 ellipse.
- **GPU basics**: thread blocks share fast shared memory; radix sort (CUB) sorts billions of keys/s; atomics are slow under contention.
- **Splatting**: forward rendering that projects each primitive's "footprint" to the screen instead of marching rays (Westover 1989–90; Zwicker et al., EWA splatting 2001).

## 1b. Real-world context

**What it is.** 3DGS represents a scene as 1–5 million anisotropic 3D Gaussians, each with a position, a covariance (scale + rotation), an opacity and view-dependent colour (spherical harmonics, degree 3). It renders them with a differentiable, tile-based rasterizer: project each Gaussian to a 2D ellipse, duplicate it into each 16×16 tile it covers, radix-sort all copies by (tile, depth) once per frame, and alpha-blend front to back per pixel with early termination. Because that rasterizer is differentiable, the same pipeline trains the Gaussians from photos by gradient descent.

**Why it exists.** Before 2023 you picked between quality and speed. Mip-NeRF360 had the best quality (PSNR 27.69 on Mip-NeRF360) but trained ~48 h and rendered at 0.06 FPS; Instant-NGP trained in minutes but rendered at ~9 FPS with lower quality. 3DGS hit PSNR 27.21 / SSIM 0.815 (better SSIM and LPIPS than Mip-NeRF360) at **134 FPS** after ~41 minutes of training on an A6000 (paper Table 1). The cost is memory: **734 MB** per Mip-NeRF360 scene vs 8.6 MB.

**Where it's used.**
- **Reference CUDA rasterizer** (graphdeco-inria `diff-gaussian-rasterization`): the code nearly every paper forks. Research-only licence (Inria/MPII "Gaussian-Splatting License"); commercial use needs permission.
- **gsplat** (Nerfstudio, Apache-2.0): the permissive reimplementation; pluggable densification strategies (`DefaultStrategy`, `MCMCStrategy`); backs Nerfstudio's Splatfacto.
- **Web viewers**: antimatter15/splat (MIT, WebGL 1): sorts on the CPU in a web worker at ~4 sorts/s while drawing at 60 FPS; drops SH and draws each splat as a screen quad. PlayCanvas ships splat support and recommends its SOG format.
- **Formats**: Niantic's **SPZ** (MIT) is ~10× smaller than PLY; Khronos **KHR_gaussian_splatting** glTF extension (release candidate Feb 2026, repo now marked ratified).
- **Geospatial**: Esri ArcGIS Maps SDK splat layers; Cesium contributes to the glTF extension. Google uses splats in Immersive View on Android XR (reported; not independently verified).
- **Capture apps**: Polycam, Scaniverse (Niantic). Vendor claims about which library they use are unverified.

**How it's used.** You train, then ship the Gaussians:

```bash
python train.py -s data/garden -m out/garden --eval     # 30k iterations, SH degree 3
python render.py -m out/garden && python metrics.py -m out/garden
```

Defaults that matter: `--iterations 30000`, `sh_degree 3`, densify every 100 iterations from 500 to 15 000 with `densify_grad_threshold 0.0002`, opacity reset every 3000, loss `0.8·L1 + 0.2·(1−SSIM)`. The output is a PLY with 62 float attributes per Gaussian (248 B; 236 B without the unused normals). With gsplat, rendering is one call (`gsplat.rasterization(means, quats, scales, opacities, colors, viewmats, Ks, width, height)`) and the tile machinery is hidden.

**When to use it / when not.**
- Use: static, photo-captured scenes viewed interactively (real estate, heritage, digital twins, XR) where photorealism beats editability.
- Don't: you need collisions, rigging, relighting or hand editing → mesh. You need small downloads on weak devices → a compressed variant (HAC, SPZ) or a mesh. You have strong lens distortion → 3DGUT/3DGRT, not EWA splats. Sign you picked wrong: 500 MB downloads, popping on rotation, floaters in empty space.

**Who should care.** Graphics/GPU engineers (the sort/blend pipeline is the perf budget), ML engineers training scenes (the backward pass and densification), XR/web teams (viewer sort strategy, file size), mapping/geospatial teams (streaming and LOD).

## 2. The one-liner — and what it hides

"3DGS rasterizes millions of Gaussians in real time by sorting them and alpha-blending." That hides:

1. **The sort is per (tile, Gaussian) pair, not per Gaussian**: each Gaussian is duplicated into every tile it overlaps, so the sort is 5–50× larger than the Gaussian count.
2. **The order is approximate**: one depth per Gaussian (its centre), one order per tile. Overlapping large Gaussians can be blended in the wrong order per pixel, which causes popping.
3. **The projection is approximate**: a first-order (affine) Taylor expansion of perspective, plus a hard-coded 0.3 px² blur. Both break at wide FOV and at different zoom levels.
4. **Early termination is what makes it fast**: a pixel stops after T < 10⁻⁴, and a whole tile stops when all 256 pixels are done.
5. **It has to run backwards too**: training needs gradients through the blend, recovered without storing per-pixel lists, which is why α is clamped at 0.99.

## 3. The problem

Volume rendering along rays (NeRF) costs one network query per sample, ~hundreds of samples per ray, per pixel. 2 M pixels × 200 samples = 400 M MLP queries per frame. Even with hash grids (Instant-NGP) that is ~9 FPS.

Point-based splatting was fast but needed a correct front-to-back order per pixel. Sorting per pixel is O(P log P) per pixel; a full scene sorted globally by depth ignores that most Gaussians affect a few pixels. And training needs gradients for **every** Gaussian that touched a pixel, not just the top K (prior work like Pulsar/differentiable point renderers capped the number of contributors; 3DGS Fig. 9 shows limiting gradients to 10 Gaussians wrecks quality).

Constraints that forced the design:
- **Millions of overlapping semi-transparent primitives**, 1–5 M per scene.
- **Real time**: ≥30 FPS at 1080p, so ~33 ms for project + sort + blend.
- **Differentiable**: same pipeline in training, with no per-pixel limit on contributors.
- **GPU-friendly**: no per-pixel dynamic lists, no global atomics in the forward pass.

## 4. Mental model

**A print shop with 16×16 work stations.** Each Gaussian is a transparency sheet. A dispatcher photocopies each sheet once for every station whose patch of the wall it overlaps, stamps it with "station number, distance" and drops all copies into one giant sorting machine. Out comes one long list grouped by station and, within a station, ordered near to far. Each station takes its slice, and its 256 workers (one per pixel) paint sheets in order. Each worker stops when its pixel is opaque; the station closes when all 256 are done.

**Where it breaks.**
- A sheet has one distance stamp (its centre), but a big tilted sheet is closer at one edge than the other. Per pixel, the true order can differ from the stamped one.
- Stations do not paint independently in time: all 256 workers wait at each batch barrier, so one slow pixel holds the tile.
- Real paint is opaque; here every sheet is a soft Gaussian, so "covered" means transmittance below 10⁻⁴, not exactly zero.
- Copies are not free: a sheet near the camera may cover hundreds of stations, and the sorter pays for every copy.

## 5. The mechanism, traced

One frame, 256×256 pixels, 16×16 tiles → a 16×16 grid of 256 tiles. Follow one Gaussian, G₇, then one pixel.

**Step 1: preprocess (one thread per Gaussian).**
```
G7: mean μ = (x,y,z) in world, scale s, quaternion q, opacity σ(o)=0.6, SH coeffs
p_view = W·μ        → z = 2.0  (> 0.2 near plane → keep)
Σ = R S Sᵀ Rᵀ       (3×3, PSD by construction)
Σ' = J W Σ Wᵀ Jᵀ    (2×2) + 0.3·I   → a=60.3, b=12.0, c=20.3 (px²)
det = a·c − b² = 1080.1; conic = (c, −b, a)/det = (0.0188, −0.0111, 0.0558)
λmax = mid + √(mid² − det) = 40.3 + √(1624 − 1080) = 63.6 → radius = ⌈3·√63.6⌉ = 24 px
projected centre = (40, 20)
tile rect: x [(40−24)/16, (40+24+15)/16) = [1, 4); y [0, (20+24+15)/16) = [0, 3) (clamped)  → 9 tiles
color = SH(view dir) → red
```

**Step 2: duplicate with keys (one thread per Gaussian, offsets from a prefix sum).**
```
depth 2.0f = 0x40000000         (positive IEEE floats sort like uints; 5.0f = 0x40A00000)
tile (1,0) id = 0·16 + 1 = 1    key = 0x00000001_40000000  value = 7
tile (2,0) id = 2               key = 0x00000002_40000000  value = 7
...                             9 keys for G7
```
Prefix sum over `tiles_touched` gives each Gaussian its write offset, so there are no atomics.

**Step 3: one radix sort over all pairs.** `cub::DeviceRadixSort::SortPairs`, sorting only `32 + ⌈log₂(#tiles)⌉` bits: here 32 + 8 = 40 bits. After sorting, pairs are grouped by tile and depth-ordered within each tile.

**Step 4: tile ranges.** One thread per sorted pair: where the tile id changes, write `ranges[tile] = [start, end)`.

**Step 5: blend (one 16×16 thread block per tile, one thread per pixel).**
```
for batch of 256 Gaussians in ranges[tile]:
    each thread loads one Gaussian (id, xy, conic, opacity) into shared memory; sync
    for g in batch:                      # every pixel walks the same list
        d = xy[g] − pixel
        power = −½(a·dx² + c·dy²) − b·dx·dy
        if power > 0: continue           # numerical guard
        α = min(0.99, opacity[g]·exp(power))
        if α < 1/255: continue           # invisible; skip
        if T·(1−α) < 1e−4: done = true; break
        C += color[g]·α·T;  T *= (1−α)
    if __syncthreads_count(done) == 256: break    # whole tile finished
out = C + T·background
```

**Pixel (40, 20)** lives in tile (2, 1) = id 1·16 + 2 = 18; that tile's sorted slice reads:
```
G7  red    depth 2.0  α=0.60   C += 0.60·1.00 red     T: 1.00 → 0.40
G3  yellow depth 5.0  α=0.50   C += 0.50·0.40 yellow  T: 0.40 → 0.20
G9  blue   depth 9.0  α=0.90   C += 0.90·0.20 blue    T: 0.20 → 0.02
G12 grey   depth 11   α=0.99   C += 0.99·0.02 grey    T: 0.02 → 0.0002
G15 ...    depth 14   α=0.80   T·(1−α) = 0.00004 < 1e−4 → done, G15 not blended
```
Final: 60% red, 20% yellow, 18% blue, ~2% grey, 0.02% background. The thread then sits idle until its tile's other pixels finish (or the batch loop ends). It stores `final_T = 0.0002` and `n_contrib = 4` for the backward pass.

**Backward (training).** The backward kernel walks the same tile list **back to front**, starting from each pixel's `n_contrib`. It recovers each earlier transmittance by dividing: T_{i} = T_{i+1}/(1−αᵢ). That's why α is clamped to 0.99: dividing by 1−α ≥ 0.01 stays numerically safe. No per-pixel list is stored.

## 6. The math

### 6.1 Why Σ = R S Sᵀ Rᵀ
A covariance must be positive semi-definite. Optimising the 9 entries of Σ directly lets gradient steps leave the PSD cone. Writing Σ = (RS)(RS)ᵀ with S = diag(s) and R from a unit quaternion makes it PSD by construction (any M Mᵀ is PSD). Activations: exp(s) keeps scales positive; σ(o) keeps opacity in (0, 1).
→ in plain terms: store "how stretched" and "which way", never the raw matrix, so every update stays a valid ellipsoid.

### 6.2 Projecting a 3D Gaussian (EWA)
Perspective maps a camera-space point t = (x, y, z) to u = (f_x·x/z + c_x, f_y·y/z + c_y). An affine map of a Gaussian is a Gaussian: if t ~ N(μ, Σ) and u = A t + b, then u ~ N(Aμ + b, A Σ Aᵀ). Perspective is not affine, so expand it to first order around the mean:

  J = ∂u/∂t = [[f_x/z, 0, −f_x·x/z²], [0, f_y/z, −f_y·y/z²]]

and with W the world→camera rotation,

  Σ' = J W Σ Wᵀ Jᵀ   (2×2).

→ in plain terms: pretend perspective is a linear stretch near the blob's centre; then the blob's shadow on the screen is an ellipse you can compute with two matrix products.

Why this and not exact: the exact image of a Gaussian under perspective is not Gaussian; computing it needs sampling (Monte Carlo) or a nonlinear filter (3DGUT's unscented transform). The error grows with the Gaussian's size relative to depth and with distance from the image centre; the reference code clamps x/z and y/z to 1.3× the FOV limits to stop J blowing up off-screen.

### 6.3 The dilation filter
Σ' ← Σ' + 0.3·I. This guarantees every splat covers at least about a pixel, so tiny Gaussians do not alias into flicker. It is a fixed screen-space blur, independent of zoom: zoom in and splats look bloated; zoom out and many sub-pixel splats each get inflated to ~1 px, so the image brightens and thickens. Mip-Splatting (CVPR 2024) replaces it with a 3D smoothing filter bounded by the training views' sampling rate plus a 2D Mip filter.

### 6.4 Evaluating a splat at a pixel
With d = μ' − p and the conic (inverse covariance) Q = Σ'⁻¹ = (1/det)·[[c, −b], [−b, a]]:

  αᵢ(p) = min(0.99, oᵢ · exp(−½ dᵀ Q d)),  power = −½(Q₀₀dx² + Q₁₁dy²) − Q₀₁dx·dy.

→ in plain terms: opacity falls off as an elliptical bell; the conic is precomputed once per Gaussian so each pixel does ~6 multiply-adds and one exp.

### 6.5 The 3-sigma radius
The eigenvalues of [[a, b], [b, c]] are λ± = m ± √(m² − det), m = (a + c)/2. The long semi-axis at 3σ is 3√λ₊; the code uses r = ⌈3√λ₊⌉ and a square (not an ellipse) bounding box. At 3σ, exp(−½·9) ≈ 0.011, so with o ≤ 0.99 the cut-off α is ≈ 0.011 > 1/255 ≈ 0.0039: the box clips a little visible tail. Thin diagonal Gaussians get a square box mostly outside the ellipse; this wasted coverage inflates duplicates (gsplat's AccuTile and later work test tile–ellipse intersection instead).

### 6.6 Compositing as discretised volume rendering
NeRF's emission–absorption integral, discretised along a ray into segments with density σᵢ and length δᵢ, gives
  C = Σᵢ Tᵢ (1 − e^{−σᵢδᵢ}) cᵢ,  Tᵢ = Πⱼ<ᵢ e^{−σⱼδⱼ}.
Set αᵢ = 1 − e^{−σᵢδᵢ}:
  C = Σᵢ cᵢ αᵢ Tᵢ,  Tᵢ = Πⱼ<ᵢ (1 − αⱼ).
→ in plain terms: 3DGS and NeRF share the same image formation; 3DGS just gets its αᵢ from projected Gaussians instead of sampling an MLP.

### 6.7 Error bound of early termination
After the pixel stops at transmittance T < 10⁻⁴, everything behind it can add at most T·max(c) < 10⁻⁴ (colours ∈ [0, 1]). In 8-bit output that is < 0.0255 of one code value: invisible. Skipping α < 1/255 loses at most αT < 1/255 per skipped Gaussian; many such skipped Gaussians can add up, which is one reason faint "haze" Gaussians render slightly differently from their training gradients.

### 6.8 Gradients through the blend
Let Sᵢ = Σ_{k>i} c_k α_k T_k (what's behind i). Since T_k for k > i contains the factor (1 − αᵢ),
  ∂C/∂αᵢ = cᵢTᵢ − Sᵢ/(1 − αᵢ).
→ in plain terms: making Gaussian i more opaque adds its own colour and dims everything behind it.
The backward pass accumulates Sᵢ back to front and recovers Tᵢ = T_{i+1}/(1 − αᵢ): this is why α is clamped at 0.99.

### 6.9 Cost of the sort
P = Σᵢ tiles(i) ≈ N · E[(⌈2rᵢ/16⌉ + 1)²]. Radix sort is O(P · k/b) for k key bits and b bits per pass. At 1080p: 120 × 68 = 8160 tiles → 13 tile bits, 45 bits total, so ~6 passes of 8 bits (CUB picks its own digit width; treat as approximate). Smaller tiles → more duplication (P up) but fewer wasted per-pixel iterations; larger tiles → the opposite. The hands-on sim with 4000 Gaussians: 8 px tiles 49.9× duplication, 154 Gaussians visited per pixel; 16 px 15.7×, 193; 32 px 5.8×, 287. Blended per pixel stays ~58: tile size only changes overhead.

## 7. Why it works

Core insight: **make the sort coarse and global, and the blending fine and local.** One radix sort over (tile, depth) keys replaces millions of per-pixel sorts, and gives every tile a contiguous, depth-ordered list a thread block can stream through shared memory with no atomics in the forward pass.

Ablation thinking:
- **No tiles** (global depth sort, every pixel walks everything): pixels iterate all N Gaussians → 1000× more work.
- **No duplication** (assign each Gaussian to one tile): Gaussians spanning tiles vanish from neighbours → seams.
- **No depth bits in the key**: blending order random → wrong images, nondeterministic.
- **No early termination**: every pixel walks its whole tile list, even behind opaque surfaces; the paper's speed depends on most rays saturating.
- **No α clamp**: backward division by 1 − α blows up.
- **No limit-free gradients** (cap at N contributors): 3DGS Fig. 9 shows quality collapses at 10.
- **Isotropic Gaussians instead of anisotropic**: fine structure blurs (paper Fig. 10).
- **No densification**: SfM points under-cover thin structures; clone/split fills them (Fig. 4).

## 8. Design knobs & alternatives

| Knob | Default | Tradeoff |
|---|---|---|
| Tile size | 16×16 (256 threads) | Smaller → more duplicated pairs; larger → more wasted per-pixel iterations and divergence |
| Depth key | 32-bit float view-z of centre | Cheap; wrong per-pixel order for large overlapping Gaussians |
| Cut-off radius | 3σ, square box | Larger → more pairs; smaller → visible clipping |
| α skip / clamp | 1/255, 0.99 | Speed vs faint-detail fidelity; backward stability |
| Stop threshold | T < 10⁻⁴ | Lower → more work for invisible gain |
| Dilation | +0.3 px² | Anti-flicker vs zoom-dependent bloat |
| SH degree | 3 (48 colour coeffs) | 75% of per-Gaussian bytes go to SH rest coefficients |
| Densify | every 100 iters, 500–15k, grad > 2e−4 | Count/memory vs quality; floaters |

Alternatives:
- **Per-pixel sorting** (StopThePop, SIGGRAPH 2024): hierarchical resorting in tiles; removes popping, ~4% slower per Gaussian, but halves Gaussian count so faster overall (authors' numbers).
- **Order-independent / sort-free**: weighted-sum rendering (Hou et al., ICLR 2025; 1.23× on mobile), stochastic transparency (StochasticSplats, ICCV 2025; >4×, noisy at low SPP).
- **Ray tracing** (3DGRT, SIGGRAPH Asia 2024): BVH over particle proxies; exact per-ray order, reflections and refraction; slower than raster.
- **Hardware raster** (2505.18764): fragment shaders + programmable blending, 3.07× forward+backward on RTX 4080 in fp16.
- **2D Gaussians / surfels** (2DGS, SIGGRAPH 2024): flat disks with ray–splat intersection for consistent geometry.
Sorted tile rasterization won because it is simple, exact enough for small splats, and maps to CUB primitives that already run at GPU memory bandwidth.

## 9. Where it breaks

- **Popping.** The sort key is the centre's view depth. Rotating the camera changes which of two overlapping Gaussians has the nearer centre, and the blend order flips for every pixel at once (StochasticSplats Fig. 3). StopThePop, hybrid transparency and stochastic methods target exactly this.
- **Zoom/aliasing.** Fixed 0.3 px² dilation + no 3D frequency limit → bloat when zooming in, brightening/thick edges when zooming out (Mip-Splatting).
- **Distorted cameras.** Affine projection is exact only at the Gaussian centre; fisheye and rolling shutter break it (3DGUT replaces it with the unscented transform).
- **Near-camera giants.** A big Gaussian near the camera covers hundreds of tiles, so it inflates the sort and loads every block; the near-plane cull at z ≤ 0.2 makes things pop out abruptly.
- **Load imbalance.** Tiles over dense regions have thousands of pairs; tiles over sky have none. One tile can dominate frame time.
- **Memory.** 236 B per Gaussian × ~3 M = 734 MB (Mip-NeRF360 avg). SH rest coefficients are 180 of those bytes.
- **Floaters.** Gradient-driven densification spawns semi-transparent blobs in empty space that explain one training view; they receive tiny net gradients and survive (StableGS argues vanishing gradients; 3DGS-MCMC and Taming replace the heuristic).
- **Extreme views.** Views far from the training cameras show coarse anisotropic artifacts (paper Fig. 12).
- **Licence.** The reference rasterizer is research-only; products use gsplat or rewrites.

Misconceptions: "3DGS sorts per pixel" (no, per tile, by centre depth); "1/255 is the stop threshold" (no, it's the per-Gaussian skip; stop is T < 10⁻⁴); "early termination is per tile" (it's per pixel, with a tile-wide exit once all 256 are done); "the radius is 3σ of an ellipse" (it is a square box around the long axis).

## 10. In the wild

- **graphdeco-inria reference**: as traced above. Side-plane frustum test commented out; only near-plane cull.
- **gsplat (Nerfstudio)**: Apache-2.0, CUDA kernels with Python API, densification strategies as plugins, packed mode for memory, AccuTile ellipse–tile test (README). Tile size/sort details not confirmed from its docs.
- **Taming 3DGS (SIGGRAPH Asia 2024, MIT code)**: budgeted, score-based densification and a per-splat parallel backward; 4–5× smaller models and faster training. Its Fig. 3 shows backward + optimizer step dominate 3DGS iteration time.
- **antimatter15/splat (WebGL)**: CPU sort in a worker (~4 sorts/s vs 60 FPS draw), quads with per-fragment Gaussian falloff, hardware blending, no SH.
- **SPZ (Niantic)**: quantised, ~10× smaller than PLY; SPZ 4 adds a quality dial and SH degree 4.
- **KHR_gaussian_splatting**: glTF extension; compression goes in nested extensions.
- **Esri ArcGIS Maps SDK**: splat layers with a tunable splat budget.

## 11. Frontier

Verdict from the research: **sorted tile rasterization is still the default**; every sort-free paper benchmarks against it and trades quality or noise for speed.

- **StopThePop** (Radl et al., SIGGRAPH 2024 / TOG 43:64): hierarchical per-pixel resorting removes popping; ~4% slower per Gaussian, fewer Gaussians needed. [arXiv 2402.00525](https://arxiv.org/abs/2402.00525)
- **3DGRT** (Moenne-Loccoz et al., SIGGRAPH Asia 2024): ray-trace particles via BVH over bounding proxies on RT cores; secondary rays. [2407.07090](https://arxiv.org/abs/2407.07090)
- **3DGUT** (Wu et al., CVPR 2025): unscented-transform projection (sigma points through the exact camera model) keeps rasterization while supporting fisheye and rolling shutter; aligns with 3DGRT for hybrid rendering. [2412.12507](https://arxiv.org/abs/2412.12507)
- **Sort-free GS via Weighted Sum Rendering** (Hou et al., ICLR 2025): order-independent weights w(d) replace transmittance; 1.23× faster on mobile GPU. [2410.18931](https://arxiv.org/abs/2410.18931)
- **StochasticSplats** (Kheradmand et al., ICCV 2025): stochastic transparency; no sort, >4× faster than sorted at reasonable quality, tunable samples per pixel, pop-free. [2503.24366](https://arxiv.org/abs/2503.24366)
- **Efficient Differentiable Hardware Rasterization for 3DGS** (Yuan et al., 2025): fragment-shader raster + programmable blending; 3.07× forward+backward on RTX 4080, sort memory 2.67% of baseline, needs fp16 render targets. [2505.18764](https://arxiv.org/abs/2505.18764)
- **Duplex-GS** (2025, submitted TCSVT): proxy-guided order-independent blending; 52–87% less radix-sort overhead. [2508.03180](https://arxiv.org/abs/2508.03180)
- **Mobile-GS** (ICLR 2026 per search): depth-aware order-independent rendering + compression for phones; transparency artifacts where geometry overlaps. [2603.11531](https://arxiv.org/abs/2603.11531)
- **HAC / HAC++** (ECCV 2024 / 2025): hash-grid context entropy coding; >75× and >100× smaller than vanilla 3DGS. [2403.14530](https://arxiv.org/abs/2403.14530), [2501.12255](https://arxiv.org/abs/2501.12255)
- **Mip-Splatting** (CVPR 2024): 3D smoothing + 2D Mip filter for alias-free zoom. [2311.16493](https://arxiv.org/abs/2311.16493)
- **LODGE** (NeurIPS 2025): hierarchical LOD for large scenes on memory-limited devices. [2505.23158](https://arxiv.org/abs/2505.23158)
- **3DGS-MCMC** (NeurIPS 2024) and **Taming 3DGS** (SIGGRAPH Asia 2024): principled / budgeted densification.

Dissections:
- **3DGUT**: EWA linearises g(x) at μ, giving a mean g(μ) and covariance JWΣWᵀJᵀ that are wrong when g is strongly nonlinear (fisheye, rolling shutter, where each row has a different pose). UT picks 2·3+1 sigma points on Σ's principal axes, pushes each through the exact camera model, and fits a 2D mean and covariance from the projected points. The tile/sort/blend stages are unchanged, so speed stays raster-class; particle response is evaluated in 3D along the ray so it matches 3DGRT. Limits: still a Gaussian approximation of the footprint; no headline numbers on the abstract.
- **StochasticSplats**: instead of sorting, each pixel draws S random samples; each Gaussian is kept with probability α and the nearest kept fragment wins per sample (z-test), which is an unbiased estimator of the alpha-blended colour. Runs on OpenGL with depth testing, no sort. Fig. 7: across resolutions 1/2–1/32 on an RTX 3090, 1 SPP stays near 2.6–3.3 ms while CUDA alpha blending never drops below ~7 ms. Cost: Monte Carlo noise at 1 SPP (they use TAA); needs fine-tuning.
- **Sort-free WSR**: C = Σ αᵢ w(dᵢ) cᵢ / normalisation, with learnable depth weighting; commutative, so no sort, no tiles' order. Needs retraining; quality "competitive", not equal.

## 11b. Open problems

- **Exact order at raster speed.** Per-pixel correctness needs per-pixel sorting (StopThePop) or ray tracing (3DGRT); sort-free methods add noise or change the image model. No method is both exact and as cheap as one global sort.
- **Unified anti-aliasing + LOD.** Mip-Splatting fixes sampling-rate artifacts; LOD systems (Hierarchical 3DGS, LODGE) fix scale; combining them without popping between levels is unsolved.
- **Densification theory.** Clone/split/prune thresholds are heuristics; MCMC and budgets help, but floaters remain and there is no convergence guarantee.
- **Standard compression.** SPZ, SOG, HAC++ and glTF compression extensions coexist; quality/size curves are not comparable across viewers.
- **Popping metrics.** Papers use FLIP between consecutive frames; no agreed temporal-stability benchmark.
- **Load balance.** Dense tiles dominate; adaptive tiling and Gaussian-parallel blending (Taming's per-splat backward) help training, less so rendering.
- **Geometry and relighting.** 3D Gaussians give inconsistent depth across views; 2DGS trades appearance for geometry.

## 12. Lineage

Westover, splatting / footprint evaluation (1989–1990) → Zwicker et al., surface splatting and EWA volume splatting (2001) → differentiable point renderers (2019–2021) → NeRF (2020), Plenoxels / Instant-NGP (2022) → **3DGS (Kerbl et al., SIGGRAPH 2023)** → Mip-Splatting, StopThePop, 2DGS, 3DGRT, Taming, 3DGS-MCMC (2024) → 3DGUT, sort-free WSR, StochasticSplats, hardware raster (2025) → glTF KHR_gaussian_splatting (2026).

## 13. Hands-on (≤ 30 min)

`python3 splat_sim.py` (needs numpy) builds 4000 random projected Gaussians on a 256×256 image and runs the real pipeline on the CPU: 3σ radius, tile rect, 64-bit (tile ‹‹ 32 | depth bits) keys, sort, tile ranges, per-pixel front-to-back blend with the CUDA constants (α clamp 0.99, skip < 1/255, stop at T < 10⁻⁴, tile-wide exit). Output on my machine:

```
tile  8px: 4000 Gaussians -> 199557 sort pairs (49.9x duplication); per pixel: visited 154.0, blended 58.3
tile 16px: 4000 Gaussians ->  62604 sort pairs (15.7x duplication); per pixel: visited 193.4, blended 58.4
tile 32px: 4000 Gaussians ->  23109 sort pairs (5.8x duplication); per pixel: visited 286.8, blended 58.4
```

Try: (1) set `T_STOP = 0` and watch "visited" rise; (2) make scales 1..40 px and watch duplication explode; (3) swap two Gaussians' depths and diff the image to see popping.

## 14. Question ladder

**Mechanism**
1. What exactly is in the 64-bit key, and why does sorting it give per-tile depth order?
2. Why does each pixel thread load Gaussians cooperatively into shared memory in batches of 256?
3. What are the two different thresholds (1/255 and 10⁻⁴), and what does each do?
4. How does the backward pass know the transmittance before each Gaussian without storing it?
5. How is the 3σ radius computed, and why does it use the larger eigenvalue?

**Why**
6. Why sort once globally instead of once per tile?
7. Why parameterise Σ as R S Sᵀ Rᵀ instead of learning Σ directly?
8. Why is α clamped at 0.99?
9. Why only sort 32 + ⌈log₂ tiles⌉ bits?

**Counterfactual**
10. What happens to sort cost and per-pixel work at 8×8 vs 32×32 tiles?
11. What if you removed the +0.3 dilation?
12. What if you sorted by distance to camera centre instead of view-space z?

**Adversarial**
13. Construct two Gaussians and a camera move that causes popping.
14. How would you make a scene that destroys frame time through load imbalance?
15. Why might a single near-camera Gaussian cost more than thousands of distant ones?

**Connection**
16. How is 3DGS compositing the same equation as NeRF's volume rendering?
17. How does this pipeline resemble GPU tiled deferred lighting or binning rasterizers?
18. How does 3DGUT change the pipeline, and which stages stay the same?

**Open**
19. Can you get exact per-pixel order at the cost of one global sort?
20. Is stochastic transparency's noise acceptable for production, given TAA?
21. What is the right metric for popping?

### Answers

<details><summary>1</summary>High 32 bits: tile id (ty·tiles_x + tx). Low 32 bits: the raw IEEE bits of the centre's view-space z. Sorting by the whole key groups by tile first, then orders by depth inside a tile, since positive floats compare like unsigned ints.</details>
<details><summary>2</summary>All pixels in a tile walk the same list. Loading each Gaussian once into shared memory (one per thread) and reusing it 256 times turns 256 global reads into one, and a block barrier per batch keeps them in step.</details>
<details><summary>3</summary>α < 1/255: skip this Gaussian for this pixel (invisible contribution). T·(1−α) < 10⁻⁴: stop this pixel; anything behind adds < 0.03 of an 8-bit level.</details>
<details><summary>4</summary>Forward stores final T and the index of the last contributor. Backward walks back to front and recovers T_i = T_{i+1}/(1−α_i), recomputing α_i from the Gaussian parameters.</details>
<details><summary>5</summary>Eigenvalues of the 2×2 covariance: λ = m ± √(m²−det). The larger one is the variance along the long axis, so 3√λ_max bounds the ellipse at 3σ in every direction; the code takes the ceiling and uses a square box.</details>
<details><summary>6</summary>One huge radix sort is bandwidth-bound and fully parallel; thousands of small per-tile sorts would have uneven sizes and poor occupancy. The tile id in the key makes the global sort produce all per-tile orders at once.</details>
<details><summary>7</summary>Gradient steps on raw Σ can make it non-PSD (not a valid covariance). R S Sᵀ Rᵀ is PSD by construction, and exp-activated scales stay positive.</details>
<details><summary>8</summary>The backward pass divides by (1−α); with α near 1 that explodes. 0.99 bounds the divisor at 0.01.</details>
<details><summary>9</summary>Radix sort cost scales with key bits. Only the tile bits that can be non-zero plus the 32 depth bits carry information.</details>
<details><summary>10</summary>Smaller tiles: more duplicated pairs (sim: 49.9× at 8px) but fewer irrelevant Gaussians walked per pixel (154). Larger: fewer pairs (5.8× at 32px) but each pixel visits more (287). Blended count is unchanged (~58).</details>
<details><summary>11</summary>Sub-pixel Gaussians fall between pixel centres and flicker/alias; tiny determinants make the conic unstable. With it, they bloat when zoomed in. Mip-Splatting replaces it.</details>
<details><summary>12</summary>Radial distance is rotation-invariant, so rotating the camera in place doesn't change the order; that reduces rotation popping, but order still changes on translation and is still per Gaussian, not per pixel.</details>
<details><summary>13</summary>Two large overlapping, elongated Gaussians at nearly equal centre depth, one tilted toward the camera. Rotate so their centre depths swap: every pixel in the overlap flips blend order in one frame.</details>
<details><summary>14</summary>Pack thousands of low-opacity Gaussians into one tile's region so no pixel saturates early; the block walks the whole list while other blocks finish instantly.</details>
<details><summary>15</summary>Its radius in pixels is huge, so it is duplicated into hundreds of tiles (sort cost) and loaded by every one of those blocks.</details>
<details><summary>16</summary>Discretising the emission–absorption integral gives C = Σ T_i(1−e^{−σ_iδ_i})c_i; setting α_i = 1−e^{−σ_iδ_i} gives exactly C = Σ c_iα_iT_i.</details>
<details><summary>17</summary>Like tiled lighting and mobile binning GPUs, it bins primitives into screen tiles first, then processes each tile from fast on-chip memory.</details>
<details><summary>18</summary>It replaces the EWA projection (Jacobian) with sigma points pushed through the exact camera model and evaluates the particle response in 3D. Binning, sort and blending stay.</details>
<details><summary>19</summary>Open. StopThePop adds per-pixel local resorting at small cost; ray tracing gets exact order at higher cost; sort-free methods change the image model.</details>
<details><summary>20</summary>Open. At 1 SPP it is noisy; TAA helps for static scenes but ghosts with motion.</details>
<details><summary>21</summary>Open. FLIP between consecutive frames is used, but there's no standard temporal benchmark.</details>

## 15. Go deeper next

- **Mip-Splatting and 3D frequency limits**: why fixed screen-space dilation fails and how sampling theory sets per-Gaussian filters.
- **3DGRT / 3DGUT**: ray tracing particles with BVHs on RT cores, and the unscented transform.
- **Densification as MCMC**: replacing clone/split heuristics with stochastic relocation.

## Sources

Papers
- Kerbl et al., 3D Gaussian Splatting for Real-Time Radiance Field Rendering, SIGGRAPH 2023 — https://arxiv.org/abs/2308.04079
- Radl et al., StopThePop, SIGGRAPH 2024 — https://arxiv.org/abs/2402.00525 · https://r4dl.github.io/StopThePop/
- Yu et al., Mip-Splatting, CVPR 2024 — https://arxiv.org/abs/2311.16493
- Huang et al., 2D Gaussian Splatting, SIGGRAPH 2024 — https://arxiv.org/abs/2403.17888
- Moenne-Loccoz et al., 3DGRT, SIGGRAPH Asia 2024 — https://arxiv.org/abs/2407.07090
- Wu et al., 3DGUT, CVPR 2025 — https://arxiv.org/abs/2412.12507
- Hou et al., Sort-free Gaussian Splatting via Weighted Sum Rendering, ICLR 2025 — https://arxiv.org/abs/2410.18931
- Kheradmand et al., StochasticSplats, ICCV 2025 — https://arxiv.org/abs/2503.24366
- Yuan et al., Efficient Differentiable Hardware Rasterization for 3DGS, 2025 — https://arxiv.org/abs/2505.18764
- Liu et al., Duplex-GS, 2025 — https://arxiv.org/abs/2508.03180
- Du et al., Mobile-GS — https://arxiv.org/abs/2603.11531
- Chen et al., HAC (ECCV 2024) — https://arxiv.org/abs/2403.14530 ; HAC++ — https://arxiv.org/abs/2501.12255
- Kulhanek et al., LODGE, NeurIPS 2025 — https://arxiv.org/abs/2505.23158
- Mallick et al., Taming 3DGS, SIGGRAPH Asia 2024 — https://arxiv.org/abs/2406.15643
- Kheradmand et al., 3DGS as MCMC, NeurIPS 2024 — https://neurips.cc/virtual/2024/poster/94984
- Efficient Perspective-Correct 3DGS Using Hybrid Transparency — https://arxiv.org/abs/2410.08129
- StableGS — https://arxiv.org/abs/2503.18458
- DashGaussian, CVPR 2025 — https://arxiv.org/abs/2503.18402
- Ye et al., gsplat — https://arxiv.org/abs/2409.06765
- Westover, Footprint evaluation for volume rendering, SIGGRAPH 1990 — https://history.siggraph.org/?p=122081
- Zwicker et al., EWA Splatting (TVCG 2002 version) — https://www.cs.umd.edu/~zwicker/publications/EWASplatting-TVCG02.pdf

Code / docs
- https://github.com/graphdeco-inria/gaussian-splatting
- https://github.com/graphdeco-inria/diff-gaussian-rasterization (forward.cu, rasterizer_impl.cu, auxiliary.h, config.h)
- https://github.com/nerfstudio-project/gsplat
- https://github.com/humansensinglab/taming-3dgs
- https://github.com/antimatter15/splat
- https://github.com/nianticlabs/spz · https://www.nianticspatial.com/blog/spz4
- https://developer.playcanvas.com/user-manual/gaussian-splatting/formats/
- https://github.com/KhronosGroup/glTF/tree/main/extensions/2.0/Khronos/KHR_gaussian_splatting

Articles
- 3DGS compression survey — https://w-m.github.io/3dgs-compression-survey/
- CGChannel on glTF splats (Feb 2026) — https://www.cgchannel.com/2026/02/3d-gaussian-splats-are-being-added-to-the-gltf-standard/
- Radiance fields in XR survey — https://arxiv.org/abs/2508.04326

Unverified / flagged: Google/Apple production use; Polycam's library; gsplat tile size and sort internals; exact CUB pass count; Mobile-GS venue.
