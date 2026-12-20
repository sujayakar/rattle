#!/usr/bin/env bash
# Correctness gate for the Rattle `fast` renderer (examples/splats/fast, driven by the demo).
#
#   gate.sh [--cap] [scene ...]
#
# Renders every camera of each scene (default: all six bench scenes) with the demo, at each
# thread count in $THREADS, and compares each picture with two references:
#
#   oracle      refsplat with the patch described in bench/README.md ("The oracle"): double
#               arithmetic, no early stop, depth order by the f32 of the depth. Default mode:
#               `--double --ideal --f32key` (every pixel with alpha >= 1/255). Capped mode
#               (--cap, the demo's SPLAT_CAP=1): `--double --cut9 --nostop` (also skips q >= 9).
#   ref-double  `refsplat --double`, the reference itself (only reported, not gated).
#
# A picture passes if no pixel differs from the oracle by more than $TOL levels (default 1).
# The pictures at every thread count must also be the same bytes. The script exits 1 if any
# picture fails. Oracle and ref-double pictures are rendered once and cached in $REFS.
#
# Environment (defaults in brackets):
#   WORK     the bench's work directory, as for run_bench.sh   [/home/user/splat-work]
#   SCENES   where SCENE.splt and SCENE.cams are               [$WORK/scenes]
#   DEMO     the demo binary            [<rattle>/bazel-bin/examples/splats/demo/demo]
#   ORACLE   the patched refsplat (not in this repository)     [$WORK/bin/oracle]
#   REFSPLAT refsplat, built by build.sh                       [$WORK/bin/refsplat]
#   REFS     cache of reference pictures                       [$WORK/gate/ref]
#   OUT      where the demo's pictures go                      [$WORK/gate/out]
#   THREADS  thread counts to run                              ["1 3 4"]
#   TOL      levels allowed against the oracle                 [1]
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
RATTLE="$(cd "$HERE/../../../.." && pwd)"
WORK="${WORK:-/home/user/splat-work}"
SCENES="${SCENES:-$WORK/scenes}"
DEMO="${DEMO:-$RATTLE/bazel-bin/examples/splats/demo/demo}"
ORACLE="${ORACLE:-$WORK/bin/oracle}"
REFSPLAT="${REFSPLAT:-$WORK/bin/refsplat}"
REFS="${REFS:-$WORK/gate/ref}"
OUT="${OUT:-$WORK/gate/out}"
THREADS="${THREADS:-1 3 4}"
TOL="${TOL:-1}"

cap=0
if [ "${1:-}" = "--cap" ]; then cap=1; shift; fi
scenes=("$@")
[ ${#scenes[@]} -gt 0 ] || scenes=(synth_small bicycle hornedlizard saint-germain-villas knock-community-hall synth_big)
if [ $cap = 1 ]; then kind=cut9; flags=(--double --cut9 --nostop); else kind=ideal; flags=(--double --ideal --f32key); fi

for tool in "$DEMO" "$ORACLE" "$REFSPLAT"; do
  [ -x "$tool" ] || { echo "gate: $tool is missing (see bench/README.md)" >&2; exit 2; }
done
mkdir -p "$REFS" "$OUT"

# How many cameras a .cams file holds: a u32 after the 8-byte magic.
cameras() { od -An -tu4 -j8 -N4 "$1" | tr -d ' '; }
# "max M ... >tol_px N" from imgdiff, cut to its first fields.
compare() { python3 "$HERE/imgdiff.py" "$1" "$2" --tol "$TOL" | cut -d' ' -f1-15; }

failed=0; pictures=0
for s in "${scenes[@]}"; do
  n=$(cameras "$SCENES/$s.cams")
  for c in $(seq 0 $((n - 1))); do
    oracle="$REFS/${kind}_${s}_$c.ppm"; double="$REFS/double_${s}_$c.ppm"
    [ -s "$oracle" ] || "$ORACLE" "${flags[@]}" "$SCENES/$s.splt" "$SCENES/$s.cams" "$c" "$oracle" >/dev/null 2>&1
    [ -s "$double" ] || "$REFSPLAT" --double "$SCENES/$s.splt" "$SCENES/$s.cams" "$c" "$double" >/dev/null 2>&1
    first=""
    for th in $THREADS; do
      out="$OUT/${kind}_${s}_${c}_t$th.ppm"
      SPLAT_CAP=$cap SPLAT_THREADS=$th "$DEMO" fast "$SCENES/$s.splt" "$SCENES/$s.cams" "$c" "$out" 1 2>/dev/null
      a=$(compare "$out" "$oracle"); b=$(compare "$out" "$double")
      over=$(echo "$a" | awk '{for (i = 1; i < NF; i++) if ($i == ">tol_px") print $(i + 1)}')
      verdict=ok
      [ "${over:-1}" = 0 ] || verdict=FAIL
      if [ -n "$first" ] && ! cmp -s "$first" "$out"; then verdict="FAIL (bytes differ from ${THREADS%% *} threads)"; fi
      [ -n "$first" ] || first="$out"
      [ "$verdict" = ok ] || failed=$((failed + 1))
      pictures=$((pictures + 1))
      echo "$s $c t=$th | vs oracle: $a | vs ref-double: $b | $verdict"
    done
  done
done
echo "gate ($([ $cap = 1 ] && echo capped || echo default) mode): $((pictures - failed)) of $pictures pictures within $TOL of the oracle"
[ $failed = 0 ]
