# A Specified Gaussian Splat Renderer

This example renders 3D Gaussian splatting scenes ([Kerbl et al. 2023](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/)) in Rattle, against a specification of standard splatting over the real numbers. As with the [ray tracer](../ray_tracer/README.md), the specification describes a set of acceptable images rather than one image. Its definition, `strict`, allows rounding and little else, so that a fast implementation may reorder, cull and stop only where that changes a pixel by a few millionths; a wider set, `standard`, also admits the corners that the known rasterizers cut.

| Folder | Contents |
| --- | --- |
| [`model`](model) | The scene, Gaussian and camera types ([`src/lib.rt`](model/src/lib.rt)) and the specification ([`specs/`](model/specs)) |
| [`plain`](plain) | A direct translation of the specification into `f64`, and `check`, which decides whether a scene is `Tame` |
| [`demo`](demo) | A driver that reads the shared file formats, renders, writes a PPM and times the render |
| [`facts`](facts) | Lemmas about the specification, for the renderers' proofs: that every strict picture is a standard one, that tame Gaussians have projections, and the real algebra of a footprint |
| [`bench`](bench) | C++ baselines, a port of the reference rasterizer, test data tools |

```sh
bazel build //examples/splats/demo
bazel-bin/examples/splats/demo/demo plain scene.splt cams.cams 0 out.ppm 3   # mode, scene, cameras, camera, output, repeats
```

The demo prints the best and median render time, without reading and writing files, to standard error. It refuses scenes that `check` doesn't accept.

## The Specification

The specification is about 380 lines of AnTT with its comments and imports (`Space`, `Splat` and `Picture`), in the style of the ray tracer's, whose `May` it copies. Within `May`, `x ← set` picks any member of a set, a line without an arrow is a condition on the picks so far, `or` allows either of two computations and `only` gives a value.

[`Splat.antt`](model/specs/Splat.antt) defines where a Gaussian lands, with no slack. It is the reference's projection: the centre `t = R μ + t_cam` in camera space, the covariance `M Mᵀ` with `M = Rot(q) diag(s)` (the quaternion taken as it is), the 2D covariance `J R M (J R M)ᵀ + 0.3 I` with the Jacobian `J` taken at the centre clamped to 1.3 times the field of view, its inverse (the conic), the centre in pixels `(fx tₓ/t_z + cx − ½, f_y t_y/t_z + c_y − ½)`, and the colour from the spherical harmonics, up to the scene's degree, at the unit direction from the camera to the Gaussian, plus ½ and clamped below at 0. Divisions are stated as equations (`ratio a b` is any `r` with `r * b = a`), so the specification never divides by zero.

The direction is the one deviation from the reference. The reference takes `(μ − eye)/|μ − eye|` with the eye at `−Rᵀ t_cam`; the specification takes `Rᵀ t / |Rᵀ t|`, from the centre `t` in camera space. For a camera whose `R` is exactly a rotation the two are the same. `Tame` allows rows that are orthonormal only to within 1/1024, and then the two differ: `μ − eye` may vanish, or cancel to a few bits, for a Gaussian that is well past the near plane (one at `(0, 0, 2048.5)` before a camera with `R = diag(1, 1, 1 + 2⁻¹²)` and `t_cam = (0, 0, −2048)` is at the eye and at depth 1.0001), while `Rᵀ t` is never shorter than about the depth, so its direction is well conditioned for every tame input.

[`Picture.antt`](model/specs/Picture.antt) then says how a pixel shows the splats. `blend` is a recursion over the drawn Gaussians, front to back, that carries the transmittance `T`, so that a loop that accumulates colour is proved one step at a time, as `radiance` is in the ray tracer. With `q = dᵀ Σ'⁻¹ d` and `α = min(cap, o · exp(−q/2))`:

```antt
blend px py T [] = only (rgb camera.background ⊛ T)
blend px py T (i ∷ rest) =
  (do rules.halt ε T; only (rgb camera.background ⊛ T))
  or do
    s ← gaussian scene i >>= project camera scene.sh_degree
    let q = distance s px py
    let α = alpha ceiling s q
    (do (α < 𝟙 / 255 + ε) ⊎ rules.far ε q; blend px py T rest)
      or do
        𝟙 / 255 - ε ≤ α
        a ← near ε α
        c ← any Vec
        near ε s.color.x c.x × near ε s.color.y c.y × near ε s.color.z c.z
        let left = T * (𝟙 - a)
        (do rules.cut ε left; only (rgb camera.background ⊛ T))
          or do only (c ⊛ (a * T) ⊕ (← blend px py left rest))
```

`picture` is the top level. It takes `Rules`, which hold the tolerance and say what may be cut besides rounding, picks `ε` up to the tolerance, a cap on `α` that the rules allow, and one order of the Gaussians for every pixel, and then computes each pixel.

```antt
picture rules scene camera = do
  ε ← In 𝟘 rules.tolerance
  ceiling ← rules.cap
  order ← any (List ℕ)
  Order rules ε scene camera order
  each (camera.width Nat.* camera.height) (pixel rules ε ceiling scene camera order)
```

There are two sets of rules. **`strict tolerance` is the definition**, which a renderer's contract states as `result ∈ picture (strict tolerance) scene camera`. `plain`'s contract states strict at `10⁻⁶`, and `fast`'s strict at `10⁻³`; `fast`'s capped mode, which also skips where `q ≥ 9`, has its own entry point, `render_capped`, which states `standard (1 ÷ 1000)`. **`standard tolerance`** is a superset that also admits the corners that the known rasterizers cut; it is what the specification was before the reference turned out not to be in it either. Both allow an implementation to deviate from exact splatting in these ways, governed by the one `ε`:

- **Shares and colours.** Each `α` and each colour channel that is drawn may be off by `ε`. This covers float error throughout the projection, and an approximate `exp`: the 0.3 that is added to the covariance means that `α` moves by at most about 1.1 times as much as the centre does, in pixels.
- **Faint splats.** A splat may be left out of a pixel where its `α` is below `1/255 + ε`. It must be left out where `α < 1/255 − ε`.
- **The near plane.** A Gaussian whose depth is within `ε` of 0.2 may be drawn or not.
- **Bytes.** The value of a channel may be off by `ε`, and is then clamped to `[0, 1]` and rounded either way.

They differ in the rest:

| | `strict` | `standard` |
| --- | --- | --- |
| A splat may be left out of a pixel | only by the test on `α` | also where `q ≥ 9 − ε` (3σ), whatever its `α` |
| Two splats may be drawn out of depth order | if `depth g ≤ depth h · (1 + 2⁻²²)` | if `depth g ≤ depth h + ε` |
| Stopping | optional, before a splat, where the light still to come is below `1/10000 + ε`; the background gets that light | optional, at a splat that would leave less than `1/10000 + ε`; that splat is dropped too, and the background gets what was left before it |
| The cap on `α` | 0.99 | 0.99 (the reference) to 0.999 (gsplat) |
| Admits | `plain`, and a renderer that culls by an opacity-aware radius or exact ellipse-tile tests, sorts on the `f32` of an `f64` depth, and stops when its transmittance has fallen below 1/10000 | also boxes of 3σ, keys of a few bits, and the reference's stop |

The strict order's slack is relative, since a renderer that sorts on the `f32` of a depth found in `f64` needs `2⁻²³` relative and no absolute slack at all. That makes strict a subset of standard only where the absolute `ε` covers it: `StrictWithinStandard` in `Picture.antt` states that every strict picture at tolerance `t` is a standard picture at a tolerance `t'` with `t ≤ t' ≤ 1/100` and `depth · 2⁻²² ≤ t'` for every Gaussian, which for tame scenes (depths below 28672) is `t' = 1/128`; it also asks `t' > 0` and that each Gaussian in front of the camera has a projection, as it does wherever `fx` and `fy` aren't 0. [`facts/specs/Inclusion.antt`](facts/specs/Inclusion.antt) proves it, and, as `tame_strict_within_standard`, with no hypothesis left but `Tame`: for a tame scene and camera, every strict picture at a tolerance up to `1/128` is a standard picture at `1/128` ([`facts/specs/Exists.antt`](facts/specs/Exists.antt) proves that every tame Gaussian in front of the camera has a projection). A 0.99 cap leaves the 0.999 of gsplat out of strict: its pictures differ from the reference's by up to `2 C (0.999 − 0.99)` where `α` reaches the cap, and no renderer here needs it.

The standard rules' looseness is visible. Skipping where `q ≥ 9 − ε` changes a pixel by up to that splat's `α`, which for an opaque splat at 3σ is `e^{−4.5} ≈ 1/90`, up to 55 levels on a real scene; an absolute `ε` on depths lets two coincident splats that are not alike swap, 160 levels on `synth_big` at `ε = 10⁻³`; and the reference's stop drops the splat that triggers it, about 2.5 levels per unit of colour. Under strict, each of these is a few `ε`, or the weight of light below `1/10000 + ε`.

**The reference is in neither set.** It means to draw every splat with `α ≥ 1/255` in the 16 by 16 tiles that its box of radius `r = ⌈3 √λ_max⌉` touches, from `⌊(x − r)/16⌋` to `⌊(x + r + 15)/16⌋`, not including the last. That last tile is one past the tile of `x + r` only where `x + r` is whole; otherwise, with `x + r = 16k + f` and `0 < f < 1`, it is `k`, and pixel `16k`, less than `r` from the centre, is cut. So the reference (in `f32` and in `f64`) leaves out splats that both sets require: a single Gaussian whose centre is 2.1 pixels from a tile's edge, with `q = 4.5` and `α = 0.105` there, is left out of that pixel. It is also outside strict by its 3σ box and its stop. It is a member of `standard` only for scenes where no splat reaches a pixel in this way, and, as below, where its needles are moderate.

Between any two strict pictures, each channel differs, before rounding, by at most about `(1000 C + 4) ε`, where `C` bounds the colours and the background. This holds because a pixel draws splats whose transmittances add up to at most about 255, and moving one `α` moves the pixel by at most `2 C T`. The exceptions are pixels at a threshold: a splat whose `α` is near `1/255` or whose depth is near 0.2, two splats whose depths are within a relative `2⁻²²`, where one splat, or the order of two, makes a difference that is not small in `ε`, exactly as it does between real rasterizers; and the place where one picture stops and the other doesn't, which differ by at most `C (1/10000 + ε)`.

### Which scenes

`picture` is defined for every scene and camera, and is not empty as long as `fx` and `fy` aren't zero. The renderers promise their pictures only for scenes that are [`Tame`](model/specs/Tame.antt): every float is finite, coordinates and scales are below 4096, scales and opacities are not negative and opacities at most 1, quaternions and the camera's rotation are unit and orthonormal to within 1/1024, the field of view is below about 150°, pictures are at most 32768 pixels wide and the degree is at most 3. `plain::check` decides this, and its contract says that it never accepts a scene that isn't tame. The scenes and cameras in `/home/user/splat-work/scenes` all pass a Python replica of these tests.

`Tame` doesn't bound how thin a Gaussian is, and real scenes have Gaussians 10⁷ times longer than they are wide. For such a needle, the 2D covariance is badly conditioned, and the usual formulas, `det = a c − b²` and `q = a dx² + 2 b dx dy + c dy²`, lose about `log₁₀ (λ_max / λ_min)` digits, which `f32` doesn't have. So the reference and gsplat compute `α` wrongly for extreme needles, and are members of the set only for scenes whose needles are moderate. `plain` avoids this by finding `det` with Lagrange's identity and `q` along the footprint's axes, which subtract nothing large. A fast renderer has to do the same, or treat needles separately.

### What the specification leaves out

- The `--antialias` variant of the newer reference (opacity compensation for the 0.3 dilation) draws a different picture, and isn't covered.
- Older gsplat samples pixel `j` at `j` from a centre of `fx tₓ/t_z + cx`, half a pixel away from the reference's convention, and is a member only with `cx` and `cy` shifted by ½.
- The reference also skips a splat where its computed `q` is negative, which happens only by rounding. The specification says to draw it then, and `plain` does.

## Results

[`fast`](fast) renders the same pictures quickly: it projects in `f64x4` lanes, sorts by radix on the `f32` of each depth, lists for each tile only the splats whose region meets it, and rasterizes tiles of 16 by 64 pixels in `f32x8` lanes. Its contract is `plain`'s, the strict rules, with a tolerance of 1/1000 instead of 1/1000000 (`picture (strict (1 ÷ 1000))`); the capped mode's entry point, `render_capped`, states only `standard (1 ÷ 1000)`. [`fast/NOTES.md`](fast/NOTES.md) has the error budget, the facts a proof will need, and the log of experiments. **`fast` is not proved**: its threading, its tile lists' arithmetic and its last stage are, but 24 goals are open in 13 functions, among them every clause that ties a stage's floats to the spec; proof attempts found five of the stages' inner contracts false as stated, on inputs no scene reaches, and their repairs are in progress ([`fast/NOTES.md`](fast/NOTES.md), "Proof"). `plain` is proved but for one goal ([`plain/NOTES.md`](plain/NOTES.md)). Both are built with `proved = False`, and the evidence for `fast` is the gate below, on 6 scenes, and the regression scenes of [`bench/tools/cex.py`](bench/tools/cex.py).

Mean over cameras 0 and 1 of the median of 7 frames, in ms, at 1920×1080 (synth_small 640×360), on a 4-vCPU Xeon. `fast`, fastsplat and fastsplat-avx2 were timed together on a quiet machine with [`bench/tools/times.sh`](bench/tools/times.sh), keeping the lowest of 3 runs, with 1 thread pinned to one CPU and 4 threads to the four. The other columns are from [`bench/RESULTS.md`](bench/RESULTS.md) and an earlier round of [`fast/NOTES.md`](fast/NOTES.md) (refsplat), taken earlier on the same machine under more load.

| 1 thread | fast | fastsplat | fastsplat-avx2 | opensplat-cpu | opensplat-torch | dhruv-gsplat | Minkowski4CPP | refsplat |
|---|---|---|---|---|---|---|---|---|
| synth_small | 4.5 | 7.3 | 9.7 | 34.4 | 91.7 | 171.3 | 159.9 | 177.4 |
| bicycle | 209 | 377 | 453 | 1805 | 3378 | 12656 | 12455 | 12256 |
| hornedlizard | 150 | 241 | 300 | 1397 | 4140 | 4416 | 4717 | 4082 |
| saint-germain-villas | 122 | 204 | 274 | 1285 | 3072 | 6399 | 6291 | 6167 |
| knock-community-hall | 341 | 616 | 790 | 4368 | 9308 | 32985 | 30914 | 30655 |
| synth_big | 289 | 480 | 525 | 2895 | 10281 | 8418 | 8521 | 7832 |

| 4 threads | fast | fastsplat | fastsplat-avx2 | opensplat-cpu | opensplat-torch | dhruv-gsplat | Minkowski4CPP |
|---|---|---|---|---|---|---|---|
| synth_small | 1.7 | 2.4 | 2.9 | 18.2 | 40.8 | 47.1 | 556.9 |
| bicycle | 62.1 | 101.4 | 119.9 | 734 | 1011 | 3228 | 5799 |
| hornedlizard | 42.9 | 67.0 | 80.1 | 620 | 1389 | 1379 | 4397 |
| saint-germain-villas | 38.9 | 60.2 | 75.2 | 413 | 2179 | 1628 | 3572 |
| knock-community-hall | 99.1 | 168.4 | 209.1 | 1375 | 3041 | 8765 | 13160 |
| synth_big | 93.8 | 136.5 | 149.5 | 1800 | 4404 | 2286 | 6616 |

At 1 thread `fast` takes 0.55–0.62 of fastsplat's time, and at 4 threads 0.59–0.71.

Image error against refsplat (`f32`), the worst over cameras 0 and 1: the largest difference of a channel in levels, and the number of pixels off by more than 1. The baselines' figures are from [`bench/RESULTS.md`](bench/RESULTS.md). `fast-cap` is `fast` with `SPLAT_CAP=1`, which also leaves out every pixel at q ≥ 9 (3σ), as the standard rules allow.

| scene | fast | fast-cap | fastsplat | opensplat-cpu | dhruv-gsplat | Minkowski4CPP (max) |
|---|---|---|---|---|---|---|
| synth_small | 5 / 63 | 11 / 16676 | 1 / 0 | 15 / 254 | 5 / 57 | 5 |
| bicycle | 8 / 75 | 9 / 3843 | 2 / 1 | 8 / 74 | 8 / 74 | 8 |
| hornedlizard | 5 / 107 | 10 / 29164 | 1 / 0 | 12 / 1052 | 5 / 69 | 24 |
| saint-germain-villas | 8 / 285 | 22 / 75055 | 2 / 2 | 20 / 772 | 9 / 236 | 35 |
| knock-community-hall | 8 / 166 | 11 / 5943 | 2 / 7 | 8 / 193 | 8 / 175 | 8 |
| synth_big | 28 / 1402 | 28 / 122345 | 6 / 10 | 23 / 1909 | 22 / 1326 | 26 |

fastsplat copies the reference's 3σ tile rectangles and early stop, so it is the closest. `fast` draws every pixel with α ≥ 1/255 and has no exact early stop, which the specification allows and the reference does not do; that, not float error, is its difference from refsplat. Against an oracle that draws what `fast` means to draw (refsplat in `double`, with no early stop and the same region), every picture of every scene and camera (26 pictures) is within 1 level at 1, 3 and 4 threads, and the bytes are the same at any thread count. [`bench/tools/gate.sh`](bench/tools/gate.sh) runs that check. In the capped mode it passes 75 of 78 pictures: on synth_small camera 0 one pixel is off by 3, where a splat has q = 9.00000, a threshold the specification lets go either way but the gate does not.

## The Plain Renderer

[`plain`](plain/src/lib.rt) follows the specification function by function in `f64`. It projects every Gaussian once, sorts by depth and then by index (as the reference's stable radix sort does), and keeps each splat's range of tiles, the tiles that its box of radius `4 √(a + c) + 1` touches, with `a + c` the trace of the 2D covariance, which holds every pixel where its `α` can reach 1/256 (`q ≥ |d|²/(a + c)`, and `α ≤ e^{−q/2} ≤ e^{−8} < 1/256` once `q ≥ 16`; [`facts/specs/Footprint.antt`](facts/specs/Footprint.antt) proves both). Each pixel then visits every splat in depth order, and never stops early. It renders `synth_small` (20,000 Gaussians) at 640×360 in 9.6 to 11.2 seconds on one core.

Its contract is the theorem to prove:

```rattle
pub fn render<level l>(scene: &Scene, camera: &Camera) -> Vec<Color>
where
    l >= 1,
    logic l
    requires { Tame scene.now camera.now }
    ensures { result ∈ picture (strict (1 ÷ 1_000_000)) scene.now camera.now }
```

Its pictures of `synth_small` agree with the reference in `f64` drawn without its tile box and its early stop (`refsplat --double --ideal`) in all but 1 to 3 pixels of each of the five cameras, each by one level.

The crate is built with `proved = False` for now. The contracts are stated in full; with the default tactic and the proofs in `plain/proofs`, everything is proved but one goal: the form clause of what `project` promises of a splat it keeps, which bounds the error in the splat's distance `q` by 2⁻²⁰ (1 + q). That clause is false under today's `Tame`: for a splat whose centre is billions of pixels off the picture, f64 loses more than that in the centre. It is proved as a lemma from two explicit bounds, on the centre's error and on the conic's (`form_given` in `plain/proofs/Weights.antt`), which today's `Tame` does not give. To keep its own rounding out of the budget, the pixel loop finds a pixel's offset from the centre, and its components along and across the splat's axis, by error-free sums and products. No picture of `plain`'s has been found outside the spec for it. The clause is proved from `Modest`, a proposed bound that no contract uses yet: a Gaussian's scale times the focal length at most 2¹⁵, and its position and the camera's shift times the focal length at most 2²³ (`form_of_modest`). Every scene of the gate is `Modest`, the tightest by a factor of 4.7. [`plain/tighten-tame.patch`](plain/tighten-tame.patch) is the change that would add `Modest` to `Tame`, test it in `check` and close the goal; it is not applied, because it narrows the scenes the contracts speak of. `fast` drew a needle whose centre is 4·10⁷ pixels off as background (scene `far`), and now chooses such a splat's pixels from the f64 centre line. `plain` and `fast` both find the camera-space centre by a compensated sum, because as first written each was outside its contract on a needle seen end on ([`bench/tools/cex.py`](bench/tools/cex.py) has the scenes, and both now pass them) ([`plain/NOTES.md`](plain/NOTES.md)).
