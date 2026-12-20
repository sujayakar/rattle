#!/usr/bin/env bash
# Build the reference, the hand-tuned baseline and the third-party adapters into $WORK/bin.
# Third-party sources are cloned into $WORK/third_party (pinned commits below).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="${WORK:-/home/user/splat-work}"
BIN="$WORK/bin"; TP="$WORK/third_party"
mkdir -p "$BIN" "$TP"
CXX="${CXX:-g++}"

# Reference oracle: strict IEEE (no FMA contraction), -O2.
# It is a port of the Inria rasterizer, whose licence is for non-commercial research.
$CXX -O2 -std=c++17 -ffp-contract=off -o "$BIN/refsplat" "$HERE/reference/refsplat.cpp"
# Hand-tuned baseline: AVX-512 build and an AVX2-only build.
$CXX -O3 -march=native -fopenmp -std=c++17 -o "$BIN/fastsplat" "$HERE/baseline/fastsplat.cpp"
$CXX -O3 -march=native -DFASTSPLAT_FORCE_AVX2 -fopenmp -std=c++17 -o "$BIN/fastsplat-avx2" "$HERE/baseline/fastsplat.cpp"

clone() {  # url dir commit
  [ -d "$TP/$2" ] || git clone -q "$1" "$TP/$2"
  git -C "$TP/$2" checkout -q "$3"
}
# OpenSplat CPU rasterizer, ported off libtorch. The adapter copies AGPL source, so it is kept
# outside this repository, in $WORK/adapters, and built only if it is there.
clone https://github.com/pierotofy/OpenSplat OpenSplat 2b90bb4
if [ -f "$WORK/adapters/opensplat_cpu.cpp" ]; then
  $CXX -O3 -fopenmp -std=c++17 -I"$HERE/common" -o "$BIN/opensplat_cpu" "$WORK/adapters/opensplat_cpu.cpp" -lpthread
fi
# DhruvDS2/gsplat: its own CMake Release build (no -march), adapter linked to libgs_core.a.
clone https://github.com/DhruvDS2/gsplat gsplat 80881e1
if [ ! -f "$TP/gsplat/build/libgs_core.a" ]; then
  cmake -S "$TP/gsplat" -B "$TP/gsplat/build" -DCMAKE_BUILD_TYPE=Release -DGS_BUILD_TESTS=OFF >/dev/null
  cmake --build "$TP/gsplat/build" -j"$(nproc)" >/dev/null
fi
$CXX -O3 -DNDEBUG -fopenmp -std=c++17 -DGS_HAS_OPENMP=1 -I"$TP/gsplat/include" \
  -I"$TP/gsplat/build/_deps/glm-src" "$HERE/baseline/adapters/dhruv_adapter.cpp" \
  "$TP/gsplat/build/libgs_core.a" -o "$BIN/dhruv"
# OpenSplat's *unmodified* gsplat_cpu.cpp against libtorch from the PyPI torch wheel (optional:
# needs a venv with torch at $WORK/torchenv, ~5.5 GB: python3 -m venv $WORK/torchenv &&
# $WORK/torchenv/bin/pip install torch).  libtorch needs C++20.
TS=$(ls -d "$WORK"/torchenv/lib/python3*/site-packages/torch 2>/dev/null | head -1 || true)
if [ -n "$TS" ]; then
  OS="$TP/OpenSplat/rasterizer/gsplat-cpu"
  $CXX -O3 -std=c++20 -fopenmp -I"$OS" -I"$TS/include" -I"$TS/include/torch/csrc/api/include" \
    "$HERE/baseline/adapters/opensplat_torch.cpp" "$OS/gsplat_cpu.cpp" -L"$TS/lib" \
    -Wl,-rpath,"$TS/lib" -ltorch -ltorch_cpu -lc10 -lpthread -o "$BIN/opensplat_torch"
  # Minkowski4CPP's fused CPU rasterizer (PR #30), its gaussian/ sources unmodified.
  clone https://github.com/QuiteLiterallyConnor/Minkowski4CPP Minkowski4CPP f4ac612
  MK="$TP/Minkowski4CPP/MinkowskiEngine"
  $CXX -O3 -std=c++20 -fopenmp -I"$MK" -I"$MK/gaussian" -I"$TS/include" \
    -I"$TS/include/torch/csrc/api/include" "$HERE/baseline/adapters/minkowski_adapter.cpp" \
    "$MK/gaussian/gaussian_render.cpp" "$MK/gaussian/gaussian_sh.cpp" \
    "$MK/gaussian/gaussian_tensor.cpp" "$MK/gaussian/gaussian_model.cpp" -L"$TS/lib" \
    -Wl,-rpath,"$TS/lib" -ltorch -ltorch_cpu -lc10 -lpthread -o "$BIN/minkowski"
fi
echo "built: $(ls "$BIN" | tr '\n' ' ')"
