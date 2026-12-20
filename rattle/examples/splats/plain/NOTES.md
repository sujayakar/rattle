# Proof notes for `plain`

State of the proof of `render` and `check`, for whoever picks this up next. Times are
wall-clock on this machine (4 shared CPUs, prover pinned to 2).

## `render`'s contract is false for a tame input: the end-on needle (round 2, 11:20)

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
| `blend-pixel` | 1 | 1 | b, c | **cannot be proved**: `render`'s contract is false (end-on needle, top of this file) |
| `project-project` | 2 | 1 → 4 → 3 | b, c | `culled` proved (contracts on `row`, `seen`); `kept` split into 9 clauses (stage 5): `index`, `front`, `exists`, `depth`, `opacity` proved; `centre` restated and proved (stage 6); `colour`, `skips` open; `form` open and **false** (end-on needle); round 2 added proved contracts on `unseen`, `unturn`, `axis` |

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
- Check times now (cached logic and libraries): full `.dev` 6–9 s; `--only PREFIX` 2–3 s;
  `bazel build //examples/splats/plain` with `proved = False` under 1 s (it checks no proofs).
