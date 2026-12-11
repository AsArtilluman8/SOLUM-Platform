#!/usr/bin/env python3
"""Bounded actual-MCP/native frames -> review clip. Not a performance/AAA verdict."""
import argparse
import hashlib
import json
import shutil
import subprocess
import time
from pathlib import Path
from check_vfx_mcp_bundle import Mcp

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path,data):path.write_text(json.dumps(data,indent=2)+'\n')

def native_frame(client,sid,revision,*,action=None,startup=False):
    """Bounded readiness after attach/restart. Never skip a later clip frame."""
    for attempt in range(13 if startup else 1):
        try:
            return client.call('vfx.preview',session_id=sid,expected_revision=revision,
                **({'action':'step'if attempt else action}if attempt or action else{}))
        except ValueError as error:
            if not startup or attempt==12 or 'VFX_PREVIEW_NATIVE_GPU_EXECUTION_UNPROVEN'not in str(error):raise

def main(out,access,*,frame_count=24,expected_stages=6,video_name='BLACK_RED_SLASH_NATIVE_REVIEW',delivery='SOLUM_VFX_MCP_GATE_B',contact_sheet=False):
    if not 4<=frame_count<=116 or not 1<=expected_stages<=32:
        raise ValueError('BOUNDED_CAPTURE_RANGE')
    if not video_name.replace('_','').isalnum() or not delivery.replace('_','').isalnum():
        raise ValueError('BOUNDED_DELIVERY_NAME')
    receipt=dict(status='WAITING_NATIVE_HOST',gpu_executed=False,visual_verdict='NOT_REVIEWED',performance='NOT_MEASURED')
    save(out/'VIDEO_JOB.json',receipt)
    deadline=time.monotonic()+135
    while not access.is_file():
        result=access.parent/'run_receipt.json'
        if result.is_file():
            state=json.loads(result.read_text())
            if state.get('status') in ('FAIL','FAILED','STOPPED'):
                receipt.update(status='FAILED',owner='GATE_B_CAPTURE',reason='NATIVE_HOST_REJECTED_BEFORE_ACCESS',
                    upstream=str(result),action='NO_VIDEO_FROM_OLD_IMAGES')
                save(out/'VIDEO_JOB.json',receipt);return 2
        if time.monotonic()>deadline:
            receipt.update(status='FAILED',owner='GATE_B_CAPTURE',reason='NATIVE_HOST_ACCESS_TIMEOUT',action='NO_VIDEO_FROM_OLD_IMAGES')
            save(out/'VIDEO_JOB.json',receipt);return 2
        time.sleep(1)
    client=Mcp(out,out/'projects',access);frames=[];folder=out/'frames';folder.mkdir(exist_ok=False)
    try:
        opened=client.call('vfx.open',project='slash',document='effect.svfx',pack='resources.svfxpack',preview_profile='preview.json')
        sid=opened['session_id'];revision=opened['inspection']['document_revision']
        if contact_sheet:
            # Warm only actual initial admission;never substitute an old PNG.
            native_frame(client,sid,revision,startup=True)
            captured=client.call('vfx.capture',session_id=sid,expected_revision=revision,steps=[0,4,8],sheet=True)
            save(out/'MCP_CAPTURE_RECEIPT.json',captured)
            shutil.copyfile(captured['sheet']['image'],out/'MCP_CONTACT_SHEET.png')
        for index in range(frame_count):
            row=native_frame(client,sid,revision,
                action='step'if index else'restart'if contact_sheet else None,startup=index==0)
            proof=row['evidence'];native=proof['native_execution']
            if proof['backend_actual']!='VULKAN' or not native['native_gpu_stage_executed'] or native['native_gpu_stages']!=expected_stages or native['native_gpu_accepted_stages']!=expected_stages:
                raise ValueError('CURRENT_EXPECTED_NATIVE_STAGE_EXECUTION_REQUIRED')
            image=folder/('%04d.png'%index);shutil.copyfile(row['image'],image)
            frames.append(dict(path=image.name,sha256=sha(image),age_seconds=proof['age_seconds'],evidence=proof))
            receipt.update(status='CAPTURING_NATIVE',gpu_executed=True,frames=len(frames));save(out/'VIDEO_JOB.json',receipt)
        client.call('vfx.close',session_id=sid)
        differences=[frames[i]['age_seconds']-frames[i-1]['age_seconds']for i in range(1,len(frames))]
        if any(abs(value-.035)>.002 for value in differences):raise ValueError('NATIVE_CAPTURE_TIME_SEQUENCE_MISMATCH')
        if len({row['sha256']for row in frames})<4:raise ValueError('INSUFFICIENT_NATIVE_TEMPORAL_IMAGE_CHANGE')
        video=out/(video_name+'.mp4')
        subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-threads','1','-framerate','200/7','-i',str(folder/'%04d.png'),
            '-c:v','libx264','-preset','veryfast','-crf','17','-pix_fmt','yuv420p','-threads','1','-movflags','+faststart',str(video)],check=True,timeout=45)
        destination=Path('/storage/emulated/0/Download')/delivery;destination.mkdir(exist_ok=True)
        target=destination/video.name
        if target.exists():raise ValueError('DELIVERY_EXISTS_NO_OVERWRITE')
        shutil.copyfile(video,target)
        if contact_sheet:shutil.copyfile(out/'MCP_CONTACT_SHEET.png',destination/(video_name+'_CONTACT.png'))
        receipt.update(status='NATIVE_REVIEW_VIDEO_READY_NOT_ART_ACCEPTED',frames=frames,video=str(target),video_sha256=sha(video),
            encoded_fps='200/7, not measured runtime FPS',capture_start_seconds=frames[0]['age_seconds'],capture_end_seconds=frames[-1]['age_seconds'],
            scope='Single front view; initial native readiness warm-up excluded; no complete Gate B/C/AAA claim')
        save(destination/'VIDEO_RECEIPT.json',receipt)
    except Exception as error:
        receipt.update(status='FAILED',owner='GATE_B_CAPTURE',reason=str(error),frames=frames,action='KEEP_EVIDENCE_NO_FAKE_VIDEO')
    finally:
        save(out/'VIDEO_TRANSCRIPT.json',client.rows);client.close()
        from vfx_graph_warm_preview import WarmNativePreview
        try:WarmNativePreview(access)._request(dict(command='stop'))
        except (OSError,ValueError):pass
        save(out/'VIDEO_JOB.json',receipt)
    print(json.dumps(dict(status=receipt['status'],frames=len(frames))),flush=True)
    return 0 if receipt['status']=='NATIVE_REVIEW_VIDEO_READY_NOT_ART_ACCEPTED'else 1

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);parser.add_argument('--access',type=Path,required=True)
    parser.add_argument('--frames',type=int,default=24);parser.add_argument('--stages',type=int,default=6)
    parser.add_argument('--video-name',default='BLACK_RED_SLASH_NATIVE_REVIEW');parser.add_argument('--delivery',default='SOLUM_VFX_MCP_GATE_B')
    parser.add_argument('--contact-sheet',action='store_true',help='Exercise bounded MCP capture before video;restart so capture does not offset clip time')
    args=parser.parse_args();raise SystemExit(main(args.output.resolve(),args.access.resolve(),frame_count=args.frames,
        expected_stages=args.stages,video_name=args.video_name,delivery=args.delivery,contact_sheet=args.contact_sheet))
