"""Fail-closed cold admission of model visual proposals, never a VFX executor.
Source identity is supplied by the trusted job/controller, not model text.
NEEDS_REGION must not turn a guessed background layer into generated geometry.
"""
import hashlib,json,math,re
MAX_BYTES=32768
REPRESENTATIONS={'sprite_layers','particles','ribbon','swept_surface','decal','light'}
class ObservationError(ValueError):
    def __init__(self,reason):
        self.receipt=dict(OWNER='VFX_VISUAL_OBSERVATION_ADMISSION',REASON_CODE=reason,
            INPUT_STATE='untrusted model JSON',EXPECTED='bounded proposal with source identity and uncertainty',
            ACTUAL='proposal not admitted',ACTION_TAKEN='preserve source; no geometry/asset mutation')
        super().__init__(reason)
def need(ok,reason):
    if not ok:raise ObservationError(reason)
def unique(pairs):
    out={}
    for key,value in pairs:
        need(key not in out,'DUPLICATE_KEY');out[key]=value
    return out
def text(value,limit=512):
    if not isinstance(value,str) or not 0<len(value.strip())<=limit:return False
    try:value.encode('utf-8');return True
    except UnicodeError:return False
def strings(value,max_count=16):return isinstance(value,list) and len(value)<=max_count and all(text(v) for v in value)
def admit_response(raw,*,input_sha256,model,revision):
    need(isinstance(raw,str) and len(raw)<=MAX_BYTES,'OUTPUT_BYTE_BUDGET')
    try:encoded=raw.encode('utf-8')
    except UnicodeError:raise ObservationError('INVALID_UNICODE')
    need(len(encoded)<=MAX_BYTES,'OUTPUT_BYTE_BUDGET')
    need(isinstance(input_sha256,str) and re.fullmatch('[0-9a-f]{64}',input_sha256) is not None,'INPUT_HASH')
    need(text(model,128) and isinstance(revision,str) and re.fullmatch('[0-9a-f]{40}',revision) is not None,'PROVIDER_IDENTITY')
    try:d=json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _:(_ for _ in ()).throw(ObservationError('NONFINITE')))
    except (json.JSONDecodeError,UnicodeError,RecursionError):raise ObservationError('STRICT_JSON_REQUIRED')
    need(isinstance(d,dict) and set(d)=={'decision','summary','effect_bbox','context_objects','observed','proposed_layers','unknowns'},'OUTPUT_SCHEMA')
    need(d['decision']in ('ACCEPT','NEEDS_REGION','REJECT_HIGH_CONFIDENCE'),'DECISION_ENUM')
    need(text(d['summary']) and strings(d['context_objects']) and strings(d['observed']) and strings(d['unknowns']),'TEXT_BUDGET')
    box=d['effect_bbox'];need(isinstance(box,list) and len(box)==4 and all(type(v)in (int,float) and math.isfinite(v) and 0<=v<=1 for v in box),'NORMALIZED_BBOX')
    need(box[0]<=box[2] and box[1]<=box[3],'BBOX_ORDER')
    layers=d['proposed_layers'];need(isinstance(layers,list) and len(layers)<=6,'LAYER_BUDGET')
    for layer in layers:
        need(isinstance(layer,dict) and set(layer)=={'role','representation','reason'},'LAYER_SCHEMA')
        need(text(layer['role'],128) and text(layer['reason']) and isinstance(layer['representation'],str) and layer['representation']in REPRESENTATIONS,'LAYER_CAPABILITY')
    if d['decision']=='ACCEPT':need(box[0]<box[2] and box[1]<box[3] and bool(layers),'ACCEPT_WITHOUT_SUPPORT')
    if d['decision']=='REJECT_HIGH_CONFIDENCE':need(box==[0,0,0,0] and not layers,'REJECT_CONTRADICTION')
    return dict(schema='solum.vfx.visual-observation/v1',input_sha256=input_sha256,
        provider=dict(model=model,revision=revision),model_output_sha256=hashlib.sha256(raw.encode()).hexdigest(),
        decision=d['decision'],state={'ACCEPT':'PROPOSAL_ONLY','NEEDS_REGION':'WAIT_FOR_REGION','REJECT_HIGH_CONFIDENCE':'NO_EFFECT'}[d['decision']],
        summary=d['summary'],effect_bbox=box,context_objects=d['context_objects'],observed_appearance=d['observed'],
        construction_candidates=layers if d['decision']=='ACCEPT' else [],
        withheld_candidates=layers if d['decision']!='ACCEPT' else [],unknowns=d['unknowns'],
        temporal_evidence='NOT_AVAILABLE_SINGLE_IMAGE',
        execution_status='NOT_AUTHORIZED_BY_OBSERVATION_ALONE_REQUIRES_SEMANTIC_PROGRAMME_AND_RESOURCE_ADMISSION')
