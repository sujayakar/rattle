// Minkowski4CPP (github.com/QuiteLiterallyConnor/Minkowski4CPP, merged PR #30 "fused multi-threaded CPU
// rasterizer"): MinkowskiEngine/gaussian/gaussian_render.cpp, built unmodified against
// libtorch (PyPI torch wheel).  Mirrors gaussian::render(GaussianModel, ...):
// directions = normalize(xyz - campos); colors = eval_sh_color(deg, sh, dirs);
// render_gaussians(xyz, rot, scales, opacities, colors, camera, options) with
// use_cpu_kernels = true (its fused at::parallel_for tile rasterizer).
// Scene upload to tensors is untimed.  Threads: torch intra-op threads = THREADS env.
#include <torch/torch.h>

#include "gaussian/gaussian_render.hpp"
#include "gaussian/gaussian_sh.hpp"

#include "../../common/splat_io.h"

using namespace splatio;
namespace mg = minkowski::gaussian;

int main(int argc, char** argv) {
  if (argc < 5) { std::fprintf(stderr, "usage: %s scene.splt cams.cams CAM out.ppm [repeat]\n", argv[0]); return 2; }
  int threads = std::getenv("THREADS") ? std::atoi(std::getenv("THREADS")) : 4;
  torch::set_num_threads(threads);
  torch::NoGradGuard ng;
  Scene s = load_splt(argv[1]);
  auto cams = load_cams(argv[2]);
  const Camera& c = cams.at(std::atoi(argv[3]));
  int repeat = argc > 5 ? std::max(1, std::atoi(argv[5])) : 1;
  const int64_t N = (int64_t)s.n, K = (int64_t)s.k;
  auto f32 = torch::TensorOptions().dtype(torch::kFloat32);
  at::Tensor xyz = torch::from_blob(s.pos.data(), {N, 3}, f32).clone();
  at::Tensor scales = torch::from_blob(s.scale.data(), {N, 3}, f32).clone();
  at::Tensor rots = torch::from_blob(s.rot.data(), {N, 4}, f32).clone();
  at::Tensor opac = torch::from_blob(s.opacity.data(), {N}, f32).clone();
  at::Tensor sh = torch::from_blob(s.sh.data(), {N, K, 3}, f32).clone();
  at::Tensor w2c = torch::eye(4);
  for (int r = 0; r < 3; r++) for (int k = 0; k < 4; k++) w2c.index_put_({r, k}, c.view[4 * r + k]);
  mg::Camera cam;
  cam.width = c.width; cam.height = c.height;
  cam.fx = c.fx; cam.fy = c.fy; cam.cx = c.cx; cam.cy = c.cy;
  cam.world_to_camera = w2c;
  mg::RenderOptions opt;
  opt.background = torch::tensor({c.bg[0], c.bg[1], c.bg[2]});
  opt.use_cpu_kernels = true;
  const int degree = (int)s.sh_degree;
  const at::Tensor campos = cam.position();
  StageTimer tm;
  at::Tensor img;
  for (int rep = 0; rep < repeat; rep++) {
    double t0 = now_ms();
    auto dirs = xyz - campos;
    dirs = dirs / dirs.norm(2, {1}, true).clamp_min(1e-12);
    at::Tensor colors = mg::eval_sh_color(degree, sh, dirs);
    double t1 = now_ms();
    mg::RenderOutput out = mg::render_gaussians(xyz, rots, scales, opac, colors, cam, opt);
    img = out.image.contiguous();
    double t2 = now_ms();
    tm.add("sh", t1 - t0);
    tm.add("project+raster", t2 - t1);
    tm.add("total", t2 - t0);
  }
  tm.report("minkowski", threads);
  const float* pi = img.data_ptr<float>();
  std::vector<uint8_t> bytes((size_t)c.width * c.height * 3);
  for (size_t i = 0; i < bytes.size(); i++) bytes[i] = to_byte(pi[i]);
  write_ppm(argv[4], c.width, c.height, bytes);
  return 0;
}
