#!/usr/bin/env python3
"""Detached bounded prepare/render/deliver for the explicitly requested X revision."""
import json
import subprocess
import sys
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
STATE=Path('/root/.local/state/solum-codex/644af050bc09e8fe')
LAB=STATE/'vfx_inverse_lab_20261024'
OUT=ROOT/'_work/vfx_quality_pipeline_20261111_01/rune_circle03'
JOB=STATE/'RUNE_CIRCLE_REVISION_JOB.json'
def save(status,**kwargs):
    JOB.write_text(json.dumps(dict(status=status,output=str(OUT),updated=time.time(),**kwargs),indent=2)+'\n')
def main():
    save('COLD_PREPARATION_STARTED')
    code=subprocess.call([sys.executable,'tools/author_rune_circle.py','--output',str(OUT)],cwd=ROOT)
    if code:save('COLD_PREPARATION_FAILED',returncode=code);return code
    gpu=OUT/'gpu01';save('NATIVE_RENDER_LAUNCHING')
    command=[sys.executable,str(LAB/'src/run_bounded.py'),'--mission-budget','MCP_GATE_B','--render-memory-mib','640','--name','rune_belt_revision03','--seconds','180','--allow-unavailable-temperature','--',sys.executable,
        'tools/run_vfx_authoring_gpu_proof.py','--compiled','_work/vfx_quality_pipeline_20261111_01/resources_probe01/compile_sampler','--output',str(gpu),'--studio',str(OUT/'studio_runtime'),'--studio-control','--preview-profile',str(OUT/'studio_runtime/slash/preview.json'),
        '--runtime-carrier',str(OUT/'runtime_carrier.zip'),'--native','_work/vfx_programme_native_b1_app_02/libfilament-jni.so','--facing-native',str(LAB/'target_integration/construction_motion_jni_01/libsolum-vfx-facing.so'),'--stage-native','_work/vfx_stage_compiler_native_29/libsolum-vfx-stage-compiler.so','--stage-support-dir','_work/vfx_b1_20261108/scene_08/lib','--compiler-heap-mib','64','--dex-heap-mib','96','--allow-unavailable-temperature']
    native=subprocess.Popen(command,cwd=ROOT)
    capture=subprocess.Popen([sys.executable,'tools/capture_black_red_slash.py','--output',str(OUT),'--access',str(gpu/'control_access.json'),'--frames','110','--stages','4','--video-name','SOLUM_BLUE_RUNE_BELT_03','--delivery','SOLUM_RUNE_CIRCLE'],cwd=ROOT)
    save('NATIVE_RENDER_RUNNING',guard_pid=native.pid,capture_pid=capture.pid)
    rc=native.wait()
    if rc and capture.poll() is None:capture.terminate()
    cc=capture.wait()
    video=Path('/storage/emulated/0/Download/SOLUM_RUNE_CIRCLE/SOLUM_BLUE_RUNE_BELT_03.mp4')
    if rc==cc==0 and video.is_file():
        sent=subprocess.call([sys.executable,'tools/send_telegram_media.py','--video',str(video),'--caption','Ленты вывернуты на 90°: теперь это пояса вокруг колец, а не плоские обручи. Символы движутся вдоль лент; наклон X, внешний диаметр и синяя аура сохранены. Реальный рендер SOLUM.'],cwd=ROOT)
        save('VIDEO_READY',video=str(video),telegram_returncode=sent)
    else:save('FAILED_NO_COMPLETE_VIDEO',gpu_returncode=rc,capture_returncode=cc)
    return rc or cc
if __name__=='__main__':raise SystemExit(main())
