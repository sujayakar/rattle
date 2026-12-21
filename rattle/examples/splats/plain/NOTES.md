# Proof notes for `plain`

State of the proof of `render` and `check`, for whoever picks this up next. Times are
wall-clock on this machine (4 shared CPUs, prover pinned to 2).

## Round 16: `Tame` tightened, `plain` proved (**goals 0**)

The user decided to tighten `Tame`, and round 15's patch is applied. `Tame` has a fifth conjunct,
`Modest camera g` for every Gaussian of the scene (`model/specs/Tame.antt`); `check` tests it
(`src/tame.rt`), `project` requires it, and `form_of_modest` answers `form`. `plain` builds as a
proved crate: `BUILD.bazel` no longer says `proved = False`. Checked on this tree: the proved
build of plain, model and facts; the gate, 52 of 52 pictures, identical to those before; the
regression scenes `tile`, `eye`, `bright` and `edge`. The scenes `needle`, `loud`, `dim` and
`far` are no longer tame (`check` refuses them), so the demo refuses them too until it has a way
to render a scene outside the contracts; the rounds below that speak of "today's `Tame`" mean
the one before this.

## Round 15 (23:13–): `Modest`, a proposed clause, and the patch that would use it (**goals 1**; 0 with the patch)

Nothing in a contract changed: `Modest` is defined in `specs/Refines.antt` and used by no
contract, and `form_of_modest` (end of `proofs/Weights.antt`) proves `form` from it, so that
"tighten" is one patch (below).

### The clause

    InPixels bound f v = (abs (real v.x * f) ≤ whole bound) × (… v.y …) × (… v.z …)
    Modest camera g = InPixels 2¹⁵ fx g.scale × InPixels 2¹⁵ fy g.scale
                    × InPixels 2²³ fx g.pos × InPixels 2²³ fy g.pos
                    × InPixels 2²³ fx camera.shift × InPixels 2²³ fy camera.shift

- **B_s = 2¹⁵ = 32768** (a scale of 32768 pixels at unit depth), **B_p = 2²³ = 8388608**
  (positions and shifts), **g = 8**: no new ratio bound, `Tame`'s w ≤ 8 fx, h ≤ 8 fy is used as
  it is (G = 26/5 in the lemma).
- Bounds are on products only, as the budget depends on products. The lemma takes F = the
  larger of fx, fy (`≤_cases`, so no 2× is lost), and S = B_s/F, P = B_p/F, K = 11/4 · P · K₀,
  N = 1999/10000 (the cull, as in round 14's Part 1), K₀ = 10000/1999, K' = 65536 (`Tame`'s cx,
  cy), M = 1250000. Then S·Z, S·F and F·K are constants; S itself is ≤ 8 B_s because F ≥ 1/8
  (w ≥ 1 and w ≤ 8 fx), and F ≤ 65536.
- The budget at these constants is 0.889 of qslack (`modest_rho`: ρ ≤ 1.31·10⁻⁷;
  η ≤ 5.4·10⁻⁷; δ ≤ 7.8·10⁻⁸, `modest_budget`). The exact worst case (`round15/modest.py`,
  over F from 1/8 to 65536) is 0.876.
- Negative tests: B_s = 2¹⁶ fails at δr ≤ 6.5·10⁻⁸; B_p = 2²⁴ fails at δ ≤ 7.8·10⁻⁸.
- g = 2 against g = 8: at B_p = 2²³ the largest B_s the budget allows is 104079 at g = 2 and
  40112 at g = 8 (2.6×; 182281 at g = 1, 68776 at g = 4), so with powers of two, 2¹⁶ against
  2¹⁵. Every gate camera has w/fx = 1.66 or 2.49, so g = 4 would admit them all too, but g = 8
  needs no new condition and 2¹⁵ admits every gate scene with room (below); I kept g = 8.

How `check` tests it (done in the scratch patch, below): per Gaussian, after `tame_gaussian`,
`modest(camera, g)` computes `x as f64 * f as f64` for x in scale, pos and the camera's shift and
f in fx, fy, and compares with ±(2¹⁵ − 2⁻¹⁵) and ±(2²³ − 2⁻⁷), that is **2⁻³⁰ short of each
bound**. The product of two f32s is in fact exact in an f64, but the proofs here have no lemma
for that, so the proof uses `Estimate`'s `mul` (error ≤ 2⁻²⁴ for |x f| ≤ 2²⁸) and the margin
covers it: a true is never wrong, and a pair is refused needlessly only within 2⁻³⁰ (relative)
of a bound. The tests are plain float comparisons, as `within` and `is_near` make.

### Which gate scenes are `Modest` (`round15/scenes.py`, `round15/scenes.txt`)

Over every Gaussian (culled or not, as `Tame` is per Gaussian) and every camera. Room is the
bound over the largest product; the w column is 8 over the larger of w/fx, h/fy.

| scene | cameras | max \|scale\| · F | room | max \|pos\| · F | room | max \|shift\| · F | room | w room |
|---|---|---|---|---|---|---|---|---|
| bicycle | 4, F 1158 | 79 | 414× | 1383 | 6064× | 1990 | 4230× | 4.8× |
| hornedlizard | 4, F 1158 | 3567 | 9.2× | 233200 | 36× | 5400 | 1550× | 4.8× |
| knock-community-hall | 4, F 1158 | 7023 | **4.7×** | 16590 | 506× | 14300 | 587× | 4.8× |
| saint-germain-villas | 4, F 1158 | 6454 | 5.1× | 55310 | 152× | 42200 | 199× | 4.8× |
| synth_big | 5, F 1158 / 771 | 2455 | 13× | 23140 | 362× | 12900 | 649× | 3.2× |
| synth_small | 5, F 386 / 257 | 1582 | 21× | 7669 | 1094× | 4230 | 1980× | 3.2× |

All gate scenes pass, the tightest by 4.7× (knock-community-hall's largest Gaussian, a scale
of 6.06 at fx 1158).

### The patch "tighten" (scratch: `round15/tighten-tame.patch`, not committed)

`round15/tighten-tame.changes.txt` lists every line it changes; in short:

- `model/specs/Tame.antt`: `InPixels` and `Modest` move there, and `Tame` gains a fifth conjunct,
  `(g : Gaussian) → Mem g scene.gaussians → Modest camera g` (appended, so `.0`–`.3` keep
  their meaning).
- `plain/src/project.rt`: `project` requires `… × Modest camera.now g`; `Arrange` passes it
  from `Tame`'s fifth conjunct.
- `plain/src/tame.rt`: `check` also calls `modest(camera, g)` per Gaussian (new private
  `product_within`, `in_pixels`, `modest`); its contract is unchanged in form
  (`result ≡ true → Tame`), with the stronger `Tame`. The loop invariant is a pair of `Pending`s.
- `form` is answered by `form_of_modest known s proj known.requires.3 …`.
- With the patch: **plain `.dev`: 0 goals** ("plain passes its trial", `round15/tighten-tame.dev.txt`),
  and the flip-on build succeeds; flip off, model, plain, facts, fast and demo build.
- fast is not touched. It has no `check`; it takes `Tame` only as a hypothesis (`render`,
  `render_capped`, `draw`, and `Bytes.antt`'s order lemma, also in the main checkout), so an
  appended conjunct breaks nothing there. Only a proof that builds a `Tame` or matches it as a
  4-tuple would need the fifth component; there is none today. demo calls `plain::check`,
  whose signature is unchanged.

## Round 14 (22:09–23:20): the box widened 60×; one application confirmed; goal still open (**goals 1**)

Nothing answers `form`, and `Tame`, `Shadows`, `QNear`, `qslack` and the public contracts are
unchanged. Inner `ensures` gained conjuncts only (`Unseen`, `Unturned`, `Axis`); every old
conjunct is kept, so every old user is unchanged.

### Part 1: one application closes `form` (confirmed, reverted)

Experiment, uncommitted and reverted (`git status` clean after): a scratch `ScratchBox camera g`
in `specs/Refines.antt` holding the 14 magnitude hypotheses as numbers, added to `project`'s
`requires` (`… × degree ≤ 3 × ScratchBox camera.now g`), and `project-project-returns-clause-form`
answered by one application. Done twice:
- at 22:09 with `form_of_magnitudes` and a small box (F 256, P 2, K' 128, S 1/2, G 1.08);
- at 23:02 with `form_of_magnitudes5` at **saint-germain's numbers** (F 1158, P 48, K 661,
  K' 960, S 28/5, G 1.08, K₀ 10000/1999, M 68400).

Both times `form` closed. The only error left was the expected one in `Arrange.antt:50`, where
`project`'s caller must now supply the box. Negative test: S = 200 (largest proved at these
numbers is 180, with M = 2 450 000) fails at the budget's `linear`.

The proof term (kept at `/home/user/splat-work/proof-scratch/round14/part1_answer5.antt`):
- depth from the near cull, as in `code_axis`:
  `above = le_false _ (of_bits binary64 4596373779694328218) co.2.0 tt known.if-z-le.is`, then
  `low'`, `zc`, `low`, `az`, `hz`, and `deep : 1999/10000 ≤ m.z = linear (hz & low' & low)`;
- `N0 : 0 < 1999/10000 = by_margin 10 (linear tt (reify atom))`;
- the structure by `cc`: `sx`, `sy`, `ax_is : splat.ax ≡ known.if-norm-gt.value-field-0`, `ay_is`,
  `al_is : splat.along ≡ known.div-7.result`, `ac_is`;
- `U = project-project-returns-clause-axis {𝓁} known splat is` (import it from `Skips`) and
  `W = project-project-returns-clause-weights {𝓁} known splat is`;
- `form_of_magnitudes5 {𝓁} F P N K K' S G K₀ M known s proj box.0 … box.8 (linear tt) N0
  (linear tt) deep (linear tt) box.9 … box.13 (linear tt) (linear tt) (linear tt) splat sx sy U W
  ax_is ay_is al_is ac_is px py` and then seven `(linear tt (reify atom))` for the numeric
  conditions (M ≤ 2³⁹, ρ ≤ 1/4, δ_r of `rows_of_magnitudes2` ≤ 1/8, M² ≥ 2.05 (S Z)² (1 + G²) + 2,
  1 ≤ M, the budget).

No bridging lemma was needed. What a real `Tame` clause must supply (a decision for the user):
- **Per Gaussian and per camera.** The box bounds the camera (fx, fy, cx, cy, shift, w/fx, h/fy)
  and each Gaussian (pos, scale). So `Tame` must carry it for every Gaussian of the scene, as
  `TameGaussian` does, and `Arrange` passes it to `project`.
- **N** is not a hypothesis: the near cull gives depth ≥ 0.1999 (`deep` above), so N = 0.1999
  and K₀ = 10000/1999 = 1/N.
- **K** must satisfy (11/4) P ≤ K N, so K = ⌈11 P / (4 N)⌉.
- **G** is 13 w / (20 fx): the clamp's limit. The box states 13 w ≤ 20 G fx, i.e. G = 0.65 · w/fx.
- **M** is any number with M² ≥ 2.05 (S F K₀)² (1 + G²) + 2.
- The numeric conditions all close by `linear tt`.

### Part 2: the tightenings, in order

Each is a new lemma beside the old one (old ones kept, still used by nothing new). Each was
negative-tested by tightening its constant until `linear` failed.

| step | lemma(s) | what changed | proved constant |
|---|---|---|---|
| rows, Axis | `Axis` 3rd conjunct, `row_tight3`, `rows_of_magnitudes2` | Axis' error for a unit q | 2⁻⁴³ (\|σ.i\| + 2⁻⁶⁰)(\|j\|₁ + 1) |
| b. M | `row_norm_S`, `gram_of_magnitudes2` | √(A + C) by the rows' real size, not 4 (S + 1) Y | M² ≥ 2.05 (S Z)² (1 + G²) + 2, Z = F K₀ |
| a. E | `root_close2`, `code_axis2` | trace's 2⁻⁵⁰ (`row_trace_tight`) into the root; \|ex\| + \|ey\| ≤ 3/2 (A + C) + 2 E_u | E_u = 2⁻⁴⁸ W, E = 2⁻⁴⁷ W (was 2⁻⁴³) |
| κ, τ | `kappa_ok2`, `tau_ok2`, `form_of_magnitudes2` | λ₁ λ₂ ≥ 0.299 W − 0.21 and (M + 1)² ≥ W + 2 | κ = 3/4 · 2⁻⁴¹ (M + 1), τ = 2⁻³⁷ + 2⁻⁷⁰ (M + 1)² |
| c/d. j | `limit_close2`, `j_tight2`, `rows_of_magnitudes3`, `form_of_magnitudes3` | the clamp limit relative (2⁻⁴⁹ L), u' to 2⁻⁴⁹ | j's z within 2⁻⁴⁸ fx k (3 L + 2) (was 2⁻⁴² fx k) |
| d. Axis | `Unseen` 4th, `Unturned` 4th, `Axis` 4th conjunct, `row_tight4`, `rows_of_magnitudes4`, `form_of_magnitudes4` | the camera's near-unit rows and a unit q, sized estimates (`wide_sized`) | Unseen 2⁻⁵¹ S, Unturned 3 · 2⁻⁴⁹ S, Axis 3 · 2⁻⁴⁸ (\|σ.i\| + 2⁻⁶⁰)(\|j\|₁ + 1) |
| d. κ | `axis_tilt2`, `axis_share_tilt2`, `conic_of_tilt2`, `form_of_tilt2`, `kappa_ok3`, `tau_ok3`, `form_of_magnitudes5` | split at g = 6 E (was 16 E) for a near-unit axis (β² ≤ 65/64) | β g ≤ 25/4 E + 10 ε₀ g (was 23 E + 5 ε₀ g); κ = 15/16 · 2⁻⁴³ (M + 1) |

**`form_of_magnitudes5`** (end of `Weights.antt`) is the current best. Parameters F P N K K' S G K₀ M.
Its derived numbers are:
- Z = F K₀;
- δ_r = 5/2 (S + 2⁻⁶⁰) 2⁻⁴⁸ (6.1 Z (1 + G) + F + 4);
- ρ = 2 δ_r + 4 δ_r² + 2⁻⁵⁰;
- κ = 15/16 · 2⁻⁴³ (M + 1);
- τ = 2⁻³⁷ + 2⁻⁷⁰ (M + 1)²;
- ℓ = 2⁻⁴⁰ + 2⁻⁴⁹ (M + 1);
- η and δ as in round 13.

Its conditions are M ≤ 2³⁹, ρ ≤ 1/4, `rows_of_magnitudes2`'s δ_r ≤ 1/8, M² ≥ 2.05 (S Z)² (1 + G²) + 2,
1 ≤ M, and the budget line.

Box after each step (fraction of qslack at the bench numbers; `box2.py`–`box4.py` in
`/home/user/splat-work/proof-scratch/round14/`):

| after | saint-germain | hornedlizard | bicycle | top share at saint-germain |
|---|---|---|---|---|
| round 13 | 12.6 (fails) | 7.9 (fails) | 0.87 | 2κ 10.6 |
| a + b + rows (`form_of_magnitudes2`) | 0.220 (4.5×) | 0.130 (7.7×) | 0.0011 | 2ρ 0.169 |
| j (`…3`) | 0.147 (6.8×) | 0.089 (11×) | 0.0008 | 2ρ 0.096 |
| Axis (`…4`) | 0.067 (15×) | 0.045 (22×) | 0.0003 | 2κ 0.049 |
| κ split (`…5`) | **0.033 (30×)** | **0.026 (38×)** | 0.0002 (5400×) | 2ρ 0.016 ≈ 2κ 0.015 |

### The table (`form_of_magnitudes5`; `table.py`, `table2.py`)

N = 0.2 for the candidate boxes (the near cull gives 0.1999); K' = w (the principal point within
the picture); G = 0.65 w/F. Largest S is the largest scale bound whose budget line holds, with all
side conditions.

| box | F | N | w | P | largest S proved | S F / N |
|---|---|---|---|---|---|---|
| bicycle bench (S 0.07) | 1158 | 0.54 | 1.66 F | 1.66 | 480 | 1.0 · 10⁶ |
| saint-germain bench (S 5.6) | 1158 | 0.2 | 1.66 F | 47.8 | 180 (32×) | 1.0 · 10⁶ |
| hornedlizard bench (S 3.1) | 1158 | 0.2 | 1.66 F | 201 | 179 (58×) | 1.0 · 10⁶ |
| candidate | 2048 | 0.2 | ≤ 2F | 4096 | **62** | 6.4 · 10⁵ |
| candidate | 2048 | 0.2 | ≤ 8F | 4096 | 21 | 2.2 · 10⁵ |
| candidate | 4096 | 0.2 | ≤ 2F | 4096 | 16 | 3.3 · 10⁵ |
| candidate | 4096 | 0.2 | ≤ 8F | 4096 | 5.5 | 1.1 · 10⁵ |
| candidate | 8192 | 0.2 | ≤ 2F or 8F | 4096 | none: the centre alone (4δ) is 1.3 qslack | – |
| candidate | 8192 | 0.2 | ≤ 2F | 1024 | 15.6 | 6.4 · 10⁵ |
| candidate | 8192 | 0.2 | ≤ 8F | 1024 | 5.3 | 2.2 · 10⁵ |
| candidate, qslack × 100 | 2048 | 0.2 | ≤ 2F | 4096 | 6900 | 7.1 · 10⁷ |
| ceiling, **estimated** (not proved), qslack 2⁻²⁰ | 2048 | 0.2 | ≤ 2F | – | ≈ 5000 | ≈ 5 · 10⁷ |
| ceiling, **estimated**, qslack × 100 | 2048 | 0.2 | ≤ 2F | – | ≈ 5 · 10⁵ | ≈ 5 · 10⁹ |

At F 2048 / w ≤ 2F / P 4096 the shares at the largest S are 2ρ 0.34, 2κ 0.33, 4δ 0.32
(the centre: X = F · 11 P / (4 N) + K' ≈ 1.2 · 10⁸ pixels off-screen). P bounds where a splat
may be, not its size; a `Tame` box with a smaller P/N (or an off-screen cull) frees that third.

### The ceiling (estimated, not proved)

**The √(A + C) amplification is inherent to an f64 axis.** The code stores the conic as an f64
axis (ax, ay) and two weights. Rounding (ax, ay) alone turns the axis by up to about 2⁻⁵³. For the
conic q = L (d · a)² + C (d × a)², a turn δθ changes q by up to δθ (C − L)/√(L C) ≈ δθ √(λ₁/λ₂)
relative, at the d where tan φ = √(L / C). Such d have q ≥ 1, so `QNear`'s 1 + distance does
not absorb it. With λ₂ ≥ 0.3 (the dilation) and λ₁ ≈ A + C ≈ 2 (S |j|)², every f64 axis carries
a relative error of order 2⁻⁵³ √((A + C)/0.3). No proof constant removes the √. Storing the
inverse covariance entries in f64 instead is worse (λ₁/λ₂, not its square root). The rows' share is linear in S |j| too:
the f64 rotate-then-scale chain errs by a few ulps of S |j| per coordinate, and the dilation
turns that into a relative error ≈ 2 |Δ| / √0.3.

**Estimate.** Worst-case honest constants: the axis' angle within about 4 ulps (eigenvector from
a, b, c at about 3 ulps of W, then the normalisation); each row coordinate within about 6 ulps of
S |j|₁ (unseen 3, unturn 2–3, scale 1, with j's own error). Then the conic's share is
η ≈ (4 √6 · 6 (1 + G) + 2 · 4 · 2.58 √(1 + G²)) 2⁻⁵³ S Z. At G = 1.3 that is ≈ 170 · 2⁻⁵³ S Z.
- **At qslack 2⁻²⁰: S F / N ≲ 5 · 10⁷**, a factor 2–3 either way for the ulp counts. Proved
  today: 1.0 · 10⁶ at bench P, 6.4 · 10⁵ at P 4096. That is 50–80× below the estimate. The slack
  is about 20× in each of ρ and κ, spread over 3–4× losses in each step's constant:
  - the trace's 2⁻⁵⁰ against a real 2⁻⁵¹·⁴;
  - `ratio_faithful`'s 2⁻⁵⁰ against 2⁻⁵²;
  - the Estimate checker's worst-case sizes in `unturn` (entries of size 5 where they are ≤ 1);
  - √6 for six worst-case coordinates.
- **At qslack 100× larger (≈ 10⁻⁴): S F / N ≲ 5 · 10⁹** estimated (linear), and 7 · 10⁷ proved
  with today's constants (M ≤ 2³⁹ is not reached). Past about 10¹⁰ the code's own range
  bounds (A + C ≤ 1.09 · 10²⁰ in `code_axis`, |fx k| ≤ 6 · 10⁵) would need restating.
- The bench scenes need S F / N ≈ 3.2 · 10⁴ (saint-germain) and 1.8 · 10⁴ (hornedlizard).

## Round 13 (20:42–22:03): `form_of_magnitudes` proved; goal still open (**goals 1**)

**`form_of_magnitudes`** (`proofs/Weights.antt`, end of `mod _`): `QNear splat s px py` for the
code's own floats. Its hypotheses are only inequalities on magnitudes, plus the form clause's own
structure. Nothing answers the `form` goal with it, and no contract gained a bound. `Tame`,
`Shadows`, `QNear`, `qslack` and the public contracts are unchanged.

The hypotheses:
- **Magnitudes**:
  - fx, fy ≤ F;
  - |cx|, |cy| ≤ K';
  - pos and shift coordinates within P (P ≥ 0);
  - depth ≥ N > 0, with (11/4) P ≤ K N;
  - 13 w ≤ 20 G fx and 13 h ≤ 20 G fy (G ≥ 0);
  - |scale.i| ≤ S;
  - K₀ ≥ 0 with 1 ≤ K₀ N.
- **Derived numbers**:
  - Y = F (1 + G) K₀ + F + 1;
  - M = 4 (S + 1) Y;
  - δ_r = 3 (S + 1) Y 2⁻³⁹;
  - ρ = 2 δ_r + 4 δ_r² + 2⁻⁵⁰;
  - κ = 2⁻³⁶ (M + 1);
  - τ = 2⁻³³ + 2⁻⁷⁰ (M + 1)²;
  - ℓ = 2⁻⁴⁰ + 2⁻⁴⁹ (M + 1);
  - η_a = 2⁻⁵⁰ + 2 κ + τ;
  - η_e = η_a + ℓ (1 + η_a);
  - η = 2 ρ + η_e (1 + 2 ρ);
  - δ = (6 · 2⁻⁵³ + 2⁻⁶⁰)(F K + K') + 2⁻⁴⁹.
- **Conditions on them**: M ≤ 2³⁹, ρ ≤ 1/4, and η + 4 δ (1 + η) + 16 δ² ≤ qslack.
- **Structure from the form clause**: `sub-x`/`sub-y` are the splat's x and y, as in
  `form_of_tilt`. The splat's ax, ay, along and across are the code's `if-norm-gt` value fields,
  `div-7` and `div-8`. The form clause has these by `cc`, as the weights clause has
  `al_is`/`ac_is`.

To close `form`, the user picks numbers (a `Tame` decision) and applies this lemma once.

**Steps**:
1. **`Axis` at real size**: proved. The new conjunct says 2⁻⁴⁰ (|σ.i| + 2⁻⁶⁰)(|j|₁ + 1),
   and about 9.4 · 2⁻⁴⁴ is counted. The old 2⁻²⁸ conjunct is kept, so every old user is
   unchanged. `j_tight` gives the code's Jacobian row relative to fx k. `Unseen` and `Unturned`
   did not need restating: `Axis`' new conjunct is proved from their present 2⁻⁴⁸ and 2⁻⁴⁴.
   `j_close` was not restated; `j_tight` is the tight version beside it.
2. **δ_r**: proved by `row_tight` and `rows_of_magnitudes`, giving
   δ_r = 3 (S + 1) Y 2⁻³⁹ by the absolute route. The relative route is invalid: an
   anisotropic-scale witness from earlier in the round moves a short row by the long row's error.
3. **θ, ν₀, ℓ for the code's floats**: proved.
   - **Axis.** The θ/r route of round 12 multiplies by √(λ₁ / 0.3), which is too much near
     round. In its place:
     - `axis_gap`, `axis_share_gap`, `axis_tilt` and `axis_share_tilt` give the axis' share
       ν₀ + 2 κ + τ, from the cross product of the float axis with an exact eigenvector, which
       stays small when λ₁ ≈ λ₂.
     - `code_axis` gives that eigenvector, (H + r, B) or (B, r − H) by the code's branch.
     - `root_close` puts each coordinate of that eigenvector within 2⁻⁴⁴ (A + C + 1).
     - `unit_cross` gives ν₀ = 2⁻⁵⁰ past the norm test, and `fallback_small` covers the fallback
       (1, 0).
     - `kappa_ok` and `tau_ok` give κ and τ from M alone. `tau_ok` splits on g ≤ λ₂.
   - **Weights.** `cross_tight`, `gram_det`, `det_close`, `weights_close` and `code_weights`
     give ℓ = 2⁻⁴⁰ + 2⁻⁴⁹ (M + 1).
   - **Size of the rows.** `row_mag` and `gram_of_magnitudes` give A + C ≤ M².
   - **Eigenvector.** `unit_eigen` gives the exact unit eigenvector. Which branch applies can't
     be decided, so `QNear`'s stability picks: ¬(0 < r) gives r ≤ 0 by `≤_of_not-lt`.
   - Round 8's `root_moves`, `unit_moves`, `long_moves` and `ratio_moves_relative` were not
     needed. Their route goes through θ, and θ is what fails near round.
4. **`distance = i · adj(G)`**: proved (`distance_of`, `gram_facts`, `real_inverse`).
5. **`form_of_magnitudes`**: proved. Negative-tested: τ's 2⁻³³ read as 2⁻³⁴ fails.

**Widest box proved.** The box is computed by `box.py` (`/home/user/splat-work/proof-scratch/round13/`), with exact rationals
on the lemma's own budget line. P = 4096 unless stated, and K' = 4F or the bench's 960.

| F | N | G (= 13 w / 20 F) | P | largest S proved |
|---|---|---|---|---|
| 256 | 1 | 1.3 (w = 2F) | 4096 | 7.1 |
| 256 | 1 | 5.2 (w = 8F) | 4096 | 2.7 |
| 256 | 10 | 1.3 | 4096 | 20.8 |
| 512 | 1 | 1.3 | 64 | 3.1 |
| 1024 | 1 | 1.3 | 256 | 1.0 |
| 2048 | 10 | 5.2 | 4096 | 1.06 |
| 2048 | ≤ 1 | any | 4096 | none |
| bicycle bench (1158, 0.54, 1.08) | | | 1.66 | 0.23 (the bench's S is 0.07: fits) |
| saint-germain, hornedlizard bench (1158, 0.2) | | | 47.8, 201 | none (S 5.6, 3.1 needed) |

So the proved box is small. It holds roughly while 4 (S + 1)(F (2 + G) / N) ≲ 1.6 · 10⁴. At
saint-germain's bench numbers the shares, as multiples of qslack, are:

| share | × qslack |
|---|---|
| 2κ | 10.6 |
| 2ρ | 2.0 |
| 4δ | 0.002 |
| τ | 0.0002 |
| ℓ | 0.0006 |

**What limits it, for whoever widens it:**
- **κ: the most.** κ ≈ 23 E / √(λ₁ λ₂) with E = 2⁻⁴³ (A + C + 1) the eigenvector's coordinate
  error, so κ ∝ √(A + C), the needle amplification. Two crudenesses add to it:
  - E comes from `ha`/`hc` at 2⁻⁴⁹ in the weights prefix. `row_trace_tight` gives 2⁻⁵⁰, and the
    real error is about 2⁻⁵¹·⁴. Tightening it gives E ≈ 2⁻⁴⁶, about 4–8× in κ.
  - M = 4 (S + 1) Y bounds √(A + C) about 10× over at the bench, because Y is the worst-case
    |j|₁.
- **ρ: next.** δ_r carries the same crude (S + 1) Y.
- Neither is a contract limit any more. Both are constants in proofs, so tightening them needs
  no `Tame` decision.

## Round 12 (19:14–20:40): `form` from magnitudes; goal still open (**goals 1**)

Nothing here answers the `form` goal or enters a contract; `Tame` is unchanged. All lemmas are in
`proofs/Weights.antt` and are proved (no holes); "estimated" below means a number, not a proof.

**What `form` needs, in one line** (`form_of_bounds`, round 11): with δ the centre's error per
coordinate and η the conic's share, η + 4 δ (1 + η) + 16 δ² ≤ qslack = 2⁻²⁰ ≈ 9.54 · 10⁻⁷.

**δ from magnitudes: proved** (`centre_of_magnitudes`). Hypotheses, all parameters: fx, fy ≤ F;
|cx|, |cy| ≤ K'; every coordinate of pos and of the camera's shift within P; depth ≥ N > 0;
K with (11/4) P ≤ K N (so |u|, |v| ≤ K: |m.x| ≤ (7/4) P by Cauchy, and 11/4 covers the
rounding). Conclusion, from `project`'s own contracts (`Centred`'s 2⁻⁵³ and the f64 divisions
and products): |x − s.x|, |y − s.y| ≤ δ = (6 · 2⁻⁵³ + 2⁻⁶⁰)(F K + K') + 2⁻⁴⁹. So |x|, |y| ≤
X = F K + K' = F · 11 P / (4 N) + K', and δ ≈ 6.7 · 10⁻¹⁶ X. `form_of_magnitudes_given_conic`
puts this into `form_of_bounds`: `QNear` from the magnitudes and η alone.

**η, the conic's share: the decomposition is proved, its inputs are not.**
η = 2 ρ + η_e (1 + 2 ρ) (`conic_compose`), where
- ρ = 2 δ_r + 4 δ_r² + 2⁻⁵⁰ is the rows' share (`rows_share` = `gram_perturb` +
  `inverse_perturb`, needs ρ ≤ 1/4): δ_r² bounds |a − A|² + |b − B|² for the float rows a, b
  against the spec's A, B; the 0.3 dilation of the Gram matrix makes it relative.
- η_e = η_axis + ℓ (1 + η_axis) is the eigen pipeline's share (`eigen_compose`): ℓ the weights'
  relative error, and η_axis = ν₀ + 3 b₀ + 2 κ + τ (`axis_turn`) for the float axis
  e' = (1 + α) e + β e⊥ against the exact eigenvector e, with |ν| ≤ ν₀ ≤ 1/2 for
  (1 + α)² + β² = 1 + ν, β² ≤ b₀, β² (L − C)² ≤ κ² L C, β² C ≤ τ L, L ≤ 2 C.
- `axis_share` puts `axis_turn` in the code's terms: for a float axis e' = e + δ with |δ| ≤ θ,
  ||e'|² − 1| ≤ ν₀ ≤ 1/2 and the weights' ratio C / L ≤ r² (2 ≤ r²),
  η_axis = ν₀ + 3 θ² + 2 θ r + θ² r². With r² = across / along ≤ λ₁ / 0.3, the 2 θ r term is
  the one that matters: a needle (large λ₁) multiplies the axis' error by √(λ₁ / 0.3).
- `conic_of_parts` chains them all, every constant explicit: from δ_r (rows), the exact eigen
  data of the float rows' Gram matrix, θ, ν₀, r (axis) and ℓ (weights), the float form
  L' (d · e')² + C' (d × e')² is within η q of the spec's conic q = dᵀ G⁻¹ d, with
  η = 2 ρ + η_e (1 + 2 ρ), η_e = η_a + ℓ (1 + η_a), η_a = ν₀ + 3 θ² + 2 θ r + θ² r²,
  ρ = 2 δ_r + 4 δ_r² + 2⁻⁵⁰. This is the `shape` hypothesis of `form_of_bounds` once the floats
  are tied to these parameters.
- In exact arithmetic the code's `long`, `det`, `1/norm` give the conic exactly (round 8's
  `long_eigen`, `eigen_distance`, `axis_distance` in `Forms.antt`), so the eigen pipeline's share
  is all rounding.
- Not proved: (i) δ_r from magnitudes (blocked, below); (ii) θ, ν₀ and ℓ from the code's floats.
  `unit_of` (round 11) gives ν₀ = 2⁻⁵⁰; round 8's generic `root_moves`, `unit_moves`, `long_moves`,
  `ratio_moves_relative` give θ ≈ 9 · 2⁻⁵⁰ (a + c) / norm ≈ 2⁻⁴⁷ and, with `cross_close` taken
  against √det (round 8's note), ℓ ≈ 2⁻⁵¹ √((a + c) / 0.3); none of this is wired to the code's
  floats yet. Estimated η_e ≈ 2 · 2⁻⁴⁷ r + 2⁻⁵¹ r with r ≈ √((a + c) / 0.3): about 3 · 10⁻⁹ on the
  bench (a + c ≈ 10¹⁰), at most 2 · 10⁻⁸ by the round-11 count.

**The blocker, (i): `Axis`' contract is too coarse for `form`.** `Axis` (`specs/Refines.antt`)
promises each row coordinate within 2⁻²⁸ (|j|₁ + 1), absolute; the rows' share then is
η_rows = 2 ρ ≈ 4 √6 · 2⁻²⁸ (|j|₁ + 1), and η_rows ≤ qslack / 2 needs |j|₁ + 1 ≤ 13, i.e. F / n
below about 10. **Witness** that no proof can get past it (a contract-allowed value, not a fault
of the code): fx = 1000, depth 1, |j|₁ ≈ 1000, a row with |A|² = 0.3 moved by 2⁻²⁸ · 1001 =
3.7 · 10⁻⁶ along itself moves q by ≈ 1.2 · 10⁻⁵ of itself, 13 qslack. The code's real error is
far smaller (f64 throughout, about c · 2⁻⁵³ S |j|₁ per coordinate, c ≈ 10 estimated), so the fix
is a contract decision for the coordinator: restate `Axis` (and `Unseen`, `Unturned` under it,
now 2⁻⁴⁸ and 2⁻⁴⁴ of (|v|₁ + 1)) as c · 2⁻⁵³ · |scale| · (|j|₁ + 1). Even then `rows_share`
gives η_rows ≈ 4 √6 · c · 2⁻⁵³ · S · (|j|₁ + 1) with |j|₁ ≈ (F / n)(1 + 13 w / (20 F)), which
fits qslack / 2 only for S (|j|₁ + 1) ≤ 2.5 · 10⁷ (estimated, c = 10).

So **`form_of_magnitudes` (only inequalities on S, F, P, n, w/F) is not proved**: its η input
(i) is blocked by the contract, and (ii) is not done. What is proved is
`form_of_magnitudes_given_conic`, the same with η as the one non-magnitude hypothesis, and
**`form_of_parts`**: `QNear` from the magnitudes (for δ) and the conic's parts δr, θ, ν₀, r, ℓ as
parameters (with the exact eigen data of the float rows' Gram matrix, and the splat's along,
across, ax, ay tied to L, C, e + δ), under the single budget line
η + 4 δ (1 + η) + 16 δ² ≤ qslack with η = 2 ρ + η_e (1 + 2 ρ) as above. Its one hypothesis that
is neither a magnitude nor a part, `distance s px py ≡ i (g₃ dx² − 2 g₂ dx dy + g₁ dy²)` for the
spec's rows A, B, is `project`'s own definition (s.a = c · inverse, s.b = −b · inverse,
s.c = a · inverse; one unfolding of `proj`, not written). So `form` = `form_of_parts` + bounds on
δr, θ, ν₀, ℓ for the code's floats; δr is the blocked one (also through `j_close`'s local 2⁻²⁰,
which times the scale is already past qslack, and would need tightening with `Axis`).

**Concrete choices** (δ proved by `centre_of_magnitudes`; η_rows estimated with the restated
contract, c = 10; η_e estimated ≈ 2 · 10⁻⁸; budget qslack = 9.54 · 10⁻⁷):

| choice | X = F K + K' | δ (proved) | 4 δ / qslack | η_rows (est.) | fits? |
|---|---|---|---|---|---|
| bench, bicycle (F 1158, P 1.66, n 0.54, S 0.07) | 1.1 · 10⁴ | 7.2 · 10⁻¹² | 0.00003 | 3 · 10⁻¹² | yes (est.) |
| bench, saint-germain (P 47.8, n 0.2, S 5.6) | 7.6 · 10⁵ | 5.1 · 10⁻¹⁰ | 0.002 | 7 · 10⁻¹⁰ | yes (est.) |
| bench, hornedlizard (P 201, n 0.2, S 3.1) | 3.2 · 10⁶ | 2.1 · 10⁻⁹ | 0.009 | 4 · 10⁻¹⁰ | yes (est.) |
| today's `Tame` (F 65536, P 4096, n 0.2, S 4096) | 3.7 · 10⁹ | 2.5 · 10⁻⁶ | 10.3 | 9 · 10⁻⁵ | **no**: the proved δ bound alone is 10 budgets (and `form` is false here, round-8 witness) |
| F 2048, today's other bounds | 1.2 · 10⁸ | 7.7 · 10⁻⁸ | 0.32 | 2.8 · 10⁻⁶ | δ yes (proved); η no (est.), yes (est.) for S ≤ 690 |
| n 1, F 8192, today's other bounds | 9.2 · 10⁷ | 6.2 · 10⁻⁸ | 0.26 | 2.3 · 10⁻⁶ | δ yes (proved); η no (est.), yes (est.) for S ≤ 860 |

(K = 11 P / (4 n), K' the bench's cx = 960 or 2¹⁴, 2¹⁶ for the last two; w / F = 1.66 on the
bench, 8 for `Tame`.) The η_rows column is a worst-case bound through `rows_share`'s absolute δ_r
against the 0.3 dilation; round 6 measured 0.81 qslack at F 65536, so the bound is pessimistic.

Lemmas added this round: `centre_of_magnitudes`, `form_of_magnitudes_given_conic`,
`gram_perturb`, `pd2`, `inverse_perturb`, `rows_share`, `axis_turn`, `axis_share`,
`eigen_compose`, `conic_compose`, `conic_of_parts`, `form_of_parts`.

**Picture check** (`/home/user/splat-work/proof-scratch/round11/`; round 11's arithmetic change,
`bin/demo_old` against `bin/demo_new`; compared by `cmp.py` in the scratchpad, per byte):
- saint-germain-villas camera 0, 1920 × 1080, 500 000 Gaussians (finished 20:24 and 20:28, about
  2.5 h each): **0 pixels changed** old against new, largest difference 0.
- 128 × 128 cameras (`small/*.cams`: camera 0 with fx, fy scaled by 128/1920, centre 64, 64):
  saint-germain old against new 0 pixels changed, new against `refsplat --double --ideal`
  0 pixels changed; bicycle the same (0 and 0). Pictures not blank (65 % and 22 % of pixels lit).


## Round 11, `form_given` (19:09–19:13): `form` as a conditional lemma; goal still open

In `proofs/Weights.antt`, used by no answer (the `form` goal is not answered with assumed bounds,
and no contract gained a bound):
- `form_given`: `QNear splat s px py` from two shares as explicit hypotheses: the **conic share**
  η, |L (d · e)² + C (d × e)² − q| ≤ η q at the spec's centre (L, C, e the float along, across
  and axis, q the spec's distance), and the **centre share** ε, L (σ · e)² + C (σ × e)² ≤ ε² for σ
  the centre's error, with η + ε (1 + η) + ε² ≤ qslack (`shift_near` for the move).
- `centre_share`: ε = 4 δ from |x − s.x|, |y − s.y| ≤ δ, weights ≤ 4 and |e|² ≤ 3/2.
- `form_of_bounds`: the two with `Weights` and `UnitAxis` (both proved now) supplying the
  weights and the axis: left to prove of `form` are η and a δ, as parameters, with
  η + 4 δ (1 + η) + 16 δ² ≤ qslack. `Centre`'s δ = 2 is far too coarse; f64 meets δ = 2⁻²⁴ out to
  about 10⁸ pixels (round-8 count), and the round-8 miss (2.29 · 10⁹ pixels) is outside that.

## Round 11, weights (18:45–19:09): `returns-clause-weights` proved; **goals 1** (`form`)

All six clauses of `Weights`, against the Gram matrix of the rows a₁, a₂ **as the code finds
them** (A = |a₁|², C = |a₂|², B = a₁ · a₂, exact reals of the floats; B² ≤ A C by Lagrange's
identity), so the rows' own error (1/32 each, `row_close`) enters only through the size bound
A, C ≤ 5.3 · 10¹⁹ (`row_norm`, `near_square`, `clamp_size`; k ≤ 1/0.1999, fx k ≤ 327845, the
clamp ≤ 26/5). Lemmas (`proofs/Axes.antt`, `proofs/Weights.antt`, answer in `Weights.antt`):
- `long_ceiling` (clauses 1–4): long between 0.28 and 1.4 · 10²⁰ and within a relative 2⁻⁴⁸ of
  (a + c)/2 + root, along between 2⁻⁶⁷ and 4.
- `root_tight`: root ≤ (A + C)/2 (1 + 2⁻⁴¹) + 2⁻⁴¹ (the exact half² + B² ≤ ((A + C)/2)²).
- `dot_wide`: a `Dotted` sum within 2⁻⁵⁰ of half the squares, up to 2²⁰⁰ (wide rounding).
- `cross_coord`: a float cross coordinate r has r² ≤ (3/2) X² + 2⁻⁹⁹ (U² + V²) for X = U − V exact.
- `det_bounds`: 0.3 (A + C) + 0.09 ≤ (1 + 2⁻⁴⁴) det and det ≤ (1 + 2⁻⁴⁴)((3/2) A C + 0.3 (A + C)
  + 0.09), all sums wide (A C reaches 10³⁹).
- `weights_tail` (clauses 5, 6): long ≤ (10/3)(1 + 2⁻²¹) det gives across ≤ (10/3)(1 + 2⁻²⁰);
  det ≤ 2 (1 − 2⁻³⁰) long² (as long ≥ (A + C)/2 + 0.3 less 2⁻⁴⁶, and (A + C)² ≥ 4 A C) gives
  1/long ≤ 2 (1 − 2⁻³⁰) long/det, so along ≤ 2 across.
- Uses `Forms`' `row_trace_tight` (so `Weights` sits after `Forms` in `Lib.antt`). `Forms` has
  its own `dot_close` and `cross_close` (relative range, absolute form), kept as they are.

Note for the coordinator: `pixel` uses only across ≤ 4 of clause 6; (10/3)(1 + 2⁻²⁰) is proved
as stated anyway.

## Round 11, axis (18:15–18:30): `returns-clause-axis` proved; **goals 2**

`project`'s axis test is now `norm > 2⁻⁶⁰` (was `norm > 0`): below it a = c (otherwise
|a − c| ≥ 2⁻⁵⁴, both being floats ≥ 0.3), |b| < 2⁻⁶⁰, the splat is round and (1, 0) serves; it
is where b² could be subnormal and (ex, ey) / norm off unit length by a quarter (round 9), which
`UnitAxis`'s second disjunct allowed for, but proving that disjunct needs `det` against a and c.
With the test, the first disjunct (within 2⁻⁵⁰) always holds. Pictures: synth_small 0–4
byte-identical to the round-11 binary; `cex.py check` 0 misses.

The proof (`proofs/Axes.antt`, answer in `proofs/Skips.antt` after `skips`, sharing its rows):
- `facts`: `wide_relative` (one f64 rounding up to 2¹⁰⁰⁰, underflow charged at its true 2⁻¹⁰⁷⁵,
  not `relative`'s 2⁻¹⁷⁶), and from it `product_wide`, `sum_wide`, `difference_wide`,
  `quotient_wide`, `root_wide`: half² and b² reach 2¹³⁴ for a tame input (2²⁰⁶ by the crude row
  bounds used here), past `relative`'s 2¹²¹.
- `product_nonneg_wide`, `sum_nonneg_wide`, `square_wide`: signs kept, up to 2¹⁰⁰⁰.
- `dotted_size` (b ≤ 2⁹⁴ from rows ≤ 2⁴⁵), `eigen_root` (half, root finite, ≤ 2¹⁰², 2²¹⁰),
  `norm_finite`, `half_lit`, `limit60_lit`.
- `unit_of`: for |ex|, |ey| ≤ 2⁴⁰⁰ and norm ≥ 2⁻⁶⁰, |ax² + ay² − 1| ≤ 2⁻⁵⁰ (S found to
  (2⁻⁵² + 2⁻¹⁰⁵) S, norm² to (2⁻⁵¹ + 2⁻⁵⁶) S, each quotient 2⁻⁵² of its square; about
  6.1 · 2⁻⁵³ in all). Negative test: at 2⁻⁵² it fails.

## Round 11, second part (17:45–18:15): q by TwoSum and `dot2`; `Weights` at 2⁻⁶⁷; `pixel` re-proved

The decision on the false 2⁻⁶² (section below): change plain's arithmetic for q, restate the bound
as what is true, keep `Tame` and `qslack`. Done; **goals 3** (`project`'s `form`, `axis`,
`weights`), `blend-pixel` proved again against the true bound.

**The arithmetic** (`src/blend.rt`): `dx, ex = split_sum(x, −s.x)` (TwoSum: dx + ex = x − s.x
exactly) and likewise dy; along = `dot2(dx, ex, ax, dy, ey, ay)` and aside =
`dot2(dy, ey, ax, dx, ex, −ay)`, where `dot2` finds each product's rounding error by fma
(`p = a b`, `r = fma(a, b, −p)`) and adds p + q, then r + t, then the small terms ea b + ec d.
The rest of q (the squares, the weights, the sum) is as before. Contracts (in `Refines.antt`):
`split_sum` requires both terms within 2⁴⁰ and ensures `WideSplit` (dx + ex exact, |ex| ≤ 2⁻¹¹);
`dot2` requires `Dot2Ready` (|a|, |c| ≤ 2⁴¹, |ea|, |ec| ≤ 2⁻¹¹, |b|, |d| ≤ 2) and ensures `Dot2`:
within 2⁻⁵¹ |X| + 2⁻⁹⁷ (|a b| + |c d|) + 2⁻⁵⁸ of the exact X = (a + ea) b + (c + ec) d. Both
proved (`proofs/Dots.antt`, with `facts`' new `fma_relative` and the `fma_pair` lemma); the helpers'
contracts were written and proved first, as asked.

**The new budget line** (`qslack`'s comment): pixel's own share of q's error is now
10⁻¹⁴ q + 10⁻¹³ (`q_tight2`, `q_float2`), against 871 · 10⁻⁹ q + 9 · 10⁻¹³ before; α is within
0.6065 qslack + 10⁻¹⁴ ≈ 5.8 · 10⁻⁷ of the spec's from q, and `alpha_close` still takes
k ≤ 88 · 10⁻⁸, t ≤ 10⁻¹² (the new bound is weakened to the old form for it, so the rest of
pixel's proof is unchanged). The bound needs only across ≤ (2³⁵)² along (from 2⁻⁶⁷ ≤ along and
across ≤ 4): the 2⁻⁹⁷ term of `Dot2` times 2³⁵ is still below 2⁻⁶⁰. No √(across / along) cap
is left in the argument (`q_tight`, `q_float`, `pair_tight` are removed).

**`Weights`** now says 2⁻⁶⁷ ≤ along (the witness below gives 2⁻⁶⁶·⁴³); its comment in
`Refines.antt` has the corrected derivation (rows of J up to 700 fx² for w ≤ 8 fx, a + c <
1.03 · 10²⁰ < 2⁶⁷). The rest of `Weights` unchanged.

**Checks** (`/home/user/splat-work/proof-scratch/round11/`, `newalpha.py` the Python model of
the new arithmetic, `bin/demo_new` the new binary):
- synth_small cameras 0–4: **0 pixels changed** against the old plain (byte-identical), and within
  1 level of `refsplat --double --ideal` (3, 2, 2, 3, 1 pixels differ by 1, none by more).
- `cex.py check bin/demo_new plain`: 0 misses.
- `clampneedle.py` (seed 2): worst 0.433 of a miss (0.546 with the old arithmetic); `climb.py`
  0.506 (0.58). Round 9's `needle_q` (random and climb): 0.205 (record 0.275).
- At the worst pixel (`decompose.py`) pixel's own error is now 0.0 of qslack; what is left
  (0.84 qslack) is `form`'s, i.e. `project`'s share.
- saint-germain-villas camera 0: old and new byte-identical (finished 20:28; round 12 above).

## `Weights`' 2⁻⁶² ≤ along is false for a tame input, and `pixel`'s proof leans on it (round 11, 17:43)

**Witness** (`/home/user/splat-work/proof-scratch/round11/witness.py`, plain's replica `oracle.py`):
camera identity (right, down, ahead the axes, shift 0), fx = fy = 65536, 524288 × 524288 pixels
(width = 8 fx, which `TameCamera` allows), cx = cy = 65536; one Gaussian at pos = (−4096, −4096,
0x3E4CCCD4 = 0.2000001), scale (4096, 4096, 4096), rot (1, 0, 0, 0). Its centre is beyond both
clamps (u, v ≈ −2 · 10⁴ against limits ±5.2), so each row of J is fx k (1, 0, 5.2) and
fy k (0, 1, 5.2), |a1|² ≈ |a2|² ≈ 4096² (5 fx)² · 28.04 ≈ 5.05 · 10¹⁹, a + c = 1.0102 · 10²⁰ and
plain finds **along = 1.0078 · 10⁻²⁰ = 2⁻⁶⁶·⁴³** < 2⁻⁶² (across = 5.55 · 10⁻¹⁹, so the other
clauses of `Weights` hold here). The comment in `Refines.antt` bounds |J's rows|² by
(fx² + (13 w / 20)²) / 0.2² but then evaluates it as if w were near fx; with w = 8 fx it is
28 fx² / 0.04, and λ₁ ≤ a + c ≈ 1.02 · 10²⁰ < 2⁶⁷ (Tame's 1/1024 slack included). What is true:
**2⁻⁶⁷ ≤ along**, the rest of `Weights` as it is (not yet proved).

**Why it matters.** `pixel`'s proof uses `2⁻⁶² ≤ along` only through `weights_facts`: across ≤
3921000000² · along, i.e. √(across / along) ≤ 3.93 · 10⁹, which bounds q's own rounding
(`q_tight`'s 871 · 10⁻⁹ q, and α's share 3.26 · 10⁻⁷ of the 1/1050000 budget). With 2⁻⁶⁷,
√R ≤ 2.2 · 10¹⁰ and that share is 1.85 · 10⁻⁶, past ε alone. The other route, through |d|
(q's own error is about 2u |d| |aside| across; Tame gives |centre| ≤ fx · 8192 / 0.2 + 65536 ≈
2³¹·³ per coordinate), gives α's share about 4.4 · 10⁻⁷, which with `form`'s 5.83 · 10⁻⁷ is
1.02 · 10⁻⁶, still past 1/1050000 = 9.5 · 10⁻⁷. So `pixel` cannot simply be re-proved against the
true bound: one of `Tame` (e.g. w ≤ fx, or scale · fx smaller), the error budget (`qslack`), or
plain's arithmetic for q (dx, dy and aside with less error) has to give. (Resolved by the last:
section above.)

**No `render` counterexample found.** Needles along a row of J at the clamp of a wide picture
(`round11/clampneedle.py`, `climb.py`; 8000 random, 2 climbs of 7 minutes) reach Δα = 7.2 · 10⁻⁷,
score **0.58** of a miss (the round 9 record for plain was 0.275, with narrow pictures): the bound is
not reached because Tame's |pos|, |shift| ≤ 4096 keep the pixel within about 2.7 · 10⁹ pixels of
the centre while σ along the needle is up to 7 · 10⁹.

**`UnitAxis`**: believed true (where half ≠ 0, |half| ≥ 2⁻⁵⁵ and every step of the norm is
relative; where half = 0 and b² is subnormal, ex = fl(√fl(b²)) makes fl(ex²) = fl(b²), so
ax² + ay² is within about 1/4 of 1, and a = c makes across ≈ along). Not proved: the facts'
relative lemmas allow results only up to 2¹⁰⁰ (a + c reaches 2⁶⁶·⁵, ex² 2¹³³) and take an
absolute 2⁻¹⁷⁶ for underflow, so the subnormal case needs finer rounding lemmas than exist.

## fast's `render` is false for a tame input: a far-off needle crossing the picture (round 9, 15:20)

**fast, not plain.** A side-on needle whose centre is 4.1 · 10⁷ pixels left of the picture and
2.7 · 10⁷ below it, crossing the picture. fast leaves it out of the pixels it crosses and draws the
background: **8** at (48, 8), where the spec allows 113–116 at 1/1000 (114–115 at 1/1000000), and
8 at (49, 8) where 46–48 is allowed. plain gives 114 and 47. The scene is `far` in
`bench/tools/cex.py` (`cex.py check DEMO fast` reports 2 misses, `cex.py check DEMO plain` 0). The
background is positive and the colour 0.79, so fast's `render` takes no fallback: it is not wild,
not crowded, and has no negative background, and the demo's `fast` mode runs the same stages.

Input (all f32, bit-exact; found by `/home/user/splat-work/proof-scratch/round9/fasttest.py fast 2`,
scene 32, files `round9/ft/fast_2_32.splt`, `.cams`):

- camera: 64 × 64, fx = fy = 0x462B50FC (10964.246), cx = 0x42074A2A (33.822426),
  cy = 0x4174356B (15.263041); right = (0xBF7712A0, 0xBE8607DA, 0), down = (0x3E8607DA, 0xBF7712A0,
  0), ahead = (0, 0, 1) (a turn of 195° about z); shift = (0xC428C5D3, 0x43DEE1CC, 0) =
  (-675.091, 445.764, 0); background 0x3D04FFEE (0.0324706) in all three channels. `check`
  accepts it.
- one Gaussian, degree 0: pos = (0x44400F67, 0xC37D7EB2, 0x3EBA8599) = (768.2407, -253.4949,
  0.3643005), scale = (0x4533A8DB, 0, 0) = (2874.55, 0, 0), rot = (0x3F7CC19A, 0, 0, 0xBE227E83),
  opacity 0x3F3B3197 (0.73123), sh₀ = 0x3F842D6A (1.03264) in all three channels (colour 0.7913).

The spec's centre is x = -4.0636 · 10⁷, y = 2.6832 · 10⁷; at (48, 8) its q is 0.575012, α 0.548.

**Cause.** `fast/src/raster.rt`, `draw_all`, chooses the vectors (8 lanes of a row) a splat
reaches by f32 arithmetic: `centre = (splat.x - fx0) as f32`, `s = splat.s as f32`, `dy` as f32,
`line = centre + s · dy`. Here `x - x0` and `s · dy` are each about 4 · 10⁷, whose f32 ulp is 4, so
the f32 line in row 8 is -4.0 where the f64 one is -0.505; the region is 3.2 pixels wide on each
side of the line there, so vector 0 (columns 48–55) is judged out of reach (4.0² > span 10.0)
although it is not (0.505²). The row's own f64 arithmetic in the `far ≥ 256` branch is right, but
it only draws vectors the f32 selection kept. (FACT vectors in `fast/NOTES.md` says an error there
can only drop lanes at q ≈ reach; that holds only where the f32 line is good to 2⁻¹³ pixel, which is
FACT rows' condition far < 256.) The same cause gives the other misses of the run (checked with
`round9/diag/sel.py` in scenes 22, 63 and 67), e.g. scene 63 (centre 1.1 · 10⁸ off, 38 where 75–77
is allowed, f32 line -8.0 against -1.67) and scene 67, the nearest (centre 9.1 · 10⁶ off, 17 where
20–22 is allowed, f32 line 3.0 against 4.16 on a half-width of 4.9).

**Smallest fix** (not made; fast/ is not mine to edit): in `draw_all`, find each row's `line`
for the selection in f64, as the far branch draws it:
`line[k] = ((splat.x - fx0) + splat.s * ((first + 8 j + k) as f64 + fy0 - splat.y)) as f32`, or
equally take the f64 route for the selection whenever `far ≥ 256` (compute `far` first). The span
`t = reach - dy² ic` in f32 is fine: dy's f32 error is 2 in 2.7 · 10⁷, a relative 10⁻⁷ of dy² ic.
`Tame`, the tolerance and the contracts are unchanged.

**Searched.** fast: 150 far needles (`fasttest.py fast 2 150`: centre distance L = 10^U(4, 9.3)
pixels, fx 8192–65536, depth 0.2 + U(0.001, 0.3), colour 0.5–3, background 0–0.3, opacity
0.3–1): by scene 89, misses in 9 scenes (2 to 123 pixels each), with L from 9.7 · 10⁶ to
1.7 · 10⁹; none at L below 9.7 · 10⁶, where the f32 ulp of the centre is 1 or less. plain, same family at 1/1000000 (`fasttest.py plain 3 80`): 0 misses in 80 scenes.
plain, the coordinator's amplified family (side-on needles, scale up to 4096, depth 0.2 + 10⁻⁴…10⁻²,
fx 32768–65536, centre 2³⁰–2³¹ off, large colour against a negative background, α mid-range;
`round9/needle_q.py`, `align.py`): no miss. The score is the α error over the error that would
move a byte, `Δα / (ε + 1/(510 gain))`, a miss above 1. Best 0.275 (Δα = 3.3 · 10⁻⁷ at q = 1.84,
seed 21 climb); aligning the five roundings of the centre across a needle (`align.py`, 2 · 12
bases · 6000 jiggles) reached an error of 2.5 · 10⁻⁷ = 2⁻²¹·⁹ across, about 45 % of the
fully aligned bound, but a score of only 0.063. A miss for plain needs Δα above about 1.18 · 10⁻⁶.

## `pixel` cannot be proved from `Shadows` as stated (round 9, 15:24)

`Shadows` says nothing of `ax`, `ay`, `along` or `across` one by one, only of `form`, which is
unchanged when the axis is scaled by t and both weights by 1/t². So a splat can meet every clause
of `Shadows` and still make `blend`'s floats overflow. Witness
(`/home/user/splat-work/proof-scratch/round9/pixel/scaled.py`): the spec's splat of a scale-0
Gaussian (covariance 0.3 I) centred at (32, 32), and the float splat with x = y = 32, ax = 2⁵²⁰,
ay = 0, along = across = the f64 of 2⁻¹⁰⁴⁰ / 0.3 (subnormal, a relative 2⁻³⁷·³ off), the opacity,
depth and colours exact, and tiles covering the picture. `form` is then the spec's distance times
(1 − 5.8 · 10⁻¹²) at every real point, so `form` (QNear at 2⁻²⁰, 6 · 10⁻⁶ of its bound), `x`, `y`,
`skips` and the rest all hold. At (33, 32) `blend` finds along = 2⁵²⁰, along² = inf, q = inf,
α = 0, and skips the splat; the spec's q is 3.33 and α = 0.189, which the strict rules require it to
draw. So `blend-pixel`'s goal is false from its `requires`, whatever the error budget; `project`
never makes such a splat, but `pixel` sees only `Shadows`.

What would close the gap (a change to `Refines.antt`'s `Shadows`, for the coordinator to decide;
`project` would then have to ensure it, which f64 does):

- `axis`: `ax`, `ay` finite and nearly a unit vector, e.g. `near (𝟙 / 1125899906842624) 𝟙 (real ax *
  real ax + real ay * real ay)` (2⁻⁵⁰; f64's ex/norm, ey/norm with norm = √(ex² + ey²) is within
  about 3 · 2⁻⁵³, and the fallback (1, 0) is exact);
- `weights`: `along` and `across` finite, positive and at most 4 (f64 gives along = 1/long ≤ 1/0.3
  and across = long/det ≈ 1/λ₂ ≤ (1/0.3)(1 + 2⁻²⁰), λ₂ ≥ 0.3).

**Round 9, 15:27: added, as the coordinator decided.** Before stating them, a search of the
replica (`round9/pixel/axis.py`, 2 × 20 000 tame Gaussians, edge-on disks and needles included)
gave ax² + ay² within 2⁻⁵⁰·⁹ of 1 and along, across at most 3.3333333; but **2⁻⁵⁰ is false for the
axis**: where a = c = 0.3 exactly (subnormal scales, |a₁|² below an ulp of 0.3) and b is near
10⁻¹⁶¹, b² is a subnormal k · 2⁻¹⁰⁷⁴ and ax² + ay² lies anywhere in [1 − 1/(4k), 1 + 1/(4k)]. A tame
Gaussian reaches it (`round9/pixel/reach2.py`: identity camera, fx = fy = 64, pos (0, 0, 1),
scale (2.31 · 10⁻⁴¹, 2.31 · 10⁻⁴¹, 0), rot (1, 2⁻¹⁴⁹, 8.0 · 10⁻⁴⁰, 0): b = 9.8 · 10⁻¹⁶²,
ax² + ay² = 1.0117). Below b ≈ 10⁻¹⁶² b² is 0, norm is 0 and the fallback (1, 0) is exact. So the
clause is stated as what is true, `UnitAxis`: ax, ay finite, and ax² + ay² within **2⁻⁵⁰** of 1
(about six roundings, 6u; 2⁻⁵⁰·⁹ found), **or** within 1/2 of 1 with across ≤ 2 along (the splat
nearly round, as it is where a = c: along = across = 3.3333333333333335 in the example). `pixel`
needs the disjunction, not just 1/2: its own rounding of q moves α by about e⁻¹ · 2u · |axis| ·
√(across / along) at worst (q_along = q_across = 1), which at √(across/along) up to 2³¹·⁹ is
3.2 · 10⁻⁷ for a unit axis but 3.9 · 10⁻⁷ for |axis| = 1.22, against the 4.2 · 10⁻⁷ that ε leaves
after `form`'s 5.79 · 10⁻⁷. `Weights`, also tightened to what that count needs: along and across
finite, **2⁻⁶² ≤ along ≤ 4** (λ₁ ≤ a + c < 4 · 10¹⁸ under Tame: `round9/pixel/weights.py` found
along ≥ 2⁻⁶⁰·⁹² at the widest splat) and **0 < across ≤ (10/3)(1 + 2⁻²⁰)** (λ₂ ≥ 0.3; det good to
a relative 2⁻²²; 3.3333333 found). (along ≤ across is not claimed: for a round splat the two floats
can differ by an ulp either way.) Both are new clauses of `project`'s
`ensures` (goals `returns-clause-axis`, `returns-clause-weights`, open) and fields of `Shadows`;
`arrange` passes them on. **Goals now 4** (`blend-pixel`; `project-project`'s `form`, `axis`,
`weights`): up by two, both new and believed true.

With these, |dx|, |dy| ≤ 2³³ (`Centre` and Tame's |x| < 2³²) keep every step of `blend`'s q below
2⁷⁰, and its rounding is relative: about 2 u |d| in `aside` (dx, dy and the two products; |ax dy| +
|ay dx| ≤ |d| for a unit axis), which moves α by at most about 2 · 10⁻⁷ at `qslack` = 2⁻²⁰ for the
worst needle (σ√(λmax/λmin) ≤ 2.45 · 10⁹), so 0.6065 qslack + 2 · 10⁻⁷ + exp and opacity ≈ 7.9 · 10⁻⁷
< ε. The rest of the plan for `pixel` is as in "Proof plan" below, with one correction: the bounds
on `left` and `light` cannot be absolute constants carried through the loop, as the number of
splats drawn is unbounded; `light`'s rounding needs a potential in T (each sum rounds by at most
min(u C, C α T), whose total is about u C ln(1/u) but is unbounded by any count-free linear bound),
e.g. a ghost sum D with D ≤ 4 (256 u)^(3/4) C T^(1/4), proved with T^(1/4) = √√T.

### Round 9, 15:40–15:49: two more inner changes for `pixel`, and its lemmas so far

Counting `pixel`'s own error with the AM-GM step (C |aside| · 2u |along| ≤ u √(C/L) q, so q moves
by 2u √(C/L) q, and α by u √(C/L) · q e^(−q/2) ≤ 2u √R / e) showed two more things `pixel` needs:

- **`Weights`: `0 < across` is now `along ≤ 2 across`.** Without it L/C is unbounded, the term
  L |along| · 2u |aside| moves q by u √(L/C) q, and α by any amount. f64 gives along / across =
  det / long² ≤ 1 but for rounding; `round9/pixel/ratio.py` (3 × 20 000 tame Gaussians) found 1.0 at
  most. It implies across ≥ 2⁻⁶³ > 0. Same goal (`returns-clause-weights`), still open, still true.
- **`pixel`'s `requires` adds `Tame scene.now camera.now`** (`render` has it; the call's goal was
  discharged with no change, `.dev` still 4 goals). Without it `pixel` is false: `Shadows` bounds
  no spec colour or opacity, and a splat of colour 10³⁰⁰ makes the float sums lose any absolute
  amount; nor the background, nor the number of splats, which the absolute (subnormal) part of each
  rounding adds up over. From `Tame`: background ≤ 4096 (`Dim`), opacity in [0, 1], colours below
  0.5 + 4096 · 26.4 < 2¹⁷ (crude bounds on the 16 harmonics with |x|, |y|, |z| ≤ 1), and at most
  2³² splats (`Order` gives distinct indices below the number of Gaussians).

The code is unchanged (ghost lines only; the demo binary rebuilt as a cache hit), `cex.py check
plain` 0 misses.

α's budget, as it will be proved: `form`'s part ≤ qslack/2 · (1 + q) e^(−q/2) ≤ qslack/2 · 1.2229
= 5.83 · 10⁻⁷ (`peak_form`); the own part ≤ u √R · q e^(−q/2) ≤ 4.36 · 10⁻⁷ · 0.7478 = 3.26 · 10⁻⁷
(`peak_q`, √R ≤ 3.93 · 10⁹); 0.91 · 10⁻⁷ left for exp (Near64), the opacity (δ ≈ 10⁻⁹), the
product, the min with 0.99 and the second-order terms of `exp_shift`. Where q > 64 both α are below
10⁻¹³ and no shift bound is needed.

Proved in `proofs/Pixel.antt` (each negative-tested by loosening a constant):

| Lemma | What |
|---|---|
| `quartic_room` | (1 − a/8)⁴ ≥ 1 − a on [0, 1]: ρ' = ρ (1 − a/8) keeps T ≤ ρ⁴ |
| `root_room` | min(μ⁴, T) ≤ μ³ ρ where T ≤ ρ⁴ |
| `left_step` | `left` stays within K ρ + N of T across a drawn splat (relative rounding r ≤ K/600, absolute τ) |
| `light_step` | a channel stays within Kl (1 − ρ) + H (1 − T) + N of the spec's |
| `sum_nearest` | a rounded sum is no further from a + b than b is |
| `term_close` | the float term s.c · α · left against c a T |
| `sum_close` | a channel's sum rounds by a ρ (G μ³ + G₂) + τ, by cases on T against μ⁴ |
| `exp_half_one` | e^(1/2) ≥ 1.6355, e ≥ 2.6748 |
| `peak_q`, `peak_form` | q e^(−q/2) ≤ 0.7478, (1 + q) e^(−q/2) ≤ 1.2229 |
| `exp_shift` | e^(−q'/2) − e^(−q/2) ≤± e^(−q/2) (D/2 + D²/4) for q' within D ≤ 1 of q |
| `min_close` | min a b − min c d ≤± e when both pairs are within e |
| `alpha_close` | the real α step: min(c', o'e') within 1/1050000 of min(0.99, O e^(−q/2)), cases q ≤ 64, q ≥ 64 |
| `cross_bound`, `square3` | C a b ≤ s (L a² + C b²)/2 when C ≤ s² L; (a+b+c)² ≤ 3(a²+b²+c²) |
| `own_q` | q's own float error relative to q, from per-term errors v (products) and w (axis) |
| `cauchy_pair` | the exact Cauchy identity for the axis pair (any axis) |
| `q_tight2`, `dot2_tight` | q' − q ≤± qslack (1 + q) + 10⁻¹⁴ q + 10⁻¹³ from `Dot2`'s along, aside (round 11; replaced `pair_tight`, `q_tight`) |
| `rounds_beside`, `exp_close` | a Near64 exp of x ≤ 0 is finite and within bit 50 of e^x |
| `ninety_nine_value`, `min_swap` | the 0.99 constant's value; min commutes |
| `alpha_float` | the float α (`least m c`) is finite and within 1/1050000 of min(0.99, O e^(−q/2)) |
| `q_float2` | all of q's float steps (`split_sum`, `dot2`, products, conic) to `q_tight2`'s conclusion (round 11; replaced `q_float`) |
| `pixel_within`, `pixel_ready` | `split_sum`'s and `dot2`'s `requires` (round 11) |
| `left_float`, `left_update` | `left` stays ≥ 0, finite, within bit 41 ρ (1 − a/8) + (N + tiny) of T (1 − a) |
| `product_nonneg`, `difference_nonneg` | rounding keeps the sign of a product / difference of nonnegatives |
| `channel_step` | a channel after a drawn splat: within Kl (1 − ρ(1 − a/8)) + H (1 − T(1 − a)) + Nl + 2τ |
| `end_close` | the end: the channel plus background · left is `Approx` the spec's L + b T |

Constants: colours below C = 2¹⁷, K = bit 41, r = bit 51, μ = bit 11, Kl = 1/4096,
H = 1/65536 + bit 30; per drawn splat `left`'s absolute error grows by tiny (it is ≥ 0, so no
cancellation term) and a channel's by 2τ, τ = 3 · 131073 · N + 5 · bit 53 · tiny/8.

### Round 9, 16:30–17:23: `blend-pixel` proved

**Goals now 3**, all in `project-project`: `returns-clause-form`, `-axis`, `-weights` (the last
two are the `Shadows` clauses added at 15:27, still open, believed true, not attempted: the time
went to `pixel`, as asked). `blend-pixel` is closed. On the way the count went **4 → 8 → 4 → 3**:
when the loop's invariant `⊤` was replaced by `PixelLoop` (16:45) its five goals appeared
(`init`, `preserved` = tile skip, `preserved-2` = α skip, `preserved-3` = draw, `returns`); four
were new only because the invariant stopped being trivial, the fifth (`returns`) was the old
`blend-pixel` goal. Each was then proved. Code unchanged (no `src` edit this stretch).

The invariant (`proofs/Lights.antt`, which imports no goal-citing module, used by
`Invariants.antt`): ghosts T (Θ), ρ, N, Nl and the spec's light L, with
`Shown (strict ε) … T L (indices it)` (`facts/specs/Blending.antt`), the iterator a suffix of
`splats`, `light` = [v0, v1, v2], `left` finite, ≥ 0 and within bit 41 ρ + N of T, 0 ≤ T ≤ ρ⁴,
ρ in [0, 1], N + (length it) tiny ≤ (length splats) tiny, Nl + (length it) 2⁻⁶⁸ ≤ (length splats)
2⁻⁶⁸, and each channel `Channel v Lc T ρ Nl`: finite, within (1/4096)(1 − ρ) + (1/65536 + bit 30)
(1 − T) + Nl of Lc, |Lc| ≤ 2¹⁷ (1 − T). A draw moves T → T(1 − α), ρ → ρ(1 − α/8), N → N +
tiny, Nl → Nl + 2⁻⁶⁸ (2τ ≤ 2⁻⁶⁸ because N ≤ 2³² tiny = 2⁻⁸⁸), L → L + c α T with the spec's
colour c taken exactly and α the float's (within 1/1050000 < ε of the spec's).

Answers in `proofs/Blend.antt`: `init`; `preserved` (tile skip: `Skips` from the four branch
tests, `Shadows.skips`); `preserved-2` (α found below fl(1/255) ⇒ the spec's below 1/255 + ε,
`shown_skip`); `preserved-3` (α found at least fl(1/255) ⇒ the spec's at least 1/255 − ε and the
float α at least 1/256, `draw_keeps`); `returns` (`shown_end`, `end_channel` × 3, the background
casts exact, `pixel_of` with `develop`'s ensures).

New lemmas in `proofs/Pixel.antt` (all proved; the ones marked * negative-tested by loosening or
tightening a constant and seeing the build fail):

| Lemma | What |
|---|---|
| `product_nonpos`*, `half_value`, `half_step`* | −0.5 · q is finite, ≤ 0 and within bit 53 of −q/2 |
| `upto` … `splat_count`* | at most 2³² splats, from `Order`'s distinct indices below the Gaussians' count |
| `skip_keeps` | a skipped splat keeps `PixelLoop` |
| `theta_one`, `theta_rho` | T ≤ ρ⁴, ρ in [0, 1] ⇒ T ≤ 1 and T ≤ ρ |
| `end_channel` | the end of a channel from the invariant (N ≤ bit 60, Nl ≤ bit 30) |
| `quad_nonneg`*, `distance_nonneg`* | the spec's q ≥ 0 (Lagrange: the conic's determinant ≥ 0.09) |
| `row_bound`, `centre_bound`, `centre_spec` | the spec's centre within 2³⁵ under Tame and depth > 0.2 − ε |
| `product_nonneg_of`, `sum_nonneg`, `axis_small`, `weights_facts`, `q_nonneg` | the float q ≥ 0 and ≤ 2⁹⁰ |
| `alpha_found`* | all of α's float steps: finite and within 1/1050000 of the spec's α |
| `splat_facts` | from `Tame`, `AllShadow`, `Order`: the spec's splat, `Shadows`, q ≥ 0, centre, opacity in [0, 1], colour ≤ 2¹⁷ |
| `two55_value`, `fl_255`, `alpha_skip`, `alpha_draw` | the test α < fl(1/255) against the strict rules |
| `sum`, `Under`, `under_sum`, `take_under`, `weigh_under`, `harmonic_bounds`, `harmonics_under` | the 16 harmonics at a unit direction bounded, sum ≤ 26.46 |
| `floor_bound`, `colour_spec` | the spec's colour ≤ 2¹⁷ (4096 · 26.46 + 1/2) |
| `draw_channel`* | a channel after a draw: `Channel` at T(1 − α), ρ(1 − α/8), Nl + 2⁻⁶⁸ |
| `draw_keeps` | a drawn splat keeps `PixelLoop` (`left_update`, `draw_channel` × 3, `shown_draw`, T' ≤ ρ'⁴ by `quartic_room`) |

Left for `project`: `returns-clause-form` (as in "What `Tame` would need for `form`"),
`returns-clause-axis` (`UnitAxis`), `returns-clause-weights` (`Weights`).

## What `Tame` would need for `form` (round 9, for the user to decide)

`qslack` is 2⁻²⁰ again (`Refines.antt`, round 9), the most `pixel` can take ("Round 9: `qslack`"
below). At 2⁻²⁰ **`project`'s `form` clause is false under today's `Tame`**: the round-8 round splat
whose centre is 2.29 · 10⁹ pixels off misses it by **1.30 times** ("Round 8, last part"). No miss of
`render` itself has been found for plain (round 9: best 0.275 of a miss). So `form` stays open,
honestly unprovable as stated; `Tame` is unchanged. What would make it true, with a factor of
safety, if the user chooses to narrow `Tame`:

- **Two shares.** `form`'s error over `qslack (1 + q)` has a centre share and a conic share.
  - Centre: f64 loses at most 5 · 2⁻⁵³ |x| per axis (round-8 recount), which is **1.47 · 10⁻⁹ |x|**
    of the bound at 2⁻²⁰ with x and y together, |x| the centre's distance in pixels. Today
    |x| ≤ fx · (√3 · 4096 + 4096) / 0.2 = 65536 · 55 950 = 3.67 · 10⁹, so the count is 5.4 (1.30
    found). The bound is |x| ≤ fx (|pos| √3 + |shift|) / near, near = 0.2.
  - Conic (a, b, c, the axis, along, across): not bounded by any proof yet. Found 0.81 of the
    bound (round 6, end-on needle at fx 65536, scale 4096, depth 0.2); the round-6 count gives
    up to 3. It comes from relative roundings of J's rows, so it scales roughly as
    scale · fx / near (an estimate, not proved).
- **Bounds that give about a factor 4 by the counts** (all other `Tame` bounds as today):
  - **fx, fy ≤ 2048**: |x| ≤ 1.15 · 10⁸, centre count 0.17; conic 3/32 = 0.09 by count, 0.03 found.
    Sum of counts 0.26.
  - or **near plane at 1 and fx, fy ≤ 8192**: |x| ≤ 9.2 · 10⁷, centre 0.14; conic 3 · (1/8) / 5 =
    0.08. Sum 0.21.
  - or, keeping fx ≤ 65536: |pos| (per coordinate) and |shift| ≤ 128 make the centre 0.17, but leave
    the conic at today's 0.81 found / 3 counted, so `form` would still not be safe; scale ≤ 128
    as well brings the conic to about 0.1 by count.
  - The centre share alone at a factor 4 needs |x| ≤ 1.7 · 10⁸, i.e. fx (|pos| √3 + |shift|) ≤
    3.4 · 10⁷ at near 0.2 (fx ≲ 3000 at today's 4096 bounds).
- Either way the proof of the conic share is still to be written (round 8, items 2 and 3), and the
  numbers above for it are estimates.

## `render`'s contract is false for a tame input: the end-on needle (round 2, 11:20)

**Status (round 8, 14:50): no longer a counterexample for plain.** Since m is found by a
compensated sum ("Exact m" below), the current binary gives **242** at (34, 31) and (34, 32),
which the spec allows (241–242); `cex.py check plain` passes it. So `render` is not known false
for plain, and `blend-pixel` is open, not known unprovable. The needle no longer breaks `form`,
but another input does: `form` is false at 2⁻²⁰ for a round splat whose centre is 2.29 · 10⁹
pixels off the picture, where `pixel` never reads it ("Round 8, last part"). This section is kept
as the record of why m is exact.

A needle 4096 long that points almost straight at the camera, just past the near plane, with
fx = 65536. Its image is a small spot whose width along x, `a₁ₓ = 4096 · fx · k · u`, is
`1.34 · 10⁹ · u`; u is about 5 · 10⁻¹⁰, so a rounding of m.x by half an ulp of 4096 (2⁻⁴¹,
which `row` makes when it adds a product near 4096 to a small one) moves `a₁ₓ` by 0.3 %, the
covariance by 0.5 %, q by 0.04 at q = 8.5, and α by 2 %. The spec takes m exactly, so a pixel
can be several levels off. Every f64 renderer that follows the reference does the same.

Input (all f32, bit-exact; the generator is `/home/user/splat-work/proof-scratch/needle/make.py
232`, which writes `needle.splt` and `needle.cams`):

- camera: 64 × 64, fx = fy = 65536, cx = cy = 32; right = (0, 0.99999994, 0.0004750490188598633),
  down = (0, 0, 1), ahead = (1, 0, 0), shift = (-4096, -0.5139274597167969, 0), background 0.
  Tame: |right|² = 1 - 1.2 · 10⁻⁷, right · down = 4.75 · 10⁻⁴ ≤ 1/1024.
- one Gaussian, degree 0: pos = (0.203125, 4096, 0.5139274597167969), scale = (4096, 0, 0),
  rot = (1, 0, 0, 0), opacity 1, sh₀ = (232, 232, 232) (colour 65.946).

Exactly, m = (1.105036 · 10⁻¹⁰, 0, 0.203125); `row` gives m.x 2⁻⁴¹ = 4.5 · 10⁻¹³ too large. At
pixel (34, 31) the spec's q is 8.48430 (a₁ₓ = -0.718935, centre x = 31.500035653), α = 0.014377,
light 0.94808, so `develop` allows bytes 241 and 242 only (the slack of ε = 10⁻⁶ in α, colour
and light changes nothing). f64 finds q = 8.44458, α = 0.014665, light 0.96710.

- The real binary (`demo plain needle.splt needle.cams 0`, built from this branch at 10:45)
  gives **247** at (34, 31) and (34, 32): 5 levels outside what the contract allows.
- `refsplat --double --ideal` also gives 247; `refsplat` in f32 gives 0.

So `blend-pixel` (and with it `render`) cannot be proved, and `Shadows.form` is false for this
input at any useful `qslack`: |form - q| = 0.0397 against `qslack (1 + q)` = 9.0 · 10⁻⁶. No
looser `qslack` helps `pixel`, since the light itself is off. Left as found: spec and `Tame`
unchanged. (A spec that took m within a relative 2⁻⁵⁰, or a `Tame` that bounded `fx · scale`
or kept the needle off the near plane, would exclude it; that is for whoever owns the spec.)

## Conditioning (round 3, 2026-12-20, 12:00–13:40)

A numerical study of how far plain's f64 arithmetic is from the spec on tame inputs, for the spec
owner's decision on the needle. **Everything below is evidence from searches, not proof**: a
search finds a lower bound on the worst case. The scripts are in
`/home/user/splat-work/proof-scratch/study/` (not in the repository).

### Tools

- `oracle.py`: the spec in exact arithmetic. m, u, v, k, the limits, J, Rᵀ, the quaternion's rows,
  a₁, a₂, a, b, c, the inverse and q are `Fraction`s (every input is an f32); exp and the length
  of the direction are mpmath at 80 digits; the harmonics' constants are the spec's decimals.
  It gives each splat's α and colour at a pixel for any scene, and for one-Gaussian scenes the
  bytes `picture (strict t)` allows at a pixel (every ε ∈ [0, t], the near-plane and 1/255
  slack, `develop`'s clamp). Checked: tile (48, 32) ∈ {26, 27}, eye (31, 31) ∈ {89, 90}, needle
  (34, 31) ∈ {241, 242} at 10⁻⁶ (and {26–28}, {89–91}, {224–255} at 10⁻³). It also holds a
  replica of plain's `project` and `pixel` as of `merged-4` in Python floats (`plain_project`,
  `plain_alpha`), with m either as written, exact and rounded once, or by the compensated sum below.
- `search.py`: random needles (random camera rotation, the needle's axis turned onto the line
  of sight, m.x tuned so that a₁ₓ is of order 1) and hill-climbing on the f32 bits of every input
  (pos, shift, R, quaternion, scale, cx, cy), objective max |α_plain − α_spec| over the pixels near
  the centre with α ≥ 1/255. `needle2.py`: end-on needles under tighter bounds (right =
  (r0, r1, r2), pos = (mz, P, pz), shift = (−P, −pz, 0), random over r0, r1, r2, pz, then over
  the pixel). `turned.py`: the needle turned about the world z axis by a random angle and
  rounded to f32, so that Rᵀ and the quaternion's rows round as in a generic pose (the axis-aligned
  needle has exact zeros there), with m.y pinned to 0, then a climb. `generic.py`: the needle in a
  generic pose (random camera rotation, the Gaussian at about −(P − 0.2) · ahead, so that the
  small shift.x and shift.y tune m.x and m.y finely; a₁ₓ and a₂ₓ both tuned to order 1), then a
  climb. `attrib.py`: a₁ with each step but one done exactly. `amplify.py`: gives a found scene colour 1156 (sh 4096) and a
  negative background so that its α error shows in the bytes; `scenes.py`: the bench scenes.
- How hard: `search.py` about 150 000 evaluations as written and 300 000 with m exact
  (2–3 seeds × 240–300 s each); `needle2.py` 18 bound sets × 20 s plus 40 s at Tame's;
  `turned.py` 3 × 240 s at Tame's with m exact, 45 s for each bound set, and 60 s each with the
  compensated sum and as written; `generic.py` 3 × 300 s with m exact (180 000 evaluations),
  150 s with the compensated sum and 2 × 150 s as written. The random phases alone never got above 10⁻⁸ as written: every
  large error came from needles (built, or climbed from the needle of the top section). The
  searches are of one family (a single thin Gaussian seen end-on near the near plane); none of
  them varies the harmonics past degree 0.

### What loses the digits

- **As written: m, and nothing else matters.** `row` adds products near P = 4096 and a shift
  near −P, so m.x (true value 10⁻¹⁰–10⁻⁴) is off by up to two roundings at P, 2 · 2⁻⁵³ P
  (found: 1.5–2.0 of 2⁻⁵³ P). The footprint's row a₁ₓ = S · fx · (r·n − u · a·n) / m.z
  carries it with the gain S · fx / m.z², about 1.6 · 10¹⁰ for Tame's bounds; α moves by up to
  about 0.67 δa₁ₓ (at a₁ₓ² ≈ 0.3, q ≈ 2). At the worst found (`attrib.py`): a₁ₓ off by 4.5 · 10⁻³
  from m, by 10⁻¹² from u, k and Rᵀ j together; the centre x is off by 2 · 10⁻⁷ px, the colour
  by 10⁻¹⁵.
- **With m exact: the Jacobian's row through Rᵀ and the quaternion.** In a generic pose,
  Rᵀ j₁ has entries near fx / m.z ≈ 3 · 10⁵ whose combination along the needle cancels to about
  10⁻¹⁰, so their roundings (an ulp of 3 · 10⁵ is 6 · 10⁻¹¹), times S, move a₁ₓ by
  2–4 · 10⁻⁷: at the worst found (`generic.py`), Rᵀ j gives 1.5 · 10⁻⁷ and the quaternion's
  rows 1.4 · 10⁻⁷ (3.8 · 10⁻⁷ together), and α moves by 2.5 · 10⁻⁷. The gain is S · fx / m.z (no longer over m.z², and no P). u, k and fx·k
  lose 10⁻¹⁵ in a₁ₓ; the trace, the determinant (Lagrange's form), the eigen form, q and exp
  add nothing visible (the α errors found are what a₁'s error explains); the colour is off by
  10⁻¹⁵ (degree 0 only; its direction comes from Rᵀ m with |m| > 0.2, so it is well
  conditioned). A rough count of the roundings in Rᵀ j and
  the rows (about 10 ulps of fx / m.z, times S) puts the true worst near 10⁻⁶, so the margin of
  10⁻⁶ over the 2.5 · 10⁻⁷ found is a factor of 4 by search and perhaps none by bound.

### The decision table

α error is |α_plain − α_spec| at a pixel with α ≥ 1/255, the worst found; "tolerance" is the
smallest power of ten that the evidence supports for plain (worst found, with room for what a
search misses: a factor of 2–3); fast is "fails" where a scene breaks its contract at 1/1000
in the bytes, "survives" where its m error (which is plain's as written: fast computes m the
same way, and gave 128 where plain gave 127 on every needle tried) plus its f32 budget
(1.2 · 10⁻⁴, `fast/NOTES.md`) stays below 10⁻³ with room. **fast also fails `eye` under every
row** (its direction is μ − eye, `bench/tools/cex.py`): no bound on magnitudes changes that.

| Remedy (bounds: S scale, FX fx and fy, P pos and shift) | as written | tolerance | m exact | tolerance | fast at 1/1000 |
|---|---|---|---|---|---|
| today's `Tame` (S 4096, FX 65536, P 4096) | **3.0 · 10⁻³** | 10⁻² | 2.5 · 10⁻⁷ | 10⁻⁶ (thin) | **fails** (`loud`) |
| S 4096, FX 16384, P 4096 | 6.4 · 10⁻⁴ | 10⁻³ | 4.0 · 10⁻⁸ | 10⁻⁶ | borderline (passes the bytes) |
| S 4096, FX 4096, P 4096 | 1.5 · 10⁻⁴ | 10⁻³ | 8.8 · 10⁻⁹ | 10⁻⁷ | survives |
| S 256, FX 65536, P 4096 | 1.7 · 10⁻⁴ | 10⁻³ | 8.0 · 10⁻⁹ | 10⁻⁷ | survives (passes the bytes) |
| S 256, FX 16384, P 4096 | 4.6 · 10⁻⁵ | 10⁻⁴ | 2.3 · 10⁻⁹ | 10⁻⁸ | survives |
| S 256, FX 4096, P 4096 | 1.0 · 10⁻⁵ | 10⁻⁴ | 6.1 · 10⁻¹⁰ | 10⁻⁸ | survives |
| S 64, FX 65536, P 4096 | 4.7 · 10⁻⁵ | 10⁻⁴ | 2.6 · 10⁻⁹ | 10⁻⁸ | survives |
| S 64, FX 16384, P 4096 | 1.0 · 10⁻⁵ | 10⁻⁴ | 6.2 · 10⁻¹⁰ | 10⁻⁸ | survives |
| S 64, FX 4096, P 4096 | 2.5 · 10⁻⁶ | 10⁻⁵ | 1.6 · 10⁻¹⁰ | 10⁻⁹ | survives |
| S 4096, FX 65536, P 1024 | 7.5 · 10⁻⁴ | 10⁻³ | 1.4 · 10⁻⁷ | 10⁻⁶ (thin) | borderline (passes the bytes) |
| S 4096, FX 16384, P 1024 | 1.9 · 10⁻⁴ | 10⁻³ | as P 4096 | 10⁻⁶ | survives |
| S 4096, FX 4096, P 1024 | 6.1 · 10⁻⁵ | 10⁻⁴ | as P 4096 | 10⁻⁷ | survives |
| S 256, FX 65536, P 1024 | 4.0 · 10⁻⁵ | 10⁻⁴ | 9.2 · 10⁻⁹ | 10⁻⁷ | survives |
| S 256, FX 16384, P 1024 | 1.5 · 10⁻⁵ | 10⁻⁴ | as P 4096 | 10⁻⁸ | survives |
| S 256, FX 4096, P 1024 | 3.9 · 10⁻⁶ | 10⁻⁵ | as P 4096 | 10⁻⁸ | survives |
| S 64, FX 65536, P 1024 | 1.2 · 10⁻⁵ | 10⁻⁴ | as P 4096 | 10⁻⁸ | survives |
| S 64, FX 16384, P 1024 | 3.9 · 10⁻⁶ | 10⁻⁵ | as P 4096 | 10⁻⁸ | survives |
| S 64, FX 4096, P 1024 | 8.6 · 10⁻⁷ | 10⁻⁵ (10⁻⁶ thin) | as P 4096 | 10⁻⁹ | survives |
| what the six bench scenes need (below) | ~10⁻¹³ (estimate) | 10⁻⁶ easily | ~10⁻¹⁵ | 10⁻⁶ easily | no miss expected from m |

One sentence per row, in order: as written, today's `Tame` is wrong by up to 3 · 10⁻³ in α
(plain needs about 10⁻², fast fails), and with m exact the worst found is 4 times below 10⁻⁶. Each
of S and fx divides the as-written error by the factor it is cut by, P by about 4 for 4 (as
2⁻⁵³ P), so no single cut reaches 10⁻⁶ as written: all three tightest together reach 8.6 · 10⁻⁷,
just under it. With m exact the error goes as S · fx (not P, not 1/m.z²), so any cut of S or fx
by 4 or more gives 10⁻⁶ room by a factor of 20 or more. fast survives every row but today's
`Tame` (where `loud` breaks it) and two borderline rows, S 4096 with fx 16384, and S 4096 with
fx 65536 and P 1024 (it passed the byte tests built from them, but the α error found there is
within a factor of about 1.5 of 10⁻³); exact m in plain does nothing for fast, which computes its own m.

The `P 1024` rows with m exact were searched only twice (45 s each, the two rows with numbers);
"as P 4096" means not searched: with m exact the error does not depend on P in the analysis,
and those two runs agree with it. The m-exact numbers of the tighter rows are from `turned.py`
(45 s each); at Tame's bounds `generic.py` found 1.8 times what `turned.py` did, so expect up to
that factor in those rows too (no row's tolerance changes by it).

### The bench scenes

From `scenes.py` (`/home/user/splat-work/scenes/*.splt` with their `.cams`, splats with
m.z > 0.2 whose centre is in the picture):

| scene | max scale | max \|pos\| | fx | max \|shift\| | max scale·fx/depth | max S·fx·(\|pos\|+\|shift\|)/depth² | min depth |
|---|---|---|---|---|---|---|---|
| bicycle | 0.068 | 1.19 | 1158 | 1.71 | 82 | 260 | 0.59 |
| hornedlizard | 3.08 | 201.3 | 1158 | 4.67 | 264 | 3.9 · 10³ | 0.56 |
| knock-community-hall | 6.06 | 14.3 | 1158 | 12.3 | 1009 | 3.3 · 10³ | 2.1 |
| saint-germain-villas | 5.57 | 47.8 | 1158 | 36.5 | 319 | 1.4 · 10³ | 8.9 |
| synth_big | 2.12 | 20.0 | 1158 | 11.2 | 112 | 274 | 0.43 |
| synth_small | 4.10 | 19.9 | 386 | 11.0 | 133 | 227 | 0.68 |

The as-written gain (last but one column) is at most 3.9 · 10³ against 5.4 · 10¹³ for today's
`Tame`, so the α error from m on these scenes is about 10⁻¹³; scale·fx/depth is at most 1009
against 1.3 · 10⁹. All six fit S ≤ 64 (with 10× room), fx ≤ 4096 and |pos|, |shift| ≤ 1024
(|pos| ≤ 256 for all but hornedlizard's 201).

### Exact m in `plain/src/project.rt` (commit "plain: m by a compensated sum")

`seen` now calls `exact_row(r, p, t)`: the three products (exact, f32 × f32) and the shift added
with TwoSum, the errors summed and added back (Sum2 of Ogita, Rump and Oishi): within half an ulp
of m and (3 · 2⁻⁵³)² · 16384 ≈ 10⁻²⁷ absolutely (the proof, below, shows half an ulp plus 2⁻⁷⁸), which the replica confirms (the worst found with
it, 2.52 · 10⁻⁷, is the same, to 4 digits, with m rounded once). Results:

- needle (34, 31) and (34, 32): **242** (was 247); `loud`: 0 (allowed 0; was 127); tile 27, eye
  90. `bench/tools/cex.py check … plain`: all pass.
- synth_small cameras 0–4 against `refsplat --double --ideal`: max 1 level, 3, 2, 2, 3, 1 pixels
  differ, byte-identical to plain as written.
- The bytes of the needles found by `needle2.py` under the tighter bounds (amplified) are within
  what the spec allows at 10⁻⁶ with exact m and outside it as written (e.g. S 256: allowed
  48–50, as written 127, exact 49).
- **Proofs** (round 6, repaired): `two_sum` and `exact_row` have contracts, and `seen` is proved
  again, with a new clause; `.dev` shows only the four open goals.
  - `facts/specs/Sums.antt` (proved with `facts`), all stated over the operators' own contracts
    (`IsSum`, `IsDifference`, `IsProduct`, `IsRounded`), so that fast's code can cite them as
    written (its `two_sum`, and `two_sum4` lane by lane, are the same six steps):
    - `two_sum_steps`, `two_sum_real`: TwoSum, for finite f64 terms up to 2¹⁰⁰⁰: s and e are
      finite and s + e = a + b exactly (on `RattleFloats.Proofs.ErrorFree.two_sum_exact`).
    - `f32_product_fl`, `f32_product_real`: two f32s widened and multiplied in f64 give their
      product exactly (each is fewer than 2²⁴ f32 steps, an f32 step is an f64 step 925 places
      up, so the product is fewer than 2⁴⁸ f64 steps: `Multiple-mul`, `fl_of_Multiple`).
    - `sum_relative`: one addition rounds by a relative 2⁻⁵³ plus 2⁻¹²³ (`Relative.relative`).
    - helpers: `own64`, `settle` (a step's contract is the IEEE operation), `widened_same`,
      `val_bound` (a real bound is a rational one).
  - `two_sum` (terms up to 2²⁰) ensures `Split`: s + e = a + b exactly, |e| ≤ 2⁻³⁰.
  - `exact_row` ensures `IsShifted`: with x = r·p + t, |x| ≤ 28672 and the result within
    |x|·2⁻⁵³ + 2⁻⁷⁸ of x: half an ulp, the products being exact and s₃ + e₁ + e₂ + e₃ = x exactly.
  - **`seen` now promises** `faithful` (`Centred`): each coordinate of m within a relative 2⁻⁵³
    of itself plus 2⁻⁷⁸; at the needle's m.x ≈ 1.1·10⁻¹⁰ that is 1.2·10⁻²⁶ + 3·10⁻²⁴, against
    the 4.5·10⁻¹³ that a plain f64 sum lost. `coords` (2⁻³⁵) and `Ahead` (2⁻³⁰) are kept, as
    `project`'s proof reads them, and now follow from `faithful` and |m| ≤ 28672.
  - A test: with the last error dropped from `exact_row` (`0.0 * e3`), its proof no longer checks.

### What still exceeds 10⁻⁶ after exact m

Nothing found: the worst is 2.5 · 10⁻⁷ (`generic.py twosum 150 7`; bits below). The next step that loses
digits is the Jacobian's row through Rᵀ and the quaternion's rows (above); an end-on needle at
S = 4096, fx = 65536 and m.z near 0.2 in a pose where more of Rᵀ j's roundings line up could
come near 10⁻⁶. Computing a₁ from J R Rot(q) in a form that doesn't cancel (the needle's axis
against the line of sight, Rᵀ m, which is known exactly once m is) would remove it.

### The worst scenes (f32 bit patterns)

64 × 64 pictures, degree 0, opacity 1, scale (S, 0, 0), background 0 unless said.

- As written, α error 3.0 · 10⁻³ at (31, 32) (`needle2.py 4096 4096 65536 40 1`): right =
  (37793445, 3f7fffff, 3a5b632d), down = (0, 0, 3f800000), ahead = (3f800000, 0, 0), shift =
  (c5800000, be955c7e, 0), fx = fy = 47800000, cx = 41fd9b18, cy = 4201f0b2; pos = (3e4e5604,
  45800000, 3e955c7e), scale.x = 45800000, rot = (3f800000, 0, 0, 0). Spec α 0.360667, plain
  0.363643.
- The same family in bytes: `loud` in `bench/tools/cex.py` (α error 1.9 · 10⁻³; plain 127 and
  fast 128 where only 0 is allowed).
- m exact (the compensated sum), α error 2.5 · 10⁻⁷ at (30, 32) (`generic.py twosum 150 7`):
  right = (3f54b6a0, 3f0e705c, 3ad67477), down = (bd2672ce, 3d824a16, bf7f4500), ahead =
  (bf0e0f23, 3f5416e4, 3d9a90ac), shift = (3702daae, b7a402a4, 453c6075), fx = fy = 47800000,
  cx = 41fc218e, cy = 41fd0d4f; pos = (44d10da4, c51c0e01, c3637500), scale.x = 45800000, rot =
  (3ef18834, 0, bda3d2dd, 3f60cb32). Spec α 0.3673764, plain 0.3673761.
- In a generic pose as written, the worst found was 5.1 · 10⁻⁴ (`generic.py f64`): the
  axis-aligned needle, where one sum of products near P rounds and nothing else does, is worse.

### Not checked

- fast's own arithmetic was not modelled; its α error is read from its bytes on the found scenes
  (amplified), and assumed to be plain's m error plus its f32 budget elsewhere.
- No search over several Gaussians, degree > 0 harmonics, opacity < 1, wide footprints, or the
  thresholds (α at 1/255, depth at 0.2, T at 1/10000), where an α error of any size can move a
  byte by the size of a splat; the table is about α away from thresholds.
- The near plane was kept as it is; keeping needles off it (m.z ≥ 1, say) divides the as-written
  error by m.z² (25 at m.z = 1) and the exact-m error by m.z.

## How to run it

`plain` is built with `proved = False`, and Bazel declares `plain.dev` only for proved crates.
To see the open goals, flip it **locally** and never commit the flip:

```sh
cd rattle
sed -i 's/^    proved = False,$/    proved = True,  # SCRATCH: revert before commit/' examples/splats/plain/BUILD.bazel
taskset -c 2,3 bazel run --jobs=2 //examples/splats/plain:plain.dev -- --only tame-   # one prefix
# ... and before each commit:
sed -i 's/^    proved = True,  # SCRATCH: revert before commit$/    proved = False,/' examples/splats/plain/BUILD.bazel
```

A full `.dev` of the crate takes about 3 minutes from cold (the first run also checks the logic
and the standard libraries, which were already cached here), 15–25 s after an edit to the
sources, and 1–4 s with `--only` after an edit to `proofs/` alone.

## Goals

At the start of this phase (commit 836701c7c), with `auto`, there were 43 open goals in 13
functions, as the previous notes said. Contracts and loop invariants added since bring goals of
their own (`requires` of new inner contracts, `init`/`preserved` of invariants); all of those
are closed and are not counted below.

| Function | Open at start | Now | Class | Notes |
| --- | --- | --- | --- | --- |
| `tame-within` | 1 | 0 | a | needed `requires IsFinite bound` (see below) |
| `tame-dim` | 1 | 0 | a | |
| `tame-is_one` | 4 | 0 | c, easy | rounding checker of the ray tracer |
| `tame-dot` | 11 | 0 | c, easy | given `requires Small 2 u × Small 2 v` and an `ensures` |
| `tame-is_near` | 1 | 0 | c, easy | given a `requires` and an `ensures` |
| `tame-tame_gaussian` | 2 | 0 | a | + loop invariant `Pending` |
| `tame-tame_camera` | 1 (+12 new `requires`) | 0 | a, c | `width ≤ 8 fx` is exact (`eight_times`) |
| `tame-check` | 1 | 0 | a | + loop invariant `Pending` |
| `arrange` | 16 | 0 | a, b | two loop invariants, the sort, `Order` from the bit order of f64s |
| `blend-develop` | 1 | 0 | c | `as_byte`/`by_margin` of the ray tracer |
| `render` | 1 | 0 | a, **d** | proved from `arrange`'s and `pixel`'s contracts; see the caveat |
| `blend-pixel` | 1 | 0 | b, c | proved (round 9, 17:23), re-proved at round 11 (18:10) with q by TwoSum and `dot2` against `Weights`' true 2⁻⁶⁷; before that open; was thought unprovable (end-on needle), but with exact m the needle is drawn as the spec allows (top of this file); false from `Shadows` until round 9 added `axis` and `weights` (top), and from its `requires` until `Tame` was added (15:48); lemmas in `proofs/Pixel.antt` |
| `project-project` | 1 | 1 → 4 → 3 → 2 → 1 | b, c | `culled` proved (contracts on `row`, `seen`); `kept` split into 9 clauses (stage 5): `index`, `front`, `exists`, `depth`, `opacity` proved; `centre` restated and proved (stage 6); `colour`, `skips` proved (round 8); `form` open, false at 2⁻²⁰ (a far-off round splat, round 8) and restated at 2⁻¹⁷, back at 2⁻²⁰ (round 9); round 2 added proved contracts on `unseen`, `unturn`, `axis`; **round 9: 1 → 3**, two new clauses `axis` (UnitAxis) and `weights` (Weights) for `pixel`, open; `weights` restated at 15:48 (along ≤ 2 across for 0 < across), same goal; **round 11: `axis` proved (3 → 2)**, `weights` restated (2⁻⁶⁷ ≤ along) and **proved (2 → 1)**, 19:09; round 12: `form` reduced to its conic share η (`form_of_magnitudes_given_conic`), whose rows' part is blocked by `Axis`' 2⁻²⁸; round 13: `Axis` states its real size (2⁻⁴⁰), `form_of_magnitudes` proved (magnitudes only, answers no goal; top of this file); still 1 |

**Now (round 2, 13:00): 4 open goals**, `blend-pixel` and `project-project`'s `colour`, `form`,
`skips`. Of these, `blend-pixel` cannot be proved (`render` is false) and `form` is false; `colour`
and `skips` are believed true; round 2 gave `unseen`, `unturn` and a new `axis` (a row of J R M)
proved contracts, so the rounding of the footprint's rows is done (see "Round 2" below).
A full `.dev` (scratch flip) reports exactly these, in 8 s.

**Stage 6** (2026-12-20; commits 0ecd70bc7 … on `proof-plain`), 5 open at the start, 1 closed:
- `centre` **closed**. `Centre` is restated as *within 2 pixels* (absolute), which is true for
  every tame input and is what the ray tracer's absolute rounding checker can show: `seen` now
  also ensures `Coordinates` (each of m.x, m.y, m.z within 2⁻³⁵ of the spec's, and at most
  28674), `IsRow` is tightened from 2⁻³² to 2⁻³⁶ (both proved, the checker's casts no longer
  counted: `same64`, `exact`, `wide_exact`, `sum64`, `product64` in `Project.antt`), and then
  `m.x / m.z` is within 2.5·10⁻⁵ (Near-div, with `|u| ≤ 143400` from `bound_ratio`,
  m.z ≥ 0.19999), `fx · u` within 1.64, the rest adds little. The true error is far smaller (§3:
  about `2⁻³⁵ |x| + 2⁻³⁶ fx / m.z`), but nothing downstream needs more: `arrange` only packs it
  into `Shadows.x`/`.y`, and `pixel` reads the centre only through `form` and `skips`.
- `skips` was **false as stated**, now restated (still open): the tiles are clamped to the
  picture, so a splat whose box reaches past the last column has `x1 = columns`, and every pixel
  `px ≥ 16 · columns` satisfies `Skips`, though it may be at the splat's centre (e.g. a 64-wide
  picture, a splat at x = 70 with radius 3: `x0 = x1 = 4`, pixel (70, y) is `Skips` and has
  α = 0.99). `Shadows` now takes the camera, and `skips` asks for `px < width`, `py < height`,
  which is all `pixel` needs (its pixel is `at % width`, `at / width`, with `at < width·height`).
  `arrange` and `render` are still proved.
- `tile` has a contract, proved (`Tiles.antt`).
- The box is `radius = 4.125 √(a + c) + 9` (was `4 √(a + c) + 1`; 30 since round 2, 11:47), so that `skips` may lose 2
  pixels to the centre and some to the trace (next section). Extra tiles hold only pixels where
  α < 1/256, which `pixel` skips anyway: pictures of synth_small cameras 0–4 are byte-identical
  to stage 5 (max 1 level against `refsplat --double --ideal`; 3, 2, 2, 3, 1 pixels differ);
  tile (48,32) = 27, eye (31,31) = 90. Render 9.7–13.3 s per camera on CPU 2 (stage 5:
  9.6–11.2 s; the other agent was timing on CPUs 0–1, so part of that is noise).
- `facts` (proved): `exp_six` (e⁶ ≥ 300, from `exp_lower` at 0.1 and doubling), `faint_twelve`
  (q ≥ 12 gives α ≤ 1/300), `box_q` (the geometric half of `outside_box`, for any bound),
  `outside_box_twelve` (a box with r² ≥ 12 · trace is enough), `length_floor`/`length_ceiling`
  (a vector found to within E per coordinate: `t|w|² ≥ t(1−t)|v|² − 3(1−t)E²` and
  `t|w|² ≤ t(1+t)|v|² + 3(1+t)E²`, for the trace of a footprint found with absolute errors).
- `facts/specs/Relative.antt` (proved): `relative` (one rounding is within `2⁻ᵖ (|x| + tiny/8)`
  of the exact value, from `rounding_error` with size `|x|`), `relative_product` (relative
  errors `e`, `g` give `e + g + e g` for a product), `relative_sum` (a sum of like signs keeps
  the larger relative error), `relative_sqrt` (a root keeps a relative error),
  `relative_inverse` (an inverse at most doubles one up to 1/2): the first pieces of the
  relative checker that `colour`, `form` and `skips` need (`k = 1/m.z`, the normalisation
  `1/√(t·t)`, the trace). Still missing: a record that carries them like `Estimate` does, and
  rules for the cancelling sums (absolute error against a scale, as `length_floor` takes).
- `form` searched for a counterexample: none (worst 0.32 of the bound; see below).

**After stage 5.** `project`'s single `kept` clause is now nine (one per field of `Shadows`,
plus `exists` and `front`), so the open goals are counted again: `.dev` (with the scratch flip)
reports 5 open goals, `blend-pixel` and `project-project`'s `centre`, `colour`, `form`,
`skips`. Closed in stage 5: `index` (by the generated tactic), `front` (`Kept`, from the near
plane test and `seen`'s 2⁻³⁰), `exists` (`facts`' `projects`, from Tame and depth ≥ 1/8),
`depth` (`seen`'s 2⁻³⁰ ≤ δ, and `s.depth ≡ m.z` read off the spec's `do` block), `opacity`
(the f32 widened exactly). `arrange` uses all nine and is still proved.

**Against the strict contracts (stage 4).** `render ∈ picture (strict (1 ÷ 1_000_000))`,
`arrange`'s `Order (strict ε) ε`, and `pixel`'s `requires`/`ensures` on `strict ε`. The table
above is unchanged: the same 41 goals close and the same 2 are open. What had to be repaired:
only `order_gap` in `Splats.antt` (two depths in float order are in the strict order, since
their error 2δ ≈ 2·10⁻⁹ is far below `(0.2 − ε)·2⁻²² ≈ 4.8·10⁻⁸`; `before_of` now passes the
later splat's `Kept`), and the names `Before`/`Order`/`pixel` now take the rules. `render`,
`develop`, `arrange`'s loop invariants and the rest carried over as they were. `pixel`'s goal
is no longer known false: `Shadows.skips` now says that outside its tiles a splat's
`alpha ceiling s q < 1/255 + ε` (which the strict rules let a pixel skip), and the box is built
to make that true (below). `project`'s `kept` is still false through the absolute δ of
`Shadows` (§3); stage 5 is to restate it.

**Caveat.** Closed goals are proved modularly: `render` uses the contracts of `arrange` and
`blend::pixel`, and `arrange` uses `project`'s `culled` (proved) and `kept` clauses. `pixel`'s and
`project`'s `kept` contracts are false (sections 1 and 3), so `render`'s *contract* remains
false (sections 1 and 2) even though its goal is closed; the crate's `proved = False` stays.
What the proofs do establish: `check` is correct outright, and `render` and `arrange` are
correct relative to their callees, so once `pixel` and `project` are given true contracts that
still imply what `arrange` and `render` use (`Shadow`, `Kept` with a `Close` depth, `Culled`,
and `pixel ∈ spec.pixel …`), only those two functions need new proofs.

Classes: (a) closes with existing or small lemmas; (b) needs real-number mathematics; (c) needs
float error analysis; (d) false as stated.

## The spec owner's decisions, and how they were realised

1. **Tile range** (stage 1): `plain`'s end tile is one past the tile of `x + radius`. README
   corrected: the reference is not in the set.
2. **Direction** (stage 2): the spec's view direction is `Rᵀm/|Rᵀm|` with `m = R·pos + t`
   (`Splat.antt`, `let w = unseen m`); `eye` is removed; `plain` computes `unseen(camera, m)`.
3. **Rules** (stage 3): `Picture.antt` has `record Rules` (`tolerance`, `cap`, `far`, `before`,
   `halt`, `cut`) and one parameterised `Before`, `Order`, `blend`, `pixel`, `picture`.
   `strict t`: no `far` (⊥), `before = first ≤ second · (1 + tie)` with `tie = 2⁻²²`,
   `halt = T < 1/10000 + ε` (stop *before* a splat; the background gets `T`), no `cut` (⊥),
   cap exactly 0.99 (as `In 0.99 0.99`, since `cap : ℝ → Type 0` and `≡` on ℝ is in `Type 1`).
   `standard t`: `far = 9 − ε ≤ q`, `before = first ≤ second + ε`, no `halt`,
   `cut = left < 1/10000 + ε`, cap in [0.99, 0.999]: exactly the old spec. The cap: the
   README's only reason for the range was gsplat's 0.999; neither renderer here uses it, so
   strict takes 0.99.
   `fast`'s contract line now reads `picture (standard (1 ÷ 1000))` (and its `ghost` import
   names `standard`), the same set as before; nothing else in `fast/` changed.
   **The inclusion is conditional.** `strict t ⊆ standard t` is false in general: strict's
   relative order slack `depth · 2⁻²²` exceeds an absolute `ε = t` wherever `depth > t · 2²²`
   (4.2 at `t = 10⁻⁶`, 4194 at `t = 10⁻³`), so two splats at depths 100 and 100 + 10⁻⁵, drawn
   far-first, are strict at 10⁻⁶ and not standard at 10⁻⁶. `StrictWithinStandard` (in
   `Picture.antt`) states the inclusion that holds: strict at `t` ⊆ standard at `t'` when
   `t ≤ t'`, `0 < t' ≤ 1/100`, every Gaussian's `depth · tie ≤ t'`, and every Gaussian with a positive
   depth has a projection (true whenever fx, fy ≠ 0; needed because strict may halt before a splat while
   standard must still walk the rest of the order), and `0 < t'` (standard must decide, for
   each splat after strict's halt, between skipping (`α < 1/255 + t'`) and drawing
   (`α > 1/255`), which over the reals needs a gap: `<_cotrans`). For tame scenes,
   `t' = 1/128`. **Proved**, with no holes or axioms, in the new crate `facts`
   (`facts/specs/Inclusion.antt`, `strict_within_standard`, about 170 lines; it is checked
   whenever `plain` is built, since `plain` now depends on it). `tame_depth` proves that tame
   depths are below 28672 (`|r·p| ≤ 3·2·4096`, `|t_z| ≤ 4096`), and
   `tame_strict_within_standard` the instance: for a tame scene, strict at `t ≤ 1/128` is
   standard at `1/128`, with no hypothesis but `Tame` (the projections come from `Exists`,
   stage 5). Argument: take the standard ε to be `t'`. Every ε-condition of strict (α tests, `near`,
   near plane, `develop`) is monotone in ε. Order: `dg ≤ dh(1 + tie) = dh + dh·tie ≤ dh + t'`.
   Blend, by induction on the order, with `0 ≤ T`: skip and draw steps map to the same steps
   (the share `a ≤ α + ε ≤ 0.99 + 0.01 = 1` keeps `left ≥ 0`). Strict's halt at `i ∷ rest`
   with `T < 1/10000 + ε` becomes: walk `rest` in standard, skipping each splat with
   `α < 1/255 + t'` (same `T`), and at the first other one draw it with `a = α`, `c = colour`,
   whose `left = T(1 − α) ≤ T < 1/10000 + t'`, and `cut`: the background gets `T`. If none is
   drawn, the end of the list also gives `bg · T`. The cap: 0.99 is in [0.99, 0.999].
   Also checked: `fast` sorts on the `f32` of the depth, so two splats out of f64 order have
   depths less than one f32 ulp apart, at most `depth · 2⁻²³` (inside strict's `2⁻²²`) and,
   as tame depths are below about 11200, at most `2⁻¹⁰ < 10⁻³` (inside `fast`'s present
   `standard (1 ÷ 1000)`). So the f32 keys break neither contract.

4. **`plain` on strict** (stage 4): `plain`'s box of tiles has radius `√(11.1 · long) + 1`,
   with `long = λ_max` of the 2D covariance, in place of the reference's `⌈3 √λ_max⌉`.
   Outside it `|d| > radius`, so `q ≥ |d|²/λ_max > 11.1 > 2 ln 255 = 11.0825`, and
   `α ≤ o·e^{−q/2} < 1/255` since `o ≤ 1`: a conservative box that ignores the opacity, chosen
   as the simplest to prove. `pixel` never stops early (the `next < 10⁻⁴` break is gone).
   Contracts: `render` ensures `picture (strict (1 ÷ 1_000_000))`; `arrange`, `pixel` use
   `strict ε`; `Shadows.skips` is restated as above. `check` is unchanged.
   Against the oracle without box or stop (`refsplat … 1 --double --ideal`), `demo plain` on
   synth_small cameras 0–4: max difference 1 level; 3, 2, 2, 3 and 1 pixels differ (of 230400).
   Render time 8.4–10.5 s per camera (pinned to one CPU). The two counterexamples give 27 at
   (48, 32) of `tile` and 90 at (31, 31) of `eye`.

5. **Stage 5, so far.**
   - Shared lemmas, in the new crate `facts` (`facts/specs/Footprint.antt`, no goal cited, all
     proved, checked when `plain` builds; `fast` can depend on it too): `cross`, `lagrange`
     (`(u·u + 0.3)(v·v + 0.3) − (u·v)² = |u×v|² + 0.3(|u|² + |v|²) + 0.09`),
     `determinant_floor` (it is ≥ 0.09), `conic_trace` / `conic_bound` (for a conic
     `[a, b; b, c]`, `(a + c)·q − (ac − b²)|d|²` is a sum of two squares), `far_q` (a pixel
     with `16 (a' + c') ≤ (a'c' − b'²)|d|²` in the spec's conic, i.e. `|d|² ≥ 16 · trace Σ`,
     has `q ≥ 16`), `faint` (`q ≥ 16` and `0 ≤ o ≤ 1` give `α ≤ e⁻⁸ ≤ 1/256`, from the
     library's `exp-neg-≤`), `far_faint`, the two together, and `outside_box` (a pixel at
     least `r` from the spec's centre along either axis, with `r² ≥ 16 · trace Σ` in conic
     terms, has `α ≤ 1/256`): what `Shadows.skips` needs, once `project` bounds its centre and
     trace errors (`r` = the box's half-width less the centre's error).
   - `plain`'s box changed to match them: radius `4 √(a + c) + 1` (trace of the covariance,
     instead of `√(11.1 λ_max) + 1`, whose `2 ln 255` bound would need `exp(5.55) ≥ 255`, a
     tight series bound). Pictures of synth_small cameras 0–4 are byte-identical to stage 4's;
     render time 9.6–11.2 s (was 8.4–10.5 s).
   - `Refines.antt` restated (decision 5, after §3): `Shadows.x`/`.y` are `Centre`, within
     `δ (1 + |x|)` (relative); colours are `Hue`, within `2⁻¹⁶`; `form` within
     `qslack (1 + q)` with `qslack = 2⁻²⁰` (α then moves by at most `1.22 · 2⁻²¹ < ε`); `depth`
     and `opacity` stay `Close` (absolute δ, which f64 meets: the depth is proved within 2⁻³⁰).
     `Approx` (develop's input) is now within `1/1024` instead of `ε/2`: the float error of a
     whole pixel, colours included, is spent on develop's rounding slack (`|byte − 255 v| ≤
     1/2 + 2⁻⁴⁰`, and `255/1024` more is still below 1), not on the spec's ε. `develop`'s
     proof was redone for it (it now picks `v = exact`, and uses the library's
     `clamp_lipschitz`); proved. `skips` stays `alpha … < 1/255 + ε`, which `far_faint`
     gives with room (1/256).
   - `facts/specs/Blending.antt` (proved, generic over the rules): `Shown T L rest`, the
     invariant of a front-to-back loop (any light the spec allows for `rest` from `T`, added
     to `L`, is one it allows for the whole order), with `shown_start`, `shown_skip`,
     `shown_draw`, `shown_halt`, `shown_end`, and `pixel_of` (a light and three developed
     bytes make a pixel of the spec). `same_vec` builds a path of `Vec`s from its coordinates.
   - `facts/specs/Exists.antt` (proved): `projects` — every tame Gaussian with a positive depth
     before a tame camera has a projection (`(s : Splat) × project camera degree g s`), which is
     the spec half of `project`'s `kept` clause. On the way: `divide` (a ratio by a positive
     number), `unit_along` (a unit vector along any `w` with `w · w > 0`, through `sqrt` and
     `inv`), `gram_floor` / `turned_positive` (for rows orthonormal to within 1/1024,
     `|Rᵀ m|² ≥ (1021/1024) m.z² > 0`, by Gershgorin with `2|xy| ≤ x² + y²`), and
     `det_positive` (from `determinant_floor`). This is what makes the new direction (decision 2)
     well defined for every tame input, as the spec owner intended.
   - `project`'s `kept` split into `index`, `front`, `exists`, `depth`, `opacity`, `centre`,
     `colour`, `form`, `skips` (`arrange` builds `Shadows` from them); the first five are
     proved (`Project.antt`). `centre` is false as restated (§3, counterexample).
   - Still open after stage 5: `blend::pixel` and `project`'s `centre` (false), `colour`, `form`,
     `skips`. Stage 6: `centre` restated and proved; see Goals.

## Round 2 (11:08–13:30): what was done, and what `skips` and `colour` need now

- **`render` is false** (end-on needle, top of this file); so is `Shadows.form`, by 4400 times
  its bound at a pixel of the picture. `form` is left as it was: no `qslack` that is small
  enough to help `pixel` is true, and `pixel` cannot be proved anyway. The earlier hand estimate
  (centre error, 1.6 times the bound) missed this: the error that matters is in the footprint's
  width, `4096 · fx · k · Δu`, not in its centre.
- **The relative checker** is in `facts/specs/Relative.antt`: `Rel e a x` (a finite and within
  `e |x|` of x), `Rel-round` (one rounding of a value within `E |x|` adds `2⁻ᵖ (9/8 + E) |x|`,
  for `tiny ≤ |x| ≤ huge`, `E ≤ 1`), `Rel-exact`, `Rel-cast`, `Rel-mul`, `Rel-add` (like signs),
  `Rel-sqrt`, `Rel-div` (against `x r` with `r y = 1`), and the record `Relative a x` {error,
  Needs, near} with builders `exactly`, `relatively`, `times_relative`, `plus_relative`,
  `over_relative`, `cast_relative`, `root_relative` and `check_relative`, as `Estimate` has.
  `squared_product` is a worked example: `((a b)(a b))` in f64 within 2⁻⁵⁰, where every need is
  met by `linear tt` or a range. `fast` can use it as it stands.
- **`facts/specs/Box.antt`**, the parts of `skips` that are not about floats: `clamp_cases`,
  `clamp_moves` (the clamp moves no more than u), `clamp_still` (and not at all where u is past
  an end by more than it moves: the case split of the end-on needle), `ratio_moves`
  (`|u' - u| ≤ d (1 + |u|) / z'` for `u = x / z`), `box_skip` (a box of half-width h about a
  centre within err: α ≤ 1/300 outside it once `12 trace ≤ (h - err)²`), `radius_twelve`
  (`33/8 √t + M` is enough for `trace ≤ 4/3 t + η` once `12 η ≤ (M - err)²`), `rows_trace`
  (`trace ≤ 5/4 t' + 30 E²` for rows within E per coordinate) and `turn_bound` (each coordinate
  of the spec's `unturn` for a quaternion unit within 1/1024 is at most `√1.005 |v|`).

- **Contracts in `project.rt`** (the code written out, same operations in the same order;
  pictures byte-identical to stage 6 on `synth_small` 0–4, tile (48, 32) = 27, eye (31, 31) =
  90):
  - `unseen` ensures `Unseen`: each coordinate of Rᵀ v within `2⁻⁴⁸ (|v.x| + |v.y| + |v.z| + 1)`;
  - `unturn` ensures `Unturned`: each coordinate of Rot(q)ᵀ v within `2⁻⁴⁴ (… + 1)`, for q within
    2 per coordinate;
  - `axis(camera, rot, scale, j)`, new, is `unturn(rot, unseen(camera, j)).each(scale)` and
    ensures `Axis`: each coordinate of `scale ⊙ Rot(q)ᵀ Rᵀ j` within `2⁻²⁸ (|j.x| + |j.y| + |j.z|
    + 1)`. For j₁ (at most about 2.4 · 10⁶) that is 0.009 pixels. Proved with `turn_moves` and
    `turn_size` (`facts`' `Box`: unturn's entries are within 17 for q within 2).
  These are written with the input's size in the bound, so they hold for every caller without a
  `requires` on the input (they are implications from finiteness and a size cap).

`skips`, step by step (each step's lemma is proved unless marked open):

1. From `Skips`, `px < width` and `tile`'s contract: a pixel left of the box has
   `px ≤ x - radius + 2⁻⁵⁰ |x - radius|`, right of it `px ≥ x + radius - 1 - …` (the `+ 15`
   in `x1` gives one pixel less on that side). The tile half is proved (`Tiles.antt`:
   `tile_left`, `px + 1 ≤ 16 at` left of the first tile; `tile_right`, `16 (at - 1) ≤ px` at or
   past the end tile, given `px / 16 < count`, which `px < width` gives); left: the two
   roundings in `at = fl(fl(x ∓ radius) / 16)` (+ 1).
2. `box_skip` with `err = 2` (`Centre`) and `h = radius - 1 - 10⁻⁵`.
3. `radius_twelve` with `t` the float `a + c`, so `M = 9 - 1 - 10⁻⁵` here: it needs
   `trace ≤ 4/3 t + η` with `12 η ≤ (M - 2)² = 36`, i.e. `η ≤ 3`.
4. `t` against the float rows: `t ≥ (1 - 2⁻⁴⁸)(|a₁|² + |a₂|² + 0.6)`, by `Relative` (sums of
   squares). Open, routine with the checker.
5. The float rows against the spec's, `rows_trace`: with `w = (k / k') a'` (k' the float `1/m.z`),
   `trace ≤ 5/4 (k/k')² t' + 30 E²`, so `η = 30 E²` and E must be at most 0.31 with margin 9.
   E is the sum of
   - the rounding of the chain `j → unseen → unturn → each` at the float k', u': **done**, the
     `Axis` contract, 0.009 pixels; what is left is to show that `Axis` at the float j₁ is within
     that of `(k'/k)` times the spec's row but for the clamp term below (unseen and unturn are
     linear in j, and the x coordinate of j₁ is the same `fx k'` up to one rounding);
   - `4096 · fx · k · |Δc| · |(U Rᵀ e₃)ᵢ|`, with `|(U Rᵀ e₃)ᵢ| ≤ 1.003` (`turn_bound`, `|ahead|²
     ≤ 1 + 1/1024`) and Δc the clamp's move: `clamp_moves`/`clamp_still` with the case split
     `|u| ≤ L + 1/2` or past it, `ratio_moves` with `d = 2⁻³⁵` (`Coordinates`), and the float
     limit's own error. This gives `|Δc| ≤ (1.5 + L) 2⁻³⁵ / 0.2`, L ≤ 6.5, so E ≈ 1.3 pixels.
   So **margin 9 is not enough with the proved `m` (2⁻³⁵)**: E = 1.3 needs `M - err ≥ 17 E`
   with err = 3 (centre 2, and the one pixel that `x1`'s `+ 15` loses), M ≈ 26–29 (timed in
   stage 6 at margin 24: 11.9–15.4 s per camera against 11.2–13.1 s). The worst case of f64
   itself is about 2⁻³⁶·⁶ per coordinate of m (three additions near 2¹⁴–2¹⁵ and the shift), so
   even a sharp bound on m only brings M to about 12. **Changed at 11:47: the margin is now 30**
   (`radius = 4.125 √(a + c) + 30`), which covers E up to about 1.45 (`M − err ≥ 2 + 19.3 E`
   with η = 31 E²). Pictures byte-identical; 12.0–14.8 s per camera on `synth_small` 0–4
   (stage 6 at margin 9: 11.2–13.1 s).
6. Done for the clamp since: `clamp_code` (the code's `u.min(l).max(-l)` is the spec's
   clamp for l ≥ 0), `clamp_limits` (the clamp moves no more than its limit), `clamp_relative`
   (limit within d, argument within `e (1 + |u|)` for e ≤ 1/2, the form `ratio_moves` gives with
   `e = d / z0`: the clamp within `d + 2 e (l + 1)`; the case split of the end-on needle in one
   lemma), all in `facts`' `Box`; and `Is-clamp` in
   `Develop.antt` (the float `max(min(u, l), -l)` is `Is` the spec's clamp of u's and l's
   values). `x² ≤ K² → x ≤± K` is the library's `by_squares`.
   `turn_coordinates` (each coordinate of the turn within K once `201/200 |v|² ≤ K²`) is
   `turn_bound` through it, for the clamp term with `K = 251/250 |t|`.
   `row_moves` (done): a row `σ ⊙ Rot(q)ᵀ Rᵀ (x, 0, z)` moves at most
   `S · 251/250 (|x' - x| + |z' - z|)` per coordinate, for |right|², |ahead|² ≤ 1 + 1/1024 and
   the scale within S; with S = 4096, x = fx k, z = -fx k c this is the end-on needle's E.
   `skip_from_rows` (done) puts steps 2–5 together: from rows w within E of the spec's A, the
   spec's conic as the inverse of [[A, B], [B, C]] (`s.a ≡ C inv`, …, `inv (AC - B²) = 1`,
   `0 < inv`), a float trace t ≥ 15/16 of the rows' (`(w₁·w₁ + 0.3) + (w₂·w₂ + 0.3)`), a
   centre within err and `360 E² ≤ (M - err)²`, a pixel past the box of half-width
   `33/8 √t + M` has α ≤ 1/300. What is left for `skips` is to meet its hypotheses in
   `project`'s context: E (u' by `quotient_moves`, which is `ratio_moves` with the division's
   rounding, in the form `clamp_relative` takes; L', k', the clamp, `Axis`, `row_moves`), t (`Relative` on the
   sums of squares), `0 < inv` from `det_positive`, the radius's own roundings
   (`4.125 · sqrt` and `+ 30` against `33/8 √t + M`), and the tile lemmas with the roundings in
   `at`. With M − err ≈ 30 − 3 the hypotheses allow E up to 1.42.
   Still open for `skips`, in order: u' against u as a `Rel` (`ratio_moves`, or `Rel-div` with
   m's error from `Coordinates`) and the float limit against L; k'/k (the code's `fx k` is
   `fxk`, one rounding of `fx · (1/m.z)`); the spec's row against `Axis` at the float j (linear
   in j, through `turn_bound`/`by_squares` for the clamp term's coefficient); a contract or a written-out sum for `V3::dot` on a₁·a₁ and a₂·a₂ (then `Relative` for
   `t`, `sqrt`, `4.125 ·` and `+ M`); the spec's trace and determinant from `project`'s `inverse` (done:
   `inverse_box` in `facts`' `Box`, `12 (A + C) ≤ r²` is `box_skip`'s condition; with
   `det_positive` for D > 0, and `0 < inverse` still to take from D > 0); and `tile`/`Skips` to pixel bounds. About 3 hours.

`colour` needs the `unseen` contract too (for `toward`), then `Relative` through
`toward · toward`, the root and the inverse (`dot`, `sqrt`, `div` in the code), and an absolute
`Estimate` through `shade` (16 harmonics × 3 channels, |d| ≤ 1 + 2⁻⁴⁰, coefficients ≤ 4096); it
needs a contract on `shade` and `harmonics`. As before, if 2⁻¹⁶ is out of reach `Hue` can be
loosened to 2⁻¹² without touching anything else — but nothing downstream can be proved now.

## What the open goals need (stage 6)

All four need relative float error bounds, which the ray tracer's checker (`Estimate`, absolute
error under one global size) does not give. The building block is already there:
`Rattle.lemmas.specs.Floats.rounding_error` with `size := abs x` gives
`|round(x) − x| ≤ 2⁻⁵³ (|x| + 2⁻¹²³)`, i.e. a relative rounding lemma; what is missing is a
checker that carries `|a − x| ≤ e |x| + f` (or `e · S + f` for a vector of scale `S`) through
`mul`, same-sign `add`, `div` by a positive, `sqrt`, and the cancelling sums of `unseen`/`unturn`.

- `skips` (restated: pixels of the picture only). Done: `tile`'s contract (`TileLow`,
  `TileHigh`: for a finite `at`, `1 ≤ result → result ≤ at`, `result < count → at ≤ result + 1`,
  through `as_word`, `a as u32` rounds down), `Centre` within 2, `outside_box_twelve`,
  `length_floor`. Still to do, in order:
  1. From a `Skips` disjunct, `px < 16 (px/16 + 1) ≤ 16 x0 ≤ 16 at₀` with
     `at₀ = fl(fl(x − radius) / 16)`, and the other three alike (`x1 ≤ px/16` with
     `px < width` gives `x1 < columns`, so `at₁ ≤ x1 + 1` from `TileHigh`). The checker does the
     rest once it has sizes: `|x| ≤ 9.4·10⁹` (from the centre's proof), `radius ≤ 10¹²`, so `at₀`
     is finite and within 2⁻¹⁰ of `(x_f − radius_f)/16`. Needs a crude absolute pass over `a`,
     `c` (through `unseen`, `unturn`, `each`, `dot`) for their finiteness and size.
  2. `r = radius_f − 2 − 2⁻⁸` with `r² ≥ 12 · trace_s` (spec's `a + c`, pre-inverse), for
     `outside_box_twelve`. With `radius_f ≈ 4.125 √T_f + 9` that holds if `T_f ≥ 0.705 T_s`
     (30% relatively) or, for small traces, if `√T_s − √T_f ≲ 2`. This is the hard part.
     By hand: the spec's `a = |a₁|² + 0.3`, `a₁ = s ⊙ Rot Rᵀ j₁`, `j₁ = (fx/m.z)(1, 0, −clamp u)`.
     The float `j₁` is off (a) by a relative 2⁻³⁰ or so through `k = 1/m.z`, uniform, so harmless
     if carried as a relative error (the absolute checker turns it into `4096 · fx · Δk ≈ 2`,
     fatal), and (b) by `fx k Δclamp(u)` in its z part. (b) is multiplied by the scale (4096) with
     no relative protection: an end-on needle (axis along the view ray, so `a₁ ≈ 0` exactly) has
     `|Δa₁| ≈ 4096 · 327680 · Δu`. Where |u| ≤ 5.3 (the clamp's range), Δu is about
     `6.3 Δm / 0.2`: with the proved `Δm = 2⁻³⁵`, `|Δa₁| ≈ 1.6`; with f64's true `2⁻³⁷`, 0.4. Where
     |u| is beyond the limit the clamp gives the float limit on both sides and Δu does not matter
     (but the branch must be split, with care at the boundary: `clamp` is 1-Lipschitz). Then
     `length_floor` with `E = |Δa₁|` gives `T_f` against `T_s`; with E = 1.6 the small-trace case
     needs a margin of about 2 + 3.46 · (√(0.6 + 6·1.6²·2) − √0.6) ≈ 21 pixels, with E = 0.4
     about 6.5. So: either prove m per row nearer f64's true error (the products of two f32s are
     exact in f64; the checker still adds an ulp for each), or raise the margin to about 24
     (measured, not committed: margin 24 renders synth_small cameras 0–4 in 11.9–15.4 s
     against 11.2–13.1 s for margin 9 in the same run, byte-identical pictures), or both. The proof also needs (a) as a relative error:
     write `a₁_f ≈ ρ · a₁'` with `ρ = k_f / k_s` and `a₁'` the spec's with the float `k`.
  3. `outside_box_twelve` with that `r`, then `Faint` (α ≤ 1/300 < 1/255 + ε).
  **Round 6:** the first option of step 2 is now done: `seen`'s `faithful` clause gives m per row
  within 2⁻⁵³|m| + 2⁻⁷⁸ (at most 2⁻³⁸, an eighth of 2⁻³⁵), so `|Δa₁|` ≈ 1.6 / 8 = 0.2 and the
  small-trace case needs a margin of about 2 + 3.46 · (√(0.6 + 12 · 0.2²) − √0.6) ≈ 2.9
  pixels: the current margin of 9 suffices on this count, with no change to the code. Steps 1–3
  were not started this round.
  It is very likely true as the code now stands, and was with stage 5's box too: `Faint` needs
  only `q ≥ 2 ln 255 ≈ 11.08`, i.e. a radius of `3.33 √trace`, so the box's `4 √trace` already
  had `0.67 √trace ≥ 0.5` pixels of slack besides its margin, more than the true errors (centre
  ≪ 1 pixel near the picture, `Δ√trace ≲ 0.3` for the end-on needle). The proof uses 16, not
  11.08, because the library bounds `exp` only by `e⁻ᵏ ≤ 2⁻ᵏ` (`exp-neg-≤`); a series bound such
  as `eˣ ≥ 1 + x + x²/2 + x³/6` would give `e⁶ ≥ 255` (as `(e^1.5)⁴ ≥ 4.19⁴ = 307`) and let a
  proof use q ≥ 12, radius `3.47 √trace`, with far more room for rounding. (Stage 6 proved this
  in `facts`: `exp_six`, `faint_twelve`, `outside_box_twelve`.)
- `form` (`|form − q| ≤ 2⁻²⁰ (1 + q)`): true or very nearly. Its error comes mostly from the
  centre: for a small splat (σ² = 0.3) with the pixel at `√0.3` from it,
  `|Δq| / (2⁻²⁰ (1 + q)) ≈ 1.83 |Δcentre| / 2⁻²⁰`. With m found with cancellation (`r·p` and `t`
  near ±4096, rounding up to 2⁻⁴⁰ per row), `fx/m.z = 327680` and `|fx u|` up to 65536, the worst
  case of f64 is about 1.6 times the bound if all four roundings are at their worst and aligned;
  a random and a hill-climbing search (`/home/user/splat-work/proof-scratch/form/`,
  `search.py`, `search2.py`, `climb.py`) found at most 0.32. So it is not known false, but a
  proof needs either the m error to be bounded per row by what f64 really does (about
  `1.5 ulp(4096) = 2⁻³⁹·⁴`; the proof now has 2⁻³⁵) or `qslack` raised. Raising it is cheap
  downstream: an α off by more than ε can still be drawn as the spec's α ± ε with the difference
  put into the light's closeness (`Approx`, 1/1024), and at the 1/255 threshold Δα is about
  `(1/255) · 12 · qslack / 2`, below ε for `qslack ≤ 2⁻¹⁶`. The needle case (λ up to 10¹⁸) also
  needs `along`/`across` relative to the conic, as §3 says.
  **Round 6, with exact m.** The centre's error from m is gone: `seen` now proves m within half
  an ulp (`faithful`), so per row 2⁻⁵³|m| (2⁻³⁸ at most), not 2⁻³⁵; the proof of `form` should
  read `faithful`, not `coords`. What is left of |form − q| comes from a₁, a₂ through Rᵀ j and
  the quaternion's rows (the Conditioning section). Searched against `qslack (1 + q)` with the
  replica's twosum m (`/home/user/splat-work/proof-scratch/round6/qslack.py`, and a climb on that
  ratio, `round6/search/qsearch.py`, 2 seeds × 150 000 evaluations at today's `Tame`): the worst
  is **0.81** of the bound (at q ≈ 77, in the far tail; 0.71 on the study's worst-α scene, where
  q ≈ 95). So `form` as stated is not known false, with a margin of 1.24 by search; the study's
  rough count (the true worst near 4 times the α error found) says it may be false by up to
  about 3. If a proof shows that, restating `qslack` as 2⁻¹⁸ keeps 4 times room and is still
  sufficient for `pixel` by the paragraph above (≤ 2⁻¹⁶). Left at 2⁻²⁰.
- `colour` (`Hue`, within 2⁻¹⁶): probably true, with little room. The direction is
  `Rᵀm / |Rᵀm|` with `|m| ≥ m.z > 0.2` and m within about 2⁻³⁷ in f64, so `d` is within about
  2⁻³⁴·⁷; the colour's gradient in `d` is at most about `4096 · Σ|∇h_k| ≈ 2¹⁶`, so about 2⁻¹⁸·⁷,
  and the 16 products and sums add about 2⁻³⁸. The absolute checker gives about 2⁻¹⁰ (m within 2⁻³⁵
  and `1/|Rᵀm|` with |Rᵀm| from 0.19 to 10⁵). Needs: a relative bound for the normalisation
  (`toward · (1/√(toward·toward))` within a relative 2⁻⁵⁰ of `toward/|toward|`), m per row as
  above, then the harmonics with an absolute checker (|d| ≤ 1 + 2⁻⁴⁰, coefficients ≤ 4096).
  If that does not reach 2⁻¹⁶, `Hue` can be loosened to 2⁻¹² (a colour error moves the light by
  at most that, and `Approx` has 1/1024).
- `pixel`: unchanged from the plan below (loop invariant `Shown`, `exp`'s contract, relative
  bounds on `left` and `light`); it uses `form`, `skips` (now with `px < width`, `py < height`)
  and `Hue`, not `Centre`.

## Round 7 (13:23–15:15): `skips`, the float steps

Still 4 open goals (`blend-pixel`; `project`'s `colour`, `form`, `skips`). No change to
`plain/src` (the margin stays 30), so no picture changed. Proved this round, all in `facts`'
`Sums` and plain's new `proofs/Skips.antt` (no holes):

- `facts`: `product_relative`, `difference_relative`, `quotient_relative`, `root_relative`, one
  rounding of `*`, `-`, `/`, `sqrt` as their contracts state them (half an ulp and a tiny amount),
  beside `sum_relative`.
- `row_trace`: a row's `a = ((x² + y²) + z²) + 0.3` as the code sums it, for |x|, |y|, |z| ≤ 2⁴⁵,
  is between 63/64 and 2 times `|w|² + 3/10` (the literal 0.3 is within 0.299–0.301:
  `point_three`). With both rows and the `a + c` rounding this gives `skip_from_rows`'
  `15/16 trace ≤ t`, which has far more room than it needs.
- `radius_floor`: `fl(fl(4.125 · fl(√t)) + 30) ≥ 33/8 √(t (1 − 2⁻⁴⁸)) + 30 − 2⁻⁴⁰`, and at most
  2⁵⁴, for 0 ≤ t ≤ 2¹⁰⁰. So `skip_from_rows` is used with `t' = t (1 − 2⁻⁴⁸)` (still above 15/16 of
  the rows' trace) and `M = margin − 2⁻⁴⁰ − 2⁻¹⁰`.
- `left_box`, `right_box` (step 1): a pixel left of the first tile has `px + 1 ≤ x − R + 2⁻¹⁰`,
  one at or past the end tile `x + R ≤ px + 2⁻¹⁰`, through the roundings in `fl(fl(x ∓ R) / 16)`
  (+ 1), for |x| ≤ 2⁴⁰, 0 ≤ R ≤ 2⁵⁴ and px ≤ 32768. A case split on the sign of `x ∓ R` keeps the
  rounding relative to |x|, not to R. So `skip_from_rows`' box test holds with `err = 2`
  (`Centre`) and `h = R − 2⁻¹⁰`.
- `ratio_faithful`: u' = x'/z' against u = x/z when x', z' are within half an ulp of x, z (and
  2⁻⁷⁸), as `seen`'s `faithful` gives m, and z, z' ≥ 1/5: `|u' − u| ≤ 2⁻⁵⁰ |u| + 2⁻⁷⁵ (1 + |u|)`.
  This is the relative form `clamp_relative` takes.

**What is left for `skips`**, in order (about 1.5 hours):
1. `j`: k' = fl(1/m.z) within a relative 2⁻⁵¹ of k (`ratio_faithful` with x = x' = 1, then
   `quotient_relative`; `inverse_of`, done, gives the real 1/m.z'), fxk' = fl(fx k')
   (`product_relative`), u' (`ratio_faithful` and `quotient_relative`), the limit L' against L
   (13 W exact, 20 fx exact, one division; L ≤ 5.2 as W ≤ 8 fx), the clamp (`Is-clamp` with
   `negated_value`, done, then `clamp_relative` with e = 2⁻⁴⁹), and z' = fl(fxk' c').
2. `Axis` at the float j against the spec's row: `row_moves` (for the second row, with right and
   down swapped; `same_vec` for the reordered sum), plus `Axis`'s 2⁻²⁸ (|j| + 1) ≤ 0.008.
3. Bounds: |a1|, |a2| ≤ 2⁴⁵ (`turn_size`, rows within 2, scale within 4096, |j| ≤ 2.2·10⁶),
   |x| ≤ 2⁴⁰ (the spec's centre ≤ 9.4·10⁹ and `Centre`), so the lemmas above apply.
4. `0 < inverse` from `det_positive`; the answer: `skip_from_rows`, then 1/300 < 1/255 + ε.

**Margin 30 or 9.** Error budget of a row coordinate, E (`skip_from_rows` needs
`360 E² ≤ (M − err)²`, err = 2): with m only to 2⁻³⁸ absolutely (the route the centre's proof
takes), k' is within about 2⁻³³ and u' within 2⁻³⁵·⁶ (1 + |u|), so `4096 · 1.004 · (|Δ(fx k)| +
|Δ(fx k c)|)` ≈ 0.8 of the 1.42 that margin 30 allows, and margin 9 (E ≤ 0.31) fails. With the
relative route above (`ratio_faithful` for both u and k), every term but `Axis`'s is below 10⁻⁶
and E ≈ 0.008; then margin 9 needs only `M − err ≥ 0.16`, and by this count even a margin of 3 would do. So
**the margin of 30 is not needed once step 1 is done the relative way**; it stays at 30 until
that proof checks, as asked.

## Round 8 (13:39–15:15): `skips` proved; margin 9

**3 goals open** (`blend-pixel`; `project`'s `colour`, `form`). `skips` is proved
(`project-project-returns-clause-skips` in `plain/proofs/Skips.antt`), and the margin is now 9
(`radius = 4.125 √(a + c) + 9`): synth_small 0–4 byte-identical to margin 30, within 1 level of
`refsplat --double --ideal`; `cex.py check plain` 0 misses.

The four steps of Round 7, as done:
1. `limit_close` (13 W / (20 fx) within 2⁻⁴⁵, between 2⁻²⁰ and 5.2) and `j_close` (fx k' within
   2⁻²⁹, (fx k') c' within 2⁻²³ of the spec's), with k and u through `ratio_faithful` (which now
   takes the spec's m.z ≥ 1/8: it can sit a hair below 0.2 where the float is above it) and the
   clamp through `Is-clamp`, `negated_value` and `clamp_relative`.
2. `row_moves3` (`facts`' `Box`: a row moving in all three coordinates of j, which covers both
   rows and the code's 0) and `row_close`: each coordinate of a row of J R M within 1/32 of the
   spec's (`Axis`'s 2⁻²⁸ (|j| + 1) ≤ 0.015 for |j| ≤ 4·10⁶, and 4096 · 251/250 · 3 · 2⁻²⁰).
3. `row_size` (each coordinate of the spec's row at most 2⁴¹), so |w| ≤ 2⁴⁵ for `row_trace`; |x|
   ≤ 2⁴⁰ from the centre clause and |u| ≤ 229392.
4. The answer: `row_trace` twice and one sum give `15/16 trace ≤ t (1 − 2⁻⁴⁸)`; `radius_floor`
   (now with the margin μ as a parameter, 1 ≤ μ ≤ 64); `left_box`/`right_box` for the four
   `Skips` cases; `0 < inverse` by `pos_of_mul-pos` and `determinant_floor`; then
   `skip_from_rows` with E = 1/32, err = 2, M = 9 − 2⁻⁴⁰ − 2⁻¹⁰, and 1/300 < 1/255 + ε.

The intermediate floats' finiteness comes out of each rounding lemma, so the lemmas take only
`fits` (from the ranges) for them, and `Good` for floats known finite beforehand.

### Round 8, second half (13:55–15:15): `colour` proved

**2 goals open** (`blend-pixel`; `project`'s `form`). `colour` is proved
(`project-project-returns-clause-colour` in `plain/proofs/Hues.antt`, 14:30). New contracts (all proved; the code is unchanged, synth_small 0–4
byte-identical and within 1 level of refsplat, `cex.py check plain` 0 misses):

- `V3::dot` ensures `Dotted` (the five IEEE steps), `V3::times` `Scaled`, `V3::plus` `Summed`
  (`Refines.antt`). The default tactic proves these.
- `harmonics` ensures, for `Within 2` coordinates, `Harmonics d.x d.y d.z result`: the sixteen
  floats each within 2⁻⁴⁰ of `spec.harmonics (real d.x) (real d.y) (real d.z)`, which are each at
  most 64 (`Estimates`). Proof: `Shading.antt`, one rounding-checker tree per entry
  (`product64`/`difference64`/`negated`/`literal`; the decimal constants of the spec go in as
  `literal binary64 (whole N / 10^k)` against the float `of_bits`), each met by
  `check … (linear tt …)`. The trees were written out by
  `/home/user/splat-work/proof-scratch/round8/gen_shading.py` (the file has since gained the
  `shade` answers by hand, so regenerate only the harmonics part).
- `shade` ensures, for degree ≤ 3, `Within 2` coordinates and `Dim` colours, `Shaded degree
  d.x d.y d.z sh result…`: for **any** D with |D.i| ≤ 1 and |real d.i − D.i| ≤ 2⁻³⁹, each channel
  is a `Hue` (within 2⁻¹⁶) of `shade degree D sh`. Loop invariant `ShadeLoop` (`Shades.antt`):
  each channel of `raw` is within k 2⁻³⁰ of `weigh (take k (map real h)) sh`, which is at most
  k · 266240. Step: `part_step` (checker tree for raw + (c as f64) h), `weigh_step`. End:
  `near_estimates` + `harmonics_move` + `near_trans` + `take_weigh_moves` give the exact weighing
  of the float harmonics within 2⁻¹⁷ of the spec's from D (16 · 4096 · (32 · 2⁻³⁹ + 2⁻⁴⁰)), and
  `channel_close` adds the half and the max (2⁻²⁵ + 2⁻¹⁷ ≤ 2⁻¹⁶).

Real lemmas in `Colour.antt`: `two_moves`, `three_moves`, `harmonics_move` (the spec's harmonics
move ≤ 32δ for a unit direction moved δ ≤ 1 per coordinate), `Near` (lists), `weigh_moves`,
`take_weigh_moves`, `floor_moves`, `floor_moves2`, `shade_moves` (whole spec colour moves
≤ 512 C δ), `each_dim`, `unit_close`, `weigh_step`, `near_estimates`, `estimates_at`,
`near_trans`, `get_map`, `part_step`, `channel_close`, `square_le`, `gram_full`, `unit_bounds`.

**How `colour` was assembled** (`Hues.antt`): `toward_error` per coordinate (the `Unseen`
error and Rᵀ of M's `Faithful` error, E = (|m|₁ + 1)(2⁻⁴⁸ + 2⁻⁵¹)); `toward_square` (E² ≤ 2⁻⁸⁹
|Rᵀ m|², through (|m|₁ + 1)² ≤ 4 |m|₁² + 4/3, |m|₁² ≤ 3 |m|², 1 ≤ 64 m.z² and `gram_full`; this is
tight, so do not loosen it); |Rᵀ m|² ≥ 2⁻⁷; `square_dot` (`Skips.antt`) for s = t · t (which is
why `Dotted` gives the fits of its four intermediates); `root_relative`, `inverse_of`,
`quotient_relative`, `product_relative` for ρ, q, κ and d'; then `unit_close` per coordinate
(2⁻³⁹) and `shade`'s contract with D = the spec's d, whose |d.i| ≤ 1 come from `unit_bounds`.

### Round 8, last part (14:31–15:15): `form` (still open)

**`Shadows.form` is false at `qslack` = 2⁻²⁰ (14:51; `render` is not affected).** A tame input:
identity camera with shift (4096, 0, 0), fx = fy = f32 `477616e3` (63254.89), cx = f32 `401ad0ad`,
cy = 32, 64 × 64; one Gaussian, degree 0, pos = (7362.0845 − 4096, 0, f32 `3e4f2c51`) (m.x =
f32 `45e610ad`, m.z ≈ 0.2023), scale 0, rot (1, 0, 0, 0), opacity 1. Its splat is round
(Σ = 0.3 I, along = across = 10/3) with its centre 2.29 · 10⁹ pixels off: u's rounding, fx u's and
+ cx's line up and x is off by 6.80 · 10⁻⁷ = 2⁻²⁰·⁵. At the real point (x_spec − √0.3, y_spec) the
spec's q is 1 and plain's form 1.0000025: |form − q| = 2.48 · 10⁻⁶ against `qslack (1 + q)` =
1.91 · 10⁻⁶, **1.30 times the bound** (0.33 at 2⁻¹⁸). Exact check:
`/home/user/splat-work/proof-scratch/round8/form/formcex.py` (the study's oracle and replica);
search: `centre3.py` (fx not a power of two lets the product round too; with fx = 65536 the worst
is 0.913, as `centre.py` found). The point is 2.29 · 10⁹ pixels from the picture, so `pixel`
never reads `form` there: restricting `form` to the picture (option 1 below) removes it, and so
does `qslack` = 2⁻¹⁸ for this input. With a turned camera (m rounded too), x and y together, a
random search (`centre4.py`, 2 × 300 000) found 0.27 of the bound at 2⁻¹⁸; but the worst-case
count of item 1 below (what a proof can use) gives 1.3 times it at 2⁻¹⁸ and 0.65 at 2⁻¹⁷. So
**`qslack` = 2⁻¹⁸ is not provable by a worst-case count for far-off centres**; the choice is
between restricting `form` to the picture and 2⁻¹⁷. But restricting alone does not remove the
centre's share: a side-on needle whose centre is 2³¹ pixels off along a diagonal still crosses
the picture, and there the centre's error across the needle counts just as for the round splat
(Q is 1/0.3 across), so the same worst-case count applies (`sideon2.py`, fx not a power of two,
2 × 3000 scenes: 0.34 of the bound at 2⁻²⁰ by random search). **By a worst-case count, 2⁻¹⁷ is
the smallest power of two that `form` can be proved at**, whether or not it is restricted.
**Restated (14:53): `qslack` = 2⁻¹⁷** (`Refines.antt`), as the coordinator allowed for the smallest
provable power of two; the input above is at 0.16 of it. `pixel` must then put the α error
(up to 1.22 · 2⁻¹⁸ > ε) into `Approx`'s 1/1024, as planned in the `form` paragraph of Round 6.
Recounted step by step (14:55), the centre loses at most 5 · 2⁻⁵³ |x| per axis (m.x and m.z
faithful, the quotient, fx u, + cx; − 1/2 is exact this far out), 2⁻¹⁸·⁷ at |x| < 2³², so x and y
together use **0.79 of `qslack (1 + q)` at 2⁻¹⁷**, leaving about 0.2 for the conic, whose
worst case by the round-6 count is about 3/8 of it at 2⁻¹⁷. If a proof's sum of worst cases does
not fit, 2⁻¹⁶ (centre 0.4, conic 0.19) is the next choice and the largest `pixel` can take at the
1/255 threshold. `centre_close` (2⁻⁴⁶) is far looser than this; so it was redone (14:56):
`ratio_tight` (u from faithful m within (3 · 2⁻⁵³ + 2⁻⁶⁹) |u| + 2⁻⁶⁹: m.x, m.z and the quotient,
against `ratio_faithful`'s 2⁻⁵⁰) and `centre_tight` (x within (6 · 2⁻⁵³ + 2⁻⁶⁰)(fx |u| + |cx|) +
2⁻⁴⁹; it counts − 1/2 as a sixth rounding). With six, 2⁻¹⁸·⁴ per axis at |x| < 2³², x and y
together use 0.95 of 2⁻¹⁷. But − 1/2 is exact for 1 ≤ |x| < 2⁵² (x is a multiple of its ulp,
which is at most 1/2 there, and so is x − 1/2, in a binade no higher), so a proof that shows this
is back to five, 0.79 of 2⁻¹⁷. Either way **2⁻¹⁷ leaves the conic about 0.2 or less**; 2⁻¹⁶
(centre 0.4–0.48) is the safe choice if the conic's worst case (about 3/8 of 2⁻¹⁷) is counted on
top. Left at 2⁻¹⁷ for the coordinator to confirm or move to 2⁻¹⁶.

**Round 9: `qslack` back to 2⁻²⁰.** The coordinator did not confirm 2⁻¹⁷: what `form` loses goes
into α as about α · qslack (1 + q) / 2 ≤ 0.6065 qslack (α ≤ e^(−q/2), at q = 1), and anything
above ε must come out of `Approx`'s 1/1024 on the light, multiplied by (colour − what is behind),
with colours up to 4096 · Σ|Yₖ| ≈ 17 240 and backgrounds down to −4096, so 1/1024 covers only a
few 10⁻⁸ of excess in α (1/1024 / 21 337 = 4.6 · 10⁻⁸). `pixel`'s own budget: it finds q from the splat's fields
(`blend`'s dx, dy, along, aside and the two weighted squares), which by a tight count moves α by at
most 2.83 · 10⁻⁷ (the worst is a far-off needle at q = 1, where |d| ≤ √Q √λmax; 2.5 · 10⁻⁷ reached
by `round9/align.py`). So `pixel` needs **0.6065 · qslack + 2.83 · 10⁻⁷ + exp's rounding ≤ ε**, i.e.
qslack ≤ about 1.22 · 10⁻⁶ = 1.28 · 2⁻²⁰. **`qslack` = 2⁻²⁰** (9.54 · 10⁻⁷): 5.79 · 10⁻⁷ + 2.83 ·
10⁻⁷ = 8.62 · 10⁻⁷, leaving 1.4 · 10⁻⁷ of ε for exp and the ceiling, and no excess in `Approx`. Your
estimate (5.8 · 10⁻⁷ at 2⁻²⁰, 4.6 · 10⁻⁶ at 2⁻¹⁷) is right. `form` is false at 2⁻²⁰ (above), and
the section "What `Tame` would need for `form`" at the top gives the bounds that would fix it.
`pixel`'s own share needs tighter lemmas than `pair_close`'s 2⁻⁵¹ (|u v| + |u' v'|), which alone
can take 0.57–1.1 ε for a needle.

For `pixel` (not started otherwise): `weighted_squares` (`blend`'s q = along² · along + aside² ·
across from its own floats along, aside: five roundings of terms of one sign, within 2⁻⁵¹ plus 16
tiny) and `pair_close` (along and aside, u v ± u' v', within 2⁻⁵¹ (|u v| + |u' v'|) plus the tiny
amount), and `q_close` composing them with `shift_near`: blend's q within (1 + 2⁻⁵¹)(ε (1 + Q) +
ε²) + 2⁻⁵¹ Q + 16 tiny of `form`'s Q, for an ε that bounds the along/aside errors in the conic.
What `pixel` still needs of q: dx, dy (x − s.x, which may cancel) to get ε, then `form` (given by `Shadows`), exp, α, and the loop invariant `Shown`.

**Still 2 goals open** (`blend-pixel`; `project`'s `form`, false at 2⁻²⁰, above; stated at 2⁻¹⁷ in round 8, back at 2⁻²⁰ in round 9). Proved: `centre_close`
(`plain/proofs/Forms.antt`): the centre as plain finds it, `fx u' + cx − 1/2` with the float
ratio u' within 2⁻⁴⁸ (1 + |u|) (which `j_close`'s proof already derives as `ue`), is within
2⁻⁴⁶ (fx |u| + |cx| + 1) + 2⁻³¹ of the spec's x (`product_relative`, `sum_relative`,
`difference_relative`). The same lemma serves y.
Also `shift_near`: a form L s² + C t² (L, C ≥ 0) whose argument moves by (σ, τ) with
L σ² + C τ² ≤ ε² moves by at most ε (1 + q) + ε² (Cauchy–Schwarz by Lagrange's identity, and
2√q ≤ 1 + q): the centre's share of `QNear`, once ε is known from `centre_close` and the conic.
And `weights_near`: `along` and `across` each within a relative η move the form by a relative η.
And the exact algebra: `eigen_form` (for a unit eigenvector e of [[a, b], [b, c]] with eigenvalue
l₁ and l₁ + l₂ = a + c, l₂ (d · e)² + l₁ (d × e)² = c dx² − 2 b dx dy + a dy²) and
`eigen_distance` (with l₁ l₂ = ac − b² and the inverses as weights, the eigen form is the spec's
`inverse · (c dx² − 2 b dx dy + a dy²)`, i.e. `distance`'s shape): with e, `long` = l₁ and
`det` = l₁ l₂ exact, `form` is `distance`. What remains is how far plain's floats are from these.
`long_eigen` shows the code's choice is such a pair in exact arithmetic: with half = (a − c)/2 and
root² = half² + b², `long` = (a + c)/2 + root has eigenvectors (half + root, b) and (b, root − half)
(the two branches) and long · ((a + c)/2 − root) = ac − b²; `lagrange_det` is the code's
determinant (|a₁ × a₂|² + 0.3 (|a₁|² + |a₂|²) + 0.09 = ac − b²).
`axis_distance` puts them together: an eigenvector scaled by k = 1/|e| (the code's `1/norm`)
with weights 1/l₁ and 1/l₂ (the code's `along = 1/long` and `across = long/det`, as det = l₁ l₂)
gives the spec's distance exactly. So in real arithmetic plain's `form` is `distance`; the
remaining work is all rounding (items 2 and 3 above), plus the round splat (b = 0, a = c), where
norm = 0 and the code takes (1, 0), which is also an eigenvector there.
First rounding step done: `row_trace_tight` (a and c as the code sums them, within a relative
2⁻⁵⁰ of the floats' x² + y² + z² + 0.3) and `dot_close` (b = a₁ · a₂ as `Dotted` finds it, within
2⁻⁵¹ (|a₁|² + |a₂|²) plus the tiny amount, absolute as b may cancel). `V3::cross` now ensures
`Crossed` (`Refines.antt`: each coordinate a difference of two IEEE products; the default tactic
proves it; code unchanged, synth_small 0–4 byte-identical and within 1 level of refsplat, `cex.py
check plain` 0 misses), and `cross_close` gives each of its coordinates within 2⁻⁵² of the four
squares plus the tiny amount. **The determinant is only relatively good to about 2⁻²².** For
large, nearly parallel rows (a disk of scale 4096 seen edge-on at depth 0.2: |a₁|, |a₂| ≈ 2³¹,
angle ≈ 2⁻³¹, so |a₁ × a₂|² ≈ 0.3 (|a₁|² + |a₂|²)), each cross coordinate loses 2⁻⁵³ |a₁| |a₂| ≈ 2⁹
against a value near 2³¹, and f64's det is off by a relative 2⁻²¹·⁹
(`/home/user/splat-work/proof-scratch/round8/form/det.py 3 20000 31 -31`; 2⁻²⁵ at angle 2⁻³⁶).
So `across = long/det` is off by about 2⁻²², which spends a quarter of `qslack (1 + q)` at 2⁻²⁰
on its own; a proof needs `cross_close` against √det, not against |a₁|² + |a₂|², i.e. the bound
2 |X| e + e² with |X| ≤ √det and e ≤ 2⁻⁵² (|a₁|² + |a₂|²) ≤ 2⁻⁵² · det / 0.3. (`square_moves`
is that bound for one square.) `ratio_moves_relative`: L/D with L and D each within a relative η, η' (η' ≤ 1/2)
is within 2 (η + η') of L/D, for `along = 1/long` and `across = long/det`. `long_moves`: long =
(a + c)/2 + root within a relative η + 2 η_r when a, c are within η and root within η_r (a + c);
`root_moves`: root = |(half, b)| moves by at most 2e when half and b move by e (Cauchy–Schwarz).
`unit_moves`: (ex, ey)/norm moves by at most 3e/norm' per coordinate when ex, ey move by e.
**These generic bounds are not yet tight enough for item 3.** With a, b, c within about 2⁻⁵⁰ (a + c)
(`row_trace_tight`, `dot_close`), half and b move by e ≈ 2⁻⁵⁰ (a + c), root by 2e (`root_moves`),
ex = half + root by 3e, and the unit axis by 9e/norm ≈ 2⁻⁴⁷ (norm ≥ root ≈ (a + c)/2 for a
needle). Item 3 needs θ ≲ 2⁻⁵⁰·⁶ at `qslack` 2⁻²⁰ (2⁻⁴⁷·⁶ at 2⁻¹⁷, now the statement, where these bounds
are short by only about 1.5). The true θ is about 2⁻⁵²
(for a side-on needle a, b, c are A₁² + 0.3, A₁A₂, A₂² + 0.3, each off by a relative 2⁻⁵³, and the
axis (A₁, A₂)/|A| moves by about that), so a proof must count the roundings at their real sizes
(b relative to |b|, not to a + c; the direction's error from a − c and b, not from each
coordinate), not with these triangle-inequality bounds.
`round_axis` settles the code's fallback: norm = 0 in the branch half ≥ 0 means half = root =
b = 0, so a = c and (1, 0) is an eigenvector for long (the other branch always has norm > 0). Next would be the
determinant (the cross product's
squares are of one sign, so `lagrange_det` keeps det relative too), then `half`, `root`, `long`.

What `form` needs, and why it is not a short proof:

1. **The centre alone eats most of 2⁻²⁰ when the centre is far off the picture.** `QNear` is
   stated for every real (px, py). For a round splat (Σ = 0.3 I, e.g. scale 0) the worst point
   is at √0.3 from the centre, where `|Δq| / (1 + q) = |Δcentre| / √0.3 = 1.826 |Δcentre|`. At
   |x| near 2³¹ (|m.x| up to ~11 000, m.z just above 0.2, fx = 65536) f64 loses about 2⁻²¹ in x
   (a random search over rotated cameras with faithful m, x and y together,
   `/home/user/splat-work/proof-scratch/round8/form/centre2.py`, found 4.85 · 10⁻⁷ = 2⁻²⁰·⁹⁸,
   i.e. **0.93 of `qslack (1 + q)` at 2⁻²⁰**; 0.23 at 2⁻¹⁸). No counterexample, but a proof
   cannot afford that: what `centre_close` gives at |x| ≈ 2³² is 2⁻¹⁴, and even a tight count
   (x's three roundings, u's, m's faithful 2⁻⁵³) is about 2⁻¹⁹·⁵, which with x and y together is
   1.3 times the bound at 2⁻¹⁸. Two ways out, both a decision on `Refines.antt`:
   - restrict `form` to the pixels of the picture, as `skips` already is (`px < width`, `py <
     height`, or |px|, |py| ≤ 2²⁰): `pixel` reads it only there, and a centre 2³¹ away then has
     q ≥ 2⁶⁰, so `|Δq| / (1 + q) ≤ 2 |Δcentre| / |d|` is tiny; or
   - let `QNear` carry a term in the centre, `qslack (1 + q) + δ (|x| + |y|) √q`-style.
2. **`Axis` is 11 bits too loose.** `form` needs the rows of J R M within about 2⁻⁴⁰ |j| (a₁
   near 1 for a needle end-on, |j| ≈ 3 · 10⁵, so 2⁻²¹ absolute, which is what f64 really
   loses: the 0.81 of the bound found in round 6). `Axis` promises 2⁻²⁸ (|j| + 1), from
   `unseen`'s 2⁻⁴⁸ and `unturn`'s 2⁻⁴⁴ (both on the 1-norm, plus 1) times 4096 and a factor of
   51. They would have to be restated per coordinate, relative to the products' sizes (as
   `Dotted` is), and reproved; then a, b, c relative to the conic, the eigen form (`half`,
   `root`, `long`, the branch on `half ≥ 0`, `norm`, ax/ay), `along = 1/long`, `across =
   long/det`, and q's two squares, with the needle (λ up to 10¹⁸) needing every step relative.
   This is the bulk of the work; by the round-6 count it may be false at 2⁻²⁰ by up to 3, so
   restate `qslack` as 2⁻¹⁸ before starting (cheap downstream, see the `form` paragraph above);
now done at 2⁻¹⁷ (above).

3. **The axis must be known to about 2⁻⁵¹ even with (1).** A side-on needle (scale 4096 at depth
   0.2, λ_max ≈ 1.8 · 10¹⁸) whose centre is 10⁹ pixels off along its axis still crosses the
   picture, and there a turn of (ax, ay) by θ moves `across` by θ |d| ≈ 10⁹ θ, so q by about
   2 · 0.55 · 10⁹ θ / 0.3: below 2⁻²⁰ (1 + q) only for θ ≲ 2⁻⁵¹. f64 does meet it: a search over
   such needles at random angles (`/home/user/splat-work/proof-scratch/round8/form/sideon.py`,
   2 × 2000 scenes, `form` exact on the replica's floats) found at most **0.30** of the bound.
   So a proof has to carry the direction of the long axis to within a few ulps, through
   `axis`, a, b, c, `half`, `root`, the branch and `norm`; `weights_near` and `shift_near` are
   the last steps it would use.

`pixel` was not started: it reads `form`, so it waits on (1).

## The spec and the contracts: what is false

### 1. `render` is false: the reference's tile range cuts pixels within 3σ (counterexample)

`plain` keeps a splat only in the tiles `x0 ≤ px/16 < x1` with
`x1 = tile((x + radius + 15) / 16)`, as the reference's `getRect` does. That is a ceiling only
for whole numbers. For a real `x + radius = 16k + f` with `0 ≤ f < 1`, `x1 = k`, so pixel `16k`
is skipped although it is only `radius - f` from the centre, which can be well inside 3σ.
`Shadows.skips` (`9 - ε ≤ q` wherever a splat skips a tile) is therefore false, and so are
`blend::pixel` and `render`. The README's claim that the reference's tile box "lies between
these bounds" is wrong for the same reason; the reference itself (`refsplat`, f32 and f64) is
not in the set either.

Concrete Tame input (`/home/user/splat-work/proof-scratch/cex/make.py` writes it):
camera 64×64, `fx = fy = 64`, `cx = 32`, `cy = 32.5`, identity rotation, no shift, black
background; one Gaussian at `(2.25, 0, 10)`, scale `(0.128847, 0, 0)`, rotation `(1, 0, 0, 0)`,
opacity 1, degree 0 with `sh[0] = (1.7724539, …)` (colour 1). Its centre is `x = 45.9`,
`y = 32`, the 2D covariance is `diag(0.98, 0.3)`, radius 3, `x1 = floor(63.9/16) = 3`. At pixel
(48, 32): `q = 2.1²/0.98 = 4.5`, `α = e^-2.25 = 0.105`. The spec allows only the bytes 26 or 27
there; `plain` (the real binary, `demo plain tile.splt tile.cams 0`) gives 0, as does the
reference. `check` accepts the scene.

**Fixed (stage 1):** `plain` now takes `x1 = tile((x + radius) / 16 + 1)` (`tile` truncates, so
this is one past the tile of `x + radius`), and the same for `y1`. The real `demo plain` gives 27
at (48, 32) of the counterexample (was 0), which the spec allows. The rest of this paragraph is
the analysis as first written.

Fix (as first proposed): `x1 = tile(floor((x + radius) / 16) + 1)`, i.e. the
tile of `x + radius` plus one, and the same for `y1`; or derive the box from the region
`q < 9` as `fast` does. Either way the proof of `skips` is then
`|px - x| > radius ≥ 3 √λ_max ⇒ q ≥ 9` up to rounding.

### 2. `render` is false: a Gaussian at the eye (counterexample)

`Tame` asks the camera's rows to be orthonormal only within 1/1024, so the eye `-Rᵀ t` need not
be behind the near plane. With rows `(1,0,0), (0,1,0), (0,0,1+2⁻¹²)` and `t = (0,0,-2048)`, the
eye is `(0, 0, 2048.5)`, and a Gaussian placed there has depth `1.000122`, so it must be drawn.
The spec lets its colour come from any unit direction; with degree 1 and all coefficients 0
the colour is exactly ½. `plain` normalises the zero vector (`1/0 = inf`, `0·inf = NaN`), and
`NaN.max(0.0)` gives colour 0. Scene: one Gaussian at `(0, 0, 2048.5)`, scale `0.01`, opacity 1,
64×64 camera with `fx = 64`, `cx = cy = 32`. At pixel (31, 31) the spec allows 89 or 90 (light
`0.5 · 0.703`); `plain` gives 0. `check` accepts the scene.

**Fixed (stage 2), by the spec owner's decision:** the spec's direction is now `Rᵀm / |Rᵀm|`
with `m = R·pos + t` (`unseen m` in `Splat.antt`; `eye` is gone), and `plain` computes
`unseen(camera, m)` from the `m` it already has. The real `demo plain` gives 90 at (31, 31) of
the counterexample (was 0), which the spec allows. `Tame` is unchanged. The rest is the analysis
as first written.

More generally, a Gaussian near the eye but not at it has `pos - eye` computed with
cancellation, so the direction, and through the harmonics the colour, can be far off. With
exactly orthonormal rows, `|pos - eye| ≥ depth > 0.2` and this cannot happen. Fixes: tighten
`Tame` (e.g. orthonormal to within 2⁻⁴⁰, or require each Gaussian's distance from `-Rᵀt` to be
at least its depth), or define the spec's direction from the camera-space centre
(`Rᵀ m / |m|`), which is well conditioned since `m.z > 0.2`. Plain could also compute
`pos + Rᵀ t` exactly (the products of f32s are exact in f64; the sum of four needs
compensated summation), which proves the spec as it stands. This is the spec owner's call.

### 3. `project`'s `kept` clause (`Shadows`) is false as stated, though `render` survives it

`Shadows` asks every field of a splat to be within `δ = ε/1024 ≈ 10⁻⁹` absolutely. For Tame
inputs that is not what f64 gives:

- **Centre.** A Gaussian at `(4096, 0, 0.3)` with `fx = 65536`, identity camera, has
  `x = 8.9·10⁸`; `plain`'s f64 `x` is off by `3.1·10⁻⁸ = 32 δ`
  (`/home/user/splat-work/proof-scratch/xerr.py`). Past `|x| ≈ 10⁷` half an ulp alone exceeds δ.
- **Colour.** With degree 3 and coefficients near 4096, the colour's gradient in the direction
  is about `10⁵`, and the direction is off by up to about `10⁻¹¹` (cancellation in
  `pos + Rᵀt`, `|pos − eye| ≥ 0.2`), so the colour can be off by `10⁻⁶ ≫ δ`. (Estimate, no
  concrete input.)
- **Distance.** For a needle with `λ_max ≈ 10¹⁸` (scale 4096 at depth 0.2, `fx = 65536`), a pixel
  `10⁹` along the axis has `across` computed with an absolute error of about `u·10⁹ ≈ 10⁻⁷`,
  so `q` is off by about `10⁻⁶`, not `δ(1 + q)`. (Estimate.)

None of these breaks `render`: the last step, `develop`, allows the light to be off by up to
`ε + 1/510` (a byte within 1 of `255 v` for some `v` within ε), so errors of `10⁻⁶` in a colour
or a centre far off screen are absorbed there, and the threshold decisions (α against 1/255,
`left` against 10⁻⁴) move by `α·Δq/2` and `Δleft`, far below ε. But the inner contracts have to
be restated before `project` and `pixel` can be proved:

- `Shadows.x`, `.y`: relative, e.g. `near (δ · (1 + |x|))`, or only for centres that matter
  (the distance clause already carries the information that `pixel` needs);
- colours: `near (bound/1000)`-style slack that `pixel` hands to `develop`, not to the spec's
  ε on `c`;
- `form`: `near (δ · (1 + distance) · (1 + |d|))` or similar;
- `Approx` (develop's input): up to about `1/1024` instead of `ε/2`, which is still inside
  develop's slack of `1/510`.

**Stage 5: `Centre` within `δ (1 + |x|)` is still false.** The relative form does not help
where `x` is near 0 and `fx` is large: then `x = fx·m.x/m.z` with `m.x` the difference of two
numbers near 2000, so `m.x`'s absolute rounding error (about `ulp(2048)/2 ≈ 2⁻⁴²`) is
multiplied by `fx/m.z`. Concrete input (`/home/user/splat-work/proof-scratch/centre.py`,
exact arithmetic with `fractions`): camera right `(0.6, 0.8, 0)`, down `(0.8, −0.6, 0)`, ahead
`(0, 0, 1)` (all f32; orthonormal within 1/1024), shift `(2106.541259765625, 0, 0)` (f32 bits
`0x4503a8a9`), `fx = 60000`, `cx = 0.5`; Gaussian at `(−3573.3701171875, 46.85110092163086,
0.25)` (bits `0xc55f55ec`, `0x423b6787`, `0x3e800000`). The spec's `x` is `−3.4672…`, `plain`'s
f64 `x` is off by `5.46·10⁻⁸`, which is 12.5 times `δ (1 + |x|) ≈ 4.4·10⁻⁹`. A true clause needs
an absolute part scaled by `fx/depth`, e.g. `near (δ (1 + |x|) + 2⁻⁴⁰ · fx / depth)`. `Centre`
is used only through `Shadows.x`/`.y`, and `pixel`'s proof needs the centre only through `form`
and `skips`, so a looser `Centre` costs nothing downstream. **Stage 6:** restated as within 2
pixels, absolute, and proved (see Goals).

### 4. `within` was false

`within(bound, x)` claimed `Bounded bound x` whenever it returned true, but for `bound = +∞`,
`x = +∞` passes and `IsFinite x` fails. It and `small` now `requires { IsFinite bound }`; every
caller passes a literal. This changes no behaviour.

## What was changed in `plain/src`

Contracts, and one restructuring that does the same float operations in the same order. Loop
invariants are in `proofs/Invariants.antt`, not in the source.

- `tame.rt`: `within` and `small` require a finite bound; `dot` requires `Small 2` operands and
  ensures `IsDot` (finite, at most 16, within `tiny = 2⁻⁴⁰` of the real dot product);
  `is_near` requires `Within 16 value × Within 1 target` and ensures `Nearly` (within
  `1/1024 − tiny`).
- Stage 6: `seen` also ensures `Coordinates` (all of m within 2⁻³⁵); `IsRow` within 2⁻³⁶;
  `tile` ensures `TileLow`, `TileHigh`; the box radius is `4.125 √(a + c) + 9` instead of
  `4 √(a + c) + 1` (pictures byte-identical).
- `project.rt`: `seen(camera, p: V3)` was `V3 { x: vector(right).dot(p), … }.plus(vector(shift))`
  and was called as `seen(camera, vector(g.pos))`. It is now `seen(camera, p: Vector)`, with
  each coordinate `row(r, p) + shift.c as f64`, where the new `row(r, p)` is
  `r.x as f64 * p.x as f64 + r.y as f64 * p.y as f64 + r.z as f64 * p.z as f64`: the same
  products and sums in the same order. `row` requires `Small 2 r × Small 4096 p` and ensures
  `IsRow`; `seen` requires `TameCamera × Small 4096 p` and ensures `Ahead` (its `z` is within
  2⁻³⁰ of the spec's depth). This is what lets the prover see `m.z` at all: `V3::dot`, `plus`
  and `vector` have no contracts, and giving `V3::dot` one would put `requires` goals on its
  other callers, whose operands reach 10¹⁸. Rebuilt the demo and rendered
  `synth_small` camera 0 with `plain`: sha256 `060084bcd6e6…4f5ea6`, byte-identical to before.
- `specs/Refines.antt`: `tiny`, `IsDot`, `Nearly`, `IsRow`, `Ahead`.
- `BUILD.bazel`: depends on `//examples/ray_tracer/lemmas` for its rounding checker
  (`Estimate`, `Near`, `check`) and float lemmas (`le_true`, `mul_rounds`, `limits`).

- Round 2: `unseen` and `unturn` written out coordinate by coordinate (the same products and
  sums in the same order as `times`/`plus`), each with a contract; `axis` factored out of
  `project` (`unturn(rot, unseen(camera, j)).each(scale)` with `each` written out). Pictures
  byte-identical to stage 6 (`synth_small` 0–4, tile, eye).
- Round 2, 11:47: `fx * k` found once per axis (`let (fxk, fyk) = (fx * k, fy * k)`; it was
  computed twice for each j, with the same rounding), `a` and `c` written out as sums of squares
  (`a1.x * a1.x + a1.y * a1.y + a1.z * a1.z + 0.3`, as `V3::dot` did), and the box margin raised
  from 9 to 30 pixels for `skips`. Pictures byte-identical (cams 0–4, tile 27, eye 90).

## Lemmas added

All in `plain/proofs/`; none cites a goal unless it is in a `-returns`/`-init`/`-preserved`
answer file (`Tame`, `Develop`, `Arrange`, `Render`, `Invariants`).

- `Loops.antt` (generic lists; reusable by `fast`): `Pending P all rest` — each member of `all`
  is still in `rest` or has `P` — with `pending_start`, `pending_step`, `pending_end` (the
  invariant of any `for x in slice { if !test(x) { return false } }`); `memᴰ_at`, `found`
  (membership with a witness, from a discrete type); `Everyᴰ` (every member has a non-prop `P`)
  with `everyᴰ_nil`, `everyᴰ_snoc`, `everyᴰ_at`, `every_of_everyᴰ`; `every_snoc`, `mem_head`;
  indexing after a snoc (`at_snoc`, `at_snoc_old`, `at_snoc_new`, `at_below`, `place_of`,
  `mem_at`); `Pairwise` by positions (`pairwise_of_places`, `places_of_pairwise`,
  `pairwise_snoc`).
- `Tame.antt`: values of the literals used (`four096`, `two_value`, …); `finite_no_nan`,
  `finite_prop`, `dim_prop`, `tame_gaussian_prop`; `own` (a bounded float as an `Estimate` of
  itself); `dot_estimate`, `three_squares`, `four_squares`; `wide_value`, `eight_times`;
  `within_of_bounded`.
- `Develop.antt`: `Is a x` (a finite float with value `x`), `Is-max`, `Is-min`, `clamp_swap`,
  `clamp_between`.
- `Bits.antt`: positive finite f64s are in the order of their bit patterns:
  `bits_order : to_bits (fin false m e) ≤ to_bits (fin false m' e') → real … ≤ real …`, through
  `pattern` (the bit pattern of `m·2^e` as a function of the units of `2⁻¹⁰⁷⁴`), `pattern_mono`,
  `units`, `bits_units`, `units_mono`.
- `Splats.antt`: `positive_form`, `project_depth`, `Fact` (what `arrange` knows of each found
  splat: `Shadow`, `Kept`, and its depth as `fin false m e`), `fact_of`, `close_depth`,
  `before_of` (two kept splats in bit order are `Before`); `indices_snoc`, `index_mem`,
  `indices_every`, `index_source`; `greater`, `key_le` (the lexicographic `Ord` of `(u64, u32)`
  keys); `KeyAt`, `key_at_prop`, `before_prop`.
- `Project.antt` (stage 6): `half_value` (the literal 0.5), `bound_ratio` (`u · z = x`,
  `|x| ≤ s`, `s ≤ size · z` give `|u| ≤ size`); `same64` (an f64 rounded to f64 is itself),
  `exact`, `wide_exact`, `sum64`, `product64` (the checker's rules without the casts' extra
  ulps); the answers for `row`, `seen`'s `coords` and `project`'s `centre`.
- `Tiles.antt` (stage 6): `as_word` (`a as u32` rounds down, for 0 < a ≤ 2³²), `zero_value`, and
  `tile`'s answers.
- `Project.antt`: `wide` (an f32 widened to f64 as an `Estimate` of itself), `fifth_value`
  (the literal 0.2 is `3602879701896397·2⁻⁵⁴`), `row_near` (an `IsRow` as an `Estimate`); the
  answers for `row`, `seen` and `project`'s `culled` clause.
- Round 2, `facts`: `Relative.antt`'s checker (`Rel`, `Rel-round`, `Rel-exact`, `Rel-cast`,
  `Rel-mul`, `Rel-add`, `Rel-sqrt`, `Rel-div`, the record `Relative` and its builders,
  `check_relative`, `squared_product`); `Box.antt` (`clamp_cases`, `clamp_moves`,
  `clamp_still`, `ratio_moves`, `box_skip`, `radius_twelve`, `rows_trace`, `turn_bound`,
  `turn_moves`, `turn_size`, `clamp_code`, `clamp_limits`, `clamp_relative`, `inverse_box`,
  `turn_coordinates`, `row_moves`,
  `skip_from_rows`, `quotient_moves`).
  `plain`'s `Tiles.antt`: `tile_left`, `tile_right`. `plain`'s
  `Develop.antt`: `Is-clamp`. `plain`'s `Project.antt`: `difference64`, `one_value`,
  `two_value`, and the answers for `unseen`, `unturn` and `axis`.
- `Pictures.antt`: `in_append`, `each_starts`, `each_joins`, `each_grows` for the model's
  `each` (copied from the ray tracer's `Pixels`; the model has its own `each`).

## Proof plan for what is open

### `project`'s `kept` and `blend::pixel` (classes b, c, d)

Both are false as stated (sections 1 and 3); nothing can be proved until the spec owner
restates `Shadows` and fixes the tile range or the spec. After that:

- `pixel`: the loop invariant for `for s in splats` is
  `Shown (strict ε) ε ceiling scene camera px py (indices splats) T L (indices s-iterator)`
  (`facts`' `Blending`) for a real `T` and `L`, with `0 ≤ T ≤ 1`, and the float `left`,
  `light` near `T`, `L`. Each skipped splat is `shown_skip` (by the tile test, from
  `Shadows.skips`; by `alpha < 1/255`, from the code's α within ε of the spec's); each drawn
  one is `shown_draw` with `a := real alpha` (the code's α, within ε of the spec's by `form`'s
  `qslack (1 + q)` and the library contract of `exp`) and `c := s.color` (exact, so `near ε`
  is trivial); the colour error `2⁻¹⁶` and all rounding go into `L`'s closeness instead. At the
  end `shown_end` and `pixel_of` give the spec's pixel, and `develop` (proved, `Approx` 1/1024)
  each byte. What remains is the closeness: bounds on `|left − T|` and `|light − L|` that
  survive any number of splats. Relative ones do: each draw multiplies `T` by at most
  `254/255` and rounds `left` by a relative `2u`, so `|left − T| ≤ 2nu·T` with
  `T ≤ (254/255)ⁿ`, and `n (254/255)ⁿ ≤ 255/e`; an addition to `light` errs by at most the
  smaller of `u·light` and the term added. Under Tame the total is below `10⁻⁹`, far inside
  1/1024; the work is stating it so that `linear` can carry it (`n` as a ghost count).
- `project`: real mathematics (no floats): Lagrange's identity
  `(a₁·a₁ + 0.3)(a₂·a₂ + 0.3) − (a₁·a₂)² = |a₁×a₂|² + 0.3(|a₁|² + |a₂|²) + 0.09`, the
  eigen-form `q = along²/λ₁ + across²/λ₂` with `λ₁ = mid + root`, `λ₁λ₂ = det`, and the conic
  `[c, −b; −b, a]/det`. These are shared with `fast` (`fast/NOTES.md`, "Facts for the proof")
  and belong in a crate both can depend on. Float error: relative-error analysis through
  `seen`, `unseen`, `unturn` and the products, which the absolute `Near` of the ray tracer does
  not give for needles (`a` up to `10¹⁸`).

### Float error against 10⁻⁶: what the ray tracer gives

The ray tracer's lemma crate bounds f64 error with `Estimate a x` (a float `a`, a real `x`,
and a bound `|a − x| ≤ err` with `a` finite and `|x| ≤ size`), built up by `add`, `mul`, `sub`,
`div` over a fixed bound on magnitudes and closed by `check`. It is absolute error with a
global magnitude bound. Under `Tame` this reaches 10⁻⁶ (and far below) wherever magnitudes
are bounded by about 10⁹: the depth (proved within 2⁻³⁰; the true bound is about `10⁻¹¹`), `check`'s dot products (`2⁻⁴⁰`), `develop`
(proved). It does not reach it for the centre `x = fx·m.x/m.z` (up to `10⁹`, and `ulp(10⁹)/2 >
δ`) or for needles (`a` up to `10¹⁸`), which is why the `Shadows` clauses need relative bounds;
the ray tracer has no relative-error lemmas, so `project` needs a relative `Estimate`
(`|a − x| ≤ err·|x| + abs`), about a day's work with the lemmas for `sqrt` and division.

Estimate of what remains, once the spec owner has restated `Shadows` and fixed the tile range:
relative `Estimate` lemmas, about 1 day; the real algebra of `project` (Lagrange, eigen-form,
conic), 1–2 days, shareable with `fast`; `project`'s `kept` with those, 2–3 days (long
straight-line code, about 60 float operations); `pixel`'s loop invariant and the `exp`
bounds, 2–3 days. About 1–2 weeks in all.

## Time log

- 08:39 start; 08:45 first full `.dev` (3 min): 43 goals, as reported.
- 08:50 both counterexamples confirmed on the real `demo plain` binary.
- 08:59 all 22 `tame-*` goals closed; `check`'s contract proved.
- 09:05 `develop` proved; 09:11 `arrange`'s loop invariants and `shadow` clause proved.
- 09:14 bit order of positive f64s; 09:25 `arrange`'s `Order` proved (all 16 `arrange` goals).
- 09:28 `render` proved from its callees' contracts; 3 goals open.
- 09:33 `project`'s `culled` proved (with `row`/`seen` contracts); picture byte-identical;
  2 goals open, both false as stated.
- Stage 6 (2026-12-20, from 10:25 UTC): 10:32 `centre` proved within 8 (5 → 4 open); 10:34
  `skips` restated; 10:40 box margin 9, pictures byte-identical; `form` searched for a
  counterexample (none; worst 0.32 of the bound); 10:44 `tile`'s contract; 10:47 radius factor
  4.125; 10:51 `facts`' `exp_six`, `outside_box_twelve`; 10:52 `length_floor`; 10:54 m within
  2⁻³⁵, centre within 2. Full `.dev` 8 s; `--only project-` 3 s; `facts` build 20–40 s.
- Round 2 (from 11:08 UTC): 11:14 relative checker in `facts` (`Relative`); 11:20 `render`
  false for the end-on needle, confirmed on the real binary (247 where 241–242 are allowed) and
  `refsplat --double --ideal` (247); 11:25 `Box` lemmas (clamp, ratio, box, radius, trace);
  11:27 `turn_bound`; 11:32 `unseen`'s contract, 11:35 `unturn`'s, 11:41 `axis`'s, pictures
  byte-identical after each. `facts` build 20–60 s per edit; `--only project-axis` 3 s.
  11:45 `clamp_code`, `clamp_limits`; 11:47 margin 30 and the `fxk`/`a`/`c` rewrite (pictures
  byte-identical, 12.0–14.8 s per camera); 11:49 `clamp_relative`; 11:50 `Is-clamp`; 11:53
  `tile_left`/`tile_right`; 11:54 `inverse_box`, `turn_coordinates`; 11:55 `row_moves`; 11:56
  `skip_from_rows`; 11:58 `quotient_moves`. 11:58 final full `.dev` (4 s): still 4 goals open
  (`blend-pixel`; `project`'s `colour`, `form`, `skips`); full build of model, facts, plain,
  fast and demo succeeds; camera 0, tile and eye byte-identical with the final binary.
- Round 7 (from 13:23 UTC, on base-7): 14:08 `facts`' `product_relative`, `difference_relative`,
  `quotient_relative`, `root_relative`; 14:05 `row_trace`; 14:08 `radius_floor`; 14:12 `left_box`,
  `right_box`; 14:41 `ratio_faithful`; 14:51 `inverse_of`, `negated_value`. Full `.dev`: still 4 goals open. `facts` build 4 s per
  edit, `--only project-tile` (which checks the `Skips` module) 3 s.
- Round 8 (from 13:39 UTC, on base-8): 13:41 `limit_close`, `j_close`; 13:43 `row_moves3`,
  `row_close`; 13:44 `row_size`; 13:51 `skips` proved (3 goals open); 13:54 margin 9, pictures
  byte-identical, `cex.py` 0 misses.
- Round 8, colour: 14:00 `harmonics_move`, `weigh_moves`, `shade_moves`; 14:04 `unit_close`;
  14:10 `dot`/`times`/`harmonics` contracts and the harmonics trees; 14:17 `shade`'s loop
  invariant; 14:19 `shade`'s contract proved; 14:21 `gram_full`, `unit_bounds`; 14:23
  `toward_error`, `toward_square`; 14:30 `colour` proved (2 goals open).
- Check times now (cached logic and libraries): full `.dev` 6–9 s; `--only PREFIX` 2–3 s;
  `bazel build //examples/splats/plain` with `proved = False` under 1 s (it checks no proofs).
- Round 8, form: 14:36 `centre_close`; 14:37 `shift_near`; 14:39 side-on needle search (0.30), `weights_near`; 14:40 `eigen_form`, `eigen_distance`; 14:41 `long_eigen`, `lagrange_det`, `axis_distance`; 14:42 `row_trace_tight`; 14:43 `dot_close`; 14:45 `cross` contract (pictures byte-identical, cex 0 misses); 14:45 `cross_close`; 14:46 det search (2⁻²² relative for an edge-on disk), `square_moves`; 14:47 `ratio_moves_relative`, `long_moves`; 14:48 `root_moves`, `unit_moves`; 14:49 `round_axis`; 14:51 `form` false at 2⁻²⁰ (far-off round splat, 1.30 of the bound); 14:52 searches `centre4.py`, `sideon2.py`; 14:53 `qslack` restated as 2⁻¹⁷; 14:55 centre recount (0.79 of 2⁻¹⁷); 14:56 `ratio_tight`, `centre_tight`; 14:57 `weighted_squares`; 14:58 `pair_close`, `q_close`; centre-error search (0.93 of the bound at 2⁻²⁰, far-off centres). Still 2 goals open.
- Round 9 (from 15:02 UTC, on merged-9): 15:05 `needle_q.py` plain search (best 0.275 of a miss); 15:08 `align.py` (0.063); 15:10 `fasttest.py` fast and plain; 15:14 fast misses in 3 far needles, plain 0 in 80; 15:20 cause (f32 vector selection in fast's `draw_all`), `far` added to `cex.py`, written up. Still 2 goals open.
- Round 9, qslack: 15:17 `qslack` back to 2⁻²⁰ (nothing proved read its value); 15:17 full `.dev`: exactly 2 goals (`blend-pixel`, `project-project` returns-clause-form); 15:19 section "What `Tame` would need for `form`".
- Round 9, pixel: 15:20 read `pixel`, `blend`, `Blending`, exp's contract, plan (relative `left`, potential for `light`); 15:22 `Shadows` does not bound ax, ay, along, across: witness `round9/pixel/scaled.py` (q = inf where the spec's α is 0.189), so `blend-pixel` is false from its `requires`; 15:24 written up with the clauses that would close it. Still 2 goals open.
- Round 9, Shadows: 15:25 axis/weights search (2⁻⁵⁰·⁹, 3.3333); 15:26 tame input with ax² + ay² = 1.0117 (subnormal b²); 15:27 `UnitAxis` (within 1/2) and `Weights` (≤ 4) added to `Shadows` and `project`; full `.dev`: 4 goals (2 new); 15:30 restated tighter, as `pixel` needs: `UnitAxis` 2⁻⁵⁰ or (1/2 and nearly round), `Weights` 2⁻⁶² ≤ along ≤ 4, 0 < across ≤ (10/3)(1 + 2⁻²⁰) (search `weights.py`); `.dev` still 4 goals.
- Round 9, pixel lemmas: 15:38 `quartic_room` … `sum_close` committed; 15:47 `exp_half_one`, `peak_q`, `peak_form`, `exp_shift`; 15:48 `Weights` gets along ≤ 2 across (`ratio.py`: 1.0 at most) in place of 0 < across, and `pixel` requires `Tame`; `.dev` still 4 goals, `cex.py check plain` 0 misses.
- Round 9, pixel float lemmas: 15:55 `min_close`, `alpha_close`; 16:00 `cross_bound`, `own_q`; 16:05 `cauchy_pair`, `pair_tight`, `q_tight`; 16:10 `exp_close`, `alpha_float`; 16:15 `q_float`, `left_float`; 16:20 `channel_step`, `end_close`; 16:29 `left_update` with left ≥ 0; `.dev` still 4 goals.
- Round 9, pixel answers (commit times): 16:35 `product_nonpos`, `half_step`; 16:43 `splat_count`; 16:44 N, Nl bounds for 2³² splats; 16:51 `PixelLoop` invariant (`.dev` 8 goals: 4 new from the invariant), `init`, tile skip; 16:54 `returns`, `end_channel`; 16:57 `quad_nonneg`; 17:00 `centre_spec`; 17:04 `q_nonneg`; 17:06 `alpha_found`; 17:10 α skip answered (`.dev` 5 goals); 17:15 `colour_spec`; 17:23 `draw_channel`, `draw_keeps`, the draw answered: `blend-pixel` proved, **3 goals** (`project`'s `form`, `axis`, `weights`); `plain` and `facts` build with `proved = False`.
- Round 11 (from 17:25 UTC, on merged-11): 17:28 `Weights`' along bound checked against the widest tame picture; 17:30 `along.py`: along = 2⁻⁶⁶·⁴³ (false); 17:33 `clampneedle.py` (score 0.55); 17:40 climbs (0.58, no miss); 17:43 `witness.py` and this section. Goals still 3.
- Round 11, arithmetic: 17:50 `split_sum`, `dot2` in `blend.rt` with contracts; pictures (synth_small 0–4 byte-identical, within 1 of refsplat), `cex.py` 0 misses, `clampneedle`/`climb`/`needle_q` reruns (0.433, 0.506, 0.205); 17:58 `fma_relative` (facts), `Dots.antt` (both helpers proved); 18:03 `q_tight2`, `dot2_tight`, `q_float2`; 18:08 `Weights` at 2⁻⁶⁷, `alpha_found` re-proved; 18:12 `pixel_within`, `pixel_ready`, `Blend.antt` answers: `blend-pixel` proved, **3 goals**.
- Round 11, axis: 18:16 axis test `norm > 2⁻⁶⁰` (pictures byte-identical, `cex.py` 0 misses); 18:20 `facts`' `wide_relative` and the `_wide` lemmas; 18:22 `unit_of` (negative-tested); 18:26 `dotted_size`, `eigen_root`; 18:30 the axis answer: **2 goals** (`form`, `weights`).
- Round 11, weights: 18:41 `facts`' `turn_norm`, `frame_norm` (committed); 18:46 `long_ceiling`, `clamp_size`, `near_square`, `row_norm`, `root_tight` (committed); 18:55 `dot_wide`, `cross_coord`; 19:00 `det_bounds`; 19:04 `weights_tail`; 19:08 the weights answer: **1 goal** (`form`).
- Round 11, form: 19:11 `form_given`, `centre_share`; 19:12 `form_of_bounds` (all proved, used by no answer). Goals 1 (`form`).
- Round 12, form from magnitudes (from 19:14 UTC, on merged-12): 19:21 `centre_of_magnitudes`; 19:30 `gram_perturb`, `pd2`, `inverse_perturb`, `form_of_magnitudes_given_conic`; 19:32 `axis_turn`; 19:34 `conic_compose`; 19:39 `rows_share`, `eigen_compose`; 19:41 the blocker (`Axis`' 2⁻²⁸) and the table of choices written up; 19:44 `eigen_split` dropped (round 8's `eigen_distance` is it); 19:46 `axis_share`; 19:47 `conic_of_parts`; 19:50 `form_of_parts` (negative-tested); 20:28 saint-germain renders done, old = new; 20:36 128 × 128 saint-germain and bicycle: old = new = oracle. Goals 1 (`form`).
- Round 13, form_of_magnitudes (from 20:42 UTC, on merged-13): 20:49 `Axis` at real size (2⁻⁴⁰ conjunct, proved); 20:50 `j_tight`; 20:53 `row_tight`; 20:56 `rows_of_magnitudes`; 21:00 `form_of_magnitudes_given_eigen`, `gram_facts`, `distance_of`, `real_inverse`; 21:11 `axis_gap`, `axis_share_gap`, `axis_tilt`; 21:14 `axis_share_tilt`; 21:17 `root_close`, `sqrt_near`; 21:21 `unit_cross`; 21:23 `conic_of_tilt`; 21:26 `cross_tight`, `gram_det`; 21:30 `det_close`; 21:34 `weights_close`; 21:36 `form_of_tilt`; 21:40 `fallback_small`; 21:43 `code_axis`; 21:48 `kappa_ok`, `tau_ok`; 21:50 `code_weights`; 21:52 `row_mag`, `gram_of_magnitudes`; 21:56 `unit_eigen`; 22:00 **`form_of_magnitudes`** (negative-tested); 22:01 box computed (`box.py`), 22:02 these notes. Goals 1 (`form`).
- Round 14, widening the box (from 22:09 UTC, on merged-14): 22:09–22:13 Part 1 (one application of `form_of_magnitudes` closes `form` under a scratch `requires`; reverted); 22:17 `Axis` 2⁻⁴³ conjunct for a unit q; 22:22 `row_tight3`, `rows_of_magnitudes2`; 22:24 `row_norm_S`, `gram_of_magnitudes2`; 22:35 `root_close2`, `code_axis2`, `kappa_ok2`, `tau_ok2`, `form_of_magnitudes2` (saint-germain 4.5×); 22:41 `limit_close2`, `j_tight2`, `rows_of_magnitudes3`, `form_of_magnitudes3` (6.8×); 22:49 `Unseen` 2⁻⁵¹ and `Unturned` 3 · 2⁻⁴⁹ conjuncts; 22:51 `Axis` 3 · 2⁻⁴⁸ conjunct; 22:53 `row_tight4`, `rows_of_magnitudes4`, `form_of_magnitudes4` (15×); 22:59 `axis_tilt2`, `axis_share_tilt2`, `conic_of_tilt2`, `form_of_tilt2`, `kappa_ok3`, `tau_ok3`, `form_of_magnitudes5` (30×); 23:02 Part 1 redone at saint-germain's numbers with `form_of_magnitudes5` (closes; S = 200 fails; reverted); 23:10 table, ceiling, these notes. Goals 1 (`form`).
- Round 15, `Modest` (from 23:13 UTC, on merged-15): 23:19 `Modest`, `InPixels`, `modest_rho`, `modest_budget`, `form_of_modest_at`, `form_of_modest` (B_s 2¹⁵, B_p 2²³, g 8; negative-tested); 23:21 `scenes.py`: every gate scene `Modest`, tightest 4.7×. Goals 1 (`form`).
- Round 15, the patch: 23:24–23:27 `Modest` in `Tame`, `check`'s `modest`, the loop invariant, `Arrange`, the `form` answer: full `.dev` 0 goals; 23:28 patch, changes and `.dev` output saved, reverted (clean, flip off); 23:30 `InPixels` restated with `abs` (as the patch has it). Goals 1 (`form`).
