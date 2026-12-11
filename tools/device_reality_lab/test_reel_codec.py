"""Actual device boundary: lost frames, wrong PTS or blank colors must fail."""
import json
import subprocess
import sys
from pathlib import Path

target = Path(sys.argv[1])
assert target.is_file(), 'REEL_NOT_IMPLEMENTED_OR_NO_FINAL_VIDEO'
info = json.loads(subprocess.check_output([
    'ffprobe', '-v', 'error', '-count_frames', '-show_streams', '-of', 'json', str(target)]))
stream = info['streams'][0]
assert (stream['width'], stream['height']) == (320, 240), stream
assert int(stream['nb_read_frames']) == 6, stream
frames = json.loads(subprocess.check_output([
    'ffprobe', '-v', 'error', '-select_streams', 'v', '-show_frames',
    '-show_entries', 'frame=best_effort_timestamp_time', '-of', 'json', str(target)]))['frames']
times = [float(x['best_effort_timestamp_time']) for x in frames]
for i, t in enumerate(times):
    assert abs(t-i/60) < 0.00002, times
raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-threads', '1', '-i', str(target),
    '-vf', 'scale=1:1', '-filter_threads', '1', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'])
assert len(raw) == 18
for i in range(6):
    channels = raw[i*3:(i+1)*3]
    assert channels[i % 3] > 180 and max(channels[j] for j in range(3) if j != i % 3) < 70, (i, list(channels))
print('REEL_CODEC_6_FRAMES_PTS_COLORS=PASS')
