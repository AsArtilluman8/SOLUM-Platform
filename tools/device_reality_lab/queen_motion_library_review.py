"""Collect only verified Queen library previews; labels never claim donor styles."""
import argparse
import json
from pathlib import Path
import subprocess
from queen_motion_continuation_video import inspect,digest

CLIPS=[('01_WALK_FEMALE_LOOP','WALK FEMALE - IN PLACE'),
       ('02_DANCE_REACH_HIP','DANCE REACH HIP - CANDIDATE'),
       ('03_DANCE_BODY_ROLL','DANCE BODY ROLL - CANDIDATE'),
       ('04_REJECT','REJECT'),('05_CONFUSED','CONFUSED'),('06_INTERACT','INTERACT')]


def collect(root):
    output=root/'00_QUEEN_READY_MOTION_REVIEW.mp4'
    if output.exists():raise FileExistsError(output)
    rows=[];inputs=[];filters=[];offset=0
    for i,(folder,label) in enumerate(CLIPS):
        path=root/'V3'/folder;video=path/'01_REVIEW.mp4'
        recipe=json.loads((path/'motion_recipe.json').read_text())
        capture=json.loads((path/'capture_plan.json').read_text())
        audit=json.loads((path/'video_audit.json').read_text())
        if capture['glb_sha256']!=recipe['candidate_sha256'] or digest(path/'queen_repaired.glb')!=recipe['candidate_sha256']:
            raise ValueError('REVIEW_GEOMETRY_IDENTITY:'+folder)
        if digest(video)!=audit['combined']['sha256']:raise ValueError('REVIEW_VIDEO_IDENTITY:'+folder)
        count=recipe['samples']-1
        if audit['combined']['frames']!=count:raise ValueError('REVIEW_FRAME_COUNT:'+folder)
        rows.append({'label':label,'clip':recipe['clip'],'file':str(video),'start_seconds':offset/60,
            'frames':count,'video_sha256':audit['combined']['sha256'],'recipe':str(path/'motion_recipe.json')})
        offset+=count;inputs.extend(['-threads','1','-i',str(video)])
        filters.append('[%d:v]drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:text=%s:fontcolor=white:fontsize=28:box=1:boxcolor=black@0.65:x=20:y=20,setpts=PTS-STARTPTS[v%d]'%(i,label,i))
    filters.append(''.join('[v%d]'%i for i in range(len(CLIPS)))+'concat=n=6:v=1:a=0[v]')
    subprocess.run(['ffmpeg','-v','error','-n','-filter_complex_threads','1',*inputs,
        '-filter_complex',';'.join(filters),'-map','[v]','-an','-c:v','libx264','-threads','1',
        '-preset','fast','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(output)],check=True)
    result={'schema':'solum.ready-motion-review/v1','combined':inspect(output,offset),'clips':rows,
        'status':'RETARGET_PREVIEWS_NOT_USER_ACCEPTED','no_artistic_motion_edits':True,
        'walk':'source in-place;not reconstructed forward locomotion',
        'not_found':['verified Vogue','verified Twerk','surprise hand-to-mouth','finger press','swipe'],
        'source_license':'CC0 Mesh2Motion;SOURCES/LICENSE-CC0.MD',
        'visual_limitations':['not guaranteed all-mesh self-collision-free','source style suitability requires user review']}
    (root/'review_manifest.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);collect(p.parse_args().root)
