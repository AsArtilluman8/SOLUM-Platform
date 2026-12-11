"""Independent decoded-pixel comparison; no Conductor/recorder assertions as visual truth."""
import json
import math
from pathlib import Path
import subprocess
import sys
import numpy as np
import re

root=Path(sys.argv[1])
cases=json.loads((root/'result.json').read_text())['cases']
frames=cases[0]['frames']
assert [case['mode'] for case in cases]==['A0','B','A1'], 'NEEDS_A0_B_A1'
candidate=Path(sys.argv[2]) if len(sys.argv)>2 else None
broot=candidate/'B' if candidate else root/'B'
if candidate:
    changed=json.loads((candidate/'result.json').read_text())['cases']
    assert len(changed)==1 and changed[0]['mode']=='B' and changed[0]['frames']==frames
    cases[1]=changed[0]
# A codec-only fix may reuse SOURCE: no renderer/camera/material/simulation changes.
allowed_codec_files={'tools/device_reality_lab/probes/SolumReelEncoder.java',
                     'tools/device_reality_lab/probes/SolumReelRecorder.java'} if candidate else set()
def render_manifest(path):
    return [row for row in path.read_text().splitlines() if row.split(maxsplit=1)[1] not in allowed_codec_files]
assert render_manifest(root/'A0/proof_source.sha256')==render_manifest(broot/'proof_source.sha256')==render_manifest(root/'A1/proof_source.sha256'), 'SOURCE_RENDER_INPUTS_CHANGED'

def rgb(path, index=None):
    command=['ffmpeg','-v','error','-threads','1','-i',str(path)]
    if index is not None:command+=['-vf',fr'select=eq(n\,{index})']
    command+=['-filter_threads','1','-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-']
    raw=subprocess.check_output(command)
    assert len(raw)==720*1280*3, 'DECODED_RASTER_CHANGED'
    return np.frombuffer(raw,dtype=np.uint8).reshape(1280,720,3).astype(np.int16)

samples=[]
for index in [0,frames//2,frames-1]:
    a=rgb(root/'A0/projectile_frames'/f'frame_{index:03d}.png')
    a1=rgb(root/'A1/projectile_frames'/f'frame_{index:03d}.png')
    b=rgb(broot/'projectile_frames'/f'frame_{index:03d}.png')
    decoded_b=rgb(broot/'reel.mp4',index)
    decoded_a=rgb(root/'A0/source.mp4',index)
    delta=(decoded_b-a).astype(np.float32)
    mse=float(np.mean(delta*delta));psnr=99 if mse==0 else 10*math.log10(255**2/mse)
    row={'frame':index,'source_restore_max_pixel_delta':int(np.max(np.abs(a-a1))),
         'surface_readback_max_pixel_delta':int(np.max(np.abs(a-b))),
         'hardware_decode_mae':float(np.mean(np.abs(delta))),
         'source_software_decode_mae':float(np.mean(np.abs(decoded_a-a))),
         'hardware_decode_psnr_db':psnr}
    samples.append(row)
quality=all(x['source_restore_max_pixel_delta']==0 and x['surface_readback_max_pixel_delta']==0
    and x['hardware_decode_psnr_db']>=35 and x['hardware_decode_mae']<=max(2,x['source_software_decode_mae']*2)
    for x in samples)
pts=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v',
    '-show_frames','-show_entries','frame=best_effort_timestamp_time','-of','json',str(broot/'reel.mp4')]))['frames']
pts_valid=len(pts)==frames and all(abs(float(row['best_effort_timestamp_time'])-i/60)<.00002 for i,row in enumerate(pts))
stats=(candidate or root)/'all_frame_psnr.txt'
subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-threads','1','-i',str(root/'A0/source.mp4'),
    '-threads','1','-i',str(broot/'reel.mp4'),'-filter_complex_threads','1','-lavfi',
    '[0:v]format=gbrp[a];[1:v]format=gbrp[b];[a][b]psnr=stats_file='+str(stats),'-f','null','-'],check=True)
all_psnr=[float(re.search(r'psnr_avg:([\d.]+|inf)',line).group(1)) for line in stats.read_text().splitlines()]
all_frames_valid=len(all_psnr)==frames and min(all_psnr)>=35
quality=quality and pts_valid and all_frames_valid
source=(cases[0]['wall_seconds']+cases[2]['wall_seconds'])/2
gain=source/cases[1]['wall_seconds']
def cache_mode(directory):
    for line in (directory/'proof_command.txt').read_text().splitlines():
        if line.startswith('REEL_DEX_CACHE='):return line.split()[0].split('=')[1]
    return 'DISABLED'
preparation_parity=cache_mode(root/'A0')==cache_mode(broot)==cache_mode(root/'A1')
report={'quality_gate_three_samples':'PASS' if quality else 'FAIL','samples':samples,
        'source_reused_from':str(root) if candidate else None,
        'codec_only_allowed_source_differences':sorted(allowed_codec_files),
        'end_to_end_speedup':gain if preparation_parity else None,
        'preparation_parity':'PASS' if preparation_parity else 'COLD_VS_WARM_NOT_COMPARABLE',
        'includes_compile_and_resource_preparation':True,
        'multiple_times_value_gate':'PASS' if quality and preparation_parity and gain>=2 else 'NOT_PROVEN',
        'user_visual_verdict':'PENDING','all_frame_compressed_reference_psnr_min_db':min(all_psnr),
        'all_frame_compressed_reference_quality':'PASS' if all_frames_valid else 'FAIL',
        'all_frame_pts':'PASS' if pts_valid else 'FAIL',
        'sustained_thermal_safety':'NOT_PROVEN_BY_SHORT_TEST'}
((candidate or root)/'quality_result.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
if not quality:raise SystemExit(1)
