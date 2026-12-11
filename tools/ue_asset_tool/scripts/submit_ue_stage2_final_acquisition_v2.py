#!/usr/bin/env python3
"""One approved, bounded Editor job: cooked material resources + compiled DI defaults.

This does not repeat graph export and does not modify original UE packages.
"""
import hashlib
import json
from pathlib import Path
import urllib.error
import urllib.request

import submit_ue_stage2_material_field as previous

RUNTIME = previous.RUNTIME
BASE = previous.BASE
TOKEN = previous.TOKEN
SLUG = 'illuman8/solum-vfx50-stage2-final-acquisition-v2'

HEADER = '''
    UFUNCTION(BlueprintCallable, Category="Solum|NiagaraTruth")
    static FString ExportStage2CookMaterial(UObject* Object);
    UFUNCTION(BlueprintCallable, Category="Solum|NiagaraTruth")
    static FString ExportStage2CompiledDI(UNiagaraSystem* System);
'''

CPP = r'''
#include "Materials/Material.h"
#include "Materials/MaterialInstance.h"
#include "MaterialShared.h"
#include "NiagaraSystem.h"
#include "NiagaraScript.h"
#include "NiagaraEmitter.h"
#include "NiagaraEmitterHandle.h"
#include "NiagaraCommon.h"

FString USolumNiagaraTruthLibrary::ExportStage2CookMaterial(UObject* Object)
{
    auto Out = MakeShared<FJsonObject>();
    Out->SetStringField(TEXT("schema"), TEXT("SOLUM_UE51_COOKED_MATERIAL_V2"));
    UMaterialInterface* Material = Cast<UMaterialInterface>(Object);
    if (!Material) { Out->SetStringField(TEXT("status"), TEXT("INVALID_MATERIAL")); return SerializeTruth(Out); }
    Out->SetStringField(TEXT("path"), Material->GetPathName());
    Out->SetStringField(TEXT("base"), GetPathNameSafe(Material->GetMaterial()));
    Out->SetStringField(TEXT("shader_platform"), TEXT("SP_VULKAN_SM5"));
    Out->SetBoolField(TEXT("can_ever_render"), FApp::CanEverRender());
    UMaterialInstance* Instance = Cast<UMaterialInstance>(Material);
    if (Instance)
    {
        Out->SetStringField(TEXT("parent"), GetPathNameSafe(Instance->Parent));
        Out->SetBoolField(TEXT("has_static_permutation_resource"), Instance->bHasStaticPermutationResource);
        if (!Instance->bHasStaticPermutationResource)
        {
            Out->SetStringField(TEXT("status"), TEXT("INHERITS_PARENT_RESOURCE"));
            return SerializeTruth(Out);
        }
    }
    // Use exported FMaterialResource APIs on a diagnostic resource.  The UE
    // cooking helpers are non-exported methods of MinimalAPI material classes.
    FMaterialResource* Resource = new FMaterialResource();
    Resource->SetMaterial(Material->GetMaterial(), Instance, ERHIFeatureLevel::SM5,
                          EMaterialQualityLevel::High);
    FMaterialShaderMapId SelectedId;
    Resource->GetShaderMapId(SP_VULKAN_SM5, nullptr, SelectedId);
    if (Instance)
        Resource->BeginCacheShaders(SelectedId, SP_VULKAN_SM5);
    else
        Resource->BeginCacheShaders(SP_VULKAN_SM5);
    // BeginCacheShaders only starts the async request.  FinishCacheShaders is
    // not a shader-compiler wait; destroying here leaves a compiling-map ID.
    Resource->FinishCompilation();
    TArray<TSharedPtr<FJsonValue>> Rows;
    auto Row = MakeShared<FJsonObject>();
    Row->SetStringField(TEXT("material_id"), Resource->GetMaterialId().ToString());
    FMaterialShaderMap* Map = Resource->GetGameThreadShaderMap();
    Row->SetBoolField(TEXT("shader_map_present"), Map != nullptr);
    if (Map)
    {
        Row->SetBoolField(TEXT("compilation_finalized"), Map->IsCompilationFinalized());
        Row->SetBoolField(TEXT("compiled_successfully"), Map->CompiledSuccessfully());
        Row->SetNumberField(TEXT("shader_count"), Map->GetShaderNum());
        Row->SetStringField(TEXT("shader_content_hash"), Map->GetShaderContentHash().ToString());
    }
    TArray<TSharedPtr<FJsonValue>> Errors;
    for (const FString& Error : Resource->GetCompileErrors())
        Errors.Add(MakeShared<FJsonValueString>(Error));
    Row->SetArrayField(TEXT("compile_errors"), Errors);
    Rows.Add(MakeShared<FJsonValueObject>(Row));
    Out->SetArrayField(TEXT("cooked_resources"), Rows);
    Out->SetStringField(TEXT("shader_source_status"), TEXT("NOT_EXPORTED_GRAPH_AND_SHADER_MAP_IDS_ONLY"));
    Out->SetStringField(TEXT("status"), Map && Map->CompiledSuccessfully() ? TEXT("COOKED_RESOURCE_OBSERVED") : TEXT("COOKED_RESOURCE_COMPILE_FAILED"));
    // UE owns render-thread references and pending map IDs after compilation.
    FMaterial::DeferredDelete(Resource);
    return SerializeTruth(Out);
}

FString USolumNiagaraTruthLibrary::ExportStage2CompiledDI(UNiagaraSystem* System)
{
    auto Out = MakeShared<FJsonObject>();
    Out->SetStringField(TEXT("schema"), TEXT("SOLUM_UE51_COMPILED_DEFAULT_DI_V2"));
    Out->SetStringField(TEXT("system"), GetPathNameSafe(System));
    if (!System) { Out->SetStringField(TEXT("status"), TEXT("INVALID_SYSTEM")); return SerializeTruth(Out); }
    TArray<UNiagaraScript*> Scripts;
    Scripts.Add(System->GetSystemSpawnScript());
    Scripts.Add(System->GetSystemUpdateScript());
    for (const FNiagaraEmitterHandle& H : System->GetEmitterHandles())
    {
        if (!H.GetIsEnabled()) continue;
        if (const FVersionedNiagaraEmitterData* D = H.GetEmitterData())
        {
            TArray<UNiagaraScript*> Stages;
            const_cast<FVersionedNiagaraEmitterData*>(D)->GetScripts(Stages, false, false);
            Scripts.Append(Stages);
        }
    }
    System->RequestCompile(false);
    System->WaitForCompilationComplete(false, false);
    TSet<UNiagaraScript*> Seen;
    TArray<TSharedPtr<FJsonValue>> StageRows;
    for (UNiagaraScript* Script : Scripts)
    {
        if (!Script || Seen.Contains(Script)) continue;
        Seen.Add(Script);
        auto Stage = MakeShared<FJsonObject>();
        Stage->SetStringField(TEXT("script"), Script->GetPathName());
        Stage->SetStringField(TEXT("usage"), StaticEnum<ENiagaraScriptUsage>()->GetNameStringByValue(static_cast<int64>(Script->GetUsage())));
        Stage->SetStringField(TEXT("version"), Script->GetExposedVersion().VersionGuid.ToString());
        Stage->SetBoolField(TEXT("source_synchronized"), Script->AreScriptAndSourceSynchronized(Script->GetExposedVersion().VersionGuid));
        TArray<TSharedPtr<FJsonValue>> Interfaces;
        for (const FNiagaraScriptDataInterfaceInfo& Info : Script->GetCachedDefaultDataInterfaces())
        {
            auto Item = MakeShared<FJsonObject>();
            Item->SetStringField(TEXT("name"), Info.Name.ToString());
            Item->SetNumberField(TEXT("user_ptr_index"), Info.UserPtrIdx);
            Item->SetStringField(TEXT("registered_parameter_map_read"), Info.RegisteredParameterMapRead.ToString());
            Item->SetStringField(TEXT("registered_parameter_map_write"), Info.RegisteredParameterMapWrite.ToString());
            Item->SetStringField(TEXT("object"), GetPathNameSafe(Info.DataInterface));
            Item->SetStringField(TEXT("class"), Info.DataInterface ? Info.DataInterface->GetClass()->GetPathName() : TEXT("NONE"));
            if (Info.DataInterface)
                Item->SetObjectField(TEXT("properties"), SolumProperties(Info.DataInterface->GetClass(), Info.DataInterface, Info.DataInterface));
            Interfaces.Add(MakeShared<FJsonValueObject>(Item));
        }
        Stage->SetArrayField(TEXT("cached_default_data_interfaces"), Interfaces);
        StageRows.Add(MakeShared<FJsonValueObject>(Stage));
    }
    Out->SetArrayField(TEXT("stages"), StageRows);
    Out->SetStringField(TEXT("binding_limit"), TEXT("Compiled script defaults only; component/user overrides remain external inputs"));
    Out->SetStringField(TEXT("status"), TEXT("OBSERVED"));
    return SerializeTruth(Out);
}
'''

EDITOR = r'''
import hashlib,json,os
from pathlib import Path
import unreal
TARGETS = __TARGETS__
out=Path(os.environ['SOLUM_STAGE2_OUTPUT']);out.mkdir(parents=True,exist_ok=True)
manifest=json.loads(Path(os.environ['SOLUM_UE_INPUT_MANIFEST']).read_text())
prior=json.loads(Path(os.environ['SOLUM_UE_PRIOR_INDEX']).read_text())
if len(manifest['roots'])!=50 or len(prior['roots'])!=50 or manifest['archive_sha256']!=prior['input_archive_sha256']:
 raise RuntimeError('STAGE2_V2_INPUT_IDENTITY_MISMATCH')
if prior['engine_version']!=unreal.SystemLibrary.get_engine_version():
 raise RuntimeError('STAGE2_V2_ENGINE_IDENTITY_MISMATCH')
lib=unreal.SolumNiagaraTruthLibrary
counts=dict(targets=179,systems=0,materials=0,inherited=0,cooked=0,shader_maps=0)
errors=[]
def save(kind,path,row):
 target=out/kind/(hashlib.sha256(path.encode()).hexdigest()[:32]+'.json')
 target.parent.mkdir(parents=True,exist_ok=True)
 temp=target.with_suffix('.partial');temp.write_text(json.dumps(row,ensure_ascii=False,separators=(',',':')),encoding='utf-8');temp.replace(target)
for path in TARGETS['materials']:
 try:
  row=json.loads(lib.export_stage2_cook_material(unreal.load_object(None,path)))
  save('materials_cook',path,row)
  status=row.get('status')
  if status in ('COOKED_RESOURCE_OBSERVED','INHERITS_PARENT_RESOURCE'):
   counts['materials']+=1;counts['inherited']+=status=='INHERITS_PARENT_RESOURCE';counts['cooked']+=status=='COOKED_RESOURCE_OBSERVED'
   counts['shader_maps']+=sum(x.get('shader_map_present') is True for x in row.get('cooked_resources',[]))
  else:errors.append(dict(owner=path,reason='MATERIAL_COOK_NOT_OBSERVED',actual=status))
 except Exception as exc:errors.append(dict(owner=path,reason='MATERIAL_COOK_EXCEPTION',type=type(exc).__name__,detail=str(exc)[:240]))
for item in manifest['roots']:
 path=item['asset_path']
 try:
  row=json.loads(lib.export_stage2_compiled_di(unreal.load_object(None,path)))
  save('systems_di',path,row)
  if row.get('status')=='OBSERVED':counts['systems']+=1
  else:errors.append(dict(owner=path,reason='DI_BINDINGS_NOT_OBSERVED',actual=row.get('status')))
 except Exception as exc:errors.append(dict(owner=path,reason='DI_BINDINGS_EXCEPTION',type=type(exc).__name__,detail=str(exc)[:240]))
index=dict(schema='SOLUM_UE51_STAGE2_FINAL_ACQUISITION_V2',engine_version=unreal.SystemLibrary.get_engine_version(),
 input_archive_sha256=manifest['archive_sha256'],original_assets_resaved=False,targets=TARGETS,
 counts=counts,errors=errors,limit='SM5 cook resource IDs and compiled default DI objects; not full material HLSL, final host overrides, or runtime parity')
(out/'stage2_final_acquisition_index.json').write_text(json.dumps(index,ensure_ascii=False,indent=2),encoding='utf-8')
print('SOLUM_STAGE2_FINAL_ACQUISITION '+json.dumps(dict(counts=counts,errors=len(errors))),flush=True)
'''

def bundle():
    targets = previous.selected_targets()
    original = json.loads((BASE / 'exporter_sources.json').read_text())
    plugin = dict(original['plugin'])
    h = 'Source/SolumNiagaraTruth/Public/SolumNiagaraTruthLibrary.h'
    c = 'Source/SolumNiagaraTruth/Private/SolumNiagaraTruthLibrary.cpp'
    anchor = '    static FString ExportPackage(const FString& PackageName);'
    if plugin[h].count(anchor) != 1: raise ValueError('PLUGIN_HEADER_ANCHOR_CHANGED')
    plugin[h] = plugin[h].replace(anchor, anchor + HEADER)
    plugin[c] += CPP
    old = Path(__file__).with_name('ue_stage2_editor_worker.py').read_text()
    worker = 'def stage2_main():' + old.split('def stage2_main():',1)[1].split("\nif __name__ == '__main__':",1)[0]
    for before, after, count in (
        ("if index['counts']['roots'] != 50:", "if index['counts']['targets'] != 179:",1),
        ('stage2_index.json','stage2_final_acquisition_index.json',4),
        ('stage2_supplement.tar.gz','stage2_final_acquisition.tar.gz',1),
        ('stage2_execution_receipt.json','stage2_final_acquisition_receipt.json',1)):
        if worker.count(before)!=count:raise ValueError('WORKER_ANCHOR_CHANGED:'+before)
        worker=worker.replace(before,after)
    editor=EDITOR.replace('__TARGETS__',repr(targets))
    prefix=(RUNTIME/'ue_cached_graph_receiver.py').read_text().split('\ndef main():',1)[0]
    source=('SOLUM_PLUGIN_FILES = '+repr(plugin)+'\n'+(RUNTIME/'ue_editor_cache.py').read_text()+'\n'+prefix+
            '\nEDITOR_SCRIPT = '+repr(editor)+'\n'+worker+
            "\nif __name__ == '__main__':\n    try:\n        stage2_main()\n    except Exception as error:\n        emit(stage='stage2_final_acquisition_failed', reason=str(error) if isinstance(error,RuntimeError) else type(error).__name__)\n        raise SystemExit(2)\n")
    compile(source,'ue_stage2_final_acquisition_v2','exec')
    receipt=dict(schema='SOLUM_STAGE2_FINAL_ACQUISITION_V2_SUBMISSION',source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                 original_export_sha256=hashlib.sha256((BASE/'ue_editor_all50_export.tar.gz').read_bytes()).hexdigest(),
                 target_sha256=hashlib.sha256(json.dumps(targets,sort_keys=True).encode()).hexdigest(),
                 plugin_sha256={name:hashlib.sha256(body.encode()).hexdigest() for name,body in plugin.items()},
                 private=True,approval='USER_20260928_ONE_CONSOLIDATED_MATERIAL_DI_JOB',
                 scope=dict(systems=50,materials=129,graphs_reexported=0))
    return source,receipt

def main():
    source,receipt=bundle()
    if receipt['original_export_sha256']!='ba47fc0bdb66b92a4f6e9d61f4996bec7334c392278c8bebca7d916d6861f613':
        raise ValueError('ORIGINAL_EXPORT_IDENTITY_CHANGED')
    body=dict(slug=SLUG,newTitle='SOLUM VFX50 Stage2 material DI v2.2',text=source,language='python',kernelType='script',
              isPrivate=True,enableInternet=False,enableGpu=False,
              datasetDataSources=['illuman8/solum-ue511-editor-chunks-private','illuman8/solum-vfx50-native-inputs-20260927',
                                  'illuman8/solum-vfx50-map-supplement-20260927'],
              kernelDataSources=['illuman8/solum-vfx50-native-export-repair/1'])
    req=urllib.request.Request('https://www.kaggle.com/api/v1/kernels/push',data=json.dumps(body).encode(),method='POST',
            headers={'Authorization':'Bearer '+TOKEN.read_text().strip(),'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=60) as response: result=json.load(response)
    except urllib.error.HTTPError as error:
        print(json.dumps({'submission_http_status':error.code,'submission_error':error.read(1024).decode('utf-8','replace')}))
        raise SystemExit(2) from None
    safe={key:result.get(key) for key in ('versionNumber','error','errorMessage','ref') if key in result}
    receipt['remote']=safe
    (RUNTIME/'ue_stage2_final_acquisition_v2_version2_submission_receipt.json').write_text(json.dumps(receipt,indent=2))
    print(json.dumps({'version':result.get('versionNumber'),'response':safe,'scope':receipt['scope']}))
    if not result.get('versionNumber') or result.get('error'):raise SystemExit(2)

if __name__=='__main__':main()
