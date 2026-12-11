"""Source-guided fixed-frame hypotheses, not recovered camera calibration.

Keep crossing steps and timing. Compare whole-body basis vs torso-only repair.
No Queen modification. Diagnostic video shows source beside fixed front/side.
"""
import argparse
import json
from pathlib import Path
import subprocess
import numpy as np
from queen_motion_skeleton_video import JOINTS, EDGES
from queen_motion_keyframe_probe import metrics, CHAINS, fixed_chains


def rotate_x(p, angle):
    c,s=np.cos(angle),np.sin(angle)
    return np.asarray(p)@np.array([[1,0,0],[0,c,s],[0,-s,c]])


def temporal_fit(p, strength=3.):
    """Whole-clip symmetric least squares, no causal lag or hard frame clamp."""
    n=len(p);d=np.diff(np.eye(n),n=2,axis=0)
    matrix=np.eye(n)+strength*d.T@d
    return np.linalg.solve(matrix,p.reshape(n,-1)).reshape(p.shape)


def hypotheses(track):
    torso=(track[:,0]+track[:,3]-track[:,6]-track[:,9])*.5
    bias=-float(np.median(np.arctan2(torso[:,2],torso[:,1])))
    whole=rotate_x(track,bias)
    upper=track.copy()
    # This comparator intentionally does NOT alter legs; continuity is through
    # the spine/torso connection, not a second global world rotation.
    upper[:,:6]=rotate_x(upper[:,:6],bias)
    lengths={(a,b):float(np.median(np.linalg.norm(whole[:,b]-whole[:,a],axis=1)))
             for chain in CHAINS for a,b in zip(chain[:-1],chain[1:])}
    coherent=fixed_chains(temporal_fit(whole),lengths)
    return bias,whole,upper,coherent


def lean(p):
    v=(p[:,0]+p[:,3]-p[:,6]-p[:,9])*.5
    return np.degrees(np.arctan2(v[:,2],v[:,1]))


def render(folder,probe,output):
    import cv2
    cv2.setNumThreads(1)
    output.mkdir(parents=True,exist_ok=False)
    data=np.load(probe/'tracks.npz');base=data['key_pose'];raw=data['raw']
    bias,whole,upper,coherent=hypotheses(base)
    variants=[('01_FIXED_BODY_FRAME',whole),('02_TORSO_ONLY',upper),('03_BODY_FRAME_TEMPORAL',coherent)]
    allp=np.concatenate([base,whole,upper,coherent])
    lo=allp.min(axis=(0,1));hi=allp.max(axis=(0,1));center=(lo+hi)*.5
    scale=min(460/max(hi[1]-lo[1],.1),280/max(hi[0]-lo[0],hi[2]-lo[2],.1))
    reports={'orientation_bias_degrees':float(np.degrees(bias)),
             'authority':'FIXED_UPRIGHT_STAGING_PRIOR_NOT_MEASURED_CAMERA_PITCH',
             'source':'TikTok saved continuous3..5.5s, NOT original final film style authority',
             'original_torso_lean_degrees':{'min':float(lean(base).min()),'max':float(lean(base).max())},
             'remaining_unknowns':['true world camera/root','contact timing','axial twist','Queen skin','hidden depth'],
             'variants':{}}
    def text(im,s,x,y):
        cv2.putText(im,s,(x,y),cv2.FONT_HERSHEY_SIMPLEX,.46,(235,235,235),1,cv2.LINE_AA)
    for name,p in variants:
        source=cv2.VideoCapture(str(folder/'01_HUMAN_REFERENCE_CFR30.mp4'))
        encoder=subprocess.Popen(['ffmpeg','-v','error','-n','-f','rawvideo','-pix_fmt','bgr24',
            '-s','1200x720','-r','30','-i','pipe:0','-an','-c:v','libx264','-threads','1',
            '-preset','fast','-crf','20','-pix_fmt','yuv420p',str(output/(name+'.mp4'))],stdin=subprocess.PIPE)
        try:
            for i,pose in enumerate(p):
                ok,image=source.read()
                if not ok:raise ValueError('SOURCE_FRAME_MISSING')
                im=np.full((720,1200,3),20,np.uint8)
                # Source retained without skeleton: human movement is the visible reference.
                im[72:712,:360]=cv2.resize(image,(360,640))
                text(im,name+' | normal speed | cyan candidate / gray previous keys',12,25)
                text(im,'SOURCE camera moves | diagnostic views are fixed | no recovered world contacts',12,48)
                for x,axis,label in [(570,0,'FRONT'),(990,2,'SIDE')]:
                    text(im,label,x-30,95)
                    for points,color,width in [(base[i],(65,65,65),1),(pose,(255,200,0),3)]:
                        pts=np.column_stack((x+(points[:,axis]-center[axis])*scale,
                                              375-(points[:,1]-center[1])*scale)).astype(int)
                        for a,b in EDGES:cv2.line(im,tuple(pts[a]),tuple(pts[b]),color,width,cv2.LINE_AA)
                        if width==3:
                            for pt in pts:cv2.circle(im,tuple(pt),3,color,-1)
                text(im,f't={i/30:.3f}s; fixed calibration hypothesis; no per-frame straightening',385,687)
                encoder.stdin.write(im.tobytes())
        finally:
            source.release();encoder.stdin.close();code=encoder.wait()
        if code:raise ValueError('ENCODE_FAILED')
        stats=metrics(p,1/30,raw,[])
        stats['torso_lean_min_degrees']=float(lean(p).min())
        stats['torso_lean_max_degrees']=float(lean(p).max())
        stats['front_ankle_x_max_change_m']=float(np.abs(p[:,[8,11],0]-base[:,[8,11],0]).max())
        stats['segment_lengths_cv_max']=float(max(
            np.linalg.norm(p[:,b]-p[:,a],axis=1).std()/np.linalg.norm(p[:,b]-p[:,a],axis=1).mean()
            for chain in CHAINS for a,b in zip(chain[:-1],chain[1:])))
        reports['variants'][name]=stats
    np.savez_compressed(output/'tracks.npz',times=data['times'],previous=base,
                        fixed_frame=whole,torso_only=upper,temporal=coherent)
    (output/'metrics.json').write_text(json.dumps(reports,indent=2))
    print(json.dumps(reports,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);p.add_argument('probe',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();render(a.folder,a.probe,a.output)
