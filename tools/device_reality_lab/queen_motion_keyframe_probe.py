"""Bounded offline comparison of saved pose tracks; no Queen/engine mutation.

Contact intervals are hypotheses from estimated ankle height, not ground truth.
No camera motion is recovered. Keys and all assumptions are exported for review.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import numpy as np
from queen_motion_pilot import camera_to_stage
from queen_motion_skeleton_video import JOINTS, EDGES

CHAINS=[(0,1,2),(3,4,5),(6,7,8),(9,10,11)]


def hermite(times, values, query):
    if np.any(np.diff(times)<=0):raise ValueError('KEY_TIME_ORDER')
    slopes=np.empty_like(values)
    slopes[0]=(values[1]-values[0])/(times[1]-times[0])
    slopes[-1]=(values[-1]-values[-2])/(times[-1]-times[-2])
    slopes[1:-1]=(values[2:]-values[:-2])/(times[2:]-times[:-2])[:,None,None]
    out=[]
    for t in query:
        j=int(np.clip(np.searchsorted(times,t,side='right')-1,0,len(times)-2))
        dt=times[j+1]-times[j];u=float(np.clip((t-times[j])/dt,0,1))
        out.append((2*u**3-3*u*u+1)*values[j]+(u**3-2*u*u+u)*dt*slopes[j]
                   +(-2*u**3+3*u*u)*values[j+1]+(u**3-u*u)*dt*slopes[j+1])
    return np.array(out)


def choose_keys(p, confidence):
    """Shared keys near ankle extrema/crossings, confidence screened.

    These are candidate events, not certified footfalls; no ML row is trusted
    merely because it is an extremum. Whole-body confidence may miss depth errors.
    """
    count=len(p);events={0,count-1}
    diff=p[:,8]-p[:,11]
    for axis in (0,2):
        v=diff[:,axis];velocity=np.diff(v)
        events.update((np.where(velocity[:-1]*velocity[1:]<0)[0]+1).tolist())
    crossings=np.where(diff[:-1,0]*diff[1:,0]<0)[0]+1
    events.update(crossings.tolist())
    selected=[0]
    for i in sorted(events-{0,count-1}):
        if i-selected[-1]>=5 and np.min(confidence[i])>=.55:selected.append(i)
    selected.append(count-1)
    # Fill long gaps with highest-confidence observations, no invented poses.
    while max(np.diff(selected))>12:
        j=int(np.argmax(np.diff(selected)));a,b=selected[j:j+2]
        candidates=np.arange(a+4,min(a+13,b-3))
        if not len(candidates):break
        middle=(a+b)/2
        quality=confidence[candidates].min(axis=1)-.005*np.abs(candidates-middle)
        selected.insert(j+1,int(candidates[np.argmax(quality)]))
    return np.array(selected,dtype=int)


def fixed_chains(p, lengths):
    result=p.copy()
    for a,b,c in CHAINS:
        for start,end in ((a,b),(b,c)):
            direction=p[:,end]-p[:,start]
            norms=np.linalg.norm(direction,axis=1)
            if np.any(norms<1e-8):raise ValueError('DEGENERATE_CHAIN')
            result[:,end]=result[:,start]+direction/norms[:,None]*lengths[(start,end)]
    return result


def contact_hypotheses(p):
    """Conservative runs: ankle low relative to pelvis and leg extended.

    Excludes edges with very short evidence; camera/global contacts unavailable.
    This cannot distinguish a low swinging foot from a planted foot reliably.
    """
    runs=[]
    for hip,knee,ankle in CHAINS[2:]:
        h=p[:,ankle,1];cut=np.quantile(h,.40)
        extension=np.linalg.norm(p[:,ankle]-p[:,hip],axis=1)
        extension/=np.linalg.norm(p[:,knee]-p[:,hip],axis=1)+np.linalg.norm(p[:,ankle]-p[:,knee],axis=1)
        mask=(h<=cut)&(extension>.90)
        starts=np.where(mask&~np.r_[False,mask[:-1]])[0]
        ends=np.where(mask&~np.r_[mask[1:],False])[0]
        runs.extend(dict(ankle=ankle,start=int(a),end=int(b),authority='HEURISTIC_NOT_SOURCE_VERIFIED')
                    for a,b in zip(starts,ends) if b-a>=5)
    return sorted(runs,key=lambda r:r['start'])


def coordinated(p, lengths, runs):
    """Infer a smooth root from stance deltas, then analytic two-bone contact IK.

    Root is authored from contact hypotheses, NOT recovered world motion.
    All support goals are bounded by reach; unresolved residuals are reported.
    """
    base=fixed_chains(p,lengths);n=len(base)
    deltas=np.zeros((n,3));weights=np.zeros(n)
    for run in runs:
        a,b,k=run['start'],run['end'],run['ankle']
        for i in range(max(1,a+1),b+1):
            deltas[i]+=base[i-1,k]-base[i,k];weights[i]+=1
    active=weights>0
    deltas[active]/=weights[active,None]
    # Ease transitions in velocity; exact support subsequently handled by IK.
    for axis in range(3):
        deltas[:,axis]=np.convolve(np.pad(deltas[:,axis],(2,2),mode='edge'),[1/9,2/9,3/9,2/9,1/9],mode='valid')
    root=np.cumsum(deltas,axis=0);out=base+root[:,None,:]
    residuals=[]
    for run in runs:
        a,b,k=run['start'],run['end'],run['ankle'];hip,knee=(6,7) if k==8 else (9,10)
        anchor=out[a,k].copy();l1=lengths[(hip,knee)];l2=lengths[(knee,k)]
        for i in range(a,b+1):
            origin=out[i,hip];v=anchor-origin;distance=np.linalg.norm(v)
            if distance<1e-8:continue
            direction=v/distance;reach=np.clip(distance,abs(l1-l2)+1e-6,l1+l2-1e-6)
            pole=base[i,knee]-base[i,hip]
            pole-=direction*np.dot(pole,direction)
            if np.linalg.norm(pole)<1e-6:
                pole=np.cross(direction,[1.,0,0])
                if np.linalg.norm(pole)<1e-6:pole=np.cross(direction,[0.,0,1])
            pole/=np.linalg.norm(pole)
            along=(l1*l1-l2*l2+reach*reach)/(2*reach)
            out[i,knee]=origin+direction*along+pole*np.sqrt(max(0,l1*l1-along*along))
            out[i,k]=origin+direction*reach
            residuals.append(float(np.linalg.norm(out[i,k]-anchor)))
    return out,root,max(residuals,default=0.)


def metrics(p,dt,reference,runs):
    speed=np.diff(p,axis=0)/dt
    accel=np.diff(p,n=2,axis=0)/dt**2
    jerk=np.diff(p,n=3,axis=0)/dt**3
    centered=p-(p[:,6]+p[:,9])[:,None,:]*.5
    error=np.linalg.norm(centered-reference,axis=2)
    stance=[]
    for r in runs:
        points=p[r['start']:r['end']+1,r['ankle']]
        stance.append(float(np.linalg.norm(points-points[0],axis=1).max()))
    return dict(speed_p95=float(np.percentile(np.linalg.norm(speed,axis=2),95)),
        acceleration_p95=float(np.percentile(np.linalg.norm(accel,axis=2),95)),
        jerk_p95=float(np.percentile(np.linalg.norm(jerk,axis=2),95)),
        deviation_from_ML_p95_m=float(np.percentile(error,95)),
        hypothesis_stance_drift_max_m=max(stance,default=None),
        note='Deviation is NOT ground-truth error. Contact intervals are inferred.')


def run(folder,output):
    import cv2
    cv2.setNumThreads(1)
    output.mkdir(parents=True,exist_ok=False)
    obs=json.loads((folder/'observations.json').read_text());rows=obs['rows']
    times=np.array([r['time'] for r in rows]);ids={n:i for i,n in enumerate(obs['keypoint_names'])}
    if len(rows)!=75 or not np.allclose(np.diff(times),1/30,atol=1e-5):raise ValueError('EXPECTED_SAVED_75_CFR_ROWS')
    p=camera_to_stage([[r['world_landmarks_m'][ids[n]] for n in JOINTS] for r in rows])
    p-=(p[:,6]+p[:,9])[:,None,:]*.5
    confidence=np.array([[r['keypoint_scores'][ids[n]] for n in JOINTS] for r in rows])
    keys=choose_keys(p,confidence)
    lengths={(a,b):float(np.median(np.linalg.norm(p[:,b]-p[:,a],axis=1))) for chain in CHAINS for a,b in zip(chain[:-1],chain[1:])}
    # Interpolate shared key poses; no independent arbitrary sine gait.
    q=hermite(times[keys],p[keys],times)
    key_pose=fixed_chains(q,lengths)
    runs=contact_hypotheses(key_pose)
    fit,root,residual=coordinated(q,lengths,runs)
    dense_times=np.linspace(times[0],times[-1],2*len(times)-1)
    slow=np.stack([np.stack([np.interp(dense_times,times,p[:,j,k]) for k in range(3)],axis=1) for j in range(12)],axis=1)
    variants=[('00_CONTROL',p,30),('01_SLOW_2X',slow,30),('02_KEY_POSES',key_pose,30),('03_KEYS_SUPPORT',fit,30)]
    # Common fixed camera/scale across all candidates; leave room for inferred root.
    allp=np.concatenate([x[1] for x in variants]);lo=allp.min(axis=(0,1));hi=allp.max(axis=(0,1))
    center=(lo+hi)/2;scale=min(430/max(hi[1]-lo[1],.1),440/max(hi[0]-lo[0],hi[2]-lo[2],.1))
    report={'source_sha256':obs['source_sha256'],'input_observations_sha256':hashlib.sha256((folder/'observations.json').read_bytes()).hexdigest(),
        'key_frames':keys.tolist(),'key_times':times[keys].tolist(),'key_authority':'AUTOMATIC_CANDIDATES_NOT_HUMAN_CONFIRMED',
        'contact_hypotheses':runs,'contact_max_unreachable_residual_m':residual,
        'root_authority':'INFERRED_FROM_CONTACT_HYPOTHESES_NOT_CAMERA_RECOVERED',
        'limitations':['no axial twist or mesh','no measured world root/camera','ankle not full foot sole','no natural-motion acceptance from metrics'],
        'variants':{}}
    def text(im,s,x,y):cv2.putText(im,s,(x,y),cv2.FONT_HERSHEY_SIMPLEX,.48,(230,230,230),1,cv2.LINE_AA)
    for name,track,fps in variants:
        dest=output/(name+'.mp4')
        encoder=subprocess.Popen(['ffmpeg','-v','error','-n','-f','rawvideo','-pix_fmt','bgr24','-s','1200x720','-r',str(fps),'-i','pipe:0','-an','-c:v','libx264','-threads','1','-preset','fast','-crf','20','-pix_fmt','yuv420p',str(dest)],stdin=subprocess.PIPE)
        try:
            for i,pose in enumerate(track):
                im=np.full((720,1200,3),20,np.uint8)
                text(im,name+' | fixed views, same scale | NOT Queen / NOT ground truth',18,28)
                text(im,'Cyan: skeleton | Yellow: proposed key | Orange ankle: inferred support',18,53)
                source_i=i/2 if name=='01_SLOW_2X' else i
                for x,axis,label in [(300,0,'FRONT'),(900,2,'SIDE')]:
                    text(im,label,x-30,100)
                    pts=np.column_stack((x+(pose[:,axis]-center[axis])*scale,365-(pose[:,1]-center[1])*scale)).astype(int)
                    cv2.line(im,(x-230,635),(x+230,635),(60,60,60),1)
                    for a,b in EDGES:cv2.line(im,tuple(pts[a]),tuple(pts[b]),(255,200,0),3,cv2.LINE_AA)
                    for point in pts:cv2.circle(im,tuple(point),4,(255,200,0),-1)
                    if name in ('02_KEY_POSES','03_KEYS_SUPPORT') and i in keys:
                        cv2.circle(im,tuple(pts[6]),9,(0,255,255),2)
                    if name=='03_KEYS_SUPPORT':
                        for r in runs:
                            if r['start']<=i<=r['end']:cv2.circle(im,tuple(pts[r['ankle']]),10,(0,150,255),2)
                text(im,f'play t={i/fps:.2f}s | source t={source_i/30:.2f}s | floor line is a visual guide only',18,686)
                encoder.stdin.write(im.tobytes())
        finally:
            encoder.stdin.close();code=encoder.wait()
        if code:raise ValueError('ENCODER_FAILED:'+name)
        ref=slow if name=='01_SLOW_2X' else p
        report['variants'][name]=dict(frames=len(track),fps=fps,metrics=metrics(track,1/fps,ref,[] if name=='01_SLOW_2X' else runs))
    np.savez_compressed(output/'tracks.npz',times=times,raw=p,keys=keys,key_pose=key_pose,coordinated=fit,inferred_root=root)
    (output/'metrics.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('folder',type=Path);parser.add_argument('output',type=Path)
    a=parser.parse_args();run(a.folder,a.output)
