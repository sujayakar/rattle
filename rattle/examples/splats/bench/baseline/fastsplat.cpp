// fastsplat: a hand-optimised CPU 3D Gaussian splat renderer (the "competent C++" bar).
//
// Same image semantics as refsplat (Inria forward pass): 0.2 near cull, 1.3*tan(fov)
// Jacobian clamp, +0.3 dilation, 3-sigma radius + 16x16 tile rect, (tile, depth, index)
// order, alpha = min(0.99, o*exp(power)), 1/255 skip, T < 1e-4 stop.  Differences
// from refsplat are float rounding only (FMA contraction, a polynomial exp).
//
// Pipeline (OpenMP over all stages):
//   preprocess  cull, cov3D/cov2D, conic, Inria tile rect intersected with the exact
//               opacity-aware alpha>=1/255 bounding box (exact: skipped tiles could
//               not receive any contribution), SH colour for survivors, compaction.
//   sort        parallel LSD radix sort of (depth bits, index): stable, so ties keep
//               index order exactly as Inria's stable cub radix sort does.
//   binning     per-thread counting + prefix sums -> per-tile lists already in depth order.
//   raster      per tile: gather the tile's Gaussians into packed scratch; process the
//               16x16 tile in register blocks of NV SIMD vectors (AVX-512: 4 rows x 16
//               lanes, AVX2: 4 vectors of 8 = 2 rows); per-Gaussian y-extent skip; per
//               vector, skip exp+blend when no lane has power >= ln(1/(255 o)); per-lane
//               early termination; block exit when all lanes are done.  exp is a
//               polynomial clamped at -32 (denormal results cost ~100 cycles each).
//               FASTSPLAT_RASTER=row selects an alternative row-wise variant (state in L1,
//               Gaussians touch only their rows) -- it measured ~15-25% slower here.
//
// Usage: fastsplat scene.splt cams.cams CAM out.ppm [repeat]     (threads: OMP_NUM_THREADS)
#include <immintrin.h>
#include <omp.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "../common/splat_io.h"

using namespace splatio;

static const int TILE = 16;

// ----------------------------------------------------------------------------- SIMD
#if defined(__AVX512F__) && !defined(FASTSPLAT_FORCE_AVX2)
#define SIMD_NAME "avx512"
struct V {
  static const int W = 16;
  __m512 v;
  V() {}
  V(__m512 x) : v(x) {}
  static V set1(float f) { return _mm512_set1_ps(f); }
  static V load(const float* p) { return _mm512_loadu_ps(p); }
  static V iota(float base) {
    return _mm512_add_ps(_mm512_set1_ps(base),
                         _mm512_setr_ps(0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15));
  }
  void store(float* p) const { _mm512_storeu_ps(p, v); }
};
typedef __mmask16 M;
static inline V operator+(V a, V b) { return _mm512_add_ps(a.v, b.v); }
static inline V operator-(V a, V b) { return _mm512_sub_ps(a.v, b.v); }
static inline V operator*(V a, V b) { return _mm512_mul_ps(a.v, b.v); }
static inline V fmadd(V a, V b, V c) { return _mm512_fmadd_ps(a.v, b.v, c.v); }
static inline V vmin(V a, V b) { return _mm512_min_ps(a.v, b.v); }
static inline V vmax(V a, V b) { return _mm512_max_ps(a.v, b.v); }
static inline M cmp_le(V a, V b) { return _mm512_cmp_ps_mask(a.v, b.v, _CMP_LE_OQ); }
static inline M cmp_ge(V a, V b) { return _mm512_cmp_ps_mask(a.v, b.v, _CMP_GE_OQ); }
static inline M cmp_lt(V a, V b) { return _mm512_cmp_ps_mask(a.v, b.v, _CMP_LT_OQ); }
static inline M m_and(M a, M b) { return a & b; }
static inline M m_andnot(M a, M b) { return (M)(~a & b); }  // ~a & b
static inline bool m_any(M a) { return a != 0; }
static inline M m_all() { return (M)0xFFFF; }
static inline V select(M m, V a, V b) { return _mm512_mask_blend_ps(m, b.v, a.v); }  // m ? a : b
static inline V mask_fmadd(V acc, M m, V a, V b) {  // m ? acc + a*b : acc
  return _mm512_mask3_fmadd_ps(a.v, b.v, acc.v, m);
}
// exp(x) for x <= 0; x < -32 is clamped (result ~1e-14, never a denormal: denormals
// cost ~100 cycles each and far-from-centre lanes are the common case). ~2 ulp.
static inline V vexp(V x) {
  __m512 xx = _mm512_max_ps(x.v, _mm512_set1_ps(-32.0f));
  __m512 n = _mm512_roundscale_ps(_mm512_mul_ps(xx, _mm512_set1_ps(1.44269504088896341f)),
                                  _MM_FROUND_TO_NEAREST_INT | _MM_FROUND_NO_EXC);
  __m512 r = _mm512_fnmadd_ps(n, _mm512_set1_ps(0.693359375f), xx);
  r = _mm512_fnmadd_ps(n, _mm512_set1_ps(-2.12194440e-4f), r);
  __m512 p = _mm512_set1_ps(1.9875691500E-4f);
  p = _mm512_fmadd_ps(p, r, _mm512_set1_ps(1.3981999507E-3f));
  p = _mm512_fmadd_ps(p, r, _mm512_set1_ps(8.3334519073E-3f));
  p = _mm512_fmadd_ps(p, r, _mm512_set1_ps(4.1665795894E-2f));
  p = _mm512_fmadd_ps(p, r, _mm512_set1_ps(1.6666665459E-1f));
  p = _mm512_fmadd_ps(p, r, _mm512_set1_ps(5.0000001201E-1f));
  __m512 r2 = _mm512_mul_ps(r, r);
  p = _mm512_fmadd_ps(p, r2, _mm512_add_ps(r, _mm512_set1_ps(1.0f)));
  return _mm512_scalef_ps(p, n);
}
#else
#define SIMD_NAME "avx2"
struct V {
  static const int W = 8;
  __m256 v;
  V() {}
  V(__m256 x) : v(x) {}
  static V set1(float f) { return _mm256_set1_ps(f); }
  static V load(const float* p) { return _mm256_loadu_ps(p); }
  static V iota(float base) {
    return _mm256_add_ps(_mm256_set1_ps(base), _mm256_setr_ps(0, 1, 2, 3, 4, 5, 6, 7));
  }
  void store(float* p) const { _mm256_storeu_ps(p, v); }
};
typedef __m256 M;
static inline V operator+(V a, V b) { return _mm256_add_ps(a.v, b.v); }
static inline V operator-(V a, V b) { return _mm256_sub_ps(a.v, b.v); }
static inline V operator*(V a, V b) { return _mm256_mul_ps(a.v, b.v); }
static inline V fmadd(V a, V b, V c) { return _mm256_fmadd_ps(a.v, b.v, c.v); }
static inline V vmin(V a, V b) { return _mm256_min_ps(a.v, b.v); }
static inline V vmax(V a, V b) { return _mm256_max_ps(a.v, b.v); }
static inline M cmp_le(V a, V b) { return _mm256_cmp_ps(a.v, b.v, _CMP_LE_OQ); }
static inline M cmp_ge(V a, V b) { return _mm256_cmp_ps(a.v, b.v, _CMP_GE_OQ); }
static inline M cmp_lt(V a, V b) { return _mm256_cmp_ps(a.v, b.v, _CMP_LT_OQ); }
static inline M m_and(M a, M b) { return _mm256_and_ps(a, b); }
static inline M m_andnot(M a, M b) { return _mm256_andnot_ps(a, b); }
static inline bool m_any(M a) { return _mm256_movemask_ps(a) != 0; }
static inline M m_all() { return _mm256_castsi256_ps(_mm256_set1_epi32(-1)); }
static inline V select(M m, V a, V b) { return _mm256_blendv_ps(b.v, a.v, m); }
static inline V mask_fmadd(V acc, M m, V a, V b) {
  return _mm256_blendv_ps(acc.v, _mm256_fmadd_ps(a.v, b.v, acc.v), m);
}
static inline V vexp(V x) {
  __m256 xx = _mm256_max_ps(x.v, _mm256_set1_ps(-32.0f));
  __m256 n = _mm256_round_ps(_mm256_mul_ps(xx, _mm256_set1_ps(1.44269504088896341f)),
                             _MM_FROUND_TO_NEAREST_INT | _MM_FROUND_NO_EXC);
  __m256 r = _mm256_fnmadd_ps(n, _mm256_set1_ps(0.693359375f), xx);
  r = _mm256_fnmadd_ps(n, _mm256_set1_ps(-2.12194440e-4f), r);
  __m256 p = _mm256_set1_ps(1.9875691500E-4f);
  p = _mm256_fmadd_ps(p, r, _mm256_set1_ps(1.3981999507E-3f));
  p = _mm256_fmadd_ps(p, r, _mm256_set1_ps(8.3334519073E-3f));
  p = _mm256_fmadd_ps(p, r, _mm256_set1_ps(4.1665795894E-2f));
  p = _mm256_fmadd_ps(p, r, _mm256_set1_ps(1.6666665459E-1f));
  p = _mm256_fmadd_ps(p, r, _mm256_set1_ps(5.0000001201E-1f));
  __m256 r2 = _mm256_mul_ps(r, r);
  p = _mm256_fmadd_ps(p, r2, _mm256_add_ps(r, _mm256_set1_ps(1.0f)));
  __m256i e = _mm256_slli_epi32(_mm256_add_epi32(_mm256_cvtps_epi32(n), _mm256_set1_epi32(127)), 23);
  return _mm256_mul_ps(p, _mm256_castsi256_ps(e));
}
#endif

static const int NV = 4;                       // SIMD vectors per register block
static const int ROWS = NV * V::W / TILE;      // tile rows per block
static const int VPR = TILE / V::W;            // vectors per tile row
static_assert(ROWS >= 1 && TILE % ROWS == 0, "block shape");

// ----------------------------------------------------------------------------- scene
struct SoAScene {
  size_t n = 0;
  int deg = 0, k = 1;
  std::vector<float> px, py, pz, sx, sy, sz, qw, qx, qy, qz, op;
  std::vector<float> sh;  // n * k * 3
};

static SoAScene to_soa(const Scene& s) {
  SoAScene o;
  o.n = s.n; o.deg = (int)s.sh_degree; o.k = (int)s.k;
  auto rs = [&](std::vector<float>& v) { v.resize(s.n); };
  rs(o.px); rs(o.py); rs(o.pz); rs(o.sx); rs(o.sy); rs(o.sz);
  rs(o.qw); rs(o.qx); rs(o.qy); rs(o.qz); rs(o.op);
  for (size_t i = 0; i < s.n; i++) {
    o.px[i] = s.pos[3 * i]; o.py[i] = s.pos[3 * i + 1]; o.pz[i] = s.pos[3 * i + 2];
    o.sx[i] = s.scale[3 * i]; o.sy[i] = s.scale[3 * i + 1]; o.sz[i] = s.scale[3 * i + 2];
    o.qw[i] = s.rot[4 * i]; o.qx[i] = s.rot[4 * i + 1]; o.qy[i] = s.rot[4 * i + 2];
    o.qz[i] = s.rot[4 * i + 3]; o.op[i] = s.opacity[i];
  }
  o.sh = s.sh;
  return o;
}

// Per visible Gaussian, packed for the rasteriser.
struct Splat {
  float x, y;          // pixel centre
  float A, B, C;       // power = A dx^2 + B dx dy + C dy^2  (A=-a/2, B=-b, C=-c/2)
  float o;             // opacity
  float r, g, b;
  float ymin, ymax;    // pixel rows that can receive alpha >= 1/255
  float lnthr;         // ln(1/(255 o)) - 1e-3: lanes with power below this cannot reach 1/255
};

struct Frame {
  // preprocess outputs (size n)
  std::vector<uint32_t> keep;      // flags
  std::vector<Splat> spl;          // indexed by Gaussian id (only valid if keep)
  std::vector<float> depth;
  std::vector<uint16_t> rect;      // 4 per Gaussian: tx0, ty0, tx1, ty1
  // compacted
  std::vector<uint32_t> vis, vis_tmp, key, key_tmp;
  std::vector<uint32_t> tile_start, tile_list;
  std::vector<uint32_t> counts;    // per thread * tiles
};

// CUDA-style saturating float->int (truncate toward zero; NaN -> 0).
static inline int cuda_int(float x) {
  if (x != x) return 0;
  if (x >= 2147483647.f) return 2147483647;
  if (x <= -2147483648.f) return -2147483647 - 1;
  return (int)x;
}

// SH basis (Inria computeColorFromSH ordering/signs), evaluated once per Gaussian.
static inline void sh_basis(int deg, float x, float y, float z, float* b) {
  b[0] = 0.28209479177387814f;
  if (deg < 1) return;
  const float C1 = 0.4886025119029199f;
  b[1] = -C1 * y; b[2] = C1 * z; b[3] = -C1 * x;
  if (deg < 2) return;
  const float xx = x * x, yy = y * y, zz = z * z, xy = x * y, yz = y * z, xz = x * z;
  b[4] = 1.0925484305920792f * xy; b[5] = -1.0925484305920792f * yz;
  b[6] = 0.31539156525252005f * (2.f * zz - xx - yy); b[7] = -1.0925484305920792f * xz;
  b[8] = 0.5462742152960396f * (xx - yy);
  if (deg < 3) return;
  b[9] = -0.5900435899266435f * y * (3.f * xx - yy); b[10] = 2.890611442640554f * xy * z;
  b[11] = -0.4570457994644658f * y * (4.f * zz - xx - yy);
  b[12] = 0.3731763325901154f * z * (2.f * zz - 3.f * xx - 3.f * yy);
  b[13] = -0.4570457994644658f * x * (4.f * zz - xx - yy);
  b[14] = 1.445305721320277f * z * (xx - yy); b[15] = -0.5900435899266435f * x * (xx - 3.f * yy);
}

static void render(const SoAScene& S, const Camera& cam, Frame& F, std::vector<float>& img,
                   StageTimer& tm) {
  const int W = (int)cam.width, H = (int)cam.height;
  const int gx = (W + TILE - 1) / TILE, gy = (H + TILE - 1) / TILE, ntiles = gx * gy;
  const size_t n = S.n;
  const int nthreads = omp_get_max_threads();
  const float* vm = cam.view;
  const float fx = cam.fx, fy = cam.fy;
  const float limx = 1.3f * (W / (2.f * fx)), limy = 1.3f * (H / (2.f * fy));
  float campos[3];
  for (int j = 0; j < 3; j++)
    campos[j] = -(vm[0 * 4 + j] * vm[3] + vm[1 * 4 + j] * vm[7] + vm[2 * 4 + j] * vm[11]);

  double t0 = now_ms();
  F.keep.resize(n); F.spl.resize(n); F.depth.resize(n); F.rect.resize(4 * n);
  // ---------------------------------------------------------------- preprocess
#pragma omp parallel for schedule(static, 4096)
  for (size_t i = 0; i < n; i++) {
    F.keep[i] = 0;
    const float X = S.px[i], Y = S.py[i], Z = S.pz[i];
    const float tx = vm[0] * X + vm[1] * Y + vm[2] * Z + vm[3];
    const float ty = vm[4] * X + vm[5] * Y + vm[6] * Z + vm[7];
    const float tz = vm[8] * X + vm[9] * Y + vm[10] * Z + vm[11];
    if (tz <= 0.2f) continue;
    const float o = S.op[i];
    if (!(o * 255.f >= 1.f)) continue;  // can never reach alpha >= 1/255
    // cov3D = R S^2 R^T
    const float r = S.qw[i], x = S.qx[i], y = S.qy[i], z = S.qz[i];
    const float R00 = 1.f - 2.f * (y * y + z * z), R01 = 2.f * (x * y - r * z), R02 = 2.f * (x * z + r * y);
    const float R10 = 2.f * (x * y + r * z), R11 = 1.f - 2.f * (x * x + z * z), R12 = 2.f * (y * z - r * x);
    const float R20 = 2.f * (x * z - r * y), R21 = 2.f * (y * z + r * x), R22 = 1.f - 2.f * (x * x + y * y);
    const float s0 = S.sx[i], s1 = S.sy[i], s2 = S.sz[i];
    // M = R * diag(s): columns scaled
    const float M00 = R00 * s0, M01 = R01 * s1, M02 = R02 * s2;
    const float M10 = R10 * s0, M11 = R11 * s1, M12 = R12 * s2;
    const float M20 = R20 * s0, M21 = R21 * s1, M22 = R22 * s2;
    // T = J * Wv,  J = [[fx/tz,0,-fx*txc/tz^2],[0,fy/tz,-fy*tyc/tz^2]]
    const float txc = std::min(limx, std::max(-limx, tx / tz)) * tz;
    const float tyc = std::min(limy, std::max(-limy, ty / tz)) * tz;
    const float iz = 1.f / tz;
    const float j00 = fx * iz, j02 = -(fx * txc) * iz * iz;
    const float j11 = fy * iz, j12 = -(fy * tyc) * iz * iz;
    const float T00 = j00 * vm[0] + j02 * vm[8], T01 = j00 * vm[1] + j02 * vm[9], T02 = j00 * vm[2] + j02 * vm[10];
    const float T10 = j11 * vm[4] + j12 * vm[8], T11 = j11 * vm[5] + j12 * vm[9], T12 = j11 * vm[6] + j12 * vm[10];
    // U = T * M (2x3); cov2D = U U^T
    const float U00 = T00 * M00 + T01 * M10 + T02 * M20;
    const float U01 = T00 * M01 + T01 * M11 + T02 * M21;
    const float U02 = T00 * M02 + T01 * M12 + T02 * M22;
    const float U10 = T10 * M00 + T11 * M10 + T12 * M20;
    const float U11 = T10 * M01 + T11 * M11 + T12 * M21;
    const float U12 = T10 * M02 + T11 * M12 + T12 * M22;
    const float cxx = U00 * U00 + U01 * U01 + U02 * U02 + 0.3f;
    const float cxy = U00 * U10 + U01 * U11 + U02 * U12;
    const float cyy = U10 * U10 + U11 * U11 + U12 * U12 + 0.3f;
    const float det = cxx * cyy - cxy * cxy;
    if (det == 0.f) continue;
    const float idet = 1.f / det;
    const float px = fx * tx * iz + cam.cx - 0.5f;
    const float py = fy * ty * iz + cam.cy - 0.5f;
    // Inria 3-sigma radius and tile rect
    const float mid = 0.5f * (cxx + cyy);
    const float disc = std::sqrt(std::max(0.1f, mid * mid - det));
    const float rad = std::ceil(3.f * std::sqrt(std::max(mid + disc, mid - disc)));
    const float radi = (float)cuda_int(rad);
    int rx0 = std::min(gx, std::max(0, cuda_int((px - radi) / TILE)));
    int ry0 = std::min(gy, std::max(0, cuda_int((py - radi) / TILE)));
    int rx1 = std::min(gx, std::max(0, cuda_int((px + radi + TILE - 1) / TILE)));
    int ry1 = std::min(gy, std::max(0, cuda_int((py + radi + TILE - 1) / TILE)));
    // exact opacity-aware support (alpha >= 1/255) with 1px slack
    const float K = 2.f * std::log(255.f * o);
    const float hx = std::sqrt(K * cxx) + 1.f, hy = std::sqrt(K * cyy) + 1.f;
    rx0 = std::max(rx0, cuda_int(std::floor((px - hx) / TILE)));
    rx1 = std::min(rx1 - 1, cuda_int(std::floor((px + hx) / TILE))) + 1;
    ry0 = std::max(ry0, cuda_int(std::floor((py - hy) / TILE)));
    ry1 = std::min(ry1 - 1, cuda_int(std::floor((py + hy) / TILE))) + 1;
    if (rx1 <= rx0 || ry1 <= ry0) continue;
    Splat& s = F.spl[i];
    s.x = px; s.y = py;
    s.A = -0.5f * (cyy * idet); s.B = -(-cxy * idet); s.C = -0.5f * (cxx * idet);
    s.o = o;
    s.ymin = py - hy; s.ymax = py + hy;
    s.lnthr = -std::log(255.f * o) - 1e-3f;
    float d[3] = {X - campos[0], Y - campos[1], Z - campos[2]};
    float il = 1.f / std::sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
    const float* sh = &S.sh[i * S.k * 3];
    float basis[16];
    sh_basis(S.deg, d[0] * il, d[1] * il, d[2] * il, basis);
    float cr = 0.f, cg = 0.f, cb = 0.f;
    for (int k = 0; k < S.k; k++) {
      cr += basis[k] * sh[3 * k]; cg += basis[k] * sh[3 * k + 1]; cb += basis[k] * sh[3 * k + 2];
    }
    s.r = std::max(cr + 0.5f, 0.f); s.g = std::max(cg + 0.5f, 0.f); s.b = std::max(cb + 0.5f, 0.f);
    F.depth[i] = tz;
    F.rect[4 * i] = rx0; F.rect[4 * i + 1] = ry0; F.rect[4 * i + 2] = rx1; F.rect[4 * i + 3] = ry1;
    F.keep[i] = 1;
  }
  // compaction (keeps index order)
  const int nchunks = nthreads;
  std::vector<size_t> coff(nchunks + 1, 0);
#pragma omp parallel num_threads(nchunks)
  {
    int t = omp_get_thread_num();
    size_t b = n * t / nchunks, e = n * (t + 1) / nchunks, c = 0;
    for (size_t i = b; i < e; i++) c += F.keep[i];
    coff[t + 1] = c;
#pragma omp barrier
#pragma omp single
    for (int k = 0; k < nchunks; k++) coff[k + 1] += coff[k];
  }
  const size_t nv = coff[nchunks];
  F.vis.resize(nv); F.vis_tmp.resize(nv); F.key.resize(nv); F.key_tmp.resize(nv);
#pragma omp parallel num_threads(nchunks)
  {
    int t = omp_get_thread_num();
    size_t b = n * t / nchunks, e = n * (t + 1) / nchunks, w = coff[t];
    for (size_t i = b; i < e; i++)
      if (F.keep[i]) {
        F.vis[w] = (uint32_t)i;
        uint32_t k; std::memcpy(&k, &F.depth[i], 4);  // positive floats: bits are monotone
        F.key[w] = k;
        w++;
      }
  }
  double t1 = now_ms();

  // ---------------------------------------------------------------- sort (LSD radix, 4x8 bits)
  {
    uint32_t *ks = F.key.data(), *kd = F.key_tmp.data(), *vs = F.vis.data(), *vd = F.vis_tmp.data();
    std::vector<uint32_t> hist((size_t)nthreads * 256);
    for (int pass = 0; pass < 4; pass++) {
      const int sh = pass * 8;
#pragma omp parallel num_threads(nthreads)
      {
        int t = omp_get_thread_num();
        size_t b = nv * t / nthreads, e = nv * (t + 1) / nthreads;
        uint32_t* h = &hist[(size_t)t * 256];
        std::fill(h, h + 256, 0);
        for (size_t i = b; i < e; i++) h[(ks[i] >> sh) & 255]++;
#pragma omp barrier
#pragma omp single
        {
          uint32_t sum = 0;
          for (int d = 0; d < 256; d++)
            for (int tt = 0; tt < nthreads; tt++) {
              uint32_t c = hist[(size_t)tt * 256 + d];
              hist[(size_t)tt * 256 + d] = sum;
              sum += c;
            }
        }
        for (size_t i = b; i < e; i++) {
          uint32_t pos = h[(ks[i] >> sh) & 255]++;
          kd[pos] = ks[i];
          vd[pos] = vs[i];
        }
      }
      std::swap(ks, kd); std::swap(vs, vd);
    }
    // after 4 passes the result is back in key/vis
  }
  double t2 = now_ms();

  // ---------------------------------------------------------------- binning
  F.counts.assign((size_t)nthreads * ntiles, 0);
  F.tile_start.assign(ntiles + 1, 0);
  size_t total = 0;
#pragma omp parallel num_threads(nthreads)
  {
    int t = omp_get_thread_num();
    size_t b = nv * t / nthreads, e = nv * (t + 1) / nthreads;
    uint32_t* cnt = &F.counts[(size_t)t * ntiles];
    for (size_t j = b; j < e; j++) {
      const uint16_t* r = &F.rect[4 * (size_t)F.vis[j]];
      for (int y = r[1]; y < r[3]; y++)
        for (int x = r[0]; x < r[2]; x++) cnt[y * gx + x]++;
    }
#pragma omp barrier
#pragma omp single
    {
      uint32_t sum = 0;
      for (int tile = 0; tile < ntiles; tile++) {
        F.tile_start[tile] = sum;
        for (int tt = 0; tt < nthreads; tt++) {
          uint32_t c = F.counts[(size_t)tt * ntiles + tile];
          F.counts[(size_t)tt * ntiles + tile] = sum;
          sum += c;
        }
      }
      F.tile_start[ntiles] = sum;
      total = sum;
      F.tile_list.resize(sum);
    }
    for (size_t j = b; j < e; j++) {
      uint32_t id = F.vis[j];
      const uint16_t* r = &F.rect[4 * (size_t)id];
      for (int y = r[1]; y < r[3]; y++)
        for (int x = r[0]; x < r[2]; x++) F.tile_list[cnt[y * gx + x]++] = id;
    }
  }
  double t3 = now_ms();

  // ---------------------------------------------------------------- raster
  img.resize((size_t)W * H * 3);
  static const bool row_mode = std::getenv("FASTSPLAT_RASTER") &&
                                std::string(std::getenv("FASTSPLAT_RASTER")) == "row";
  const float bg0 = cam.bg[0], bg1 = cam.bg[1], bg2 = cam.bg[2];
#pragma omp parallel num_threads(nthreads)
  {
    std::vector<Splat> scratch;
#pragma omp for schedule(dynamic, 1)
    for (int tile = 0; tile < ntiles; tile++) {
      const int tx = tile % gx, ty = tile / gx;
      const uint32_t b = F.tile_start[tile], e = F.tile_start[tile + 1];
      const int cnt = (int)(e - b);
      if ((int)scratch.size() < cnt) scratch.resize(cnt);
      for (int j = 0; j < cnt; j++) scratch[j] = F.spl[F.tile_list[b + j]];
      const Splat* sp = scratch.data();
      const float x0 = (float)(tx * TILE);
      V lanex[VPR];
      for (int v = 0; v < VPR; v++) lanex[v] = V::iota(x0 + v * V::W);
      if (row_mode) {
        // Row-wise: the tile's state lives in L1 (4 x 16x16 floats); each Gaussian only
        // touches the rows its alpha>=1/255 support overlaps.
        alignas(64) float sT[TILE * TILE], sR[TILE * TILE], sG[TILE * TILE], sB[TILE * TILE];
        M act[TILE * VPR];
        const int y0 = ty * TILE;
        const int nrows = std::min(TILE, H - y0);
        int live = nrows * VPR;
        for (int k = 0; k < TILE * TILE; k++) { sT[k] = 1.f; sR[k] = sG[k] = sB[k] = 0.f; }
        for (int k = 0; k < TILE * VPR; k++) act[k] = k < nrows * VPR ? m_all() : m_andnot(m_all(), m_all());
        const float fy0 = (float)y0;
        for (int j = 0; j < cnt && live > 0; j++) {
          const Splat& s = sp[j];
          const float lo = std::max(0.f, std::ceil(s.ymin - fy0));
          const float hi = std::min((float)(nrows - 1), std::floor(s.ymax - fy0));
          if (lo > hi) continue;
          const V A = V::set1(s.A), O = V::set1(s.o), gxv = V::set1(s.x);
          const V cr = V::set1(s.r), cg = V::set1(s.g), cb = V::set1(s.b);
          for (int rr = (int)lo; rr <= (int)hi; rr++) {
            const float dy = s.y - (fy0 + rr);
            const V bdy = V::set1(s.B * dy), cdy = V::set1(s.C * dy * dy);
            for (int vv = 0; vv < VPR; vv++) {
              const int k = rr * VPR + vv;
              if (!m_any(act[k])) continue;
              float* pT = sT + rr * TILE + vv * V::W;
              float* pR = sR + rr * TILE + vv * V::W;
              float* pG = sG + rr * TILE + vv * V::W;
              float* pB = sB + rr * TILE + vv * V::W;
              const V dx = gxv - lanex[vv];
              const V pw = fmadd(fmadd(A, dx, bdy), dx, cdy);
              M m = m_and(act[k], cmp_le(pw, V::set1(0.f)));
              const V alpha = vmin(V::set1(0.99f), O * vexp(pw));
              m = m_and(m, cmp_ge(alpha, V::set1(1.f / 255.f)));
              if (!m_any(m)) continue;
              const V T = V::load(pT);
              const V tT = T * (V::set1(1.f) - alpha);
              const M done = m_and(m, cmp_lt(tT, V::set1(0.0001f)));
              act[k] = m_andnot(done, act[k]);
              m = m_andnot(done, m);
              const V w = alpha * T;
              mask_fmadd(V::load(pR), m, cr, w).store(pR);
              mask_fmadd(V::load(pG), m, cg, w).store(pG);
              mask_fmadd(V::load(pB), m, cb, w).store(pB);
              select(m, tT, T).store(pT);
              if (!m_any(act[k])) live--;
            }
          }
        }
        for (int rr = 0; rr < nrows; rr++)
          for (int l = 0; l < TILE; l++) {
            const int px = tx * TILE + l;
            if (px >= W) break;
            const int k = rr * TILE + l;
            float* o = &img[((size_t)(y0 + rr) * W + px) * 3];
            o[0] = sR[k] + sT[k] * bg0;
            o[1] = sG[k] + sT[k] * bg1;
            o[2] = sB[k] + sT[k] * bg2;
          }
        continue;
      }
      for (int row0 = ty * TILE; row0 < ty * TILE + TILE; row0 += ROWS) {
        if (row0 >= H) break;
        V T[NV], Cr[NV], Cg[NV], Cb[NV];
        M act[NV];
        for (int k = 0; k < NV; k++) {
          T[k] = V::set1(1.f); Cr[k] = V::set1(0.f); Cg[k] = V::set1(0.f); Cb[k] = V::set1(0.f);
          act[k] = m_all();
        }
        const float rlo = (float)row0, rhi = (float)(row0 + ROWS - 1);
        for (int j = 0; j < cnt; j++) {
          const Splat& s = sp[j];
          if (s.ymax < rlo || s.ymin > rhi) continue;
          const V A = V::set1(s.A), Bv = V::set1(s.B), Cc = V::set1(s.C), O = V::set1(s.o);
          const V gxv = V::set1(s.x);
          const V cr = V::set1(s.r), cg = V::set1(s.g), cb = V::set1(s.b);
          const V thr = V::set1(s.lnthr);
          bool any = false;
          for (int k = 0; k < NV; k++) {
            const int rr = k / VPR, vv = k % VPR;
            const float dy = s.y - (float)(row0 + rr);
            const V dx = gxv - lanex[vv];
            // power = A dx^2 + (B dy) dx + C dy^2
            const V pw = fmadd(fmadd(A, dx, V::set1(s.B * dy)), dx, V::set1(s.C * dy * dy));
            M m = m_and(act[k], cmp_ge(pw, thr));
            if (!m_any(m)) { any |= m_any(act[k]); continue; }  // whole vector below 1/255
            m = m_and(m, cmp_le(pw, V::set1(0.f)));
            const V alpha = vmin(V::set1(0.99f), O * vexp(pw));
            m = m_and(m, cmp_ge(alpha, V::set1(1.f / 255.f)));
            const V tT = T[k] * (V::set1(1.f) - alpha);
            const M done = m_and(m, cmp_lt(tT, V::set1(0.0001f)));
            act[k] = m_andnot(done, act[k]);
            m = m_andnot(done, m);
            const V w = alpha * T[k];
            Cr[k] = mask_fmadd(Cr[k], m, cr, w);
            Cg[k] = mask_fmadd(Cg[k], m, cg, w);
            Cb[k] = mask_fmadd(Cb[k], m, cb, w);
            T[k] = select(m, tT, T[k]);
            any |= m_any(act[k]);
            (void)Bv; (void)Cc;
          }
          if (!any) break;
        }
        // write out
        for (int k = 0; k < NV; k++) {
          const int rr = k / VPR, vv = k % VPR;
          const int py = row0 + rr;
          if (py >= H) continue;
          alignas(64) float tr[V::W], rr_[V::W], gg[V::W], bb[V::W];
          T[k].store(tr); Cr[k].store(rr_); Cg[k].store(gg); Cb[k].store(bb);
          for (int l = 0; l < V::W; l++) {
            const int px = tx * TILE + vv * V::W + l;
            if (px >= W) break;
            float* o = &img[((size_t)py * W + px) * 3];
            o[0] = rr_[l] + tr[l] * bg0;
            o[1] = gg[l] + tr[l] * bg1;
            o[2] = bb[l] + tr[l] * bg2;
          }
        }
      }
    }
  }
  double t4 = now_ms();
  tm.add("preprocess", t1 - t0);
  tm.add("sort", t2 - t1);
  tm.add("binning", t3 - t2);
  tm.add("raster", t4 - t3);
  tm.add("total", t4 - t0);
  tm.add("#visible", (double)nv);
  tm.add("#pairs", (double)total);
}

int main(int argc, char** argv) {
  if (argc < 5) {
    std::fprintf(stderr, "usage: %s scene.splt cams.cams CAM out.ppm [repeat]\n", argv[0]);
    return 2;
  }
  Scene s = load_splt(argv[1]);
  std::vector<Camera> cams = load_cams(argv[2]);
  int ci = std::atoi(argv[3]);
  if (ci < 0 || ci >= (int)cams.size()) die("camera index out of range");
  int repeat = argc > 5 ? std::max(1, std::atoi(argv[5])) : 1;
  SoAScene S = to_soa(s);
  Frame F;
  std::vector<float> img;
  StageTimer tm;
  for (int r = 0; r < repeat; r++) render(S, cams[ci], F, img, tm);
  tm.report("fastsplat-" SIMD_NAME, omp_get_max_threads());
  std::vector<uint8_t> bytes(img.size());
  for (size_t i = 0; i < img.size(); i++) bytes[i] = to_byte(img[i]);
  write_ppm(argv[4], cams[ci].width, cams[ci].height, bytes);
  return 0;
}
