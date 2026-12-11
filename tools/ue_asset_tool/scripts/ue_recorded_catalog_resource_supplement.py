"""One resource/renderer-header batch; retain all recorded particle states.

Reuse the proven UE resource worker/cache/plugin. Metadata extraction never
claims old capture context or simulates particles. Each independent item has
durable output even when a sibling export fails. Submission is explicit.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import urllib.request
import urllib.error
import ue_runtime_owner_resources as resources
import submit_ue_stage2_material_field as prior

SLUG='illuman8/solum-recorded-catalog-resource-supplement'
HEADER='''
    UFUNCTION(BlueprintCallable, Category="Solum|NiagaraTruth")
    static FString ExportRecordedRendererHeader(UObject* Object);
'''
CPP=r'''
FString USolumNiagaraTruthLibrary::ExportRecordedRendererHeader(UObject* Object)
{
    auto Out=MakeShared<FJsonObject>();UNiagaraSystem* System=Cast<UNiagaraSystem>(Object);
    Out->SetStringField(TEXT("schema"),TEXT("SOLUM_UE51_REFLECTED_RENDERER_HEADER_V1"));
    if(!System){Out->SetStringField(TEXT("status"),TEXT("SOURCE_SYSTEM_REQUIRED"));return SerializeTruth(Out);}
    System->RequestCompile(false);System->WaitForCompilationComplete(false,false);
    Out->SetStringField(TEXT("system"),System->GetPathName());
    TArray<TSharedPtr<FJsonValue>> Emitters;
    for(const FNiagaraEmitterHandle& Handle:System->GetEmitterHandles())
    {
        if(!Handle.GetIsEnabled())continue;
        auto E=MakeShared<FJsonObject>();
        E->SetStringField(TEXT("emitter_handle"),Handle.GetId().ToString());
        E->SetStringField(TEXT("emitter_name"),Handle.GetName().ToString());
        E->SetStringField(TEXT("cache_emitter_name"),Handle.GetUniqueInstanceName());
        const FVersionedNiagaraEmitterData* Data=Handle.GetEmitterData();
        if(!Data){Out->SetStringField(TEXT("status"),TEXT("SELECTED_EMITTER_DATA_UNAVAILABLE"));return SerializeTruth(Out);}
        E->SetBoolField(TEXT("local_space"),Data->bLocalSpace);
        E->SetNumberField(TEXT("sim_target"),static_cast<int32>(Data->SimTarget));
        TArray<TSharedPtr<FJsonValue>> Renderers;
        for(UNiagaraRendererProperties* Renderer:Data->GetRenderers())
        {
            auto R=MakeShared<FJsonObject>();R->SetStringField(TEXT("owner"),GetPathNameSafe(Renderer));
            R->SetStringField(TEXT("class"),Renderer->GetClass()->GetPathName());
            R->SetObjectField(TEXT("properties"),SolumProperties(Renderer->GetClass(),Renderer,Renderer));
            Renderers.Add(MakeShared<FJsonValueObject>(R));
        }
        E->SetArrayField(TEXT("renderers"),Renderers);Emitters.Add(MakeShared<FJsonValueObject>(E));
    }
    Out->SetArrayField(TEXT("emitters"),Emitters);
    Out->SetStringField(TEXT("status"),TEXT("SOURCE_RENDERER_HEADER_EXPORTED_NOT_OLD_CAPTURE_CERTIFICATE"));
    Out->SetBoolField(TEXT("particles_simulated"),false);return SerializeTruth(Out);
}
'''

EDITOR=r'''
import hashlib,json,os,shutil
from pathlib import Path
import unreal
out=Path(os.environ['SOLUM_STAGE2_OUTPUT']);out.mkdir(parents=True,exist_ok=True)
manifest=json.loads(Path(os.environ['SOLUM_UE_INPUT_MANIFEST']).read_text())
prior=json.loads(Path(os.environ['SOLUM_UE_PRIOR_INDEX']).read_text())
version=unreal.SystemLibrary.get_engine_version()
if version!=prior['engine_version'] or manifest['archive_sha256']!=prior['input_archive_sha256']:
 raise RuntimeError('CATALOG_SUPPLEMENT_SOURCE_IDENTITY_MISMATCH')
lib=unreal.SolumNiagaraTruthLibrary;errors=[];headers=[];meshes=[];functions=[]
def save(name,data):
 target=out/name;target.parent.mkdir(parents=True,exist_ok=True)
 temporary=target.with_suffix(target.suffix+'.tmp');temporary.write_text(json.dumps(data,separators=(',',':')));temporary.replace(target)
def index():
 save('catalog_resource_index.json',dict(schema='SOLUM_UE51_CATALOG_RESOURCE_SUPPLEMENT_V1',engine_version=version,
  input_archive_sha256=manifest['archive_sha256'],headers=headers,meshes=meshes,functions=functions,errors=errors,
  particles_recaptured=False,old_capture_context_certified=False,original_assets_resaved=False))
index()
for row in __HEADER_ROOTS__:
 try:
  data=json.loads(lib.export_recorded_renderer_header(unreal.load_object(None,row['asset'])))
  data['engine_version']=version;data['original_input']=next(x for x in manifest['roots'] if x['asset_path']==row['asset'])
  name='headers/'+row['folder']+'.json';save(name,data)
  if data['status']!='SOURCE_RENDERER_HEADER_EXPORTED_NOT_OLD_CAPTURE_CERTIFICATE':raise RuntimeError(data['status'])
  headers.append(dict(asset=row['asset'],file=name,sha256=hashlib.sha256((out/name).read_bytes()).hexdigest()))
 except Exception as e:errors.append(dict(owner=row['asset'],reason='HEADER_EXPORT_REJECTED',actual=str(e)[:512]))
 index()
for identity in __MESHES__:
 try:
  obj=unreal.load_object(None,identity);data=json.loads(lib.export_built_render_mesh(obj))
  if data['status']!='BUILT_RENDER_DATA_EXPORTED_NOT_SOLUM_EXECUTED':raise RuntimeError(data['status'])
  slots=[]
  for slot in obj.get_editor_property('static_materials'):
   material=slot.get_editor_property('material_interface')
   slots.append(material.get_path_name() if material else None)
  data['source_static_material_slots']=slots
  name='meshes/'+hashlib.sha256(identity.encode()).hexdigest()[:32]+'.json';save(name,data)
  meshes.append(dict(object=identity,file=name,sha256=hashlib.sha256((out/name).read_bytes()).hexdigest()))
 except Exception as e:errors.append(dict(owner=identity,reason='BUILT_MESH_EXPORT_REJECTED',actual=str(e)[:512]))
 index()
pending=list(__FUNCTIONS__);seen=set()
while pending:
 package=pending.pop(0)
 if package in seen:continue
 if len(seen)>=32:errors.append(dict(owner=package,reason='FUNCTION_CLOSURE_BUDGET'));break
 seen.add(package)
 try:
  data=json.loads(lib.export_package(package))
  name='functions/'+package.rsplit('/',1)[-1]+'.editor.json';save(name,data)
  if data.get('status')!='EXPORTED':raise RuntimeError(data.get('status','NO_STATUS'))
  relative=package.removeprefix('/Engine/')
  source=Path(os.environ['SOLUM_UE_ENGINE_ROOT'])/'Engine/Content'/(relative+'.uasset')
  files=[]
  for extension in ('.uasset','.uexp','.ubulk'):
   file=source.with_suffix(extension)
   if file.exists():
    target=out/'EngineContent'/(relative+extension);target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(file,target);files.append(dict(path=str(target.relative_to(out)),bytes=target.stat().st_size,sha256=hashlib.sha256(target.read_bytes()).hexdigest()))
  if not files:raise RuntimeError('ENGINE_FUNCTION_BINARY_UNAVAILABLE')
  functions.append(dict(package=package,files=files,metadata=name))
  # Only function references, not unrelated Engine assets or opaque code guesses.
  for obj in data.get('objects',[]):
   if not obj.get('class','').endswith('MaterialExpressionMaterialFunctionCall'):continue
   for prop in obj.get('properties',[]):
    if prop.get('name')!='MaterialFunction':continue
    text=prop.get('value_ue_text','')
    import re
    for ref in re.findall(r'(/Engine/Functions/[A-Za-z0-9_/-]+)\.[A-Za-z0-9_-]+',text):
     if ref not in seen and ref not in pending:pending.append(ref)
 except Exception as e:errors.append(dict(owner=package,reason='FUNCTION_EXPORT_REJECTED',actual=str(e)[:512]))
 index()
save('stage2_index.json',dict(schema='SOLUM_UE51_STAGE2_SUPPLEMENT_V1',engine_version=version,
 input_archive_sha256=manifest['archive_sha256'],counts=dict(roots=__ROOT_COUNT__,headers_exported=len(headers),
 meshes_exported=len(meshes),functions_exported=len(functions)),errors=errors,
 status='PARTIAL_ITEM_ERRORS' if errors else 'EXPORTED_NOT_SOLUM_PARITY',
 original_assets_resaved=False,scope='Requested header roots/resources only, partial item failures retained'))
print('CATALOG_RESOURCE_SUPPLEMENT_COMPLETE '+json.dumps(dict(headers=len(headers),meshes=len(meshes),functions=len(functions),errors=len(errors))),flush=True)
'''


def bundle(request_path,resource_path):
    request=json.loads(Path(request_path).read_text());inventory=json.loads(Path(resource_path).read_text())
    roots=request['native_header_roots']
    meshes=sorted({m for row in inventory['rows'] if any(x in row['remaining_join_actions'] for x in
        ('ORIGINAL_GEOMETRY_PAYLOAD_NOT_PREPARED','MATERIAL_SLOT_SELECTION_UNASSESSED')) for m in row['source_meshes']})
    functions=json.loads(Path(request['engine_functions_receipt']).read_text())
    locations=functions['current_source_gitdeps_locations']
    if locations['source_revision']!='bd14f12b6ec2153ef168a4ae958be8f68d3cd68b':
        raise ValueError('CATALOG_FUNCTION_SOURCE_REVISION_MISMATCH')
    function_paths=[]
    for row in locations['rows']:
        file=row['path']
        if not file.startswith('Engine/Content/Functions/') or not file.endswith('.uasset'):
            raise ValueError('CATALOG_FUNCTION_SOURCE_PACKAGE_PATH_INVALID')
        function_paths.append('/Engine/'+file.removeprefix('Engine/Content/').removesuffix('.uasset'))
    if len(roots)>50 or len(meshes)>64 or not function_paths or len(function_paths)>16:
        raise ValueError('CATALOG_SUPPLEMENT_SCOPE_BUDGET_OR_FUNCTION_REQUEST_MISSING')
    source,_=resources.bundle(False);tree=ast.parse(source);values={}
    for node in tree.body:
        if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name):
            if node.targets[0].id in ('SOLUM_PLUGIN_FILES','EDITOR_SCRIPT'):values[node.targets[0].id]=ast.literal_eval(node.value)
    plugin=dict(values['SOLUM_PLUGIN_FILES']);h='Source/SolumNiagaraTruth/Public/SolumNiagaraTruthLibrary.h';cpp='Source/SolumNiagaraTruth/Private/SolumNiagaraTruthLibrary.cpp'
    anchor='    static FString ExportPackage(const FString& PackageName);'
    if plugin[h].count(anchor)!=1:raise ValueError('CATALOG_NATIVE_HEADER_ANCHOR_MISMATCH')
    plugin[h]=plugin[h].replace(anchor,anchor+HEADER,1);plugin[cpp]+='\n#include "NiagaraRendererProperties.h"\n'+CPP
    editor=EDITOR.replace('__HEADER_ROOTS__',repr([dict(asset=r['asset'],folder=r['folder']) for r in roots])).replace('__MESHES__',repr(meshes)).replace('__FUNCTIONS__',repr(function_paths)).replace('__ROOT_COUNT__',str(len(roots)))
    # AST offsets replace literal definitions; do not search/print enormous
    # embedded code lines or silently replace a second unrelated source fragment.
    plugin_literal='SOLUM_PLUGIN_FILES = '+repr(values['SOLUM_PLUGIN_FILES']);editor_literal='EDITOR_SCRIPT = '+repr(values['EDITOR_SCRIPT'])
    guard="if index['counts']['roots'] != 4:"
    if source.count(plugin_literal)!=1 or source.count(editor_literal)!=1 or source.count(guard)!=1:
        raise ValueError('CATALOG_WORKER_LITERAL_ANCHOR_MISMATCH')
    source=source.replace(plugin_literal,'SOLUM_PLUGIN_FILES = '+repr(plugin),1)
    source=source.replace(editor_literal,'EDITOR_SCRIPT = '+repr(editor),1)
    source=source.replace(guard,"if index['counts']['roots'] != "+str(len(roots))+':',1)
    compile(editor,'catalog-supplement-editor','exec');compile(source,'catalog-supplement-worker','exec')
    return source,dict(schema='solum.recorded-catalog-resource-submission/v1',slug=SLUG,
        headers=len(roots),mesh_ids=meshes,function_paths=function_paths,particles_recaptured=False,
        request_sha256=hashlib.sha256(Path(request_path).read_bytes()).hexdigest(),
        source_sha256=hashlib.sha256(source.encode()).hexdigest(),
        phase='PREPARED_NOT_SUBMITTED',old_capture_context_certified=False)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--request',required=True);p.add_argument('--resources',required=True);p.add_argument('--submit',action='store_true');a=p.parse_args()
    source,receipt=bundle(a.request,a.resources)
    path=prior.RUNTIME/'catalog_resource_submission.json';code=prior.RUNTIME/'ue_catalog_resource_job.py'
    if path.exists():
        previous=json.loads(path.read_text())
        if previous.get('remote'):
            raise SystemExit('EXISTING_CATALOG_SUBMISSION_REQUIRES_STATUS_AND_NEW_EVIDENCE_NO_DUPLICATE')
        if previous.get('remote_error'):receipt['previous_submission_error']=previous['remote_error']
    code.write_text(source);path.write_text(json.dumps(receipt,indent=2)+'\n')
    if a.submit:
        body=dict(slug=SLUG,newTitle='SOLUM VFX catalogue resource supplement',text=source,
            language='python',kernelType='script',isPrivate=True,enableInternet=False,enableGpu=False,
            datasetDataSources=['illuman8/solum-ue511-editor-chunks-private','illuman8/solum-vfx50-native-inputs-20260927','illuman8/solum-vfx50-map-supplement-20260927'],
            kernelDataSources=['illuman8/solum-vfx50-native-export-repair/1'])
        request=urllib.request.Request('https://www.kaggle.com/api/v1/kernels/push',data=json.dumps(body).encode(),method='POST',
            headers={'Authorization':'Bearer '+prior.TOKEN.read_text().strip(),'Content-Type':'application/json'})
        try:
            with urllib.request.urlopen(request,timeout=60) as response:remote=json.load(response)
        except urllib.error.HTTPError as error:
            raw=error.read(4096)
            try:
                diagnostic=json.loads(raw)
                detail={k:diagnostic[k] for k in ('code','message','error','errorMessage','errors') if k in diagnostic}
            except (ValueError,TypeError):detail={'response_kind':'NON_JSON_HTTP_ERROR'}
            receipt['phase']='SUBMISSION_REJECTED';receipt['remote_error']=dict(
                OWNER='CatalogSupplement',REASON_CODE='KAGGLE_SUBMISSION_HTTP_'+str(error.code),
                INPUT_STATE=dict(headers=receipt['headers'],meshes=len(receipt['mesh_ids']),functions=len(receipt['function_paths'])),
                EXPECTED='Private resource batch admitted',ACTUAL=detail,ACTION_TAKEN='SAVE_EXACT_FAILURE_NO_BLIND_RETRY')
            path.write_text(json.dumps(receipt,indent=2)+'\n')
            print(json.dumps(receipt['remote_error']));raise SystemExit(2)
        receipt['remote']={k:remote.get(k) for k in ('versionNumber','error','errorMessage','message','ref') if k in remote}
        receipt['phase']='SUBMITTED' if remote.get('versionNumber') and not remote.get('error') else 'SUBMISSION_REJECTED'
        path.write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt))
