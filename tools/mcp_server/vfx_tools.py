"""Allowlisted MCP transport to canonical authoring and existing native preview.

No particle evaluator,recipe/history copy,renderer or asset store lives here.
One bounded JVM lease retains the existing AuthoringApi revision/ownership.
"""
import atexit,hashlib,json,os,re,secrets,sys,threading,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools'))
from vfx_author import open_session

EDIT={'create','recipe.duration','lighting.configure','layer.add','layer.remove','layers.keep','layer.duplicate',
    'layer.size','layer.enabled','layer.space','layer.renderer','layer.spawn','layer.emission','layer.resources',
    'layer.mesh','layer.texture','layer.baked','module.add','module.set','module.remove','module.enabled','module.move',
    'module.source','layer.size_source','event.bind','material.color','material.program','material.scalar',
    'material.source','material.gradient','material.channel','material.surface','material.erosion','material.emission_mode',
    'material.flow_velocity','construction.stages','gesture','undo','redo'}

def need(ok,reason):
    if not ok:raise ValueError(reason)

def native_config():
    """Launcher-owned configuration only;not an MCP executable/path argument."""
    path=os.environ.get('SOLUM_VFX_NATIVE_PROVIDERS')
    if path is None:return {}
    file=Path(path)
    need(file.is_file()and not file.is_symlink()and file.stat().st_size<=8192,'VFX_NATIVE_PROVIDER_CONFIG_UNSAFE')
    data=json.loads(file.read_text())
    keys={'native_library','native_sha256','stage_library','stage_sha256','consumer_library','consumer_sha256'}
    need(isinstance(data,dict)and set(data)==keys and all(isinstance(v,str)for v in data.values()),'VFX_NATIVE_PROVIDER_CONFIG_SCHEMA')
    return data

class VfxTools:
    def __init__(self):self.sessions={};self.lock=threading.Lock()
    @staticmethod
    def release(state):
        preview_status='NOT_ATTACHED'
        try:
            if state.get('preview'):state['preview'].close();preview_status='DETACHED'
        except (OSError,ValueError):preview_status='UNAVAILABLE_HOST_LOST'
        finally:state['owner'].close()
        return preview_status
    def close(self):
        for state in self.sessions.values():
            self.release(state)
        self.sessions.clear()
    def state(self,args):
        key=args.get('session_id');need(isinstance(key,str)and key in self.sessions,'VFX_SESSION_NOT_FOUND');return self.sessions[key]
    def request(self,state,command):
        try:return state['owner'].request(command)
        except (ValueError,OSError)as error:
            # Process/transport death loses unsaved owner memory,not a saved file.
            # Persist a bounded causal receipt before the next owner is opened.
            receipt=dict(OWNER='VFX_AUTHORING_TRANSPORT',REASON_CODE=str(error)[:300],
                INPUT_STATE=dict(operation=command.get('op'),build_identity=state['owner'].identity,backend='HOST_AUTHORING_NO_GPU'),
                EXPECTED='ONE_RESPONSE_FROM_LIVE_CANONICAL_OWNER',ACTUAL=dict(process_exit=state['owner'].process.poll(),command_may_have_committed=True),
                ACTION_TAKEN='CLOSE_FAILED_OWNER_NO_RETRY_RECONCILE_SAVED_FILE_ON_REOPEN_UNSAVED_MEMORY_UNAVAILABLE')
            try:
                folder=state['project']/'.diagnostics';need(not folder.is_symlink(),'DIAGNOSTIC_SCOPE');folder.mkdir(exist_ok=True)
                file=folder/'authoring_exit.json';need(not file.is_symlink(),'DIAGNOSTIC_SYMLINK')
                file.write_text(json.dumps(receipt,indent=2)+'\n')
            except (OSError,ValueError):pass
            try:state['owner'].close()
            except (OSError,ValueError):pass
            raise
    def invoke(self,name,args):
        with self.lock:
            if name=='vfx.catalog':
                try:
                    from .vfx_catalog import catalogue
                except ImportError:
                    from vfx_catalog import catalogue
                return catalogue(EDIT)
            if name=='vfx.open':
                project=args.get('project');need(isinstance(project,str)and re.fullmatch('[A-Za-z0-9_-]{1,64}',project),'VFX_PROJECT_ID_INVALID')
                need(not self.sessions,'VFX_ONE_ACTIVE_OWNER_CLOSE_FIRST')
                root=Path(os.environ.get('SOLUM_VFX_PROJECTS_ROOT',str(ROOT/'_work/vfx_mcp_projects')))
                need(not root.is_symlink(),'VFX_PROJECT_ROOT_SYMLINK');root.mkdir(parents=True,exist_ok=True)
                folder=root/project;need(not folder.is_symlink(),'VFX_PROJECT_SYMLINK');folder.mkdir(exist_ok=True)
                need(folder.resolve().parent==root.resolve(),'VFX_PROJECT_SCOPE')
                config=native_config();owner=open_session(folder,**config);state=dict(owner=owner,project=folder,preview=None,native_config=config)
                try:
                    if args.get('preview_profile'):
                        from vfx_public_bundle import read,preview_profile
                        raw=read(folder.resolve(),args['preview_profile'],8192);preview_profile(raw)
                        state['profile_path']=args['preview_profile'];state['profile_sha256']=hashlib.sha256(raw).hexdigest()
                    if args.get('pack'):
                        row=self.request(state,dict(op='pack.open',path=args['pack']));need(row['status']=='PASS',row.get('REASON_CODE','PACK_OPEN_REJECTED'))
                    if args.get('document'):
                        row=self.request(state,dict(op='load',path=args['document']));need(row['status']=='PASS',row.get('REASON_CODE','DOCUMENT_OPEN_REJECTED'))
                    row=self.request(state,dict(op='inspect'));key=secrets.token_hex(12);self.sessions[key]=state
                    return dict(session_id=key,owner='SolumVfxAuthoringApi',inspection=row,gpu_status='NOT_PREVIEWED',
                        preview_profile_sha256=state.get('profile_sha256','UNBOUND'),
                        adapter_build_sha256=owner.identity,host_api_sha256=owner.api_pins,
                        authoring_jvm_heap_mib=owner.jvm_heap_mib,
                        native_provider_sha256={Path(p).name:h for p,h in owner.native_pins.items()})
                except BaseException:owner.close();raise
            state=self.state(args)
            if name=='vfx.close':
                preview_status=self.release(state);del self.sessions[args['session_id']]
                return dict(status='CLOSED',unsaved_memory_released=True,native_preview_release=preview_status)
            if name=='vfx.inspect':
                return dict(inspection=self.request(state,dict(op='inspect')),capabilities=self.request(state,dict(op='capabilities')),
                    dependencies=self.request(state,dict(op='dependencies')),gpu_status='NOT_DEVICE_VALIDATED_BY_INSPECTION',
                    native_providers=self.request(state,dict(op='native.providers')),
                    stages=self.request(state,dict(op='construction.inspect')),
                    preview_profile_sha256=state.get('profile_sha256','UNBOUND'),
                    binding_status='DECLARED_CONTROLS_NOT_PROOF_OF_TYPED_GPU_EFFECT')
            if name=='vfx.edit':
                command=args.get('operation');revision=args.get('expected_revision')
                need(type(revision)is int and revision>=1,'VFX_EXPECTED_REVISION_REQUIRED')
                need(isinstance(command,dict)and command.get('op')in EDIT and 'expected_revision'not in command,'VFX_EDIT_OPERATION_NOT_ALLOWED')
                row=self.request(state,dict(command,expected_revision=revision))
                return dict(status=row['status'],command=row,atomicity='SINGLE_CANONICAL_COMMAND',gpu_result='NOT_PREVIEWED')
            if name=='vfx.save':
                revision=args.get('expected_revision');need(type(revision)is int and revision>=1,'VFX_EXPECTED_REVISION_REQUIRED')
                need(isinstance(args.get('document'),str),'VFX_DOCUMENT_PATH_REQUIRED')
                if args.get('bundle'):
                    need(all(isinstance(args.get(k),str)and args[k]for k in ('rights','pack')),'VFX_BUNDLE_RIGHTS_AND_PACK_REQUIRED')
                    output=state['project']/args['bundle']
                    need(not Path(args['bundle']).is_absolute()and output.resolve().is_relative_to(state['project'].resolve()),'VFX_BUNDLE_OUTPUT_ESCAPE')
                row=self.request(state,dict(op='save',path=args['document'],expected_revision=revision))
                if row['status']=='PASS'and args.get('bundle'):
                    from vfx_public_bundle import export_bundle,PublicBundleError
                    try:
                        packed=export_bundle(state['project'],output,rights=args['rights'],document=args['document'],pack=args['pack'],authoring_config=state['native_config'])
                        return dict(status='PASS',command=row,bundle=packed,document_saved=True)
                    except PublicBundleError as error:
                        return dict(error.receipt,document_saved=True,bundle_saved=False)
                    except (ValueError,OSError)as error:
                        return dict(status='REJECTED',document_saved=True,bundle_saved=False,OWNER='VFX_MCP_BUNDLE',
                            REASON_CODE=str(error)[:300],INPUT_STATE='AFTER_CANONICAL_SAVE',EXPECTED='COMPLETE_BUNDLE',
                            ACTUAL='DOCUMENT_SAVED_BUNDLE_NOT_SAVED',ACTION_TAKEN='KEEP_SAVED_DOCUMENT_NO_BUNDLE_PASS')
                return dict(status=row['status'],command=row,portability='DOCUMENT_SAVED_DEPENDENCY_BUNDLE_NOT_PROVEN')
            if name=='vfx.resources':
                operation=args.get('operation')
                if operation is None:return self.request(state,dict(op='dependencies'))
                revision=args.get('expected_revision');need(type(revision)is int and revision>=1,'VFX_EXPECTED_REVISION_REQUIRED')
                need(isinstance(operation,dict)and operation.get('op')in {'resource.texture','resource.mesh','resource.material','resources.save','pack.inventory','pack.open'},'VFX_RESOURCE_OPERATION_NOT_ALLOWED')
                return self.request(state,dict(operation,expected_revision=revision))
            if name in ('vfx.preview','vfx.capture'):
                if name=='vfx.capture':
                    steps=args.get('steps');sheet=args.get('sheet',True)
                    need(isinstance(steps,list)and 1<=len(steps)<=8 and
                        all(type(x)is int and 0<=x<=114 for x in steps)and
                        steps==sorted(set(steps)),'VFX_CAPTURE_SORTED_UNIQUE_STEPS_0_TO_114_MAX8')
                    need(type(sheet)is bool,'VFX_CAPTURE_SHEET_BOOLEAN')
                # Never pass a legacy CPU-particle effect off as native GPU stages.
                row=self.request(state,dict(op='export'));need(row['status']=='PASS','VFX_PREVIEW_EXPORT_REJECTED')
                document=row['document'];revision=row['document_revision']
                need(type(args.get('expected_revision'))is int and args['expected_revision']==revision,'DOCUMENT_REVISION_CONFLICT')
                fields=dict(line.split('\t',1)for line in document.splitlines()[1:]if '\t'in line)
                need(any(k.endswith('.stageProgramme')and v for k,v in fields.items()),'VFX_PREVIEW_GPU_STAGE_DOCUMENT_REQUIRED')
                access=os.environ.get('SOLUM_VFX_PREVIEW_ACCESS');need(access is not None,'VFX_PREVIEW_NATIVE_HOST_NOT_BOUND')
                if state['preview']is None:
                    from vfx_graph_warm_preview import WarmNativePreview
                    state['preview']=WarmNativePreview(access)
                if name=='vfx.capture':return self.capture(state,document,revision,steps,sheet)
                return self.preview(state,document,revision,args.get('action'))
            raise ValueError('VFX_TOOL_UNKNOWN')

    def preview(self,state,document,revision,action=None,*,persist=True):
        """One existing host tick/readback. No new clock or evaluator."""
        preview=state['preview'];preview.synchronize(document,revision)
        if action:
            need(action in ('step','restart'),'VFX_PREVIEW_ACTION_INVALID');preview.control(document,revision,action)
        evidence=preview.describe(document)
        need(preview._frame.get('native_gpu_stage_executed')is True,'VFX_PREVIEW_NATIVE_GPU_EXECUTION_UNPROVEN')
        need(preview._frame.get('backend_actual')=='VULKAN','VFX_PREVIEW_VULKAN_BACKEND_UNPROVEN')
        need(all(isinstance(preview._frame.get(k),str)and re.fullmatch('[0-9a-f]{64}',preview._frame[k])
            for k in ('compiled_artifact_sha256','native_library_sha256')),'VFX_PREVIEW_BUILD_IDENTITY_UNPROVEN')
        if state.get('profile_sha256'):
            from vfx_public_bundle import read
            need(hashlib.sha256(read(state['project'].resolve(),state['profile_path'],8192)).hexdigest()==state['profile_sha256'],'VFX_PROFILE_CHANGED_REOPEN_REQUIRED')
            need(preview._frame.get('preview_profile_sha256')==state['profile_sha256'],'VFX_PREVIEW_PROFILE_MISMATCH_RESTART_HOST')
        raw=preview.image(document,'FRONT');digest=hashlib.sha256(raw).hexdigest()
        if not persist:return dict(evidence=evidence,image_sha256=digest)
        folder=state['project']/'.previews'
        need(not folder.is_symlink(),'VFX_PREVIEW_OUTPUT_SYMLINK');folder.mkdir(exist_ok=True);file=folder/(digest+'.png')
        if file.exists():need(not file.is_symlink()and file.read_bytes()==raw,'VFX_PREVIEW_OUTPUT_CONFLICT')
        else:
            with file.open('xb')as stream:stream.write(raw)
        return dict(status='NATIVE_GPU_FRAME',image=str(file),image_sha256=digest,evidence=evidence)

    def capture(self,state,document,revision,steps,sheet):
        """Bounded replay of the existing native owner,not arbitrary seeking.

        The first GPU-proven post-restart frame establishes the baseline age.
        Index0 means that baseline,NOT an invented age0. Partial evidence is
        retained on failure and never returned as complete capture.
        """
        folder=state['project']/'.captures'
        need(not folder.is_symlink(),'VFX_CAPTURE_OUTPUT_SYMLINK');folder.mkdir(exist_ok=True)
        out=folder/secrets.token_hex(12);out.mkdir()
        receipt=dict(status='INCOMPLETE',document_revision=revision,
            document_sha256=hashlib.sha256(document.encode()).hexdigest(),
            requested_steps=steps,frames=[],scope='EXISTING_NATIVE_REPLAY_NOT_SEEK_OR_PERFORMANCE',
            art_verdict='NOT_REVIEWED',performance='NOT_MEASURED')
        started=time.monotonic()
        def save():
            (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        save()
        try:
            readiness=0
            for attempt in range(13):
                need(time.monotonic()-started<=120,'VFX_CAPTURE_TIME_BUDGET')
                try:
                    self.preview(state,document,revision,'restart'if attempt==0 else'step',persist=False)
                    break
                except ValueError as error:
                    if str(error)!='VFX_PREVIEW_NATIVE_GPU_EXECUTION_UNPROVEN'or attempt==12:raise
                    readiness+=1
                    receipt['initial_readiness_frames_unavailable']=readiness;save()
            receipt['readiness_advances_before_baseline']=readiness
            for step in range(steps[-1]+1):
                need(time.monotonic()-started<=120,'VFX_CAPTURE_TIME_BUDGET')
                row=self.preview(state,document,revision,None if step==0 else 'step',persist=step in steps)
                if step==0:
                    receipt['baseline_age_seconds']=row['evidence']['age_seconds']
                    receipt['baseline_definition']='FIRST_GPU_PROVEN_POST_RESTART_FRAME_NOT_TIME_ZERO'
                if step in steps:
                    receipt['frames'].append(dict(step_after_restart=step,**row));save()
            if sheet:
                from PIL import Image,ImageDraw
                tiles=[];canvas=None
                try:
                    for row in receipt['frames']:
                        with Image.open(row['image'])as im:
                            need(im.width*im.height<=1024*1024,'VFX_CAPTURE_IMAGE_BUDGET')
                            im.load();tile=im.convert('RGB');tile.thumbnail((384,384));tiles.append(tile)
                    width=max(t.width for t in tiles);height=max(t.height for t in tiles)+24
                    columns=min(4,len(tiles));rows=(len(tiles)+columns-1)//columns
                    canvas=Image.new('RGB',(columns*width,rows*height),(14,17,22));draw=ImageDraw.Draw(canvas)
                    for i,tile in enumerate(tiles):
                        x=(i%columns)*width;y=(i//columns)*height;canvas.paste(tile,(x,y))
                        row=receipt['frames'][i];draw.text((x+5,y+height-20),
                            'step %d | %.3fs'%(row['step_after_restart'],row['evidence']['age_seconds']),fill='white')
                    target=out/'contact.png';canvas.save(target)
                    receipt['sheet']=dict(image=str(target),image_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                        kind='CONTACT_SHEET_OF_REAL_NATIVE_FRAMES_RESIZED_FOR_REVIEW_NOT_NATIVE_FRAME')
                finally:
                    for tile in tiles:tile.close()
                    if canvas is not None:canvas.close()
            receipt['status']='NATIVE_GPU_CAPTURE_COMPLETE';save()
            return dict(receipt,receipt=str(out/'receipt.json'))
        except (ValueError,OSError,KeyError,TypeError)as error:
            receipt.update(status='INCOMPLETE',OWNER='VFX_MCP_CAPTURE',REASON_CODE=str(error)[:300],
                INPUT_STATE=dict(steps=steps,completed=len(receipt['frames'])),EXPECTED='ALL_REQUESTED_VERIFIED_NATIVE_FRAMES',
                ACTUAL='PARTIAL_CAPTURE_NOT_ACCEPTED',ACTION_TAKEN='KEEP_PARTIAL_RECEIPT_NO_FAKE_SHEET_OR_COMPLETION')
            save();raise

_adapter=VfxTools();atexit.register(_adapter.close)
def call(name,args):
    dry=args.get('dry_run',True)
    if dry:return dict(ok=True,tool=name,dry_run=True,executed=False,
        result=dict(status='DRY_RUN_NO_OWNER_OR_GPU_STARTED',validation_scope='ENVELOPE_ONLY_NOT_CANONICAL_OPERATION'),errors=[])
    try:
        result=_adapter.invoke(name,args);rejected=isinstance(result,dict)and(result.get('status')=='REJECTED'or result.get('inspection',{}).get('status')=='REJECTED')
        return dict(ok=not rejected,tool=name,dry_run=False,result=result,errors=['CANONICAL_OPERATION_REJECTED']if rejected else[])
    except (ValueError,OSError,KeyError,TypeError)as error:
        reason=str(error).split('\n',1)[0][:300]
        return dict(ok=False,tool=name,dry_run=False,result=dict(status='BLOCKED',OWNER='VFX_MCP_ADAPTER',REASON_CODE=reason,
            INPUT_STATE=name,EXPECTED='MATCHING_CANONICAL_REVISION_AND_NATIVE_EVIDENCE',ACTUAL='NOT_PROVEN',
            ACTION_TAKEN='NO_AUTOMATIC_RETRY_OR_FAKE_PREVIEW_RECONCILE_FILE_IF_TRANSPORT_INTERRUPTED'),errors=[reason])
