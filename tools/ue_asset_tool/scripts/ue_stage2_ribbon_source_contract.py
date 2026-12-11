#!/usr/bin/env python3
"""Pinned UE5.1.1 selected Ribbon source-owner contract; parent publishes only."""
import hashlib
from pathlib import Path

import ue_stage2_mesh_sprite_class_audit as owner
import ue_stage2_renderer_policy_contract as policy
from ue_stage2_status_ready import publish_version_proof

VERSION, COMMIT = owner.VERSION, owner.COMMIT
CLS = "/Script/Niagara.NiagaraRibbonRendererProperties"
BASE = owner.SOURCE_DIR
FILES = {
    str(BASE / "NiagaraRendererRibbons.cpp"): "5759a0c4a4319c11e1765836a0d10bc85c1e023963193079f66136e3f06cb784",
    str(BASE / "NiagaraRibbonRendererProperties.cpp"): "291cff5185b7a2048eac5b9737452f61de1dac16401535827455959b2a24f8a5",
    str(BASE / "../Public/NiagaraRibbonRendererProperties.h"): "aa821b0cc32495d9ed5aacad8a22223467bcf398aa78f2e46ee670e5ad515b96",
    str(BASE / "../Public/NiagaraRendererRibbons.h"): "bb43ca368f2f31c01bc7d2d29b052dbc7383562be3b42e55f307c0655c69277b",
    str(policy.SHADER_DIR / "NiagaraRibbonVertexFactory.ush"): "3f2c17d99037f1ca83755da0f314506612a3748c19303e425eebb3df785c81bf",
    str(BASE / "NiagaraRenderer.cpp"): owner.FILES["NiagaraRenderer.cpp"],
    str(BASE / "NiagaraRendererProperties.cpp"): policy.EXTRA_SOURCES["NiagaraRendererProperties.cpp"],
    str(BASE / "NiagaraSystem.cpp"): policy.CONFIG_SOURCES["NiagaraSystem.cpp"],
}
BINDINGS = {
    "PositionBinding": "FNiagaraPosition/Position float3→position accessor/layout→current local/world ribbon geometry; CPU position reader mandatory",
    "ColorBinding": "float4 Color layout→shader interpolated endpoint color; missing GPU offset yields(1,1,1,1)",
    "VelocityBinding": "float3 Velocity layout→endpoint interpolation+space transform→ParticleVelocity; approximate previous position subtracts direction*magnitude*view delta",
    "NormalizedAgeBinding": "float NormalizedAge reader/layout; fallback sort key if LinkOrder accessor invalid; smooth UV edge age input independent of sort",
    "RibbonWidthBinding": "float Width reader/layout; shader endpoint interpolation, absent offset width1; valid width AND twist accessors enable twist tessellation branch",
    "RibbonTwistBinding": "float Twist reader/layout; interpolated endpoint angle sincos changes ribbon frame; no radians-to-degrees conversion inserted",
    "RibbonFacingBinding": "float3 Facing layout and offsets only when Custom/CustomSideVector; selected Screen ignores custom facing and uses current view",
    "RibbonIdBinding": "Binding type selects FNiagaraID full-ID accessor vs integer ID accessor. Accessor validity decides grouped ribbons; absent IDs yields single ribbon. IDs sorted for stable ribbon order",
    "RibbonLinkOrderBinding": "float LinkOrder accessor preferred for sorting; missing accessor uses NormalizedAge. Sort ascending by source < comparator; no extra stable tie-breaker inferred",
    "MaterialRandomBinding": "float MaterialRandom layout→shader endpoint interpolation if offset exists; not a new RNG call",
    "RibbonUVDistance": "float DistanceFromStart layout; native shader offset enabled only for TiledFromStartOverRibbonLength. Selected ScaledUsingRibbonSegmentLength does not read it for UV",
    "U0OverrideBinding": "float U0Override layout; offset gated by UV0Settings.bEnablePerParticleUOverride then endpoint interpolation replaces computed U",
    "U1OverrideBinding": "float U1Override layout; offset gated by UV1Settings.bEnablePerParticleUOverride then endpoint interpolation replaces computed U",
    "V0RangeOverrideBinding": "float2 V0Range layout; gated UV0Settings.bEnablePerParticleVRangeOverride. Source V=(1-t*range.x)+(t*range.y), NOT lerp(range.x,range.y,t)",
    "V1RangeOverrideBinding": "float2 V1Range layout; gated UV1Settings.bEnablePerParticleVRangeOverride. Source V=(1-t*range.x)+(t*range.y), NOT lerp(range.x,range.y,t)",
}
for i, name in enumerate(("DynamicMaterialBinding", "DynamicMaterial1Binding", "DynamicMaterial2Binding", "DynamicMaterial3Binding")):
    BINDINGS[name] = "float4 MaterialParam%d layout; validity mask bit%d from SetVariableFromBinding. DYNAMIC_PARAMETERS_MASK shader gate, missing GPU offset(1,1,1,1), else endpoint interpolation; independent of MID attribute binding" % (i, i)
OTHER = {
    "FacingMode": "Selected Screen; current view camera basis used, Facing/PrevFacing offsets -1. Custom alternatives retain own source branch, not silently selected",
    "Material": "GetUsedMaterials prefers valid UMaterialInterface User binding, else current Material; base usage check defaults invalid material to Surface. Actual shader/resource requirement independent",
    "MaterialUserParamBinding": "Typed UMaterialInterface binding; invalid reflected type repaired in editor PostLoad. FindBinding cast result overrides Material only when nonnull",
    "MaterialParameters": "Current material parameter struct; HasAnyBindings executes ProcessMaterialParameterBindings against selected BaseMaterials",
    "MaterialParameterBindings": "Deprecated array migrates into MaterialParameters.AttributeBindings only when nonempty in editor PostLoad, then emptied; current empty array not an extra runtime channel",
    "MaxNumRibbons": "GenerationConfig captures0. GPU allocations: IDs? (max>0?max:MaxAllocatedCount):1. CPU grouping does not apply this as particle/ribbon truncation",
    "WidthSegmentationCount": "Selected1 but raw-current Shape=Tube, TubeSubdivisions3 selects tube branch, which does NOT consume WidthSegmentationCount. Native tube6triangles/longitudinal segment,4slicevertices; slice positions/normal rotated-360*vertex/3, radius.5, V=vertex/3. Other Plane/MultiPlane source branches consume WidthSegmentationCount",
    "MotionVectorSetting": "Selected AutoDetect reads UNiagaraSettings.DefaultRendererMotionVectorSetting; Precise uses previous position/width/facing/twist layout. Otherwise shader current geometry minus velocity*viewDelta; actual global setting/history external",
    "RendererEnabledBinding": "Base IsRendererEnabled: valid param-map binding with present false FNiagaraBool suppresses; missing/invalid/present true does not suppress",
    "SortOrderHint": "NiagaraSystem renderer execution ordering collects Properties.SortOrderHint and sorts renderer indices; unrelated to ribbon point LinkOrder/age sort",
    "bIsEnabled": "Authored renderer selection before native owner route; exactTrue current consumer. Dynamic EnabledBinding remains independent gate",
}
for channel in (0, 1):
    OTHER[f"UV{channel}Settings"] = "Decode actual ExportText context, not constructor defaults. Native direct ExportTextItem_Direct Defaults=null omits numeric zero: absent DistributionMode means ScaledUniformly(0), absent edge modes mean SmoothTransition(0); explicit modes preserved. Nested array initialized-default exports have different omission semantics. CPU Uniform uses segment-index U; length modes use distance U, with source leading/trailing normalized-age offsets. Preserve Scale/Offset/tiling and override bindings. Zero denominator/unknown context rejects; negative finite UV scale remains legal. Constructor ScaledUsingRibbonSegmentLength/Locked is NOT proof of current omitted fields."
    for prop in ("AgeOffsetMode", "Offset", "Scale", "TilingDistance"):
        OTHER[f"UV{channel}{prop}"] = "Editor-only deprecated property. UVRefactor migration runs only for customVersion<RibbonRendererUVRefactor; current post-load UVSettings authoritative. Upgrade uses old Offset/Scale and tilingDistance:0→ScaledUniformly+SmoothTransition, nonzero→TiledOverRibbonLength+Locked+TilingLength. Old AgeOffsetMode is NOT read by UpgradeUVSettings"
PROPERTIES = dict(BINDINGS, **OTHER)


def verify_sources(cache):
    texts = {}
    for filename, expected in FILES.items():
        raw = (cache / filename).read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError("RIBBON_SOURCE_HASH_CHANGED:" + filename)
        texts[Path(filename).name] = raw.decode()
    # Shared typed variable/cache/layout ownership, not a Ribbon-only parallel binder.
    policy.binding_sources(cache)
    required = {
        "NiagaraRibbonRendererProperties.cpp": ("NiagaraVer < FNiagaraCustomVersion::RibbonRendererUVRefactor", "bSortKeyDataSetAccessorIsAge = true;", "RendererLayout.Finalize();", "OutMaterials.Add(MaterialInterface ? MaterialInterface : ToRawPtr(Material));"),
        "NiagaraRendererRibbons.cpp": ("DataToRender->GetNumInstances() > 1", "CPUData.PosData.IsValid() && CPUData.SortKeyReader.IsValid() && CPUData.TotalNumParticles >= 2", "SortKeyReader[A] < SortKeyReader[B]", "const float AvailableLength = TotalLength - (LeadingDistanceOffset + TrailingDistanceOffset);", "PerViewUniformParameters.DeltaSeconds = ViewFamily.Time.GetDeltaWorldTimeSeconds();"),
        "NiagaraRibbonVertexFactory.ush": ("Intermediates.DynamicParameter = float4(1.0f, 1.0f, 1.0f, 1.0f);", "(1 - UnpackParticleVertexTextureV(Input.InterpVtxId) * V0RangeForSegment.x)", "Intermediates.TexCoord.xy = UV0ForSegment * SegmentData.UV0Scale + SegmentData.UV0Offset;"),
        "NiagaraRendererRibbons.h": ("bHasFullRibbonIDs(Properties->RibbonFullIDDataSetAccessor.IsValid())", "bNeedsPreciseMotionVectors(Properties->NeedsPreciseMotionVectors())"),
    }
    for filename, tokens in required.items():
        for token in tokens:
            if token not in texts[filename]:
                raise ValueError("RIBBON_SOURCE_ROUTE_CHANGED:" + filename + ":" + token)


def selected_consumer(data, roots):
    selected = [(e, m, r) for e in data["effects"] if e["saved_engine"] == VERSION
                for m in e["emitters"] if m["enabled"] for r in m["renderers"]
                if r["class"] == CLS and r["source_properties"].get("bIsEnabled") == "True"]
    if len(selected) != 1:
        raise ValueError("RIBBON_SELECTED_SCOPE_CHANGED")
    effect, emitter, renderer = selected[0]
    props = renderer["source_properties"]
    if emitter["sim_target"] != "CPUSim" or set(props) != set(PROPERTIES):
        raise ValueError("RIBBON_SELECTED_PROPERTIES_OR_TARGET_CHANGED")
    entries = [(r["path"], (m, r)) for m in roots[effect["asset_path"]]["emitters"] for r in m["renderers"]]
    lookup = dict(entries)
    if len(entries) != len(lookup) or renderer["path"] not in lookup:
        raise ValueError("RIBBON_RAW_RENDERER_JOIN_CHANGED")
    owner.verify_raw_consumer(effect, emitter, renderer, *lookup[renderer["path"]])
    raw_owner, raw_renderer = lookup[renderer["path"]]
    raw_properties = {p["name"]: p["value_ue_text"] for p in raw_renderer["properties"]}
    supplements = {"Shape": "Tube", "TubeSubdivisions": "3", "DrawDirection": "FrontToBack",
                   "bUseGPUInit": "False", "CurveTension": "0.000000",
                   "TessellationMode": "Automatic", "TessellationFactor": "16",
                   "bUseConstantFactor": "False", "TessellationAngle": "15.000000",
                   "bScreenSpaceTessellation": "True"}
    if (any(raw_properties.get(k) != v for k, v in supplements.items()) or
            props["MotionVectorSetting"] != "AutoDetect"):
        raise ValueError("RIBBON_UNASSESSED_SHAPE_OR_MOTION_BRANCH")
    if props["FacingMode"] != "Screen" or props["WidthSegmentationCount"] != "1" or props["MaxNumRibbons"] != "0":
        raise ValueError("RIBBON_SELECTED_BRANCH_CHANGED")
    for i in (0, 1):
        if props[f"UV{i}Settings"] != "(DistributionMode=ScaledUsingRibbonSegmentLength,LeadingEdgeMode=Locked,TrailingEdgeMode=Locked,TilingLength=100.000000,Offset=(X=0.000000,Y=0.000000),Scale=(X=1.000000,Y=1.000000))":
            raise ValueError("RIBBON_CURRENT_UV_SETTINGS_CHANGED")
    return effect, emitter, renderer, supplements


def uv_locked_segment_reference(distance, total_length):
    """Selected current Locked/scaled-length U only; no arbitrary epsilon repair."""
    return distance / total_length


def v_range_reference(t, low, high):
    return (1 - t * low) + t * high


def uv_migration_reference(current, requires_upgrade, tiling_distance, offset, scale):
    """Fixture requires already-resolved exact custom-version condition, not engine guess."""
    if type(requires_upgrade) is not bool:
        raise ValueError("RIBBON_CUSTOM_VERSION_CONDITION_REQUIRED")
    result = dict(current)
    if not requires_upgrade:
        return result
    result.update(offset=offset, scale=scale)
    if tiling_distance == 0:
        result.update(distribution="ScaledUniformly", leading="SmoothTransition", trailing="SmoothTransition")
    else:
        result.update(distribution="TiledOverRibbonLength", leading="Locked", trailing="Locked", tiling_length=tiling_distance)
    return result


def build_proof(data, cache, roots, raw_refs):
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT or not roots or not raw_refs:
        raise ValueError("RIBBON_PINNED_INPUT_REQUIRED")
    verify_sources(cache)
    effect, emitter, renderer, supplements = selected_consumer(data, roots)
    refs = [str(Path(filename)) + "@" + COMMIT + "#sha256=" + sha for filename, sha in FILES.items()] + list(raw_refs)
    refs += [str(BASE/name)+"@"+COMMIT+"#sha256="+sha for name,sha in policy.EXTRA_SOURCES.items()]
    class_key = "RENDERER_CLASS::" + CLS
    keys = [class_key] + ["RENDERER_PROPERTY::" + CLS + "::" + p for p in PROPERTIES]
    items = data["stage2_active_dependency_worklist"]["items"]
    for key in keys:
        row = items[key]
        selected_effects = set(row["effect_refs"]) & {e["asset_path"] for e in data["effects"] if e["saved_engine"] == VERSION}
        if selected_effects != {effect["asset_path"]}:
            raise ValueError("RIBBON_REQUIREMENT_SCOPE_CHANGED:" + key)
        behavior = ("Construct FNiagaraRendererRibbons, Initialize, capture generation config and current UV settings; generate dynamic CPU/GPU data, create/release slice/index buffers and collect per-view batches" if key == class_key else PROPERTIES[key.rsplit("::", 1)[-1]])
        rule = {
            "inputs": "Exact selected CPUSim Ribbon renderer/current typed properties and compiled dataset/accessors, current scene/view/material. " + behavior,
            "defaults_overrides": "All40 reflected post-load properties joined to exact raw Editor root/emitter/class; current UVSettings authoritative, deprecated UV/material fields only conditional PostLoad migration. CustomVersion and WITH_EDITORONLY_DATA are inputs for reproducing serialized load, not guessed from saved engine",
            "branch": "EnabledBinding false/disallowed cull proxy suppress. CPU requires>1 particles; GPU requires GNiagaraRibbonGpuEnabled. CPU compute init permitted only when platform compute support and CVars allow; otherwise CPU PosData and SortKeyReader must be valid. MaterialUserParamBinding valid UMaterialInterface overrides Material; invalid usage defaults Surface",
            "ordering": "PostLoad→PostLoadBindings→CacheFromCompiledData→RendererLayout.Finalize→construct/captureConfig→Initialize→GenerateDynamicData→GenerateVertexBufferCPU or deferredGPUInit→per-view uniform/index generation→mesh collection. LinkOrder preferred else NormalizedAge ascending; full/simpleID accessor validity groups else single ribbon. Source '<' ties retain unspecified order; short segments below source min-length CVar are skipped",
            "time": "Current simulation data at dynamic generation, at least2points; normalized age sort is not spawn schedule. MotionVector AutoDetect reads settings; approximate path subtracts velocity*ViewFamily delta, precise uses previous bound attributes/transforms. Missing state is not fabricated",
            "units": "Positions/width/tilingLength UE world units; normalized age dimensionless; UV normalized; twist source sincos angle; counts integer; delta seconds",
            "space": "Source UseLocalSpace or cull proxy plus LWC tile/view transform. Screen facing uses current camera; mesh slice displacement scaled by current width. Previous precise geometry uses PreviousLocalToWorld",
            "rng": "No renderer RNG introduced; MaterialRandom attribute interpolates existing values",
            "state": "CPU dynamic data AddReadRef/ReleaseReadRef via base; GPU context owns render buffer. Captured generation/layout/UV config, persistent static slice resources, per-frame index/view resources. Shader consumes interpolated endpoint attributes; recipe lifetime/history belongs to emitter",
            "outputs": "Source-selected ribbon layout/CPU generation or GPU-init route, per-view attributes/UV/material submissions. Full shader material, GPU kernel execution and SOLUM visual parity remain independent requirements",
            "side_effects": "Render resource lifecycle, base dynamic-data ownership, material parameter application, mesh collection; no emitter spawn/integration or world mutation",
            "resource_binding": "Exact root " + effect["asset_path"] + "; renderer " + renderer["path"] + ". Bindings resolve named compiled dataset/host layout under inherited source contracts; DynamicMaterial bit0..3 validmask and compile DYNAMIC_PARAMETERS_MASK govern usage. Material/resource contracts independent",
            "typed_external_inputs": "Compiled dataset offsets/types and accessor validity, actual particle history/positions/age/IDs, Niagara settings precise motion, runtime compute/CVars/counter phase, current/previous view transforms, material usage/bindings/shader resources. Original serialization migration requires exact customVersion; already reflected current values need no guessed migration",
            "selected_properties": renderer["source_properties"],
            "property_owner_rule": behavior,
            "raw_current_renderer_supplement": supplements,
            "source_geometry": "Full raw metadata (not constructor default): Tube3 valid[3,16]→radius.5 4slicevertices/6triangles per segment; WidthSegmentation1 unused in chosen shape. CurveTension sourceclamp<=.99 (current0); Automatic tessellation uses source angular/distance/screen configuration. FrontToBack index generation remains per-view source rule, not particle animation. Deferred GPU init runtimeCVar selection external",
        }
        publish_version_proof(data, key, VERSION, rule, refs,
                              ["test_ue_stage2_ribbon_source_contract.py:exact_sources_raw_join_and_negatives"],
                              "ue_stage2_ribbon_source_contract_v1")
    return {"status": "SOURCE_CONTRACT_CANDIDATE_NOT_EXECUTION", "version": VERSION,
            "requirements": len(keys), "effect": effect["asset_path"], "keys": keys}
