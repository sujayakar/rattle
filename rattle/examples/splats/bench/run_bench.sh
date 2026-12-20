#!/usr/bin/env bash
# One-command benchmark.  Renders the scenes/cameras with every system at 4 threads and
# 1 thread, checks each image against refsplat, prints a markdown table, and writes
# $WORK/results.{csv,md}.
#
#   ./run_bench.sh [bench.py options] [NAME=/path/to/renderer[:slow] ...]
#
# Extra renderers must follow the common CLI (PROG scene.splt cams.cams CAM out.ppm [repeat],
# printing "NAME: total best X ms median Y ms" to stderr).  e.g.
#   ./run_bench.sh rattle=/home/user/rattle/rattle/build/.../splat
#   ./run_bench.sh --scenes bicycle --cams all --repeat 11 rattle=./splat
# Options: --scenes S..., --cams 0,1|all, --repeat N, --slow-repeat N, --threads 4,1,
#          --no-baselines (only the given systems), --no-build.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
export WORK="${WORK:-/home/user/splat-work}"
BIN="$WORK/bin"
build=1; baselines=1; args=()
for a in "$@"; do
  case "$a" in
    --no-build) build=0 ;;
    --no-baselines) baselines=0 ;;
    *) args+=("$a") ;;
  esac
done
[ $build = 1 ] && "$HERE/build.sh"
[ -s "$WORK/scenes/synth_small.splt" ] || "$HERE/tools/fetch_scenes.sh"
sys=()
if [ $baselines = 1 ]; then
  sys+=(fastsplat="$BIN/fastsplat" fastsplat-avx2="$BIN/fastsplat-avx2"
        opensplat-cpu="$BIN/opensplat_cpu:slow" dhruv-gsplat="$BIN/dhruv:slow")
  [ -x "$BIN/opensplat_torch" ] && sys+=(opensplat-torch="$BIN/opensplat_torch:slow")
  [ -x "$BIN/minkowski" ] && sys+=(minkowski="$BIN/minkowski:slow")
fi
exec python3 "$HERE/tools/bench.py" --work "$WORK" --out "$WORK/results" "${args[@]}" "${sys[@]}"
