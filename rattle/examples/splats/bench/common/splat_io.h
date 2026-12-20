// Shared loaders/writers for the benchmark's .splt / .cams / .ppm formats.
// Header-only, C++17. All files little-endian.
#pragma once
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

namespace splatio {

struct Scene {
  uint32_t n = 0, sh_degree = 0, k = 1;  // k = (D+1)^2 coefficients
  // Structure-of-arrays copy of the file.
  std::vector<float> pos;      // n*3
  std::vector<float> scale;    // n*3 (activated)
  std::vector<float> rot;      // n*4 (w,x,y,z)
  std::vector<float> opacity;  // n   (activated)
  std::vector<float> sh;       // n*k*3, coefficient-major (k, rgb)
};

struct Camera {
  uint32_t width = 0, height = 0;
  float fx = 0, fy = 0, cx = 0, cy = 0;
  float view[12] = {0};  // 3x4 row-major world->camera
  float bg[3] = {0, 0, 0};
};

[[noreturn]] inline void die(const std::string& m) {
  std::fprintf(stderr, "error: %s\n", m.c_str());
  std::exit(2);
}

inline std::vector<char> slurp(const char* path) {
  FILE* f = std::fopen(path, "rb");
  if (!f) die(std::string("cannot open ") + path);
  std::fseek(f, 0, SEEK_END);
  long sz = std::ftell(f);
  std::fseek(f, 0, SEEK_SET);
  std::vector<char> buf(sz);
  if (sz && std::fread(buf.data(), 1, sz, f) != (size_t)sz) die("short read");
  std::fclose(f);
  return buf;
}

inline Scene load_splt(const char* path) {
  std::vector<char> b = slurp(path);
  if (b.size() < 16 || std::memcmp(b.data(), "SPLT0001", 8) != 0) die("bad .splt magic");
  Scene s;
  std::memcpy(&s.n, b.data() + 8, 4);
  std::memcpy(&s.sh_degree, b.data() + 12, 4);
  if (s.sh_degree > 3) die("sh degree > 3");
  s.k = (s.sh_degree + 1) * (s.sh_degree + 1);
  size_t rec = 11 + 3 * s.k;
  if (b.size() < 16 + rec * 4 * (size_t)s.n) die("truncated .splt");
  const float* f = reinterpret_cast<const float*>(b.data() + 16);
  s.pos.resize(3 * (size_t)s.n);
  s.scale.resize(3 * (size_t)s.n);
  s.rot.resize(4 * (size_t)s.n);
  s.opacity.resize(s.n);
  s.sh.resize((size_t)s.n * s.k * 3);
  for (size_t i = 0; i < s.n; i++) {
    const float* r = f + i * rec;
    std::memcpy(&s.pos[3 * i], r, 12);
    std::memcpy(&s.scale[3 * i], r + 3, 12);
    std::memcpy(&s.rot[4 * i], r + 6, 16);
    s.opacity[i] = r[10];
    std::memcpy(&s.sh[i * s.k * 3], r + 11, 12 * s.k);
  }
  return s;
}

inline std::vector<Camera> load_cams(const char* path) {
  std::vector<char> b = slurp(path);
  if (b.size() < 12 || std::memcmp(b.data(), "CAMS0001", 8) != 0) die("bad .cams magic");
  uint32_t n;
  std::memcpy(&n, b.data() + 8, 4);
  if (b.size() < 12 + (size_t)n * 84) die("truncated .cams");
  std::vector<Camera> cams(n);
  const char* p = b.data() + 12;
  for (uint32_t i = 0; i < n; i++) {
    Camera& c = cams[i];
    std::memcpy(&c.width, p, 4);
    std::memcpy(&c.height, p + 4, 4);
    std::memcpy(&c.fx, p + 8, 4);
    std::memcpy(&c.fy, p + 12, 4);
    std::memcpy(&c.cx, p + 16, 4);
    std::memcpy(&c.cy, p + 20, 4);
    std::memcpy(c.view, p + 24, 48);
    std::memcpy(c.bg, p + 72, 12);
    p += 84;
  }
  return cams;
}

inline uint8_t to_byte(float c) {
  c = c < 0.f ? 0.f : (c > 1.f ? 1.f : c);
  return (uint8_t)std::lround(255.0f * c);  // nearest, ties away from zero
}

// img: planar? no -- interleaved RGB float, row-major, h*w*3.
inline void write_ppm(const char* path, int w, int h, const std::vector<uint8_t>& rgb) {
  FILE* f = std::fopen(path, "wb");
  if (!f) die(std::string("cannot write ") + path);
  std::fprintf(f, "P6\n%d %d\n255\n", w, h);
  std::fwrite(rgb.data(), 1, rgb.size(), f);
  std::fclose(f);
}

// Write little-endian PFM (float RGB, bottom-to-top rows per the PFM spec).
inline void write_pfm(const char* path, int w, int h, const std::vector<float>& rgb) {
  FILE* f = std::fopen(path, "wb");
  if (!f) die(std::string("cannot write ") + path);
  std::fprintf(f, "PF\n%d %d\n-1.0\n", w, h);
  for (int y = h - 1; y >= 0; y--) std::fwrite(&rgb[(size_t)y * w * 3], 4, (size_t)w * 3, f);
  std::fclose(f);
}

inline double now_ms() {
  using namespace std::chrono;
  return duration<double, std::milli>(steady_clock::now().time_since_epoch()).count();
}

// Collects per-stage timings over repeated frames; prints best and median.
struct StageTimer {
  std::vector<std::string> names;
  std::vector<std::vector<double>> samples;
  void add(const std::string& name, double ms) {
    for (size_t i = 0; i < names.size(); i++)
      if (names[i] == name) { samples[i].push_back(ms); return; }
    names.push_back(name);
    samples.push_back({ms});
  }
  static double median(std::vector<double> v) {
    std::sort(v.begin(), v.end());
    size_t n = v.size();
    return n % 2 ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
  }
  void report(const char* prog, int threads) const {
    for (size_t i = 0; i < names.size(); i++) {
      const auto& v = samples[i];
      if (names[i][0] == '#') {  // a count, not a time
        std::fprintf(stderr, "%s: %-10s %.0f\n", prog, names[i].c_str() + 1, v.back());
        continue;
      }
      std::fprintf(stderr, "%s: %-10s best %9.3f ms  median %9.3f ms  (n=%zu, threads=%d)\n",
                   prog, names[i].c_str(), *std::min_element(v.begin(), v.end()), median(v),
                   v.size(), threads);
    }
  }
};

}  // namespace splatio
