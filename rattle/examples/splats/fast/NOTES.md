# fast: notes

`fast::render` has the contract that `plain::render` has, with a tolerance of 1/1000
(`picture (1 ÷ 1000)`) instead of 1/1000000. It is built with `proved = False`. Nothing in it is
proved yet. This file holds three things:

- the error budget that the tolerance has to cover;
- the facts that a proof will need, which the code's comments cite as `FACT name`;
- the log of experiments, with timings.

## The pipeline

Each splat's region is where α ≥ 1/255, which is q < 2 ln(255 o). By default `fast` draws
all of it, as the reference's per-pixel test does. With `Frame::capped` (`SPLAT_CAP=1` in the
demo), it stops the region at q = 9 as well, which the spec also allows. That mode is 2–12%
faster and further from the reference (see the gate below).

| stage | what it does | threads |
|---|---|---|
| project | Takes the scene in chunks of 8192 Gaussians, which threads claim as they come free. The geometry is f64, 4 Gaussians at a time in f64x4 lanes; the colour is scalar f64 FMA. Each visible splat gets a 64-byte `Splat` for the rasterizer, a 16-byte `Place` for binning, and a u64 key: the f32 bits of its depth, above its slot. Where a splat's box of tiles is more than one tile wide and more than one high, `project` also works out the exact columns of tiles that its region meets in each row of tiles. | dynamic |
| sort | A stable LSD radix sort of the keys: passes of up to 11 bits, over only the bits in which the keys differ. It then gathers the `Place`s into depth order. | static, or 1 thread below 100k splats |
| bin | `project` already counted, per thread, the splats that meet each tile. Bin sums those counts into the start of each tile's list, splits the rows of tiles into one band per thread with about as many pairs each, and each thread goes through all the places in depth order, writing the ids of those that meet its band. | static bands |
| raster | Each thread claims one tile at a time. A tile is 16 pixels across and 32 down, held as 64 f32x8 vectors (two a row) of light left and colour, 8 KB in L1. A splat is set up for 8 rows at a time from its top row in the tile, and a 64-bit mask says which vectors it reaches. | dynamic |

Threads come from a persistent pool. Workers spin about 2000 pauses before they sleep on a
condvar.

## Error budget (ε = 1/1000)

The spec lets each splat's α and colour each be off by ε. It lets two depths within ε swap,
and the near plane move by ε. The developed light, before rounding, may be off by ε. Two
thresholds may also go either way within ε: α at 1/255, and q at 9. This is what `fast` spends:

| slack | spent by | bound |
|---|---|---|
| α within ε | Rows in f32. On the fast path (`far < 256`) the centre line is off by Δ ≤ 5·2⁻¹⁶ px (FACT rows), so α is off by at most 0.61 Δ / √w ≤ 1.1 Δ ≈ 1·10⁻⁴, because w ≥ 0.3. | 1·10⁻⁴ |
| | exp as P(y)⁸ (FACT exp): relative 8.9·10⁻⁶, plus f32 rounding of about 12 operations | 1·10⁻⁵ |
| | the footprint `w, iw, ic, reach` and the opacity stored as f32: q is off by a relative 2·10⁻⁷ | 1·10⁻⁶ |
| | the off-tile path (f64 per row, then the line rounded to f32 in tile coordinates): Δ ≤ ulp(16 + 3√w)/2 | 2·10⁻⁶ |
| colour within ε | SH in f64 with FMA, rounded once to f32: relative 6·10⁻⁸ of the colour | ≤ ε while \|c\| ≤ 16384 (see below) |
| order within ε | the f32 of a depth below 16384 has a step of at most 2⁻¹⁰ < ε. Tame bounds depths below about 11194 | 9.8·10⁻⁴ |
| near plane | mz > 0.2 in f64 | 1·10⁻¹² |
| develop within ε | f32 sums, below | 4.3·10⁻⁴ of the light |
| thresholds | q < reach in f32 per lane; the vector masks and the tile lists in f32/f64 with a 0.001 px margin | threshold events only |
| early stop | lazy, below | none (the spec's own branch) |

**The sums.** A pixel draws at most n ≈ 2345 + 32 splats:

- each splat it draws has α ≥ 1/255;
- it stops within 32 splats once T < 10⁻⁴;
- and (254/255)^2345 < 10⁻⁴.

Every colour is at least 0, because `shade` clamps it. So the partial sums only rise, up to the
light L. `left` loses a relative u = 2⁻²⁴ at each step. So the colour sum, the weights, and the
background term `left·bg` are each off by at most about n·u·L. Their total is 3·n·u·L ≈
4.3·10⁻⁴·L.

This matters only where L ≤ 1 + ε. Above that the pixel saturates to 255 whatever the error. So
the bound holds for any colour size, provided the background is at least 0. With a negative
background the terms would cancel. `render` then falls back to `plain::render`, which the
contract allows, since plain's 10⁻⁶ is within 10⁻³.

**Colours above 16384** would break "colour within ε" when stored as f32. That needs SH
coefficients of about 4096 in several bands at once, which Tame allows. `project` tracks the
largest colour it stores; when one is above 16384, `Frame::wild()` is true and `render` falls
back to `plain::render`. No test scene comes near it.

**Lazy stop.** The reference stops a pixel before the splat that would leave T(1−α) < 10⁻⁴. The
spec makes that stop optional. `fast` instead goes on drawing, and every 32 splats each tile
looks for vectors whose lanes all have T < 10⁻⁴. When every vector is done, the tile stops.

A pixel that is still drawn after its T fell below 10⁻⁴ takes the spec's "don't stop" branch.
At the splat where the tile finally stops, T < 10⁻⁴, so T(1−α) < 10⁻⁴ too. The spec then lets
the pixel stop there and give the background T, which is the `left` that `develop` uses.

Compared with the reference's exact stop, a pixel moves by at most α·T·|c − bg| with T < 0.01.
That is up to about 2.5·C levels, and the gate measured up to 4. Compared with an oracle that
never stops, it moves by under 10⁻⁴·C. The gate therefore compares with an oracle that has no
early stop (`--nostop`).

## Facts for the proof

- **q-region.** With s = b/c, w = det/c and c ≥ 0.3:
  - q = (dx − s dy)²/w + dy²/c, and w ≥ 0.3.
  - det = |a1×a2|² + 0.3(|a1|²+|a2|²) + 0.09, by Lagrange's identity.
  - Below reach = 2 ln(255 o), α ≥ 1/255, so the pixels drawn are all the ones the spec must
    draw, and some it may. In the capped mode reach = min(9, 2 ln(255 o)); at q ≥ 9 the spec
    allows a skip.
- **reach.** 255·o ≥ e^4.5 ⇔ 2 ln(255 o) ≥ 9. `ln` (an atanh series after taking out the power of 2) is within 2·10⁻⁷ on [1, 256). Any reach within [exact − 0.45, exact + 0.58] would satisfy the spec at ε = 10⁻³. That slack is not used.
- **exp.** On y ∈ [−0.5725, 0], P(y) = 0.99999899 + 0.99991989 y + 0.49893129 y² + 0.16152750 y³ + 0.03118809 y⁴ is within a relative 1.1·10⁻⁶ of e^y. So P(y)⁸ is within 8.9·10⁻⁶ of e^{8y}, where y = −q/16 and q < 9.16. Uncapped, q < 2 ln 255 = 11.08, so y ≥ −0.6927; on [−0.6927, −0.5725], P(y)⁸ is within a relative 4.6·10⁻⁴ but an absolute 1.9·10⁻⁶ of e^{8y}, since e^{8y} < 0.011 there. Lanes with q ≥ reach are masked to α = 0 before P can leave the range.
- **rows.** On the fast path, |x − x0| + |s|·max|dy| < 256. The rows of a group are dy = (row − y) in f32, then line = centre + s·dy and base = −dy²·ic/16 in f32. Each is off by at most 5·2⁻¹⁶ px from the f64 value for the line, and by a relative 4u for the base.
- **vectors.** A vector of a row is skipped only if, in f32, the lane nearest the centre line has dx² ≥ span, or the row has t ≤ 0. Such a lane's q is within a relative 10⁻⁶ of reach, so a skip can only drop a threshold event. Vectors are only a choice of work; each lane decides for itself.
- **bins.**
  - A splat's box covers the pixel centres within (x ± hx, y ± hy), with hx = √(a·reach), hy = √(c·reach), and a margin of 0.001 px. A splat whose box holds no pixel centre is dropped.
  - A box one tile wide or one tile high meets its region in every tile it covers, so all of them are listed.
  - Otherwise, for each row of tiles, the region's x-extent over the dy interval of that row's pixel centres is found at clamp(±widest). Here widest = b·√(reach/a), and x ± (s dy ± √(w(reach − dy²/c))) is concave in dy. The extent is widened by 0.001 px.
- **order.**
  - Keys are the bits of the f32 of the f64 depth, which rise with the value for positive floats.
  - The sort is stable, with ties in scene order. It sorts on (key − least key) with passes of ≤ 11 bits.
  - Two splats out of depth order have |d1 − d2| ≤ ulp_f32(d) ≤ 2⁻¹⁰ < ε, because d < 11194 under Tame.
  - Chunks of the scene keep their scene order through the first pass, as each thread takes whole chunks in order.
- **shares.** The `Shared` writes made by different threads never overlap:
  - project: each chunk owns its own slots;
  - sort: the prefix sums give each (digit, thread) its own range;
  - bin: each thread writes only the lists of the tiles in its own band of rows, and the lists
    of different tiles are disjoint ranges of `list` (the prefix sums of the counts);
  - raster: each tile owns its part of each of its rows of the picture.
- **counts.** The pairs that `project` counts for a splat are exactly those `bin` writes: both
  use the same box, and the same `columns` ranges, which `project` stores. So each tile's list is
  filled exactly to the start of the next.
- **stop.** The lazy stop above.
- **develop.** light = colour + left·bg, then byte(v) = ⌊255·clamp(v, 0, 1) + 0.5⌋.

## What is not proved

All of it. The facts above are the plan of the proof. The parts most likely to need care:

- the f32 error of the rows and lanes;
- the concavity argument in binning;
- the threads' disjoint writes, which go through raw pointers in `threads::Shared`.

## The spec, from a fast renderer's side

Nothing in the spec stood in the way of speed. Every optimisation kept here is inside it with
room to spare, and the measured differences from the oracles are 1 level. The tolerance did cost
care in three places: the f32 rows (the `far < 256` guard), the f32 colour (fallback above
16384), and the f32 sums (fallback for a negative background).

As a definition of the picture, though, it is loose in three places. Each lets a conforming
renderer differ visibly from the reference:

- **q ≥ 9 may be skipped.** This is what admits the reference's own 3σ rectangle. It also admits
  the capped mode, which differs from refsplat by up to 55 levels and on 3.5% of the pixels of
  saint-germain-villas, for 2–12% of speed.
- **Depths within ε may swap.** The slack is absolute (`depth g ≤ depth h + ε`). synth_big has
  splats at depth 9.2136 ± 10⁻⁵ that are not alike, and sorting on keys cut to 2⁻¹⁰ (which the
  spec allows) moved pixels by 160 levels. `fast` keeps the full f32 key, so it does not use
  this slack.
- **The stop is optional and may come late.** The lazy stop moves a pixel by up to about 2.5·C
  levels against an exact stop.

None of these matters for a renderer meant to match the reference, but a proof that `fast`
meets the spec says less about its pixels than the gate does.

## Correctness gate

`/home/user/splat-work/fast-scratch/gatenc.sh [threads]` (default mode) and `gate.sh [threads]`
(capped mode) render every camera of every scene. Each picture is compared with two references:

- **oracle:** a copy of refsplat in double (`fast-scratch/oracle/oracle.cpp`), with no early
  stop, sorted by the f32 of the depth as `fast` is. For the default mode it draws α ≥ 1/255
  everywhere, with no 3σ rectangle (`--double --ideal --f32key`); for the capped mode it also
  skips q ≥ 9 (`--double --cut9 --nostop`).
- **ref-double:** `refsplat --double`.

Default mode: against its oracle every picture of every scene is within 1 level, at 1, 3 and 4
threads, and the pictures are the same bytes at any thread count. Against ref-double the worst
pixels are 4–8 levels on the photographed scenes, 45 on one camera of saint-germain-villas and
28 on synth_big. All of that is the oracle against the reference: the uncapped oracle differs
from ref-double by the same amounts (28 on synth_big camera 1, 45 on saint-germain camera 2).
The reference stops each pixel early and cuts each splat at its 3σ tile rectangle, which drops
pixels with α ≥ 1/255 that the spec lets a renderer either draw or not.

Capped mode: against its oracle every picture is within 1 level, except one pixel of synth_small
camera 0 that is off by 3. There a splat has q = 9.00000 at that pixel, a threshold event that
the spec allows. Against ref-double the differences are 7 to 55 levels, from the q ≥ 9 skip
(the capped oracle alone differs from ref-double by 10–55) and the reference's early stop
(1–4).

## Results

1920×1080 (synth_small 640×360). Mean over cameras 0 and 1 of the median of 7 frames, keeping
the lower of two invocations. 1-thread runs are pinned to one CPU. The machine was quiet apart
from these runs (load ≤ 1.8). `fast` is the default mode; `fast-cap` is `SPLAT_CAP=1`. Raw data
is in `/home/user/splat-work/fast-scratch/final/times*.csv`. A later rerun of synth_small and
bicycle with the last change (tiles claimed one at a time) gave, at 4 threads, 2.05 against
fastsplat's 2.59 ms on synth_small (1.27×) and 72.4 against 99.5 ms on bicycle (1.37×).

**1 thread**, ms:

| scene | fast | fast-cap | fastsplat | fastsplat-avx2 | refsplat | fastsplat / fast | fastsplat / fast-cap |
|---|---|---|---|---|---|---|---|
| synth_small | 5.2 | 4.9 | 6.8 | 9.2 | 177.4 | 1.31x | 1.39x |
| bicycle | 251.4 | 248.8 | 353.5 | 425.6 | 12255.8 | 1.41x | 1.42x |
| hornedlizard | 178.9 | 168.0 | 242.8 | 297.9 | 4082.2 | 1.36x | 1.45x |
| saint-germain-villas | 140.2 | 133.7 | 200.7 | 266.4 | 6166.9 | 1.43x | 1.50x |
| knock-community-hall | 407.0 | 397.0 | 616.5 | 768.3 | 30655.2 | 1.51x | 1.55x |
| synth_big | 355.0 | 348.3 | 488.3 | 536.9 | 7832.2 | 1.38x | 1.40x |

**4 threads**, ms:

| scene | fast | fast-cap | fastsplat | fastsplat-avx2 | fastsplat / fast | fastsplat / fast-cap |
|---|---|---|---|---|---|---|
| synth_small | 2.2 | 2.1 | 2.5 | 3.0 | 1.13x | 1.20x |
| bicycle | 76.5 | 76.7 | 101.2 | 118.2 | 1.32x | 1.32x |
| hornedlizard | 50.0 | 47.3 | 68.5 | 80.4 | 1.37x | 1.45x |
| saint-germain-villas | 41.5 | 39.4 | 59.2 | 75.9 | 1.43x | 1.50x |
| knock-community-hall | 115.0 | 113.0 | 165.3 | 203.8 | 1.44x | 1.46x |
| synth_big | 96.4 | 92.2 | 126.6 | 137.9 | 1.31x | 1.37x |

### Work counts

N_active counts the visible splats and N_pair the (splat, tile) pairs. N_eval counts pixel
tests: lanes of every vector drawn for `fast`, and lanes of every vector whose α is computed for
fastsplat. N_blend counts lanes inside the region with T ≥ 10⁻⁴ for `fast`, and lanes actually
blended for fastsplat. Mean over cameras 0 and 1. fastsplat's counts come from an instrumented
copy (`fast-scratch/fscount/`).

| scene | system | N_active | N_pair | N_eval (pixel tests) | N_blend | blend/eval |
|---|---|---|---|---|---|---|
| synth_small | fast | 17k | 41k | 3.40M | 2.14M | 63% |
| synth_small | fast-cap | 17k | 39k | 3.03M | 1.86M | 61% |
| synth_small | fastsplat | 17k | 62k | 8.53M | 2.13M | 25% |
| bicycle | fast | 909k | 2.13M | 120.97M | 41.76M | 35% |
| bicycle | fast-cap | 909k | 2.10M | 117.98M | 40.40M | 34% |
| bicycle | fastsplat | 910k | 3.84M | 516.39M | 41.43M | 8% |
| hornedlizard | fast | 660k | 1.17M | 108.72M | 75.48M | 69% |
| hornedlizard | fast-cap | 660k | 1.12M | 94.61M | 64.30M | 68% |
| hornedlizard | fastsplat | 660k | 1.76M | 236.70M | 74.25M | 31% |
| saint-germain-villas | fast | 328k | 1.20M | 113.54M | 73.50M | 65% |
| saint-germain-villas | fast-cap | 328k | 1.13M | 101.34M | 64.42M | 64% |
| saint-germain-villas | fastsplat | 329k | 2.29M | 310.23M | 72.28M | 23% |
| knock-community-hall | fast | 1.45M | 3.32M | 246.29M | 150.17M | 61% |
| knock-community-hall | fast-cap | 1.45M | 3.31M | 243.85M | 148.39M | 61% |
| knock-community-hall | fastsplat | 1.47M | 6.08M | 849.05M | 149.88M | 18% |
| synth_big | fast | 1.71M | 2.46M | 71.84M | 26.64M | 37% |
| synth_big | fast-cap | 1.71M | 2.39M | 65.12M | 23.08M | 35% |
| synth_big | fastsplat | 1.71M | 3.31M | 294.21M | 26.38M | 9% |

`fast` tests 2.2–4.3× fewer pixels than fastsplat for the same blends. Its tiles are 16 × 32
against fastsplat's 16 × 16, yet it has 26–48% fewer pairs, because the tiles listed for a splat
are the exact ones its region meets.

## Experiment log

Unless noted, the times are 1 thread, camera 0, best of 5, in ms. Another agent was running at
load 2–3 throughout. Times for each stage are in the order project / sort / bin / raster.

The changes below are kept unless marked otherwise:

| change | effect | kept |
|---|---|---|
| v1, one thread | bicycle: 71 / 14 / 203 / 250 = 539 | |
| Bin reads places gathered in depth order. The rasterizer reads splats in scene order. | bin 203 → 57, total 382 | yes |
| f32x8 group masks, chunked gather of 32 splats | raster 233 → 193 | yes |
| threads: dynamic raster, parallel project, sort and bin | bicycle at 4 threads: 195 (under load) | yes |
| bin: boxes one tile wide or high skip `columns` | synth_big count 76 → 28; bicycle 47 → 33 | yes |
| boxes of pixel centres (ceil/floor), dropping splats that cover none | pairs: bicycle 2.745M → 2.653M, synth_big 2.93M → 2.74M; synth_big total 496 → 422 | yes |
| rows' numbers from the f32 group setup instead of f64 per row | raster 197 → 191 | yes (needed for the next row) |
| no counters in the hot loop; next = left·(1−α) | no change | yes |
| groups of 8 rows from the splat's top row, not aligned to the tile | raster: bicycle 193 → 158, saint-germain 123 → 102 | yes |
| lazy stop (above) | raster: bicycle 158 → 139, saint-germain 102 → 86 | yes |
| 16-byte Place; columns of tiles computed in project | bicycle: project 80 → 91, sort 27 → 18 (gather 12 → 4), bin 51 → 31; total 330 → 282 | yes |
| sort keys cut to two radix passes (2⁻¹⁰ steps, as the spec allows) | sort bicycle 14 → 10, but against ref-double max 160 on synth_big. That scene has coincident splats at depth 9.2136 ± 10⁻⁵, which swap. | **no** |
| the same, dropping only the bits needed for two passes | against ref-double max 39 | **no** |
| 13-bit digits (fewer passes) | sort: bicycle 16.6 → 19.5, synth_big 36 → 45 | **no** |
| persistent pool, condvar | synth_small at 4 threads: 3.8 → 3.1 | yes |
| pool spins before sleeping | synth_small at 4 threads: 3.04 → 2.50 | yes |
| dynamic chunks in project | robust under load | yes |
| one rotation matrix; quick ln, only for o < 0.353 | project −3% | yes |
| f64x4 projection, scalar SH tail | project: bicycle 89 → 77, synth_big 155 → 133 | yes |
| SH with f64 FMA | project: bicycle 78 → 74, synth_big 135 → 126 | yes |
| sort on 1 thread below 100k splats | synth_small at 4 threads: 2.28 → 2.24 | yes |
| output not zero-filled | raster −1 ms at 4 threads | yes |
| fast-path guard 1024 → 256 px (budget) | no change | yes |
| tile counts made in `project`; bin fills by bands of rows of tiles, so there is no count pass | bin: bicycle 33 → 18, synth_big 30 → 19; project +2 to +9. Total: knock 426 → 417, synth_big 344 → 334 | yes |
| default to the uncapped region (q < 2 ln(255 o), no cap at 9) | 1 thread: bicycle +1%, synth_big +2%, saint-germain +10%, hornedlizard +12%. Against ref-double, mean error 10–30× smaller; saint-germain worst pixel 55 → 8 (camera 0) | yes, as the default; capped stays an option |
| SH with the three channels in one f64x4 | `cast` from f32x4 to f64x4 is lane by lane in this compiler; project +10% | **no** |
| SH in f32x4 with a guard on Σ\|c h\| | as many instructions as the scalar f64 code; project +8% | **no** |
| touch the Gaussians 32 ahead (as a prefetch) | project +5% | **no** |
| draw both vectors of a row together | raster +4–7% | **no** |
| splats gathered into depth order for the raster | sort +14–32 ms, raster +10% | **no** |
| projection chunks of 2048 Gaussians instead of 8192 | synth_small at 4 threads: project 0.85 → 0.66 ms, total 2.53 → 2.19; large scenes unchanged | yes |
| tiles 32 across × 16 down (4 vectors a row, 64-bit masks) | 1 thread: bicycle 275 → 263, saint-germain 150 → 134, knock 442 → 418; 4 threads: bicycle 79 → 74, knock 130 → 122 | superseded |
| tiles 64 × 8 | raster +15–25% | **no** |
| tiles 16 across × 32 down | against 32 × 16, 1 thread: bicycle 281 → 276, synth_big 355 → 338; 4 threads about the same | yes |
| tiles 32 × 32 (128-bit masks) | bin and project faster, raster slower; 4 threads +3–6% overall | **no** |
| 16 or 64 splats between lazy-stop checks instead of 32 | no change | no |
| raster claims one tile at a time instead of a row of tiles | synth_small at 4 threads: raster 1.26 → 1.13; large scenes unchanged | yes |
| fix: the sort read the bounds of the keys from the workers it was given, which is only worker 0 below 100k splats | before the fix, synth_small at 3–4 threads was off by up to 178 levels, because the chunks had gone to other workers. The gate caught it. The bounds are now folded into worker 0. | yes (bug) |

Useful lanes: bicycle draws 37.9M lanes of 113.6M (33%), saint-germain 62.2M of 91.8M (68%).
In an ablation with a trivial draw, the bicycle raster went from 193 to 166 ms. So the control
around a draw, not the arithmetic, is what dominates.
