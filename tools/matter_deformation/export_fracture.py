#!/usr/bin/env python3
"""Native contact-driven fracture: label/trim/concat only, no artificial fragment motion."""
from pathlib import Path
import ast,hashlib,json,subprocess

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'_work/matter_deformation_20261107'
OUTPUT=Path('/storage/emulated/0/Download/SOLUM_MATTER/SOLUM_MATTER_RUNTIME_FRACTURE_20261107.mp4')
CASES=(
    ('radial',0,'ХРУПКИЙ — РАДИАЛЬНЫЙ РАЗЛОМ'),
    ('granular',1,'МИНЕРАЛЬНЫЙ — ТЯЖЁЛАЯ ПЛИТА 80 мм'),
    ('fibrous',2,'ВОЛОКНИСТЫЙ — НАПРАВЛЕННЫЙ РАЗЛОМ'),
)
def main():
    font=subprocess.check_output(['fc-match','-f','%{file}','sans'],text=True).strip()
    args=['ffmpeg','-nostdin','-v','error','-n','-threads','1','-filter_complex_threads','1']
    filters=[];inputs=[];native_hash=None
    for i,(name,profile,title) in enumerate(CASES):
        path=BASE/('capture_240_fracture_'+name+'_wide')
        receipt=json.loads((path/'receipt.json').read_text())
        if receipt['stage']!='CAPTURE_PASS_VISUAL_REVIEW_PENDING' or receipt['panel_focus']!=profile:
            raise RuntimeError('SOURCE_CAPTURE_OR_PROFILE_NOT_VERIFIED_'+name)
        sha=hashlib.sha256((path/'reel.mp4').read_bytes()).hexdigest()
        if sha!=receipt['video_sha256']:raise RuntimeError('SOURCE_VIDEO_CHANGED_'+name)
        if native_hash is not None and native_hash!=receipt['native_library_sha256']:raise RuntimeError('UNEQUAL_NATIVE_BUILD')
        native_hash=receipt['native_library_sha256']
        rows=(path/'trace.csv').read_text().splitlines()[1:]
        states=[ast.literal_eval(line.split(',',2)[2]) for line in rows]
        if not states or states[0][0]!=0 or states[0][1]!=0 or states[0][10]!=36:
            raise RuntimeError('SOURCE_NOT_INTACT_BEFORE_ACTUAL_CONTACT_'+name)
        if states[-1][0]!=1 or states[-1][8]!=1:raise RuntimeError('FRACTURE_NOT_COMMITTED_'+name)
        args+=['-i',str(path/'reel.mp4')]
        subtitle='Модель материала · ударник 4 кг / 36 Н·с · разлом при контакте' if profile!=1 else 'Части после разлома удерживаются опорой и соседями · тот же удар'
        filters.append(f'[{i}:v]trim=start_frame=0:end_frame=210,setpts=PTS-STARTPTS,'
            'drawbox=x=0:y=ih-67:w=iw:h=67:color=black@0.75:t=fill,'
            f"drawtext=fontfile='{font}':text='{title}':x=22:y=h-57:fontsize=23:fontcolor=white,"
            f"drawtext=fontfile='{font}':text='{subtitle}':x=22:y=h-27:fontsize=16:fontcolor=white,"
            f"drawtext=fontfile='{font}':text='{i+1}/3':x=22:y=20:fontsize=23:fontcolor=white[v{i}]")
        inputs.append({'profile':profile,'source':str(path),'video_sha256':sha,'native_library_sha256':native_hash,
            'stats_final':states[-1],'precomputed_fragments':False,'native_contact_tick':states[-1][4]})
    filters.append('[v0][v1][v2]concat=n=3:v=1:a=0[out]')
    args+=['-filter_complex',';'.join(filters),'-map','[out]','-c:v','libx264','-threads','1','-preset','fast','-crf','20',
           '-pix_fmt','yuv420p','-movflags','+faststart','-an',str(OUTPUT)]
    subprocess.run(args,check=True,timeout=120)
    stream=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-select_streams','v:0',
        '-show_entries','stream=width,height,nb_read_frames,duration','-of','json',str(OUTPUT)],text=True))['streams'][0]
    if int(stream['nb_read_frames'])!=630 or abs(float(stream['duration'])-10.5)>.02:raise RuntimeError('FINAL_LENGTH_MISMATCH')
    (BASE/'runtime_fracture_video_receipt.json').write_text(json.dumps({'OWNER':'MATTER_RUNTIME_FRACTURE_VIDEO','stage':'PASS',
        'inputs':inputs,'output':str(OUTPUT),'video':stream,'processing':'TRIM_LABEL_CONCAT_NO_RETIME',
        'visual_acceptance':'UNAVAILABLE','limits':'2.5D slabs; procedural fracture approximation, not calibrated glass/wood/FEM'},ensure_ascii=False,indent=2)+'\n')
    print(OUTPUT)
if __name__=='__main__':main()
