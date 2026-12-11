#!/usr/bin/env bash
# Publish one bounded VFX proof and remove only its generated frame sequence.
# The capture runner calls this after a successful physical run. Set
# SOLUM_VFX_KEEP_FRAMES=1 only while actively diagnosing a frame-level defect.
set -euo pipefail

OUTPUT="${1:?OUTPUT_REQUIRED}"
KEEP_FRAMES="${SOLUM_VFX_KEEP_FRAMES:-0}"
REPRESENTATIVES="$OUTPUT/representative_png"
MANIFEST="$OUTPUT/capture_manifest.tsv"

shopt -s nullglob
FRAME_DIRS=("$OUTPUT"/*_frames)
HAS_FRAMES=0
for FRAME_DIR in "${FRAME_DIRS[@]}"; do
    [[ -d "$FRAME_DIR" ]] || continue
    if [[ -n "$(find "$FRAME_DIR" -maxdepth 1 -type f -name 'frame_*.png' -print -quit)" ]]; then
        HAS_FRAMES=1
        break
    fi
done
if (( HAS_FRAMES == 0 )); then
    printf 'VFX_PROOF_FINALIZE=NO_NEW_FRAMES_EXISTING_MANIFEST_PRESERVED\n'
    exit 0
fi
mkdir -p "$REPRESENTATIVES"
printf 'FRAME_SET\tFRAME_COUNT\tFPS\tVIDEO\tVIDEO_SHA256\tRAW_FRAMES_RETAINED\tSOURCE_FRAME_COUNT\tTRIM_AUTHORITY\n' > "$MANIFEST"
for FRAME_DIR in "${FRAME_DIRS[@]}"; do
    [[ -d "$FRAME_DIR" ]] || continue
    mapfile -d '' FRAMES < <(find "$FRAME_DIR" -maxdepth 1 -type f -name 'frame_*.png' -print0 | sort -z)
    COUNT="${#FRAMES[@]}"
    if (( COUNT == 0 )); then
        rmdir "$FRAME_DIR" 2>/dev/null || true
        continue
    fi

    NAME="$(basename "$FRAME_DIR" _frames)"
    FPS=30
    case "$NAME" in
        smoke|summon) FPS=24 ;;
    esac
    if [ "$NAME" = smoke ] && [ -n "${SOLUM_VFX_PRESET_CAPTURE_FPS:-}" ]; then
        [[ "$SOLUM_VFX_PRESET_CAPTURE_FPS" = 24 || "$SOLUM_VFX_PRESET_CAPTURE_FPS" = 60 ]]
        FPS="$SOLUM_VFX_PRESET_CAPTURE_FPS"
    fi
    if [ "$NAME" = "projectile" ] && [ -s "$OUTPUT/recorded_render_receipt.json" ]; then
        # Source-time cadence, not a preset name's default playback speed.
        FPS=$(jq -er 'select(.mode=="RECORDED_SOURCE_RENDER") | .frames |
            ((.[1].frame-.[0].frame)/(.[1].time-.[0].time)) | round |
            select(.>=1 and .<=240)' "$OUTPUT/recorded_render_receipt.json")
    fi
    VIDEO="$OUTPUT/${NAME}_proof.mp4"
    SOURCE_COUNT="$COUNT"
    TRIM_AUTHORITY=NONE
    if [ "$NAME" = "projectile" ] && [ -s "$OUTPUT/recorded_render_receipt.json" ]; then
        LAST_CHANGED=$(jq -r 'if .source_selected_frames==null and .rendered_frames==.source_recorded_steps and .camera_mode!="PRESENTATION_SCRIPT_NOT_SOURCE_MATCHED"
            then .last_changed_pixel_frame // -1 else -1 end' "$OUTPUT/recorded_render_receipt.json")
        if [[ "$LAST_CHANGED" =~ ^[0-9]+$ ]] && (( LAST_CHANGED >= 0 && LAST_CHANGED < COUNT )); then
            # Retain the actual last visible readback plus 350ms disappearance
            # context. Numerical/source receipts still cover the FULL interval.
            CLIP_COUNT=$((LAST_CHANGED + 1 + (FPS * 35 + 99) / 100))
            if (( CLIP_COUNT < COUNT )); then COUNT="$CLIP_COUNT"; fi
            TRIM_AUTHORITY=ACTUAL_READBACK_LAST_CHANGED_PIXEL
        fi
    fi
    if [ "$NAME" = "projectile" ] && [ -n "${SOLUM_VFX_PRESENTATION_CLIP_SECONDS:-}" ]; then
        # Explicit editing range for moving-camera footage. Background motion
        # cannot be used as the old static-camera particle disappearance oracle.
        jq -e 'select(.camera_mode=="PRESENTATION_SCRIPT_NOT_SOURCE_MATCHED")' \
            "$OUTPUT/recorded_render_receipt.json" >/dev/null
        CLIP_COUNT=$(python3 -c 'import math,sys; t=float(sys.argv[1]); fps=int(sys.argv[2]); assert math.isfinite(t) and 0<t<=60; print(round(t*fps))' \
            "$SOLUM_VFX_PRESENTATION_CLIP_SECONDS" "$FPS")
        if (( CLIP_COUNT < COUNT )); then COUNT="$CLIP_COUNT"; fi
        TRIM_AUTHORITY=EXPLICIT_PRESENTATION_EDIT_RANGE_NOT_PARTICLE_PARITY
    fi
    ffmpeg -hide_banner -loglevel error -y -threads 2 -filter_threads 1 -framerate "$FPS" \
        -i "$FRAME_DIR/frame_%03d.png" -frames:v "$COUNT" -c:v libx264 -threads 2 -preset medium -crf 18 \
        -pix_fmt yuv420p -movflags +faststart "$VIDEO"

    # Five deterministic review points. Duplicate indices are skipped for short captures.
    declare -A USED=()
    for INDEX in 0 $((COUNT / 4)) $((COUNT / 2)) $(((COUNT * 3) / 4)) $((COUNT - 1)); do
        [[ -z "${USED[$INDEX]:-}" ]] || continue
        USED[$INDEX]=1
        printf -v SLOT '%02d' "$INDEX"
        cp -- "${FRAMES[$INDEX]}" "$REPRESENTATIVES/${NAME}_${SLOT}.png"
    done
    unset USED

    VIDEO_SHA="$(sha256sum "$VIDEO" | awk '{print $1}')"
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
        "$NAME" "$COUNT" "$FPS" "$(basename "$VIDEO")" "$VIDEO_SHA" \
        "$([[ "$KEEP_FRAMES" == 1 ]] && printf YES || printf NO)" "$SOURCE_COUNT" "$TRIM_AUTHORITY" >> "$MANIFEST"

    if [[ "$KEEP_FRAMES" != 1 ]]; then
        # Exact generated file list only; no directory-wide or ignored-data cleanup.
        for FRAME in "${FRAMES[@]}"; do rm -- "$FRAME"; done
        rmdir "$FRAME_DIR" 2>/dev/null || true
    fi
done

find "$REPRESENTATIVES" -maxdepth 1 -type f -name '*.png' -print0 \
    | sort -z | xargs -0 -r sha256sum > "$OUTPUT/representative_png.sha256"
printf 'VFX_PROOF_PUBLISHED=%s\n' "$OUTPUT"
printf 'VFX_RAW_FRAMES_RETAINED=%s\n' "$([[ "$KEEP_FRAMES" == 1 ]] && printf YES || printf NO)"
