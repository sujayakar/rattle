// Adapter: DhruvDS2/gsplat (CPU, OpenMP, 16x16 tiles) on the benchmark's .splt/.cams.
// Calls gs::render() exactly as its gs_render app does; times only that call
// (its own stats give project / bin / blend).  Build: see ../../run_bench.sh (build_all).
#include <omp.h>

#include <glm/glm.hpp>

#include "../../common/splat_io.h"
#include "gs/renderer.h"

using namespace splatio;

int main(int argc, char** argv) {
  if (argc < 5) { std::fprintf(stderr, "usage: %s scene.splt cams.cams CAM out.ppm [repeat]\n", argv[0]); return 2; }
  Scene s = load_splt(argv[1]);
  auto cams = load_cams(argv[2]);
  int ci = std::atoi(argv[3]);
  int repeat = argc > 5 ? std::max(1, std::atoi(argv[5])) : 1;
  const Camera& c = cams.at(ci);
  if (std::fabs(c.cx - c.width / 2.0f) > 1e-3f || std::fabs(c.cy - c.height / 2.0f) > 1e-3f)
    die("dhruv adapter: principal point must be centred");
  gs::Scene gsc;
  gsc.shDegree = (int)s.sh_degree;
  gsc.gaussians.resize(s.n);
  for (size_t i = 0; i < s.n; i++) {
    gs::Gaussian& g = gsc.gaussians[i];
    g.position = glm::vec3(s.pos[3 * i], s.pos[3 * i + 1], s.pos[3 * i + 2]);
    g.scale = glm::vec3(s.scale[3 * i], s.scale[3 * i + 1], s.scale[3 * i + 2]);
    g.rotation = glm::quat(s.rot[4 * i], s.rot[4 * i + 1], s.rot[4 * i + 2], s.rot[4 * i + 3]);
    g.opacity = s.opacity[i];
    for (uint32_t k = 0; k < s.k; k++)
      g.sh[k] = glm::vec3(s.sh[(i * s.k + k) * 3], s.sh[(i * s.k + k) * 3 + 1], s.sh[(i * s.k + k) * 3 + 2]);
  }
  // world->camera [R|t] -> centre = -R^T t, camera-to-world = R^T (glm is column-major:
  // column j of R^T is row j of R).
  const float* v = c.view;
  glm::mat3 c2w(v[0], v[1], v[2], v[4], v[5], v[6], v[8], v[9], v[10]);
  glm::vec3 t(v[3], v[7], v[11]);
  glm::vec3 centre = -(c2w * t);
  gs::Camera cam = gs::Camera::fromCalibratedPose(centre, c2w, c.width, c.height, c.fx, c.fy);
  gs::RenderOptions opt;
  opt.shDegree = (int)s.sh_degree;
  opt.background = glm::vec3(c.bg[0], c.bg[1], c.bg[2]);
  StageTimer tm;
  gs::Image img(1, 1);
  for (int r = 0; r < repeat; r++) {
    gs::RenderStats st;
    double t0 = now_ms();
    img = gs::render(gsc, cam, opt, &st);
    double t1 = now_ms();
    tm.add("preprocess", st.msProject);
    tm.add("bin+sort", st.msBin);
    tm.add("raster", st.msBlend);
    tm.add("total", t1 - t0);
  }
  tm.report("dhruv-gsplat", omp_get_max_threads());
  std::vector<uint8_t> bytes((size_t)c.width * c.height * 3);
  for (int y = 0; y < (int)c.height; y++)
    for (int x = 0; x < (int)c.width; x++) {
      glm::vec3 p = img.at(x, y);
      uint8_t* o = &bytes[((size_t)y * c.width + x) * 3];
      o[0] = to_byte(p.x); o[1] = to_byte(p.y); o[2] = to_byte(p.z);
    }
  write_ppm(argv[4], c.width, c.height, bytes);
  return 0;
}
