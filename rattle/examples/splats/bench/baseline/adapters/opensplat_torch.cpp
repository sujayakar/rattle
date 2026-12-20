// OpenSplat CPU forward, built from OpenSplat's own rasterizer/gsplat-cpu/gsplat_cpu.cpp
// against libtorch (the PyPI torch wheel's libtorch).  Calls exactly what Model::forward
// does on the CPU (model.cpp:117-215): project_gaussians_forward_tensor_cpu,
// compute_sh_forward_tensor_cpu, clamp_min(rgb + 0.5, 0), rasterize_forward_tensor_cpu.
// The scene is uploaded to tensors once (not timed).  Threads: torch intra-op threads =
// THREADS env; OpenSplat's raster uses std::thread::hardware_concurrency() internally and
// cannot be limited -- run under `taskset -c 0` for the 1-thread number.
// OpenSplat has no near-plane cull on CPU, so Gaussians behind the camera can leave artefacts.
#include <torch/torch.h>

#include "../../common/splat_io.h"
#include "bindings.h"

using namespace splatio;
using torch::indexing::Slice;
using torch::indexing::None;

torch::Tensor compute_sh_forward_tensor_cpu(const int num_points, const int degree,
                                            const int degrees_to_use,
                                            const torch::Tensor& viewdirs,
                                            const torch::Tensor& coeffs);

static torch::Tensor projectionMatrix(float zNear, float zFar, float fovX, float fovY) {
  float t = zNear * std::tan(0.5f * fovY), b = -t, r = zNear * std::tan(0.5f * fovX), l = -r;
  return torch::tensor({{2.0f * zNear / (r - l), 0.0f, (r + l) / (r - l), 0.0f},
                        {0.0f, 2 * zNear / (t - b), (t + b) / (t - b), 0.0f},
                        {0.0f, 0.0f, (zFar + zNear) / (zFar - zNear), -1.0f * zFar * zNear / (zFar - zNear)},
                        {0.0f, 0.0f, 1.0f, 0.0f}});
}

int main(int argc, char** argv) {
  if (argc < 5) { std::fprintf(stderr, "usage: %s scene.splt cams.cams CAM out.ppm [repeat]\n", argv[0]); return 2; }
  int threads = std::getenv("THREADS") ? std::atoi(std::getenv("THREADS")) : 4;
  torch::set_num_threads(threads);
  torch::NoGradGuard ng;
  Scene s = load_splt(argv[1]);
  auto cams = load_cams(argv[2]);
  const Camera& c = cams.at(std::atoi(argv[3]));
  int repeat = argc > 5 ? std::max(1, std::atoi(argv[5])) : 1;
  const int N = (int)s.n, K = (int)s.k, W = c.width, H = c.height;
  auto f32 = torch::TensorOptions().dtype(torch::kFloat32);
  torch::Tensor means = torch::from_blob(s.pos.data(), {N, 3}, f32).clone();
  torch::Tensor scales = torch::from_blob(s.scale.data(), {N, 3}, f32).clone();
  torch::Tensor quats = torch::from_blob(s.rot.data(), {N, 4}, f32).clone();
  torch::Tensor opac = torch::from_blob(s.opacity.data(), {N, 1}, f32).clone();
  torch::Tensor colors = torch::from_blob(s.sh.data(), {N, K, 3}, f32).clone();
  torch::Tensor viewMat = torch::eye(4);
  for (int r = 0; r < 3; r++) for (int k = 0; k < 4; k++) viewMat.index_put_({r, k}, c.view[4 * r + k]);
  float fovX = 2.0f * std::atan(W / (2.0f * c.fx)), fovY = 2.0f * std::atan(H / (2.0f * c.fy));
  torch::Tensor projMat = projectionMatrix(0.001f, 1000.0f, fovX, fovY);
  torch::Tensor fullProj = torch::matmul(projMat, viewMat);
  torch::Tensor Rw = viewMat.index({Slice(None, 3), Slice(None, 3)});
  torch::Tensor campos = -torch::matmul(Rw.transpose(0, 1), viewMat.index({Slice(None, 3), 3}));
  torch::Tensor bg = torch::tensor({c.bg[0], c.bg[1], c.bg[2]});
  int degree = (int)s.sh_degree;
  StageTimer tm;
  torch::Tensor img;
  for (int rep = 0; rep < repeat; rep++) {
    double t0 = now_ms();
    torch::Tensor q = quats / quats.norm(2, {-1}, true);
    auto p = project_gaussians_forward_tensor_cpu(N, means, scales, 1.0f, q, viewMat, fullProj,
                                                  c.fx, c.fy, c.cx, c.cy, H, W, 0.01f);
    torch::Tensor xys = std::get<0>(p), conics = std::get<2>(p), cov2d = std::get<3>(p),
                  camDepths = std::get<4>(p);
    torch::Tensor viewDirs = means - campos;
    viewDirs = viewDirs / viewDirs.norm(2, {-1}, true);
    torch::Tensor rgbs = compute_sh_forward_tensor_cpu(N, degree, degree, viewDirs, colors);
    rgbs = torch::clamp_min(rgbs + 0.5f, 0.0f);
    double t1 = now_ms();
    auto r = rasterize_forward_tensor_cpu(W, H, xys, conics, rgbs, opac, bg, cov2d, camDepths);
    img = std::get<0>(r);
    delete[] std::get<2>(r);  // px2gid (backward bookkeeping), freed outside... still timed below
    double t2 = now_ms();
    tm.add("preprocess", t1 - t0);
    tm.add("sort+raster", t2 - t1);
    tm.add("total", t2 - t0);
  }
  tm.report("opensplat-torch", threads);
  img = img.contiguous();
  const float* pi = img.data_ptr<float>();
  std::vector<uint8_t> bytes((size_t)W * H * 3);
  for (size_t i = 0; i < bytes.size(); i++) bytes[i] = to_byte(pi[i]);
  write_ppm(argv[4], W, H, bytes);
  return 0;
}
