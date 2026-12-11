"""Transport acceptance from independently decoded videos and immutable capture samples."""
import json
from pathlib import Path
import re
import subprocess
import sys
from reel_compile_cache import digest

root=Path(sys.argv[1]);reference=Path(sys.argv[2])
state=json.loads((root/'recording_state.json').read_text())
assert state['status']=='COMPLETE' and state['frame_count']==180
run=sorted(root.glob('run_*'))[-1]
matched=[]
for frame in [0,90,179]:
    exact=digest(run/'projectile_frames'/f'frame_{frame:03d}.png')==digest(reference/'A0/projectile_frames'/f'frame_{frame:03d}.png')
    matched.append(exact)
stats=root/'raw_reference_psnr.txt'
subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-threads','1','-i',str(reference/'A0/source.mp4'),
    '-threads','1','-i',str(root/'Reel.mp4'),'-filter_complex_threads','1','-lavfi',
    '[0:v]format=gbrp[a];[1:v]format=gbrp[b];[a][b]psnr=stats_file='+str(stats),'-f','null','-'],check=True)
values=[float(re.search(r'psnr_avg:([\d.]+|inf)',line).group(1)) for line in stats.read_text().splitlines()]
result={'raw_samples_exact':matched,'compared_frames':len(values),'minimum_rgb_psnr_db':min(values),
    'size_bytes':state['video_bytes'],'size_budget_3sec_bytes':4*1024**2,'user_visual_verdict':'PENDING'}
passed=all(matched) and len(values)==180 and min(values)>=35 and state['video_bytes']<=4*1024**2
result['quality_and_size']='PASS' if passed else 'FAIL'
(root/'quality_result.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2))
if not passed:raise SystemExit(1)
