"""Cold ML/MCP semantic plan -> existing generators -> canonical native source.
This is not another VFX IR/executor. Programme is construction/v1; resource jobs
are persisted provenance for its materials, never executable Python or shaders.
"""
import copy,hashlib,json,math,re,tempfile,struct
from pathlib import Path
from PIL import Image
from vfx_visual_observation import unique
from vfx_mask_stack import rasterize_path,MODES
from vfx_prepare_image import prepare as prepare_image
from vfx_public_bundle import publish_noreplace
from vfx_resource_catalog import CatalogSnapshot,CatalogError,valid_hash,MAX_BYTES

MAX_JOBS=16
MAX_TOTAL_PIXELS=1024*1024
class PlanError(ValueError):
    def __init__(self,reason):
        self.receipt=dict(OWNER='VFX_SEMANTIC_PLAN',REASON_CODE=reason,
            INPUT_STATE='untrusted semantic composition/resource proposal',EXPECTED='bounded canonical programme and closed typed resources',
            ACTUAL='plan not published',ACTION_TAKEN='preserve previous document; no runtime mutation or primitive substitution')
        super().__init__(reason)
def need(ok,reason):
    if not ok:raise PlanError(reason)
def identifier(value):return isinstance(value,str) and re.fullmatch('[a-zA-Z][a-zA-Z0-9_]{0,63}',value)is not None
def number(v,low,high):return type(v)in (int,float) and math.isfinite(v) and low<=v<=high
def digest(raw):return hashlib.sha256(raw).hexdigest()
def encode(value):return json.dumps(value,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(',',':')).encode()
def persist_native_batches(report,program,root):
    """Store existing derived wire,not executable jobs or a second programme.
    Native producer owns sampling/geometry. This cold boundary only validates
    framing/identity/budgets and selects deterministic project-relative names.
    """
    batches=report.pop('prepared_batches',None)
    if batches is None:return []
    need(report.get('generator')in ('solum.pcg32-plane-sprite/v1','solum.pcg32-sprite/v2','solum.pcg32-emitter/v3','solum.pcg32-modifiers/v4'),'NATIVE_GENERATOR_PROFILE')
    need(isinstance(batches,list) and 1<=len(batches)<=16,'NATIVE_BATCH_BUDGET')
    layers={layer['id']:layer for layer in program['layers']};seen=set();rows=[];total=0
    need(len(batches)==len(layers),'NATIVE_BATCH_LAYER_CLOSURE')
    for index,batch in enumerate(batches):
        path_batch=isinstance(batch,dict) and batch.get('packet_kind')=='PATH_FUNCTIONS'
        population='paths' if path_batch else 'particles'
        need(isinstance(batch,dict) and set(batch)=={'layer','material',population,'packet_hex','base_mesh_hex','position_space','packet_kind'},'NATIVE_BATCH_FIELDS')
        ident=batch['layer'];material=batch['material']
        need(identifier(ident) and ident in layers and ident not in seen,'NATIVE_BATCH_LAYER_ID');seen.add(ident)
        source=layers[ident]['node']
        need(identifier(material) and (source.get('material')==material if path_batch else source.get('materials')==[material]),'NATIVE_BATCH_MATERIAL_BINDING')
        need(type(batch[population])is int and 1<=batch[population]<=128,'NATIVE_BATCH_POPULATION')
        source=layers[ident]['node'];rate=source.get('motion',{}).get('emission',{}).get('mode')=='rate'
        need((1<=batch[population]<=source.get('count',0)) if rate else batch[population]==source.get('count',1),
            'NATIVE_BATCH_SOURCE_POPULATION')
        need(not rate or report['generator']in ('solum.pcg32-emitter/v3','solum.pcg32-modifiers/v4'),'NATIVE_EMITTER_PROFILE')
        need(batch['packet_kind'] in ('PATH_FUNCTIONS','PARTICLE_BIRTHS') and batch['position_space']=='SOLUM_Y_UP_METRES_FROM_AUTHORED_Z_UP','NATIVE_BATCH_PROFILE')
        need(not path_batch or source.get('op') in ('curves','sweep'),'NATIVE_PATH_SOURCE')
        blobs=[]
        for field in ('packet_hex','base_mesh_hex'):
            value=batch[field];need(isinstance(value,str) and 0<len(value)<=512*1024 and len(value)%2==0
                and re.fullmatch('[0-9a-f]+',value)is not None,'NATIVE_BATCH_HEX_BUDGET')
            blobs.append(bytes.fromhex(value))
        packet,mesh=blobs;total+=len(packet)+len(mesh);need(total<=1024*1024,'NATIVE_BATCH_BYTE_BUDGET')
        camera=layers[ident]['node'].get('alignment')=='camera'
        spin='rotation'in source or 'angular_velocity'in source
        need(not spin or report['generator']=='solum.pcg32-modifiers/v4','NATIVE_MODIFIER_PROFILE')
        need(not camera or report['generator']in ('solum.pcg32-sprite/v2','solum.pcg32-emitter/v3','solum.pcg32-modifiers/v4'),'NATIVE_CAMERA_PROFILE')
        need(len(packet)>=20 and packet[:8]==(b'SVXFUNC1' if path_batch else b'SVXPART4' if spin else b'SVXPART3' if camera else b'SVXPART2')
            and len(mesh)>=24 and mesh[:8]==b'SVXMESH2','NATIVE_BATCH_MAGIC')
        if path_batch:
            vertices,indices=struct.unpack_from('<2I',packet,8)
            need(3<=vertices<=65535 and 3<=indices<=49152 and indices%3==0
                and len(packet)==56+vertices*80+indices*2,'NATIVE_PATH_WIRE')
        else:
            vertices,indices,numbers=struct.unpack_from('<3I',packet,8)
            need(vertices==batch['particles']*4 and indices==batch['particles']*6
                and 24<=numbers<=53400 and len(packet)==20+numbers*8+vertices*4+indices*2,'NATIVE_PARTICLE_WIRE')
        need(struct.unpack_from('<4I',mesh,8)==(2,vertices,indices,8) and len(mesh)==24+vertices*32+indices*2,'NATIVE_MESH_WIRE')
        relative=Path('derived')/('batch_'+str(index));(root/relative).mkdir(parents=True)
        paths={}
        for name,raw in [('geometry.svxf' if path_batch else 'particles.svxf',packet),('base.svxm',mesh)]:
            path=relative/name;(root/path).write_bytes(raw);paths[name]=dict(path=path.as_posix(),sha256=digest(raw))
        row=dict(layer=ident,material=material,files=paths,packet_kind=batch['packet_kind'],position_space=batch['position_space'])
        row[population]=batch[population];rows.append(row)
    report['prepared_batch_count']=len(rows)
    return rows
def admit(raw,*,analysis_sha256,analysis_json=None):
    need(isinstance(analysis_sha256,str) and re.fullmatch('[0-9a-f]{64}',analysis_sha256)is not None,'ANALYSIS_IDENTITY')
    source_unknowns=['VISUAL_EVIDENCE_CONTENT_NOT_SUPPLIED_ALL_PARAMETERS_ARE_DESIGN_CHOICES']
    if analysis_json is not None:
        need(isinstance(analysis_json,str) and len(analysis_json)<=128*1024,'ANALYSIS_BUDGET')
        need(digest(analysis_json.encode())==analysis_sha256,'ANALYSIS_HASH_MISMATCH')
        try:evidence=json.loads(analysis_json,object_pairs_hook=unique)
        except (ValueError,RecursionError):raise PlanError('ANALYSIS_JSON')
        need(isinstance(evidence,dict) and evidence.get('schema')=='solum.vfx.visual-analysis/v1' and evidence.get('construction_authorized')is False,'ANALYSIS_SCHEMA')
        need(evidence.get('state')=='PROPOSAL_EVIDENCE_ONLY','VISUAL_INTENT_REQUIRES_REOBSERVATION')
        need(isinstance(evidence.get('unknowns'),list),'ANALYSIS_UNKNOWNS')
        source_unknowns=list(evidence['unknowns'])
        temporal=evidence.get('temporal_proposal',{})
        need(isinstance(temporal,dict) and isinstance(temporal.get('proposals',{}),dict),'ANALYSIS_TEMPORAL_SCHEMA')
        need(isinstance(temporal.get('proposals',{}).get('unknowns',[]),list),'ANALYSIS_TEMPORAL_UNKNOWNS')
        source_unknowns+=temporal.get('proposals',{}).get('unknowns',[])
        if temporal.get('unclaimed_frames'):source_unknowns.append('MODEL_DID_NOT_COVER_ALL_SAMPLED_FRAMES_NO_ABSENCE_OR_COMPLETE_LIFECYCLE_PROOF')
        if evidence.get('opacity',{}).get('state')=='UNAVAILABLE':source_unknowns.append('REFERENCE_OPTICAL_OPACITY_UNAVAILABLE')
        source_unknowns.append('DEPTH_SCALE_AND_MOTION_ARE_PROPOSED_DESIGN_NOT_RECOVERED_WORLD_STATE')
        need(len(source_unknowns)<=64 and all(isinstance(s,str) and 0<len(s)<=512 for s in source_unknowns),'ANALYSIS_UNKNOWN_BUDGET')
    need(isinstance(raw,str) and len(raw)<=128*1024,'OUTPUT_BUDGET')
    try:
        encoded=raw.encode('utf-8');need(len(encoded)<=128*1024,'OUTPUT_BUDGET')
        p=json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _:(_ for _ in ()).throw(PlanError('NONFINITE')))
    except PlanError:raise
    except (ValueError,UnicodeError,RecursionError):raise PlanError('STRICT_JSON')
    try:encode(p)
    except (ValueError,UnicodeError,RecursionError):raise PlanError('FINITE_UTF8_PROGRAM_REQUIRED')
    need(isinstance(p,dict) and set(p)=={'program','resource_jobs','assumptions','unknowns'},'PLAN_SCHEMA')
    for field in ('assumptions','unknowns'):
        need(isinstance(p[field],list) and len(p[field])<=32 and all(isinstance(s,str) and 0<len(s)<=512 for s in p[field]),'CLAIM_BUDGET')
    program=p['program']
    need(isinstance(program,dict) and set(program)=={'schema','revision','scene','anchors','phases','layers','provenance'} and program['schema']=='solum.vfx.construction/v1','CANONICAL_PROGRAM_REQUIRED')
    need(isinstance(program['provenance'],dict),'PROVENANCE_OBJECT')
    need(isinstance(program['scene'],dict) and isinstance(program['scene'].get('materials'),dict),'MATERIAL_TABLE')
    need('ground'not in program['scene'],'MODEL_CONTEXT_GEOMETRY_FORBIDDEN')
    jobs=p['resource_jobs'];need(isinstance(jobs,list) and len(jobs)<=MAX_JOBS,'RESOURCE_JOB_BUDGET')
    seen=set();targets=set();pixels=0
    for job in jobs:
        need(isinstance(job,dict) and {'id','kind','material'}<=set(job),'RESOURCE_JOB_SCHEMA')
        need(identifier(job['id']) and job['id']not in seen,'RESOURCE_JOB_ID');seen.add(job['id'])
        target=job['material'];slot=job.get('slot','layer_texture')
        need(identifier(target) and identifier(slot) and (target,slot) not in targets,'RESOURCE_JOB_MATERIAL');targets.add((target,slot))
        material=program['scene']['materials'].get(target)
        need(isinstance(material,dict) and isinstance(material.get('sprite'),dict) and 'resource'not in material['sprite'],'JOB_TARGET_REQUIRES_UNBOUND_SPRITE')
        extra={'slot','color_space'} if 'slot' in job else set()
        need(('color_space' in job)==('slot' in job),'JOB_ROLE_REQUIRES_SLOT')
        if extra:
            entry=material.get('material_inputs',{}).get(slot)
            need(slot!='layer_texture' and isinstance(entry,dict) and set(entry)=={'color_space'}
                 and entry['color_space']==job['color_space'] and entry['color_space'] in ('SRGB_COLOR','LINEAR_DATA'),
                 'JOB_INPUT_SLOT_UNBOUND_OR_ROLE')
            need(job['color_space']!='LINEAR_DATA' or job['kind'] in ('MASK_STACK','DENSITY_FIELD','CATALOG_RGBA'),'JOB_LINEAR_RESOURCE_AUTHORITY')
        if job['kind']=='MASK_STACK':
            need(set(job)-extra=={'id','kind','material','size','rgb','stack'},'MASK_JOB_SCHEMA')
            size=job['size'];need(isinstance(size,list) and len(size)==2 and all(type(x)is int and 1<=x<=512 for x in size),'MASK_JOB_SIZE')
            pixels+=size[0]*size[1];need(pixels<=MAX_TOTAL_PIXELS,'RESOURCE_PIXEL_BUDGET')
            need(isinstance(job['rgb'],list) and len(job['rgb'])==3 and all(type(x)is int and 0<=x<=255 for x in job['rgb']),'MASK_JOB_RGB')
            stack=job['stack'];need(isinstance(stack,dict) and set(stack)=={'schema','layers'} and stack['schema']=='solum.vfx.mask-stack/v2','MASK_JOB_STACK')
            need(isinstance(stack['layers'],list) and 1<=len(stack['layers'])<=16,'MASK_JOB_LAYERS')
            for layer in stack['layers']:
                need(isinstance(layer,dict) and 'path'in layer and not set(layer)-{'path','mode','opacity','invert','feather'},'MASK_JOB_PATH_ONLY_NO_FILES')
                need(layer.get('mode','ADD')in MODES and number(layer.get('opacity',1),0,1) and type(layer.get('invert',False))is bool and number(layer.get('feather',0),0,32),'MASK_JOB_CONTROLS')
                try:mask=rasterize_path(tuple(size),layer['path'])
                except (ValueError,TypeError,KeyError):raise PlanError('MASK_JOB_PATH_REJECTED')
                need(mask is not None,'MASK_JOB_UNFINISHED_PATH')
        elif job['kind']=='DENSITY_FIELD':
            need(set(job)-extra=={'id','kind','material','field'},'DENSITY_JOB_SCHEMA')
            from vfx_density_field import validate
            try:validate(job['field'])
            except ValueError as cause:raise PlanError(str(cause)) from cause
            size=job['field']['size'];pixels+=size[0]*size[1]
            need(pixels<=MAX_TOTAL_PIXELS,'RESOURCE_PIXEL_BUDGET')
        elif job['kind']=='CATALOG_RGBA':
            need(set(job)-extra=={'id','kind','material','resource_id','sha256'},'CATALOG_JOB_SCHEMA')
            need(identifier(job['resource_id']) and valid_hash(job['sha256']),'CATALOG_JOB_REFERENCE')
        elif job['kind']=='COHERENT_RGBA_ML':
            need(set(job)-extra=={'id','kind','material','description','temporal'},'ML_RESOURCE_JOB_SCHEMA')
            need(isinstance(job['description'],str) and 0<len(job['description'])<=1024 and type(job['temporal'])is bool,'ML_RESOURCE_JOB_FIELDS')
        else:raise PlanError('RESOURCE_JOB_KIND_UNSUPPORTED')
    # External resource paths are not an arbitrary file-reading capability.
    # Existing assets need a separate trusted hash-bound catalog, not model URLs.
    for material in program['scene']['materials'].values():
        need(isinstance(material,dict),'MATERIAL_OBJECT')
        if 'sprite'in material:need(isinstance(material['sprite'],dict) and 'resource'not in material['sprite'],'MODEL_RESOURCE_PATH_FORBIDDEN')
        inputs=material.get('material_inputs',{})
        need(isinstance(inputs,dict) and len(inputs)<=7,'MODEL_MATERIAL_INPUT_BUDGET')
        for name,entry in inputs.items():
            need(identifier(name) and name!='layer_texture' and isinstance(entry,dict)
                 and set(entry)=={'color_space'} and entry['color_space'] in ('SRGB_COLOR','LINEAR_DATA'),
                 'MODEL_INPUT_RESOURCE_PATH_FORBIDDEN')
        need(not inputs or 'authored_functions' in material,'MODEL_INPUTS_REQUIRE_GRAPH')
    sprite_targets={(name,'layer_texture') for name,m in program['scene']['materials'].items() if 'sprite'in m}
    sprite_targets.update((name,slot) for name,m in program['scene']['materials'].items() for slot in m.get('material_inputs',{}))
    need(sprite_targets==targets,'UNBOUND_OR_UNUSED_RESOURCE_JOB')
    return dict(schema='solum.vfx.semantic-plan/v1',analysis_sha256=analysis_sha256,
        analysis_json=analysis_json,source_unknowns=source_unknowns,
        raw_model_output_sha256=digest(encoded),proposal=p,
        execution_authorized=False,authority='PROPOSED_DESIGN_NOT_RECOVERED_SOURCE_PARAMETERS')

def cook(admitted,output,*,lowerer,resource_scope,catalog=None):
    """Trusted caller injects existing native compiler/context, never model code.
    All jobs and lowering finish in staging before a single non-overwrite publish.
    """
    need(isinstance(admitted,dict) and admitted.get('schema')=='solum.vfx.semantic-plan/v1','ADMITTED_PLAN_REQUIRED')
    # Re-admit the proposal; a caller cannot mutate a previously checked dict.
    plan=admit(encode(admitted['proposal']).decode(),analysis_sha256=admitted['analysis_sha256'],analysis_json=admitted.get('analysis_json'))
    output=Path(output).absolute();need(not output.exists() and not output.is_symlink(),'OUTPUT_EXISTS')
    resolved={};catalog_pixels=0;catalog_bytes=0
    for job in plan['proposal']['resource_jobs']:
        need(job['kind']!='COHERENT_RGBA_ML','COHERENT_RGBA_PROVIDER_NOT_CONNECTED')
        if job['kind']=='CATALOG_RGBA':
            need(isinstance(catalog,CatalogSnapshot),'TRUSTED_RESOURCE_CATALOG_REQUIRED')
            try:resolved[job['id']]=catalog.resolve(job['resource_id'],job['sha256'])
            except CatalogError as cause:
                error=PlanError(cause.receipt['REASON_CODE']);error.receipt['ACTUAL']=cause.receipt
                raise error from cause
            image=resolved[job['id']];catalog_pixels+=image.width*image.height;catalog_bytes+=len(image.raw)
            expected_role='linear' if job.get('color_space')=='LINEAR_DATA' else 'srgb'
            need(image.color_space==expected_role,'CATALOG_JOB_COLOR_ROLE_MISMATCH')
            need(catalog_bytes<=MAX_BYTES,'RESOURCE_BYTE_BUDGET')
        else:
            size=job['field']['size'] if job['kind']=='DENSITY_FIELD' else job['size']
            catalog_pixels+=size[0]*size[1]
        need(catalog_pixels<=MAX_TOTAL_PIXELS,'RESOURCE_PIXEL_BUDGET')
    program=copy.deepcopy(plan['proposal']['program']);pack=[];jobs=[]
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.semantic-plan-',dir=output.parent) as folder:
        root=Path(folder)
        for job in plan['proposal']['resource_jobs']:
            relative=Path('resources')/job['id'];path=root/relative;path.mkdir(parents=True)
            if job['kind']=='CATALOG_RGBA':
                image=resolved[job['id']];texture=relative/'texture.png'
                (root/texture).write_bytes(image.raw)
                receipt=dict(owner='TRUSTED_CATALOG_BYTE_COPY',catalog_sha256=catalog.sha256,
                    resource_id=job['resource_id'],source_sha256=image.sha256,license=image.license,
                    source=image.source,usage=image.usage,rights='TRUSTED_CALLER_DECLARATION_NOT_LEGAL_VERIFICATION',
                    color_space=image.color_space,alpha_mode='straight',width=image.width,height=image.height)
            elif job['kind']=='DENSITY_FIELD':
                from vfx_density_field import prepare
                texture=relative/'texture.png'
                try:receipt=prepare(job['field'],root/texture)
                except (ValueError,OSError) as cause:
                    error=PlanError('DENSITY_RESOURCE_GENERATION_FAILED')
                    error.receipt['ACTUAL']=str(cause)[:1024]
                    raise error from cause
            else:
                Image.new('RGBA',tuple(job['size']),tuple(job['rgb'])+(255,)).save(path/'source.png')
                (path/'mask.json').write_bytes(encode(job['stack']))
                receipt=prepare_image(path/'source.png',path/'cooked',mask_stack=path/'mask.json')
                need(not receipt['foreground_empty'],'GENERATED_RESOURCE_EMPTY')
                texture=relative/'cooked/texture.png'
            sha=digest((root/texture).read_bytes())
            role=job.get('color_space','SRGB_COLOR')
            resource=dict(path=texture.as_posix(),sha256=sha,color_space='srgb' if role=='SRGB_COLOR' else 'linear',alpha_mode='straight')
            material=program['scene']['materials'][job['material']]
            if 'slot' in job:material['material_inputs'][job['slot']]['resource']=resource
            else:material['sprite']['resource']=resource
            pack.append(dict(type='TEXTURE',colorSpace=role,sha256=sha,location='project:'+texture.as_posix()))
            jobs.append(dict(job=job['id'],material=job['material'],resource=resource,preparation=receipt))
        program['provenance'].update(visual_analysis_sha256=admitted['analysis_sha256'],
            resource_jobs=plan['proposal']['resource_jobs'],design_assumptions=plan['proposal']['assumptions'],
            unresolved=list(dict.fromkeys(plan['source_unknowns']+plan['proposal']['unknowns'])),construction_authority='MODEL_DESIGN_NOT_SOURCE_RECOVERY')
        if resolved:
            program['provenance']['catalog_resources']=[row for row in jobs if row['job'] in resolved]
        try:
            if pack:
                with resource_scope(root,pack):recipe,report=lowerer(program)
            else:recipe,report=lowerer(program)
        except (ValueError,TypeError,KeyError,IndexError) as cause:
            error=PlanError('EXISTING_NATIVE_OR_RECIPE_ADMISSION_REJECTED')
            error.receipt['ACTUAL']=str(cause)[:1024]
            raise error from cause
        report=copy.deepcopy(report)
        if 'path_preparation' in report:
            # Trusted producer lineage belongs in the saved editable source,
            # not only import evidence that sterile reopen deliberately drops.
            # This annotation changes no parameters,coefficients or resources.
            contract=copy.deepcopy(report['path_preparation'])
            need(isinstance(contract,dict) and contract.get('generator')=='solum.parallel-transport-path/v1',
                 'PATH_PRODUCER_CONTRACT')
            construction=recipe.get('provenance',{}).get('construction',{})
            need(isinstance(construction.get('input_provenance'),dict),'PATH_PRODUCER_PROVENANCE_OWNER')
            program['provenance']['path_preparation']=contract
            construction['input_provenance']['path_preparation']=copy.deepcopy(contract)
        derived=persist_native_batches(report,program,root)
        for name,value in [('plan.json',admitted),('program.json',program),('recipe.json',recipe),('native_report.json',report),('resource_jobs.json',jobs),('resource_pack.json',pack)]:
            (root/name).write_bytes(encode(value))
        if derived:(root/'derived_batches.json').write_bytes(encode(dict(generator=report['generator'],batches=derived)))
        manifest={str(p.relative_to(root)):digest(p.read_bytes()) for p in root.rglob('*') if p.is_file()}
        (root/'manifest.json').write_bytes(encode(dict(schema='solum.vfx.semantic-cook/v1',files=manifest,
            status='NATIVE_LOWERED_NOT_RENDERED_OR_VISUAL_ACCEPTANCE')))
        publish_noreplace(root,output)
    return dict(program=program,recipe=recipe,native_report=report,resources=pack,manifest=manifest,derived_batches=derived)
