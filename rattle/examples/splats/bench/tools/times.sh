#!/usr/bin/env bash
# Timings of the Rattle `fast` renderer (through the demo) against the C++ baselines.
#
#   times.sh [scene ...]
#
# For each scene, camera and thread count, each system is run $RUNS times in turn (so that
# A and B share the machine's state), each run rendering $REPEAT frames in one process; a run's
# median is kept, and of the runs the lowest. Writes one CSV row per run to $CSV, then prints
# for each thread count a table of the mean over cameras of the kept medians, in ms.
#
# Environment (defaults in brackets):
#   WORK     the bench's work directory, as for run_bench.sh   [/home/user/splat-work]
#   SCENES   where SCENE.splt and SCENE.cams are               [$WORK/scenes]
#   BIN      where build.sh put the baselines                  [$WORK/bin]
#   DEMO     the demo binary            [<rattle>/bazel-bin/examples/splats/demo/demo]
#   SYSTEMS  fast and fast-cap (the demo, default and capped modes), NAME=PATH for another
#            build of the demo (default mode), and the names of binaries in $BIN with the
#            common CLI                   ["fast fast-cap fastsplat fastsplat-avx2"]
#   THREADS  thread counts                                     ["1 4"]
#   CAMS     cameras                                           ["0 1"]
#   REPEAT   frames per run                                    [7]
#   RUNS     runs per system                                   [2]
#   CPUS     processors to pin to, as for taskset -c; n threads use the first n of them, and
#            with fewer listed than threads there is no pinning  [unset: no pinning]
#   CSV      the raw output                                    [$WORK/times.csv]
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
RATTLE="$(cd "$HERE/../../../.." && pwd)"
WORK="${WORK:-/home/user/splat-work}"
SCENES="${SCENES:-$WORK/scenes}"
BIN="${BIN:-$WORK/bin}"
DEMO="${DEMO:-$RATTLE/bazel-bin/examples/splats/demo/demo}"
SYSTEMS="${SYSTEMS:-fast fast-cap fastsplat fastsplat-avx2}"
THREADS="${THREADS:-1 4}"
CAMS="${CAMS:-0 1}"
REPEAT="${REPEAT:-7}"
RUNS="${RUNS:-2}"
CPUS="${CPUS:-}"
CSV="${CSV:-$WORK/times.csv}"
scenes=("$@")
[ ${#scenes[@]} -gt 0 ] || scenes=(synth_small bicycle hornedlizard saint-germain-villas knock-community-hall synth_big)
scratch=$(mktemp -d); trap 'rm -rf "$scratch"' EXIT

# The taskset prefix for n threads.
pin() {
  [ -n "$CPUS" ] || return 0
  local list; IFS=, read -ra list <<< "$CPUS"
  [ ${#list[@]} -ge "$1" ] || return 0
  local IFS=,; echo "taskset -c ${list[*]:0:$1}"
}

# Runs one system once; prints "best,median" in ms.
run() {  # system threads scene camera
  local p; p=$(pin "$2")
  local demo="$DEMO"
  case "$1" in *=*) demo="${1#*=}" ;; esac
  case "$1" in
    fast|fast-cap|*=*)
      SPLAT_CAP=$([ "$1" = fast-cap ] && echo 1 || echo 0) SPLAT_THREADS=$2 $p "$demo" fast \
        "$SCENES/$3.splt" "$SCENES/$3.cams" "$4" "$scratch/out.ppm" "$REPEAT" 2>&1 |
        awk '/ total/{sub(",", "", $7); print $7 "," $10}' ;;
    *)
      OMP_NUM_THREADS=$2 $p "$BIN/$1" "$SCENES/$3.splt" "$SCENES/$3.cams" "$4" "$scratch/out.ppm" "$REPEAT" 2>&1 |
        awk '/total/{sub(",", "", $4); print $4 "," $7}' ;;
  esac
}

echo "scene,camera,threads,system,best_ms,median_ms,load1" > "$CSV"
for s in "${scenes[@]}"; do
  for c in $CAMS; do
    for th in $THREADS; do
      for r in $(seq 1 "$RUNS"); do
        for sys in $SYSTEMS; do
          echo "$s,$c,$th,${sys%%=*},$(run "$sys" "$th" "$s" "$c"),$(cut -d' ' -f1 /proc/loadavg)" >> "$CSV"
        done
      done
    done
  done
done

python3 - "$CSV" <<'EOF'
import csv, sys
from collections import OrderedDict, defaultdict
rows = [r for r in csv.DictReader(open(sys.argv[1])) if r["median_ms"]]
kept = defaultdict(lambda: float("inf"))
for r in rows:
    k = (r["scene"], r["camera"], int(r["threads"]), r["system"])
    kept[k] = min(kept[k], float(r["median_ms"]))
scenes = list(OrderedDict.fromkeys(r["scene"] for r in rows))
systems = list(OrderedDict.fromkeys(r["system"] for r in rows))
for th in sorted({k[2] for k in kept}):
    print(f"\n{th} thread{'s' if th > 1 else ''}: mean over cameras of the lowest median, ms\n")
    print("| scene | " + " | ".join(systems) + " |")
    print("|---|" + "---|" * len(systems))
    for s in scenes:
        cells = []
        for y in systems:
            v = [kept[k] for k in kept if k[0] == s and k[2] == th and k[3] == y]
            cells.append("%.1f" % (sum(v) / len(v)) if v else "-")
        print(f"| {s} | " + " | ".join(cells) + " |")
EOF
