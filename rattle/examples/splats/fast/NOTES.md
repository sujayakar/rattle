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
demo), it stops the region at q = 9 as well, which the spec also allows. That mode is now
at most 5% faster, and no faster on bicycle and synth_big (it was 2–12% before this round), and further from the reference (see the gate
below).

| stage | what it does | threads |
|---|---|---|
| project | Takes the scene in chunks of 2048 Gaussians, which threads claim as they come free. The geometry is f64, 4 Gaussians at a time in f64x4 lanes, and so is the SH basis at the 4 view directions; each lane's colour is then summed in scalar f64 FMA, in two halves. Each visible splat gets a 64-byte `Splat` (which holds ln(o)/8 as its `fade` instead of the opacity) for the rasterizer, a 16-byte `Place` for binning, and a u64 key: the f32 bits of its depth, above its slot. Where a splat's box of tiles is more than one tile wide and more than one high, `project` also works out the exact columns of tiles that its region meets in each row of tiles. | dynamic |
| sort | A stable LSD radix sort of the keys: passes of up to 12 bits, over only the bits in which the keys differ. It then gathers the `Place`s into depth order. | static, or 1 thread below 100k splats |
| bin | `project` already counted, per thread, the splats that meet each tile. Bin sums those counts into the start of each tile's list, splits the rows of tiles into one band per thread with about as many pairs each, and each thread goes through all the places in depth order, writing the ids of those that meet its band. | static bands |
| raster | Each thread claims one tile at a time. A tile is 16 pixels across and 64 down, held as 128 f32x8 vectors (two a row) of light left and colour, 16 KB in L1. A splat is set up for 8 rows at a time from its top row in the tile; for each of the two columns of vectors a u64 has a bit per row, for the rows it reaches and for the rows not yet stopped. | dynamic |

Threads come from a persistent pool. Workers spin about 2000 pauses before they sleep on a
condvar.

## Error budget (ε = 1/1000)

The spec lets each splat's α and colour each be off by ε. It lets two depths within ε swap,
and the near plane move by ε. The developed light, before rounding, may be off by ε. Two
thresholds may also go either way within ε: α at 1/255, and q at 9. This is what `fast` spends:

| slack | spent by | bound |
|---|---|---|
| α within ε | Rows in f32. On the fast path (`far < 256`) the centre line is off by Δ ≤ 5·2⁻¹⁶ px (FACT rows), so α is off by at most 0.61 Δ / √w ≤ 1.1 Δ ≈ 1·10⁻⁴, because w ≥ 0.3. | 1·10⁻⁴ |
| | exp as P(y)⁸ (FACT exp): relative 8.9·10⁻⁶ where y ≥ −0.5725 and absolute 1.9·10⁻⁶ below, plus f32 rounding of about 12 operations | 1·10⁻⁵ |
| | the footprint `w, iw, ic, reach` stored as f32: q is off by a relative 2·10⁻⁷. The opacity is folded into the exponent as fade = ln(o)/8 in f32: the `ln` error (2·10⁻⁷) and the rounding of fade (≤ 2⁻²⁵, as \|fade\| < 0.7) move α by a relative 2·10⁻⁷ + 8·2⁻²⁵ ≈ 4.4·10⁻⁷ | 1·10⁻⁶ |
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
- **exp.** On y ∈ [−0.5725, 0], P(y) = 0.99999899 + 0.99991989 y + 0.49893129 y² + 0.16152750 y³ + 0.03118809 y⁴ is within a relative 1.1·10⁻⁶ of e^y. So P(y)⁸ is within 8.9·10⁻⁶ of e^{8y}. Here y = fade − q/16 with fade = (ln(255 o) − ln 255)/8 ≤ 0, so that e^{8y} = o e^{−q/2} = α. Inside the region q < 2 ln(255 o), so y > −(ln 255)/8 = −0.6927, in both modes (up to f32 rounding); on [−0.6927, −0.5725], P(y)⁸ is within a relative 4.6·10⁻⁴ but an absolute 1.9·10⁻⁶ of e^{8y}, since e^{8y} < 0.011 there. The range is the one the earlier code, which multiplied by o after the exp, had uncapped; folding o in only moves the capped mode's low-opacity lanes into the part already covered. Lanes with q ≥ reach are masked to α = 0 before P can leave the range.
- **rows.** On the fast path, |x − x0| + |s|·max|dy| < 256. The rows of a group are dy = (row − y) in f32, then line = centre + s·dy and base = fade − dy²·ic/16 in f32 (one FMA). Each is off by at most 5·2⁻¹⁶ px from the f64 value for the line, and the base by 4u·(\|fade\| + dy²·ic/16).
- **vectors.** A vector of a row is skipped only if, in f32, the lane nearest the centre line has dx² ≥ span, or the row has t ≤ 0. Such a lane's q is within a relative 10⁻⁶ of reach, so a skip can only drop a threshold event. Vectors are only a choice of work; each lane decides for itself.
- **bins.**
  - A splat's box covers the pixel centres within (x ± hx, y ± hy), with hx = √(a·reach), hy = √(c·reach), and a margin of 0.001 px. A splat whose box holds no pixel centre is dropped.
  - A box one tile wide or one tile high meets its region in every tile it covers, so all of them are listed.
  - Otherwise, for each row of tiles, the region's x-extent over the dy interval of that row's pixel centres is found at clamp(±widest). Here widest = b·√(reach/a), and x ± (s dy ± √(w(reach − dy²/c))) is concave in dy. The extent is widened by 0.001 px.
- **order.**
  - Keys are the bits of the f32 of the f64 depth, which rise with the value for positive floats.
  - The sort is stable, with ties in scene order. It sorts on (key − least key) with passes of ≤ 12 bits.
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
  saint-germain-villas, for at most 5% of speed (2–12% in the previous round).
- **Depths within ε may swap.** The slack is absolute (`depth g ≤ depth h + ε`). synth_big has
  splats at depth 9.2136 ± 10⁻⁵ that are not alike, and sorting on keys cut to 2⁻¹⁰ (which the
  spec allows) moved pixels by 160 levels. `fast` keeps the full f32 key, so it does not use
  this slack.
- **The stop is optional and may come late.** The lazy stop moves a pixel by up to about 2.5·C
  levels against an exact stop.

None of these matters for a renderer meant to match the reference, but a proof that `fast`
meets the spec says less about its pixels than the gate does.

## Correctness gate

`bench/tools/gate.sh [--cap] [scene ...]` renders every camera of every scene, at 1, 3 and 4
threads, in the default mode (or with `--cap` the capped mode). It passes a picture when no
pixel is off by more than 1 level from its oracle and the bytes are the same at every thread
count, and exits 1 otherwise. It also compares each picture with ref-double. The script's header
lists its environment (`WORK`, `DEMO`, `ORACLE`, `REFS`, ...), and `bench/RESULTS.md` says how
to build the oracle. The two references are:

- **oracle:** a copy of refsplat in double, with no early stop, sorted by the f32 of the depth as
  `fast` is. For the default mode it draws α ≥ 1/255 everywhere, with no 3σ rectangle
  (`--double --ideal --f32key`); for the capped mode it also skips q ≥ 9
  (`--double --cut9 --nostop`). Its source is not in the repository, for the reference's
  licence.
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

The last run, on the build at the end of the experiment log: `gate.sh` passed 78 of 78 pictures
(6 scenes, 26 cameras, 3 thread counts). Against the oracle at most 1 level everywhere, on
129–5983 pixels a picture; against ref-double the worst pixels per scene were 2–5
(synth_small), 5–8 (bicycle), 4–5 (hornedlizard), 8–45 (saint-germain-villas), 4–8 (knock) and
17–28 (synth_big). `gate.sh --cap` passed 75 of 78 and so **exits 1**: the 3 failures are
synth_small camera 0 at 1, 3 and 4 threads, each with the one pixel above (off by 3, 1 pixel
over the tolerance). The build from before this round fails the capped gate on the same
picture with the same numbers, so the failure is not new, but it is a failure of the gate as
written, and it stays one: the gate has no allowance for it.

## Results

Taken with `bench/tools/times.sh` at the end of the experiment log. 1920×1080 (synth_small
640×360). Each system is run twice in turn (A, B, A, B), 7 frames a run; the table has the mean
over cameras 0 and 1 of the lower run median, in ms. `fast` is the default mode, `fast-cap` is
`SPLAT_CAP=1`, and "previous fast" is the build from before this round's experiments (the one the
older tables below measure), in its default mode. 1 thread is pinned to CPU 0 and 2 threads to
CPUs 0 and 1 (`CPUS=0,1 THREADS="1 2"`), load below 1.4. 4 threads are not pinned and share the
machine with another agent's work on CPUs 2 and 3 (load up to 2.9), so they are **noisy**: a
first run had knock at 124.7 ms for `fast` against 119.7 for previous; the knock and
saint-germain rows below are from a rerun with 4 runs each.

**1 thread** (pinned), ms:

| scene | fast | fast-cap | previous fast | fastsplat | fastsplat-avx2 | fastsplat / fast | previous / fast |
|---|---|---|---|---|---|---|---|
| synth_small | 4.8 | 4.7 | 5.5 | 7.1 | 9.5 | 1.48x | 1.15x |
| bicycle | 224.1 | 224.2 | 253.0 | 360.8 | 431.6 | 1.61x | 1.13x |
| hornedlizard | 157.7 | 150.6 | 174.7 | 233.1 | 292.5 | 1.48x | 1.11x |
| saint-germain-villas | 137.0 | 130.6 | 151.2 | 211.9 | 274.6 | 1.55x | 1.10x |
| knock-community-hall | 366.0 | 361.0 | 404.0 | 613.0 | 776.4 | 1.67x | 1.10x |
| synth_big | 307.5 | 308.8 | 344.3 | 472.0 | 523.9 | 1.53x | 1.12x |

**2 threads** (pinned), ms:

| scene | fast | fast-cap | previous fast | fastsplat | fastsplat-avx2 | fastsplat / fast | previous / fast |
|---|---|---|---|---|---|---|---|
| synth_small | 3.1 | 2.9 | 3.4 | 4.7 | 5.9 | 1.52x | 1.10x |
| bicycle | 118.3 | 120.2 | 137.3 | 194.0 | 227.4 | 1.64x | 1.16x |
| hornedlizard | 83.4 | 79.1 | 92.7 | 124.7 | 152.2 | 1.50x | 1.11x |
| saint-germain-villas | 69.8 | 65.8 | 78.5 | 111.4 | 145.8 | 1.60x | 1.12x |
| knock-community-hall | 188.8 | 188.9 | 209.1 | 308.8 | 395.5 | 1.64x | 1.11x |
| synth_big | 164.2 | 163.2 | 181.9 | 241.6 | 259.1 | 1.47x | 1.11x |

**4 threads** (not pinned, noisy), ms:

| scene | fast | fast-cap | previous fast | fastsplat | fastsplat-avx2 | fastsplat / fast | previous / fast |
|---|---|---|---|---|---|---|---|
| synth_small | 1.7 | 1.7 | 2.0 | 2.5 | 3.0 | 1.47x | 1.18x |
| bicycle | 61.6 | 61.2 | 72.1 | 96.5 | 113.8 | 1.57x | 1.17x |
| hornedlizard | 44.2 | 41.8 | 49.2 | 65.6 | 79.2 | 1.48x | 1.11x |
| saint-germain-villas | 36.7 | 34.7 | 42.4 | 58.0 | 73.7 | 1.58x | 1.16x |
| knock-community-hall | 97.1 | 98.3 | 110.4 | 160.8 | 202.1 | 1.66x | 1.14x |
| synth_big | 86.8 | 87.7 | 97.6 | 129.3 | 141.1 | 1.49x | 1.12x |

`fast` is 1.5–1.7× fastsplat at one thread, short of the 2× aimed at. The capped mode is now at
most 5% faster than the default mode, and on bicycle and synth_big no faster.

### The previous round

As measured then, with refsplat. Mean over cameras 0 and 1 of the median of 7 frames, keeping
the lower of two invocations; 1-thread runs pinned to one CPU; load ≤ 1.8. A later rerun of
synth_small and bicycle with that round's last change (tiles claimed one at a time) gave, at 4
threads, 2.05 against fastsplat's 2.59 ms on synth_small (1.27×) and 72.4 against 99.5 ms on
bicycle (1.37×).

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

### Work counts (previous round)

N_active counts the visible splats and N_pair the (splat, tile) pairs. N_eval counts pixel
tests: lanes of every vector drawn for `fast`, and lanes of every vector whose α is computed for
fastsplat. N_blend counts lanes inside the region with T ≥ 10⁻⁴ for `fast`, and lanes actually
blended for fastsplat. Mean over cameras 0 and 1. fastsplat's counts come from an instrumented
copy of fastsplat, which is not in the repository.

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

`fast` tests 2.2–4.3× fewer pixels than fastsplat for the same blends. Its tiles were 16 × 32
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

### This round

Times are 1 thread pinned to one CPU, camera 0, the lower of the medians of several
invocations that alternate A and B in the same minute, in ms. The load was below 1, but times
still drift by 5–10% from one minute to the next, so only A/B pairs taken together are
compared. "Same bytes" means the pictures did not change.

| change | effect | kept |
|---|---|---|
| SH basis (the 16 functions of the direction) for 4 Gaussians at once in f64x4, instead of per lane with a scalar sqrt and divide | project: bicycle 80 → 71, synth_big 135 → 124; same bytes | yes |
| opacity folded into the exponent (`fade`, above), and the rows a splat reaches kept as one u64 per column of vectors, so the group setup no longer spreads a mask | raster: bicycle 136 → 126, saint-germain 89 → 82 | yes |
| the closures of the sort and bin copy what they capture into locals | the captures were reloaded through two pointers at every element, as the stores might alias them. sort: bicycle 21.9 → 17.5, synth_big 49 → 36 | yes |
| radix digits of up to 12 bits instead of 11 | bicycle's 24 key bits now take 2 passes: sort 21.7 → 15.9; same bytes | yes |
| SH sums in two halves (two sets of accumulators) | project: bicycle 80.9 → 77.7 | yes |
| tiles 16 × 64 (128 vectors, 16 KB) instead of 16 × 32 | pairs: bicycle 2.07M → 1.78M; bin −3 ms, raster about the same; total −1.5 to −5% | yes |
| tile ranges of a box worked out in f64x4 | project −1 to −3%; same bytes | yes |
| radix digits of up to 8 bits | mixed, no better | **no** |
| always two groups of 8 rows set up together | no change | **no** |
| double-buffered copy of the next 32 splats | no change | **no** |
| SH in f32 with a guard (again, with the vector basis) | no gain in project | **no** |
| `Splat` aligned to 64 bytes | no change | **no** |
| gather of the `Place`s fused into the last radix pass | sort: bicycle 13.7 → 18.2 | **no** |
| tiles 16 × 48 | the same as 16 × 64 | **no** |
| skip a group whose rows have all stopped, before setting it up | within noise | **no** |
| three sets of SH accumulators | within noise | **no** |
| write-combined radix scatter (13-bit digits through per-digit buffers of a cache line) | sort: bicycle 15.7 → 21.9, synth_big 38 → 47 | **no** |
| vectors of 4 × 2 pixels instead of 8 × 1 | simulated on probed bicycle tiles: 8–30% fewer vectors, but the setup and masks of 2-row vectors cost more than that saves | not built |
| AVX-512 (f32x16) | the compiler emits AVX2 only; f32x16 is two ymm, which is "both vectors of a row together" above. AVX-512 would need an `asm fn`, and builds that are not proved run its reference body | not possible |

Where the time goes now (gdb PC sampling, bicycle camera 0, 1 thread): in raster, the draw loop
is 45–50%, the group setup about 20% and the copy of the next splats 5–14%; in project, the SH
sums are 28–35%, the rest of the per-lane scalar code about 30% and the vector geometry about
25%. The splats are not small: on probed bicycle tiles a (splat, tile) pair has 21–70 useful
lanes, so a separate path for splats of a few pixels has little to work on. Of the lanes the
rasterizer evaluates, 54% are outside the splat's region on bicycle, 53% on synth_big and
22–34% on the other scenes.

Work counts with 16 × 64 tiles (mean of cameras 0 and 1; N_eval and N_blend as above, which
barely move): pairs synth_small 41k → 36k, bicycle 2.13M → 1.84M, hornedlizard 1.17M → 1.04M,
saint-germain 1.20M → 1.00M, knock 3.32M → 2.94M, synth_big 2.46M → 2.32M.

What might pay next:

- The library's casts between f32 and f64 vectors, and between floats and integers, go lane by
  lane, and there is no `to_bits` on a vector. Vector versions would let `ln` (for reach and
  fade) and the f32 stores of `project` run 4 at a time; `ln` alone is about 2% of project.
- Half the lanes evaluated on bicycle and synth_big are outside the region. Most are on the
  edges of a row's span, so a narrower edge vector (f32x4 for the last 4 pixels) could cut
  them, if its mask costs less than it saves.
- The group setup (about 20% of the raster) is per splat and per 8 rows; splats that reach only
  a few rows of a tile pay all of it.
- AVX-512 needs the compiler to emit it.
