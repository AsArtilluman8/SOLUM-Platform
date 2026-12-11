"""Native acquisition fragment for the existing Editor truth plugin.

This owns an explicit SM5/High compile variant, not UMaterial's private cook
cache. Its receipts are acquisition evidence only, never Stage 2 proof credit.
"""

HEADER = '''
    UFUNCTION(BlueprintCallable, Category="Solum|NiagaraTruth")
    static FString CaptureStage2MaterialVariant(UObject* Object);
    UFUNCTION(BlueprintCallable, Category="Solum|NiagaraTruth")
    static FString CaptureStage2MeshSections(UObject* Object);
'''

CPP = r'''
#include "Materials/Material.h"
#include "Materials/MaterialInstance.h"
#include "MaterialShared.h"
#include "Shader.h"
#include "VertexFactory.h"
#include "ShaderCompiler.h"
#include "RenderingThread.h"
#include "UObject/StrongObjectPtr.h"
#include "Engine/StaticMesh.h"
#include "StaticMeshResources.h"
#include "Interfaces/ITargetPlatform.h"
#include "Interfaces/ITargetPlatformManagerModule.h"

class FSolumAcquisitionMaterialResource final : public FMaterialResource
{
public:
    virtual void SetupExtaCompilationSettings(const EShaderPlatform Platform,
        FExtraShaderCompilerSettings& Settings) const override
    {
        FMaterialResource::SetupExtaCompilationSettings(Platform, Settings);
        Settings.bExtractShaderSource = true;
    }
};

FString USolumNiagaraTruthLibrary::CaptureStage2MeshSections(UObject* Object)
{
    auto Out = MakeShared<FJsonObject>();
    Out->SetStringField(TEXT("schema"), TEXT("SOLUM_NATIVE_MESH_SECTIONS_V1"));
    Out->SetStringField(TEXT("path"), GetPathNameSafe(Object));
    Out->SetNumberField(TEXT("proof_credit"), 0);
    UStaticMesh* Mesh = Cast<UStaticMesh>(Object);
    if (!Mesh || !IsInGameThread())
    {
        Out->SetStringField(TEXT("status"), TEXT("MESH_CAPTURE_PRECONDITION_FAILED"));
        return SerializeTruth(Out);
    }
    TStrongObjectPtr<UStaticMesh> KeepMesh(Mesh);
    const FStaticMeshRenderData* Data = Mesh->GetRenderData();
    if (!Data)
    {
        Out->SetStringField(TEXT("status"), TEXT("MESH_RENDER_DATA_MISSING"));
        return SerializeTruth(Out);
    }
    Out->SetBoolField(TEXT("rhi_initialized"), Data->IsInitialized());
    Out->SetBoolField(TEXT("ready_for_streaming"), Data->bReadyForStreaming);
    TArray<TSharedPtr<FJsonValue>> Slots;
    for (const FStaticMaterial& Material : Mesh->GetStaticMaterials())
    {
        auto Slot = MakeShared<FJsonObject>();
        Slot->SetStringField(TEXT("material"), GetPathNameSafe(Material.MaterialInterface));
        Slot->SetStringField(TEXT("slot_name"), Material.MaterialSlotName.ToString());
        Slot->SetStringField(TEXT("imported_slot_name"), Material.ImportedMaterialSlotName.ToString());
        Slots.Add(MakeShared<FJsonValueObject>(Slot));
    }
    Out->SetArrayField(TEXT("static_material_slots"), Slots);
    TArray<TSharedPtr<FJsonValue>> Lods;
    for (int32 Index = 0; Index < Data->LODResources.Num(); Index++)
    {
        auto Lod = MakeShared<FJsonObject>();
        Lod->SetNumberField(TEXT("lod"), Index);
        TArray<TSharedPtr<FJsonValue>> Sections;
        for (const FStaticMeshSection& Section : Data->LODResources[Index].Sections)
        {
            auto Row = MakeShared<FJsonObject>();
            Row->SetNumberField(TEXT("material_index"), Section.MaterialIndex);
            Row->SetBoolField(TEXT("material_index_valid"), Slots.IsValidIndex(Section.MaterialIndex));
            Row->SetNumberField(TEXT("first_index"), Section.FirstIndex);
            Row->SetNumberField(TEXT("triangles"), Section.NumTriangles);
            Row->SetNumberField(TEXT("min_vertex"), Section.MinVertexIndex);
            Row->SetNumberField(TEXT("max_vertex"), Section.MaxVertexIndex);
            Sections.Add(MakeShared<FJsonValueObject>(Row));
        }
        Lod->SetArrayField(TEXT("sections"), Sections);
        Lods.Add(MakeShared<FJsonValueObject>(Lod));
    }
    Out->SetArrayField(TEXT("lods"), Lods);
    Out->SetStringField(TEXT("status"), Lods.IsEmpty() ? TEXT("MESH_RENDER_LODS_EMPTY") : TEXT("NATIVE_MESH_SECTIONS_CAPTURED"));
    Out->SetStringField(TEXT("limit"), TEXT("Editor native RenderData snapshot; NOT target-device cooked/RHI parity"));
    return SerializeTruth(Out);
}

FString USolumNiagaraTruthLibrary::CaptureStage2MaterialVariant(UObject* Object)
{
    auto Out = MakeShared<FJsonObject>();
    Out->SetStringField(TEXT("schema"), TEXT("SOLUM_MATERIAL_VARIANT_CAPTURE_V1"));
    Out->SetStringField(TEXT("path"), GetPathNameSafe(Object));
    Out->SetStringField(TEXT("owner"), TEXT("ACQUISITION_OWNED_NATIVE_VARIANT"));
    Out->SetStringField(TEXT("feature_level"), TEXT("SM5"));
    Out->SetStringField(TEXT("quality_level"), TEXT("High"));
    Out->SetStringField(TEXT("platform"), TEXT("SP_VULKAN_SM5"));
    Out->SetNumberField(TEXT("proof_credit"), 0);
    Out->SetStringField(TEXT("source_identity_limit"),
        TEXT("VF/type candidate, NOT per-permutation source authority"));
    UMaterialInterface* Interface = Cast<UMaterialInterface>(Object);
    ITargetPlatform* Platform = GetTargetPlatformManagerRef().FindTargetPlatform(TEXT("Linux"));
    if (!IsInGameThread() || !Interface || !Platform || !GShaderCompilingManager)
    {
        Out->SetStringField(TEXT("status"), TEXT("VARIANT_PRECONDITION_FAILED"));
        return SerializeTruth(Out);
    }
    TStrongObjectPtr<UMaterialInterface> KeepInterface(Interface);
    UMaterial* Base = Interface->GetBaseMaterial();
    TStrongObjectPtr<UMaterial> KeepBase(Base);
    UMaterialInterface* Cursor = Interface;
    UMaterialInstance* StaticOwner = nullptr;
    TSet<UMaterialInterface*> Seen;
    while (UMaterialInstance* Instance = Cast<UMaterialInstance>(Cursor))
    {
        if (Seen.Contains(Instance))
        {
            Out->SetStringField(TEXT("status"), TEXT("MATERIAL_PARENT_CYCLE"));
            return SerializeTruth(Out);
        }
        Seen.Add(Instance);
        if (Instance->bHasStaticPermutationResource) { StaticOwner = Instance; break; }
        Cursor = Instance->Parent.Get();
    }
    if (!Base || (!StaticOwner && Cursor != Base))
    {
        Out->SetStringField(TEXT("status"), TEXT("STATIC_OWNER_NOT_RESOLVED"));
        return SerializeTruth(Out);
    }
    TStrongObjectPtr<UMaterialInstance> KeepStaticOwner(StaticOwner);
    Out->SetStringField(TEXT("base_material"), Base->GetPathName());
    Out->SetStringField(TEXT("static_owner"), StaticOwner ? StaticOwner->GetPathName() : Base->GetPathName());
    FSolumAcquisitionMaterialResource* Resource = new FSolumAcquisitionMaterialResource();
    Resource->SetMaterial(Base, StaticOwner, ERHIFeatureLevel::SM5, EMaterialQualityLevel::High);
    Resource->BeginCacheShaders(SP_VULKAN_SM5, EMaterialShaderPrecompileMode::Background, Platform);
    const bool CacheFinished = Resource->FinishCacheShaders();
    GShaderCompilingManager->FinishAllCompilation();
    const FMaterialShaderMap* Map = Resource->GetGameThreadShaderMap();
    TMap<FShaderId, TShaderRef<FShader>> Shaders;
    if (Map && Map->IsCompilationFinalized() && Map->CompiledSuccessfully()) { Map->GetShaderList(Shaders); }
    Out->SetBoolField(TEXT("cache_finished"), CacheFinished);
    Out->SetBoolField(TEXT("map_present"), Map != nullptr);
    Out->SetBoolField(TEXT("map_finalized"), Map && Map->IsCompilationFinalized());
    Out->SetBoolField(TEXT("map_successful"), Map && Map->CompiledSuccessfully());
    Out->SetNumberField(TEXT("shader_count"), Shaders.Num());
    if (Map)
    {
        FSHAHash MaterialHash;
        Map->GetShaderMapId().GetMaterialHash(MaterialHash);
        Out->SetStringField(TEXT("material_hash"), MaterialHash.ToString());
    }
    TArray<TSharedPtr<FJsonValue>> Rows;
    TMap<FString, int32> CandidateMultiplicity;
    for (const auto& Entry : Shaders)
    {
        const FShaderId& Id = Entry.Key;
        const FString Key = FString(Id.VFType ? Id.VFType->GetName() : TEXT("None"))
            + TEXT("/") + Id.Type->GetName();
        CandidateMultiplicity.FindOrAdd(Key)++;
    }
    int64 RetainedCharacters = 0;
    int32 DroppedSources = 0;
    TSet<FString> CapturedCandidates;
    for (const auto& Entry : Shaders)
    {
        const FShaderId& Id = Entry.Key;
        auto Row = MakeShared<FJsonObject>();
        const FName VF = Id.VFType ? Id.VFType->GetFName() : NAME_None;
        const FName Type = Id.Type->GetFName();
        const FString Key = FString(Id.VFType ? Id.VFType->GetName() : TEXT("None"))
            + TEXT("/") + Id.Type->GetName();
        Row->SetStringField(TEXT("vertex_factory"), VF.ToString());
        Row->SetStringField(TEXT("shader_type"), Type.ToString());
        Row->SetNumberField(TEXT("permutation_id"), Id.PermutationId);
        Row->SetNumberField(TEXT("shader_platform"), Id.Platform);
        Row->SetStringField(TEXT("shader_pipeline_hash"), FString::Printf(TEXT("%016llx"),
            static_cast<unsigned long long>(Id.ShaderPipelineName.GetHash())));
        Row->SetStringField(TEXT("output_hash"), Entry.Value->GetOutputHash().ToString());
        Row->SetStringField(TEXT("material_shader_map_hash"), Id.MaterialShaderMapHash.ToString());
        Row->SetNumberField(TEXT("vf_type_multiplicity"), CandidateMultiplicity[Key]);
        Row->SetStringField(TEXT("source_candidate_key"), Key);
        const FMemoryImageString* Source = CapturedCandidates.Contains(Key) ? nullptr : Map->GetShaderSource(VF, Type);
        if (CapturedCandidates.Contains(Key))
        {
            Row->SetStringField(TEXT("source_status"), TEXT("SHARED_VF_TYPE_CANDIDATE_REFERENCE"));
        }
        else if (Source)
        {
            CapturedCandidates.Add(Key);
            const FString Text = static_cast<FString>(*Source);
            if (Text.Len() <= 3 * 1024 * 1024 && RetainedCharacters + Text.Len() <= 32 * 1024 * 1024)
            {
                Row->SetStringField(TEXT("source_candidate"), Text);
                RetainedCharacters += Text.Len();
                Row->SetStringField(TEXT("source_status"), CandidateMultiplicity[Key] > 1
                    ? TEXT("AMBIGUOUS_VF_TYPE_CANDIDATE") : TEXT("VF_TYPE_CANDIDATE_NOT_EXACT_PERMUTATION"));
            }
            else { DroppedSources++; Row->SetStringField(TEXT("source_status"), TEXT("SOURCE_CAPTURE_BUDGET_EXCEEDED")); }
        }
        else { Row->SetStringField(TEXT("source_status"), TEXT("SOURCE_CANDIDATE_NOT_FOUND")); }
        Rows.Add(MakeShared<FJsonValueObject>(Row));
    }
    Out->SetArrayField(TEXT("shaders"), Rows);
    Out->SetNumberField(TEXT("dropped_sources"), DroppedSources);
    // Copy everything before releasing native map ownership. DDC may retain no source.
    Shaders.Empty();
    Map = nullptr;
    TArray<FSolumAcquisitionMaterialResource*> Retired;
    Retired.Add(Resource);
    Resource = nullptr;
    FMaterial::DeferredDeleteArray(Retired);
    FlushRenderingCommands();
    Out->SetStringField(TEXT("status"), CacheFinished && Rows.Num() > 0
        ? TEXT("NATIVE_VARIANT_CAPTURED") : TEXT("NATIVE_VARIANT_NO_VALID_SHADERS"));
    return SerializeTruth(Out);
}
'''

EDITOR = r'''
import hashlib, json, os
from pathlib import Path
import unreal
TARGETS = __TARGETS__
out = Path(os.environ['SOLUM_STAGE2_OUTPUT'])
out.mkdir(parents=True, exist_ok=True)
manifest = json.loads(Path(os.environ['SOLUM_UE_INPUT_MANIFEST']).read_text())
prior = json.loads(Path(os.environ['SOLUM_UE_PRIOR_INDEX']).read_text())
if len(manifest['roots']) != 50 or len(prior['roots']) != 50 or manifest['archive_sha256'] != prior['input_archive_sha256']:
    raise RuntimeError('MATERIAL_VARIANT_INPUT_IDENTITY_MISMATCH')
errors = []
counts = dict(targets=len(TARGETS['materials']), captured=0, materials=0, mesh_sections=0,
              retained_source_bytes=0, dropped_sources=0)
source_limit = 64 * 1024 * 1024
source_dir = out / 'source_candidates'
source_dir.mkdir()
for path in TARGETS['materials']:
    try:
        asset = unreal.load_object(None, path)
        row = json.loads(unreal.SolumNiagaraTruthLibrary.capture_stage2_material_variant(asset))
        if row.get('path') != path:
            raise RuntimeError('MATERIAL_VARIANT_RETURNED_OWNER_MISMATCH')
        for shader in row.get('shaders', []):
            text = shader.pop('source_candidate', None)
            if text is None:
                continue
            payload = text.encode('utf-8')
            digest = hashlib.sha256(payload).hexdigest()
            target = source_dir / (digest + '.hlsl')
            if not target.is_file() and counts['retained_source_bytes'] + len(payload) > source_limit:
                shader['source_status'] = 'GLOBAL_SOURCE_CAPTURE_BUDGET_EXCEEDED'
                shader['unretained_candidate_sha256'] = digest
                counts['dropped_sources'] += 1
                continue
            if not target.is_file():
                target.write_bytes(payload)
                counts['retained_source_bytes'] += len(payload)
            shader['source_candidate_file'] = str(target.relative_to(out))
            shader['source_candidate_sha256'] = digest
            shader['source_candidate_bytes'] = len(payload)
        target = out / 'materials' / (hashlib.sha256(path.encode()).hexdigest()[:32] + '.json')
        target.parent.mkdir(exist_ok=True)
        target.write_text(json.dumps(row, separators=(',', ':')))
        counts['materials'] += 1
        if (row.get('status') == 'NATIVE_VARIANT_CAPTURED'
                and all(row.get(key) is True for key in ('cache_finished', 'map_present', 'map_finalized', 'map_successful'))
                and row.get('shader_count', 0) == len(row.get('shaders', [])) and row.get('shader_count', 0) > 0):
            counts['captured'] += 1
        else:
            errors.append(dict(owner=path, reason='NATIVE_VARIANT_NOT_CAPTURED',
                               expected='nonempty finalized successful map', actual=row.get('status'), action='retained failure receipt'))
    except Exception as exc:
        errors.append(dict(owner=path, reason='MATERIAL_VARIANT_EXCEPTION',
                           expected='native map receipt', actual=type(exc).__name__,
                           detail=str(exc)[:240], action='continue independent material'))
    print('SOLUM_MATERIAL_VARIANT ' + str(counts['materials']) + '/' + str(counts['targets']), flush=True)
for path in TARGETS['meshes']:
    try:
        asset = unreal.load_object(None, path)
        row = json.loads(unreal.SolumNiagaraTruthLibrary.capture_stage2_mesh_sections(asset))
        if row.get('path') != path:
            raise RuntimeError('MESH_SECTIONS_RETURNED_OWNER_MISMATCH')
        target = out / 'mesh_sections' / (hashlib.sha256(path.encode()).hexdigest()[:32] + '.json')
        target.parent.mkdir(exist_ok=True)
        target.write_text(json.dumps(row, separators=(',', ':')))
        if row.get('status') == 'NATIVE_MESH_SECTIONS_CAPTURED':
            counts['mesh_sections'] += 1
        else:
            errors.append(dict(owner=path, reason='MESH_SECTIONS_NOT_CAPTURED', actual=row.get('status'),
                               expected='native RenderData LOD sections', action='retain failure receipt'))
    except Exception as exc:
        errors.append(dict(owner=path, reason='MESH_SECTIONS_EXCEPTION', actual=type(exc).__name__,
                           expected='native section receipt', action='continue independent mesh', detail=str(exc)[:240]))
index = dict(schema='SOLUM_MATERIAL_VARIANT_BATCH_V1',
             engine_version=unreal.SystemLibrary.get_engine_version(),
             input_archive_sha256=manifest['archive_sha256'], original_assets_resaved=False,
             targets=TARGETS, counts=counts, errors=errors, source_byte_limit=source_limit,
             proof_credit=0, limit='Explicit SM5/High Vulkan native variant, NOT private cook-cache ownership or exact per-permutation HLSL parity')
(out / 'stage2_material_variant_index.json').write_text(json.dumps(index, indent=2))
'''


def validate_receipt(row):
    """A completed cook flag or an empty native map is never capture success."""
    required = ("cache_finished", "map_present", "map_finalized", "map_successful")
    if row.get("schema") != "SOLUM_MATERIAL_VARIANT_CAPTURE_V1":
        raise ValueError("MATERIAL_VARIANT_SCHEMA_REQUIRED")
    if row.get("owner") != "ACQUISITION_OWNED_NATIVE_VARIANT" or row.get("proof_credit") != 0:
        raise ValueError("MATERIAL_VARIANT_OWNER_OR_CREDIT_INVALID")
    if not all(row.get(key) is True for key in required):
        raise ValueError("MATERIAL_VARIANT_MAP_NOT_READY")
    shaders = row.get("shaders", [])
    if not shaders or row.get("shader_count") != len(shaders):
        raise ValueError("MATERIAL_VARIANT_SHADER_INVENTORY_INVALID")
    seen = set()
    for shader in shaders:
        identity = (shader.get("vertex_factory"), shader.get("shader_type"),
                    shader.get("permutation_id"), shader.get("shader_platform"),
                    shader.get("shader_pipeline_hash"), shader.get("material_shader_map_hash"))
        if identity in seen:
            raise ValueError("MATERIAL_VARIANT_DUPLICATE_SHADER_IDENTITY")
        seen.add(identity)
        if (not isinstance(shader.get("permutation_id"), int)
                or not isinstance(shader.get("shader_platform"), int)
                or not shader.get("shader_type") or not shader.get("vertex_factory")):
            raise ValueError("MATERIAL_VARIANT_SHADER_IDENTITY_INCOMPLETE")
        digest = shader.get("output_hash", "")
        if len(digest) != 40 or any(c not in "0123456789abcdefABCDEF" for c in digest):
            raise ValueError("MATERIAL_VARIANT_OUTPUT_HASH_INVALID")
        for field, length in (("shader_pipeline_hash", 16), ("material_shader_map_hash", 40)):
            digest = shader.get(field, "")
            if len(digest) != length or any(c not in "0123456789abcdefABCDEF" for c in digest):
                raise ValueError("MATERIAL_VARIANT_SHADER_IDENTITY_HASH_INVALID")
        if shader.get("source_status") == "EXACT_PERMUTATION_SOURCE":
            raise ValueError("MATERIAL_VARIANT_SOURCE_AUTHORITY_OVERCLAIM")
    return {"shader_count": len(shaders), "proof_credit": 0,
            "exact_permutation_source": "NOT_CERTIFIED"}


def validate_debug_join(materials, receipt, read_blob):
    """Certify compiler output/source artifact joins, never runtime selection.

    read_blob owns archive/cache access. A shared compiled hash may legitimately
    join multiple material identities; every identity must still be covered.
    """
    import hashlib
    import json
    from pathlib import PurePosixPath
    if (receipt.get('schema') != 'SOLUM_SELECTED_SHADER_DEBUG_OUTPUT_JOIN_V1'
            or receipt.get('proof_credit') != 0 or receipt.get('missing_output_hashes')):
        raise ValueError('DEBUG_JOIN_SCHEMA_OR_COVERAGE_INVALID')
    def identity(material, shader):
        return material, json.dumps(shader, sort_keys=True, separators=(',', ':'))
    expected = set()
    for path, material in materials.items():
        validate_receipt(material)
        if material.get('path') != path:
            raise ValueError('DEBUG_MATERIAL_IDENTITY_CHANGED')
        expected.update(identity(path, shader) for shader in material['shaders'])
    matched = set()
    source_hashes, required_hashes = set(), set()
    budget_rejected_files = 0
    for row in receipt.get('joins', []):
        output_hash = row['output_hash'].upper()
        if len(output_hash) != 40 or any(c not in '0123456789ABCDEF' for c in output_hash):
            raise ValueError('DEBUG_OUTPUT_HASH_INVALID')
        has_hash = has_source = False
        for file in row['files']:
            relative = PurePosixPath(file['relative'])
            if relative.is_absolute() or '..' in relative.parts:
                raise ValueError('DEBUG_FILE_UNSAFE_PATH')
            if file.get('status') == 'BUDGET_REJECTED':
                if ('retained' in file or 'sha256' in file or
                        type(file.get('bytes')) is not int or file['bytes'] <= 0):
                    raise ValueError('DEBUG_BUDGET_REJECTION_INVALID')
                budget_rejected_files += 1
                continue
            if file.get('status') is not None or not file.get('retained'):
                raise ValueError('DEBUG_FILE_RETENTION_STATE_INVALID')
            path = PurePosixPath(file['retained'])
            if path.is_absolute() or '..' in path.parts:
                raise ValueError('DEBUG_FILE_UNSAFE_PATH')
            raw = read_blob(file['retained'])
            if len(raw) != file['bytes'] or hashlib.sha256(raw).hexdigest() != file['sha256']:
                raise ValueError('DEBUG_FILE_HASH_CHANGED')
            if file['relative'].endswith('/OutputHash.txt'):
                if raw.decode().strip().upper() != output_hash:
                    raise ValueError('DEBUG_COMPILER_OUTPUT_HASH_CHANGED')
                has_hash = True
            has_source |= file['relative'].endswith('.usf')
        if not has_hash:
            raise ValueError('DEBUG_COMPILER_SOURCE_OR_HASH_MISSING')
        required_hashes.add(output_hash)
        if has_source:
            source_hashes.add(output_hash)
        if not row['matched_shader_identities']:
            raise ValueError('DEBUG_SHADER_IDENTITY_MISSING')
        for entry in row['matched_shader_identities']:
            key = identity(entry['material'], entry['shader'])
            if key not in expected or entry['shader']['output_hash'].upper() != output_hash:
                raise ValueError('DEBUG_SHADER_IDENTITY_CHANGED')
            matched.add(key)
    # Equivalent compiler output may occur in several debug directories. A
    # budget-rejected source is not evidence, but another retained/verified
    # source with the SAME native output hash is. Never substitute a different
    # hash, erase required identities, or claim rejected bytes were inspected.
    if required_hashes - source_hashes:
        raise ValueError('DEBUG_COMPILER_SOURCE_OR_HASH_MISSING')
    if not expected or matched != expected:
        raise ValueError('DEBUG_NATIVE_SHADER_COVERAGE_MISSING')
    return dict(status='OUTPUT_HASH_SOURCE_JOIN_VALIDATED', materials=len(materials),
        shader_identities=len(matched), debug_directories=len(receipt['joins']),
        source_output_hashes=len(source_hashes), budget_rejected_files=budget_rejected_files,
        proof_credit=0, runtime_shader_selection='NOT_PROVEN', pixel_equivalence='NOT_PROVEN')
