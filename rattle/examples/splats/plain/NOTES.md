# Proof notes for `plain`

State of the proof of `render` and `check`, for whoever picks this up next. Times are
wall-clock on this machine (4 shared CPUs, prover pinned to 2).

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
| `blend-pixel` | 1 | 1 | b, c, **d** | false through `Shadows.skips` (tile counterexample) |
| `project-project` | 2 | 1 | b, c, **d** | `culled` proved (contracts on `row`, `seen`); `kept` false as stated (three ways, below) |

41 of the 43 are closed; 2 are open (`blend-pixel` 1, `project-project`'s `kept` 1), and both
are false as stated. A full `.dev` of the crate now reports exactly these two.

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

Fix (not made, since it changes pictures): `x1 = tile(floor((x + radius) / 16) + 1)`, i.e. the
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
- `Project.antt`: `wide` (an f32 widened to f64 as an `Estimate` of itself), `fifth_value`
  (the literal 0.2 is `3602879701896397·2⁻⁵⁴`), `row_near` (an `IsRow` as an `Estimate`); the
  answers for `row`, `seen` and `project`'s `culled` clause.
- `Pictures.antt`: `in_append`, `each_starts`, `each_joins`, `each_grows` for the model's
  `each` (copied from the ray tracer's `Pixels`; the model has its own `each`).

## Proof plan for what is open

### `project`'s `kept` and `blend::pixel` (classes b, c, d)

Both are false as stated (sections 1 and 3); nothing can be proved until the spec owner
restates `Shadows` and fixes the tile range or the spec. After that:

- `pixel`: a loop invariant for `for s in splats` stating that the spec's `blend` from the
  current `T = left` over the rest, put after the light so far, is within the develop slack of
  what the loop will produce; the share `a := 1 − next/left` makes `T` exact, and the code's `α`
  is within `2u` of it. Lemmas: `exp` on f64 is `Near64` of the real exponential (library
  contract `near`); `α = o·e^{−q/2}` moves by at most `Δq/2`.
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
- Check times now (cached logic and libraries): full `.dev` 6–9 s; `--only PREFIX` 2–3 s;
  `bazel build //examples/splats/plain` with `proved = False` under 1 s (it checks no proofs).
