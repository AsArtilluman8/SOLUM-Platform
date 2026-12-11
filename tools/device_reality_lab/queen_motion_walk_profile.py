"""Conservative walking override, separate from general gesture joint limits."""
import argparse
import json
from pathlib import Path

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();profile=json.loads(a.source.read_text())
    profile['authority']='CONSERVATIVE_WALK_POLICY_NO_OVERHEAD_ARM_TWIST_NOT_CAPTURED_ANATOMY'
    for e in profile['entries']:
        if e['bone'] in ('upperarm_l','upperarm_r'):
            e['maximum_twist_degrees']=45
    a.output.write_text(json.dumps(profile,indent=2))
