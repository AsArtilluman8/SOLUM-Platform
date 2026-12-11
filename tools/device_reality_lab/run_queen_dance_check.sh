#!/usr/bin/env bash
set -euo pipefail
motion_state=/root/.local/state/solum-codex/644af050bc09e8fe
motion_pilot=/storage/emulated/0/Download/SOLUM_QUEEN_TRIAL/MOTION_PILOT_20261014
motion_source=/storage/emulated/0/Download/SOLUM_CAMERA_PREVIS/REFERENCE_FULL_ORIGINAL.mp4
# One uninterrupted front dance shot, central subject. Wait for the existing
# recorder before CPU extraction as well; no concurrent capture/render load.
exec 9>"$motion_state/reel_probe_v1/recording.lock"
flock -x 9
ffmpeg -v error -threads 1 -filter_threads 1 -ss 26.033333333333333 -i "$motion_source" -t 0.9 -vf fps=30 -c:v libx264 -threads 1 -preset fast -crf 18 -c:a aac -b:a 128k -movflags +faststart "$motion_pilot/09_DANCE_HUMAN_REFERENCE.mp4"
LD_LIBRARY_PATH="$motion_state/queen_motion_env/native/usr/lib/aarch64-linux-gnu" "$motion_state/queen_motion_env/bin/python" tools/device_reality_lab/queen_motion_mediapipe.py "$motion_source" "$motion_pilot/pose_landmarker_full.task" "$motion_pilot/observations_dance_front.json" --start 26.033333333333333 --seconds .9 --roi-x .30 .70
python3 tools/device_reality_lab/queen_motion_pilot.py "$motion_pilot/observations_dance_front.json" "$motion_pilot/candidate_dance_bodyguard_v2" --refine --heading-degrees 0 --joint-limits "$motion_pilot/body_joint_limits_v2.json" --trim-missing-prefix
flock -u 9
exec 9>&-
python3 tools/device_reality_lab/queen_motion_render.py "$motion_pilot/candidate_dance_bodyguard_v2/scene_fixture.json" "$motion_pilot/candidate_dance_bodyguard_v2/camera.json" "$motion_pilot/CHECK_04_DANCE_BODYGUARD" --frames 50 --start 26.066666666666666 --rest-ms 400 --queue
