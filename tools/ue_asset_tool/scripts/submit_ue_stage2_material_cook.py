#!/usr/bin/env python3
"""One private, bounded UE-owned cook observation for selected VFX materials.

This deliberately never allocates or deletes FMaterialResource directly.  It
uses UObject's own Begin/IsLoaded/Clear cooked-platform-data contract.
"""
import ast
import argparse
import hashlib
import json
import urllib.error
import urllib.request

import submit_ue_stage2_material_field as prior


SLUG = 'illuman8/solum-vfx50-stage2-material-cook-v1'
TITLE = 'SOLUM VFX50 Stage2 material cook'
VARIANT_TITLE = 'SOLUM VFX50 material variants and mesh sections'
HEADER = '''
    UFUNCTION(BlueprintCallable, Category="Solum|NiagaraTruth")
    static FString PrepareStage2MaterialCook();
    UFUNCTION(BlueprintCallable, Category="Solum|NiagaraTruth")
    static FString BeginStage2MaterialCook(UObject* Object);
    UFUNCTION(BlueprintCallable, Category="Solum|NiagaraTruth")
    static FString FinishStage2MaterialCook();
    UFUNCTION(BlueprintCallable, Category="Solum|NiagaraTruth")
    static FString ObserveStage2MaterialCook(UObject* Object);
'''
CPP = r'''
#include "Materials/MaterialInterface.h"
#include "Interfaces/ITargetPlatform.h"
#include "Interfaces/ITargetPlatformManagerModule.h"
#include "Misc/CoreMisc.h"
#include "ShaderCompiler.h"
#include "HAL/IConsoleManager.h"

static ITargetPlatform* SolumCookPlatform()
{
    return GetTargetPlatformManagerRef().FindTargetPlatform(TEXT("Linux"));
}

FString USolumNiagaraTruthLibrary::PrepareStage2MaterialCook()
{
    auto Out = MakeShared<FJsonObject>();
    ITargetPlatform* Platform = SolumCookPlatform();
    Out->SetStringField(TEXT("platform"), Platform ? Platform->PlatformName() : TEXT("MISSING_LINUX_TARGET"));
    if (!Platform) { Out->SetStringField(TEXT("status"), TEXT("TARGET_PLATFORM_MISSING")); return SerializeTruth(Out); }
    TArray<FName> Formats;
    Platform->GetAllTargetedShaderFormats(Formats);
    TArray<TSharedPtr<FJsonValue>> JsonFormats;
    for (FName Format : Formats) { JsonFormats.Add(MakeShared<FJsonValueString>(Format.ToString())); }
    Out->SetArrayField(TEXT("targeted_shader_formats"), JsonFormats);
    if (Formats.IsEmpty()) { Out->SetStringField(TEXT("status"), TEXT("NO_TARGETED_SHADER_FORMATS")); return SerializeTruth(Out); }
    if (IConsoleVariable* Dump = IConsoleManager::Get().FindConsoleVariable(TEXT("r.DumpShaderDebugInfo")))
    {
        Dump->Set(1, ECVF_SetByCode);
        Out->SetBoolField(TEXT("shader_debug_requested"), true);
    }
    else { Out->SetBoolField(TEXT("shader_debug_requested"), false); }
    Out->SetStringField(TEXT("status"), TEXT("READY"));
    return SerializeTruth(Out);
}

FString USolumNiagaraTruthLibrary::BeginStage2MaterialCook(UObject* Object)
{
    auto Out = MakeShared<FJsonObject>();
    UMaterialInterface* Material = Cast<UMaterialInterface>(Object);
    ITargetPlatform* Platform = SolumCookPlatform();
    Out->SetStringField(TEXT("path"), GetPathNameSafe(Object));
    if (!Material || !Platform)
    {
        Out->SetStringField(TEXT("status"), !Material ? TEXT("MATERIAL_MISSING") : TEXT("TARGET_PLATFORM_MISSING"));
        return SerializeTruth(Out);
    }
    Material->BeginCacheForCookedPlatformData(Platform);
    Out->SetStringField(TEXT("status"), TEXT("COOK_STARTED_BY_MATERIAL_OWNER"));
    return SerializeTruth(Out);
}

FString USolumNiagaraTruthLibrary::FinishStage2MaterialCook()
{
    auto Out = MakeShared<FJsonObject>();
    if (!GShaderCompilingManager) { Out->SetStringField(TEXT("status"), TEXT("SHADER_COMPILER_MISSING")); return SerializeTruth(Out); }
    GShaderCompilingManager->FinishAllCompilation();
    Out->SetStringField(TEXT("status"), TEXT("COMPILATION_DRAINED"));
    return SerializeTruth(Out);
}

FString USolumNiagaraTruthLibrary::ObserveStage2MaterialCook(UObject* Object)
{
    auto Out = MakeShared<FJsonObject>();
    UMaterialInterface* Material = Cast<UMaterialInterface>(Object);
    ITargetPlatform* Platform = SolumCookPlatform();
    Out->SetStringField(TEXT("path"), GetPathNameSafe(Object));
    if (!Material || !Platform)
    {
        Out->SetStringField(TEXT("status"), !Material ? TEXT("MATERIAL_MISSING") : TEXT("TARGET_PLATFORM_MISSING"));
        return SerializeTruth(Out);
    }
    const bool Loaded = Material->IsCachedCookedPlatformDataLoaded(Platform);
    Out->SetBoolField(TEXT("cooked_platform_data_loaded"), Loaded);
    if (Loaded) { Material->ClearCachedCookedPlatformData(Platform); }
    Out->SetStringField(TEXT("status"), Loaded ? TEXT("COOK_FINISHED_OWNER_CLEARED") : TEXT("COOK_NOT_FINISHED"));
    return SerializeTruth(Out);
}
'''

EDITOR = r'''
import hashlib, json, os, shutil
from pathlib import Path
import unreal

TARGETS = __TARGETS__
out = Path(os.environ['SOLUM_STAGE2_OUTPUT'])
out.mkdir(parents=True, exist_ok=True)
manifest = json.loads(Path(os.environ['SOLUM_UE_INPUT_MANIFEST']).read_text())
prior = json.loads(Path(os.environ['SOLUM_UE_PRIOR_INDEX']).read_text())
if len(manifest['roots']) != 50 or len(prior['roots']) != 50 or manifest['archive_sha256'] != prior['input_archive_sha256']:
    raise RuntimeError('MATERIAL_COOK_INPUT_IDENTITY_MISMATCH')
lib = unreal.SolumNiagaraTruthLibrary
prepare = json.loads(lib.prepare_stage2_material_cook())
errors = []
counts = dict(targets=len(TARGETS['materials']), materials=0, cooked=0, debug_files=0)
if prepare.get('status') != 'READY':
    errors.append(dict(owner='UE_TARGET_PLATFORM', reason='COOK_PREPARE_FAILED', actual=prepare))
else:
    for base in range(0, len(TARGETS['materials']), 8):
        batch = []
        for path in TARGETS['materials'][base:base + 8]:
            try:
                asset = unreal.load_object(None, path)
                row = json.loads(lib.begin_stage2_material_cook(asset))
                if row.get('status') == 'COOK_STARTED_BY_MATERIAL_OWNER':
                    batch.append((path, asset))
                else:
                    errors.append(dict(owner=path, reason='COOK_BEGIN_FAILED', actual=row.get('status')))
            except Exception as exc:
                errors.append(dict(owner=path, reason='COOK_BEGIN_EXCEPTION', type=type(exc).__name__, detail=str(exc)[:240]))
        if batch:
            finish = json.loads(lib.finish_stage2_material_cook())
            if finish.get('status') != 'COMPILATION_DRAINED':
                errors.append(dict(owner='UE_SHADER_COMPILER', reason='COOK_FINISH_FAILED', actual=finish))
            for path, asset in batch:
                try:
                    row = json.loads(lib.observe_stage2_material_cook(asset))
                    target = out / 'materials' / (hashlib.sha256(path.encode()).hexdigest()[:32] + '.json')
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(json.dumps(row, separators=(',', ':')))
                    counts['materials'] += 1
                    if row.get('status') == 'COOK_FINISHED_OWNER_CLEARED': counts['cooked'] += 1
                    else: errors.append(dict(owner=path, reason='COOK_NOT_LOADED', actual=row.get('status')))
                except Exception as exc:
                    errors.append(dict(owner=path, reason='COOK_OBSERVE_EXCEPTION', type=type(exc).__name__, detail=str(exc)[:240]))
        print('SOLUM_STAGE2_COOK ' + str(counts['materials']) + '/' + str(counts['targets']), flush=True)

# ShaderCompiler's own debug outputs are only evidence if they actually exist.
# Keep a bounded inventory; do not silently label an absent dump as selected HLSL.
debug_root = Path(unreal.Paths.project_saved_dir()) / 'ShaderDebugInfo'
debug_rows = []
copied_bytes = 0
copied_hashes = set()
if debug_root.is_dir():
    for path in sorted(debug_root.rglob('*')):
        if not path.is_file(): continue
        relative = str(path.relative_to(debug_root))
        size = path.stat().st_size
        row = dict(relative=relative, bytes=size)
        if path.suffix.lower() in ('.usf', '.ush', '.txt') and size <= 3 * 1024 * 1024 and copied_bytes + size <= 96 * 1024 * 1024:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            row['sha256'] = digest
            if digest not in copied_hashes:
                target = out / 'shader_debug' / (digest + path.suffix.lower())
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
                copied_hashes.add(digest)
                copied_bytes += size
                row['retained'] = str(target.relative_to(out))
        debug_rows.append(row)
counts['debug_files'] = len(debug_rows)
(out / 'shader_debug_inventory.json').write_text(json.dumps(dict(root='PROJECT_SAVED_DIR/ShaderDebugInfo', files=debug_rows[:5000], total=len(debug_rows), retained_unique=len(copied_hashes), retained_bytes=copied_bytes), separators=(',', ':')))
index = dict(schema='SOLUM_UE51_STAGE2_MATERIAL_COOK_V1', engine_version=unreal.SystemLibrary.get_engine_version(),
             input_archive_sha256=manifest['archive_sha256'], original_assets_resaved=False,
             targets=TARGETS, prepare=prepare, counts=counts, errors=errors,
             limit='Canonical owner-managed cook completion only; shader debug inventory is not full HLSL or material visual parity')
(out / 'stage2_material_cook_index.json').write_text(json.dumps(index, indent=2))
print('SOLUM_MATERIAL_COOK_COMPLETE ' + json.dumps(dict(counts=counts, errors=len(errors))), flush=True)
'''


def selected_targets():
    data = json.loads(prior.REQUIREMENTS.read_text())
    materials = sorted({chain[0]['path'] for effect in data['effects']
                        for contract in effect['renderer_resource_requirements']
                        for chain in contract['material_parent_chains'] if chain})
    if len(materials) != 126:
        raise ValueError('ACTIVE_MATERIAL_SET_CHANGED')
    return {'materials': materials, 'vector_fields': []}


def selected_variant_targets():
    targets = selected_targets()
    data = json.loads(prior.REQUIREMENTS.read_text())
    index = json.loads((prior.BASE / 'index.json').read_text())
    meshes = set()
    resources = {path for effect in data['effects']
                 for contract in effect['renderer_resource_requirements'] for path in contract['resources']}
    packages = {}
    for path in sorted(resources):
        package = path.split('.', 1)[0]
        exported = index['packages'].get(package)
        if not exported or exported.get('status') != 'EXPORTED':
            raise ValueError('VARIANT_RESOURCE_PACKAGE_NOT_EXPORTED:' + package)
        if package not in packages:
            cached = prior.read_cached(prior.CACHE / exported['file'])
            packages[package] = cached['objects']
        matches = [obj for obj in packages[package] if obj['path'] == path]
        if len(matches) != 1:
            raise ValueError('VARIANT_RESOURCE_OBJECT_NOT_UNIQUE:' + path)
        if matches[0]['class'] == '/Script/Engine.StaticMesh':
            meshes.add(path)
    targets['meshes'] = sorted(meshes)
    return targets


def bundle(*, variant=False):
    old = prior.HEADER, prior.CPP, prior.EDITOR_TEMPLATE, prior.selected_targets
    try:
        if variant:
            import ue_stage2_material_variant_capture as capture
            header, cpp, editor = capture.HEADER, capture.CPP, capture.EDITOR
        else:
            header, cpp, editor = HEADER, CPP, EDITOR
        prior.HEADER, prior.CPP, prior.EDITOR_TEMPLATE, prior.selected_targets = (
            header, cpp, editor, selected_variant_targets if variant else selected_targets)
        source, receipt = prior.bundle()
    finally:
        prior.HEADER, prior.CPP, prior.EDITOR_TEMPLATE, prior.selected_targets = old
    name = 'variant' if variant else 'cook'
    replacements = {
        "if index['counts']['targets'] != 131:": "if index['counts']['targets'] != 126:",
        'stage2_material_field_index.json': 'stage2_material_' + name + '_index.json',
        'stage2_material_field_supplement.tar.gz': 'stage2_material_' + name + '_supplement.tar.gz',
        'stage2_material_field_execution_receipt.json': 'stage2_material_' + name + '_execution_receipt.json',
    }
    for before, after in replacements.items():
        if before not in source:
            raise ValueError('MATERIAL_COOK_BUNDLE_ANCHOR_MISSING:' + before)
        source = source.replace(before, after)
    dependency = '"Niagara", "NiagaraEditor", "UnrealEd"'
    if source.count(dependency) != 1:
        raise ValueError('TARGET_PLATFORM_MODULE_DEPENDENCY_ANCHOR_CHANGED')
    modules = '"Niagara", "NiagaraEditor", "UnrealEd", "TargetPlatform"'
    if variant:
        modules += ', "RenderCore", "RHI"'
    source = source.replace(dependency, modules)
    compile(source, 'ue_stage2_material_cook_bundle', 'exec')
    plugin = ast.literal_eval(source.split('\n', 1)[0].split(' = ', 1)[1])
    receipt['schema'] = 'SOLUM_STAGE2_MATERIAL_COOK_SUBMISSION_V1'
    receipt['source_sha256'] = hashlib.sha256(source.encode()).hexdigest()
    receipt['plugin_sha256'] = {name: hashlib.sha256(body.encode()).hexdigest()
                                for name, body in plugin.items()}
    targets = selected_variant_targets() if variant else selected_targets()
    receipt['targets_sha256'] = hashlib.sha256(json.dumps(targets, sort_keys=True).encode()).hexdigest()
    receipt['approval'] = 'USER_20260928_CONTINUE_ONE_NARROW_MATERIAL_COOK_JOB'
    receipt['scope'] = {'active_materials': 126, 'systems_reexported': 0, 'graphs_reexported': 0}
    if variant:
        receipt['schema'] = 'SOLUM_STAGE2_MATERIAL_VARIANT_SUBMISSION_V1'
        receipt['approval'] = 'MASTER_CONTRACT_STANDING_TARGETED_ACQUISITION_REQUIRES_PREFLIGHT'
        receipt['source_capture_byte_limit'] = 64 * 1024 * 1024
        receipt['proof_credit'] = 0
        receipt['scope']['mesh_section_snapshots'] = len(targets['meshes'])
    return source, receipt


SHADER_DEBUG_EDITOR = r'''
# OutputHash is emitted by UE ShaderCompiler for a successful concrete job.
# It is not interchangeable with VF/type candidate keys or a source SHA256.
debug_root = Path(unreal.Paths.project_saved_dir()) / 'ShaderDebugInfo'
shader_ids = {}
for path in sorted((out / 'materials').glob('*.json')):
    material = json.loads(path.read_text())
    for shader in material.get('shaders', []):
        shader_ids.setdefault(shader['output_hash'].upper(), []).append(dict(
            material=material['path'], shader=shader))
prior_join_path = out / 'selected_shader_debug_output_join.json'
prior_join = json.loads(prior_join_path.read_text()) if prior_join_path.is_file() else {}
joins = []
retained = prior_join.get('retained_bytes', 0)
if debug_root.is_dir():
    for hash_path in sorted(debug_root.rglob('OutputHash.txt')):
        if hash_path.stat().st_size > 256:
            continue
        output_hash = hash_path.read_text().strip().upper()
        if output_hash not in shader_ids:
            continue
        files = []
        for path in sorted(hash_path.parent.iterdir()):
            if not path.is_file() or path.suffix.lower() not in ('.usf', '.ush', '.txt', '.json'):
                continue
            size = path.stat().st_size
            if size > 3 * 1024 * 1024:
                files.append(dict(relative=str(path.relative_to(debug_root)), status='BUDGET_REJECTED', bytes=size))
                continue
            raw = path.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            target = out / 'shader_debug_by_output' / (digest + path.suffix.lower())
            target.parent.mkdir(exist_ok=True)
            if not target.exists() and retained + size > 64 * 1024 * 1024:
                files.append(dict(relative=str(path.relative_to(debug_root)), status='BUDGET_REJECTED', bytes=size))
                continue
            if not target.exists():
                target.write_bytes(raw)
                retained += size
            files.append(dict(relative=str(path.relative_to(debug_root)), retained=str(target.relative_to(out)),
                              sha256=digest, bytes=size))
        joins.append(dict(output_hash=output_hash, matched_shader_identities=shader_ids[output_hash], files=files,
                          status='OUTPUT_HASH_JOIN_REQUIRES_SOURCE_AND_VARIANT_VALIDATION'))
# Native debug directories use BASE material friendly name, not MI identity.
# Preserve each material's successful compiler artifacts before the next variant
# can overwrite that directory. Refresh identity lists against all captured rows.
by_artifact = {}
for row in prior_join.get('joins', []) + joins:
    output_hash = row['output_hash']
    if output_hash not in shader_ids:
        continue
    key = (output_hash, tuple(sorted(f.get('sha256', '') for f in row['files'])))
    by_artifact[key] = dict(row, matched_shader_identities=shader_ids[output_hash])
joins = list(by_artifact.values())
captured = {row['output_hash'] for row in joins}
receipt = dict(schema='SOLUM_SELECTED_SHADER_DEBUG_OUTPUT_JOIN_V1', proof_credit=0,
               debug_root='PROJECT_SAVED_DIR/ShaderDebugInfo', joins=joins, retained_bytes=retained,
               missing_output_hashes=sorted(set(shader_ids)-captured),
               limit='Compiled-output identity join is evidence, NOT runtime shader selection or pixel equivalence')
(out / 'selected_shader_debug_output_join.json').write_text(json.dumps(receipt, separators=(',', ':')))
'''


def shader_debug_bundle(effect_path=None, *, effect_prefix=None, material_path=None, mesh_path=None):
    """One exact effect or version-bound asset batch; no graphs/mesh re-export."""
    data = json.loads(prior.REQUIREMENTS.read_text())
    if sum(map(bool,(effect_path,effect_prefix,material_path))) != 1:
        raise ValueError('SHADER_DEBUG_EXACTLY_ONE_SELECTOR_REQUIRED')
    if effect_prefix and (not effect_prefix.startswith('/Game/') or not effect_prefix.endswith('/')):
        raise ValueError('SHADER_DEBUG_PREFIX_INVALID')
    if material_path:
        if not mesh_path:
            raise ValueError('SHADER_DEBUG_INHERITED_MATERIAL_MESH_REQUIRED')
        matches = [e for e in data['effects'] if any(mesh_path in r['resources']
                   for r in e['renderer_resource_requirements'])]
    else:
        if mesh_path:
            raise ValueError('SHADER_DEBUG_MESH_REQUIRES_MATERIAL_SELECTOR')
        matches = [e for e in data['effects'] if (e['asset_path'] == effect_path if effect_path
                   else e['asset_path'].startswith(effect_prefix))]
    if not matches or (effect_path and len(matches) != 1):
        raise ValueError('SHADER_DEBUG_EFFECT_NOT_IN_SAVED_SCOPE')
    if any(e['saved_engine'] != '5.1.1-23901901 ++UE5+Release-5.1' for e in matches):
        raise ValueError('SHADER_DEBUG_SOURCE_VERSION_BOUNDARY')
    targets = {'materials': sorted({chain[0]['path']
        for effect in matches for renderer in effect['renderer_resource_requirements']
        for chain in renderer['material_parent_chains'] if chain}), 'vector_fields': [], 'meshes': []}
    if material_path:
        from ue_stage2_shader_debug_batch_validation import inherited_mesh_material_diagnostic
        index = json.loads((prior.BASE/'index.json').read_text())
        documents = {}
        for path in (material_path,mesh_path):
            route = index['packages'].get(path.split('.',1)[0])
            if not route or route.get('status') != 'EXPORTED':
                raise ValueError('SHADER_DEBUG_EXACT_RESOURCE_NOT_EXPORTED:'+path)
            documents[path] = prior.read_cached(prior.CACHE/route['file'])
        material_objects = [o for o in documents[material_path]['objects'] if o['path']==material_path
                            and o['class'] in ('/Script/Engine.Material','/Script/Engine.MaterialInstanceConstant')]
        if len(material_objects)!=1:
            raise ValueError('SHADER_DEBUG_EXACT_MATERIAL_CLASS_CHANGED')
        slots = [r for e in matches for r in inherited_mesh_material_diagnostic(
                     e,{mesh_path:documents[mesh_path]},set()) if r['material']==material_path]
        if not slots:
            raise ValueError('SHADER_DEBUG_INHERITED_SLOT_MATERIAL_MISMATCH')
        targets = {'materials':[material_path],'meshes':[mesh_path],'vector_fields':[]}
    if not targets['materials'] or len(targets['materials']) > (64 if effect_prefix else 16):
        raise ValueError('SHADER_DEBUG_MATERIAL_SCOPE_UNBOUNDED')
    import ue_stage2_material_variant_capture as capture
    old_targets, old_cpp, old_editor = selected_variant_targets, capture.CPP, capture.EDITOR
    try:
        globals()['selected_variant_targets'] = lambda: targets
        capture.CPP = capture.CPP.replace('#include "Materials/Material.h"',
            '#include "Materials/Material.h"\n#include "HAL/IConsoleManager.h"', 1)
        anchor = '    TStrongObjectPtr<UMaterialInterface> KeepInterface(Interface);'
        if capture.CPP.count(anchor) != 1:
            raise ValueError('SHADER_DEBUG_NATIVE_ANCHOR_CHANGED')
        capture.CPP = capture.CPP.replace(anchor, '''
    if (IConsoleVariable* Dump = IConsoleManager::Get().FindConsoleVariable(TEXT("r.DumpShaderDebugInfo")))
    {
        Dump->Set(1, ECVF_SetByCode);
        Out->SetBoolField(TEXT("shader_debug_requested"), true);
    }
    else { Out->SetBoolField(TEXT("shader_debug_requested"), false); }
''' + anchor, 1)
        debug_collector = (SHADER_DEBUG_EDITOR.replace('64 * 1024 * 1024', '256 * 1024 * 1024')
                           if effect_prefix else SHADER_DEBUG_EDITOR)
        capture_anchor = "        counts['materials'] += 1"
        if capture.EDITOR.count(capture_anchor) != 1:
            raise ValueError('SHADER_DEBUG_PER_MATERIAL_ANCHOR_CHANGED')
        capture.EDITOR = capture.EDITOR.replace(capture_anchor,
            '        exec(' + repr(debug_collector) +
            ", {'Path': Path, 'json': json, 'hashlib': hashlib, 'unreal': unreal, 'out': out})\n" + capture_anchor, 1)
        capture.EDITOR += debug_collector
        source, receipt = bundle(variant=True)
    finally:
        globals()['selected_variant_targets'], capture.CPP, capture.EDITOR = old_targets, old_cpp, old_editor
    source = source.replace("if index['counts']['targets'] != 126:",
                            "if index['counts']['targets'] != " + str(len(targets['materials'])) + ":")
    source = source.replace('stage2_material_variant_', 'stage2_material_shader_debug_')
    compile(source, 'selected_shader_debug_bundle', 'exec')
    plugin = ast.literal_eval(source.split('\n', 1)[0].split(' = ', 1)[1])
    receipt.update(schema='SOLUM_SELECTED_SHADER_DEBUG_SUBMISSION_V1', effect_path=effect_path,
        source_sha256=hashlib.sha256(source.encode()).hexdigest(),
        plugin_sha256={p:hashlib.sha256(body.encode()).hexdigest() for p,body in plugin.items()},
        targets_sha256=hashlib.sha256(json.dumps(targets, sort_keys=True).encode()).hexdigest())
    receipt['scope'].update(active_materials=len(targets['materials']), mesh_section_snapshots=len(targets['meshes']))
    if material_path:
        receipt.update(material_path=material_path,mesh_path=mesh_path,inherited_source_slots=slots,
                       approval='USER_20261001_ONE_EXACT_INHERITED_MATERIAL_KAGGLE_JOB_THEN_STOP')
    if effect_prefix:
        receipt.update(effect_prefix=effect_prefix, effect_paths=sorted(e['asset_path'] for e in matches),
                       debug_capture_byte_limit=256 * 1024 * 1024)
        receipt['scope']['selected_effects'] = len(matches)
    return source, receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--variant', action='store_true', help='Acquisition-owned native variant, not legacy cook completion')
    parser.add_argument('--prepare-only', action='store_true', help='Generate and validate the bundle without cloud submission')
    parser.add_argument('--shader-debug-effect', help='Bounded source-selected material shader OutputHash debug acquisition')
    parser.add_argument('--shader-debug-prefix', help='One exact-version batch of selected material shader dependencies')
    parser.add_argument('--shader-debug-material', help='One exact inherited source-slot material, not all-effect acquisition')
    parser.add_argument('--shader-debug-mesh', help='Source mesh owning the inherited material slot; one native section snapshot')
    parser.add_argument('--shader-debug-recovery', action='store_true', help='Separate receipt/job for source-directory overwrite recovery; preserves prior acquisition')
    args = parser.parse_args()
    if sum(map(bool,(args.shader_debug_effect,args.shader_debug_prefix,args.shader_debug_material)))>1:
        parser.error('select exact effect OR prefix OR inherited material')
    if bool(args.shader_debug_mesh)!=bool(args.shader_debug_material):
        parser.error('inherited material requires exactly one source mesh')
    if args.shader_debug_recovery and not args.shader_debug_prefix:
        parser.error('recovery requires the bounded exact-version prefix batch')
    debug = bool(args.shader_debug_effect or args.shader_debug_prefix or args.shader_debug_material)
    source, receipt = shader_debug_bundle(args.shader_debug_effect, effect_prefix=args.shader_debug_prefix,
        material_path=args.shader_debug_material,mesh_path=args.shader_debug_mesh) if debug else bundle(variant=args.variant)
    if receipt['original_export_sha256'] != 'ba47fc0bdb66b92a4f6e9d61f4996bec7334c392278c8bebca7d916d6861f613':
        raise ValueError('ORIGINAL_EXPORT_IDENTITY_CHANGED')
    name = ('shader_debug_batch_' + hashlib.sha256(args.shader_debug_prefix.encode()).hexdigest()[:12]
            if args.shader_debug_prefix else 'shader_debug' if debug else 'variant' if args.variant else 'cook')
    if args.shader_debug_material:
        name='shader_debug_material_'+hashlib.sha256(args.shader_debug_material.encode()).hexdigest()[:12]
    if args.shader_debug_recovery:
        name += '_directory_recovery_v1'
        receipt['recovery_reason']='BASE_MATERIAL_DEBUG_DIRECTORY_OVERWRITE; snapshot after each material; not full re-export'
    receipt_path = prior.RUNTIME / ('ue_stage2_material_' + name + '_submission_receipt.json')
    if args.prepare_only:
        (prior.RUNTIME / ('ue_stage2_material_' + name + '_prepared.py')).write_text(source)
        (prior.RUNTIME / ('ue_stage2_material_' + name + '_preflight.json')).write_text(json.dumps(receipt, indent=2))
        print(json.dumps({'status': 'OFFLINE_BUNDLE_PREPARED', 'scope': receipt['scope'],
                          'source_sha256': receipt['source_sha256'], 'native_build': 'NOT_TESTED'}))
        return
    if (args.variant or debug) and receipt_path.is_file():
        previous = json.loads(receipt_path.read_text())
        if previous.get('remote', {}).get('versionNumber'):
            raise ValueError('VARIANT_JOB_ALREADY_SUBMITTED_CHECK_EXISTING_RECEIPT')
    body = dict(slug='illuman8/solum-batch-selected-shader-debug-v1' if args.shader_debug_prefix else 'illuman8/solum-selected-shader-debug-v1' if debug else 'illuman8/solum-vfx50-stage2-material-variant-v1' if args.variant else SLUG,
                newTitle='SOLUM Warrior batch material shader debug' if args.shader_debug_prefix else 'SOLUM selected material shader debug' if debug else VARIANT_TITLE if args.variant else TITLE,
                text=source, language='python', kernelType='script',
                isPrivate=True, enableInternet=False, enableGpu=False,
                datasetDataSources=['illuman8/solum-ue511-editor-chunks-private',
                                    'illuman8/solum-vfx50-native-inputs-20260927',
                                    'illuman8/solum-vfx50-map-supplement-20260927'],
                kernelDataSources=['illuman8/solum-vfx50-native-export-repair/1'])
    if args.shader_debug_recovery:
        body.update(slug='illuman8/solum-warrior-shader-directory-recovery-v1',newTitle='SOLUM Warrior shader directory recovery')
    if args.shader_debug_material:
        body.update(slug='illuman8/solum-exact-material-debug-'+hashlib.sha256(args.shader_debug_material.encode()).hexdigest()[:12],
                    newTitle='SOLUM exact inherited material shader debug')
    request = urllib.request.Request('https://www.kaggle.com/api/v1/kernels/push',
                                     data=json.dumps(body).encode(), method='POST',
                                     headers={'Authorization': 'Bearer ' + prior.TOKEN.read_text().strip(),
                                              'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.load(response)
    except urllib.error.HTTPError as error:
        print(json.dumps({'submission_http_status': error.code,
                          'submission_error': error.read(512).decode('utf-8', 'replace')}))
        raise SystemExit(2) from None
    safe = {key: result.get(key) for key in ('versionNumber', 'error', 'errorMessage', 'ref') if key in result}
    receipt['remote'] = safe
    receipt_path.write_text(json.dumps(receipt, indent=2))
    print(json.dumps({'response': safe, 'scope': receipt['scope']}))
    if not result.get('versionNumber') or result.get('error'):
        raise SystemExit(2)


if __name__ == '__main__':
    main()
