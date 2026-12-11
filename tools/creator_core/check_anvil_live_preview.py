#!/usr/bin/env python3
"""Validate the persistent MCP viewport with an actual editable portrait and two readbacks."""
from copy import deepcopy
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

from check_anvil_architecture import MCP,save
from check_anvil_pins_portrait import OUT


def main():
    doc=json.loads((OUT/'portrait.anvil.scene.json').read_text())
    recipe=json.loads((OUT/'portrait.recipe.json').read_text())
    portrait=OUT/'live_viewport';portrait.mkdir(exist_ok=True)
    with subprocess.Popen([sys.executable,str(MCP),'serve-stdio'],text=True,
        stdin=subprocess.PIPE,stdout=subprocess.PIPE) as mcp:
        def call(name,expect=None,**args):
            t=time.monotonic()
            request=dict(jsonrpc='2.0',id=1,method='tools/call',params=dict(name='anvil.preview.'+name,
                arguments=dict(args,dry_run=False)))
            mcp.stdin.write(json.dumps(request)+'\n');mcp.stdin.flush()
            raw=json.loads(mcp.stdout.readline())
            r=json.loads(raw['result']['content'][0]['text'])
            if expect:
                assert r['errors']==[expect],r
                return r
            assert r['ok'],r
            return dict(r['result'],mcp_end_to_end_ms=round(1000*(time.monotonic()-t)))
        # Review palette is applied separately by the caller. For this test only,
        # ramp roots are used as constant colors so the viewport test is not a material claim.
        palette=deepcopy(recipe['palette'])
        for k,v in recipe['color_ramps'].items(): palette[k][:3]=v['root']
        first=call('open',document=doc,palette=palette,camera=dict(yaw=-8,elevation=3.3,
                  target=[0,1.643,.03],distance=1.91))
        session=first['session']
        try:
            def copy(name,result):
                already=Path(result['frame_path']).read_bytes()
                assert hashlib.sha256(already).hexdigest()==result['frame_sha256']
                (portrait/name).write_bytes(already)
            copy('before.png',first)
            entity=recipe['parts']['hair.fringe.loop']
            patch=deepcopy(next(o for o in doc['entities'] if o['id']==entity))
            patch['finish']['knots'][2][1]+=.047
            ops=[dict(op='replace',prism=patch)]
            call('apply',expect='SCENE_REVISION_STALE',session=session,
                 expected_revision=doc['revision']-1,operations=ops)
            assert hashlib.sha256(Path(first['frame_path']).read_bytes()).hexdigest()==first['frame_sha256']
            second=call('apply',session=session,expected_revision=doc['revision'],operations=ops)
            assert second['worker_pid']==first['worker_pid'] and second['frame_index']==1
            assert second['changed_ids']==[entity] and second['retained_renderables']==len(doc['entities'])-1
            assert second['loaded_renderables']==1 and second['frame_sha256']!=first['frame_sha256']
            assert second['revision']==doc['revision']+1
            copy('after.png',second)
            previous=deepcopy(next(o for o in doc['entities'] if o['id']==entity))
            third=call('apply',session=session,expected_revision=second['revision'],operations=[dict(op='replace',prism=previous)])
            assert third['worker_pid']==first['worker_pid'] and third['frame_index']==2 and third['loaded_renderables']==1
            copy('restored.png',third)
            call('apply',expect='SCENE_REVISION_STALE',session=session,expected_revision=second['revision'],operations=ops)
            report=dict(owner='ANVIL_LIVE_PREVIEW',status='DEVICE_VULKAN_PERSISTENT_DELTA_PASS',
                same_worker=True,viewport_resolution='1280x720',stale_rejected=True,
                frames=[{k:v for k,v in r.items() if k not in ('frame_path','document','session')} for r in (first,second,third)],
                editor_apk=False,continuous_stream=False)
        finally:
            call('close',session=session)
            mcp.stdin.close()
            assert mcp.wait(timeout=8)==0
        save(portrait/'receipt.json',report)
        print(json.dumps(report))


if __name__=='__main__':
    main()
