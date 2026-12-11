#!/usr/bin/env python3
"""Close resources for a trial movie; reuse recorded native Warrior fixtures."""
import hashlib,json,shutil
from pathlib import Path
from package_recorded_vfx_overlay import resource_closure

R=Path('/root/.local/state/solum-codex/644af050bc09e8fe')
Q=R/'queen_trial'; A=R/'ue_runtime_owner_adaptation_v1'
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(65536),b''):h.update(b)
    return h.hexdigest()
def main():
    trial=json.loads(Path('/storage/emulated/0/Download/SOLUM_VFX_PUNCH_ZOOM_TRIAL_V1/trial_plan.json').read_text())
    selected=[('portal',R/'portal_aura_capture_result/playback_portal/staged','59e87b4acce07edad0c5256e0d26d2da.binding.json')]
    for row in trial['shots']:
        if row['name'] not in ('drop_sword','punch_lava','punch_crack'):continue
        roots=[A/'catalog_render_assets',A/'owner_render_assets']
        roots=[p for p in roots if (p/'assets/env/p63/vfx/imported_layer'/row['binding']).is_file()]
        if len(roots)!=1:raise ValueError('BINDING_ROOT_NOT_UNIQUE:'+row['name'])
        selected.append((row['name'],roots[0],row['binding']))
    staged=Q/'staged'; members={};owners=[]
    for i,(name,root,binding) in enumerate(selected):
        file=root/'assets/env/p63/vfx/imported_layer'/binding
        for path,(source,digest) in resource_closure(root,file).items():
            if path in members and members[path][1]!=digest:raise ValueError('RESOURCE_CONFLICT:'+path)
            members[path]=(source,digest)
        owners.append({'instance_id':'presentation_%02d'%i,'binding_asset':'env/p63/vfx/imported_layer/'+binding,'binding_sha256':sha(file)})
    if sum(p.stat().st_size for p,h in members.values())>192*1024*1024:raise ValueError('MOVIE_RESOURCE_BUDGET')
    for path,(source,digest) in members.items():
        target=staged/path;target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists():
            if sha(target)!=digest:raise ValueError('STAGED_RESOURCE_CHANGED:'+path)
        else:shutil.copyfile(source,target)
    bundle=staged/'assets/env/p63/vfx/imported_layer/queen_movie.binding.json'
    bundle.write_text(json.dumps({'schema':'solum.recorded-presentation-suite/v1','owner_instances':owners},indent=2))
    camera=json.loads((Q/'queen_camera_timeline.json').read_text());duration=camera['duration']
    cues=[[0,9.4666666667,0,3,0,1.12,-34,0],[9.4666666667,17.4,0,3,0,1.12,-34,0]]
    choices={'crystal':1,'jets':2,'sparks':1,'vortex':2,'orb':3,'ring':3}
    for shot in camera['shots']:
        frame=camera['frames'][shot['start_frame']]
        if frame['actor_visible']:continue
        slot=choices[frame['effect_preset']]
        cues.append([shot['start'],shot['end'],slot,.35 if slot!=3 else .2,0,0,0,1.1])
    (Q/'movie_sequence.json').write_text(json.dumps({'schema':'solum.recorded-scene-presentation/v1','duration':duration,'cues':cues},indent=2))
    keys=[];last=None
    for f in camera['frames']:
        if f['actor_visible']!=last:keys.append([f['time'],f['actor_visible']]);last=f['actor_visible']
    fixture=json.loads((Q/'queen_fixture.json').read_text());fixture['visibility_keys']=keys
    (Q/'queen_fixture.json').write_text(json.dumps(fixture,indent=2))
    door=json.loads((Q/'scene_fixture.json').read_text());door['visible_end']=17.4
    (Q/'scene_fixture.json').write_text(json.dumps(door,indent=2))
    receipt={'sources':[x[0] for x in selected],'resource_files':len(members),'resource_bytes':sum(p.stat().st_size for p,h in members.values()),'duration':duration,'frames':round(duration*60),'camera':'SUPPLIED_V5; FX_ONLY_TARGET_TRANSLATED_Z_PLUS_1.1_TO_EXISTING_SOURCE_ORIGIN','particle_retiming':False,'choreography':'TRIAL_CUT_CUES_NOT_AUTHOR_GAMEPLAY','known_missing':'PALM_FIRE_SOCKET; ANIMATION_POLISH; ORIGINAL_PRESets_SUBSTITUTED_BY_THREE_READY_WARRIOR_FIXTURES'}
    (Q/'movie_preparation_receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))
if __name__=='__main__':main()
