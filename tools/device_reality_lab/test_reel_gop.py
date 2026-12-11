"""Catch the observed Android encoder all-I-frame storage regression."""
import json
import subprocess
import sys
data=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v',
    '-show_entries','frame=pict_type','-of','json',sys.argv[1]]))['frames']
assert len(data)>=6, 'TOO_SHORT_FOR_GOP_CONTROL'
keyframes=sum(row['pict_type']=='I' for row in data)
assert keyframes<=max(2,len(data)//30+2), ('RUNAWAY_ALL_I_GOP',keyframes,len(data))
print('REEL_GOP_STORAGE_CONTROL=PASS',keyframes,'/',len(data))
