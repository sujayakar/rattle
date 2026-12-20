#!/usr/bin/env bash
# Download the real test scenes, convert them to .splt and write their cameras.
# Also (re)generates the synthetic scenes.  Output: $WORK/scenes (default
# /home/user/splat-work/scenes).  See ../SCENES.md for provenance and licences.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="${WORK:-/home/user/splat-work}"
DL="$WORK/dl"; SC="$WORK/scenes"
mkdir -p "$DL" "$SC"
PC=https://raw.githubusercontent.com/playcanvas/engine/main/examples/assets/splats
NI=https://raw.githubusercontent.com/nianticlabs/spz/main/samples
fetch() { [ -s "$DL/$2" ] || curl -sSfL -o "$DL/$2" "$1/$2"; }
fetch $PC bicycle.sog
fetch $PC knock-community-hall.sog
fetch $PC saint-germain-villas.sog
fetch $NI hornedlizard.spz

py() { python3 -I "$@"; }
for f in bicycle.sog knock-community-hall.sog saint-germain-villas.sog hornedlizard.spz; do
  b="${f%.*}"
  [ -s "$SC/$b.splt" ] || py "$HERE/ply2splt.py" "$DL/$f" "$SC/$b.splt"
done

R="--width 1920 --height 1080 --n 4"
py "$HERE/makecams.py" "$SC/bicycle.splt" "$SC/bicycle.cams" $R --up 0 -1 0 --dist 1.6 --elev 15 --azim0 60
py "$HERE/makecams.py" "$SC/knock-community-hall.splt" "$SC/knock-community-hall.cams" $R --up 0 -1 0 --dist 1.1 --elev 30 --azim0 30
py "$HERE/makecams.py" "$SC/hornedlizard.splt" "$SC/hornedlizard.cams" $R --up 0 1 0 --dist 0.35 --elev 30
py "$HERE/makecams.py" "$SC/saint-germain-villas.splt" "$SC/saint-germain-villas.cams" $R --up 0 -1 0 --dist 0.8 --elev 25

# synthetic
[ -s "$SC/synth_small.splt" ] || py "$HERE/synth.py" --n 20000 --sh 3 --width 640 --height 360 --out "$SC/synth_small"
[ -s "$SC/synth_big.splt" ] || py "$HERE/synth.py" --n 2000000 --sh 3 --width 1920 --height 1080 --seed 2 --out "$SC/synth_big"
ls -la "$SC"
