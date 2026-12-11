#!/usr/bin/env python3
"""One bounded prepare -> existing native capture job; no retries or fake frames."""
import argparse,hashlib,json,shutil,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
STATE=Path('/root/.local/state/solum-codex/644af050bc09e8fe')
LAB=STATE/'vfx_inverse_lab_20261024'
OUT=ROOT/'_work/vfx_demonic_descent_20261110_02'
JOB=STATE/'pinterest_667377238530580700/DEMONIC_JOB.json'
def save(status,**extra):
    row=dict(status=status,output=str(OUT),updated_unix=time.time(),art_verdict='NOT_ACCEPTED',**extra)
    JOB.write_text(json.dumps(row,indent=2)+'\n')
    if OUT.is_dir():(OUT/'LAUNCH_JOB.json').write_text(json.dumps(row,indent=2)+'\n')
def main(rerender=False):
    if OUT.exists() and not rerender:raise ValueError('FRESH_OUTPUT_REQUIRED')
    guard=[sys.executable,str(LAB/'src/run_bounded.py'),'--mission-budget','MCP_GATE_B']
    if rerender:
        receipt=json.loads((OUT/'PREPARE_RECEIPT.json').read_text())
        if receipt['document_sha256']!=hashlib.sha256((OUT/'projects/slash/effect.svfx').read_bytes()).hexdigest():
            raise ValueError('SAVED_DOCUMENT_IDENTITY_CHANGED')
        for name in ('VIDEO_JOB.json','LAUNCH_JOB.json'):
            shutil.copyfile(OUT/name,OUT/(name+'.memory_stop'))
        (OUT/'frames').rename(OUT/'frames_stopped19')
        # GPU state was destroyed; old frames cannot establish a resumed state.
        # Full deterministic replay avoids stitching uncertain state histories.
    else:
        save('COLD_AUTHORING_STARTED')
        code=subprocess.call(guard+['--cpu-check','--name','demonic_prepare02','--seconds','180','--',sys.executable,
            'tools/author_demonic_descent.py','--output',str(OUT)],cwd=ROOT)
        if code:save('FAILED_COLD_AUTHORING',returncode=code);return code
    gpu=OUT/('gpu02' if rerender else 'gpu01')
    gpu_guard=guard+(['--render-memory-mib','768'] if rerender else [])
    save('NATIVE_RENDER_LAUNCHING')
    native=subprocess.Popen(gpu_guard+['--name','demonic_gpu03' if rerender else 'demonic_gpu02','--seconds','180','--allow-unavailable-temperature','--',sys.executable,
        'tools/run_vfx_authoring_gpu_proof.py','--compiled','_work/vfx_mcp_native_a2_20261109_compile_03',
        '--output',str(gpu),'--studio',str(OUT/'studio_runtime'),'--studio-control',
        '--preview-profile',str(OUT/'studio_runtime/slash/preview.json'),'--runtime-carrier',str(OUT/'runtime_carrier.zip'),
        '--native','_work/vfx_programme_native_b1_app_02/libfilament-jni.so',
        '--facing-native',str(LAB/'target_integration/construction_motion_jni_01/libsolum-vfx-facing.so'),
        '--stage-native','_work/vfx_stage_compiler_native_29/libsolum-vfx-stage-compiler.so',
        '--stage-support-dir','_work/vfx_b1_20261108/scene_08/lib','--compiler-heap-mib','64','--dex-heap-mib','96',
        '--allow-unavailable-temperature'],cwd=ROOT)
    capture=subprocess.Popen([sys.executable,'tools/capture_black_red_slash.py','--output',str(OUT),
        '--access',str(gpu/'control_access.json'),'--frames','110','--stages','12',
        '--video-name','DEMONIC_DESCENT_RESOURCE_PASS1','--delivery','SOLUM_CRIMSON_DESCENT'],cwd=ROOT)
    save('NATIVE_RENDER_STARTED',guard_pid=native.pid,capture_pid=capture.pid)
    gpu_code=native.wait()
    if gpu_code and capture.poll() is None:capture.terminate()
    capture_code=capture.wait()
    save('VIDEO_READY_USER_VERDICT_PENDING' if gpu_code==capture_code==0 else 'FAILED_NO_ACCEPTED_NEW_VIDEO',
        gpu_returncode=gpu_code,capture_returncode=capture_code,
        video='/storage/emulated/0/Download/SOLUM_CRIMSON_DESCENT/DEMONIC_DESCENT_RESOURCE_PASS1.mp4')
    return 0 if gpu_code==capture_code==0 else 1
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--rerender',action='store_true')
    raise SystemExit(main(parser.parse_args().rerender))
