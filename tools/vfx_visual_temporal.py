"""Bounded multi-frame model proposals; no recovered simulation state."""
import hashlib,json,math,re
from vfx_visual_observation import unique,need,text,strings,REPRESENTATIONS
def admit(raw,*,frames,video_sha256,model,revision):
    need(isinstance(raw,str) and len(raw)<=32768,'TEMPORAL_OUTPUT_BUDGET')
    try:encoded=raw.encode('utf-8')
    except UnicodeError:need(False,'TEMPORAL_INVALID_UNICODE')
    need(len(encoded)<=32768,'TEMPORAL_OUTPUT_BUDGET')
    need(isinstance(video_sha256,str) and re.fullmatch('[0-9a-f]{64}',video_sha256)is not None,'TEMPORAL_VIDEO_HASH')
    need(text(model,128) and isinstance(revision,str) and re.fullmatch('[0-9a-f]{40}',revision)is not None,'TEMPORAL_PROVIDER')
    need(isinstance(frames,list) and 2<=len(frames)<=8,'TEMPORAL_FRAME_BUDGET')
    last=-1
    for f in frames:
        need(isinstance(f,dict) and set(f)=={'sha256','time_s'},'TEMPORAL_FRAME_SCHEMA')
        t=f['time_s'];need(type(t)in(int,float) and math.isfinite(t) and last<t<=86400 and t>=0,'TEMPORAL_CLOCK')
        need(isinstance(f['sha256'],str) and re.fullmatch('[0-9a-f]{64}',f['sha256'])is not None,'TEMPORAL_FRAME_HASH');last=t
    try:d=json.loads(raw,object_pairs_hook=unique)
    except (ValueError,RecursionError):need(False,'TEMPORAL_STRICT_JSON')
    need(isinstance(d,dict) and set(d)=={'camera','layers','motion','unknowns'},'TEMPORAL_SCHEMA')
    c=d['camera'];need(isinstance(c,dict) and set(c)=={'assessment','reason'},'TEMPORAL_CAMERA_SCHEMA')
    need(c['assessment']in ('STATIC','MOVING','CUTS','UNKNOWN') and text(c['reason']),'TEMPORAL_CAMERA')
    need(isinstance(d['layers'],list) and 1<=len(d['layers'])<=6,'TEMPORAL_LAYER_BUDGET')
    def indices(v):return isinstance(v,list) and 1<=len(v)<=len(frames) and all(type(i)is int and 0<=i<len(frames) for i in v) and v==sorted(set(v))
    warnings=[];claimed=set()
    for layer in d['layers']:
        need(isinstance(layer,dict) and set(layer)=={'role','representation','appearance','frames','phases'},'TEMPORAL_LAYER_SCHEMA')
        need(text(layer['role'],128) and isinstance(layer['representation'],str) and layer['representation']in REPRESENTATIONS and text(layer['appearance']) and indices(layer['frames']),'TEMPORAL_LAYER_FIELDS')
        claimed.update(layer['frames'])
        need(isinstance(layer['phases'],list) and len(layer['phases'])<=8,'TEMPORAL_PHASE_BUDGET')
        for phase in layer['phases']:
            need(isinstance(phase,dict) and set(phase)=={'label','first_frame','last_frame'},'TEMPORAL_PHASE_SCHEMA')
            need(text(phase['label'],128) and type(phase['first_frame'])is int and type(phase['last_frame'])is int and 0<=phase['first_frame']<=phase['last_frame']<len(frames),'TEMPORAL_PHASE_RANGE')
            # Layer frames are representative citations, not an exhaustive
            # visibility list. Phase endpoints are independently bound samples.
            claimed.update((phase['first_frame'],phase['last_frame']))
    need(isinstance(d['motion'],list) and len(d['motion'])<=8 and strings(d['unknowns']),'TEMPORAL_MOTION_BUDGET')
    for index,motion in enumerate(d['motion']):
        need(isinstance(motion,dict) and {'frames','description'}<=set(motion)<= {'frames','description','confounds'} and indices(motion['frames']) and text(motion['description']),'TEMPORAL_MOTION_FIELDS')
        if 'confounds'not in motion:
            motion['confounds']=['UNAVAILABLE_NOT_PROVIDED_BY_MODEL_CAMERA_AND_CUTS_NOT_VERIFIED']
            warnings.append(dict(field=f'motion.{index}.confounds',reason='MISSING_RETAINED_AS_UNKNOWN_NOT_NEGATIVE_EVIDENCE'))
        need(strings(motion['confounds']),'TEMPORAL_CONFOUNDS')
        need(len(motion['frames'])>=2,'TEMPORAL_MOTION_REQUIRES_INTERVAL')
        claimed.update(motion['frames'])
    return dict(schema='solum.vfx.temporal-proposal/v1',video_sha256=video_sha256,frames=frames,
        provider=dict(model=model,revision=revision),model_output_sha256=hashlib.sha256(raw.encode()).hexdigest(),
        proposals=d,authority='MODEL_HYPOTHESES_FROM_SAMPLED_DISPLAY_FRAMES_NOT_RECOVERED_SOURCE_STATE',
        admission_warnings=warnings,unclaimed_frames=sorted(set(range(len(frames)))-claimed),
        motion_space='DISPLAY_ONLY_NO_WORLD_VELOCITY',phase_time='SAMPLE_BOUNDS_NOT_EXACT_EMITTER_START_OR_END',
        layer_continuity='MODEL_HYPOTHESIS_NOT_PARTICLE_ID_TRACKING',construction_authorized=False)
