"""Full promo ROUGH CUT: existing Filament captures + explicit editorial UI.

Not an Editor implementation or a claim of VFX/animation completion. Originals
are immutable. City capture uses the existing bounded device runner and guards.
"""
import argparse,json,math,os,subprocess,sys
from functools import lru_cache
from pathlib import Path
import numpy as np
import queen_motion_pilot as m
from queen_motion_body_repair import read_pose,export
from queen_motion_skeleton_video import glb_tracks
from queen_motion_render import render,validate_receipts
from queen_motion_continuation_video import inspect

Q=m.SOURCE
D=Path('/storage/emulated/0/Download')
T=D/'SOLUM_QUEEN_TRIAL'
CITY=T/'PROMO_CITY_20261015/V9_SCENE_QA'
WALK=T/'READY_MOTION_20261015/V12_HAND_REST_STYLE_WALK'
OUT=T/'PROMO_FULL_ROUGH_20261015_V1'
GRAPHICS=Path(__file__).resolve().parents[2]/'_work/queen_promo_20261015/graphics/mobile_reference_v1'
REVIEW=OUT/'REVIEW'
TELEGRAM='https://t.me/solum_engine'
BELL_TIME=21.352
MOMENTS=[(0,180,'REEL_01'),(180,360,'REEL_02'),(360,540,'REEL_03'),
         (540,720,'REEL_04'),(720,900,'REEL_05'),(900,1044,'REEL_06'),
         (1044,1176,'REEL_07'),(1176,1282,'REEL_08'),(1282,1442,'REEL_09'),
         (1442,1562,'REEL_10'),(1562,1672,'REEL_11'),(1672,1756,'REEL_12'),
         (1756,2006,'REEL_13'),(2006,2120,'REEL_14'),(2120,2202,'REEL_15'),
         (2202,2386,'REEL_16'),(2386,2546,'REEL_17')]


def save(path,value):path.write_text(json.dumps(value,indent=2))


def camera_at(keys,at):
    keys=np.asarray(keys,float)
    return np.array([np.interp(at,keys[:,0],keys[:,i]) for i in range(1,11)])


def clone_fixture(source,out,actor,counter):
    document=json.loads(source.read_text())
    if source.name=='queen_fixture.json':return actor
    if document.get('child_fixture'):
        document['child_fixture']=str(clone_fixture(Path(document['child_fixture']),out,actor,counter))
    target=out/('scene_%02d.json'%counter[0]);counter[0]+=1
    save(target,document);return target


def prepare():
    out=OUT/'city'
    if out.exists():raise FileExistsError(out)
    out.mkdir(parents=True)
    rig=json.loads((Q/'queen_animation.json').read_text())['rig'];names={b['name']:i for i,b in enumerate(rig['bones'])}
    times=np.arange(1045)/60
    tracks=glb_tracks(Q/'queen_trial.glb');ts,qs=read_pose(rig,tracks,times)
    opening=T/'MOTION_PILOT_20261014/candidate_stable_support_v2/queen_pilot.glb'
    ot,oq=read_pose(rig,glb_tracks(opening),times[:180])
    ts[:180]=ot;qs[:180]=oq
    wt,wq=read_pose(rig,glb_tracks(WALK/'queen_repaired.glb'),np.clip(times[180:569]-3,0,6.4666667))
    for i in range(len(wt)):
        u=float(np.clip((times[180+i]-3)/.2,0,1));u=u*u*(3-2*u)
        sign=np.where(np.sum(oq[-1]*wq[i],axis=1)<0,-1.,1.)[:,None]
        q=oq[-1]*(1-u)+wq[i]*sign*u;q/=np.linalg.norm(q,axis=1)[:,None]
        ts[180+i]=ot[-1]*(1-u)+wt[i]*u;qs[180+i]=q
    root=names['root'];old_t,_=read_pose(rig,tracks,[9.4666666667])
    old_x=old_t[0,root,0];new_x=ts[568,root,0]
    old_root=read_pose(rig,tracks,times)[0][:,root].copy()
    scale=(34-new_x)/(34-old_x)
    ts[569:,root,0]=new_x+(ts[569:,root,0]-old_x)*scale
    glb=export(Q/'queen_trial.glb',out,rig,ts,qs,times)
    actor=json.loads((out/'queen_fixture.json').read_text());actor['proof_retire_cold_source_buffers']=True
    save(out/'queen_fixture.json',actor)
    scene=clone_fixture(CITY/'scene_fixture.json',out,out/'queen_fixture.json',[0])
    save(out/'scene_fixture.json',json.loads(scene.read_text()))
    opening_keys=json.loads((T/'QUEEN_LONG_REVIEW_20261015_V3/camera_review.json').read_text())['keys']
    walk_keys=json.loads((WALK/'camera_review.json').read_text())['keys']
    original_keys=json.loads((Q/'camera.json').read_text())['keys']
    _,ancestor=m.fk(rig,ts[0],qs[0]);keys=[]
    for i,at in enumerate(times):
        if at<3:pose=camera_at(opening_keys,at)
        elif at<=9.4666667:pose=camera_at(walk_keys,at-3)
        else:
            pose=camera_at(original_keys,at)
            delta=ancestor[:3,:3]@(ts[i,root]-old_root[i]);pose[:3]+=delta
            if not 9.4666667<=at<11.7666667:pose[3:6]+=delta
        keys.append([float(at),*pose.tolist()])
    save(out/'camera_review.json',{'schema':'solum.vfx-presentation-poses/v1','keys':keys})
    save(out/'motion_recipe.json',{'duration':17.4,'samples':1045,'candidate_sha256':m.digest(glb),
        'opening':str(opening),'walk':str(WALK),'afterwalk':'existing movie animation;root staging remapped to same portal',
        'opening_blend_seconds':.2,'status':'ROUGH_STITCH_NOT_FOOTLOCK_ACCEPTED'})
    print('CITY_PREPARED='+str(out),flush=True)


def capture_city():
    folder=OUT/'city';rows=[]
    for i,start in enumerate(range(0,1044,180)):
        count=min(180,1044-start);out=folder/('REEL_%02d'%(i+1))
        if out.exists():
            validate_receipts(json.loads((out/'process_exit_receipt.json').read_text()),json.loads((out/'recorded_render_receipt.json').read_text()),count)
        else:render(folder/'scene_fixture.json',folder/'camera_review.json',out,count,start/60,100,False,45,-.16,'city-day')
        rows.append((out/'Reel.mp4',count));print('CITY_WINDOW_COMPLETE='+str(i+1)+'/6',flush=True)
    save(folder/'capture_windows.json',[{'video':str(p),'frames':n} for p,n in rows])


def shots():
    camera=json.loads((Q/'queen_camera_timeline.json').read_text())
    source=T/'REEL_FULL_20261014/Reel.mp4';vfx=D/'SOLUM_VFX_READY_VIDEOS'
    effects=[vfx/'PS_Impact_Sword.mp4',D/'SOLUM_VFX_PUNCH_ZOOM_TRIAL_V1/pull_fire/projectile_proof.mp4',
        D/'SOLUM_VFX_V6_SMOKE.gif',vfx/'PS_Impact_ExplosionHeavy.mp4',vfx/'PS_BarBar_Chain_Snake_Single.mp4',
        vfx/'PS_Skill_Activation.mp4',vfx/'PS_Impact_Small_Lava.mp4',vfx/'NS_ArchGate.mp4',vfx/'PS_Impact_GroundCrack.mp4']
    result=[];fx=0
    # City windows preserve the authored camera/continuous source time.
    for i,start in enumerate(range(0,1044,180)):
        n=min(180,1044-start);result.append(dict(start=start/60,end=(start+n)/60,source=str(OUT/'city'/('REEL_%02d'%(i+1))/'Reel.mp4'),offset=0,kind='city',name='city'))
    for shot in camera['shots']:
        if shot['start']<17.4:continue
        row=dict(start=shot['start'],end=shot['end'],source=str(source),offset=shot['start'],kind='actor',name=shot['id'])
        focus=shot['focus']
        if focus.startswith('fx_'):
            row.update(source=str(effects[fx%len(effects)]),offset=0,kind='vfx');fx+=1
        elif 'queen_front' in focus:
            row.update(source=str(T/'READY_MOTION_20261015/V3/03_DANCE_BODY_ROLL/01_REVIEW.mp4'),offset=(shot['start']-26.0333333333)%2.9,kind='dance')
        elif 'queen_hips' in focus:
            row.update(source=str(T/'READY_MOTION_20261015/V3/03_DANCE_BODY_ROLL/01_REVIEW.mp4'),offset=3.35,kind='dance')
        result.append(row)
    for row in result:
        if not Path(row['source']).is_file():raise FileNotFoundError(row['source'])
    return result


def press_window(cut):
    return (23.92,24.0) if abs(cut-24.0333333333)<.01 else (cut-.15,cut-.035)


@lru_cache(maxsize=16)
def font_for(size):
    from PIL import ImageFont
    return ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',size)


@lru_cache(maxsize=16)
def graphic(name,width):
    """Sprite extraction/compositing from the approved reference-derived bitmap.

    No reference scene pixels are overlaid onto the real renderer viewport.
    """
    from PIL import Image
    rects={'header':(86,26,887,155),'view':(163,168,815,297),
        'docs':(18,1153,506,1286),'create':(508,1153,925,1286),
        'left':(175,1298,307,1424),'left_on':(327,1298,461,1424),
        'right':(481,1298,615,1424),'right_on':(633,1298,771,1424),
        'title':(134,1438,813,1635)}
    with Image.open(GRAPHICS/'asset_sheet.png') as sheet:
        sprite=sheet.convert('RGBA').crop(rects[name])
    return sprite.resize((width,round(sprite.height*width/sprite.width)),Image.Resampling.LANCZOS)


def docs_fragments(layer,at,hand_delta=(0.,0.),release_delta=(-150.,-16.),release_velocity=(-1500.,-200.)):
    """Art-directed editorial break-up of the actual alpha button artwork."""
    from PIL import Image,ImageDraw
    sprite=graphic('docs',520);origin=np.array([100.,490.]);dt=at-19.38
    if dt<0:layer.alpha_composite(sprite,tuple(origin.astype(int)));return
    shift=np.array(hand_delta,float) if dt<=.08 else np.array(release_delta,float)
    if dt<=.08:
        layer.alpha_composite(sprite,tuple(np.round(origin+shift).astype(int)));return
    flight=dt-.08
    if flight>.62:return
    # One deterministic triangulated partition: no arbitrary sprite swapping.
    for iy in range(3):
        for ix in range(8):
            x0=round(ix*sprite.width/8);x1=round((ix+1)*sprite.width/8);y0=round(iy*sprite.height/3);y1=round((iy+1)*sprite.height/3)
            for half,points in enumerate([[(0,0),(x1-x0,0),(0,y1-y0)],[(x1-x0,0),(x1-x0,y1-y0),(0,y1-y0)]]):
                part=sprite.crop((x0,y0,x1,y1));mask=Image.new('L',part.size);ImageDraw.Draw(mask).polygon(points,fill=255)
                from PIL import ImageChops
                mask=ImageChops.multiply(mask,part.getchannel('A'));fade=max(0.,min(1.,(.62-flight)/.22));part.putalpha(mask.point(lambda a:round(a*fade)))
                k=iy*16+ix*2+half;vx=release_velocity[0]-((k*37)%240);vy=release_velocity[1]-80+((k*71)%160)
                pos=origin+np.array(release_delta)+[x0+vx*flight,y0+vy*flight+480*flight*flight]
                part=part.rotate(((-1 if k%2 else 1)*(60+k%110))*flight,expand=True,resample=Image.Resampling.BICUBIC)
                if -part.width<pos[0]<layer.width and -part.height<pos[1]<layer.height:layer.alpha_composite(part,tuple(np.round(pos).astype(int)))


def create_reveal(image,at,center):
    """Short diamond-like glint behind UI; not a new engine VFX feature."""
    from PIL import Image,ImageDraw,ImageFilter
    age=at-BELL_TIME
    if not -.10<=age<=.85:return image
    u=max(0,age+.10);strength=math.exp(-u*5.)*min(1,u/.045);x,y=center
    glow=Image.new('RGBA',image.size);gd=ImageDraw.Draw(glow)
    radius=65+u*160;gd.ellipse((x-radius,y-radius*.6,x+radius,y+radius*.6),fill=(45,205,230,round(100*strength)))
    glow=glow.filter(ImageFilter.GaussianBlur(24));image=Image.alpha_composite(image.convert('RGBA'),glow)
    rays=Image.new('RGBA',image.size);d=ImageDraw.Draw(rays)
    for cx,cy,delay in [(x+205,y-52,0),(x-208,y+30,.12),(x+170,y+60,.23)]:
        a=u-delay
        if a<=0:continue
        pulse=math.exp(-a*7)*min(1,a/.04);r=(24+35*a)*pulse
        d.polygon([(cx-r,cy),(cx-3,cy-3),(cx,cy-r*1.6),(cx+3,cy-3),(cx+r,cy),(cx+3,cy+3),(cx,cy+r*1.6),(cx-3,cy+3)],fill=(224,255,255,round(255*pulse)))
    return Image.alpha_composite(image,rays)


def ui(image,at,cuts,tg,interaction=None):
    from PIL import Image,ImageDraw,ImageChops
    if at<16.82:return image
    center=(interaction or {}).get('create_center',(340,700))
    image=create_reveal(image,at,center)
    layer=Image.new('RGBA',image.size);draw=ImageDraw.Draw(layer)
    def paste(name,xy,width,opacity=1):
        sprite=graphic(name,width)
        if opacity<1:
            sprite=sprite.copy();sprite.putalpha(sprite.getchannel('A').point(lambda a:round(a*opacity)))
        layer.alpha_composite(sprite,xy)
    if 17.4<=at<39.7667:
        paste('header',(18,24),684);paste('view',(18,145),440)
    if 17.4<=at<20.08:
        state=interaction or {};u=min(1,max(0,(at-19.38)/.08))
        docs_fragments(layer,at,state.get('docs_hand_delta',(-150*u,-16*u)),state.get('docs_release_delta',(-150,-16)),state.get('docs_release_velocity',(-1500,-200)))
    if 19.8<=at<21.8:
        pressed=abs(at-BELL_TIME)<.075;width=414 if pressed else 430;sprite=graphic('create',width)
        paste('create',(round(center[0]-width/2),round(center[1]-sprite.height/2)),width,float(np.clip((at-19.8)/.2,0,1)))
    # Arrow controls removed by user; VFX changes use camera/music cuts only.
    if at>=39.7667:
        alpha=int(235*np.clip((at-39.7667)/.35,0,1));draw.rectangle((0,0,720,1280),fill=(9,15,22,alpha))
        paste('title',(35,470),650,float(np.clip((at-39.7667)/.35,0,1)))
        if 40.2<=at<=41.3:
            mask=Image.new('L',image.size)
            title=graphic('title',650)
            # High luminance isolates actual title lettering, not its glass panel.
            letter=title.convert('L').point(lambda a:255 if a>180 else 0)
            letter=ImageChops.multiply(letter,title.getchannel('A'));mask.paste(letter,(35,470))
            band=Image.new('L',image.size);bd=ImageDraw.Draw(band);x=int(-100+950*(at-40.2)/1.1)
            for dx in range(-45,46):bd.line((x+dx-30,440,x+dx+30,680),fill=int(255*(1-abs(dx)/46)),width=1)
            shine=Image.new('RGBA',image.size,(255,255,255,0));shine.putalpha(ImageChops.multiply(mask,band))
            layer=Image.alpha_composite(layer,shine);draw=ImageDraw.Draw(layer)
        if tg and at>=41.35:
            fade=float(np.clip((at-41.35)/.25,0,1));f=font_for(28)
            label=tg.removeprefix('https://');w=draw.textbbox((0,0),label,font=f)[2]
            draw.text(((720-w)//2,740),label,font=f,fill=(155,236,236,int(255*fade)))
    if 16.82<=at<16.95:
        layer=Image.alpha_composite(layer,Image.new('RGBA',image.size,(220,255,255,int(225*(1-(at-16.82)/.13)))))
    return Image.alpha_composite(image.convert('RGBA'),layer).convert('RGB')


def legacy_edit(tg=''):
    from PIL import Image
    plan=shots();total=2546
    cuts=[r['start'] for r in plan if r['kind']=='vfx']
    save(OUT/'shot_plan.json',{'shots':plan,'arrow_presses':[],
        'ui':'EDITORIAL_CONCEPT_OVERLAY_NOT_IMPLEMENTED_ENGINE_UI','layers_color':'NOT_DEMONSTRATED_NO_FALSE_EXECUTION_CLAIM',
        'city_grade':'EDITORIAL_EQ_GAMMA_1.25_BRIGHTNESS_0.025_NOT_UDS_CHANGE',
        'telegram':tg or 'UNAVAILABLE_NO_ADDRESS_INVENTED','status':'FULL_ROUGH_CUT_USER_REVIEW_REQUIRED'})
    output=OUT/'SOLUM_FULL_PROMO_ROUGH_V1.mp4'
    if output.exists():raise FileExistsError(output)
    state={'OWNER':'QueenPromoOfflineEditor','STATUS':'RUNNING','EXPECTED':total,'ACTUAL':0,'pid':os.getpid(),'output':str(output)}
    save(OUT/'edit_state.json',state)
    encoder=subprocess.Popen(['ffmpeg','-v','error','-n','-threads','1','-f','rawvideo','-pix_fmt','rgb24','-s','720x1280','-r','60','-i','pipe:0',
        '-i',str(Q/'music.m4a'),'-map','0:v','-map','1:a:0','-t',str(total/60),'-c:v','libx264','-threads','1','-preset','fast','-crf','18','-pix_fmt','yuv420p',
        '-c:a','aac','-b:a','192k','-movflags','+faststart',str(output)],stdin=subprocess.PIPE)
    frame=0
    try:
        for row in plan:
            end=min(total,round(row['end']*60));n=end-frame
            if n<=0:continue
            # Real frames only; fps conversion may repeat/drop, never interpolate.
            zoom="1+0.12*on/%d"%max(1,n) if row['kind'] in ('vfx','dance') else '1'
            framing='scale=720:1000:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2:color=0x0e1720' if row['kind']=='vfx' else 'scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280'
            filt="fps=60,%s,zoompan=z='%s':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s=720x1280:fps=60"%(framing,zoom)
            if row['kind']=='city':filt+=',eq=gamma=1.25:brightness=0.025:contrast=1.03'
            decoder=subprocess.Popen(['ffmpeg','-v','error','-threads','1','-filter_threads','1','-stream_loop','-1','-ss',format(max(0,float(row['offset'])),'.6f'),'-i',row['source'],
                '-vf',filt,'-frames:v',str(n),'-f','rawvideo','-pix_fmt','rgb24','pipe:1'],stdout=subprocess.PIPE)
            try:
                for _ in range(n):
                    data=bytearray()
                    while len(data)<720*1280*3:
                        block=decoder.stdout.read(720*1280*3-len(data))
                        if not block:raise RuntimeError('PROMO_DECODE_SHORT:'+row['source'])
                        data.extend(block)
                    image=Image.frombytes('RGB',(720,1280),bytes(data));image=ui(image,frame/60,cuts,tg)
                    encoder.stdin.write(image.tobytes());frame+=1
                    if frame%180==0:
                        state.update(ACTUAL=frame,last_source=row['source']);save(OUT/'edit_state.json',state)
                        print('PROMO_EDIT_FRAME='+str(frame)+'/'+str(total),flush=True)
                decoder.stdout.close();decoder.wait(timeout=20)
                if decoder.returncode:raise RuntimeError('PROMO_DECODE_EXIT')
            finally:
                if decoder.poll() is None:decoder.terminate();decoder.wait()
        encoder.stdin.close();encoder.wait(timeout=60)
        if encoder.returncode or frame!=total:raise RuntimeError('PROMO_ENCODE_OR_FRAME_COUNT')
    except BaseException as error:
        state.update(STATUS='FAILED',ACTUAL=frame,REASON_CODE=type(error).__name__,ACTUAL_ERROR=str(error),ACTION_TAKEN='PRESERVE_PARTIAL_AND_SOURCE_CAPTURES')
        save(OUT/'edit_state.json',state);raise
    finally:
        if encoder.poll() is None:encoder.terminate();encoder.wait()
    result=inspect(output,total);result.update(status='ROUGH_CUT_NOT_FINAL_ANIMATION_OR_AAA_ACCEPTANCE',audio='USER_EXISTING_MUSIC',known=['car material appearance','opening-walk seam','baseline leg mesh intersections','donor dance differs from human reference','editor UI is promo graphics','layers/color not demonstrated'])
    state.update(STATUS='COMPLETE',ACTUAL=frame);save(OUT/'edit_state.json',state)
    save(OUT/'result.json',result);print(json.dumps(result),flush=True)


def frame_bytes(stream,size):
    data=bytearray()
    while len(data)<size:
        block=stream.read(size-len(data))
        if not block:raise RuntimeError('PROMO_DECODE_SHORT')
        data.extend(block)
    return bytes(data)


def stop_child(process):
    """Bounded shutdown even when ffmpeg waits for an unfinished input pipe."""
    if process.poll() is not None:return
    process.terminate()
    try:process.wait(timeout=3)
    except subprocess.TimeoutExpired:process.kill();process.wait(timeout=3)


def encode_moment(plan,start,end,path,tg,cuts):
    from PIL import Image
    partial=path.with_name(path.stem+'.partial.mp4')
    if partial.exists():raise FileExistsError('Preserved failed edit: '+str(partial))
    encoder=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-n','-threads','1',
        '-f','rawvideo','-pix_fmt','rgb24','-s','720x1280','-r','60','-i','pipe:0',
        '-ss',format(start/60,'.6f'),'-i',str(Q/'music.m4a'),
        '-map','0:v','-map','1:a:0','-t',format((end-start)/60,'.6f'),
        '-c:v','libx264','-threads','1','-preset','veryfast','-crf','18','-pix_fmt','yuv420p',
        '-c:a','aac','-b:a','192k','-movflags','+faststart',str(partial)],stdin=subprocess.PIPE)
    frame=start
    try:
        for row in plan:
            left=max(start,round(row['start']*60));right=min(end,round(row['end']*60))
            if right<=left:continue
            if left!=frame:raise ValueError('MOMENT_TIMELINE_GAP')
            n=right-left
            shotframes=max(1,round((row['end']-row['start'])*60))
            local=left-round(row['start']*60)
            zoom="1+0.12*(on+%d)/%d"%(local,shotframes) if row['kind'] in ('vfx','dance') else '1'
            framing='scale=720:1000:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2:color=0x0e1720' if row['kind']=='vfx' else 'scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280'
            filt="fps=60,%s,zoompan=z='%s':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s=720x1280:fps=60"%(framing,zoom)
            if row['kind']=='city':filt+=',eq=gamma=1.25:brightness=0.025:contrast=1.03'
            offset=max(0,float(row['offset'])+local/60)
            decoder=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-threads','1','-filter_threads','1',
                '-stream_loop','-1','-ss',format(offset,'.6f'),'-i',row['source'],'-vf',filt,
                '-frames:v',str(n),'-f','rawvideo','-pix_fmt','rgb24','pipe:1'],stdout=subprocess.PIPE,stdin=subprocess.DEVNULL)
            try:
                for _ in range(n):
                    data=frame_bytes(decoder.stdout,720*1280*3)
                    if frame/60>=16.82:
                        image=Image.frombytes('RGB',(720,1280),data)
                        data=ui(image,frame/60,cuts,tg).tobytes()
                    encoder.stdin.write(data);frame+=1
                    if frame%180==0:
                        save(REVIEW/'edit_state.json',{'STATUS':'RUNNING','OWNER':'QueenPromoOfflineEditor',
                            'moment':path.stem,'ACTUAL':frame,'EXPECTED':2546,'pid':os.getpid(),'last_source':row['source']})
                        print('PROMO_EDIT_FRAME=%d/2546'%frame,flush=True)
                decoder.stdout.close();decoder.wait(timeout=15)
                if decoder.returncode:raise RuntimeError('PROMO_DECODE_EXIT:'+row['source'])
            finally:
                stop_child(decoder)
        if frame!=end:raise ValueError('MOMENT_FINAL_FRAME_COUNT')
        encoder.stdin.close();encoder.wait(timeout=30)
        if encoder.returncode:raise RuntimeError('PROMO_ENCODE_EXIT')
    finally:
        if not encoder.stdin.closed:encoder.stdin.close()
        stop_child(encoder)
    proof=inspect(partial,end-start);os.replace(partial,path)
    return proof


def edit(tg=TELEGRAM):
    """Retain the existing six native windows; continue numbered film moments."""
    import hashlib
    REVIEW.mkdir(exist_ok=True)
    plan=shots();cuts=[r['start'] for r in plan if r['kind']=='vfx']
    recipe={'revision':'reference_ui_v1_continue_after_reel06','shots':plan,'moments':MOMENTS,
        'telegram':tg,'graphics_sha256':m.digest(GRAPHICS/'asset_sheet.png'),
        'code_sha256':m.digest(Path(__file__)),
        'ui':'IMAGEGEN_REFERENCE_DERIVED_EDITORIAL_GRAPHICS_NOT_ENGINE_UI',
        'layers_color':'NOT_DEMONSTRATED_NO_FALSE_EXECUTION_CLAIM',
        'arrow_presses':[]}
    identity=hashlib.sha256(json.dumps(recipe,sort_keys=True).encode()).hexdigest()
    save(REVIEW/'shot_plan.json',recipe)
    records=[]
    try:
        for start,end,name in MOMENTS:
            path=REVIEW/(name+'.mp4');receipt=path.with_suffix('.json')
            if path.exists():
                previous=json.loads(receipt.read_text())
                if previous['recipe_sha256']!=identity or previous['sha256']!=m.digest(path):
                    raise ValueError('MOMENT_RESUME_IDENTITY_MISMATCH:'+name)
                proof=previous
            else:
                if end<=1044:
                    # Already rendered native REEL_01..06: mux only, no repeated
                    # capture, frame generation, or lossy re-encoding.
                    source=OUT/'city'/name/'Reel.mp4'
                    subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-threads','1',
                        '-i',str(source),'-ss',format(start/60,'.6f'),'-i',str(Q/'music.m4a'),
                        '-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','192k',
                        '-t',format((end-start)/60,'.6f'),'-movflags','+faststart',str(path)],check=True)
                    proof=inspect(path,end-start);proof['native_capture_reused']=str(source)
                else:proof=encode_moment(plan,start,end,path,tg,cuts)
                proof.update(recipe_sha256=identity,start_frame=start,end_frame=end,video=str(path))
                save(receipt,proof)
            records.append(proof)
            print('MOMENT_COMPLETE='+name,flush=True)
        listing=REVIEW/'concat.txt'
        listing.write_text(''.join("file '%s'\nduration %.9f\n"%(r['video'],(r['end_frame']-r['start_frame'])/60) for r in records))
        output=REVIEW/'00_SOLUM_FULL_VIDEO.mp4'
        if not output.exists():
            subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-threads','1','-f','concat','-safe','0',
                '-i',str(listing),'-i',str(Q/'music.m4a'),'-map','0:v:0','-map','1:a:0',
                '-c:v','copy','-c:a','aac','-b:a','192k','-t',format(2546/60,'.6f'),
                '-movflags','+faststart',str(output)],check=True)
        proof=inspect(output,2546)
        proof.update(status='FULL_ROUGH_CUT_USER_REVIEW_REQUIRED',video=str(output),moments=records,
            telegram=tg,graphics=str(GRAPHICS/'asset_sheet.png'),
            known=['opening/walk seam','leg mesh crossings','car material appearance',
                'donor dance differs from main reference','legacy gestures rough',
                'UI is editorial graphics, not a finished editor','layers/color execution not demonstrated'])
        save(REVIEW/'result.json',proof)
        save(REVIEW/'edit_state.json',{'STATUS':'COMPLETE','ACTUAL':2546,'EXPECTED':2546,'moments':len(MOMENTS),'video':str(output)})
        print('FULL_VIDEO_COMPLETE='+str(output),flush=True)
    except BaseException as error:
        save(REVIEW/'edit_state.json',{'STATUS':'FAILED','OWNER':'QueenPromoOfflineEditor',
            'REASON_CODE':type(error).__name__,'INPUT_STATE':identity,'EXPECTED':'Numbered moments and2546 master frames',
            'ACTUAL':str(error),'ACTION_TAKEN':'Preserve completed moments and all source captures; no GPU rerender',
            'completed_moments':len(records)})
        raise


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','capture','edit']);p.add_argument('--telegram',default=TELEGRAM);a=p.parse_args()
    {'prepare':prepare,'capture':capture_city,'edit':lambda:edit(a.telegram)}[a.action]()
