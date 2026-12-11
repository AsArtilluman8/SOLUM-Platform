#!/usr/bin/env python3
"""Submit the one user-approved private Stage2 material/vector-field supplement."""
import hashlib
import json
from pathlib import Path
import re
import urllib.error
import urllib.request

from ue_source_behavior_cache import read_cached, props

RUNTIME = Path('/root/.local/state/solum-codex/644af050bc09e8fe')
BASE = Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/editor_native_export_v1/run_repair_v1')
REQUIREMENTS = Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/three_pack_source_behavior_requirements.json')
CACHE = RUNTIME / 'stage2_export_cache'
TOKEN = Path('/data/data/com.termux/files/home/.kaggle/access_token')
SLUG = 'illuman8/solum-vfx50-stage2-material-field-supplement'

HEADER = '''
    UFUNCTION(BlueprintCallable, Category="Solum|NiagaraTruth")
    static FString ExportStage2Material(UObject* Object);
    UFUNCTION(BlueprintCallable, Category="Solum|NiagaraTruth")
    static FString ExportStage2VectorField(UObject* Object);
'''

CPP = r'''
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialInstance.h"
#include "Materials/Material.h"
#include "MaterialShared.h"
#include "StaticParameterSet.h"
#include "VectorField/VectorFieldStatic.h"
#include "Misc/Base64.h"

FString USolumNiagaraTruthLibrary::ExportStage2Material(UObject* Object)
{
    auto Out = MakeShared<FJsonObject>();
    Out->SetStringField(TEXT("schema"), TEXT("SOLUM_UE51_MATERIAL_EFFECTIVE_V1"));
    UMaterialInterface* Material = Cast<UMaterialInterface>(Object);
    if (!Material) { Out->SetStringField(TEXT("status"), TEXT("MATERIAL_NULL_OR_WRONG_CLASS")); return SerializeTruth(Out); }
    Out->SetStringField(TEXT("path"), Material->GetPathName());
    UMaterial* Base = Material->GetMaterial();
    Out->SetStringField(TEXT("base_material"), GetPathNameSafe(Base));
    Out->SetNumberField(TEXT("effective_blend_mode"), int32(Material->GetBlendMode()));
    Out->SetNumberField(TEXT("effective_shading_models_field"), Material->GetShadingModels().GetShadingModelField());
    Out->SetBoolField(TEXT("effective_two_sided"), Material->IsTwoSided());
    Out->SetNumberField(TEXT("effective_opacity_mask_clip"), Material->GetOpacityMaskClipValue());
    if (UMaterialInstance* Instance = Cast<UMaterialInstance>(Material))
    {
        FStaticParameterSet Static;
        Instance->GetStaticParameterValues(Static);
        Out->SetObjectField(TEXT("effective_static_parameters"), SolumProperties(FStaticParameterSet::StaticStruct(), &Static, Material));
        Out->SetStringField(TEXT("parent"), GetPathNameSafe(Instance->Parent));
    }
    else
    {
        Out->SetStringField(TEXT("effective_static_parameters_status"), TEXT("BASE_MATERIAL_GRAPH_DEFAULTS"));
    }
    FMaterialResource* Resource = Material->GetMaterialResource(ERHIFeatureLevel::SM5, EMaterialQualityLevel::High);
    Out->SetBoolField(TEXT("sm5_high_resource_present"), Resource != nullptr);
    if (Resource)
    {
        Out->SetStringField(TEXT("material_resource_id"), Resource->GetMaterialId().ToString());
        Out->SetBoolField(TEXT("sm5_high_shader_map_present"), Resource->GetGameThreadShaderMap() != nullptr);
    }
    Out->SetStringField(TEXT("shader_source_status"), TEXT("NOT_EXPORTED_EFFECTIVE_STATIC_VARIANT_ONLY"));
    Out->SetStringField(TEXT("status"), TEXT("OBSERVED"));
    return SerializeTruth(Out);
}

FString USolumNiagaraTruthLibrary::ExportStage2VectorField(UObject* Object)
{
    auto Out = MakeShared<FJsonObject>();
    Out->SetStringField(TEXT("schema"), TEXT("SOLUM_UE51_VECTOR_FIELD_BULK_V1"));
    UVectorFieldStatic* Field = Cast<UVectorFieldStatic>(Object);
    if (!Field) { Out->SetStringField(TEXT("status"), TEXT("FIELD_NULL_OR_WRONG_CLASS")); return SerializeTruth(Out); }
    Out->SetStringField(TEXT("path"), Field->GetPathName());
    Out->SetNumberField(TEXT("size_x"), Field->SizeX);
    Out->SetNumberField(TEXT("size_y"), Field->SizeY);
    Out->SetNumberField(TEXT("size_z"), Field->SizeZ);
    Out->SetBoolField(TEXT("allow_cpu_access"), Field->bAllowCPUAccess);
    Out->SetNumberField(TEXT("bulk_bytes"), double(Field->SourceData.GetBulkDataSize()));
    const int64 Bytes = Field->SourceData.GetBulkDataSize();
    if (Bytes <= 0 || Bytes > 16 * 1024 * 1024)
    {
        Out->SetStringField(TEXT("status"), TEXT("BULK_EMPTY_OR_LIMIT_EXCEEDED"));
        return SerializeTruth(Out);
    }
    const void* Data = Field->SourceData.LockReadOnly();
    if (!Data)
    {
        Field->SourceData.Unlock();
        Out->SetStringField(TEXT("status"), TEXT("BULK_LOCK_RETURNED_NULL"));
        return SerializeTruth(Out);
    }
    Out->SetStringField(TEXT("bulk_base64"), FBase64::Encode(reinterpret_cast<const uint8*>(Data), uint32(Bytes)));
    Field->SourceData.Unlock();
    Out->SetStringField(TEXT("status"), TEXT("OBSERVED"));
    return SerializeTruth(Out);
}
'''

EDITOR_TEMPLATE = r'''
import hashlib, json, os
from pathlib import Path
import unreal
TARGETS = __TARGETS__
out = Path(os.environ['SOLUM_STAGE2_OUTPUT'])
out.mkdir(parents=True, exist_ok=True)
manifest = json.loads(Path(os.environ['SOLUM_UE_INPUT_MANIFEST']).read_text())
prior = json.loads(Path(os.environ['SOLUM_UE_PRIOR_INDEX']).read_text())
if len(manifest['roots']) != 50 or len(prior['roots']) != 50 or manifest['archive_sha256'] != prior['input_archive_sha256']:
    raise RuntimeError('MATERIAL_FIELD_INPUT_IDENTITY_MISMATCH')
lib = unreal.SolumNiagaraTruthLibrary
errors = []
counts = dict(targets=len(TARGETS['materials']) + len(TARGETS['vector_fields']),
              materials=0, vector_fields=0)
def save(kind, path, value):
    target = out / kind / (hashlib.sha256(path.encode()).hexdigest()[:32] + '.json')
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix('.partial')
    temp.write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    temp.replace(target)
for path in TARGETS['materials']:
    try:
        asset = unreal.load_object(None, path)
        row = json.loads(lib.export_stage2_material(asset))
        save('materials', path, row)
        if row.get('status') == 'OBSERVED': counts['materials'] += 1
        else: errors.append(dict(owner=path, reason='MATERIAL_NOT_OBSERVED', actual=row.get('status')))
    except Exception as exc:
        errors.append(dict(owner=path, reason='MATERIAL_EXCEPTION', type=type(exc).__name__, detail=str(exc)[:240]))
for path in TARGETS['vector_fields']:
    try:
        asset = unreal.load_object(None, path)
        row = json.loads(lib.export_stage2_vector_field(asset))
        save('vector_fields', path, row)
        if row.get('status') == 'OBSERVED': counts['vector_fields'] += 1
        else: errors.append(dict(owner=path, reason='VECTOR_FIELD_NOT_OBSERVED', actual=row.get('status')))
    except Exception as exc:
        errors.append(dict(owner=path, reason='VECTOR_FIELD_EXCEPTION', type=type(exc).__name__, detail=str(exc)[:240]))
index = dict(schema='SOLUM_UE51_STAGE2_MATERIAL_FIELD_V1', engine_version=unreal.SystemLibrary.get_engine_version(),
             input_archive_sha256=manifest['archive_sha256'], original_assets_resaved=False,
             targets=TARGETS, counts=counts, errors=errors,
             limit='Effective SM5/High static selection and vector field bytes; not full material shader source or runtime parity')
(out / 'stage2_material_field_index.json').write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding='utf-8')
print('SOLUM_MATERIAL_FIELD_COMPLETE ' + json.dumps(dict(counts=counts, errors=len(errors))), flush=True)
'''


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def digest_file(path):
    hasher = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            hasher.update(chunk)
    return hasher.hexdigest()


def selected_targets():
    data = json.loads(REQUIREMENTS.read_text())
    materials = sorted({chain[0]['path'] for effect in data['effects']
                        for contract in effect['renderer_resource_requirements']
                        for chain in contract['material_parent_chains'] if chain})
    fields = set()
    for effect in data['effects']:
        for di in effect['independent_resource_requirements'].get('data_interfaces', []):
            if not di['class'].endswith('NiagaraDataInterfaceVectorField'):
                continue
            package = read_cached(CACHE / di['file'])
            matches = [obj for obj in package['objects'] if obj['path'] == di['path']]
            if len(matches) != 1:
                raise ValueError('VECTOR_FIELD_DI_OBJECT_NOT_UNIQUE')
            raw = props(matches[0]).get('Field', '')
            found = re.findall(r"'([^']+)'", raw)
            if len(found) != 1:
                raise ValueError('VECTOR_FIELD_RESOURCE_REF_UNRESOLVED')
            fields.add(found[0])
    if len(materials) != 129 or len(fields) != 2:
        raise ValueError('STAGE2_MATERIAL_FIELD_TARGET_COUNT_CHANGED')
    return {'materials': materials, 'vector_fields': sorted(fields)}


def bundle():
    targets = selected_targets()
    original = json.loads((BASE / 'exporter_sources.json').read_text())
    plugin = dict(original['plugin'])
    header = 'Source/SolumNiagaraTruth/Public/SolumNiagaraTruthLibrary.h'
    cpp = 'Source/SolumNiagaraTruth/Private/SolumNiagaraTruthLibrary.cpp'
    anchor = '    static FString ExportPackage(const FString& PackageName);'
    if plugin[header].count(anchor) != 1:
        raise ValueError('STAGE2_PLUGIN_HEADER_ANCHOR_CHANGED')
    plugin[header] = plugin[header].replace(anchor, anchor + HEADER)
    plugin[cpp] += CPP
    original_worker = Path(__file__).with_name('ue_stage2_editor_worker.py').read_text()
    body = 'def stage2_main():' + original_worker.split('def stage2_main():', 1)[1].split("\nif __name__ == '__main__':", 1)[0]
    replacements = {
        "if index['counts']['roots'] != 50:": ("if index['counts']['targets'] != 131:", 1),
        "stage2_index.json": ("stage2_material_field_index.json", 4),
        "stage2_supplement.tar.gz": ("stage2_material_field_supplement.tar.gz", 1),
        "stage2_execution_receipt.json": ("stage2_material_field_execution_receipt.json", 1),
    }
    for before, (after, expected_count) in replacements.items():
        if body.count(before) != expected_count:
            raise ValueError('STAGE2_WORKER_REPLACEMENT_ANCHOR_CHANGED:' + before)
        body = body.replace(before, after)
    editor = EDITOR_TEMPLATE.replace('__TARGETS__', repr(targets))
    prefix = (RUNTIME / 'ue_cached_graph_receiver.py').read_text().split('\ndef main():', 1)[0]
    source = ('SOLUM_PLUGIN_FILES = ' + repr(plugin) + '\n'
              + (RUNTIME / 'ue_editor_cache.py').read_text() + '\n'
              + prefix + '\nEDITOR_SCRIPT = ' + repr(editor) + '\n' + body
              + "\nif __name__ == '__main__':\n    try:\n        stage2_main()\n    except Exception as error:\n        emit(stage='stage2_material_field_failed', reason=str(error) if isinstance(error, RuntimeError) else type(error).__name__)\n        raise SystemExit(2)\n")
    compile(source, 'ue_stage2_material_field_bundle', 'exec')
    receipt = {'schema': 'SOLUM_STAGE2_MATERIAL_FIELD_SUBMISSION_V1',
               'source_sha256': digest(source.encode()),
               'plugin_sha256': {name: digest(body.encode()) for name, body in plugin.items()},
               'original_export_sha256': digest_file(BASE / 'ue_editor_all50_export.tar.gz'),
               'targets_sha256': digest(json.dumps(targets, sort_keys=True).encode()),
               'counts': {name: len(rows) for name, rows in targets.items()},
               'engine_source_commit': original['ue_header_reference'],
               'private': True, 'approval': 'USER_2026-09-28_ONE_NARROW_MATERIAL_FIELD_JOB'}
    return source, receipt


def main():
    source, receipt = bundle()
    if receipt['original_export_sha256'] != 'ba47fc0bdb66b92a4f6e9d61f4996bec7334c392278c8bebca7d916d6861f613':
        raise ValueError('ORIGINAL_EXPORT_IDENTITY_CHANGED')
    body = {'slug': SLUG, 'newTitle': 'SOLUM VFX50 Stage2 material-field',
            'text': source, 'language': 'python', 'kernelType': 'script',
            'isPrivate': True, 'enableInternet': False, 'enableGpu': False,
            'datasetDataSources': ['illuman8/solum-ue511-editor-chunks-private',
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
        print(json.dumps({'submission_http_status': error.code,
                          'submission_error': error.read(2048).decode('utf-8', 'replace')}))
        raise SystemExit(2) from None
    safe = {k: result.get(k) for k in ('versionNumber', 'error', 'errorMessage', 'message', 'ref') if k in result}
    receipt['remote'] = safe
    (RUNTIME / 'ue_stage2_material_field_submission_receipt.json').write_text(json.dumps(receipt, indent=2))
    print(json.dumps({'version': result.get('versionNumber'), 'response': safe,
                      'private_requested': True, 'scope': receipt['counts']}))
    if not result.get('versionNumber') or result.get('error'):
        raise SystemExit(2)


if __name__ == '__main__':
    main()
