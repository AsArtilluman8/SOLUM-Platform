"""Exact remaining owner resource supplement through the existing UE worker.
No Niagara re-recording or material manual compilation. Immutable source files,
actual built LOD0 and effective renderer global setting are separate evidence.
"""
import hashlib
import json
from pathlib import Path

FUNCTIONS=[
 '/Engine/Functions/Engine_MaterialFunctions02/UVs/WorldPositionBehindTranslucency',
 '/Engine/Functions/Engine_MaterialFunctions02/UVs/BoundingBoxBased_0-1_UVW',
 '/Engine/Functions/Engine_MaterialFunctions02/Utility/DitherTemporalAA']
MESH='/Game/Barbar/Meshes/Chains/SM__chain_snake_single.SM__chain_snake_single'
HEADER='''
    UFUNCTION(BlueprintCallable, Category="Solum|NiagaraTruth")
    static FString ExportBuiltRenderMesh(UObject* Object);
    UFUNCTION(BlueprintCallable, Category="Solum|NiagaraTruth")
    static FString ExportSpriteGlobalSettings();
'''
CPP=r'''
#include "Engine/StaticMesh.h"
#include "StaticMeshResources.h"
#include "NiagaraSettings.h"

FString USolumNiagaraTruthLibrary::ExportSpriteGlobalSettings()
{
    auto R=MakeShared<FJsonObject>();
    const UNiagaraSettings* S=GetDefault<UNiagaraSettings>();
    R->SetStringField(TEXT("schema"),TEXT("SOLUM_UE51_SPRITE_GLOBAL_SETTINGS_V1"));
    R->SetStringField(TEXT("pixel_coverage_mode"),StaticEnum<ENiagaraDefaultRendererPixelCoverageMode>()->GetNameStringByValue(int64(S->DefaultPixelCoverageMode)));
    return SerializeTruth(R);
}
FString USolumNiagaraTruthLibrary::ExportBuiltRenderMesh(UObject* Object)
{
    auto R=MakeShared<FJsonObject>();
    R->SetStringField(TEXT("schema"),TEXT("SOLUM_UE51_BUILT_LOD0_V1"));
    UStaticMesh* M=Cast<UStaticMesh>(Object);
    if(!M){R->SetStringField(TEXT("status"),TEXT("OBJECT_NOT_STATIC_MESH"));return SerializeTruth(R);}
    // Public accessor performs the source async RenderData wait internally.
    // Calling WaitUntilAsyncPropertyReleased directly is private in UE5.1.
    FStaticMeshRenderData* D=M->GetRenderData();
    if(!D || D->LODResources.Num()<1){R->SetStringField(TEXT("status"),TEXT("BUILT_LOD0_MISSING"));return SerializeTruth(R);}
    FStaticMeshLODResources& L=D->LODResources[0];
    auto& P=L.VertexBuffers.PositionVertexBuffer;
    auto& V=L.VertexBuffers.StaticMeshVertexBuffer;
    auto& C=L.VertexBuffers.ColorVertexBuffer;
    const uint32 N=P.GetNumVertices();
    if(N<3 || N>65535 || V.GetNumVertices()!=N || V.GetNumTexCoords()<1 || !P.GetVertexData()
        || !V.GetTangentData() || !V.GetTexCoordData() || (C.GetNumVertices()==N && !C.GetVertexData())
        || L.IndexBuffer.GetIndexDataSize()<L.IndexBuffer.GetNumIndices()*(L.IndexBuffer.Is32Bit()?4:2))
    {R->SetStringField(TEXT("status"),TEXT("BUILT_LOD0_BOUNDED_CPU_STREAM_REQUIRED"));return SerializeTruth(R);}
    const FIndexArrayView Indices=L.IndexBuffer.GetArrayView();
    if(Indices.Num()<3 || Indices.Num()>393216 || Indices.Num()%3)
    {R->SetStringField(TEXT("status"),TEXT("BUILT_LOD0_INDEX_BUDGET"));return SerializeTruth(R);}
    TArray<TSharedPtr<FJsonValue>> Vertices,IndexRows,Sections;
    for(uint32 I=0;I<N;I++)
    {
        const FVector3f Pos=P.VertexPosition(I),Normal(V.VertexTangentZ(I)),Tangent(V.VertexTangentX(I)),Bitangent=V.VertexTangentY(I);
        const FVector2f UV=V.GetVertexUV(I,0);
        const FColor Color=C.GetNumVertices()==N?C.VertexColor(I):FColor::White;
        const float Sign=FVector3f::DotProduct(FVector3f::CrossProduct(Tangent,Bitangent),Normal)<0?-1.0f:1.0f;
        const double Values[]={Pos.X,Pos.Y,Pos.Z,Normal.X,Normal.Y,Normal.Z,UV.X,UV.Y,Tangent.X,Tangent.Y,Tangent.Z,Sign,
            double(Color.R)/255,double(Color.G)/255,double(Color.B)/255,double(Color.A)/255};
        TArray<TSharedPtr<FJsonValue>> Row;for(double Value:Values)Row.Add(MakeShared<FJsonValueNumber>(Value));
        Vertices.Add(MakeShared<FJsonValueArray>(Row));
    }
    for(int32 I=0;I<Indices.Num();I++)
    {
        if(Indices[I]>=N){R->SetStringField(TEXT("status"),TEXT("BUILT_LOD0_INDEX_RANGE"));return SerializeTruth(R);}
        IndexRows.Add(MakeShared<FJsonValueNumber>(Indices[I]));
    }
    for(const FStaticMeshSection& S:L.Sections)
    {
        auto Row=MakeShared<FJsonObject>();Row->SetNumberField(TEXT("material_index"),S.MaterialIndex);
        Row->SetNumberField(TEXT("first_index"),S.FirstIndex);Row->SetNumberField(TEXT("triangles"),S.NumTriangles);
        Sections.Add(MakeShared<FJsonValueObject>(Row));
    }
    R->SetStringField(TEXT("status"),TEXT("BUILT_RENDER_DATA_EXPORTED_NOT_SOLUM_EXECUTED"));
    R->SetStringField(TEXT("object"),M->GetPathName());R->SetNumberField(TEXT("lod"),0);
    R->SetArrayField(TEXT("vertices_ue_cm_normal_uv_tangent_sign_color"),Vertices);
    R->SetArrayField(TEXT("indices"),IndexRows);R->SetArrayField(TEXT("sections"),Sections);
    R->SetBoolField(TEXT("original_saved"),false);return SerializeTruth(R);
}
'''
EDITOR=r'''
import hashlib,json,os,shutil,re
from pathlib import Path
import unreal
out=Path(os.environ['SOLUM_STAGE2_OUTPUT']);out.mkdir(parents=True,exist_ok=True)
manifest=json.loads(Path(os.environ['SOLUM_UE_INPUT_MANIFEST']).read_text())
prior=json.loads(Path(os.environ['SOLUM_UE_PRIOR_INDEX']).read_text())
if manifest['archive_sha256']!=prior['input_archive_sha256']:raise RuntimeError('RESOURCE_INPUT_IDENTITY_MISMATCH')
if unreal.SystemLibrary.get_engine_version()!=prior['engine_version']:raise RuntimeError('RESOURCE_UE_VERSION_MISMATCH')
lib=unreal.SolumNiagaraTruthLibrary;errors=[];functions=[]
pending=list(__FUNCTIONS__);seen=set()
while pending:
    package=pending.pop(0)
    if package in seen:continue
    if len(seen)>=32 or not re.fullmatch(r'/Engine/Functions/[A-Za-z0-9_/-]+',package):
        raise RuntimeError('ENGINE_FUNCTION_CLOSURE_BOUNDED_PATH_REQUIRED')
    seen.add(package)
    result=json.loads(lib.export_package(package));name=package.rsplit('/',1)[-1]
    (out/(name+'.editor.json')).write_text(json.dumps(result,separators=(',',':')))
    if result.get('status')!='EXPORTED':errors.append(dict(owner=package,reason='FUNCTION_EXPORT_FAILED',actual=result.get('status')))
    relative=package[len('/Engine/'):];source=Path(os.environ['SOLUM_UE_ENGINE_ROOT'])/'Engine/Content'/(relative+'.uasset')
    if not source.is_file():errors.append(dict(owner=package,reason='FUNCTION_SOURCE_FILE_MISSING'));continue
    row=dict(package=package,source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),files=[])
    for extension in ('.uasset','.uexp','.ubulk'):
        path=source.with_suffix(extension)
        if path.exists():
            destination=out/'EngineContent'/(relative+extension);destination.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(path,destination)
            row['files'].append(dict(path=str(destination.relative_to(out)),bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    if hashlib.sha256(source.read_bytes()).hexdigest()!=row['source_sha256']:raise RuntimeError('ENGINE_FUNCTION_MUTATED')
    functions.append(row)
    # Exact native MaterialFunctionCall property, not every serialized soft
    # reference/editor object. Preserve all bodies; active selection belongs
    # to the existing material planner, not this read-only resource transport.
    for obj in result.get('objects',[]):
        if not obj.get('class','').endswith('MaterialExpressionMaterialFunctionCall'):continue
        for prop in obj.get('properties',[]):
            if prop.get('name')!='MaterialFunction':continue
            references=re.findall(r'(/Engine/Functions/[A-Za-z0-9_/-]+)\.[A-Za-z0-9_-]+',prop.get('value_ue_text',''))
            for reference in references:
                if reference not in seen and reference not in pending:pending.append(reference)
mesh=json.loads(lib.export_built_render_mesh(unreal.load_object(None,__MESH__)))
(out/'built_mesh.json').write_text(json.dumps(mesh,separators=(',',':')))
if mesh.get('status')!='BUILT_RENDER_DATA_EXPORTED_NOT_SOLUM_EXECUTED':errors.append(dict(owner=__MESH__,reason='BUILT_MESH_NOT_EXPORTED',actual=mesh.get('status')))
settings=json.loads(lib.export_sprite_global_settings());(out/'sprite_global_settings.json').write_text(json.dumps(settings))
index=dict(schema='SOLUM_UE51_OWNER_RESOURCE_SUPPLEMENT_V1',engine_version=unreal.SystemLibrary.get_engine_version(),
    input_archive_sha256=manifest['archive_sha256'],counts=dict(roots=4,function_dependency_bodies=len(functions)),functions=functions,mesh_status=mesh.get('status'),
    sprite_settings=settings,errors=errors,original_assets_resaved=False,source_shader_parity='NOT_TESTED')
(out/'stage2_index.json').write_text(json.dumps(index,indent=2))
print('OWNER_RESOURCE_SUPPLEMENT_COMPLETE '+json.dumps(dict(errors=len(errors),mesh=index['mesh_status'])),flush=True)
'''


RESOURCE_INPUT_HEADER='''
    UFUNCTION(BlueprintCallable, Category="Solum|NiagaraTruth")
    static FString ExportSourceMeshBounds(UObject* Object);
'''
RESOURCE_INPUT_CPP=r'''
FString USolumNiagaraTruthLibrary::ExportSourceMeshBounds(UObject* Object)
{
    auto R=MakeShared<FJsonObject>();UStaticMesh* M=Cast<UStaticMesh>(Object);
    if(!M){R->SetStringField(TEXT("status"),TEXT("SOURCE_STATIC_MESH_REQUIRED"));return SerializeTruth(R);}
    const FBoxSphereBounds B=M->GetBounds();
    TArray<TSharedPtr<FJsonValue>> Min,Max;
    for(int32 I=0;I<3;I++) {
        Min.Add(MakeShared<FJsonValueNumber>(B.Origin[I]-B.BoxExtent[I]));
        Max.Add(MakeShared<FJsonValueNumber>(B.Origin[I]+B.BoxExtent[I]));
    }
    R->SetStringField(TEXT("object"),M->GetPathName());
    R->SetStringField(TEXT("status"),TEXT("ACTUAL_STATIC_MESH_GET_BOUNDS_NOT_SOLUM_EXECUTED"));
    R->SetArrayField(TEXT("min_ue_cm"),Min);R->SetArrayField(TEXT("max_ue_cm"),Max);
    return SerializeTruth(R);
}
'''
RESOURCE_INPUT_EDITOR=r'''
extra_resources=[]
for package in ['/Engine/EngineMaterials/Good64x64TilingNoiseHighFreq']:
    result=json.loads(lib.export_package(package));name=package.rsplit('/',1)[-1]
    (out/(name+'.editor.json')).write_text(json.dumps(result,separators=(',',':')))
    if result.get('status')!='EXPORTED':errors.append(dict(owner=package,reason='SOURCE_TEXTURE_EXPORT_FAILED'))
    source=Path(os.environ['SOLUM_UE_ENGINE_ROOT'])/'Engine/Content'/(package[len('/Engine/'):]+'.uasset')
    sha=hashlib.sha256(source.read_bytes()).hexdigest();row=dict(package=package,source_sha256=sha,files=[])
    for extension in ('.uasset','.uexp','.ubulk'):
        path=source.with_suffix(extension)
        if path.exists():
            destination=out/'EngineContent'/(package[len('/Engine/'):]+extension);destination.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(path,destination);row['files'].append(dict(path=str(destination.relative_to(out)),bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    if hashlib.sha256(source.read_bytes()).hexdigest()!=sha:raise RuntimeError('SOURCE_ENGINE_TEXTURE_MUTATED')
    extra_resources.append(row)
bounds=[]
for identity in __OWNER_MESH_IDENTITIES__:
    row=json.loads(lib.export_source_mesh_bounds(unreal.load_object(None,identity)))
    if row.get('status')!='ACTUAL_STATIC_MESH_GET_BOUNDS_NOT_SOLUM_EXECUTED':errors.append(dict(owner=identity,reason='SOURCE_MESH_BOUNDS_NOT_EXPORTED'))
    bounds.append(row)
(out/'owner_mesh_bounds.json').write_text(json.dumps(dict(schema='SOLUM_UE51_OWNER_MESH_BOUNDS_V1',rows=bounds)))
'''


def bundle(close_resource_inputs=False):
    import submit_ue_stage2_material_field as prior
    original=json.loads((prior.BASE/'exporter_sources.json').read_text());plugin=dict(original['plugin'])
    h='Source/SolumNiagaraTruth/Public/SolumNiagaraTruthLibrary.h'
    cpp='Source/SolumNiagaraTruth/Private/SolumNiagaraTruthLibrary.cpp'
    b='Source/SolumNiagaraTruth/SolumNiagaraTruth.Build.cs'
    anchor='    static FString ExportPackage(const FString& PackageName);'
    if plugin[h].count(anchor)!=1 or plugin[b].count('"Json", "Niagara"')!=1:raise ValueError('RESOURCE_PLUGIN_ANCHOR')
    plugin[h]=plugin[h].replace(anchor,anchor+HEADER);plugin[cpp]+=CPP
    resource_meshes=[];ledger_sha=None
    if close_resource_inputs:
        ledger_path=prior.RUNTIME/'ue_runtime_owner_adaptation_v1/owner_binding_ledger.json'
        ledger=json.loads(ledger_path.read_text());ledger_sha=hashlib.sha256(ledger_path.read_bytes()).hexdigest()
        resource_meshes=sorted({m for r in ledger['rows'] for m in r['source_meshes']})
        if not resource_meshes or len(resource_meshes)>16:raise ValueError('OWNER_SOURCE_MESH_INPUT_BUDGET')
        plugin[h]=plugin[h].replace(anchor,anchor+RESOURCE_INPUT_HEADER);plugin[cpp]+=RESOURCE_INPUT_CPP
    plugin[b]=plugin[b].replace('"Json", "Niagara"','"RenderCore", "RHI", "Json", "Niagara"')
    worker=Path(__file__).with_name('ue_stage2_editor_worker.py').read_text()
    worker='def stage2_main():'+worker.split('def stage2_main():',1)[1].split("\nif __name__ == '__main__':",1)[0]
    anchors={"if index['counts']['roots'] != 50:":"if index['counts']['roots'] != 4:",
        "env.update(SOLUM_STAGE2_OUTPUT=str(output),":"env.update(SOLUM_UE_ENGINE_ROOT=str(engine), SOLUM_STAGE2_OUTPUT=str(output),"}
    for before,after in anchors.items():
        if worker.count(before)!=1:raise ValueError('RESOURCE_WORKER_ANCHOR:'+before)
        worker=worker.replace(before,after)
    editor=EDITOR.replace('__FUNCTIONS__',repr(FUNCTIONS)).replace('__MESH__',repr(MESH))
    if close_resource_inputs:
        extra=RESOURCE_INPUT_EDITOR.replace('__OWNER_MESH_IDENTITIES__',repr(resource_meshes))
        editor=editor.replace("index=dict(schema=",extra+"\nindex=dict(schema=")
        editor=editor.replace("sprite_settings=settings,errors=errors,","sprite_settings=settings,extra_resources=extra_resources,owner_mesh_bounds_file='owner_mesh_bounds.json',errors=errors,")
    compile(editor,'owner-resource-editor','exec')
    prefix=(prior.RUNTIME/'ue_cached_graph_receiver.py').read_text().split('\ndef main():',1)[0]
    source='SOLUM_PLUGIN_FILES = '+repr(plugin)+'\n'+(prior.RUNTIME/'ue_editor_cache.py').read_text()+'\n'+prefix
    source+='\nEDITOR_SCRIPT = '+repr(editor)+'\n'+worker+'\nif __name__ == "__main__":\n    stage2_main()\n'
    compile(source,'owner-resource-cloud','exec')
    return source,dict(schema='solum.owner-source-resource-supplement-submission/v1',
        source_sha256=hashlib.sha256(source.encode()).hexdigest(),functions=FUNCTIONS,mesh=MESH,
        plugin_sha256={k:hashlib.sha256(v.encode()).hexdigest() for k,v in plugin.items()},
        owner_mesh_identities=resource_meshes,owner_resource_ledger_sha256=ledger_sha,
        source_capture='illuman8/solum-source-owner-synchronized-capture/1',
        scope='ONLY selected missing function binaries/graphs and bounded native function-call closure,built Snake LOD0,effective sprite global setting;no Niagara capture/manual material compile')


if __name__=='__main__':
    import argparse,urllib.request
    import submit_ue_stage2_material_field as prior
    parser=argparse.ArgumentParser();parser.add_argument('--submit',action='store_true')
    parser.add_argument('--retry-build-fix',action='store_true',help='One diagnosed UE5.1 private API build correction; requires failed result')
    parser.add_argument('--close-function-dependencies',action='store_true',help='One resource-only closure of five newly proven nested Engine calls; no particle recapture')
    parser.add_argument('--close-resource-inputs',action='store_true',help='Actual function closure exposed one Engine noise texture; export it and source mesh bounds in one batch')
    args=parser.parse_args()
    source,receipt=bundle(args.close_resource_inputs);slug='illuman8/solum-owner-render-resource-supplement'
    receipt['slug']=slug;path=prior.RUNTIME/'ue_owner_render_resource_submission.json'
    if path.exists() and json.loads(path.read_text()).get('remote'):
        old=json.loads(path.read_text())
        if args.close_function_dependencies or args.close_resource_inputs:
            previous=3 if args.close_resource_inputs else 2
            result_dir=prior.RUNTIME/('ue_owner_render_resource_v%d_result'%previous)
            index=json.loads((result_dir/'stage2_index.json').read_text())
            if index['errors'] or len(index['functions'])!=(8 if previous==3 else 3) or old['remote'].get('versionNumber')!=previous:
                raise SystemExit('EXACT_COMPLETED_RESOURCE_BODY_SOURCE_EVIDENCE_REQUIRED')
            status_url='https://www.kaggle.com/api/v1/kernels/status?userName=illuman8&kernelSlug='+old['slug'].split('/')[-1]
            request=urllib.request.Request(status_url,headers={'Authorization':'Bearer '+prior.TOKEN.read_text().strip()})
            status=json.load(urllib.request.urlopen(request,timeout=30))
            if status.get('status')!='complete':raise SystemExit('DEPENDENCY_CLOSURE_REQUIRES_REMOTE_COMPLETE')
            archive=prior.RUNTIME/('ue_owner_render_resource_v%d_submission.json'%previous)
            if archive.exists():raise SystemExit('ONE_NEW_DEPENDENCY_CLOSURE_SUBMISSION_ONLY')
            archive.write_text(json.dumps(old,indent=2))
            (prior.RUNTIME/('ue_owner_render_resource_v%d_job.py'%previous)).write_bytes((prior.RUNTIME/'ue_owner_render_resource_job.py').read_bytes())
            slug=old['slug'];receipt['slug']=slug;receipt['retry_reason']='EXACT_V3_BODY_REQUIRES_ENGINE_NOISE_AND_NATIVE_MESH_BOUNDS' if args.close_resource_inputs else 'EXACT_V2_FUNCTION_BODIES_REVEAL_FIVE_ENGINE_FUNCTION_DEPENDENCIES'
        elif not args.retry_build_fix:raise SystemExit('EXISTING_SUBMISSION_PRESERVED_CHECK_STATUS_DO_NOT_DUPLICATE')
        if not (args.close_function_dependencies or args.close_resource_inputs):
            log=prior.RUNTIME/'ue_owner_render_resource_v1_result/RunUAT.sh.log'
            if not log.exists() or "'WaitUntilAsyncPropertyReleased' is a private member of 'UStaticMesh'" not in log.read_text():
                raise SystemExit('EXACT_DIAGNOSED_BUILD_FAILURE_REQUIRED')
            status_url='https://www.kaggle.com/api/v1/kernels/status?userName=illuman8&kernelSlug='+old['slug'].split('/')[-1]
            request=urllib.request.Request(status_url,headers={'Authorization':'Bearer '+prior.TOKEN.read_text().strip()})
            status=json.load(urllib.request.urlopen(request,timeout=30))
            if status.get('status')!='error':raise SystemExit('RETRY_REQUIRES_REMOTE_ERROR_NOT_RUNNING')
            archive=prior.RUNTIME/'ue_owner_render_resource_v1_submission.json'
            if archive.exists():raise SystemExit('ONE_DIAGNOSED_BUILD_RETRY_ONLY')
            archive.write_text(json.dumps(old,indent=2))
            (prior.RUNTIME/'ue_owner_render_resource_v1_job.py').write_bytes((prior.RUNTIME/'ue_owner_render_resource_job.py').read_bytes())
            slug=old['slug'];receipt['slug']=slug;receipt['retry_reason']='UE51_PRIVATE_RENDERDATA_WAIT_REPLACED_BY_PUBLIC_ACCESSOR'
    (prior.RUNTIME/'ue_owner_render_resource_job.py').write_text(source);path.write_text(json.dumps(receipt,indent=2))
    if args.submit:
        body=dict(slug=slug,newTitle='SOLUM owner missing render resource supplement',text=source,language='python',
            kernelType='script',isPrivate=True,enableInternet=False,enableGpu=False,
            datasetDataSources=['illuman8/solum-ue511-editor-chunks-private','illuman8/solum-vfx50-native-inputs-20260927',
                'illuman8/solum-vfx50-map-supplement-20260927'],kernelDataSources=['illuman8/solum-vfx50-native-export-repair/1'])
        request=urllib.request.Request('https://www.kaggle.com/api/v1/kernels/push',data=json.dumps(body).encode(),method='POST',
            headers={'Authorization':'Bearer '+prior.TOKEN.read_text().strip(),'Content-Type':'application/json'})
        with urllib.request.urlopen(request,timeout=60) as response:result=json.load(response)
        receipt['remote']={k:result.get(k) for k in ('versionNumber','error','errorMessage','ref') if k in result}
        if isinstance(result.get('ref'),str) and result['ref'].startswith('/code/'):
            receipt['requested_slug']=slug;receipt['slug']=result['ref'][len('/code/'):]
        path.write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt['remote']))
        if result.get('error') or not result.get('versionNumber'):raise SystemExit(2)
    else:print(json.dumps(dict(status='SYNTAX_VALID_NOT_UE_COMPILE',bytes=len(source),source_sha256=receipt['source_sha256'])))
