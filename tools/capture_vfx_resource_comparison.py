#!/usr/bin/env python3
"""Actual native pair at equal simulation ages; no composite masquerading as GPU output."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import time
from check_vfx_mcp_bundle import Mcp
from vfx_graph_warm_preview import WarmNativePreview

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--access',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();deadline=time.monotonic()+135
    while not a.access.is_file():
        if time.monotonic()>deadline:raise RuntimeError('NATIVE_ACCESS_NOT_READY')
        time.sleep(1)
    client=Mcp(out,out/'projects',a.access);evidence=[];folder=out/'frames';folder.mkdir(exist_ok=False)
    result=dict(status='STARTED',art_verdict='UNASSESSED',gpu_executed=False)
    try:
        for variant in ('source','test'):
            opened=client.call('vfx.open',project=variant,document='effect.svfx',pack='resources.svfxpack',preview_profile='preview.json')
            sid=opened['session_id'];revision=opened['inspection']['document_revision'];saved=0
            for step in range(25):
                try:row=client.call('vfx.preview',session_id=sid,expected_revision=revision,**({'action':'step'} if step else {}))
                except ValueError as e:
                    if step<3 and 'VFX_PREVIEW_NATIVE_GPU_EXECUTION_UNPROVEN' in str(e):continue
                    raise
                proof=row['evidence'];age=proof['age_seconds'];native=proof['native_execution']
                assert proof['backend_actual']=='VULKAN' and native['native_gpu_stage_executed'] and native['native_gpu_accepted_stages']==2,'TWO_REAL_NATIVE_STAGES_REQUIRED'
                for wanted in (.28,.42,.63):
                    if abs(age-wanted)<.002:
                        target=folder/(variant+'_'+str(round(wanted*100))+'.png');shutil.copyfile(row['image'],target)
                        evidence.append(dict(variant=variant,age_seconds=age,path=str(target),sha256=hashlib.sha256(target.read_bytes()).hexdigest(),evidence=proof));saved+=1
                if saved==3:break
            assert saved==3,'MATCHED_AGES_NOT_CAPTURED'
            client.call('vfx.close',session_id=sid)
        result.update(status='NATIVE_RESOURCE_PAIR_CAPTURED_NOT_ART_ACCEPTED',gpu_executed=True,frames=evidence)
    except Exception as e:
        result.update(status='FAILED',OWNER='RESOURCE_COMPARISON_CAPTURE',REASON_CODE=str(e)[:1800],
            ACTION_TAKEN='KEEP_ACTUAL_PARTIAL_FRAMES_NO_FAKE_PAIR',frames=evidence)
        raise
    finally:
        (out/'CAPTURE_RECEIPT.json').write_text(json.dumps(result,indent=2)+'\n')
        (out/'CAPTURE_TRANSCRIPT.json').write_text(json.dumps(client.rows,indent=2)+'\n');client.close()
        try:WarmNativePreview(a.access)._request(dict(command='stop'))
        except (OSError,ValueError):pass
    print(json.dumps(dict(status=result['status'],frames=len(evidence))))

if __name__=='__main__':main()
