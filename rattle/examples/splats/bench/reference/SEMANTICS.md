# Semantics of the Inria 3DGS forward pass (what a spec has to decide)

Source: `graphdeco-inria/diff-gaussian-rasterization`, branch `main`, commit
`59f5f77e3ddbac3ed9db93ec2cfe99ed6c5d121d` (Aug 2023), cloned to
`/home/user/splat-work/third_party/diff-gaussian-rasterization`. Line numbers refer to that
commit. The Python callers are in `graphdeco-inria/gaussian-splatting` at commit `54c035f`
(Oct 2024). That repository now pins the `dr_aa` branch of the rasterizer, commit `9c5c202`.
The differences are covered in §9.

`refsplat.cpp` ports all of this. Where it deviates on purpose, the item is marked
**[refsplat]**.

## 1. Inputs and activations (Python side, outside the rasterizer)

- Scale is `exp(s)`, opacity is `sigmoid(o)`, and the rotation is `normalize(q)`. See
  `scene/gaussian_model.py:39-47`. The CUDA kernel does **not** normalise the quaternion: the
  normalisation is commented out at `forward.cu:127`. `.splt` stores activated values, with
  the quaternion already normalised.
- The quaternion order is `(r, x, y, z) = (w, x, y, z)` (`forward.cu:128-131`).
- `scale_modifier` multiplies the scales (`forward.cu:122-124`). It is always 1 here.
- The SH degree used is `active_sh_degree` D. The buffer stride is M = (max_degree+1)^2
  coefficients. In `.splt` the stride is (D+1)^2.

## 2. Camera model

- There is no principal point. The projection matrix (`utils/graphics_utils.py:51-71`) is
  symmetric (`P[0,2] = (r+l)/(r-l) = 0`), so COLMAP `cx, cy` are **ignored**. Only centred
  cameras are representable. **[refsplat]** generalises this to `fx*tx/tz + cx - 0.5`, which
  is identical when `cx = W/2`.
- The focal length is recomputed from the FoV: `focal_x = W / (2 tan_fovx)`
  (`rasterizer_impl.cu:222-223`). The FoV itself comes from the COLMAP focal length via
  `focal2fov` (`graphics_utils.py:76`). The round trip is exact only up to float rounding.
  **[refsplat]** uses `fx` directly and `tan_fovx = W/(2 fx)` for the clamp.
- **Pixel position.** `p_hom = projmatrix * p`, `p_w = 1/(p_hom.w + 1e-7)`, then
  `ndc2Pix(v, S) = ((v + 1) * S - 1) * 0.5` (`forward.cu:198-200,233`, `auxiliary.h:41-44`).
  With the symmetric projection this is `fx * tx/tz + W/2 - 0.5`, **so your formula is
  right**, up to the `+1e-7` in `p_w` and rounding along the different evaluation path.
  **[refsplat]** evaluates `fx*tx/tz + cx - 0.5` directly.
- **Pixel sampling.** Pixel (x, y) is sampled at the integer coordinate `(float)x, (float)y`
  (`forward.cu:282`). Together with the -0.5 above, this is a pixel-centre convention in
  disguise.
- The view-dependent colour direction is `normalize(mean - campos)` in world space
  (`forward.cu:25-27`). `campos` is the camera centre `world_view_transform.inverse()[3,:3]`,
  i.e. `-R^T t` (`scene/cameras.py:89`).
- The `znear=0.01` and `zfar=100` of the projection matrix play **no** role: there is no far
  cull, and the depth used is view-space z.

## 3. Culling (preprocessCUDA, `forward.cu:156-256`)

1. **Near plane.** The Gaussian is culled if view-space `z <= 0.2` (`auxiliary.h:154`). This
   is a test on the *centre* only. There is **no** side, top, bottom or far frustum test: the
   `1.3` NDC test on the same line is commented out.
2. **Degenerate covariance.** The Gaussian is culled only if `det == 0.0f` exactly
   (`forward.cu:219-221`). A negative determinant is not tested for. It cannot occur in exact
   arithmetic after the +0.3 dilation, but float cancellation could produce one (see §8).
3. **Empty tile rectangle.** The Gaussian is culled if `(rect_max.x-rect_min.x) *
   (rect_max.y-rect_min.y) == 0` (`forward.cu:236`). This is the *only* off-screen cull.
   Its outcome depends on the 3σ radius and the 16×16 tile grid.
4. Opacity plays **no** part in culling. A Gaussian with `o < 1/255` is fully processed and
   binned, even though it can never contribute. Colour is computed only for survivors
   (`forward.cu:241-247`).

## 4. Covariance and footprint

- **3D covariance.** `Sigma = R S S^T R^T`, computed as `M = S*R_glm`, `Sigma = M^T M`
  (`forward.cu:118-152`). glm is column-major, so `R_glm` is the transpose of the textbook R.
  The net result is the textbook `R S^2 R^T`.
- **2D covariance.** `cov = J W Sigma W^T J^T` (`forward.cu:89-106`, again with glm
  transposes). `W` is the rotation part of the view matrix, and `J` is the perspective
  Jacobian evaluated at a **clamped** mean: `tx/tz` and `ty/tz` are clamped to
  `±1.3*tan_fov` (`forward.cu:82-87`). The clamp affects only J. The projected centre uses
  the unclamped mean.
- **Low-pass dilation.** `+0.3` is added to `cov[0][0]` and `cov[1][1]` (`forward.cu:110-111`),
  in pixel² units. It is independent of resolution, so the same scene looks different at
  different resolutions.
- **Conic.** `conic = (c, -b, a) / det` (`forward.cu:222-223`). The opacity is stored next to
  it (`conic_opacity`, `forward.cu:254`).
- **Radius.**
  - `mid = (a+c)/2`, `lambda1,2 = mid ± sqrt(max(0.1, mid^2 - det))`, and
    `radius = ceil(3 * sqrt(max(lambda1, lambda2)))` (`forward.cu:229-232`).
  - The `max(0.1, ·)` floor inflates the radius of nearly isotropic Gaussians.
  - The radius is a property of the *largest* eigenvalue only, so the footprint is a **square**
    of half-side 3σ_max. It is not ellipse-aware and not opacity-aware.
  - `radii[]` is `int` (`forward.cu:251`).
- **Tile rect.**
  - `getRect` (`auxiliary.h:46-56`) computes
    `rect_min = clamp((int)((p - r)/16), 0, grid)` and
    `rect_max = clamp((int)((p + r + 15)/16), 0, grid)`.
  - These are C casts, so they truncate toward zero. After the clamp at 0 this equals
    floor/ceil, **except** for out-of-range values: CUDA's float→int conversion
    **saturates**, while a C++ cast is UB (x86 returns INT_MIN). With the x86 behaviour, a
    huge on-screen Gaussian whose `p + r` overflows would be culled on the CPU and drawn on
    the GPU. **[refsplat]** and fastsplat saturate like CUDA. A spec must state this.

## 5. Sorting and binning (`rasterizer_impl.cu`)

- Each Gaussian emits one key per covered tile: `key = (tile_id << 32) | float_bits(depth)`
  (`rasterizer_impl.cu:98-108`).
  - `tile_id = y * grid.x + x`.
  - The depth is view-space z, which is always > 0.2, so the IEEE bits are monotone.
- **Emission order.** Gaussians are emitted in index order, because offsets come from an
  inclusive scan of `tiles_touched` (`:277`, `:88`). Within one Gaussian, tiles are emitted
  row-major (`:98-100`).
- **Sort.** `cub::DeviceRadixSort::SortPairs` over the low `32 + bit` bits (`:300-308`).
  Radix sort is **stable**, so equal (tile, depth) keys keep their emission order, which
  means **ties go to the lower Gaussian index**. A spec has to choose a tie rule. Depth ties
  do happen: duplicated Gaussians, and planar captures quantised in depth.
- The sort is by depth of the **centre**, per tile, not per pixel. Blending order is
  therefore not exactly front-to-back along each ray. This is the known popping artefact.
- Empty tiles get the range [0, 0) from a memset (`:310`). `identifyTileRanges` (`:116-138`)
  fills in the rest.

## 6. Per-pixel blending (`renderCUDA`, `forward.cu:261-374`)

For each Gaussian in the tile's list, in order:

1. `d = xy - pixf` and `power = -0.5*(A dx^2 + C dy^2) - B dx dy`, with
   `(A, B, C) = conic` (`:333-335`). B is `-b/det`, so the cross term has factor 1, not 2.
2. If `power > 0`, the Gaussian is skipped (`:336`). This only happens through float error
   or a non-positive-definite conic.
3. `alpha = min(0.99, o * exp(power))` (`:343`).
   - `exp` is float `expf`. There is no `--use_fast_math` (`setup.py`), but nvcc contracts to
     FMA by default, so the GPU is not bit-reproducible on a CPU anyway.
4. If `alpha < 1/255`, the Gaussian is skipped (`:344`).
5. `test_T = T * (1 - alpha)`. If `test_T < 1e-4`, the pixel is **done** and **this Gaussian
   is not blended** (`:346-351`). The check comes before the blend.
6. `C += color * alpha * T`, then `T = test_T` (`:354-357`).

- The output is `C + T * bg` (`:372`). It is **not clamped** by the rasterizer.
  - The 2024 Python wrapper clamps to [0, 1] (`gaussian_renderer/__init__.py:119`).
  - `torchvision.save_image` quantises with `x*255 + 0.5`, then truncates (round half up).
  - Our format uses `round(255*clamp(c,0,1))`, which is the same for c ≥ 0.
- Colours are clamped at 0 from below only (`forward.cu:70`). A colour can exceed 1.
- Blending is **truncated twice**: by the 3σ_max square, and again by whole 16×16 tiles. A
  Gaussian therefore contributes to every pixel of every tile its square touches, and to no
  other pixel.
  - Visible contributions are cut whenever `o * exp(-4.5) >= 1/255`, i.e. whenever `o > 0.35`.
    The cut is discontinuous at tile boundaries and depends on `BLOCK_X = BLOCK_Y = 16`
    (`config.h`).
  - `refsplat --ideal` removes both truncations and the early stop, so it measures how much
    they matter.
- The block-level early exit (`:309-311`) and `last_contributor` do not affect the image.

## 7. Things a spec has to pin down (checklist)

| Decision | Inria behaviour |
|---|---|
| near cull | centre z <= 0.2 (strict `<=`), centre only |
| frustum cull | none except "tile rect empty" |
| Jacobian clamp | `tx/tz` clamped to ±1.3·W/(2fx), J only |
| dilation | +0.3 px² on both diagonal terms |
| degenerate test | `det == 0` only |
| radius | `ceil(3*sqrt(lambda_max))`, `max(0.1, disc)` floor, int |
| tile size / rect | 16×16; trunc-to-zero then clamp; saturating casts |
| sort key / ties | (tile, view z of centre); stable, so lower index first |
| power > 0 | skip |
| alpha | `min(0.99, o*exp(power))` |
| alpha threshold | skip if `alpha < 1/255` (strict `<`) |
| early stop | stop **before** blending when `T*(1-alpha) < 1e-4` |
| colour | SH (Inria basis/signs), `+0.5`, clamp below at 0 only |
| output | `C + T*bg`, clamp [0,1], `round(255*c)` (ties up) |
| precision | float32 throughout (FMA contraction is allowed on GPU) |

## 8. Numerical surprises found while porting

- **float vs double is not a small change.** On `synth_big` cam 0, `refsplat` float and
  `refsplat --double` differ by up to **20 byte levels** (80 pixels differ by more than 1).
  The causes are the thresholded, chaotic decisions (`alpha < 1/255`, `test_T < 1e-4`, rect
  rounding) and cancellation in `det = a*c - b*b` for large, elongated footprints near the
  camera.
  - Measured on camera 0 of every scene, against `refsplat` float (raw output in
    `/home/user/splat-work/sem/summary.txt`):

    | scene | `--double` max / px>1 / PSNR | `--ideal` max / px>1 / PSNR |
    |---|---|---|
    | synth_small | 1 / 0 / 90.1 dB | 5 / 63 / 71.0 dB |
    | synth_big | 20 / 80 / 76.1 dB | 10 / 1362 / 68.9 dB |
    | bicycle | 7 / 10 / 86.3 dB | 8 / 73 / 77.6 dB |
    | knock-community-hall | 4 / 9 / 81.8 dB | 8 / 157 / 73.9 dB |
    | hornedlizard | 1 / 0 / 87.7 dB | 5 / 72 / 66.4 dB |
    | saint-germain-villas | 8 / 18 / 83.6 dB | 7 / 269 / 68.8 dB |

  - The standard truncations (3σ square, tile rect, early stop) move the image by at most
    about 10 levels, in up to about 0.1% of pixels. That is the same order as float vs
    double.
  - A verified renderer therefore needs either a precise rounding model or a tolerance
    stated as "max byte error ≤ k on all but n pixels". Bit-equality with a float reference is
    not a realistic target unless the same operation order and the same `exp` are specified.
- **`exp` is the hot spot, and denormals are a trap.** Far-from-centre lanes have
  `power << -87`, so `expf` returns denormals. On x86, each denormal multiply costs about
  100 cycles: fastsplat's raster ran 6× slower until `exp` was clamped at -32. A spec that
  allows "any `exp` within k ulp", or "result ≤ 1/255 ⇒ skip", leaves room for this.
- `power > 0` can only come from rounding. With a positive-definite conic, `power <= 0`.
- `alpha <= 0.99` means a single Gaussian never makes a pixel opaque. Early termination
  needs `T < 1e-4`, i.e. at least two Gaussians.
- **Quaternions.** `rot` is normalised by the converters. The kernel itself would use an
  unnormalised quaternion as is, which scales the covariance.

## 9. The newer `dr_aa` branch (used by gaussian-splatting since 2024)

`git diff 59f5f77 9c5c202 -- cuda_rasterizer/forward.cu`:

- The +0.3 moves from `computeCov2D` into `preprocessCUDA`, with the same result.
- An optional `antialiasing` flag multiplies the opacity by
  `sqrt(max(2.5e-5, det(cov)/det(cov + 0.3 I)))` (the Mip-Splatting compensation).
  **[refsplat]** `--antialias` implements it.
- Inverse depth is now also accumulated. The image is unchanged.

With `antialiasing=False`, the image is identical to the original. Models trained with
antialiasing (for example SPZ files with the `antialiased` flag, such as
`racoonfamily.spz`) must be rendered with `--antialias`.
