# CPU 3DGS baselines: results

Machine: 4 vCPU Intel Xeon @ 2.30 GHz (AVX-512 F/DQ/BW/VL/CD/IFMA), 1 thread per core,
L2 2 MiB per core, 15 GB RAM, no GPU, g++ 13.

**Noise warning.** The VM is shared with another agent that runs bazel and `rattle theorem`
in bursts. A first full run under load average ~2–4
(`/home/user/splat-work/bench_run1_loaded.log`) gave fastsplat 4-thread times up to 2.3×
worse than on a quiet machine. Mitigations:

- Each fast system is invoked twice (in-process repeat 7), and the invocation with the
  lower median is kept.
- The `load1` column of the raw table records the load average.
- 1-thread runs are pinned with `taskset -c 0`.
- Treat 4-thread numbers as ±30% unless `load1` < 1. 1-thread numbers are much more stable.

## Results (final run: cams 0 and 1, 1920x1080 except synth_small 640x360)

Raw data: `/home/user/splat-work/results.{csv,md}` (log `bench_final.log`). The run took
06:38–06:56 UTC at load average 1.8–3.4, so **4-thread numbers are noisy**: for example,
fastsplat on bicycle shows 170 ms here but is 97–100 ms on a quiet machine (preprocess 26,
sort 5.5, binning 10.6, raster 55; 1 thread about 351 ms). It is also why fastsplat-avx2 beats
fastsplat on bicycle in this table. The 1-thread columns are the trustworthy comparison.


### 4 threads: mean over cameras of median ms (best ms)

| scene | fastsplat | fastsplat-avx2 | opensplat-cpu | dhruv-gsplat | opensplat-torch |
|---|---|---|---|---|---|
| synth_small | 2.6 (2.6) | 3.2 (3.1) | 18.2 (15.1) | 47.1 (46.6) | 40.8 (39.4) |
| synth_big | 134.6 (128.5) | 144.7 (139.5) | 1800.3 (1719.0) | 2286.4 (2240.0) | 4403.5 (4091.1) |
| bicycle | 170.4 (164.9) | 120.0 (116.8) | 734.0 (650.8) | 3228.2 (3218.9) | 1010.6 (976.9) |
| knock-community-hall | 160.3 (154.9) | 284.5 (263.8) | 1375.4 (1355.3) | 8765.4 (8410.0) | 3040.8 (3001.3) |
| hornedlizard | 67.8 (66.8) | 82.0 (80.5) | 619.5 (569.8) | 1378.8 (1366.1) | 1388.7 (1314.3) |
| saint-germain-villas | 54.7 (53.8) | 71.1 (70.6) | 412.9 (404.5) | 1628.0 (1622.3) | 2179.3 (1617.2) |

### 1 thread: mean over cameras of median ms (best ms)

| scene | fastsplat | fastsplat-avx2 | opensplat-cpu | dhruv-gsplat | opensplat-torch |
|---|---|---|---|---|---|
| synth_small | 6.6 (6.6) | 9.2 (9.0) | 34.4 (33.9) | 171.3 (171.1) | 91.7 (86.9) |
| synth_big | 475.1 (465.0) | 506.6 (499.6) | 2895.2 (2819.9) | 8418.2 (8360.6) | 10280.8 (10110.7) |
| bicycle | 360.1 (351.4) | 424.1 (417.2) | 1804.6 (1795.5) | 12656.2 (12564.9) | 3377.7 (3309.9) |
| knock-community-hall | 600.0 (588.9) | 755.9 (744.2) | 4367.8 (4189.8) | 32985.0 (32751.9) | 9307.8 (9084.6) |
| hornedlizard | 248.0 (240.1) | 299.6 (293.8) | 1397.2 (1347.1) | 4415.9 (4355.8) | 4140.4 (3930.3) |
| saint-germain-villas | 193.8 (191.7) | 262.5 (258.3) | 1285.0 (1280.0) | 6398.8 (6359.9) | 3072.2 (3023.2) |

### Image error vs refsplat (worst over cameras): max byte diff / pixels off by >1

| scene | fastsplat | fastsplat-avx2 | opensplat-cpu | dhruv-gsplat | opensplat-torch |
|---|---|---|---|---|---|
| synth_small | 1 / 0 | 1 / 0 | 15 / 254 | 5 / 57 | 15 / 254 |
| synth_big | 6 / 10 | 6 / 10 | 23 / 1909 | 22 / 1326 | 23 / 1911 |
| bicycle | 2 / 1 | 2 / 1 | 8 / 74 | 8 / 74 | 8 / 74 |
| knock-community-hall | 2 / 7 | 2 / 7 | 8 / 193 | 8 / 175 | 8 / 194 |
| hornedlizard | 1 / 0 | 1 / 0 | 12 / 1052 | 5 / 69 | 12 / 1052 |
| saint-germain-villas | 2 / 2 | 2 / 2 | 20 / 772 | 9 / 236 | 20 / 772 |

### Stage breakdown, all threads (mean over cameras of per-stage median ms)

- fastsplat / synth_small: preprocess 0.6, sort 0.3, binning 0.2, raster 1.5
- fastsplat / synth_big: preprocess 51.5, sort 13.2, binning 18.6, raster 51.1
- fastsplat / bicycle: preprocess 46.1, sort 33.9, binning 19.7, raster 71.1
- fastsplat / knock-community-hall: preprocess 34.3, sort 8.9, binning 17.2, raster 99.5
- fastsplat / hornedlizard: preprocess 20.2, sort 4.9, binning 7.5, raster 35.3
- fastsplat / saint-germain-villas: preprocess 9.5, sort 2.5, binning 6.2, raster 36.8
- fastsplat-avx2 / synth_small: preprocess 0.6, sort 0.3, binning 0.2, raster 2.0
- fastsplat-avx2 / synth_big: preprocess 50.9, sort 13.9, binning 17.2, raster 62.2
- fastsplat-avx2 / bicycle: preprocess 26.4, sort 7.5, binning 11.2, raster 74.7
- fastsplat-avx2 / knock-community-hall: preprocess 57.0, sort 34.9, binning 24.4, raster 172.9
- fastsplat-avx2 / hornedlizard: preprocess 19.9, sort 4.7, binning 7.9, raster 49.6
- fastsplat-avx2 / saint-germain-villas: preprocess 9.6, sort 2.2, binning 6.6, raster 52.8
- opensplat-cpu / synth_small: preprocess 0.6, sort 1.2, raster 16.5
- opensplat-cpu / synth_big: preprocess 100.3, sort 207.8, raster 1496.8
- opensplat-cpu / bicycle: preprocess 54.1, sort 60.0, raster 617.8
- opensplat-cpu / knock-community-hall: preprocess 58.2, sort 123.5, raster 1206.5
- opensplat-cpu / hornedlizard: preprocess 44.1, sort 58.3, raster 517.7
- opensplat-cpu / saint-germain-villas: preprocess 16.7, sort 29.9, raster 366.4
- dhruv-gsplat / synth_small: preprocess 0.7, bin+sort 1.9, raster 43.6
- dhruv-gsplat / synth_big: preprocess 86.8, bin+sort 130.1, raster 2048.2
- dhruv-gsplat / bicycle: preprocess 39.7, bin+sort 126.2, raster 3047.2
- dhruv-gsplat / knock-community-hall: preprocess 91.0, bin+sort 304.1, raster 8342.3
- dhruv-gsplat / hornedlizard: preprocess 45.4, bin+sort 58.9, raster 1258.3
- dhruv-gsplat / saint-germain-villas: preprocess 19.4, bin+sort 73.0, raster 1527.0
- opensplat-torch / synth_small: preprocess 6.5, sort+raster 35.0
- opensplat-torch / synth_big: preprocess 1413.5, sort+raster 3004.7
- opensplat-torch / bicycle: preprocess 251.8, sort+raster 758.8
- opensplat-torch / knock-community-hall: preprocess 282.0, sort+raster 2756.8
- opensplat-torch / hornedlizard: preprocess 210.1, sort+raster 1186.5
- opensplat-torch / saint-germain-villas: preprocess 1001.8, sort+raster 1160.8

### Minkowski4CPP (separate run, `/home/user/splat-work/bench_mink.log`)

Run afterwards with `./run_bench.sh --no-build --no-baselines --out $WORK/results_mink
minkowski=$WORK/bin/minkowski:slow`. The run hit a 10-minute wall-clock limit just before its
last row, so no CSV was written and the numbers below come from the log. Saint-germain-villas
1 thread is cam 0 only.

| scene | 4 threads median ms | 1 thread median ms | max err / worst cam |
|---|---|---|---|
| synth_small | 556.9 | 159.9 | 5 |
| synth_big | 6616.3 | 8521.1 | 26 |
| bicycle | 5799.3 | 12454.9 | 8 |
| knock-community-hall | 13159.5 | 30914.0 | 8 |
| hornedlizard | 4397.4 | 4716.7 | 24 |
| saint-germain-villas | 3572.0 | 6290.8 (cam 0) | 35 |

It is the slowest system measured: tens of torch tensor ops with allocation per op for
projection, a scalar per-pixel loop per tile, and 4 threads are *slower* than 1 on small scenes
(torch thread-pool overhead). Its errors are larger because it culls at z ≤ 0.01 instead of
0.2, uses a square 3σ radius with a floor-based tile rect, and sorts globally by depth.

## What exists and where

The committed material is in `rattle/examples/splats/bench/`. Scene data, clones and builds
live in `/home/user/splat-work/` (`$WORK`).

| path | what |
|---|---|
| `tools/synth.py` | seeded synthetic scene + orbit cameras (`--n --sh --big --transparent --aniso --width --height --cams --seed`) |
| `tools/splatio.py` | .splt/.cams/.ppm readers and writers, `look_at` (COLMAP convention) |
| `tools/ply2splt.py` | Inria `.ply`, antimatter15 `.splat` (DC only), PlayCanvas `.sog` v2, Niantic `.spz` v2/3 → `.splt` (activations applied, `--stats`, `--max-sh`) |
| `tools/makecams.py` | orbit cameras around a scene's content (`--up`, `--dist`, `--elev`, ...) |
| `tools/imgdiff.py` | max/mean abs diff, PSNR, #differing pixels, #pixels > `--tol`; exit 1 if `--max`/`--psnr` violated; `--heat` |
| `tools/ppm2png.py` | PPM → PNG for viewing |
| `tools/fetch_scenes.sh` | download + convert the real scenes, write cameras, make the synthetic ones |
| `tools/bench.py`, `tools/summarize.py` | benchmark driver and table summariser |
| `tools/gate.sh`, `tools/times.sh` | correctness gate and timings for the Rattle `fast` renderer (below) |
| `tools/cex.py` | regression scenes (tile, eye, needle, loud): tame inputs on which a renderer has been outside its contract; `write DIR`, or `check DEMO plain\|fast [DIR]` checks the named pixels against the bytes the spec allows and exits 1 on a miss (below) |
| `common/splat_io.h` | C++ loaders, PPM/PFM writers, timer used by all C++ programs |
| `reference/refsplat.cpp` | scalar single-thread oracle (Inria port); `--double`, `--ideal`, `--antialias`, `--pfm` |
| `reference/SEMANTICS.md` | every semantic decision in the Inria code, with file:line references |
| `baseline/fastsplat.cpp` | hand-optimised OpenMP + AVX-512 (or `-DFASTSPLAT_FORCE_AVX2`) renderer |
| `baseline/adapters/opensplat_cpu.cpp` | OpenSplat CPU forward pass ported off libtorch (raster loop verbatim) |
| `baseline/adapters/opensplat_torch.cpp` | adapter that links OpenSplat's **unmodified** `gsplat_cpu.cpp` against libtorch |
| `baseline/adapters/minkowski_adapter.cpp` | adapter for Minkowski4CPP's gaussian renderer (its sources unmodified, libtorch) |
| `baseline/adapters/dhruv_adapter.cpp` | adapter for DhruvDS2/gsplat (links its `libgs_core.a`) |
| `build.sh` | builds everything into `$WORK/bin` (clones third-party code at pinned commits) |
| `run_bench.sh` | the one-command benchmark |
| `SCENES.md` | scene provenance and licences |

### Commands

```sh
cd rattle/examples/splats/bench
tools/fetch_scenes.sh        # scenes -> /home/user/splat-work/scenes (idempotent)
./build.sh                   # refsplat, fastsplat(-avx2), opensplat_cpu, dhruv, [opensplat_torch, minkowski]
./run_bench.sh               # all scenes, cams 0,1, 4 threads and 1 thread -> $WORK/results.{csv,md}
./run_bench.sh --no-build rattle=/path/to/rattle_splat          # add a renderer
./run_bench.sh --no-build --no-baselines --scenes bicycle --cams all --out /tmp/r rattle=/path/to/bin
python3 tools/summarize.py /home/user/splat-work/results.csv  # the tables above
# single renders
$WORK/bin/refsplat  scene.splt cams.cams 0 out.ppm            # oracle, float
$WORK/bin/refsplat --ideal scene.splt cams.cams 0 out.ppm     # no 3σ/tile truncation, no early stop
$WORK/bin/fastsplat scene.splt cams.cams 0 out.ppm 10         # OMP_NUM_THREADS=1 for single thread
python3 tools/imgdiff.py a.ppm b.ppm --max 2
```

`run_bench.sh` options:

- `--scenes ...`, `--cams 0,1|all`, `--repeat N` (in-process frames, default 7), and
  `--slow-repeat N` (default 3, for systems tagged `:slow`).
- `--invocations N` (default 2), `--threads 4,1`, `--no-pin`, `--no-build`, and
  `--no-baselines`.
- `--out PREFIX`. Without it, results go to `$WORK/results.{csv,md}` and *overwrite* the
  previous run.

An extra renderer is passed as `NAME=PATH`, or `NAME=PATH:slow` for slow ones. It must:

- accept `PROG scene.splt cams.cams CAM out.ppm [repeat]`;
- take its thread count from `OMP_NUM_THREADS` or `THREADS` (both are set);
- print a line matching `total best <x> ms median <y> ms` to stderr. Other
  `<stage> best .. ms median .. ms` lines are picked up as the stage breakdown.

`common/splat_io.h`'s `StageTimer` prints exactly this format.

### The gate and timings for `fast`

Two scripts check and time the Rattle renderer (`examples/splats/fast`) through its demo
(`bazel build //examples/splats/demo` from `rattle/`). Both take `WORK` and the scene list as
`run_bench.sh` does, and print their usage at the top of the file.

- `tools/gate.sh [--cap] [scene ...]` renders every camera of each scene at each thread count
  in `THREADS` (default `1 3 4`) and compares each picture with the oracle below and with
  `refsplat --double`. A picture passes if no pixel is more than `TOL` (default 1) levels from
  the oracle, and the pictures at all thread counts must be the same bytes. It exits 1 if any
  picture fails. `--cap` checks the demo's capped mode (`SPLAT_CAP=1`). Reference pictures are
  rendered once and cached in `$WORK/gate/ref`.
- `tools/times.sh [scene ...]` times `fast`, `fast-cap` and any baseline in `$BIN`
  (`SYSTEMS`), at the thread counts in `THREADS` (default `1 4`) and the cameras in `CAMS`
  (default `0 1`). Each system is run `RUNS` times in turn, `REPEAT` frames per run, and the
  lowest median is kept. `CPUS=0,1` pins n threads to the first n processors listed. It writes
  the raw rows to `$CSV` (default `$WORK/times.csv`) and prints a table per thread count.

```sh
cd rattle && bazel build //examples/splats/demo
examples/splats/bench/tools/gate.sh                    # default mode, all scenes, 1/3/4 threads
examples/splats/bench/tools/gate.sh --cap synth_small  # capped mode
CPUS=0,1 THREADS="1 2" examples/splats/bench/tools/times.sh bicycle
```

**The oracle** (`$WORK/bin/oracle`, override with `ORACLE=`) is not in this repository, for the
licence reason given for `refsplat.cpp`, which it is built from. It is `reference/refsplat.cpp`
with four flags added, and otherwise unchanged:

- `--f32key`: sort by the f32 of the (double) depth, stably, as `fast` does, instead of by the
  depth itself.
- `--nostop`: never stop a pixel early, but keep the 3σ tile rectangle (without `--ideal`).
- `--cut9`: skip a splat at a pixel where q = −2·power ≥ 9, and ignore the 3σ rectangle (the
  test is `if (!ideal && !cut9)` around the rectangle); with `--cut9` the sort is by the f32
  key too.
- `--fastkey`: an experiment (keys cut to fewer bits); the gate does not use it.

The gate runs it as `oracle --double --ideal --f32key` for the default mode (every pixel with
α ≥ 1/255, no early stop) and `oracle --double --cut9 --nostop` for the capped mode. Build it as
`build.sh` builds `refsplat` (`g++ -O2 -std=c++17 -ffp-contract=off`).

## Systems

| system | what it is | threads | semantics vs Inria |
|---|---|---|---|
| **refsplat** | scalar port of the Inria forward pass; reference for all image errors | 1 | reference (float, `-ffp-contract=off`) |
| **fastsplat** | my hand-optimised baseline: OpenMP everywhere, AVX-512 16-lane raster (`fastsplat-avx2`: 8-lane) | 4 / 1 | same; differs only by FMA/`exp` rounding |
| **opensplat-cpu** | OpenSplat's CPU rasterizer (pierotofy/OpenSplat @2b90bb4, AGPL): global depth sort, then per-Gaussian scatter over its 3σ box in row bands, `std::thread`; preprocess ported to an OMP loop | 4 / 1 | alpha clamp 0.999, per-axis 3σ box (no tiles), sort by depth only, near cull added by adapter |
| **opensplat-torch** | the same OpenSplat code **unmodified**, linked against libtorch 2.16 (PyPI wheel), torch ops for projection and SH | 4 / 1 (pinned) | no near cull at all (as shipped); otherwise as above |
| **minkowski** | QuiteLiterallyConnor/Minkowski4CPP @f4ac612, `MinkowskiEngine/gaussian/gaussian_render.cpp` (PR #30 "fused multi-threaded CPU rasterizer", merged) **unmodified**, linked against libtorch: projection, culling and depth `argsort` as torch tensor ops, then a fused `at::parallel_for` per-tile scalar per-pixel loop | 4 / 1 (pinned) | pixel centre +0.5 (equivalent), cull z ≤ 0.01, opacity < 1/255 culled, square 3σ radius, floor-based tile rect, global depth sort |
| **dhruv-gsplat** | DhruvDS2/gsplat @80881e1: OpenMP, 16×16 tiles, per-tile `std::sort`, scalar glm blending, its own CMake Release build | 4 / 1 | pixel centre +0.5 convention (equivalent), cull z < 0.01, square 3σ radius from λ1 |

`opensplat-torch` vs `opensplat-cpu`:

- The rasterize stage is the same code with the same timing.
- The difference is torch's preprocess. ATen runs elementwise ops serially for small
  tensors and allocates per op, so preprocess costs 0.7–2.3 s for 1–2M Gaussians. The
  OMP port does it in about 60 ms.
- `opensplat-cpu` is therefore the stronger, more favourable reading of OpenSplat.

### Searched but not benchmarked

The GitHub repository and code search covered CPU, AVX/SIMD, OpenMP and software
rasterizers for 3DGS.

- **graphdeco-inria/diff-gaussian-rasterization**, **nerfstudio gsplat**, **LiteGS**,
  **FlashGS**: CUDA only. gsplat has a PyTorch reference implementation, which is far
  slower than OpenSplat.
- **kvsaiakhil/3dgs-cpp-cpu-renderer** ("FlashGS CPU") and **yangyonggit/MiniGSRenderer**
  (CPU path): single-threaded scalar tile loops, algorithmically the same as refsplat, so
  expect about refsplat speed.
- **thomasantony/splat** (Rust): renders quads through the single-threaded `euc` software
  rasterizer.
- **rsasaki0109/visloc-rs**: a Rust CPU 3DGS trainer. Its notes claim 37 ms forward raster
  at 4 vCPU/AVX2, for an unknown scene and resolution, but the renderer in `gsplat-core`
  is scalar. Not built: Rust workspace of 657 MB.
- **3dgs-warp-scratch** (NVIDIA Warp, CPU backend): Python, serial CPU kernels.
- **Mesa llvmpipe / lavapipe** running a GL or Vulkan splat viewer: not attempted. It
  needs a headless context plus a viewer with an offscreen path. Every viewer found sorts
  and draws instanced quads with fragment blending, which llvmpipe runs at roughly 8-wide
  JIT SIMD across 4 threads. This is the most plausible strong existing CPU path we did
  **not** measure.
- arXiv and Hugging Face are unreachable from here. CPU-specific papers with code
  elsewhere may exist.

**Conclusion.** The fastest existing CPU renderer we could build and run is OpenSplat's CPU
rasterizer. fastsplat beats it by about 4–9× at 4 threads and 5–7× at 1 thread on the real
scenes (and 13× / 6× on synth_big). **The bar the Rattle renderer has to beat is fastsplat.**

## Correctness

- **References.** All reference images in `$WORK/refs/<scene>_<cam>.ppm` are refsplat
  float renders. Logs with the single-thread scalar times are next to them.
- **fastsplat against refsplat.**
  - On the real scenes: max error 1–2 byte levels, at most a handful of pixels off by more
    than 1.
  - On synth_big: max 5–6 in about 10 pixels. Float vs double alone moves synth_big by 20
    levels, so this is within the inherent float noise (see `reference/SEMANTICS.md` §8).
- **The other systems** differ by 5–23 levels in tens to hundreds of pixels, because their
  semantics differ (alpha clamp, footprint shape, tie order, near cull). Their images are
  visually identical.
- **Not verified:**
  - refsplat has not been compared with the actual CUDA rasterizer. There is no GPU here,
    and installing the CUDA extension needs nvcc.
  - Its fidelity rests on reading the code and on self-consistency: float vs double, and
    three independent CPU implementations agree to within the stated errors.
  - The pixel-centre convention was derived from `ndc2Pix` and the projection matrix, and
    then confirmed by DhruvDS2's independent +0.5 convention producing the same images.

### Regression scenes (`tools/cex.py`)

Four one-Gaussian, 64 × 64 scenes, each tame, with the bytes that `picture (strict tolerance)`
allows at a few pixels, for plain's tolerance 1/1000000 and fast's 1/1000. The allowed bytes come
from an exact evaluator of the spec (`plain/NOTES.md`, "Conditioning").

```sh
bazel build //examples/splats/demo
python3 examples/splats/bench/tools/cex.py check bazel-bin/examples/splats/demo/demo plain
python3 examples/splats/bench/tools/cex.py check bazel-bin/examples/splats/demo/demo fast
```

Results on 2026-12-20 (branch `proof-plain`):

| scene | pixel | allowed (1e-6 / 1e-3) | plain as of merged-4 | plain, m exact | fast |
|---|---|---|---|---|---|
| tile | (48, 32) | 26–27 / 26–28 | 27 | 27 | 27 |
| eye | (31, 31) | 89–90 / 89–91 | 90 | 90 | **0** |
| needle | (34, 31), (34, 32) | 241–242 / 224–255 | **247** | 242 | 247 |
| loud | (33, 31) | 0 / 0 | **127** | 0 | **128** |

fast misses `eye` (its view direction is `μ − eye`, which is 0 there) and `loud` (the needle's
α error, 1.9·10⁻³, is above its tolerance; the colour 1156 and background −672 make it show in
the bytes).

## Formats

There are no deviations from the agreed `.splt`, `.cams` and PPM formats.

- Bytes are `lround(255*clamp(c,0,1))`, i.e. ties away from zero.
- PPM headers are `P6\n<w> <h>\n255\n`.
- Timing covers preprocess through the float image. It excludes the float→byte
  conversion, file IO and scene upload. Each renderer may convert the scene's layout (for
  example AoS→SoA) at load time, outside the timing. fastsplat does only that: no
  view-independent precomputation such as cov3D is cached.

Your pixel formula `(fx*tx/tz + cx - 0.5, fy*ty/tz + cy - 0.5)` **is correct**. Inria
computes `ndc2Pix(v,S) = ((v+1)*S - 1)/2` of the projected NDC coordinate. With its
symmetric projection matrix this is `fx*tx/tz + S/2 - 0.5`, up to the `+1e-7` in
`1/(w+1e-7)`. Inria cannot represent an off-centre principal point at all.

## Not done or not verified

- **No CUDA ground truth.** refsplat has not been compared with the real CUDA rasterizer,
  and none of the CPU numbers are compared with a GPU.
- **Mesa llvmpipe/lavapipe** was not attempted. It is the most plausible strong CPU path
  left unmeasured.
- **Standard Mip-NeRF 360 / Tanks&Temples / Deep Blending checkpoints are unreachable**
  (repo-sam.inria.fr and huggingface.co are blocked). The real scenes are SOG/SPZ assets
  quantised by their tools, and their cameras are synthetic orbits, not training views. See
  `SCENES.md`.
- **The benchmark is noisy** because the VM is shared. The final run covers cams 0 and 1 only
  (`--cams all` for all 4–5).
- **Minkowski4CPP's run lacks one row** (saint-germain-villas cam 1, 1 thread) and has no
  CSV.
- **kvsaiakhil FlashGS-CPU, MiniGSRenderer, thomasantony/splat, visloc-rs and Warp** were
  surveyed but not built.
