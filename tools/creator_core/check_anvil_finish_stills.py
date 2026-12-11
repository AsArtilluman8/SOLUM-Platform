#!/usr/bin/env python3
"""Review the three new native recipes through the existing pinned Vulkan still runner."""
import json
import os
from pathlib import Path
import re
import struct
import sys

from check_anvil_finish_workflow import OUT
from render_anvil_stills import APK, BASE, LIB, SOURCE, reuse_overlay, run, sha, stage_engine_jni, thermal_admission

NATIVE_SCREEN_PROOF = re.compile(
    r"^LAYOUT_READBACK_PASS backend=VULKAN renderables=(\d+) extent=1280x720"
    r" simulation=NOT_EXECUTED review=ao-compact shadowing=true ao=true radius=0\.55"
    r" resolution=0\.5 upsampling=LOW map=1024 normalBias=1\.0 constantBias=0\.001"
    r" shadowFilter=PCF casterExclusions=0$",re.M)


def main():
    if len(sys.argv)!=3 or not re.fullmatch(r'anvil_finish_bench_\d{2}',sys.argv[1]) or not re.fullmatch(r'vulkan_\d{2}',sys.argv[2]):
        raise ValueError('REQUIRES_BENCH_ID_VULKAN_RUN_ID')
    parent=OUT.parent/sys.argv[1]
    truth=json.loads((parent/'receipt.json').read_text())
    if truth['owner']!='ANVIL_FINISH_WORKFLOW' or not (truth['stable_ids'] and truth['save_reopen']):
        raise ValueError('CANONICAL_REOPEN_RECEIPT_NOT_ADMITTED')
    dst=parent/sys.argv[2]
    dst.mkdir(exist_ok=False)
    receipt=dict(OWNER='ANVIL_FINISH_STILLS',EXPECTED='CANONICAL_SOURCE_AND_VULKAN_PNG',
        INPUT_STATE=sys.argv[1],frames={},actual='NOT_STARTED',reviews='OBJECT_ONLY_NOT_CITY')
    try:
        thermal_admission(dst)
        jni,identity=stage_engine_jni()
        identity.update(runner_source_sha256=sha(SOURCE),apk_sha256=sha(APK))
        dex=reuse_overlay(BASE/'portrait_brunette_04','portrait_shadow_release_01',identity)
        receipt.update(identity,overlay_sha256=sha(dex))
        env=dict(os.environ,CLASSPATH=f'{dex}:{APK}',LD_LIBRARY_PATH=f'{jni}:{LIB}:/system/lib64:/vendor/lib64',
                 SOLUM_ANVIL_EXPECTED_JNI_SUFFIX=f'/{jni.name}/libfilament-jni.so')
        for view in ('detail','front'):
            for name,spec in truth['models'].items():
                guard=thermal_admission(dst)
                source=parent/name/(view+'.glb')
                image=dst/f'{name}_{view}.png'
                if not 0<source.stat().st_size<8*2**20 or sha(source)!=spec['actual_views'][view]['sha256']:
                    raise ValueError('ANVIL_STILL_SOURCE_MISMATCH '+name)
                trace=run(['/system/bin/app_process','-Xmx128m','/system/bin','com.solum.engine.vfx.WaterLayoutStill',
                    source,image,'ao-compact'],dst,f'{name}_{view}',env,timeout=25)
                m=NATIVE_SCREEN_PROOF.search(trace)
                if not m or int(m[1])!=spec['solids'] or 'LAYOUT_JNI_CANDIDATE_MAPPED' not in trace.splitlines():
                    raise ValueError('ANVIL_STILL_PNG_NOT_VERIFIED '+name)
                with image.open('rb') as f: h=f.read(24)
                if h[:8]!=b'\x89PNG\r\n\x1a\n' or struct.unpack('>II',h[16:24])!=(1280,720):
                    raise ValueError('ANVIL_STILL_FORMAT_UNEXPECTED '+name)
                receipt['frames'][image.name]=dict(backend='VULKAN',glb_sha256=sha(source),png_sha256=sha(image),
                    revision=spec['revision'],parts=spec['solids'],guard=guard)
                (dst/'device_stills.json').write_text(json.dumps(receipt,indent=2)+'\n')
                print(image,flush=True)
        receipt.update(REASON_CODE='READBACK_PASS',ACTUAL='SIX_DEVICE_PNGS',ACTION_TAKEN='REVIEW_BEFORE_DELIVERY')
    except Exception as e:
        receipt.update(REASON_CODE=str(e),ACTUAL='INCOMPLETE',ACTION_TAKEN='KEEP_ONLY_HASH_VERIFIED_PARTIAL_PROOF')
        raise
    finally:
        (dst/'device_stills.json').write_text(json.dumps(receipt,indent=2)+'\n')


if __name__=='__main__':main()
