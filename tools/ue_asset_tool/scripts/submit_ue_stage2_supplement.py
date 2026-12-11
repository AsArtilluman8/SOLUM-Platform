#!/usr/bin/env python3
"""Submit ONE private, read-only UE5.1.1 Stage2 evidence acquisition.

The existing all50 raw export is reused as an index, never regenerated.  This
script deliberately does not read or print the credential except in the API
request header.  Run only under explicit mission approval.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import urllib.error
import urllib.request

RUNTIME = Path('/root/.local/state/solum-codex/644af050bc09e8fe')
BASE = Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/editor_native_export_v1/run_repair_v1')
TOKEN = Path('/data/data/com.termux/files/home/.kaggle/access_token')
SLUG = 'illuman8/solum-vfx50-stage2-source-supplement'

HEADER_EXTRA = '''
    UFUNCTION(BlueprintCallable, Category = "Solum|NiagaraTruth")
    static FString ExportStage2System(UNiagaraSystem* System);
'''

PROPERTIES_EXTRA = '''
    P->SetStringField(TEXT("persistent_guid"), Pin->PersistentGuid.ToString());
    if (const UEnum* Enum = Cast<UEnum>(Pin->PinType.PinSubCategoryObject.Get()))
    {
        P->SetStringField(TEXT("enum_path"), Enum->GetPathName());
        TArray<TSharedPtr<FJsonValue>> Entries;
        for (int32 I = 0; I < Enum->NumEnums(); ++I)
        {
            auto E = MakeShared<FJsonObject>();
            E->SetNumberField(TEXT("index"), I);
            E->SetStringField(TEXT("name"), Enum->GetNameByIndex(I).ToString());
            E->SetNumberField(TEXT("value"), static_cast<double>(Enum->GetValueByIndex(I)));
            Entries.Add(MakeShared<FJsonValueObject>(E));
        }
        P->SetArrayField(TEXT("enum_entries"), Entries);
    }
'''

CPP_EXTRA = r'''

#include "NiagaraSystem.h"
#include "NiagaraEmitter.h"
#include "NiagaraEmitterHandle.h"

namespace
{
TSharedRef<FJsonObject> Stage2Script(UNiagaraScript* S)
{
    auto J = MakeShared<FJsonObject>();
    J->SetStringField(TEXT("path"), GetPathNameSafe(S));
    if (!S) { J->SetStringField(TEXT("status"), TEXT("SCRIPT_NULL")); return J; }
    const FGuid Version = S->GetExposedVersion().VersionGuid;
    J->SetStringField(TEXT("version"), Version.ToString());
    J->SetStringField(TEXT("usage"), StaticEnum<ENiagaraScriptUsage>()->GetNameStringByValue(static_cast<int64>(S->GetUsage())));
    J->SetBoolField(TEXT("compilable"), S->IsCompilable());
    if (const FVersionedNiagaraScriptData* Data = S->GetScriptData(Version))
        J->SetObjectField(TEXT("compile_options_source"), SolumProperties(FVersionedNiagaraScriptData::StaticStruct(), Data, S));
    FNiagaraVMExecutableDataId CurrentId;
    S->ComputeVMCompilationId(CurrentId, Version);
    J->SetObjectField(TEXT("computed_id"), SolumProperties(FNiagaraVMExecutableDataId::StaticStruct(), &CurrentId, S));
    const FNiagaraVMExecutableDataId& CachedId = S->GetVMExecutableDataCompilationId();
    J->SetObjectField(TEXT("cached_id"), SolumProperties(FNiagaraVMExecutableDataId::StaticStruct(), &CachedId, S));
    J->SetBoolField(TEXT("source_synchronized"), S->AreScriptAndSourceSynchronized(Version));
    const FNiagaraVMExecutableData& VM = S->GetVMExecutableData();
    J->SetStringField(TEXT("compile_status"), StaticEnum<ENiagaraScriptCompileStatus>()->GetNameStringByValue(static_cast<int64>(VM.LastCompileStatus)));
    auto Fields = MakeShared<FJsonObject>();
    const UScriptStruct* Struct = FNiagaraVMExecutableData::StaticStruct();
    const FName Names[] = {
        TEXT("Parameters"), TEXT("InternalParameters"), TEXT("Attributes"),
        TEXT("DataUsage"), TEXT("DataSetToParameters"), TEXT("AdditionalExternalFunctions"),
        TEXT("DataInterfaceInfo"), TEXT("CalledVMExternalFunctions"),
        TEXT("ReadDataSets"), TEXT("WriteDataSets"), TEXT("CompileTags"),
        TEXT("ExternalDependencies"), TEXT("ShaderScriptParametersMetadata"),
        TEXT("SimulationStageMetaData"), TEXT("LastHlslTranslation"),
        TEXT("LastHlslTranslationGPU")
    };
    for (const FName Name : Names)
    {
        const FProperty* P = Struct->FindPropertyByName(Name);
        if (!P) { Fields->SetStringField(Name.ToString(), TEXT("NOT_PRESENT_IN_UE_VERSION")); continue; }
        FString Value;
        P->ExportTextItem_Direct(Value, P->ContainerPtrToValuePtr<void>(&VM), nullptr, S, PPF_None);
        Fields->SetStringField(Name.ToString(), Value);
    }
    J->SetObjectField(TEXT("vm_fields"), Fields);
    return J;
}
}

FString USolumNiagaraTruthLibrary::ExportStage2System(UNiagaraSystem* System)
{
    auto R = MakeShared<FJsonObject>();
    R->SetStringField(TEXT("schema"), TEXT("SOLUM_UE51_STAGE2_SYSTEM_COMPILATION_V1"));
    R->SetStringField(TEXT("engine_version"), FEngineVersion::Current().ToString());
    R->SetStringField(TEXT("system_path"), GetPathNameSafe(System));
    if (!System) { R->SetStringField(TEXT("status"), TEXT("SYSTEM_NULL")); return SerializeTruth(R); }
    TArray<TSharedPtr<FJsonValue>> Before;
    TArray<TSharedPtr<FJsonValue>> After;
    TArray<UNiagaraScript*> Scripts;
    Scripts.Add(System->GetSystemSpawnScript());
    Scripts.Add(System->GetSystemUpdateScript());
    for (const FNiagaraEmitterHandle& H : System->GetEmitterHandles())
    {
        if (!H.GetIsEnabled()) continue;
        if (const FVersionedNiagaraEmitterData* D = H.GetEmitterData())
        {
            TArray<UNiagaraScript*> StageScripts;
            const_cast<FVersionedNiagaraEmitterData*>(D)->GetScripts(StageScripts, false, false);
            Scripts.Append(StageScripts);
        }
    }
    TSet<UNiagaraScript*> Seen;
    TArray<UNiagaraScript*> Unique;
    for (UNiagaraScript* S : Scripts) if (S && !Seen.Contains(S)) { Seen.Add(S); Unique.Add(S); }
    for (UNiagaraScript* S : Unique) Before.Add(MakeShared<FJsonValueObject>(Stage2Script(S)));
    const bool Requested = System->RequestCompile(false);
    System->WaitForCompilationComplete(false, false);
    for (UNiagaraScript* S : Unique) After.Add(MakeShared<FJsonValueObject>(Stage2Script(S)));
    R->SetBoolField(TEXT("request_compile_return"), Requested);
    R->SetArrayField(TEXT("before"), Before);
    R->SetArrayField(TEXT("after"), After);
    R->SetStringField(TEXT("status"), TEXT("OBSERVED"));
    return SerializeTruth(R);
}
'''


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def bundle() -> tuple[str, dict]:
    original = json.loads((BASE / 'exporter_sources.json').read_text())
    plugin = dict(original['plugin'])
    h = 'Source/SolumNiagaraTruth/Public/SolumNiagaraTruthLibrary.h'
    c = 'Source/SolumNiagaraTruth/Private/SolumNiagaraTruthLibrary.cpp'
    p = 'Source/SolumNiagaraTruth/Private/SolumTruthProperties.h'
    anchor = '    static FString ExportPackage(const FString& PackageName);'
    assert plugin[h].count(anchor) == 1
    plugin[h] = plugin[h].replace(anchor, anchor + HEADER_EXTRA)
    assert plugin[p].count('    P->SetStringField(TEXT("guid"), Pin->PinId.ToString());') == 1
    plugin[p] = plugin[p].replace('    P->SetStringField(TEXT("guid"), Pin->PinId.ToString());',
        '    P->SetStringField(TEXT("guid"), Pin->PinId.ToString());' + PROPERTIES_EXTRA)
    plugin[p] = plugin[p].replace('#include "UObject/UnrealType.h"',
        '#include "UObject/UnrealType.h"\n#include "UObject/Class.h"')
    plugin[c] += CPP_EXTRA
    worker = (RUNTIME / 'ue_cached_graph_receiver.py').read_text().split('\ndef main():', 1)[0]
    script = (Path(__file__).with_name('ue_stage2_editor_worker.py')).read_text()
    source = ('SOLUM_PLUGIN_FILES = ' + repr(plugin) + '\n'
              + (RUNTIME / 'ue_editor_cache.py').read_text() + '\n'
              + worker + '\n' + script)
    compile(source, 'ue_stage2_editor_bundle', 'exec')
    return source, {'schema': 'SOLUM_STAGE2_SUPPLEMENT_SUBMISSION_V1',
                    'source_sha256': sha(source.encode()),
                    'plugin_sha256': {name: sha(body.encode()) for name, body in plugin.items()},
                    'original_export_sha256': sha((BASE / 'ue_editor_all50_export.tar.gz').read_bytes()),
                    'engine_source_commit': original['ue_header_reference'],
                    'private': True, 'approval': 'USER_2026-09-28_ONE_BOUNDED_JOB'}


def main() -> None:
    source, receipt = bundle()
    if receipt['original_export_sha256'] != 'ba47fc0bdb66b92a4f6e9d61f4996bec7334c392278c8bebca7d916d6861f613':
        raise RuntimeError('ORIGINAL_EXPORT_IDENTITY_CHANGED')
    body = {'slug': SLUG, 'newTitle': 'SOLUM VFX50 Stage2 source supplement',
            'text': source, 'language': 'python', 'kernelType': 'script',
            'isPrivate': True, 'enableInternet': False, 'enableGpu': False,
            'datasetDataSources': [
                'illuman8/solum-ue511-editor-chunks-private',
                'illuman8/solum-vfx50-native-inputs-20260927',
                'illuman8/solum-vfx50-map-supplement-20260927'],
            'kernelDataSources': ['illuman8/solum-vfx50-native-export-repair/1']}
    request = urllib.request.Request('https://www.kaggle.com/api/v1/kernels/push',
        data=json.dumps(body).encode(), method='POST',
        headers={'Authorization': 'Bearer ' + TOKEN.read_text().strip(), 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.load(response)
    except urllib.error.HTTPError as error:
        print(json.dumps({'submission_http_status': error.code}))
        raise SystemExit(2) from None
    safe = {k: result.get(k) for k in ('versionNumber', 'error', 'errorMessage', 'message', 'ref') if k in result}
    receipt.update(remote=safe)
    (RUNTIME / 'ue_stage2_supplement_submission_receipt.json').write_text(json.dumps(receipt, indent=2))
    print(json.dumps({'version': result.get('versionNumber'), 'response': safe,
                      'private_requested': True, 'scope': 'selected_stage_compilation_and_pin_identity'}))
    if not result.get('versionNumber') or result.get('error'):
        raise SystemExit(2)


if __name__ == '__main__':
    main()
