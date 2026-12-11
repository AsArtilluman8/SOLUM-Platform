"""Offline diagnostic lines, not a scene renderer or motion correction.

Read actual exported GLB channels; compare to saved model observations.
Fixed views and one sequence-wide torso scale, never per-frame pose alignment.
"""
import argparse
import json
from pathlib import Path
import struct
import subprocess
import numpy as np
from queen_motion_pilot import fk, camera_to_stage

JOINTS = ['left_shoulder','left_elbow','left_wrist','right_shoulder','right_elbow',
          'right_wrist','left_hip','left_knee','left_ankle','right_hip','right_knee','right_ankle']
BONES = ['upperarm_l','lowerarm_l','hand_l','upperarm_r','lowerarm_r','hand_r',
         'thigh_l','calf_l','foot_l','thigh_r','calf_r','foot_r']
EDGES = [(0,1),(1,2),(3,4),(4,5),(0,3),(0,6),(3,9),(6,9),(6,7),(7,8),(9,10),(10,11)]


def glb_tracks(path):
    with path.open('rb') as f:
        magic, version, length = struct.unpack('<III', f.read(12))
        if magic != 0x46546c67 or version != 2: raise ValueError('GLB_HEADER')
        n, kind = struct.unpack('<II', f.read(8)); doc = json.loads(f.read(n))
        n, kind = struct.unpack('<II', f.read(8)); binary = f.read(n)
    def acc(i):
        a=doc['accessors'][i]; v=doc['bufferViews'][a['bufferView']]
        if a['componentType'] != 5126 or a.get('sparse'): raise ValueError('GLB_ACCESSOR')
        width={'SCALAR':1,'VEC3':3,'VEC4':4}[a['type']]
        return np.ndarray((a['count'],width),dtype='<f4',buffer=binary,
            offset=v.get('byteOffset',0)+a.get('byteOffset',0),
            strides=(v.get('byteStride',width*4),4)).copy()
    tracks={}
    if len(doc['animations']) != 1: raise ValueError('ANIMATION_NOT_UNIQUE')
    animation=doc['animations'][0]
    for ch in animation['channels']:
        s=animation['samplers'][ch['sampler']]
        if s.get('interpolation','LINEAR') != 'LINEAR': raise ValueError('INTERPOLATION')
        tracks[(doc['nodes'][ch['target']['node']]['name'],ch['target']['path'])]=(acc(s['input'])[:,0],acc(s['output']))
    return tracks


def sample(track, at, rotation=False):
    times, values=track
    j=int(np.clip(np.searchsorted(times,at,side='right'),1,len(times)-1)) if len(times)>1 else 0
    if j==0:return values[0]
    a,b=values[j-1].astype(float),values[j].astype(float)
    w=float(np.clip((at-times[j-1])/(times[j]-times[j-1]),0,1))
    if rotation:
        dot=float(a@b)
        if dot<0:b=-b;dot=-dot
        if dot<.9995:
            angle=np.arccos(np.clip(dot,-1,1));return (np.sin((1-w)*angle)*a+np.sin(w*angle)*b)/np.sin(angle)
    result=a*(1-w)+b*w
    return result/np.linalg.norm(result) if rotation else result


def run(folder, rig_file, output):
    import cv2
    cv2.setNumThreads(1)
    output.mkdir(exist_ok=False,parents=True)
    obs=json.loads((folder/'observations.json').read_text())
    rig=json.loads(rig_file.read_text())['rig']; tracks=glb_tracks(folder/'candidate/queen_pilot.glb')
    ids={n:i for i,n in enumerate(obs['keypoint_names'])}; names={b['name']:i for i,b in enumerate(rig['bones'])}
    rows=obs['rows']; native=[]; queen=[]; scores=[]
    for row in rows:
        p=camera_to_stage([row['world_landmarks_m'][ids[n]] for n in JOINTS]);native.append(p)
        scores.append([row['keypoint_scores'][ids[n]] for n in JOINTS])
        t=[];q=[]
        for b in rig['bones']:
            bind=b['local_bind_trs'];name=b['name'];at=row['time']
            t.append(sample(tracks[(name,'translation')],at) if (name,'translation') in tracks else bind['translation_m'])
            q.append(sample(tracks[(name,'rotation')],at,True) if (name,'rotation') in tracks else bind['rotation_xyzw'])
        worlds,_=fk(rig,np.array(t),np.array(q));queen.append(worlds[[names[n] for n in BONES],:3,3])
    native=np.array(native);queen=np.array(queen)
    def centered(p):return p-(p[:,6]+p[:,9])[:,None,:]*.5
    native=centered(native);queen=centered(queen)
    torso=lambda p:np.linalg.norm((p[:,0]+p[:,3]-p[:,6]-p[:,9])*.5,axis=1)
    scale=float(np.median(torso(queen))/np.median(torso(native)));native*=scale
    combined=np.concatenate((native,queen));extent=float(np.max(np.abs(combined)))
    pixel_scale=210/max(extent,.1)
    def text(im,s,x,y,color=(230,230,230)):
        cv2.putText(im,s,(x,y),cv2.FONT_HERSHEY_SIMPLEX,.45,color,1,cv2.LINE_AA)
    def skeleton(im,p,x,y,axes,color,confidence=None):
        pts=np.column_stack((x+p[:,axes[0]]*pixel_scale,y-p[:,1]*pixel_scale)).astype(int)
        for a,b in EDGES:
            c=color if confidence is None or min(confidence[a],confidence[b])>=.55 else (90,90,90)
            cv2.line(im,tuple(pts[a]),tuple(pts[b]),c,2,cv2.LINE_AA)
        for point in pts:cv2.circle(im,tuple(point),3,color,-1)
    def encoder(path,w,h):return subprocess.Popen(['ffmpeg','-v','error','-n','-f','rawvideo','-pix_fmt','bgr24','-s',f'{w}x{h}','-r','30','-i','pipe:0','-an','-c:v','libx264','-threads','1','-preset','fast','-crf','20','-pix_fmt','yuv420p',str(path)],stdin=subprocess.PIPE)
    cap=cv2.VideoCapture(str(folder/'01_HUMAN_REFERENCE_CFR30.mp4'))
    a=encoder(output/'01_SOURCE_ML.mp4',576,1024);b=encoder(output/'02_ML_VS_QUEEN_BONES.mp4',1200,720)
    try:
        for i,row in enumerate(rows):
            ok,im=cap.read()
            if not ok:raise ValueError('SOURCE_FRAME_MISSING')
            im=cv2.resize(im,(576,1024));points=np.array([row['keypoints'][ids[n]][:2] for n in JOINTS])*[576/obs['raster'][0],1024/obs['raster'][1]]
            for j,k in EDGES:
                color=(255,200,0) if min(scores[i][j],scores[i][k])>=.55 else (110,110,110)
                cv2.line(im,tuple(points[j].astype(int)),tuple(points[k].astype(int)),color,3,cv2.LINE_AA)
            cv2.rectangle(im,(0,0),(576,74),(15,15,15),-1)
            text(im,'SOURCE + saved ML image coordinates',12,24)
            text(im,'Cyan: >=0.55 confidence; gray: uncertain. Not ground truth.',12,47)
            text(im,f't={row["time"]:.3f}s; moving source camera',12,67)
            a.stdin.write(im.tobytes())
            pane=np.full((720,1200,3),20,np.uint8)
            text(pane,'SAVED ML vs ACTUAL EXPORTED QUEEN BONES - diagnostic, not mesh',18,25)
            text(pane,'Cyan = ML estimate | Orange = Queen GLB FK | Gray = low ML confidence',18,48)
            text(pane,'Hip-relative; ONE torso scale for whole clip; FIXED front/side axes; NO framewise alignment',18,71)
            for x,view,axes in [(150,'FRONT',(0,1)),(750,'SIDE',(2,1))]:
                text(pane,view,x,105)
                skeleton(pane,native[i],x,390,axes,(255,200,0),scores[i])
                skeleton(pane,queen[i],x+300,390,axes,(0,150,255))
                text(pane,'ML',x-12,650);text(pane,'QUEEN FK',x+265,650)
            text(pane,f't={row["time"]:.3f}s; depth inferred; global motion/contact not measured',18,693)
            b.stdin.write(pane.tobytes())
    finally:
        cap.release();a.stdin.close();b.stdin.close()
        exits=[a.wait(),b.wait()]
    if exits!=[0,0]:raise ValueError('ENCODE_FAILED')
    metrics={'frames':len(rows),'fps':30,'source_torso_scale_to_queen':scale,'queen_tracks':len(tracks),
        'queen_authority':'ACTUAL_EXPORTED_GLB_FK_NOT_ENGINE_SKIN_PROOF','alignment':'HIP_CENTER_ONLY_FIXED_AXES_SINGLE_SEQUENCE_SCALE',
        'unknowns':['true depth','global camera and root motion','ground contacts','axial twist correctness'],
        'native_bone_lengths_cv':{},'queen_bone_lengths_cv':{}}
    for key,seq in [('native',native),('queen',queen)]:
        for j,k in EDGES:
            lengths=np.linalg.norm(seq[:,j]-seq[:,k],axis=1)
            metrics[key+'_bone_lengths_cv'][f'{JOINTS[j]}->{JOINTS[k]}']=float(lengths.std()/lengths.mean())
    (output/'diagnostics.json').write_text(json.dumps(metrics,indent=2))
    print(json.dumps(metrics))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);p.add_argument('rig',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();run(a.folder,a.rig,a.output)
