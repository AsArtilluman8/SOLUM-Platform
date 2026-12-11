"""Cold source-bound visual evidence for the semantic programme planner.
Descriptions/layer guesses are proposals. Display changes are not particle
velocity, source spawn, optical opacity, hidden geometry or material physics.
"""
import hashlib,json,math
from pathlib import Path
from PIL import ImageChops,ImageStat
from vfx_visual_input import load,png,file_bytes,fail,sha

MAX_SAMPLES=16
def analyze_temporal(package,*,samples,video_sha256,raw_temporal,model,revision):
    """One consumer of image and temporal admission; no separate executor truth."""
    from vfx_visual_temporal import admit
    result=analyze(package,samples=samples,video_sha256=video_sha256)
    frames=[dict(sha256=s['sha256'],time_s=s['time_s']) for s in samples]
    temporal=admit(raw_temporal,frames=frames,video_sha256=video_sha256,model=model,revision=revision)
    result['temporal_proposal']=temporal
    result['temporal_construction_candidates']=temporal['proposals']['layers'] if result['state']=='PROPOSAL_EVIDENCE_ONLY' else []
    result['phase_hypotheses']=[dict(role=layer['role'],label=phase['label'],
        first_sample_s=frames[phase['first_frame']]['time_s'],last_sample_s=frames[phase['last_frame']]['time_s'],
        authority='MODEL_HYPOTHESIS_WITHIN_SPARSE_SAMPLE_BOUNDS_NOT_EXACT_SPAWN_OR_LIFETIME')
        for layer in result['temporal_construction_candidates'] for phase in layer['phases']]
    return result
def analyze(package,*,samples=(),video_sha256=None):
    """samples: trusted decoder/user source stills, not model-selected file paths.
    Each requires path/sha256/time_s/shot. shot=None means unknown camera/cuts.
    Timing is a caller assertion until bound decoder provenance is supplied.
    """
    root=Path(package);d=load(root)
    if not isinstance(samples,(list,tuple)) or len(samples)>MAX_SAMPLES:fail('ANALYSIS_SAMPLE_BUDGET')
    if samples and (not isinstance(video_sha256,str) or len(video_sha256)!=64 or any(c not in '0123456789abcdef' for c in video_sha256)):fail('ANALYSIS_VIDEO_IDENTITY')
    observation=d['observation'];allowed=d['state']=='READY_FOR_ANALYSIS'
    rows=[];intervals=[];previous=None;last_time=-1;reference_found=False
    for index,sample in enumerate(samples):
        if not isinstance(sample,dict) or set(sample)!={'path','sha256','time_s','shot'}:fail('ANALYSIS_SAMPLE_SCHEMA')
        t=sample['time_s'];shot=sample['shot']
        if type(t)not in(int,float) or not math.isfinite(t) or not 0<=t<=86400 or t<=last_time:fail('ANALYSIS_SAMPLE_CLOCK')
        if shot is not None and (not isinstance(shot,str) or not 0<len(shot)<=64):fail('ANALYSIS_SHOT_IDENTITY')
        raw=file_bytes(sample['path'])
        if sha(raw)!=sample['sha256']:fail('ANALYSIS_SAMPLE_HASH')
        im=png(raw).convert('RGB')
        same=sample['sha256']==d['input_sha256'];reference_found|=same
        rows.append(dict(sample=index,time_s=t,source_sha256=sample['sha256'],shot=shot,
            observation_binding='ADMITTED_MODEL_FRAME' if same else 'NO_MODEL_OBSERVATION_FOR_THIS_FRAME',
            mean_display_rgb=[v/255 for v in ImageStat.Stat(im).mean],
            metric_scope='WHOLE_DISPLAY_FRAME_INCLUDES_CONTEXT_NOT_EFFECT_RADIOMETRY'))
        if previous is not None:
            prev,pim=previous
            same_shot=shot is not None and shot==prev['shot']
            equal_size=im.size==pim.size
            state='DISPLAY_CHANGE_UNATTRIBUTED' if same_shot and equal_size else 'WITHHELD_CAMERA_CUT_OR_ALIGNMENT_UNKNOWN'
            change=None
            if state=='DISPLAY_CHANGE_UNATTRIBUTED':
                change=sum(ImageStat.Stat(ImageChops.difference(pim,im)).mean)/(3*255)
            intervals.append(dict(start_s=prev['time_s'],end_s=t,state=state,mean_absolute_display_change=change,
                camera_assumption='SAME_SHOT_ASSERTED_BY_CALLER_NOT_VERIFIED' if same_shot else 'UNKNOWN_OR_CUT',
                particle_velocity='UNAVAILABLE',phase='UNAVAILABLE_NOT_SOURCE_EMITTER_STATE'))
        previous=(sample,im);last_time=t
    if samples and not reference_found:fail('ANALYSIS_REFERENCE_FRAME_NOT_IN_SEQUENCE')
    return dict(schema='solum.vfx.visual-analysis/v1',
        input_manifest_sha256=sha(file_bytes(root/'input.json')),input_sha256=d['input_sha256'],
        state='PROPOSAL_EVIDENCE_ONLY' if allowed else d['state'],
        appearance_claims=[dict(text=s,authority='MODEL_DESCRIPTION_NOT_PIXEL_OR_PHYSICS_MEASUREMENT',
            source_sha256=d['input_sha256']) for s in observation['observed_appearance']],
        layer_candidates=observation['construction_candidates'] if allowed else [],
        withheld_layer_candidates=observation['withheld_candidates'],
        region=dict(suggested=d['roi']['suggested'],confirmed=d['roi']['confirmed'],
            support_sha256=d['files']['support.png'],semantic='INTENT_REGION_NOT_RECOVERED_EFFECT_SILHOUETTE'),
        opacity=d['alpha'],context=d['unresolved_context'],unknowns=observation['unknowns'],
        source_video_sha256=video_sha256 if samples else None,
        time_provenance='CALLER_SUPPLIED_SAMPLE_TIMES_NOT_VERIFIED_DECODE_TRACE' if samples else 'SINGLE_IMAGE_NO_TIME',
        samples=rows,intervals=intervals,phase_hypotheses=[],
        hidden_3d='UNAVAILABLE',particle_state='UNAVAILABLE',construction_authorized=False,
        next_action='SEMANTIC_COMPOSITION_AND_RESOURCE_ADMISSION' if allowed else 'REFINE_REGION_AND_REOBSERVE',
        limits=['No source spawn/lifetime/velocity from display or model prose',
            'No phase interpolation across cuts','Unknown opacity/depth is not replaced with an opaque mesh'])
