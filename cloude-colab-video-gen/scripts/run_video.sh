#!/usr/bin/env bash
# cloude-colab-video-gen — generate short img2vid clip(s) on a Colab T4 and retrieve the mp4 locally.
#
# Usage:
#   run_video.sh -o OUT.mp4 [-s "shared scene"] [-W 672] [-H 384] [-F 16] \
#                [--steps 25] [--fps 8] [--seed 1405] \
#                KEYFRAME1 "motion prompt 1" [KEYFRAME2 "motion prompt 2" ...]
#
# One KEYFRAME/PROMPT pair = one shot. >1 pair = shots crossfade-stitched into one mp4.
# Requires: `colab` CLI (ADC), python3, base64; ffmpeg/ffprobe optional (QA montage).

set -uo pipefail

OUT=""; SCENE=""; W=672; H=384; F=16; STEPS=25; FPS=8; SEED=1405
COLAB="${COLAB:-$HOME/.local/bin/colab}"; [ -x "$COLAB" ] || COLAB=colab
HERE="$(cd "$(dirname "$0")" && pwd)"
CORE="$HERE/i2v_core.py"

usage() { sed -n '2,12p' "$0"; exit "${1:-0}"; }

while [ $# -gt 0 ]; do
  case "$1" in
    -o) OUT="$2"; shift 2;;
    -s) SCENE="$2"; shift 2;;
    -W) W="$2"; shift 2;;
    -H) H="$2"; shift 2;;
    -F) F="$2"; shift 2;;
    --steps) STEPS="$2"; shift 2;;
    --fps) FPS="$2"; shift 2;;
    --seed) SEED="$2"; shift 2;;
    -h|--help) usage 0;;
    --) shift; break;;
    -*) echo "unknown flag: $1" >&2; usage 2;;
    *) break;;
  esac
done

[ -n "$OUT" ] || { echo "ERROR: -o OUT.mp4 is required" >&2; usage 2; }
[ -f "$CORE" ] || { echo "ERROR: core not found: $CORE" >&2; exit 2; }
[ $# -ge 2 ] || { echo "ERROR: need at least one 'KEYFRAME PROMPT' pair" >&2; usage 2; }

KFS=(); PROMPTS=()
while [ $# -ge 2 ]; do KFS+=("$1"); PROMPTS+=("$2"); shift 2; done
[ $# -eq 0 ] || { echo "ERROR: dangling arg '$1' (keyframes and prompts must pair up)" >&2; exit 2; }
for kf in "${KFS[@]}"; do [ -f "$kf" ] || { echo "ERROR: keyframe not found: $kf" >&2; exit 2; }; done

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
SC="$TMP/selfcontained.py"

# --- assemble: prepend data globals, then the core ---
{
  echo "KF_B64S = ["
  for kf in "${KFS[@]}"; do printf '"""\n'; base64 < "$kf"; printf '""",\n'; done
  echo "]"
  echo "PROMPTS = ["
  for p in "${PROMPTS[@]}"; do python3 -c 'import json,sys; print(json.dumps(sys.argv[1])+",")' "$p"; done
  echo "]"
  python3 -c 'import json,sys; print("SHARED_SCENE = "+json.dumps(sys.argv[1]))' "$SCENE"
  echo "CFG = {\"W\": $W, \"H\": $H, \"FRAMES\": $F, \"STEPS\": $STEPS, \"FPS\": $FPS, \"SEED\": $SEED}"
  cat "$CORE"
} > "$SC"
echo "[skill] assembled $(wc -c < "$SC" | tr -d ' ') bytes, ${#KFS[@]} shot(s) @ ${W}x${H} F=$F steps=$STEPS"

echo "[skill] colab run --gpu T4 (one-shot, auto-stop) ..."
"$COLAB" --auth=adc run --gpu T4 "$SC" > "$TMP/out.txt" 2> "$TMP/err.txt"
echo "[skill] run exit=$?"
grep -aE "RESULT_OK|RESULT_FAIL|shot[0-9]|pipeline ready|pinned|OutOfMemory|XFADE_FAIL|Error|terminated|lost" \
  "$TMP/out.txt" "$TMP/err.txt" 2>/dev/null | grep -av MP4_B64 | tail -20

awk '/<<<MP4_B64_START>>>/{f=1;next} /<<<MP4_B64_END>>>/{f=0} f' "$TMP/out.txt" \
  | python3 -c "import sys,base64; sys.stdout.buffer.write(base64.b64decode(''.join(sys.stdin.read().split())))" \
  > "$OUT" 2>/dev/null

if [ -s "$OUT" ]; then
  echo "[skill] OK -> $OUT ($(wc -c < "$OUT" | tr -d ' ') bytes)"
  if command -v ffprobe >/dev/null 2>&1; then
    ffprobe -v error -show_entries format=duration:stream=width,height,nb_frames,codec_name \
      -of default=noprint_wrappers=1 "$OUT" 2>/dev/null | tr '\n' ' '; echo
  fi
  if command -v ffmpeg >/dev/null 2>&1; then
    VD="$TMP/vf"; mkdir -p "$VD"
    D="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT" 2>/dev/null || echo 2)"
    for i in 0 1 2 3 4 5; do
      TS="$(python3 -c "print(max(0,$D*$i/6))")"
      ffmpeg -y -ss "$TS" -i "$OUT" -frames:v 1 "$VD/f$i.png" >/dev/null 2>&1
    done
    if ffmpeg -y -i "$VD/f%d.png" -filter_complex tile=3x2 "${OUT%.*}_montage.png" >/dev/null 2>&1; then
      echo "[skill] montage -> ${OUT%.*}_montage.png"
    fi
  fi
else
  echo "[skill] FAILED — no mp4 decoded. Last stderr:" >&2
  grep -av MP4_B64 "$TMP/err.txt" 2>/dev/null | tail -15 >&2
  exit 1
fi
