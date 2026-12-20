# A Specified Gaussian Splat Renderer

This example renders 3D Gaussian splatting scenes ([Kerbl et al. 2023](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/)) in Rattle, against a specification of standard splatting over the real numbers. As with the [ray tracer](../ray_tracer/README.md), the specification describes a set of acceptable images rather than one image, so that a fast implementation can take every liberty that the known rasterizers take, and no other.

| Folder | Contents |
| --- | --- |
| [`model`](model) | The scene, Gaussian and camera types ([`src/lib.rt`](model/src/lib.rt)) and the specification ([`specs/`](model/specs)) |
| [`plain`](plain) | A direct translation of the specification into `f64`, and `check`, which decides whether a scene is `Tame` |
| [`demo`](demo) | A driver that reads the shared file formats, renders, writes a PPM and times the render |
| [`bench`](bench) | C++ baselines, a port of the reference rasterizer, test data tools |

```sh
bazel build //examples/splats/demo
bazel-bin/examples/splats/demo/demo plain scene.splt cams.cams 0 out.ppm 3   # mode, scene, cameras, camera, output, repeats
```

The demo prints the best and median render time, without reading and writing files, to standard error. It refuses scenes that `check` doesn't accept.

## The Specification

The specification is about 300 lines of AnTT with its comments and imports (`Space`, `Splat` and `Picture`), in the style of the ray tracer's, whose `May` it copies. Within `May`, `x ← set` picks any member of a set, a line without an arrow is a condition on the picks so far, `or` allows either of two computations and `only` gives a value.

[`Splat.antt`](model/specs/Splat.antt) defines where a Gaussian lands, with no slack. It is the reference's projection: the centre `t = R μ + t_cam` in camera space, the covariance `M Mᵀ` with `M = Rot(q) diag(s)` (the quaternion taken as it is), the 2D covariance `J R M (J R M)ᵀ + 0.3 I` with the Jacobian `J` taken at the centre clamped to 1.3 times the field of view, its inverse (the conic), the centre in pixels `(fx tₓ/t_z + cx − ½, f_y t_y/t_z + c_y − ½)`, and the colour from the spherical harmonics, up to the scene's degree, at the unit direction from the camera to the Gaussian, plus ½ and clamped below at 0. Divisions are stated as equations (`ratio a b` is any `r` with `r * b = a`), so the specification never divides by zero.

[`Picture.antt`](model/specs/Picture.antt) then says how a pixel shows the splats. `blend` is a recursion over the drawn Gaussians, front to back, that carries the transmittance `T`, so that a loop that accumulates colour is proved one step at a time, as `radiance` is in the ray tracer. With `q = dᵀ Σ'⁻¹ d` and `α = min(cap, o · exp(−q/2))`:

```antt
blend px py T [] = only (rgb camera.background ⊛ T)
blend px py T (i ∷ rest) = do
  s ← gaussian scene i >>= project camera scene.sh_degree
  let q = distance s px py
  let α = alpha ceiling s q
  (do (α < 𝟙 / 255 + ε) ⊎ (whole 9 - ε ≤ q); blend px py T rest)
    or do
      𝟙 / 255 - ε ≤ α
      a ← near ε α
      c ← any Vec
      near ε s.color.x c.x × near ε s.color.y c.y × near ε s.color.z c.z
      let left = T * (𝟙 - a)
      (do left < 𝟙 / 10000 + ε; only (rgb camera.background ⊛ T))
        or do only (c ⊛ (a * T) ⊕ (← blend px py left rest))
```

`picture` is the top level. It picks `ε` up to the implementation's tolerance, the cap on `α`, and one order of the Gaussians for every pixel, and then computes each pixel.

```antt
picture tolerance scene camera = do
  ε ← In 𝟘 tolerance
  ceiling ← In (whole 99 / 100) (whole 999 / 1000)
  order ← any (List ℕ)
  Order ε scene camera order
  each (camera.width Nat.* camera.height) (pixel ε ceiling scene camera order)
```

The specification allows an implementation to deviate from exact splatting in these ways, all but the cap governed by the one `ε`:

1. **Faint and distant splats.** A splat may be left out of a pixel where its `α` is below `1/255 + ε`, or where the pixel is `9 − ε` or more from it in `q` (3σ). It must be left out where `α < 1/255 − ε`, and drawn otherwise. The reference draws every splat with `α ≥ 1/255` in the 16 by 16 tiles that a box of radius `⌈3 √λ_max⌉` touches, which lies between these bounds; so do renderers that cull by an opacity-aware radius or by exact ellipse-tile tests.
2. **Shares and colours.** Each `α` and each colour channel that is drawn may be off by `ε`. This covers float error throughout the projection, and an approximate `exp`: the 0.3 that is added to the covariance means that `α` moves by at most about 1.1 times as much as the centre does, in pixels.
3. **Order.** The order may put `j` before `i` only if `t_j.z ≤ t_i.z + ε`, for every pair, so the order is by depth up to near ties, and the same for every pixel. Ties between equal depths may go either way.
4. **The near plane.** A Gaussian whose depth is within `ε` of 0.2 may be drawn or not.
5. **Stopping early.** If a splat would leave less than `1/10000 + ε` of the light, it and all behind it may be dropped, and the background then shows through what was left before it. This is what the reference, gsplat and FlashGS do, and it is never required.
6. **The cap on α**, which the reference puts at 0.99 and gsplat at 0.999, may be either or between, for the whole picture.
7. **Bytes.** The value of a channel may be off by `ε`, and is then clamped to `[0, 1]` and rounded either way.

Between any two acceptable pictures, each channel differs, before rounding, by at most about `(1000 C + 4) ε`, where `C` bounds the colours and the background. This holds because a pixel draws splats whose transmittances add up to at most about 255, and moving one `α` moves the pixel by at most `2 C T`. The exceptions are pixels at a threshold: a splat whose `α` is near `1/255`, whose `q` is near 9 or whose depth is near 0.2, two splats whose depths are within `ε`, and the place where one picture stops early and the other doesn't. There one splat, or the order of two, makes a difference that is not small in `ε`, exactly as it does between real rasterizers. Of these, only stopping early and the cap are bounded below by a constant: stopping drops a weight below `(1/10000 + ε) / (1 − cap − ε)`, which is tiny unless the splat that stops it is nearly opaque.

### Which scenes

`picture` is defined for every scene and camera, and is not empty as long as `fx` and `fy` aren't zero. The renderers promise their pictures only for scenes that are [`Tame`](model/specs/Tame.antt): every float is finite, coordinates and scales are below 4096, scales and opacities are not negative and opacities at most 1, quaternions and the camera's rotation are unit and orthonormal to within 1/1024, the field of view is below about 150°, pictures are at most 32768 pixels wide and the degree is at most 3. `plain::check` decides this, and its contract says that it never accepts a scene that isn't tame. The scenes and cameras in `/home/user/splat-work/scenes` all pass a Python replica of these tests.

`Tame` doesn't bound how thin a Gaussian is, and real scenes have Gaussians 10⁷ times longer than they are wide. For such a needle, the 2D covariance is badly conditioned, and the usual formulas, `det = a c − b²` and `q = a dx² + 2 b dx dy + c dy²`, lose about `log₁₀ (λ_max / λ_min)` digits, which `f32` doesn't have. So the reference and gsplat compute `α` wrongly for extreme needles, and are members of the set only for scenes whose needles are moderate. `plain` avoids this by finding `det` with Lagrange's identity and `q` along the footprint's axes, which subtract nothing large. A fast renderer has to do the same, or treat needles separately.

### What the specification leaves out

- The `--antialias` variant of the newer reference (opacity compensation for the 0.3 dilation) draws a different picture, and isn't covered.
- Older gsplat samples pixel `j` at `j` from a centre of `fx tₓ/t_z + cx`, half a pixel away from the reference's convention, and is a member only with `cx` and `cy` shifted by ½.
- The reference also skips a splat where its computed `q` is negative, which happens only by rounding. The specification says to draw it then, and `plain` does.

## The Plain Renderer

[`plain`](plain/src/lib.rt) follows the specification function by function in `f64`. It projects every Gaussian once, sorts by depth and then by index (as the reference's stable radix sort does), and keeps each splat's tile range from the reference. Each pixel then visits every splat in depth order. It renders `synth_small` (20,000 Gaussians) at 640×360 in about 9.5 seconds on one core.

Its contract is the theorem to prove:

```rattle
pub fn render<level l>(scene: &Scene, camera: &Camera) -> Vec<Color>
where
    l >= 1,
    logic l
    requires { Tame scene.now camera.now }
    ensures { result ∈ picture (1 ÷ 1_000_000) scene.now camera.now }
```

Its pictures of `synth_small` agree with the reference in `f64` in all but 0 to 2 pixels of each of the five cameras, each by one level, at values that lie within 5·10⁻⁶ of a rounding tie. With the reference in `f32` they differ in 32 to 49 pixels by one level, where the reference in `f32` and `f64` differ too.

The crate is built with `proved = False` for now. The contracts are stated in full and elaborate; with the default tactic, 43 goals are left in 13 functions (`render`, `arrange`, `project`, `pixel`, `develop` and the parts of `check`).
