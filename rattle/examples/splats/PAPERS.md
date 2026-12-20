# Papers Digest: Fast 3DGS Rasterization, Read for a CPU SIMD Renderer

A digest of five papers for the engineers of the CPU-only (AVX2/AVX-512, 4+ threads), forward-only renderer in this folder. It records what each system does precisely enough to reimplement, whether each idea survives the move from a GPU to CPU SIMD, and whether it stays inside the specification in [`model/specs`](model/specs) (summarised in the [README](README.md)).

| Tag | Paper | Read |
| --- | --- | --- |
| **HiGS** | Pająk, Bisson, Lima (NVIDIA), *HiGS: A Hierarchical Rendering Architecture for Real-Time 3D Gaussian Splatting*, arXiv 2606.00352v1 | pp. 1–21, all |
| **PolySplat** | Luo, Cui, Miao (PKU), *PolySplat: Workload-Regime-Aware Rasterization for 3DGS*, arXiv 2612.18148v1 | pp. 1–17, all (incl. appendices A–C) |
| **FlashGS** | Feng et al. (Shanghai AI Lab), *FlashGS: Efficient 3DGS for Large-scale and High-resolution Rendering*, arXiv 2408.07967v2 | pp. 1–14, all |
| **Speedy** | Hanson et al. (UMD), *Speedy-Splat: Fast 3DGS with Sparse Pixels and Sparse Primitives*, arXiv 2412.00578v3 | pp. 1–14, all (incl. appendix A) |
| **Survey** | Pei et al., *From Splats to Silicon: A Workload-Centric Survey of Efficient 3DGS*, arXiv 2609.06157v2 | pp. 1–35, all (references pp. 20–25 from the text layer) |

**None of the five papers reports a CPU renderer, a CPU baseline, or a CPU-side stage timing.** Every number below is from an NVIDIA GPU. Every "CPU analogue" is this digest's proposal and is marked *[inferred]*; so is anything else not stated in a paper. Numbers read off a plot rather than a table are marked *(plot)*.

## 0. The Reference and the Specification

The Inria rasterizer, which the specification brackets: EWA projection `Σ' = J W Σ Wᵀ Jᵀ + 0.3 I`; `α = min(0.99, o · exp(−½ dᵀ Σ'⁻¹ d))`; skip where `α < 1/255`; stop before a splat where `T · (1 − α) < 1e-4`; one global order by camera-space depth of the centre (64-bit key `tile ≪ 32 | depth bits`, radix sort); a splat goes to every 16×16 tile touched by the square of half-side `⌈3 √λ_max⌉` around its centre; near plane 0.2.

Specification rules used as compatibility labels below:

| Rule | Allowed |
| --- | --- |
| **R1** | Drop a splat at a pixel only if its true `α < 1/255 + ε` or `q ≥ 9 − ε` (outside 3σ). It must be dropped where `α < 1/255 − ε`. |
| **R2** | Each drawn `α` and colour channel within `ε`. |
| **R3** | One order for the whole picture; `j` before `i` only if `z_j ≤ z_i + ε`. |
| **R4** | Optional stop at a splat where `T (1 − α) < 1e-4 + ε`. Never required. |
| **R5** | One `α` cap in `[0.99, 0.999]` for the picture. |
| **R6** | Near plane 0.2 (free within `ε`). No antialias compensation. Pixel centre convention of the reference. |

Labels: **[OK]** inside the specification; **[OK\*]** inside under the stated condition; **[VIOLATES]**; **[MODEL]** changes the scene offline, so it is neutral if the changed scene is the input; **[?]** the paper doesn't say.

The Survey's five workload counts are used throughout: `N_resident` (Gaussians in memory) → `N_active` (those that emit at least one pair) → `N_pair` (Gaussian–tile records) → `N_eval` (per-pixel response tests run) → `N_blend` (contributions composited). Sort time follows `N_pair`, raster time follows `N_eval` (§5.3).

## 1. HiGS

Forward-only CUDA renderer, tuned for Blackwell, integrated into gsplat. Claims exact front-to-back compositing, up to ~15.8× over Inria 3DGS, and faster than every rasterizer it tests.

### 1.1 The One Idea

A single tile size forces a compromise. Binning and sorting want large tiles (fewer pairs); blending wants small tiles (fewer wasted pixel tests). HiGS bins and sorts at **macro-tiles** and rasterizes at **render tiles** inside them, and makes the unit of parallel work a (macro-tile, batch of ≤1024 Gaussians) pair so that work scales with density, not screen area.

| Constant | Value | Meaning |
| --- | --- | --- |
| render tile | 8×8 px (16×16 also measured) | blending unit |
| macro-tile | 8×4 render tiles = 64×32 px, `M = 32` | binning, sorting, data-locality unit; ≈1,000 per 1080p frame, ≈4,000 per 4K |
| `B_r` | 1,024 | Gaussians per rasterization batch; a macro-tile with `n` Gaussians spawns `⌈n / B_r⌉` units |
| `B_p` | 8,192 | Gaussians per binning batch |
| `B_d` | 64 | drain batch of the blending loop |
| `W × P` | 10 warps × 32 threads | one processing unit (CTA); one warp = one render tile at a time |
| local storage | ≈27 KB shared memory per unit | holds the whole 1,024-Gaussian batch |

### 1.2 Pipeline

**A. Projection and SH, one fused kernel.** Per Gaussian: camera transform, 2D covariance by the Jacobian, *Cholesky factor of the inverse covariance*, view direction, degree-3 SH. Outputs: 2D position, Cholesky conic, colour, and a visibility bitfield (1 bit per Gaussian) that both binning passes read, so culled Gaussians never reach an intersection test. This stage is 37–42% of HiGS's frame on 5–6 M-Gaussian scenes. Optional 32-byte SH (§1.2 F).

**B. Binning to macro-tiles (count, scan, fill).**
1. *Count.* One work group per batch of `B_p` Gaussians keeps a **private histogram with one counter per macro-tile** in local storage (possible because there are only 10³–4·10³ macro-tiles; a render-tile histogram would have 30,000–130,000 entries). The Gaussian–macro-tile test is a conservative **per-row ellipse-contour scan** (AccuTile, §3.2) on the opacity-threshold ellipse, computed from the Cholesky factors. Histograms are flushed as `u16` counts: an `N_B × N_M` matrix, `2 · N_B · N_M` bytes (`N_B = ⌈N_g / B_p⌉`).
2. *Scan.* A two-level prefix scan widens to 32 bits and yields per-macro-tile totals (the sort's segment boundaries) and one write base per (batch, macro-tile) cell.
3. *Fill.* Replays the same intersection and writes `(depth, gaussian id)` at the precomputed offset. **8 bytes per pair: `u32` depth key + `u32` id.** Depth is the raw IEEE-754 bits of the positive float, which sort correctly as unsigned integers.

No global composite-key sort exists anywhere. Binning is 0.10–0.13 ms at 1080p, 60–70% of the "intersection + sort" group.

**C. Segmented depth sort.** Each macro-tile's list is an independent segment; the key is the **32-bit depth alone** (the segment index is the tile), against gsplat's 64-bit `tile | depth`. Four 8-bit LSD radix passes per segment (CUB block radix ranking), in a size-tiered cascade:

| Tier | Block size (threads) | Segment size |
| --- | --- | --- |
| T0 | 64 | ≤ 1,024 (the majority) |
| T1 | 128 | 1,025–2,048 |
| T2 | 256 | 2,049–4,096 |
| T3 | 512 | 4,097–8,192; also emits overflow descriptors |

Segments over 8,192 are cut into 8,192-item blocks, sorted, and merged by a binary merge tree (GPU merge path, Green et al. 2012) driven by a device-side FIFO. All launches are asynchronous. The text calls the cascade "four-tier" in §4.4 and "three-tier" in §5.2.

**D. Macro-tile rasterization**, one unit per (macro-tile, batch):

*Phase 1, load and inline visibility (Algorithm 1).* The unit loads its ≤1,024 Gaussians into local storage in `K = ⌈B_r / P⌉ = 32` mini-batches of 32, converting each to the macro-tile's local frame. While loading, each Gaussian is tested against **all 32 render tiles** with a conservative overlap test on its opacity-threshold ellipse, giving a 32-bit per-Gaussian tile mask (two tile columns per instruction). A 5-stage butterfly **transposes** each 32×32 bit matrix so that the unit ends with, per render tile, `K` words whose bit `g` says "Gaussian `g` of this mini-batch touches this tile". Then one warp ORs the words per tile and compacts the non-empty, in-bounds tiles into a **tile work queue**.

*Phase 2, per-tile blending (Algorithm 2).* Each warp claims a tile from the queue and runs:

```
(R, G, B, T) ← (0, 0, 0, 1)                    # per pixel
ring ← ∅                                       # scheduling buffer, capacity 2·B_d
for k in 0 .. K−1:                             # mini-batches, in depth order
    ring.push_all(k·P + compact(mask[k][tile]))  # indices of visible Gaussians
    while |ring| ≥ B_d:
        blend(ring.pop(B_d))                   # fixed-size, 8× unrolled, branch-free
        if all pixels of the tile have T < ε: goto store
blend(ring.flush())
store: stream-store partial (R, G, B, T) for this (batch, tile)
```

The scheduling buffer decouples variable-rate mask iteration from fixed-rate blending. The blending core does ≈11 packed-half operations per pixel pair per Gaussian and 4 local loads per Gaussian; `dx` and `l0·dx` are hoisted out of the per-row work so only `dy` terms run per pixel pair. The transmittance test runs **once per drain batch, tile-unanimous**, not per Gaussian or per pixel. The value of `ε` is not given.

**E. Post-blend compositing.** A macro-tile's list may span several batches rasterized concurrently, each from `T = 1`. Alpha blending is associative over contiguous depth ranges (Porter–Duff), so `C = C₀ + T₀ C₁ + T₀ T₁ C₂ + …`, with early-out once `∏ Tᵢ < ε`. A separate kernel walks each render tile's batch chain in depth order, reading only slots flagged in a per-batch 32-bit active-tile mask. The partial buffer is dense: 16 KB per batch slot (32 tiles × 64 px × 4 channels × 2 bytes), `16 · N_R` KB for `N_R` batches.

**F. Numerics.** Everything is fp16, for memory traffic rather than arithmetic speed.
- **Cholesky conic.** With `Σ'⁻¹ = L Lᵀ`, `L = [[l0, 0], [l1, l2]]`: `q = (l0·dx + l1·dy)² + (l2·dy)²`. A sum of squares cannot go negative and has no mixed-sign cross term, unlike `A dx² + 2B dx dy + C dy²`.
- **Prescaled factors.** `l'ₖ = lₖ · √(log₂(e) / 2) · tile_size`, with `dx, dy` in tile units, so `α = o · exp2(−q')` is one base-2 exponential and no base conversion.
- **Macro-tile-relative coordinates** in tile units, `|x| ≤ 4`, `|y| ≤ 2` for pixels, so no product nears the fp16 range limit.
- **32-byte SH (optional, on by default in the benchmarks):** YCoCg-R, square-root gamma quantisation (6 bits luma, 4 bits chroma), per-basis percentile scaling computed from visible Gaussians; 192 → 32 bytes; cuts the projection kernel by 23% (7% of the frame at 1080p, 4% at 4K).

### 1.3 What Transfers

| HiGS mechanism | GPU-specific? | CPU analogue *[inferred]* |
| --- | --- | --- |
| Macro-tile binning, render-tile blending | No. Fully transfers. | Bin and sort at 64×32 px; blend 8×8 (AVX2: one 8-px row per `ymm`) or 16×8 (AVX-512). A macro-tile is one thread's task. |
| Per-batch private histogram, scan, fill | No | Per-thread `u16`/`u32` histogram over ~1,000 macro-tiles (2–4 KB, in L1), prefix over threads, deterministic fill. This is a standard parallel counting sort by macro-tile. |
| 32-bit depth key per segment | No | Sort 8-byte `(u32 depth bits, u32 id)` records per macro-tile; ≤1,024 records is 8 KB, entirely in L1. Each thread sorts the segment it is about to draw. |
| Tiered block sorts, merge tree, PDL | Yes (CTA sizing, async launch) | Pick the algorithm by segment size: insertion or sorting network for tiny, LSD radix for the rest. |
| Load batch into local storage once, reuse for 32 tiles | No | Gather the batch's raster records into a contiguous SoA block (9 `f32` per splat ≈ 36 KB per 1,024, L1/L2-resident) and reuse it for all 32 tiles. Removes the index → record indirection from the inner loop. |
| Inline per-Gaussian 32-bit tile mask | No | Compute the mask while gathering. For 4 tile rows, the ellipse's x-interval per row gives a run of bits. |
| Mask transpose (butterfly) | The butterfly is a warp trick | Not needed: for tile `t`, `_mm512_test_epi32_mask(masks, 1 << t)` over 16 Gaussians gives a 16-bit hit mask, and `VPCOMPRESSD` appends their indices to the scheduling buffer. AVX2: `movemask` plus a 256-entry shuffle LUT. |
| Scheduling buffer and fixed-size drain | No | Compacted index list per tile; blend in fixed chunks with no per-splat branches. |
| Tile-unanimous `T` test per drain batch | No | `movemask` of `T < ε` over the tile's vectors, once per chunk. |
| Units per batch run concurrently, composited afterwards | Mostly yes | A CPU thread should walk a macro-tile's batches **sequentially**, carrying `T`: no partial buffers, no post-blend pass, and saturation skips *all* later batches, including their gather and mask work, which HiGS's concurrent units cannot skip. Keep the split-and-composite form only for a macro-tile too heavy for one thread. |
| fp16 storage and arithmetic | Yes (`half2`); also [VIOLATES] R2, §1.4 | fp32 SoA. AVX2 has no fp16 arithmetic (F16C converts only; AVX512-FP16 needs Sapphire Rapids). |
| Cholesky conic, prescaled, `exp2` | No | Same; `q` is one `fmadd` chain per vector. |
| Fused projection + SH | No | One pass per Gaussian, SoA, vectorised across Gaussians. |
| Streaming stores for output | No | `_mm256_stream_ps` for the framebuffer if it is written once. |

A register count worth knowing *[inferred]*: an 8×8 tile's `R, G, B, T` state is 256 floats, exactly 16 `zmm` registers, which leaves 16 for the splat. With AVX2 the state does not fit in registers and lives in L1.

### 1.4 Image Semantics

| Aspect | HiGS | Rule |
| --- | --- | --- |
| Projection | Standard affine EWA "via Jacobian projection". No antialiasing, no per-pixel sort (stated). The 0.3 dilation is not mentioned; presumably gsplat's default *[inferred]*. | R6 [OK\*] if dilation is 0.3 |
| Extent | Opacity-threshold ellipse (`α = 1/255` contour), tested conservatively at macro-tile and render-tile level. No 3σ cap is mentioned. | R1 [OK] |
| Per-pixel `α < 1/255` skip | **Not stated.** The blend core is described as fixed-rate and branch-free; whether sub-threshold pixels inside a visible tile are masked out is not said. | R1 [?]. A CPU port must mask them (a branch-free `and`). |
| `α` cap | Says the reference applies `min(0.99, α)`, and faults Faster-GS for omitting it; HiGS presumably applies it *[inferred]*. | R5 [OK\*] |
| Order | Per-macro-tile sort on the exact 32-bit depth. Equal to the restriction of one global depth order **only if ties break the same way in every segment**; the fill order inside a batch is not specified. | R3 [OK\*]: sort by `(depth, id)`, or fill in id order and sort stably. |
| Early stop | When *all* pixels of a tile have `T < ε`, checked every 64 Gaussians; across batches when `∏ Tᵢ < ε`. Pixels below the threshold keep blending until then. | R4 [OK\*] if `ε ≤ 1e-4`: blending past the threshold is always allowed, and stopping with `T < 1e-4` already reached implies the next splat's `T (1 − α) < 1e-4`. |
| Precision | fp16 accumulators and operands. 67.03 dB PSNR against fp32 gsplat (RMS ≈ 0.1 of one 8-bit level). | R2 [VIOLATES] for small `ε`. *[inferred]* fp16 has 11 significand bits: `q` near 10 is off by ~5·10⁻³, so `α` by ~10⁻³–10⁻². |
| 32-byte SH | Lossy: 55.59 dB against fp32 gsplat. | R2 [VIOLATES], or [MODEL] if the decoded colours are taken as the scene. |

HiGS's own diagnosis of other systems against fp32 gsplat (Table 5, §5.3) is a useful map of deviations: Speedy-Splat and StopThePop reproduce it to ~94 dB; Inria 3DGS sits at 75 dB because its fixed 3σ tile bound omits above-threshold contributions of opaque Gaussians (allowed by R1); Faster-GS at 74 dB because it tests termination *after* compositing (allowed by R4) and omits the `min(0.99, α)` clamp ([VIOLATES] R5); FlashGS at 50 dB, attributed to its 8-bit pixel buffer.

### 1.5 Numbers

Hardware: RTX PRO 6000 Blackwell (188 SMs). Inria pre-trained models, 30K iterations, SH degree 3. Medians of 100 iterations over each scene's COLMAP test cameras (16–39). Baseline gsplat at commit `ed2557f`. HiGS uses 8×8 tiles and 32-byte SH.

**Tile–Gaussian pairs** (Table 1; gsplat and AccuTile at 8×8 render tiles with opacity-aware bounds, HiGS at macro-tiles):

| Scene | 1080p gsplat | AccuTile | HiGS | cut | 4K gsplat | AccuTile | HiGS | cut |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bicycle | 12.0M | 7.56M | 2.15M | 82% | 31.9M | 15.98M | 2.95M | 91% |
| bonsai | 6.6M | 4.16M | 0.74M | 89% | 21.2M | 11.98M | 1.21M | 94% |
| counter | 10.6M | 6.39M | 1.05M | 90% | 34.3M | 18.22M | 1.80M | 95% |
| garden | 11.9M | 8.22M | 2.60M | 78% | 29.5M | 16.99M | 3.41M | 88% |
| kitchen | 12.0M | 8.06M | 1.81M | 85% | 34.8M | 20.65M | 2.69M | 92% |
| room | 9.1M | 5.31M | 0.77M | 91% | 30.5M | 16.00M | 1.39M | 95% |
| stump | 8.4M | 5.39M | 1.45M | 83% | 22.9M | 12.16M | 2.03M | 91% |
| mean | 10.1M | 6.44M | 1.51M | 85% | 29.3M | 16.00M | 2.21M | 92% |

Macro-tile pairs grow 1.3–1.8× from 1080p to 4K; render-tile pairs 2.5–3.4×.

**Frame time, ms** (Table 2):

| Scene | Gaussians | 1080p 8×8 gsplat / HiGS | 1080p 16×16 gsplat / HiGS | 4K 8×8 gsplat / HiGS | 4K 16×16 gsplat / HiGS |
| --- | --- | --- | --- | --- | --- |
| bicycle | 6.1M | 3.51 / 0.76 | 2.81 / 0.89 | 8.13 / 1.05 | 4.88 / 1.16 |
| bonsai | 1.2M | 1.41 / 0.29 | 1.02 / 0.35 | 4.94 / 0.57 | 2.22 / 0.56 |
| counter | 1.2M | 2.22 / 0.36 | 1.38 / 0.43 | 7.36 / 0.68 | 3.35 / 0.72 |
| garden | 5.8M | 3.46 / 0.83 | 2.77 / 0.99 | 7.54 / 1.10 | 4.72 / 1.25 |
| kitchen | 1.9M | 2.66 / 0.49 | 1.80 / 0.59 | 7.90 / 0.82 | 4.07 / 0.90 |
| room | 1.6M | 1.94 / 0.34 | 1.28 / 0.41 | 6.75 / 0.66 | 3.05 / 0.66 |
| stump | 5.0M | 2.24 / 0.55 | 1.87 / 0.62 | 5.84 / 0.87 | 3.20 / 0.84 |
| mean | | 2.49 / 0.52 | 1.85 / 0.61 | 6.92 / 0.82 | 3.64 / 0.87 |

Matched 8×8: 4.8× at 1080p, 8.4× at 4K. Best tile size against best: 3.6× and 4.4×. HiGS is 13–22% slower with 16×16 tiles at 1080p.

**Sort stage, ms** (Table 3):

| Scene | pairs 64-bit / 32-bit | global CUB sort 1080p / 4K | CUB segmented 1080p / 4K | HiGS cascade 1080p / 4K |
| --- | --- | --- | --- | --- |
| bicycle | 12.0M / 2.15M | 1.19 / 3.92 | 0.15 / 0.28 | 0.07 / 0.07 |
| bonsai | 6.6M / 0.74M | 0.47 / 2.53 | 0.10 / 0.21 | 0.04 / 0.05 |
| counter | 10.6M / 1.05M | 1.03 / 4.17 | 0.11 / 0.25 | 0.06 / 0.06 |
| garden | 11.9M / 2.60M | 1.16 / 3.56 | 0.12 / 0.30 | 0.07 / 0.07 |
| kitchen | 12.0M / 1.81M | 1.16 / 4.24 | 0.11 / 0.29 | 0.06 / 0.06 |
| room | 9.1M / 0.77M | 0.80 / 3.65 | 0.10 / 0.27 | 0.04 / 0.05 |
| stump | 8.4M / 1.45M | 0.66 / 2.55 | 0.12 / 0.28 | 0.06 / 0.06 |

Most of the win is segmentation plus narrower keys (global → CUB segmented), not the custom cascade.

**Throughput, FPS, 1080p / 4K** (Table 4; every other system at 16×16 tiles, its fastest configuration, single tile-level order, no antialiasing):

| Scene | HiGS | FlashGS | Faster-GS | TC-GS | Speedy-Splat | StopThePop | gsplat | 3DGS |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bicycle | 1316 / 949 | 582 / 508 | 599 / 454 | 468 / 356 | 415 / 296 | 374 / 218 | 356 / 205 | 163 / 60 |
| bonsai | 3460 / 1745 | 1543 / 1121 | 1471 / 725 | 1443 / 839 | 1156 / 608 | 1036 / 481 | 981 / 448 | 557 / 167 |
| counter | 2809 / 1471 | 1212 / 746 | 1302 / 754 | 1242 / 643 | 925 / 456 | 789 / 317 | 725 / 298 | 343 / 110 |
| garden | 1199 / 907 | 591 / 480 | 559 / 426 | 466 / 336 | 418 / 278 | 375 / 225 | 360 / 212 | 222 / 94 |
| kitchen | 2049 / 1214 | 852 / 541 | 931 / 568 | 916 / 488 | 679 / 343 | 615 / 265 | 554 / 246 | 295 / 106 |
| room | 2967 / 1515 | 1466 / 907 | 1353 / 773 | 1232 / 708 | 934 / 497 | 809 / 348 | 782 / 328 | 331 / 104 |
| stump | 1818 / 1147 | 912 / 796 | 921 / 626 | 682 / 492 | 625 / 407 | 560 / 341 | 528 / 304 | 371 / 140 |
| mean | 1937 / 1214 | 893 / 670 | 897 / 588 | 765 / 499 | 643 / 385 | 573 / 293 | 541 / 275 | 286 / 102 |
| HiGS speedup | | 2.17 / 1.81 | 2.16 / 2.06 | 2.53 / 2.43 | 3.01 / 3.16 | 3.38 / 4.14 | 3.58 / 4.42 | 6.77 / 11.86 |

TC-GS here is the tensor-core blending paper (Liao et al., SIGGRAPH Asia 2025), run on Speedy-Splat's rasterizer. The Survey's "TC-GS" is a different, tri-plane compression paper.

**Stage shares** (Fig. 4, text). gsplat at 8×8 and 1080p: partitioning 46–60%, rasterization 26–33%; at 4K partitioning 61–73%. The global radix sort alone is 29–46% of gsplat's frame at 1080p and 44–57% at 4K. HiGS: projection + SH 37–42% on the 5.0–6.1 M scenes, rasterization 48–51% on the 1.2–1.9 M scenes, sort 30–41% of intersection + sort (0.04–0.07 ms at 1080p).

**Load imbalance** (Figs. 1, 3; garden-like 5.8 M scene, 1080p): gsplat's per-8×8-tile Gaussian count peaks at 2,485; a single scan line of macro-tiles reaches ≈11,000 Gaussians per macro-tile *(plot)*; after batching the per-unit peak is ≈340 per tile.

**Scaling** (Fig. 5, *nvcampus*, 5 M–75 M Gaussians): HiGS 1.25 → 9.97 ms at 1080p and 1.97 → 10.29 ms at 4K, roughly linear in count; lead over gsplat at 1080p falls from 4.2× to 2.9×; Inria 3DGS at 4K takes 9.85 → 70.67 ms.

**Quality** (Table 5): PSNR against fp32 gsplat, 1920×1080: HiGS without SH compression 67.03, with 55.59, FlashGS 49.74, Faster-GS 73.86, Speedy-Splat 94.43, StopThePop 94.37, 3DGS 75.04. Against ground truth all are 27.65–27.68 dB.

### 1.6 Gaps

Not given: the per-pixel alpha threshold handling, the value of `ε`, the dilation, the exact form of the render-tile overlap test ("conservative ... on its opacity-threshold ellipse"), the layout of the per-Gaussian local record, how the visibility bitfield culls (frustum? near plane? `o < 1/255`?), `N_eval` or `N_blend` counts, and any tie rule in the sort.

## 2. FlashGS

CUDA library on the Inria pipeline, 16×16 tiles. Three stages kept (preprocess, sort, render); the count pass, the prefix sum and `duplicateWithKeys` are fused into preprocessing.

### 2.1 Ideas

**Three redundancies in the reference's binning** (Fig. 5): the ellipse ignores opacity; the box bounds the *circle* of radius `3√λ_max`, not the ellipse; every tile in the box is emitted whether or not the ellipse touches it. On MatrixCity frames the assigned box covers 13–43 M tiles, the true ellipse box about 3.5–9 M, the ellipse itself about 2–5 M *(plot, Fig. 4)*. Fig. 8's example: box 16 tiles, GSCore's oriented box 8, exact 4.

**Opacity-aware radius** (Eqs. 1–3): with `α = α₀ exp(−r² / 2λ)` and threshold `τ = 1/255`, the extent along an axis of variance `λ` is `r = √(2 ln(α₀ / τ) λ)`. This is below `3√λ` exactly when `α₀ < e^4.5 / 255 ≈ 0.35`; above that FlashGS keeps 3σ, so its extent is `min(3σ, opacity-aware)`. In MatrixCity *smallcity* 65.1% of Gaussians have `α₀ < 0.35`; the opacity quantiles are 20% → 0.02, 40% → 0.09, 60% → 0.26, 80% → 0.80 (Fig. 6).

**Two-stage exact tile test** (§4.1, Algorithm 3): first a box tangent to the *ellipse* (not to its circumscribed circle); then, for each tile in the box:

```
if the ellipse centre lies in the tile: intersects
else for each of the 4 tile edges:
    chord ← (ellipse) ∩ (line through the edge)      # an interval on that line, or empty
    if chord overlaps the edge segment: intersects
not intersected
```

**Root-free overlap** (Eqs. 4–7). Substituting the edge's line into the ellipse gives `A s² + B s + C = 0` in the coordinate `s` along the line, `A > 0`, `Δ = B² − 4AC`. The chord is `[(−B − √Δ) / 2A, (−B + √Δ) / 2A]`; the edge is `[a, b]`. With `e₁ = 2A a + B`, `e₂ = 2A b + B`:

```
overlap ⇔ (e₁ ≤ 0 ∨ e₁² ≤ Δ) ∧ (e₂ ≥ 0 ∨ e₂² ≤ Δ)
```

No division, no square root. The paper says "if exists" for the chord; an implementation must also require `Δ ≥ 0` *[inferred]*. For the centred ellipse `a x² + 2b x y + c y² = t` and the vertical line `x = x₀`: `A = c`, `B = 2 b x₀`, `Δ = 4 ((b² − ac) x₀² + c t)` *[derived]*; swap `a` and `c` for a horizontal line.

**Fused preprocess** (Algorithm 4):
1. Cull unless `z_view > 0.2` and `opacity > 1/255`. Project, 2D covariance, pixel centre, tight box.
2. Box is a single tile: if the tile intersects the ellipse or holds the centre, take an output slot with **one global atomic add** and write key and value at once. No count pass, no prefix sum.
3. Box spans tiles: the 32 threads of the warp share the tile loop of that Gaussian ("the ellipse seldom covers more than 32 tiles").
4. **Evaluate SH only if some tile was valid**, then store depth, centre, conic and opacity.

The key is "tile index and depth"; bit widths are not given. The pair buffer is allocated once (the Survey notes `32 × 2²⁰` entries).

**Render kernel.**
- *Software pipelining* (Fig. 12): while computing splat `i`, the features of `i+1` and the index of `i+2` are being fetched, hiding two dependent memory latencies.
- *Divergence control*: checks move to coarser granularity; "we move the opacity check to the preprocessing stage ... replacing the per-pixel conditional checks during rendering".
- *Coarse partition*: one thread handles several pixels so the compiler can share subexpressions.
- *Base-2 exponential in log form*: "converting the direct multiplication in the exponential expression to logarithmic form, we first perform addition and then exponential", so the exponent is one FMA and the exponential is the GPU's approximate `ex2`. Read literally this is `α = exp2(log₂(o) − q')`, with `log₂(o)` stored per splat *[inferred]*.
- Kernel parameters go in constant memory; no allocation per frame.

### 2.2 What Transfers

| FlashGS mechanism | GPU-specific? | CPU analogue *[inferred]* |
| --- | --- | --- |
| Opacity-aware extent, ellipse-tangent box, exact tile test | No | Same formulas; test all tiles of a small footprint in one vector and take the mask. |
| Root-free interval test | No | Pure mul/compare, vectorises across tiles or across Gaussians. |
| Atomic slot allocation instead of count + scan | Partly | Per-thread output buffers, concatenated; or keep count + scan, which is cheap at macro-tile granularity. A global atomic per pair would bounce a cache line. |
| Warp-shared loop for multi-tile Gaussians | Yes | Not needed; a scalar loop or one vector over the tile row. |
| SH only after culling | No | Same. Go further: evaluate a splat's colour only when it is first blended. |
| Software pipelining of fetches | The form is GPU-specific | `_mm_prefetch` of record `i+k`, or remove the indirection by gathering each batch once (§1.3). |
| Checks at coarse granularity | No | Mask arithmetic per vector, one termination test per tile chunk. |
| Log-domain opacity, `exp2` | No | `e = log₂o − q'`; test `e ≥ −log₂ 255` on the whole vector *before* the exponential and skip it if no lane passes; clamp with `min(e, log₂ cap)`; polynomial `exp2` with a proved error bound. |
| Constant memory, static buffers | Partly | Arenas sized once per scene and resolution. |

### 2.3 Image Semantics

| Aspect | FlashGS | Rule |
| --- | --- | --- |
| Extent | `min(3σ, α = 1/255 contour)`, exact tile set of that ellipse | R1 [OK]: every dropped pixel has `α < 1/255` or `q ≥ 9`. |
| Gaussian cull | `z > 0.2`, `o > 1/255` | R1, R6 [OK] |
| Per-pixel `α < 1/255` skip | **Ambiguous.** §5.2.2 can be read as removing the per-pixel check. If so, sub-threshold pixels inside an intersecting tile are blended. | R1 [?]; [VIOLATES] if removed. Keep the per-pixel mask. |
| `exp` | approximate base-2 instruction | R2 [OK\*] with an error bound |
| Order, cap, stop | Not restated; the paper claims "no accuracy loss" and equal PSNR on its frames (31.52 and 32.83 dB on both renderers). | R3–R5 [?], presumably the reference's |
| Output | HiGS reports an 8-bit pixel buffer, 49.74 dB against fp32 gsplat. The Survey measures a per-view PSNR up to 0.076 dB from Inria's on Truck, and on Bicycle a median paired difference of −0.126 dB (scene median 23.88 against 24.28 dB, §5.3). | Byte rounding is allowed once at the end; a deviation of this size suggests more than rounding. Cause not established by any of the papers. |

### 2.4 Numbers

Hardware: RTX 3090 (most), A100. Models trained 30K iterations with 3DGS. Times in ms (Table 1):

| | Truck 1080p | Truck 4K | Train 1080p | Train 4K | Playroom 1080p | Playroom 4K | DrJohnson 1080p | DrJohnson 4K | MatrixCity 1080p | MatrixCity 4K | Rubble 4608×3456 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| avg FlashGS / 3DGS | 2.22 / 8.21 | 3.46 / 24.19 | 1.93 / 7.82 | 3.32 / 12.82 | 1.44 / 6.83 | 2.72 / 10.74 | 1.63 / 9.11 | 2.99 / 28.74 | 3.22 / 20.90 | 4.90 / 66.55 | 6.19 / 44.11 |
| max FlashGS / 3DGS | 4.44 / 10.18 | 4.65 / 29.87 | 3.48 / 12.82 | 4.22 / 42.73 | 2.92 / 10.74 | 4.69 / 32.11 | 4.95 / 16.92 | 6.91 / 57.67 | 4.77 / 40.74 | 7.25 / 140.52 | 9.32 / 67.57 |
| avg speedup | 3.76 | 7.01 | 4.20 | 7.48 | 4.92 | 7.86 | 6.18 | 9.99 | 6.56 | 13.64 | 7.41 |
| max speedup | 4.74 | 8.60 | 6.89 | 11.51 | 7.91 | 11.16 | 14.99 | 21.66 | 13.49 | 30.53 | 14.10 |
| min speedup | 2.29 | 5.53 | 2.19 | 4.46 | 3.16 | 5.69 | 3.07 | 6.39 | 3.92 | 7.30 | 5.23 |
| avg FlashGS, A100 | 3.37 | 4.87 | 3.05 | 4.58 | 2.36 | 3.98 | 2.59 | 4.35 | 4.18 | 6.55 | 8.08 |

(The Train 4K 3DGS average is printed as 12.82, which contradicts the 7.48× speedup beside it; ≈24.8 would be consistent.) Headline: 7.2× mean over 11 scene/resolution cases, 2.29×–30.53× per frame; slowest frame 9.32 ms. The A100 is 1.43× slower than the 3090 on average, which the authors attribute to the render stage being bound by FP32 throughput (19.5 against 35.6 TFLOPS), not by memory bandwidth.

Stage shares (Fig. 13, averages): FlashGS preprocess 19.6%, sort 29.1%, render 47.6%; 3DGS 13.2%, 25.4%, 59.6%. 3DGS on MatrixCity (Fig. 3): render ≈ 60–70%, sort + duplicate ≈ 20%, preprocess < 10%.

Workload, normalised to 3DGS (Figs. 14, 15):

| Frame | rendered pairs | instructions per pair | render instructions | preprocess memory transactions |
| --- | --- | --- | --- | --- |
| MatrixCity 4K-227 | 0.04 | 0.31 | 0.01 | 0.22 |
| DrJohnson 4K-221 | 0.07 | 0.29 | 0.02 | 0.13 |
| Rubble 4K-744 | 0.10 | 0.32 | 0.03 | 0.23 |
| Truck 1080p-227 | 0.28 | 0.34 | 0.09 | 0.52 |
| Train 1080p-159 | 0.32 | 0.28 | 0.09 | 0.57 |
| Playroom 1080p-50 | 0.27 | 0.33 | 0.09 | 0.48 |

So exact intersection removes 68–96% of pairs, and the kernel work per pair falls by a further 67–71%.

Pairs and memory on MatrixCity frame 800, A100 (Table 2): 3DGS 56,148,670 pairs, 7.86 → 13.45 GB; gsplat 56,996,302 (`packed=False`, 4.52 → 10.75 GB) and 56,998,101 (`packed=True`, → 9.83 GB); FlashGS **3,436,142** pairs (16.3× fewer), 6.83 GB before and after. The same frame's time is given as 40.225 → 10.89 ms in Figs. 1 and 17 and as 40.744 → 4.749 ms (8.57×) in Fig. 16 and its text; the paper is inconsistent.

GSCore, quoted for comparison: 1.86× from an oriented-box test (1.71×) plus subtile skipping (a further 15%).

## 3. Speedy-Splat

Two lossless binning methods (SnugBox, AccuTile), drop-in on the Inria rasterizer with 16×16 tiles and an unchanged pixel loop, plus two training-time pruning methods.

### 3.1 SnugBox: the Exact Box of the Threshold Ellipse

A splat contributes at a pixel only if `α > 1/255`, that is `dᵀ Σ'⁻¹ d < t` with

```
t = 2 ln(255 · o)                     (Eqs. 9, 11)
```

With `Σ'⁻¹ = [[a, b], [b, c]]` and `d = (x_d, y_d)` the boundary is `t = a x_d² + 2b x_d y_d + c y_d²` (Eq. 14). Solving for `y_d` (Eq. 15) and setting `∂y_d / ∂x_d = 0` (Eq. 16):

```
y_d = (−b x_d ± √((b² − ac) x_d² + t c)) / c
x_d at the y-extremes = ± √(−b² t / ((b² − ac) a))
```

and symmetrically for `x`. Substituting, the half-extents reduce to `x_max = √(t c / (ac − b²)) = √(t Σ'_xx)` and `y_max = √(t a / (ac − b²)) = √(t Σ'_yy)` *[derived; the paper stops at Eqs. 15–16]*, reached at `y_d = −b x_d / c` and `x_d = −b y_d / a`. So the tight box needs only the diagonal of the 2D covariance and `t`. Edges are converted to tile indices by dividing by the tile size, rounding and clipping, as in the reference. Constant cost, run twice (count, then emit).

Note there is **no 3σ cap**: for `o > 0.353`, `t > 9`, up to `t = 2 ln 255 ≈ 11.08` (3.33σ) at `o = 1`. Speedy therefore draws opaque splats in tiles the reference's box misses.

### 3.2 AccuTile: the Exact Tile Set, Row by Row

Iterate over tile rows of the SnugBox tile rectangle, or columns, whichever is fewer. Within a row, the ellipse's horizontal extent is determined by at most: its two intersections with the row's lower boundary line, its two with the upper line, and the box's leftmost and rightmost points if they fall in the row. Each boundary line is shared by two rows, so each row costs one new line (two points, one square root).

```
count ← 0
line_lo ← lower boundary of the first row
if line_lo ≥ box.bottom: i_lo ← intersections(line_lo, ellipse)      # Eq. 15 solved for x
for each tile row r:
    line_hi ← upper boundary of r
    if line_hi ≤ box.top: i_hi ← intersections(line_hi, ellipse)
    e_min ← box.left  if the ellipse's leftmost point lies in r  else min(i_lo, i_hi)
    e_max ← box.right if the ellipse's rightmost point lies in r else max(i_lo, i_hi)
    (tile_min, tile_max) ← to_tiles(e_min, e_max)
    count += tile_max − tile_min;  emit tiles [tile_min, tile_max) of row r
    i_lo ← i_hi
```

A boundary line outside the box has no intersections and contributes nothing to the min/max (the pseudocode leaves this implicit). Correctness is argued by cases in Appendix A.1: with no extreme point inside the row, the boundary is monotone on each side, so the extreme lies on a boundary line. Time is proportional to the shorter side of the tile rectangle for counting and to the tile count for emitting.

### 3.3 Pruning (Training Time)

Score `Ũᵢ = (∇_{gᵢ} I)²` summed over pixels and views, where `gᵢ` is the splat's projected value: a reparameterisation of PUP 3D-GS's Hessian score that needs one scalar per Gaussian (36× less memory). *Soft pruning*: remove 80% just before each opacity reset at iterations 6000, 9000, 12000. *Hard pruning*: remove 30% every 3,000 iterations from 15,000. Together 10.6× fewer Gaussians. PSNR on Mip-NeRF 360 falls from 27.55 to 26.94, LPIPS rises from 0.221 to 0.296.

### 3.4 Transfer and Semantics

| Mechanism | Transfers? | Rule |
| --- | --- | --- |
| SnugBox | Yes; two square roots per Gaussian, vectorises across Gaussians | R1 [OK]: drops only pixels with `α < 1/255` |
| AccuTile | Yes; at macro-tile level (as HiGS does) and again for the 4 tile rows of the in-batch mask | R1 [OK] |
| Extent beyond 3σ for `o > 0.353` | n/a | R1 [OK]: drawing at `q ≥ 9` is allowed when `α ≥ 1/255` |
| Pixel loop | Unchanged from Inria: `α < 1/255` skip, `min(0.99)`, `T < 1e-4` stop, global sort | R2–R5 [OK] |
| Pruning | It is training | [MODEL] |

The tests use continuous tile rectangles. Pixel samples lie at integer coordinates, so a tile's samples span 15 px, not 16; testing against the sample rectangle is slightly tighter and still exact *[inferred]*.

StopThePop's tile-based culling, by contrast, tests every candidate tile and, per its own code comments as reported here, **needs a padded alpha threshold to avoid under-counting** tiles; run without padding it drops contributing pairs ([VIOLATES] R1) and its small downstream lead over AccuTile disappears when padded (Appendix A.4).

### 3.5 Numbers

Hardware: RTX A5000. 13 scenes (9 Mip-NeRF 360, train/truck, drjohnson/playroom), each model trained per method; times are means over three runs of 20 test-set renders. Resolution is not stated (presumably the 3DGS evaluation defaults).

Per-function time, ms, mean over scenes; each row adds to the previous (Table 1):

| Method | Preprocess | Inclusive sum | Duplicate with keys | Radix sort | Identify ranges | Render | Overall |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline | 0.665 | 0.045 | 0.570 | 1.551 | 0.082 | 4.483 | 7.478 |
| + SnugBox | 0.656 | 0.046 | 0.208 (2.74×) | 0.729 (2.13×) | 0.041 | 2.344 (1.91×) | 4.102 (1.82×) |
| + AccuTile | 0.668 | 0.046 | 0.221 (2.58×) | 0.612 (2.53×) | 0.035 | 2.062 (2.18×) | 3.748 (2.00×) |
| + Soft pruning | 0.370 | 0.030 | 0.146 | 0.404 | 0.024 | 1.337 (3.35×) | 2.381 (3.14×) |
| + Hard pruning | 0.091 | 0.016 | 0.090 | 0.215 | 0.013 | 0.619 (7.25×) | 1.114 (6.71×) |

Sort and render time fall ≈2.5× and ≈2.2× from binning alone, so in the reference **more than half of the sorting and per-pixel work is spent outside the α ≥ 1/255 ellipse**. Render is 60% of the baseline and still 55% after both.

| Method (Table 2) | Gaussians | FPS | Train min |
| --- | --- | --- | --- |
| Baseline | 2.93M | 134 | 23.2 |
| + SnugBox | 2.97M | 244 (1.82×) | 21.2 |
| + AccuTile | 2.97M | 267 (1.99×) | 21.0 |
| + Soft | 1.64M | 420 (3.14×) | 17.5 |
| + Hard | 0.28M | 898 (6.71×) | 15.7 |

FPS per scene (Table 12):

| | bicycle | bonsai | counter | flowers | garden | kitchen | room | stump | treehill | train | truck | drjohnson | playroom |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline | 71 | 201 | 142 | 164 | 91 | 117 | 140 | 141 | 138 | 200 | 185 | 126 | 172 |
| + SnugBox | 154 | 358 | 276 | 267 | 146 | 197 | 301 | 228 | 247 | 320 | 282 | 301 | 335 |
| + AccuTile | 168 | 413 | 330 | 283 | 155 | 221 | 315 | 248 | 272 | 343 | 294 | 332 | 378 |
| + Soft | 241 | 601 | 505 | 419 | 255 | 425 | 549 | 379 | 423 | 518 | 477 | 497 | 612 |
| + Hard | 662 | 978 | 842 | 825 | 640 | 809 | 942 | 724 | 957 | 1392 | 1149 | 1122 | 1277 |

Against StopThePop's tile-based culling with warp-level load balancing, unpadded (Table 7): Preprocess 0.811 against AccuTile's 0.659 ms; Duplicate 0.450 against 0.194; sort 0.609 against 0.610; render 2.027 against 2.042; overall 4.051 (1.84×) against 3.660 (2.04×). AccuTile wins on all 13 scenes (Table 8), for example bicycle 14.034 → 6.609 (culling) → 5.880 ms (AccuTile).

## 4. PolySplat

Forward-only CUDA rasterizer in FlashGS's lineage (same build recipe and licence, an ellipse intersection test inside a projected box, 16×16 tiles, global `(tile, depth)` key sort); that its predicate is FlashGS's is *[inferred]*. Its contributions are scheduling and memory staging, plus a wider benchmark. Semantics are stated only as "canonical sort-then-blend"; thresholds, cap, stop rule and key widths are not given.

### 4.1 Ideas

**Workload regimes.** Rankings flip with (Gaussian count, resolution). FlashGS / gsplat time ratio on Tanks & Temples (Table 1; below 1 means FlashGS wins):

| Scene | high-res 7k | high-res 30k | low-res 7k | low-res 30k |
| --- | --- | --- | --- | --- |
| train | 0.703 | 0.818 | 0.922 | **1.079** |
| truck | 0.716 | 0.758 | 0.999 | **1.066** |
| church | 0.654 | 0.737 | 0.997 | **1.109** |

gsplat beats FlashGS on 9 of the 63 targets added beyond the canonical 13, all with long edge ≤ 2K and ≥ 0.5 M Gaussians. Cause: per-Gaussian tile coverage is heavy-tailed and mostly small. **The median Gaussian covers 3–5 tiles; 7.2–20.9% touch one tile; 77.8–84.8% touch 2–31**; so one-Gaussian-per-warp emission uses under a third of the lanes.

**Three-way tile-key emission** (§4), by the tile count `t` of the Gaussian's box:

| Path | When | How |
| --- | --- | --- |
| Single-tile | `t = 1` | One ellipse test per lane; on a hit, one atomic add claims the slot. One Gaussian per lane. |
| Flatten | `2 ≤ t < 128` | A warp-wide inclusive prefix sum of tile counts `C_ℓ` turns 32 Gaussians' tile lists into one 1D queue; task `q = 32b + ℓ` goes to lane `ℓ`; a six-step binary search finds the owner with `C_owner > q`; `q − p_owner` maps to row and column by reciprocal multiplication with an integer correction. If at most two lanes of a warp have flatten work, they use the sweep instead. |
| Sweep | `t ≥ 128` | A warp sweeps an 8×4 tile window across the box. From `t ≥ 1024` the four warps of a 128-thread block take disjoint tile rows. |

**Asynchronous staging in the render kernel** (§5.1). Blending needs **40 bytes per Gaussian**, read by gather. Batches of 32 Gaussians (1,280 bytes) are copied into alternating local buffers while the previous batch is shaded: double buffering. One warp per 16×16 tile, 8 pixels per thread, so a batch is 8,192 pixel–Gaussian interactions.

**Persistent kernel with a global atomic tile counter** (§5.2). Instead of one block per tile, a fixed grid of blocks (`SMs × K`) loops: finish a tile, fetch the next index by atomic increment. The tail is then bounded by the single heaviest tile rather than by where the hardware scheduler happened to place heavy tiles. Measured skew: **the top 1% of tiles hold 5–8% of all (tile, Gaussian) interactions; the heaviest tile is up to 21× the median**.

### 4.2 What Transfers

| PolySplat mechanism | GPU-specific? | CPU analogue *[inferred]* |
| --- | --- | --- |
| Lane-saturating flatten | Yes | A CPU core has no idle lanes to fill. What transfers is the *statistics*: specialise by footprint. One-tile (or one-macro-tile) splats skip the row scan; small footprints get all their tile tests in one vector; large ones use the row scan. |
| Double-buffered staging | The mechanism is GPU-specific; the bottleneck is not | The gather of 40-byte records through a sorted index list is the same cache-miss chain. Gather each batch into contiguous SoA once (§1.3), or prefetch ahead. This was PolySplat's largest single component (+50% when disabled). |
| Persistent blocks, atomic dispatch | No | A shared `fetch_add` counter over macro-tiles, optionally ordered heaviest first. With 4–16 threads and a 21× skew a static split is far worse than on 132 SMs, where it cost only 2–3%. |
| Regime-stratified benchmark | No | Benchmark across (count, resolution) cells, including many small splats at low resolution, where binning dominates. |

### 4.3 Numbers

Hardware: H100 PCIe 80 GB (132 SMs); host dual Xeon Gold 6448Y, said to be irrelevant since only the rasterization call is timed. 76 targets from 72 scenes in 12 dataset groups, 1,518 cameras (every 20th), 0.1 M–56.5 M Gaussians, long edge 960–9,288 px; 10 warm-up and 50 timed calls per camera. Comparators: FlashGS `cdfc4e4`, gsplat 1.4.0, Flash3DGS `83b6524`, Inria 3DGS.

| | vs FlashGS | vs gsplat | vs Flash3DGS | vs 3DGS |
| --- | --- | --- | --- | --- |
| H100 | 1.42× | 2.47× | 5.18× | 7.87× |
| H20 | 1.36× | 2.39× | 4.99× | 7.49× |
| A800 | 1.34× | 2.34× | 4.79× | 7.39× |
| RTX 4090 D | 1.24× | 2.21× | 4.54× | 6.80× |
| A40 | 1.18× | 2.09× | 4.39× | 6.61× |

(Geometric means balanced over datasets, Table 3.) Faster than FlashGS on all 76 targets; per-dataset mean FlashGS/PolySplat ratios (Fig. 4): worldengine 1.34, zipnerf 1.40, seathru-nerf 1.51, tanksandtemples 1.57, nerfstudio 1.42, 3dgs-canonical 1.40, llff 1.58, dl3dv 1.48, mill19 1.21, urbanscene3d 1.22, h3dgs 1.64, eyeful 1.24. A single call ranges from 0.63 ms (worldengine_navtest, 0.10 M Gaussians) to 96.4 ms (eyeful, Inria 3DGS).

Stage shares, dataset-balanced: preprocess 27.94%, sort 25.54%, render 46.52%. The **global sort is the remaining ceiling**: on Garden it is 23.61%, 22.03%, 28.21%, 46.90%, 49.80% of the frame on H100, H20, A800, 4090 D, A40, and grows as memory bandwidth falls. HiGS removes exactly this stage.

Ablations, each against the full system (Table 4):

| Change | dataset-balanced | target-balanced | slower on |
| --- | --- | --- | --- |
| One Gaussian per warp for multi-tile | +29.52% | +31.05% | 76/76 |
| Force the flatten path | +20.94% | +15.27% | 76/76 |
| Disable staging/batching | +50.17% | +70.43% | 76/76 |
| Static per-tile blocks | +2.32% | +2.63% | 70/76 |

On 9K Rubble forcing flatten costs +39.69% (8.03 → 11.22 ms).

Case study: Mill19 Rubble, 3.19 M Gaussians, 9216×6912, 360 frames at 60 Hz. gsplat renders in 35.37 ms median (38.00 max), misses 99.72% of vsync deadlines, delivers 28.13 fps, peaks at 3.22 s latency. PolySplat renders in at most 11.58 ms and misses none. Peak GPU memory 0.3–28 GB over the suite (h3dgs campus_full, 56.5 M Gaussians, is the largest).

Quality: dataset-balanced PSNR/SSIM 24.03 dB / 0.7430 against 24.04 / 0.7431 for Inria 3DGS. That is "lossless" at the PSNR level, not a per-pixel equivalence claim.

## 5. The Survey

### 5.1 Taxonomy

Three layers (algorithms, GPU runtimes, architectural support), each study placed by three questions: *where* on the path it intervenes, *what* physical workload it changes (the five counts of §0, plus bytes, DRAM traffic, synchronisation), *how* (prune or filter, compact encoding, reorganise schedule or layout, reuse cached results, map to hardware). 104 references; 62 studies audited. Only 50.8% of the audited papers report workload counts and stage timing together with quality and end-to-end time.

### 5.2 CPU and Mobile Systems

**The survey lists no CPU software rasterizer and no CPU timing.** The only CPU roles in it are host memory tiers for training (CLM, GS-Scale, TideGS) and CPU–GPU streaming for level of detail (Hierarchical 3DGS). Its mobile entries all target mobile GPUs, and it tabulates no frame rates for them:

| System | What it does | Note |
| --- | --- | --- |
| Mobile-GS (Du et al., ICLR 2026) | Unordered (sort-free) blending, compact attributes, light decoding | [VIOLATES] R3. Distinguishes cold from thermally constrained sustained runs. |
| Seele (Zhu et al., CVPR 2026) | View-dependent preprocessing and fine-grained contribution checks during rasterization | lowers `N_eval`; details not in the survey |
| Flux-GS (Du et al., ECCV 2026) | Monte Carlo energy aggregation and compaction | [MODEL]; ≈1.2–5.8× matched speedup over its settings *(plot, Fig. 4)* |
| Mobile Avatars (Zhan et al., CVPR 2026) | Pruned local blendshapes | dynamic scenes |
| MetaSapiens (Lin et al., ASPLOS 2025) | Efficiency-aware pruning and foveated rendering (listed under adaptive activation, for VR) | [VIOLATES] (foveation) |

Edge accelerators are in §5.5.

### 5.3 Workload Characterisation (the Survey's Own Measurements, RTX 3090)

Scenes: Bicycle 6,131,954, Bonsai 1,244,819, Truck 2,541,226, DrJohnson 3,405,153 Gaussians (30K checkpoints), rendered about 800 px wide unless stated, 16 views each.

**Tile width sweep, same code, same scenes** (Fig. 6 *(plot)*, relative to 16 px):

| Tile width | 8 | 12 | 16 | 24 | 32 |
| --- | --- | --- | --- | --- | --- |
| `N_pair` | ≈2.5 | ≈1.45 | 1 | ≈0.7 | ≈0.55 |
| `N_eval` | ≈0.65 | ≈0.8 | 1 | ≈1.5 | ≈2.1 |
| `N_blend` | 1 | 1 | 1 | 1 | 1 |

`N_blend` does not depend on the tile size, so all of the variation is waste of one kind or the other. Median forward time, normalised per view to 16 px (Table S6):

| Scene | width | 8 px | 12 px | 16 px | 24 px | 32 px |
| --- | --- | --- | --- | --- | --- | --- |
| Bicycle | 800 | 1.136 | **0.975** | 1.000 | 1.222 | 1.525 |
| Bicycle | 1600 | 1.470 | 1.135 | **1.000** | 1.104 | 1.315 |
| Bonsai | 800 | 1.121 | **0.982** | 1.000 | 1.237 | 1.546 |
| Bonsai | 1600 | 1.574 | 1.167 | **1.000** | 1.047 | 1.208 |
| Truck | 800 | 1.166 | 1.002 | **1.000** | 1.199 | 1.537 |
| Truck | 1600 | 1.588 | 1.168 | **1.000** | 1.039 | 1.203 |
| DrJohnson | 800 | 1.299 | 1.067 | **1.000** | 1.134 | 1.293 |
| DrJohnson | 1600 | 1.635 | 1.209 | **1.000** | 1.005 | 1.098 |

An intermediate width beats both ends on 127 of 128 views. Tile-list imbalance (P99 / median list length per view) has a median of about 4–4.5 and reaches 10, at every tile width *(plot)*: uniform tiling cannot balance load.

**What predicts time** (Fig. 7, 320 configuration–view points, log–log fits): `N_active → N_pair` R² = 0.27 (ρ = 0.51); `N_pair → sort time` R² = 0.9989 (ρ = 0.9999); `N_eval → raster time` R² = 0.82 (ρ = 0.89). Ranges *(plot)*: `N_pair` 10⁶–2·10⁷, `N_eval` 2·10⁸–2·10⁹, sort 0.1–3 ms, raster 1–20 ms. So `N_eval / N_pair` is of order 100 of the 256 pixels of a 16×16 tile.

**Six backends, same model, same views** (Truck 800×446; `N_active` ≈ 0.9–1.0 M everywhere; pairs *(plot)*: Inria ≈ 3.8 M, StopThePop ≈ 3.9 M, gsplat ≈ 2.2 M, Speedy ≈ 1.9 M, FlashGS ≈ 1.7 M, Faster-GS ≈ 1.7 M). Median forward ms, with scene-median PSNR in brackets where it differs from Inria (Table S3):

| Backend | Bicycle (25 views) | Bonsai (37) | Truck (32) | DrJohnson (33) |
| --- | --- | --- | --- | --- |
| Inria (Graphdeco) | 7.00 | 2.35 | 4.18 | 3.26 |
| gsplat | 6.48 | 2.40 [−0.03] | 3.79 [−0.03] | 2.20 |
| FlashGS | 4.00 [−0.40] | 1.53 [−0.05] | 2.39 [−0.04] | 1.06 [−0.13] |
| StopThePop | 7.04 | 2.43 | 4.18 | 3.33 |
| Speedy-Splat | 4.79 | 1.86 | 2.86 | 1.65 |
| Faster-GS | 3.94 | 1.27 | 2.18 [−0.01] | 1.26 |

Speedy-Splat and StopThePop match Inria's scores exactly; FlashGS does not.

**Fewer pairs is not faster by itself.** gsplat emits ≈42% fewer pairs than Inria at the median on Truck, yet is 4% faster and moves 19% more DRAM bytes, and is slower on 28 of 127 views. The cause is its "packed" mode, which copies visible positions, opacities and SH into temporary arrays, about a quarter of its memory traffic. Reading SH by index instead (Table 5; P95 forward ms dense / packed / indexed): Bicycle-800 5.941 / 6.312 / 5.412; Bicycle-1920 8.091 / 8.539 / 7.606; Bonsai-800 2.661 / 2.933 / 2.658; Truck-800 3.348 / 3.724 / 3.201; DrJohnson-800 7.969 / 8.935 / 8.034. Indexed is 8.2–14.3% faster than packed at P95, the gather step falls from 1.27 to 0.068 ms on Bicycle, and DRAM traffic falls 8.0–28.0%. The gain is larger for degree 3 (192 bytes per Gaussian) than degree 0 (12 bytes). Decoding a compressed codebook every frame instead of at load adds ≈3.4 ms per frame on Truck (CompGS).

gsplat kernel times on Bicycle at width 800 / 1920 (Table S4, profiled): gather 1.27 / 1.22, view 0.17, SH 0.46, projection 0.71, sorting 1.09 / 1.78, blending ≈4.1 / ≈4.8, other 0.19 ms.

**Defaults that silently change the image.** gsplat's near plane is 0.01, Inria's 0.2: on an interpolated pose the mean absolute RGB difference between the two is 0.169 (Truck) and 0.108 (Bicycle), falling to 1.3·10⁻⁴ and 3.4·10⁻⁵ once the planes agree. **Radius clipping at 2 px** (dropping splats with small projected radius) passes the survey's quality bounds (≤0.2 dB, ≤0.005 SSIM, ≤0.01 LPIPS) on only 93 of 127 photographs at width 800 (Bicycle 4/25, Truck 19/32) and 107 at width 1920.

**Tails.** Along 12 camera routes of 97 poses, a backend can meet a 120 Hz budget at P95 and still miss it at P99 (DrJohnson route 0, width 800: P50/P95/P99 2.60 / 9.26 / 10.97 ms for packed gsplat). Report P99 over trajectories, not view means.

### 5.4 Rendering Techniques Catalogued Beyond the Four System Papers

Binning, culling, scheduling (image-preserving unless noted):
- **AdR-Gaussian** (Wang, Yi, Ma, SIGGRAPH Asia 2024): opacity-adaptive radius and tight axis-aligned boxes from the covariance diagonal; ≈3× at ≈77% fewer pairs *(plot)*.
- **Easily Integrable Improvements** (Diels et al., IEEE SPL 2025): tighter culling, adaptive tiling, cheaper response evaluation on the unchanged representation.
- **Balanced 3DGS** (Gui et al., arXiv 2412.17378): dynamic inter-block tile dispatch, Gaussian-parallel rendering across warp lanes with prefix-product transmittance, 4-pixel scheduling units.
- **Local-GS** (Luo et al., arXiv 2606.16566): tile-local warp coherence; hoists shared Gaussian parameters, culls inactive candidates per warp, coherent pixel blending; ≈1.5× with pair counts unchanged *(plot)*.
- **Faster-GS** (Hahlbohm et al., CVPR 2026): fused preprocessing, Gaussian-centric backward pass, locality-preserving parameter order (spatially adjacent Gaussians adjacent in memory). Omits the 0.99 clamp per HiGS ([VIOLATES] R5).
- **Splatshop** (Schütz et al., CGF/HPG 2025; via HiGS): sort visible splats by 32-bit depth first, then a 16-bit tile-id sort of the fragments; sort cost down 1.5–1.9×.
- **TC-GS, tensor cores** (Liao et al., SIGGRAPH Asia 2025; via HiGS): the blending exponent as a matrix product with a global-to-local coordinate shift; up to 2.1× over 3DGS.
- **StopThePop** (Radl et al., SIGGRAPH 2024): opacity-aware tile culling, plus hierarchical per-pixel resorting (per-ray depth) at ≈4% overhead. The culling is R1 [OK\*] (needs padding, §3.4); the resorting [VIOLATES] R3.
- **GSCore** (Lee et al., ASPLOS 2024): oriented-box intersection, hierarchical sort, **subtile bitmaps** that skip uncovered parts of a tile.
- **FLICKER** (Ou et al., DATE 2026): hierarchical contribution tests over smaller subtiles.
- **GS-TG** (Jo and Park, DAC 2025): sort once per group of tiles, rasterize per tile with a per-Gaussian bitmask. HiGS's closest ancestor; its authors found the bitmask too slow to build on a GPU.
- **GCC** (Pei et al., MICRO 2025): Gaussian-wise processing with early rejection before attribute fetch; streams attributes and stops reading after a failed contribution test.
- **STREAMINGGS** (Zhang et al., DAC 2025): voxel ordering and hierarchical filtering on compact geometry before fetching full attributes.
- **129 FPS Full-HD accelerator** (Chang and Chang, TVCG 2026): pixel filtering with pre-pruned, quantised, low-order SH.
- **DeGS** (Pei et al., MICRO 2026): separates workload parsing from execution and repacks tasks into conflict-free packets.
- **VR-Pipe** (Lee et al., HPCA 2025): early termination, multi-granular tile binning and quad merging in a hardware graphics pipeline.
- **ORANGE** (Li et al., HPCA 2026): Gaussian–pixel evaluation as matrix products on NPUs with tile batching.
- **GauRast** (Li et al., DAC 2025) and **GBU** (Ye et al., HPCA 2025; row-organised tiles, a Gaussian reuse cache, local pixel buffers): blending engines that keep pixel accumulators local. **3DGauCIM** evaluates responses in compute-in-memory arrays; **IRIS** organises buffers by Gaussian locality.

Temporal reuse (all need an exact repair to satisfy R3):
- **Neo** (Oh et al., ASPLOS 2026): repair the previous frame's depth lists incrementally instead of sorting.
- **GSAcc** (Yang et al., DAC 2025): speculate on last frame's order to overlap stages; Gaussian-centric dataflow.
- **LS-Gaussian** (Wei et al., ICCAD 2025): reuse unchanged image regions and schedule tiles by predicted load ([VIOLATES] if regions are reused).
- **Lumina** (Feng et al., ISCA 2025): radiance cache keyed by the first few significant Gaussians of a ray ([VIOLATES]).
- **Nebula** (Zhu et al., ASPLOS 2026): shares preprocessing and sorting between the two eyes of a stereo pair; cloud LoD with client cache.

Changed semantics ([VIOLATES] R3 or the projection):
- **Sort-free weighted-sum rendering, WSR** (Hou et al., ICLR 2025); **StochasticSplats** (Kheradmand et al., ICCV 2025), stochastic transparency over a Z-buffer; **Hybrid Transparency** (Hahlbohm et al., CGF 2025), sorted core plus unordered tail, perspective-correct evaluation; **Koriyama and Watanabe** (TVCG 2026), blue-noise stochastic sampling.
- **3DGRT** (Moënne-Loccoz et al., 2024), **3DGUT** (Wu et al., CVPR 2025; unscented-transform projection), **3DGEER** (Huang et al., ICLR 2026), **RayGS** (Bulò et al., CVPR 2025; support quads on the hardware rasterizer): ray-based evaluation, per-ray order or other projections.
- **DHR** (Yuan and He, arXiv 2505.18764): the pipeline on Vulkan hardware blending; 3× forward at fp16, without per-pixel early termination (per HiGS §2). Dropping the stop is allowed by R4; fp16 targets [VIOLATES] R2.
- **Mip-Splatting** (Yu et al., CVPR 2024): 3D smoothing and 2D mip filter; a different image.

Model and activation ([MODEL], or [VIOLATES] if chosen per view): pruning and compaction (LightGaussian, Reducing the Memory Footprint, Trimming the Fat, MEGS², PUP 3D-GS, coreset pruning, Compressed 3DGS, Compact 3DGS, CompGS, HAC, HAC++, CodecGS, TC-GS tri-plane, NeuralGS, neural colour fields of Yang et al.); level of detail and scale (Hierarchical 3DGS, FLoD, Multi-Scale 3DGS). Per the survey, compression that must be decoded per frame can lose more time than it saves.

Out of scope here (training, SLAM, dynamic scenes): ARC/DISTWAR, Taming 3DGS, CLM, GS-Scale, TideGS, Grendel, LiteGS, LOBE-GS, Vorion, Cambricon-GS, GauSPU, GSArch, BOA-3DGS, REACT3D, Splatonic, RTGS (SLAM), Garnet, SCARF, DF-SAR, GSPIM, Neural-3DGS processor, SpeeDe3DGS.

### 5.5 Dedicated Hardware, as Reported (Table 4; Not Comparable Across Rows)

| Design | Mechanism | Node | Area, SRAM | Throughput, power |
| --- | --- | --- | --- | --- |
| GauRast | fixed-function evaluation and blend | 28 nm | n/a | 24 FPS, 1.7 W |
| GBU | row cache, local blend | 28 nm | 0.90 mm², 63 KB | 92 FPS, 0.22 W |
| Vorion | local gradient accumulation | 16 nm | 1.60 mm² | 6.4–19 FPS, < 0.6 W |
| GSCore | subtile mask, hierarchical sort | 28 nm | 3.95 mm², 272 KB | 91.2 FPS, 0.87 W |
| GS-TG | cross-tile depth-order reuse | 28 nm | 3.984 mm², 336 KB | relative only, 1.063 W |
| FLICKER | hierarchical subtile tests | 28 nm | 3.47 mm², 288 KB | relative only |
| 129FPS Full-HD | low-SH pixel filtering | 28 nm | 0.66 mm², 120 KB | 129 FPS, 0.219 W |
| STREAMINGGS | voxel filter before fetch | 32 nm | 5.37 mm², 355 KB | relative only |
| Neo | incremental order repair | 7 nm | 0.387 mm², 264 KB | 99.3 FPS, 0.798 W |
| GCC | early rejection before fetch | 28 nm | 2.711 mm², 190 KB | 667 FPS, 0.79 W |
| 3DGauCIM | digital compute-in-memory | 16 nm | 1.81 / 4.13 mm² | 211 FPS, 0.28 / 0.63 W |
| REACT3D | block-selective updates | 12 nm | 12.45 mm², 896 KB | 29.15 FPS, 3.55 W |

These designs run the whole forward path with 63–355 KB of on-chip buffers. A splat renderer's working set per tile group fits in a CPU's L2.

## 6. Every Deviation in One Table

| System | Extent | Per-pixel `1/255` | Cap | Stop | Order | Precision | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Inria 3DGS | square of `⌈3√λ_max⌉`, 16×16 | yes | 0.99 | `T(1−α) < 1e-4` before blending | global | fp32 | reference |
| gsplat | opacity-aware box (per HiGS) | [?] | 0.999 (per the README here) | [?] | global | fp32 | [OK\*]; its default near plane 0.01 [VIOLATES] R6 unless set to 0.2 |
| Speedy-Splat | `α = 1/255` ellipse, exact tiles, no 3σ cap | yes (Eq. 7) | Inria's loop, unchanged | Inria's loop, unchanged | global | fp32 | [OK] |
| FlashGS | `min(3σ, 1/255)` ellipse, exact tiles | unclear | [?] | [?] | global | fp32, approximate `exp2`, 8-bit buffer | [OK\*]; check the per-pixel skip |
| PolySplat | an "ellipse intersection test" in a projected box; presumably FlashGS's *[inferred]* | [?] | [?] | [?] | global | [?] | [?], presumably as FlashGS |
| HiGS | `α = 1/255` ellipse, conservative, two levels | [?] | 0.99 presumably | tile-unanimous `T < ε` per 64 splats and per batch | per-macro-tile on exact depth | fp16, optional lossy SH | architecture [OK\*] (ties, `ε ≤ 1e-4`); numerics [VIOLATES] R2 |
| Faster-GS | opacity-aware | [?] | **none** (per HiGS) | tested after compositing | global | fp32 | [VIOLATES] R5 |
| StopThePop | opacity-aware tile culling | [?] | [?] | [?] | **per pixel** (switched off in HiGS's benchmark) | fp32 | [VIOLATES] R3 with resorting; culling needs padding |

Checklist of techniques that leave the specification: fp16 arithmetic or fp16-quantised centres and conics; lossy SH or attribute codecs decoded at render time (unless the decoded scene is the input); pruning or level-of-detail selection inside the renderer; radius clipping; removing the per-pixel `α < 1/255` mask; a stop threshold above 1e-4; no cap or a cap outside `[0.99, 0.999]`; near plane other than 0.2; antialias compensation; per-pixel, per-tile-inconsistent, stale or quantised depth order; sort-free, stochastic or hybrid transparency; radiance or region caches; foveation.

## 7. What to Try on a CPU

Ranked by expected win for a CPU SIMD renderer. All CPU mechanisms are *[inferred]*; the sources give the GPU evidence.

1. **Macro-tile binning with render-tile blending** (HiGS §3.1–3.4). *Mechanism*: pairs fall 85% at 1080p and 92% at 4K against 8×8 binning, and the survey shows 8 px tiles cut `N_eval` to ≈0.65 of 16 px, so both wastes shrink at once; sorting touches ≤1,024-record segments that sit in L1; a macro-tile is a natural thread task with its 32 KB of `RGBT` state and ≈36 KB batch in L2. *Spec*: [OK\*], with conservative masks and consistent ties (item 4).
2. **Opacity-aware exact binning: SnugBox box, AccuTile rows** (Speedy §4.1; FlashGS §4.1; HiGS §3.2). *Mechanism*: the reference's pairs and per-pixel work each fall ≈2.2–2.5× (Speedy Table 1), up to 16× in city scenes (FlashGS Table 2); cost is two square roots per Gaussian plus one per tile row. Use `√(t Σ'_xx)`, `√(t Σ'_yy)`, `t = min(9, 2 ln(255 o))` or without the `min`. *Spec*: [OK], exactly rule R1; round conservatively.
3. **Batch gather into L1/L2 SoA, tile bitmask, compress, fixed-size drain** (HiGS Algorithms 1–2; PolySplat §5.1; FlashGS §5.2.1). *Mechanism*: turns the index → record cache-miss chain into one sequential gather per batch reused by 32 tiles (PolySplat: staging is worth 50%); `VPTESTMD` + `VPCOMPRESSD` build each tile's visible list; the blend loop has no data-dependent branches. *Spec*: [OK].
4. **Depth-only 32-bit keys, sorted per segment, or one global pre-sort** (HiGS §3.3; Splatshop). *Mechanism*: the global 64-bit pair sort is 29–57% of gsplat's frame and 22–50% of PolySplat's; per-segment sorting is 0.04–0.07 ms on a GPU. On a CPU either sort each macro-tile's 8-byte records in L1, or radix-sort the `N_active` splats once by depth and bin in that order so every list is born sorted. *Spec*: R3 [OK\*]: the pre-sort gives one order by construction; per-segment sorts must break ties identically everywhere (key `(depth bits, id)` or stable sort over id-ordered fill).
5. **Sequential batches with carried transmittance and tile-, then macro-tile-level saturation** (HiGS §3.4, adapted). *Mechanism*: test `T < 1e-4` for a whole tile once per 64 splats with one `movemask`; drop saturated tiles from the work list; when all 32 are saturated skip the rest of the macro-tile's list, including gather and masks. HiGS cannot skip concurrent batches; a CPU thread can. *Spec*: R4 [OK]; threshold ≤ 1e-4.
6. **Cholesky conic, hoisted `dx`, macro-tile-relative coordinates** (HiGS §3.5, §4.5). *Mechanism*: per vector of pixels `u = u_base + l1·dy` and `q = u² + (l2·dy)²` are two FMAs; `q ≥ 0` always, which removes the reference's negative-`q` case and helps with needle Gaussians; local coordinates keep fp32 absolute error small. `l2 = 1/√Σ'_yy`, `l0 = √(Σ'_yy / det Σ')`, `l1 = −Σ'_xy / √(Σ'_yy det Σ')` *[derived]*. The first term still cancels along a needle's axis; bound it in the proof. *Spec*: [OK]; helps R2.
7. **Log-domain alpha with a threshold test before `exp2`** (FlashGS §5.3.2; HiGS §4.5). *Mechanism*: `e = log₂o − q'`; lanes with `e < −log₂255` are masked, and a vector with none skips the exponential; `min(e, log₂ cap)` is the clamp; a short polynomial `exp2` replaces `exp` (no paper uses a lookup table; both use the GPU's approximate `ex2` instruction). *Spec*: R1, R5 [OK]; R2 [OK\*] with a proved error bound.
8. **Dynamic work queue over macro-tiles** (PolySplat §5.2; HiGS §3.1; Survey Fig. 6c). *Mechanism*: heaviest tile 21× the median, P99/median list length ≈4–10; an atomic counter over tasks ordered by pair count bounds the tail by one task. Split only macro-tiles above `total / threads` into batch ranges composited afterwards (HiGS Eq. 1). *Spec*: [OK]; compositing regroups float sums, within R2.
9. **Colour only for survivors, SH read in place** (FlashGS Algorithm 4; Survey §6.1; HiGS §4.2). *Mechanism*: SH is 192 bytes per Gaussian, the dominant memory stream of projection (37–42% of HiGS's frame on large scenes); evaluate it after culling, or on first blend, and never copy it. *Spec*: [OK]. HiGS's 32-byte SH is [MODEL] at best.
10. **Footprint-class fast paths** (PolySplat §4). *Mechanism*: 7–21% of Gaussians touch one 16×16 tile and 78–85% touch 2–31; at 64×32 macro-tiles most touch one. Emit single-macro-tile splats directly from the box, vectorise tests across Gaussians, and keep the row scan for large footprints. *Spec*: [OK].
11. **Per-row pixel spans inside a tile** (extension of AccuTile; not in any paper). *Mechanism*: Eq. 15 gives the exact x-interval with `α ≥ 1/255` on each pixel row; evaluate only those vectors, moving `N_eval` toward `N_blend` for large splats. *Spec*: R1 [OK].
12. **Subtile occupancy masks** (GSCore, FLICKER via Survey §5). *Mechanism*: a per-splat bitmap over 4×4 or 2×2 sub-blocks of an 8×8 tile skips empty vectors; cheaper than item 11 for small splats. *Spec*: [OK] if conservative.
13. **Locality-ordered scene** (Faster-GS via Survey §4.2). *Mechanism*: store Gaussians in a spatial (Morton) order so projection output and gathers are cache-coherent. *Spec*: [MODEL], a permutation; index ties move, which R3 allows.
14. **Temporal order repair** (Neo, GSAcc via Survey §5.4). *Mechanism*: along a camera path, last frame's per-segment order is nearly sorted; insertion sort repairs it in near-linear time. *Spec*: R3 [OK\*] only if the repair completes. No gain on single frames.
15. **fp16 or packed records** (HiGS §3.5). *Mechanism*: halves memory traffic. *Spec*: [VIOLATES] R2 for small `ε`; no fp16 arithmetic in AVX2. Not recommended.

Benchmark as PolySplat and the Survey advise: per stage and per count (`N_active`, `N_pair`, `N_eval`, `N_blend`), across a grid of Gaussian count and resolution, with P99 over a camera path, and with near plane, cap and clipping aligned before comparing to any baseline.
