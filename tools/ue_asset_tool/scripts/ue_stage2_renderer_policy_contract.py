#!/usr/bin/env python3
"""Exact shared renderer policy contracts; no renderer/runtime parity claim."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import re

from ue_stage2_status_ready import (derive, print_status, publish_version_proof,
                                   version_rule_proven, write_atomic)

VERSION = "5.1.1-23901901 ++UE5+Release-5.1"
COMMIT = "bd14f12b6ec2153ef168a4ae958be8f68d3cd68b"
SOURCE_DIR = Path("Engine/Plugins/FX/Niagara/Source/Niagara/Private")
SOURCES = {
    "NiagaraMeshRendererProperties": (
        "NiagaraRendererMeshes.cpp",
        "605f640296048fb67ed235f9a90a437596105545f42d00baeabe1feabdd10a44",
        ("bSortOnlyWhenTranslucent = Properties->bSortOnlyWhenTranslucent;",
         "SortMode != ENiagaraSortMode::None && (ParticleMeshRenderData.bHasTranslucentMaterials || !bSortOnlyWhenTranslucent)",
         "DistanceCullRange = FVector2f(0, FLT_MAX);",
         "if (Properties->bEnableCameraDistanceCulling)",
         "DistanceCullRangeSquared = DistanceCullRange* DistanceCullRange;")),
    "NiagaraSpriteRendererProperties": (
        "NiagaraRendererSprites.cpp",
        "bc5d4df03c0c743b02ea6b5b4689099cdf5b0e192a3789f52c50ffe4ff3a62e7",
        ("bSortOnlyWhenTranslucent = Properties->bSortOnlyWhenTranslucent;",
         "SortMode != ENiagaraSortMode::None && (BlendMode == BLEND_AlphaComposite || BlendMode == BLEND_AlphaHoldout || BlendMode == BLEND_Translucent || !bSortOnlyWhenTranslucent)",
         "bEnableDistanceCulling = Properties->bEnableCameraDistanceCulling;",
         "if (Properties->bEnableCameraDistanceCulling)",
         "DistanceCullRange = FVector2f(Properties->MinCameraDistance, Properties->MaxCameraDistance);")),
}
PROPERTIES = ("bSortOnlyWhenTranslucent", "bEnableCameraDistanceCulling")


def native_renderer_refs():
    return [str(SOURCE_DIR / f) + "@" + COMMIT + "#sha256=" + h
            for f, h, _ in SOURCES.values()]

# Only current attribute slots whose consumers/default branches are source-checked.
# Previous-frame, visibility, component and mesh-index bindings are separate owners.
BINDINGS = {
    "CameraOffsetBinding": ("CameraOffset", "float", "0"),
    "ColorBinding": ("Color", "float4", "(1,1,1,1)"),
    "CustomSortingBinding": ("CustomSorting", "float", "no sort when required offset is absent"),
    "DynamicMaterialBinding": ("", "float4", "(1,1,1,1); validity bit0"),
    "DynamicMaterial1Binding": ("", "float4", "(1,1,1,1); validity bit1"),
    "DynamicMaterial2Binding": ("", "float4", "(1,1,1,1); validity bit2"),
    "DynamicMaterial3Binding": ("", "float4", "(1,1,1,1); validity bit3"),
    "MaterialRandomBinding": ("MaterialRandom", "float", "0"),
    "NormalizedAgeBinding": ("NormalizedAge", "float", "0"),
    "PositionBinding": ("Position", "position3", "local=(0,0,0); world=owner origin minus LWC tile*tile size"),
    "SubImageIndexBinding": ("SubImage", "float", "0"),
    "VelocityBinding": ("Velocity", "float3", "(0,0,0)"),
    "MeshOrientationBinding": ("Rotation", "quaternion4", "(0,0,0,1)"),
    "ScaleBinding": ("Scale", "float3", "(1,1,1)"),
    "PivotOffsetBinding": ("PivotOffset", "float2", "saved PivotInUVSpace"),
    "SpriteAlignmentBinding": ("Alignment", "float3", "(1,0,0); CustomAlignment falls back to Unaligned if attribute and host binding both absent"),
    "SpriteFacingBinding": ("Facing", "float3", "(1,0,0); CustomFacingVector falls back to FaceCamera if attribute and host binding both absent"),
    "SpriteRotationBinding": ("Rotation", "float", "0"),
    "SpriteSizeBinding": ("Size", "float2", "(50,50) UE world units"),
    "UVScaleBinding": ("UVScale", "float2", "(1,1)"),
}
EXTRA_SOURCES = {
    "NiagaraRendererProperties.cpp": "e3e59267faad5a5e5b503be6966064ac4da1192fbd73eb564e49d0553f14aef9",
    "NiagaraMeshRendererProperties.cpp": "da4f9d288b92c0c6b2820506273b5ce34835b5647178bceb5a9e4b95e35990bc",
    "NiagaraSpriteRendererProperties.cpp": "38ccb69367b92f7f66b42966d87cf906ddbbe6b1ff4a8cfafbdd343bbd62dd1d",
    "NiagaraCommon.cpp": "b6a5fd51647cb5a90435c2904664c446edfd72a0aef57dd26802e5b7a470b56b",
    "../Public/NiagaraCommon.h": "5384292a135ecd15dcac91c83845bdc1c96d53f8abe55437a80d68155c9201f3",
}
SHADER_DIR = Path("Engine/Plugins/FX/Niagara/Shaders/Private")
SHADERS = {
    "NiagaraMeshVertexFactory.ush": "b805434b751db46a29700de78cf4763ba765cf10b13c3bc37304e4d26f53066d",
    "NiagaraSpriteVertexFactory.ush": "bcbc5d114fa385558c1f0d948b0d94b30df8a09623a5b1c72e492c3b88cfcda9",
}
CONFIG_SOURCES = {
    "../Public/NiagaraRendererProperties.h": "b938c3e9ce99ddf136d231aa33e48efaa75a461061b88fb672e66a5be953af20",
    "../Public/NiagaraTypes.h": "ff3239b62bb61118d4f5efa3a1f1f7de94c7bf2265fc56ac29b9a7deee834373",
    "NiagaraRenderer.cpp": "af3d63d04476c521d3c29a3bbdadc537990d124e1a13771fac58099972f7245d",
    "NiagaraSystem.cpp": "7c6ff80fd4cadc955416f481a0982f08d8eeeab95f70f7ef5709f17bd39ea88f",
    "../Classes/NiagaraEmitter.h": "f60da2d166c022a1b4679dff5555bc486472a2821c753ccb97cc97c27e91610e",
    "../Public/NiagaraMeshRendererProperties.h": "1eec60a912d7f36946815129e0739b110412994fbf3c8a6c305d7cffe3b7419b",
    "../Public/NiagaraSpriteRendererProperties.h": "84dc343f2b95776a43bec48195ac9f8c79ce84559d7ef6b0638cfcd80b316d4a",
}
MESH_UTILS_SHA = "10d422e5fa85a26beeb156002eefd62f7c1700ae50226147a6cde0e0371721b3"
SORT_SHADER_SHA = "818b671faba9642870d1f4524b2990da9173ea179452d3bf97525c27bf666a20"
TRANSFORM_SHADER_SOURCES = {
    "NiagaraCommon.ush": "82e9f9a5a37c6822fb03414cde7d1dd41b8d44e4020ed27ae0c72a72946ba54d",
    "NiagaraParticleAccess.ush": "7bd14038daa12198ab9da07b9c0f2bad854e5298202442090984d74205e080fd",
}
CONFIG_PROPERTIES = {
    "NiagaraMeshRendererProperties": ("SourceMode", "MaterialParameters",
                                      "bEnableMeshFlipbook", "bLockedAxisEnable", "LockedAxis", "LockedAxisSpace", "bOverrideMaterials",
                                      "ParticleMesh", "PivotOffset", "PivotOffsetSpace", "Meshes",
                                      "MeshIndexBinding", "OverrideMaterials", "MaterialParameterBindings",
                                      "MinCameraDistance", "MaxCameraDistance", "RendererEnabledBinding",
                                      "RendererVisibility", "RendererVisibilityTagBinding", "bIsEnabled", "SortOrderHint", "FacingMode"),
    "NiagaraSpriteRendererProperties": ("SourceMode", "MaterialParameters", "MaterialParameterBindings", "PivotInUVSpace",
                                        "MacroUVRadius", "MinFacingCameraBlendDistance", "MaxFacingCameraBlendDistance",
                                        "bUseMaterialCutoutTexture", "CutoutTexture", "OpacitySourceMode",
                                        "MinCameraDistance", "MaxCameraDistance", "RendererEnabledBinding",
                                        "RendererVisibility", "RendererVisibilityTagBinding", "bIsEnabled", "SortOrderHint",
                                        "FacingMode", "Alignment"),
}
RESOURCE_SOURCES = {
    "NiagaraEmitterInstance.cpp": "aafd2bd1ca4b20e651b0acf0275ae0c302f9ea935887c32f5ff4e670f34d95f8",
    "../Public/NiagaraTypes.h": "ff3239b62bb61118d4f5efa3a1f1f7de94c7bf2265fc56ac29b9a7deee834373",
}
PRESENTATION_PROPERTIES = ("SubImageSize", "bSubImageBlend", "SortPrecision",
                           "MotionVectorSetting")


def atlas_reference(index, width, height, uv, blend, sprite):
    """Source formula reference, not an independently executed UE trace."""
    fraction = index - math.floor(index)
    frame = index - fraction + (0.5 if sprite else 0)
    coordinates = []
    for value in (frame, frame + 1):
        column = math.fmod(value, width)
        if sprite:
            column = math.floor(column)
        coordinates.append(((column + uv[0]) / width,
                            (math.floor(value / width) + uv[1]) / height))
    return coordinates, fraction if blend else 0


def verify_presentation_sources(cache):
    texts = {}
    for filename, expected in SHADERS.items():
        body = (cache / SHADER_DIR / filename).read_bytes()
        if hashlib.sha256(body).hexdigest() != expected:
            raise ValueError("ATLAS_SHADER_SOURCE_HASH_CHANGED:" + filename)
        texts[filename] = body.decode()
    for filename, bias in (("NiagaraMeshVertexFactory.ush", ""),
                           ("NiagaraSpriteVertexFactory.ush", " + 0.5f")):
        text = texts[filename]
        if "float SubImageA = SubImageIndex - SubImageLerp" + bias + ";" not in text:
            raise ValueError("ATLAS_FRAME_FORMULA_CHANGED:" + filename)
        if "SubImageBlendMode == 1) ? SubImageLerp : 0.0f" not in text:
            raise ValueError("ATLAS_BLEND_GATE_CHANGED:" + filename)
    properties = (cache / SOURCE_DIR / "NiagaraRendererProperties.cpp").read_text()
    for needle in ("MotionVectorSetting == ENiagaraRendererMotionVectorSetting::AutoDetect",
                   "DefaultRendererMotionVectorSetting == ENiagaraDefaultRendererMotionVectorSetting::Precise",
                   "return MotionVectorSetting == ENiagaraRendererMotionVectorSetting::Precise;",
                   "SortPrecision == ENiagaraRendererSortPrecision::Default",
                   "DefaultSortPrecision == ENiagaraDefaultSortPrecision::High",
                   "return SortPrecision == ENiagaraRendererSortPrecision::High;"):
        if needle not in properties:
            raise ValueError("RENDERER_PRESENTATION_POLICY_CHANGED:" + needle)


def presentation_consumers(data, cls, prop):
    key = "RENDERER_PROPERTY::/Script/Niagara." + cls + "::" + prop
    row = data["stage2_active_dependency_worklist"]["items"][key]
    selected = []
    enums = {"SortPrecision": {"Default", "High", "Low"},
             "MotionVectorSetting": {"AutoDetect", "Precise", "Approximate", "Disable"},
             "bSubImageBlend": {"True", "False"}}
    for e in data["effects"]:
        if e["saved_engine"] != VERSION:
            continue
        for m in e["emitters"]:
            if not m["enabled"]:
                continue
            for r in m["renderers"]:
                p = r["source_properties"]
                if r["class"] != "/Script/Niagara." + cls or p.get("bIsEnabled") != "True":
                    continue
                value = p.get(prop)
                if prop == "SubImageSize":
                    xy = struct_fields(value)
                    sizes = [float(xy[n]) for n in ("X", "Y")]
                    if any(not math.isfinite(x) or x <= 0 for x in sizes):
                        raise ValueError("ATLAS_GRID_INVALID:" + r["path"])
                elif value not in enums[prop]:
                    raise ValueError("PRESENTATION_ENUM_UNBOUND:" + r["path"] + "::" + prop)
                selected.append({"effect": e["asset_path"], "renderer": r["path"], "value": value})
    expected = {e["asset_path"] for e in data["effects"] if e["saved_engine"] == VERSION} & set(row["effect_refs"])
    if not selected or {c["effect"] for c in selected} != expected:
        raise ValueError("PRESENTATION_CONSUMER_JOIN_CHANGED:" + key)
    return key, selected


def presentation_rule(cls, prop, consumers):
    common = {
        "inputs": "Exact saved " + prop + " and independent current particle/view/project inputs",
        "defaults_overrides": "Saved renderer value used; project Default/AutoDetect choices are resolved from UNiagaraSettings, not assumed",
        "ordering": "Renderer policy copied/queried from saved properties; draw uniforms and compiled vertex-factory branch consume it",
        "time": "Policy preparation plus current draw inputs; no final RGB caching",
        "units": "Boolean/enum policy or atlas width,height in cells",
        "space": "Atlas in normalized texture UV; policies do not transform world position",
        "rng": "NOT_APPLICABLE: policy and atlas coordinate generation draw no RNG",
        "state": "Renderer policy and draw uniforms; atlas phase comes from actual current SubImageIndex attribute",
        "side_effects": "VF UV/lerp or precision/layout selection; no invented flipbook clock or texture samples",
        "resource_binding": "Exact enabled class/property consumer join; selected material/texture sampling and scene motion remain separate owners",
        "typed_external_inputs": "Current SubImageIndex float, vertex/cutout UV float2, grid float2, project sort/motion settings; shader feature branch and material sampler addressing",
        "saved_consumers": consumers,
    }
    if prop in {"SubImageSize", "bSubImageBlend"}:
        sprite = cls == "NiagaraSpriteRendererProperties"
        common.update(
            branch="Native uniforms=(width,height,1/width,1/height). Shader fraction=frac(index); A=index-fraction" +
                   ("+0.5; col=floor(fmod(frame,width))" if sprite else "; col=fmod(frame,width)") +
                   "; B=A+1; row=floor(frame/width). UV=(cell+vertexUV)/grid; lerp=blend?fraction:0",
            outputs="Two SubUV coordinates and blend fraction; NOT automatic spawn/lifetime animation. No total-frame modulo inserted: rows may exceed grid, material sampler owns addressing. " +
                    ("Sprite UVScale around0.5 and cutout geometry produce input UV; unflipped UV variant retained" if sprite else
                     "Mesh manual vertex-fetch or inputTexCoords0.xy supplies UV under USE_PARTICLE_SUBUVS"))
    elif prop == "SortPrecision":
        common.update(branch="Default→project DefaultSortPrecision==High; explicit→saved==High",
                      outputs="bSortHighPrecision native sorting precision policy; does not enable sorting or select keys")
    else:
        common.update(branch="AutoDetect→project DefaultRendererMotionVectorSetting==Precise; explicit→saved==Precise; Disable does not select precise",
                      outputs="NeedsPreciseMotionVectors chooses Num_Max previous-attribute layout vs Num_Default and accurate-motion flag. This flag alone is NOT proof of motion-vector pass execution")
    return common


def config_rule(cls, prop, consumers):
    base = presentation_rule(cls, "MotionVectorSetting", consumers)
    base.update(inputs="Exact saved " + prop + " and current native renderer inputs",
                defaults_overrides="Certified selected branch only; no missing property replaced by a guess",
                units="Typed enum/bool/empty parameter-array aggregate or UV float2",
                typed_external_inputs="Current particle dataset/count, CPU/GPU sort/cull result, owner/view transforms, saved mesh list and material pointer, current particle pivot where present",
                side_effects="Source selection/layout or disabled branch; full material/shader/execution parity remains separate")
    if prop == "SourceMode":
        base.update(branch="Selected Particles mode: read current dataset VF offsets; emitter fallback/uniform mode not selected",
                    outputs="Particle instance population starts from current dataset count then native sort/cull may reduce/indirect it; NOT a single emitter instance. Emitter mode would use uniforms and one instance",
                    state="Saved source enum cached; current particle buffers/count remain owned by emitter simulation")
    elif prop == "MaterialParameters":
        base.update(branch="Saved () has four empty arrays: AttributeBindings/ScalarParameters/VectorParameters/TextureParameters; HasAnyBindings=false",
                    outputs="Skip ProcessMaterialParameterBindings for this aggregate. DynamicMaterial particle VF attributes are separate and NOT disabled",
                    state="Empty material aggregate; normal material and particle dynamic parameters still active")
    elif prop == "MaterialParameterBindings":
        base.update(
            inputs="Saved empty deprecated MaterialParameterBindings array and current MaterialParameters=()",
            defaults_overrides="Exact reflected deprecated array is empty; no inferred binding from material parameter names",
            branch="Editor-only PostLoad migration copies deprecated array into MaterialParameters.AttributeBindings and clears it ONLY when Num()>0; selected empty array does not enter migration",
            outputs="Current material aggregate unchanged by this migration; no legacy attribute bindings. Independent DynamicMaterial VF attributes and source material shading remain active",
            ordering="Deserialize→PostLoad selected legacy migration gate→current MaterialParameters consumers",
            time="Load/editor conversion only, not particle update or shader parameter animation",
            units="Empty typed attribute-binding array, not a texture or byte-valued particle attribute",
            space="NOT_APPLICABLE: binding migration performs no position transform",
            state="Empty legacy array and separate current aggregate",
            typed_external_inputs="Current material/shader and particle DynamicMaterial attributes remain separate requirements",
            side_effects="No legacy material-binding rewrite; NOT material evaluation removal")
    elif prop == "MacroUVRadius":
        base.update(
            inputs="Saved MacroUVRadius=0 and current view/actor position for native CalcMacroUVParameters",
            defaults_overrides="Native initial MacroUVParameters=(0,0,1,1), NOT all-zero or absent UVs",
            branch="Radius>0 projection branch is not entered for selected zero; return initial float4 unchanged",
            outputs="Per-view MacroUV uniform=(0,0,1,1), copied into material particle data. Does not disable ordinary UV/texturing or particle rendering",
            ordering="Generate per-view sprite uniforms→CalcMacroUVParameters→VF writes Result.Particle.MacroUV",
            time="Per-view uniform setup; no simulation clock or cached final color",
            units="Radius UE length, returned projected UV parameter float4",
            space="Selected zero bypasses world-position projection; actual material UV consumer remains separate",
            state="Per-view uniform value, not particle positions or texture content",
            typed_external_inputs="Material MacroUV consumption, current view and actor transform for nonselected positive-radius branch remain separate",
            side_effects="No radius projection for selected branch; does not remove texture/material evaluation")
    elif prop in {"MinFacingCameraBlendDistance", "MaxFacingCameraBlendDistance"}:
        base.update(
            inputs="Saved distances=0 and selected FaceCamera/CustomFacingVector with native missing-binding fallback to FaceCamera",
            defaults_overrides="No FaceCameraDistanceBlend selected or produced by certified fallback; zero distances do NOT impose a new orientation",
            branch="Distance-based uniform setup guarded by resolved VF facing mode==FaceCameraDistanceBlend; selected modes bypass it. If selected, source uses minSq,maxSq,invRange=1/max(maxSq-minSq,1), scaledMin=minSq*invRange; this nonselected route is not certified here",
            outputs="Saved distance controls inactive for selected facing modes; current facing/alignment and rotation continue via their own rules",
            ordering="Resolve saved facing/native fallback→VF facing mode→optional distance uniform branch→current billboard orientation",
            time="Current per-view orientation setup, not particle birth/lifetime",
            units="Saved UE distances; conditional formula uses squared distance and inverse squared range",
            space="Current particle/view basis; no distance-driven orientation blend selected",
            state="Selected facing modes retained; material/transforms not replaced",
            typed_external_inputs="Actual VF facing mode after binding resolution and current view/particle transforms; enabling a different mode requires another proof",
            side_effects="No distance facing blend; not camera-facing removal or freezing particle orientation")
    elif prop in {"bUseMaterialCutoutTexture", "CutoutTexture", "OpacitySourceMode"}:
        base.update(
            inputs="Saved bUseMaterialCutoutTexture=False, CutoutTexture=None, OpacitySourceMode=OSM_Alpha",
            defaults_overrides="No material-derived opacity texture chosen by UpdateCutoutTexture in selected False branch; None is retained, not replaced by a guessed donor mask",
            branch="UpdateCutoutTexture scans material OpacityMask then Opacity chains ONLY when flag true. Selected false skips scan. CacheDerivedData with null CutoutTexture clears BoundingGeometry instead of DDC/build; selected OpacitySourceMode is not consumed by this null-texture build branch",
            outputs="No texture-driven derived cutout build on this selected authoring path. Does NOT imply shader alpha disabled, no transparency, or proof that previously serialized/runtime derived geometry is empty",
            ordering="Editor update/load input→optional cutout texture discovery→CacheDerivedData texture gate; saved/runtime derived geometry selection and shader coverage remain separate",
            time="Editor/load derived-data preparation, not per-frame opacity or lifetime",
            units="Texture UObject pointer, bool, opacity-source enum used for derived geometry when texture exists",
            space="Derived geometry would use sprite texture UV; this branch generates none",
            state="Selected null cutout resource; live/saved DerivedData and VF vertices require independent binding proof",
            typed_external_inputs="Actual derived geometry buffer/runtime vertex-count path, material pixel opacity/alpha rejection and source material textures remain separate requirements",
            side_effects="No cutout texture discovery/build from these selected fields; NOT removal of shader masking or all raster coverage")
    elif prop == "MeshIndexBinding":
        base.update(
            inputs="Saved cached Particles.MeshIndex binding joined to dataset/root MeshIndex and actual compiled int component offset",
            defaults_overrides="Serialized root bytes are preserved but NOT injected into missing particle data. INDEX_NONE means no index predicate, not assumed zero. RegisteredTypeIndex alone is not used to infer int32",
            branch="Selected cached-particle route resolves GetVariableComponentOffsets into ParticleMeshIndexOffset; native CPU int32 and GPU GetInt cull when particle index!=original SourceMeshIndex, equality permits this predicate. Missing offset skips it",
            outputs="Per-mesh particle eligibility, NOT spawn/lifetime or orientation. Native constructor assigns bEnableCulling=(offset!=INDEX_NONE) when lookup succeeds; it is assignment, NOT OR with previous gates. Later policy consumers still determine actual draw/cull path",
            ordering="Resolve native particle offset→prepare actual source-slot mesh data→sort/cull inputs→per-mesh eligibility. Draw loop breaks after first valid mesh when index absent or when neither culling nor GPUScene is used",
            time="Current particle int values per relevant cull/draw preparation; renderer binding cached at creation",
            units="Native signed int32 index and compiled component offset/stride; source slot index is not remapped after invalid resources",
            space="NOT_APPLICABLE: mesh index selection transforms no positions",
            state="Current particle int buffer and resolved mesh resource slots",
            typed_external_inputs="Actual compiled dataset int offset/count/stride and values, source mesh indices, native sort/cull/GPUScene selection. Host binding route and whole dispatch remain separate contracts",
            side_effects="Optional per-mesh filtering only; not automatic deletion of material/shadow work or proof of executed renderer")
    elif prop == "OverrideMaterials":
        base.update(
            inputs="Saved override bool and selected empty override list or one ExplicitMat entry with default unnamed user binding; actual mesh section slots",
            defaults_overrides="FNiagaraMeshMaterialOverride defaults ExplicitMat=nullptr and UserParamBinding(UMaterialInterface) with NAME_None; selected explicit entry preserves exact resource path, never invented material",
            branch="GetUsedMeshMaterials collects occupied section material slots across allLODs, using MD_Surface default only when source mesh material missing. False leaves list intact. True visits min(override count,material count) and replaces ONLY occupied non-null slots; selected unnamed user binding skips host lookup; non-null ExplicitMat replaces slot, otherwise original retained",
            outputs="Slot-indexed material pointer selection, NOT shader/texturing parity. Empty override list writes no slots even with override flag true. Does not create missing mesh slots or apply one override to every section",
            ordering="Resolve actual mesh→collect mesh section slots→apply indexed override list→renderer material remap/draw consumers",
            time="Material selection/preparation with live resource/binding context, not particle opacity/lighting evaluation",
            units="Array/section material slot indices and UObject references",
            space="NOT_APPLICABLE: resource selection performs no geometry transform",
            state="Per-mesh occupied material slot list; material dependencies and compiled shader remain independently required",
            typed_external_inputs="Actual mesh section material indices acrossLODs, resolved UMaterialInterface pointer and source material availability; material graph/textures/shader/runtime lifetime remain separate owners",
            side_effects="Selects actual material resource for occupied slot; no asset-name exceptions or duplicate material executor")
    elif prop == "bEnableMeshFlipbook":
        base.update(branch="Saved False: RebuildMeshList returns without changing Meshes; no naming/suffix asset-list generation",
                    outputs="Existing prepared mesh list preserved. This is mesh-list authoring, NOT a per-frame animated mesh clock; True branch is not certified here",
                    state="Editor mesh list remains canonical; runtime independently selects meshes from that list",
                    time="Editor mesh-list rebuild only; no per-frame runtime clock introduced",
                    ordering="On editor rebuild request, False returns before clearing/replacing Meshes; runtime uses resulting saved list")
    elif prop == "bLockedAxisEnable":
        base.update(branch="Saved False selects unlocked facing-basis branch WHEN non-default facing computes that basis; Default facing retains particle quaternion path. False does NOT mean identity orientation",
                    outputs="When facing basis is used: camera-up for CameraPlane, otherwise world-Z (fallback world-X when abs(dot)>0.99), convert reference to sim space and construct orthonormal axes; default particle quaternion path remains separate",
                    state="Disabled locked-axis constraint; FacingMode, view and particle rotation still affect orientation")
    elif prop in {"LockedAxis", "LockedAxisSpace"}:
        base.update(
            inputs="Saved finite LockedAxis float3, LockedAxisSpace enum and bLockedAxisEnable=False",
            defaults_overrides="Native constructor normalizes LockedAxis; zero/failed normalization resets to world-Z. No axis value is substituted into particle quaternion",
            branch="Selected False: shader if(Params.bLockedAxisEnable) is not entered. LockedAxis and LockedAxisSpace therefore do not constrain the current facing basis. Default FacingMode bypasses facing basis altogether",
            outputs="Inactive locked-axis constraint, NOT identity orientation or disabled FacingMode. Non-default facing uses the independent unlocked basis; particle and mesh rotation remain current",
            ordering="Saved fields cached→native axis normalization→VF uniform transport→locked-axis shader branch predicate; selected disabled branch retains unlocked facing",
            time="Axis prepared at renderer construction; current particle/view basis still evaluated when needed",
            units="Saved axis float3 normalized natively; space enum World/Local/Simulation",
            space="Selected disabled branch performs no locked-axis space conversion; other current facing/local/world transforms remain active",
            state="Renderer cached normalized axis and space, inactive constraint flag",
            typed_external_inputs="Saved disabled flag plus current FacingMode/particle/view transforms; enabled locked-axis behavior is NOT certified by this selected-branch proof",
            side_effects="No locked-axis constraint added; does not suppress current geometry/material/simulation work")
    elif prop == "Meshes":
        base.update(
            inputs="Selected one-entry Meshes ExportText with explicit StaticMesh object path and omitted default mesh-struct fields",
            defaults_overrides="FNiagaraMeshRendererMeshProperties constructor: Scale=(1,1,1), Rotation=zero rotator, PivotOffset=zero, PivotOffsetSpace=Mesh; UserParamBinding(UStaticMesh) creates Parameter with NAME_None so IsValid=false. Defaults belong to nested entry, not deprecated renderer fields",
            branch="ResolveStaticMesh first attempts a valid user binding only if Emitter exists. Selected unnamed default skips it; explicit Mesh is accepted ONLY if pointer and GetRenderData are non-null, otherwise returns null. Renderer loops saved slots and only adds data for resolved non-null mesh",
            outputs="Original SourceMeshIndex retained even when earlier slots fail resolution. Prepared data copies actual mesh render data/minLOD, nested pivot/space/scale/rotation and extended bounds; no substitute primitive or invented valid render data",
            ordering="PostLoad prepares saved entry→ResolveStaticMesh→renderer constructs valid-slot data→later mesh-index selection/culling/material/VF execution",
            time="Renderer mesh-data preparation; current particle mesh-index and mesh resource lifetime/readiness remain separate",
            units="Nested scale dimensionless, source rotator angular units converted by Rotation.Quaternion, pivot UE length, SourceMeshIndex original array index",
            space="Nested mesh-local pivot default; later current local/world transform and culling calculations remain separate contracts",
            state="Source mesh slot and resource-bound render data; no geometry generated or cached final RGB",
            typed_external_inputs="Actual UObject reference resolution and RenderData/minLOD/bounds/sections for each explicit path; resource payload, later index binding/material selection/current particle transforms remain independently required",
            side_effects="Builds mesh renderer data from source resources; no asset-name special case and NOT proof of full geometry/material/runtime parity")
    elif prop in {"ParticleMesh", "PivotOffset", "PivotOffsetSpace"}:
        base.update(
            inputs="Saved deprecated ParticleMesh=None, top-level PivotOffset float3/PivotOffsetSpace enum, and actual nested Meshes aggregate",
            defaults_overrides="These reflected top-level names correspond to *_DEPRECATED UPROPERTY fields, NOT Meshes[].PivotOffset. Mesh struct constructor defaults pivot zero and space Mesh; actual nested overrides remain independent",
            branch="PostLoad migration only if Meshes.Num()==1 AND Meshes[0].Mesh==nullptr AND ParticleMesh_DEPRECATED!=nullptr. Selected deprecated ParticleMesh=None makes migration false, so no copy of deprecated mesh/pivot/space into Meshes",
            outputs="No legacy migration writes; runtime constructor reads MeshProperties.PivotOffset and PivotOffsetSpace from each actual Meshes entry. Top-level zero pivot is NOT proof of current mesh pivot or no displacement",
            ordering="Deserialize deprecated and current fields→conditional PostLoad migration→renderer builds mesh data from current Meshes entries",
            time="PostLoad conversion, not spawn/update or current per-frame pivot evaluation",
            units="Deprecated pivot UE world-length float3 and Mesh/Local/World/Simulation space enum",
            space="Deprecated fields inactive here; actual nested mesh pivot space must be independently resolved before transforming vertices/culling bounds",
            state="Current Meshes unchanged by selected legacy branch",
            typed_external_inputs="Actual Meshes entries, nested mesh pivot/space/rotation/scale and mesh resource payload remain separate requirements; missing legacy pointer is None, not guessed mesh selection",
            side_effects="No legacy mesh-list or pivot mutation; does NOT establish full mesh resource/shader/execution parity")
    elif prop in {"FacingMode", "Alignment"} and cls == "NiagaraSpriteRendererProperties":
        base.update(
            inputs="Saved FaceCamera/CustomFacingVector and Unaligned/VelocityAligned/CustomAlignment, current native layout/host offsets, view/particle vectors and SpriteRotation",
            defaults_overrides="Custom facing/alignment when neither particle attribute nor host binding exists fall back to FaceCamera/Unaligned respectively. ParticleDirection uses source SafeNormalizeWithFallback(velocity,world-Z); custom vectors source SafeNormalize",
            branch="After native fallback: Unaligned FaceCamera uses resolved view-right and negative view-up; CustomFacing uses safe-normalized cross(custom-facing,view-up), then cross(custom-facing,right). Aligned path uses custom-alignment direction only in CustomAlignment, otherwise particle direction; face normal is custom-facing only in CustomFacingVector, otherwise particle-to-camera direction (camera origin minus particle position)",
            outputs="Aligned right=SafeNormalize(cross(face,direction)); up=-direction except CustomFacingVector uses cross(face,right). Sprite angle=Rotation*RotationScale+RotationBias; native defaults1/0, VelocityAligned sets scale0, so particle SpriteRotation is ignored in this mode. From original R,U: OutRight=U*sin+R*cos;OutUp=U*cos-R*sin; NOT one universal camera billboard",
            ordering="Native layout resolves actual modes→shader normalizes current vectors→selects tangent basis→applies allowed sprite rotation→size/pivot/UV consumers",
            time="Current particle/view per draw; no stale basis reuse or added particle integration",
            units="Facing/alignment unit vectors, native sprite rotation in radians before sincos; VelocityAligned suppresses rotation multiplier",
            space="Current world/view billboard basis; particle getters perform source local/LWC conversion. HMD roll interpolation retained in resolved view-right/up",
            state="Current tangent basis; full normal/material/shader execution remains independent",
            typed_external_inputs="Actual compiled VF and host offsets, particle world position/current velocity/facing/alignment/rotation, resolved current view/HMD roll; source safe-normalization primitives and prior world conversion remain separate",
            side_effects="Billboard geometry orientation/rotation policy; not material evaluation or complete effect parity")
    elif prop == "FacingMode":
        base.update(
            inputs="Saved mesh facing enum, selected locked-axis=false, current velocity/position/view and particle/mesh quaternion",
            defaults_overrides="Missing particle offsets use source native defaults. Velocity magnitude zero chooses world-Z transformed to simulation space; no invented camera-facing fallback",
            branch="Default adds no facing matrix. Velocity uses dir when magnitude>0 else world-Z; CameraPosition uses LWC-normalized camera-origin minus world particle position; CameraPlane uses negative camera-forward, all directions converted world→simulation when needed",
            outputs="BaseRotation=QuatTo3x3(QuatMul(normalize(ParticleRotation),MeshRotation)); non-default result=mul(BaseRotation,FacingMatrix), NOT replacement of particle/mesh rotation. Unlocked basis: X=FacingDir,Y=normalize(cross(Ref,FacingDir)),Z=cross(X,Y). Plane Ref=camera-up; otherwise abs(dot(FacingDir,world-Z))>0.99 picks -sign(dot)*world-X, else world-Z; Ref then converted to simulation space",
            ordering="Read current particle quaternion/scale/position→compose particle and mesh rotation→postmultiply facing basis→apply offsets/final local-world transform",
            time="Current render/view inputs; no final rotation/view cache and no invented simulation integration",
            units="Quaternion xyzw, unit facing direction, dimensionless basis; velocity magnitude in native units",
            space="Simulation rotation basis; world vectors converted with scale-removed primitive rotation when local. LWC camera/world position and source transforms retained, not treating local vectors as world",
            state="Current SRT orientation; this is not particle angular velocity integration",
            typed_external_inputs="Current particle/mesh quaternion, velocity vector/length, position/LWC tile, camera origin/up/forward, primitive rotation/inverse nonuniform scale and local-space flag; upstream LWC/math and full shader execution remain separate",
            side_effects="Orientation composition only; no particle spawn/material/shader parity claimed")
    elif prop == "bIsEnabled":
        base.update(
            inputs="Saved renderer bIsEnabled and exact native Mesh/Sprite class",
            defaults_overrides="Selected True retained; false would be omitted by enabled-renderer enumeration. No platform/visibility inferred from this bit",
            branch="ForEachEnabledRenderer requires non-null renderer AND GetIsEnabled() AND IsSimTargetSupported(SimTarget). GetIsEnabled returns saved bool; Mesh/Sprite override IsSimTargetSupported returns true for CPU and GPU",
            outputs="Included in this renderer enumeration, not proof of current draw/particle/material readiness",
            ordering="Native versioned emitter renderer-list enumeration feeds system draw-order and renderer compile/layout preparation",
            time="Saved enable policy consumed during renderer enumeration; live activation and particle state are separate",
            units="Boolean policy and ENiagaraSimTarget",
            space="NOT_APPLICABLE: list filtering does not transform particles",
            state="Renderer-list membership policy; current execution state/scalability/platform still independent",
            typed_external_inputs="Versioned emitter renderer list and SimTarget; current renderer binding, emitter execution, scalability/material/visibility gates remain separate",
            side_effects="Renderer enumeration only; no fake physical executor receipt")
    elif prop == "SortOrderHint":
        base.update(
            inputs="Saved signed int SortOrderHint and system emitter renderer-list enumeration",
            defaults_overrides="Saved hint including negative/zero/positive retained; no assumed equal-key stable ordering",
            branch="ComputeRenderersDrawOrder collects ForEachEnabledRenderer entries with sequential RendererIdx, sorts ONLY A.SortHint<B.SortHint, writes RendererIdx permutation to RendererDrawOrder",
            outputs="Ascending renderer hint permutation; not per-particle distance sorting, not emitter simulation execution order, no equal-hint tie promise",
            ordering="Enumerate versioned emitter renderers→sort hints→publish renderer-index permutation",
            time="System load/compile ordering preparation, not lifetime animation or particle spawn clock",
            units="Signed int32 hint and renderer-list index",
            space="NOT_APPLICABLE: renderer ordering does not transform particles",
            state="System RendererDrawOrder array, not sorted particle buffer",
            typed_external_inputs="System emitter handles with current versioned emitter data and native enabled/sim-target renderer predicate; later scene submission remains separate execution proof",
            side_effects="Renderer layer ordering preparation only; no material/light shortcut or guaranteed draw")
    elif prop in {"RendererVisibility", "RendererVisibilityTagBinding"}:
        base.update(
            inputs="Saved signed int RendererVisibility and exact particle VisibilityTag binding; current compiled int component offset/data",
            defaults_overrides="Root default bytes retained, not inserted into missing dataset. INDEX_NONE skips visibility tag predicate; no type inferred from registered ID",
            branch="Selected cached-particle binding cannot bind host parameter map. Native resolves compiled integer component offset; if present, particle tag!=RendererVisibility is culled, equality passes this predicate; if absent, no tag predicate. Other culling remains independent",
            outputs="Visibility filter or no tag filter, not whole-effect activation. Native CPU int32 predicate and GPU GetInt/category comparison agree for this operation; full GPUScene/culling shader execution remains separate",
            ordering="Renderer constructor binds native integer offset; native sort/cull preparation passes offset and saved category; current particle filter consumes both",
            time="Current tag values each relevant sort/cull, saved category cached at renderer creation",
            units="Signed int32 category, integer component offset/stride; opaque source type handles preserved",
            space="NOT_APPLICABLE: integer visibility predicate does not transform positions",
            state="Current particle int buffer and renderer category; not stale visibility result reuse",
            typed_external_inputs="Compiled variable int component offset or INDEX_NONE, actual particle integer data/stride, selected CPU/GPU/GPUScene culling path; host route not selected",
            side_effects="Optional particle filtering only, not SOURCE material bypass or automatic absence of renderer commands")
    elif prop == "RendererEnabledBinding":
        base.update(
            inputs="Saved unnamed ParamMapVariable/RootVariable/DataSetVariable and native renderer-enabled hook",
            defaults_overrides="Renderer PostInitProperties sets Bool/NAME_None; variable default Name=None. Numeric registered type IDs are not guessed",
            branch="Selected ParamMapVariable has no Name: IsValid=false, so PopulateRequiredBindings adds no enable parameter and IsRendererEnabled returns true without store lookup. General valid binding only returns false when present bound FNiagaraBool value is false; absent value permits renderer",
            outputs="This gate permits GenerateDynamicData continuation, NOT proof of draw: population, materials, visibility/cull-proxy/platform and other gates remain independent",
            ordering="Renderer bind setup/cache→PopulateRequiredBindings→GenerateDynamicData calls native IsRendererEnabled before remaining dynamic-data gates",
            state="Saved invalid enable variable; this gate has no per-particle state evaluation",
            units="FNiagaraBool host parameter when valid; selected invalid identifier",
            space="NOT_APPLICABLE: enable gate does not transform positions",
            typed_external_inputs="For valid named route only: current renderer-bound parameter store; other activation and visibility gates remain independent",
            side_effects="Enable binding cannot remove these selected renderer commands; not unconditional rendering or full lifecycle proof")
    elif prop in {"MinCameraDistance", "MaxCameraDistance"}:
        base.update(
            inputs="Saved MinCameraDistance/MaxCameraDistance floats and bEnableCameraDistanceCulling",
            branch="Flag false: saved limits are inactive, native range stays[0,FLT_MAX]. Flag true: native range copies both saved limits; mesh caches squared range, sprite passes range into sort/culling preparation",
            outputs="Distance-cull range, not unconditional visibility or distance LOD. No sqrt/square applied twice or range clamp invented",
            units="Saved UE world distance; mesh squared-range consumer uses squared UE world distance",
            state="Renderer-local range copied at construction; current view/particle geometry and other culling remain independent",
            typed_external_inputs="Current view and particle positions in native matching space; other frustum/visibility/mesh culling reasons",
            side_effects="Distance test input only when enabled, not particle lifetime or material simplification")
    elif prop == "bOverrideMaterials":
        base.update(
            inputs="Saved override bool, prepared mesh sections across all LODs and current override list/bindings",
            branch="First collect only material slots referenced by mesh sections across allLODs; missing mesh material uses MD_Surface default. False keeps this list. True visits min(OverrideMaterials.Num,OutMaterials.Num), only non-null occupied slots: valid current user material wins, else ExplicitMat if non-null, else original mesh material",
            outputs="Material pointers selected by actual section slot; not all listed overrides are used, not one material indiscriminately applied to every slot",
            state="Prepared mesh resources and current emitter binding; shader/effect appearance not certified",
            typed_external_inputs="Resolved static mesh with render data; LOD section material indices; saved override entries, valid named user binding/current override store/cast, ExplicitMat pointer",
            resource_binding="Native GetUsedMeshMaterials section-slot and bounded override traversal; exact bool consumers retained. Referenced mesh/material payload closure remains independent",
            space="NOT_APPLICABLE: material-slot selection performs no transform",
            side_effects="Resource choice only; particle DynamicMaterial and material shader work remain active")
    else:
        base.update(branch="Sprite defaults initialize DefaultPivotOffset from saved PivotInUVSpace; valid particle PivotOffsetBinding supersedes it",
                    outputs="Vertex offset = CameraOffset + mul(abs(size)*PixelSizeRatio*(UVForPosition-pivot), tangent basis). Normals and previous-position consumers receive pivot-dependent terms; not just texture UV shifting",
                    state="Saved UV-space pivot fallback and current particle override",
                    space="Normalized billboard pivot; current tangent basis converts it to simulation/world vertex offset")
    return base


def validate_disabled_locked_axis(properties, path):
    if properties.get("bLockedAxisEnable") != "False":
        raise ValueError("LOCKED_AXIS_ENABLED_BRANCH_NOT_CERTIFIED:" + path)
    if properties.get("LockedAxisSpace") not in {"World", "Local", "Simulation"}:
        raise ValueError("LOCKED_AXIS_SPACE_UNBOUND:" + path)
    raw = properties.get("LockedAxis")
    if not isinstance(raw, str):
        raise ValueError("LOCKED_AXIS_VECTOR_UNBOUND:" + path)
    fields = struct_fields(raw)
    if set(fields) != {"X", "Y", "Z"} or any(not math.isfinite(float(fields[n])) for n in ("X", "Y", "Z")):
        raise ValueError("LOCKED_AXIS_VECTOR_INVALID:" + path)


def validate_single_static_mesh(raw, path):
    if not isinstance(raw, str) or not raw.startswith("((") or not raw.endswith("))"):
        raise ValueError("STATIC_MESH_LIST_BRANCH_NOT_CERTIFIED:" + path)
    fields = struct_fields(raw[1:-1])
    if set(fields) != {"Mesh"} or not re.fullmatch(r"/Script/Engine\.StaticMesh'\"/[^\"\r\n]+\"'", fields["Mesh"]):
        raise ValueError("STATIC_MESH_ENTRY_BRANCH_NOT_CERTIFIED:" + path)
    return fields["Mesh"]


def validate_explicit_material_override(properties, path):
    if properties.get("bOverrideMaterials") not in {"True", "False"}:
        raise ValueError("MATERIAL_OVERRIDE_FLAG_UNBOUND:" + path)
    raw = properties.get("OverrideMaterials")
    if raw == "":
        return None
    if not isinstance(raw, str) or not raw.startswith("((") or not raw.endswith("))"):
        raise ValueError("MATERIAL_OVERRIDE_LIST_BRANCH_NOT_CERTIFIED:" + path)
    fields = struct_fields(raw[1:-1])
    if set(fields) != {"ExplicitMat"} or not re.fullmatch(r"/Script/Engine\.(Material|MaterialInstanceConstant)'\"/[^\"\r\n]+\"'", fields["ExplicitMat"]):
        raise ValueError("MATERIAL_OVERRIDE_ENTRY_BRANCH_NOT_CERTIFIED:" + path)
    return fields["ExplicitMat"]


def validate_sprite_optional_controls(properties, prop, path):
    if prop == "MacroUVRadius":
        if properties.get(prop) != "0.000000":
            raise ValueError("MACRO_UV_RADIUS_BRANCH_NOT_CERTIFIED:" + path)
    elif prop in {"MinFacingCameraBlendDistance", "MaxFacingCameraBlendDistance"}:
        if (properties.get("FacingMode") not in {"FaceCamera", "CustomFacingVector"} or
                properties.get("MinFacingCameraBlendDistance") != "0.000000" or
                properties.get("MaxFacingCameraBlendDistance") != "0.000000"):
            raise ValueError("FACING_DISTANCE_BRANCH_NOT_CERTIFIED:" + path)
    elif (properties.get("bUseMaterialCutoutTexture") != "False" or
          properties.get("CutoutTexture") != "None" or properties.get("OpacitySourceMode") != "OSM_Alpha"):
        raise ValueError("CUTOUT_AUTHORING_BRANCH_NOT_CERTIFIED:" + path)


def validate_inactive_legacy_mesh(properties, path):
    if properties.get("ParticleMesh") != "None":
        raise ValueError("LEGACY_MESH_MIGRATION_BRANCH_NOT_CERTIFIED:" + path)
    raw = properties.get("PivotOffset")
    if not isinstance(raw, str):
        raise ValueError("LEGACY_PIVOT_UNBOUND:" + path)
    fields = struct_fields(raw)
    if set(fields) != {"X", "Y", "Z"} or any(not math.isfinite(float(fields[n])) for n in ("X", "Y", "Z")):
        raise ValueError("LEGACY_PIVOT_INVALID:" + path)
    if properties.get("PivotOffsetSpace") not in {"Mesh", "Local", "World", "Simulation"} or not isinstance(properties.get("Meshes"), str):
        raise ValueError("LEGACY_MESH_INPUT_UNBOUND:" + path)


def publish_config_bundle(data, cache):
    for name, sha in CONFIG_SOURCES.items():
        body = (cache / SOURCE_DIR / name).read_bytes()
        if hashlib.sha256(body).hexdigest() != sha:
            raise ValueError("RENDERER_CONFIG_SOURCE_HASH_CHANGED:" + name)
    header = (cache / SOURCE_DIR / "../Public/NiagaraRendererProperties.h").read_text()
    if "AttributeBindings.Num() > 0 || ScalarParameters.Num() > 0 || VectorParameters.Num() > 0 || TextureParameters.Num() > 0" not in header:
        raise ValueError("MATERIAL_AGGREGATE_EMPTY_RULE_CHANGED")
    utils = (cache / SHADER_DIR / "NiagaraMeshParticleUtils.ush").read_bytes()
    if hashlib.sha256(utils).hexdigest() != MESH_UTILS_SHA:
        raise ValueError("MESH_FACING_SOURCE_HASH_CHANGED")
    if hashlib.sha256((cache / SHADER_DIR / "NiagaraSortKeyGen.usf").read_bytes()).hexdigest() != SORT_SHADER_SHA:
        raise ValueError("VISIBILITY_SOURCE_SHADER_CHANGED")
    for name, sha in TRANSFORM_SHADER_SOURCES.items():
        if hashlib.sha256((cache / SHADER_DIR / name).read_bytes()).hexdigest() != sha:
            raise ValueError("MESH_TRANSFORM_SHADER_CHANGED:" + name)
    receipts = []
    for cls, props in CONFIG_PROPERTIES.items():
        for prop in props:
            key = "RENDERER_PROPERTY::/Script/Niagara." + cls + "::" + prop
            row = data["stage2_active_dependency_worklist"]["items"][key]
            consumers = []
            for e in data["effects"]:
                if e["saved_engine"] != VERSION:
                    continue
                for m in e["emitters"]:
                    if not m["enabled"]:
                        continue
                    for r in m["renderers"]:
                        p = r["source_properties"]
                        if r["class"] != "/Script/Niagara." + cls or p.get("bIsEnabled") != "True":
                            continue
                        value = p.get(prop)
                        expected = {"SourceMode": "Particles", "MaterialParameters": "()",
                                    "bEnableMeshFlipbook": "False", "bLockedAxisEnable": "False"}.get(prop)
                        if prop in {"MacroUVRadius", "MinFacingCameraBlendDistance", "MaxFacingCameraBlendDistance", "bUseMaterialCutoutTexture", "CutoutTexture", "OpacitySourceMode"}:
                            validate_sprite_optional_controls(p, prop, r["path"])
                        elif prop == "MeshIndexBinding":
                            binding = parse_particle_binding(value)
                            if binding["dataset_name"] != "MeshIndex":
                                raise ValueError("MESH_INDEX_BINDING_JOIN_CHANGED:" + r["path"])
                        elif prop == "OverrideMaterials":
                            validate_explicit_material_override(p, r["path"])
                        elif prop == "MaterialParameterBindings":
                            if value != "" or p.get("MaterialParameters") != "()":
                                raise ValueError("LEGACY_MATERIAL_BINDING_BRANCH_NOT_CERTIFIED:" + r["path"])
                        elif prop == "Meshes":
                            validate_single_static_mesh(value, r["path"])
                        elif prop in {"ParticleMesh", "PivotOffset", "PivotOffsetSpace"}:
                            validate_inactive_legacy_mesh(p, r["path"])
                        elif prop in {"LockedAxis", "LockedAxisSpace"}:
                            validate_disabled_locked_axis(p, r["path"])
                        elif prop == "PivotInUVSpace":
                            xy = struct_fields(value)
                            if any(not math.isfinite(float(xy[n])) for n in ("X", "Y")):
                                raise ValueError("PIVOT_CONFIG_NONFINITE:" + r["path"])
                        elif prop in {"FacingMode", "Alignment"} and cls == "NiagaraSpriteRendererProperties":
                            if p.get("FacingMode") not in {"FaceCamera", "CustomFacingVector"} or p.get("Alignment") not in {"Unaligned", "VelocityAligned", "CustomAlignment"}:
                                raise ValueError("SPRITE_FACING_ALIGNMENT_BRANCH_NOT_CERTIFIED:" + r["path"])
                        elif prop == "FacingMode":
                            if value not in {"Default", "Velocity", "CameraPlane", "CameraPosition"} or p.get("bLockedAxisEnable") != "False":
                                raise ValueError("MESH_FACING_BRANCH_NOT_CERTIFIED:" + r["path"])
                        elif prop == "bIsEnabled":
                            if value != "True":
                                raise ValueError("RENDERER_ENABLE_BIT_BRANCH_NOT_CERTIFIED:" + r["path"])
                        elif prop == "SortOrderHint":
                            if not re.fullmatch(r"-?\d+", value) or not -(2**31) <= int(value) < 2**31:
                                raise ValueError("RENDERER_SORT_HINT_NOT_INT32:" + r["path"])
                        elif prop in {"RendererVisibility", "RendererVisibilityTagBinding"}:
                            binding = parse_particle_binding(p["RendererVisibilityTagBinding"])
                            if binding["dataset_name"] != "VisibilityTag" or not re.fullmatch(r"-?\d+", p["RendererVisibility"]) or not -(2**31) <= int(p["RendererVisibility"]) < 2**31:
                                raise ValueError("VISIBILITY_BINDING_BRANCH_NOT_CERTIFIED:" + r["path"])
                        elif prop == "RendererEnabledBinding":
                            fields = struct_fields(value)
                            variables = [struct_fields(fields[n]) for n in ("ParamMapVariable", "RootVariable", "DataSetVariable")]
                            if any(set(v) != {"TypeDefHandle"} or not re.fullmatch(r"\(RegisteredTypeIndex=\d+\)", v["TypeDefHandle"]) for v in variables):
                                raise ValueError("RENDERER_ENABLE_BINDING_BRANCH_NOT_CERTIFIED:" + r["path"])
                        elif prop in {"MinCameraDistance", "MaxCameraDistance"}:
                            if p.get("bEnableCameraDistanceCulling") not in {"True", "False"}:
                                raise ValueError("DISTANCE_ENABLE_INPUT_UNBOUND:" + r["path"])
                            limits = [float(p[n]) for n in ("MinCameraDistance", "MaxCameraDistance")]
                            if any(not math.isfinite(n) for n in limits) or not 0 <= limits[0] <= limits[1]:
                                raise ValueError("DISTANCE_RANGE_BRANCH_NOT_CERTIFIED:" + r["path"])
                        elif prop == "bOverrideMaterials":
                            if value not in {"True", "False"} or "OverrideMaterials" not in p or "Meshes" not in p:
                                raise ValueError("MESH_OVERRIDE_INPUT_UNBOUND:" + r["path"])
                        elif value != expected:
                            raise ValueError("CONFIG_BRANCH_NOT_CERTIFIED:" + r["path"] + "::" + prop)
                        consumer = {"effect": e["asset_path"], "renderer": r["path"], "value": value}
                        if prop in {"MinFacingCameraBlendDistance", "MaxFacingCameraBlendDistance"}:
                            consumer.update(facing=p["FacingMode"], minimum=p["MinFacingCameraBlendDistance"], maximum=p["MaxFacingCameraBlendDistance"])
                        if prop in {"bUseMaterialCutoutTexture", "CutoutTexture", "OpacitySourceMode"}:
                            consumer.update(use_material_cutout=p["bUseMaterialCutoutTexture"], cutout_texture=p["CutoutTexture"], opacity_source=p["OpacitySourceMode"])
                        if prop == "MeshIndexBinding":
                            consumer["binding"] = parse_particle_binding(value)
                        if prop == "OverrideMaterials":
                            consumer.update(enabled=p["bOverrideMaterials"], explicit_material=validate_explicit_material_override(p, r["path"]))
                        if prop == "MaterialParameterBindings":
                            consumer["current_material_parameters"] = p["MaterialParameters"]
                        if prop in {"ParticleMesh", "PivotOffset", "PivotOffsetSpace"}:
                            consumer.update(legacy_mesh=p["ParticleMesh"], legacy_pivot=p["PivotOffset"], legacy_space=p["PivotOffsetSpace"], meshes=p["Meshes"])
                        if prop in {"LockedAxis", "LockedAxisSpace"}:
                            consumer.update(enabled=p["bLockedAxisEnable"], axis=p["LockedAxis"], space=p["LockedAxisSpace"])
                        if prop == "bOverrideMaterials":
                            consumer.update(meshes=p["Meshes"], overrides=p["OverrideMaterials"])
                        if prop in {"MinCameraDistance", "MaxCameraDistance"}:
                            consumer.update(enabled=p["bEnableCameraDistanceCulling"],
                                            minimum=p["MinCameraDistance"], maximum=p["MaxCameraDistance"])
                        if prop in {"RendererVisibility", "RendererVisibilityTagBinding"}:
                            consumer.update(binding=parse_particle_binding(p["RendererVisibilityTagBinding"]), category=p["RendererVisibility"])
                        if prop in {"FacingMode", "Alignment"} and cls == "NiagaraSpriteRendererProperties":
                            consumer.update(facing=p["FacingMode"], alignment=p["Alignment"])
                        elif prop == "FacingMode":
                            consumer["locked_axis"] = p["bLockedAxisEnable"]
                        consumers.append(consumer)
            expected_effects = {e["asset_path"] for e in data["effects"] if e["saved_engine"] == VERSION} & set(row["effect_refs"])
            if not consumers or {c["effect"] for c in consumers} != expected_effects:
                raise ValueError("CONFIG_CONSUMER_JOIN_CHANGED:" + key)
            prior = row["control"]["version_proofs"][VERSION]
            if not version_rule_proven(prior):
                refs = native_renderer_refs()
                refs += [str(SOURCE_DIR / f) + "@" + COMMIT + "#sha256=" + h for f, h in {**EXTRA_SOURCES, **CONFIG_SOURCES}.items()]
                refs += [str(SHADER_DIR / "NiagaraMeshParticleUtils.ush") + "@" + COMMIT + "#sha256=" + MESH_UTILS_SHA]
                refs += [str(SHADER_DIR / f) + "@" + COMMIT + "#sha256=" + h for f, h in SHADERS.items()]
                refs += [str(SHADER_DIR / "NiagaraSortKeyGen.usf") + "@" + COMMIT + "#sha256=" + SORT_SHADER_SHA]
                refs += [str(SHADER_DIR / f) + "@" + COMMIT + "#sha256=" + h for f, h in TRANSFORM_SHADER_SOURCES.items()]
                publish_version_proof(data, key, VERSION, config_rule(cls, prop, consumers), refs,
                    ["tools/ue_asset_tool/tests/test_ue_stage2_renderer_policy_contract.py"],
                    "stage2_renderer_config_bundle_v1")
            receipts.append({"item_key": key, "source_version": VERSION,
                             "renderers": len(consumers), "effects": len({c["effect"] for c in consumers})})
    return receipts


def publish_presentation_bundle(data, cache):
    verify_presentation_sources(cache)
    receipts = []
    for cls in SOURCES:
        for prop in PRESENTATION_PROPERTIES:
            key, consumers = presentation_consumers(data, cls, prop)
            prior = data["stage2_active_dependency_worklist"]["items"][key]["control"]["version_proofs"][VERSION]
            refs = [str(SHADER_DIR / f) + "@" + COMMIT + "#sha256=" + h for f, h in SHADERS.items()]
            refs += [str(SOURCE_DIR / f) + "@" + COMMIT + "#sha256=" + h for f, h in EXTRA_SOURCES.items()]
            refs += native_renderer_refs()
            if (not version_rule_proven(prior) or
                    prior.get("writer") == "stage2_renderer_presentation_bundle_v1" and
                    not set(refs) <= set(prior["evidence_refs"])):
                publish_version_proof(data, key, VERSION, presentation_rule(cls, prop, consumers), refs,
                    ["tools/ue_asset_tool/tests/test_ue_stage2_renderer_policy_contract.py"],
                    "stage2_renderer_presentation_bundle_v1")
            receipts.append({"item_key": key, "source_version": VERSION,
                             "renderers": len(consumers), "effects": len({c["effect"] for c in consumers})})
    return receipts


def sprite_material_rule(prop, consumers):
    base = config_rule("NiagaraSpriteRendererProperties", "SourceMode", consumers)
    base.update(
        inputs="Saved Material pointer and MaterialUserParamBinding.Parameter with absent Name",
        defaults_overrides="Native FNiagaraUserParameterBinding(InMaterialDef) initializes Name=NAME_None; omitted ExportText Name retains this default. Saved Material may explicitly be None",
        ordering="GetUsedMaterials calls emitter FindBinding; invalid variable returns nullptr BEFORE override store lookup; then saved Material is appended",
        branch="Selected unnamed binding: IsValid requires Name!=NAME_None AND valid type; unnamed fails regardless of RegisteredTypeIndex. Thus user override cannot replace this material. General named route uses current override store and UMaterialInterface cast",
        outputs="Saved Material pointer, including nullptr for explicit None. No invented default material at this function; downstream material fallback/validation remains separate",
        time="Material selection when native renderer queries used materials; no particle lifetime clock",
        units="Typed resource pointer and parameter identifier; no inference from numeric type ID",
        space="NOT_APPLICABLE: resource selection does not transform particles",
        state="Saved binding and resource pointer; material shader behavior remains independently unresolved",
        side_effects="Select resource only; does NOT disable particle DynamicMaterial inputs or prove compiled material shader",
        resource_binding="Exact enabled renderer saved Material/UserParamBinding; missing Name constructor and native validity/selection chain source-checked",
        typed_external_inputs="For named bindings: emitter parent system, override store, UObject and UMaterialInterface cast; this selected unnamed branch rejects before lookup")
    return base


def publish_sprite_material_bundle(data, cache):
    refs = []
    for name, sha in {**EXTRA_SOURCES, **RESOURCE_SOURCES}.items():
        body = (cache / SOURCE_DIR / name).read_bytes()
        if hashlib.sha256(body).hexdigest() != sha:
            raise ValueError("MATERIAL_SELECTION_SOURCE_HASH_CHANGED:" + name)
        refs.append(str(SOURCE_DIR / name) + "@" + COMMIT + "#sha256=" + sha)
    bodies = {n: (cache / SOURCE_DIR / n).read_text() for n in (
        "NiagaraCommon.cpp", "NiagaraEmitterInstance.cpp", "NiagaraSpriteRendererProperties.cpp", "../Public/NiagaraTypes.h")}
    for name, anchor in (
        ("NiagaraCommon.cpp", "Parameter(InMaterialDef, NAME_None)"),
        ("NiagaraEmitterInstance.cpp", "if (!InVariable.IsValid())"),
        ("../Public/NiagaraTypes.h", "return Name != NAME_None && TypeDefHandle->IsValid();"),
        ("NiagaraSpriteRendererProperties.cpp", "OutMaterials.Add(MaterialInterface ? MaterialInterface : ToRawPtr(Material));")):
        if anchor not in bodies[name]:
            raise ValueError("MATERIAL_SELECTION_SOURCE_ANCHOR_CHANGED:" + name)
    consumers = []
    for effect in data["effects"]:
        if effect["saved_engine"] != VERSION:
            continue
        for emitter in effect["emitters"]:
            if not emitter["enabled"]:
                continue
            for renderer in emitter["renderers"]:
                p = renderer["source_properties"]
                if renderer["class"] != "/Script/Niagara.NiagaraSpriteRendererProperties" or p.get("bIsEnabled") != "True":
                    continue
                parameter = struct_fields(struct_fields(p["MaterialUserParamBinding"])["Parameter"])
                if set(parameter) != {"TypeDefHandle"} or not re.fullmatch(r"\(RegisteredTypeIndex=\d+\)", parameter["TypeDefHandle"]):
                    raise ValueError("MATERIAL_USER_BINDING_BRANCH_NOT_CERTIFIED:" + renderer["path"])
                material = p["Material"]
                if material != "None" and not re.fullmatch(r"/Script/Engine\.(Material|MaterialInstanceConstant)'/Game/[^']+'", material):
                    raise ValueError("MATERIAL_RESOURCE_POINTER_UNBOUND:" + renderer["path"])
                consumers.append({"effect": effect["asset_path"], "renderer": renderer["path"],
                                  "binding": p["MaterialUserParamBinding"], "material": material})
    receipts = []
    for prop in ("Material", "MaterialUserParamBinding"):
        key = "RENDERER_PROPERTY::/Script/Niagara.NiagaraSpriteRendererProperties::" + prop
        row = data["stage2_active_dependency_worklist"]["items"][key]
        expected = {e["asset_path"] for e in data["effects"] if e["saved_engine"] == VERSION} & set(row["effect_refs"])
        if not consumers or {c["effect"] for c in consumers} != expected:
            raise ValueError("MATERIAL_SELECTION_CONSUMER_JOIN_CHANGED:" + key)
        if not version_rule_proven(row["control"]["version_proofs"][VERSION]):
            publish_version_proof(data, key, VERSION, sprite_material_rule(prop, consumers), refs,
                ["tools/ue_asset_tool/tests/test_ue_stage2_renderer_policy_contract.py"],
                "stage2_sprite_material_selection_bundle_v1")
        receipts.append({"item_key": key, "source_version": VERSION, "renderers": len(consumers), "effects": len(expected)})
    return receipts


def sort_mode_rule(cls, consumers):
    base = rule(cls, "bSortOnlyWhenTranslucent", consumers)
    base.update(
        inputs="Selected saved SortMode None/ViewDistance, current position layout, blend gate and current view",
        defaults_overrides="Saved enum retained; no constructor default substituted. SortPrecision project/default rules remain separate input",
        branch="None: bNeedsSort=false but independent culling may still execute. ViewDistance: request sort only through previously certified blend gate AND position GPU offset!=INDEX_NONE; no custom attribute layout",
        outputs="ViewDistance orders far-to-near. Native CPU float keys use squared distance, sign-bit OR then complement; CPU comparator only OrderAsUint, no promised stable tie order. GPU uses length(distance vector), float-bit shifted or f32tof16 precision then complemented/masked/clamped; culled/out-of-range keys are maximum, EmitterKey ORed. Squared CPU distance vs GPU length must not be collapsed into bit-identical keys",
        ordering="Prepare particle renderer chooses position slot; native sort/cull dispatcher selects current CPU/GPU path. None is not equivalent to renderer SKIP",
        time="Keys depend on current view/particle positions each executed sort, not cached final order",
        units="CPU squared UE world distance; GPU UE world distance; uint sorting keys",
        space="Current native SortInfo/ViewOrigin or CameraPosition and actual particle simulation space; upstream local/LWC conversion remains separate input",
        state="Current sorted-index buffer or original population when sorting not requested",
        side_effects="Particle draw index ordering only; does not alter spawn count/lifetime. Culling and equal-key precision effects remain explicit",
        typed_external_inputs="Current particle float/half buffers and strides, current view, SortPrecision key mask/shift, emitter key, particle count, independent culling; selected enum excludes custom/depth sort branches")
    return base


def publish_sort_mode_bundle(data, cache):
    sources = {
        SOURCE_DIR / "NiagaraRenderer.cpp": "af3d63d04476c521d3c29a3bbdadc537990d124e1a13771fac58099972f7245d",
        SHADER_DIR / "NiagaraSortKeyGen.usf": "818b671faba9642870d1f4524b2990da9173ea179452d3bf97525c27bf666a20",
    }
    refs = native_renderer_refs()
    for path, sha in sources.items():
        if hashlib.sha256((cache / path).read_bytes()).hexdigest() != sha:
            raise ValueError("SORT_MODE_SOURCE_CHANGED:" + str(path))
        refs.append(str(path) + "@" + COMMIT + "#sha256=" + sha)
    receipts = []
    for cls in SOURCES:
        key = "RENDERER_PROPERTY::/Script/Niagara." + cls + "::SortMode"
        row = data["stage2_active_dependency_worklist"]["items"][key]
        consumers = []
        for e in data["effects"]:
            if e["saved_engine"] != VERSION:
                continue
            for m in e["emitters"]:
                if not m["enabled"]:
                    continue
                for r in m["renderers"]:
                    p = r["source_properties"]
                    if r["class"] != "/Script/Niagara." + cls or p.get("bIsEnabled") != "True":
                        continue
                    if p.get("SortMode") not in {"None", "ViewDistance"}:
                        raise ValueError("SORT_BRANCH_NOT_CERTIFIED:" + r["path"])
                    consumers.append({"effect": e["asset_path"], "renderer": r["path"],
                        "value": p["SortMode"], "blend_gate": p["bSortOnlyWhenTranslucent"], "precision": p["SortPrecision"]})
        expected = {e["asset_path"] for e in data["effects"] if e["saved_engine"] == VERSION} & set(row["effect_refs"])
        if not consumers or {c["effect"] for c in consumers} != expected:
            raise ValueError("SORT_CONSUMER_JOIN_CHANGED:" + key)
        if not version_rule_proven(row["control"]["version_proofs"][VERSION]):
            publish_version_proof(data, key, VERSION, sort_mode_rule(cls, consumers), refs,
                ["tools/ue_asset_tool/tests/test_ue_stage2_renderer_policy_contract.py"], "stage2_sort_mode_bundle_v1")
        receipts.append({"item_key": key, "source_version": VERSION, "renderers": len(consumers), "effects": len(expected)})
    return receipts


def struct_fields(raw):
    """Parse ExportText top-level fields, preserving nested values and strings."""
    if not raw.startswith("(") or not raw.endswith(")"):
        raise ValueError("BINDING_STRUCT_NOT_BRACKETED")
    fields, start, depth, quoted, escaped = {}, 1, 0, False, False
    for index, char in enumerate(raw[1:-1], 1):
        if escaped:
            escaped = False
        elif char == "\\" and quoted:
            escaped = True
        elif char == '"':
            quoted = not quoted
        elif not quoted:
            depth += (char == "(") - (char == ")")
            if depth < 0:
                raise ValueError("BINDING_STRUCT_DEPTH")
            if char == "," and depth == 0:
                key, value = raw[start:index].split("=", 1)
                if key in fields:
                    raise ValueError("BINDING_STRUCT_DUPLICATE_FIELD:" + key)
                fields[key] = value
                start = index + 1
    if depth or quoted:
        raise ValueError("BINDING_STRUCT_UNBALANCED")
    if start < len(raw) - 1:
        key, value = raw[start:-1].split("=", 1)
        if key in fields:
            raise ValueError("BINDING_STRUCT_DUPLICATE_FIELD:" + key)
        fields[key] = value
    return fields


def parse_particle_binding(raw):
    fields = struct_fields(raw)
    if (fields.get("bIsCachedParticleValue") != "True" or
            fields.get("BindingSourceMode", "ImplicitFromSource") not in {
                "ImplicitFromSource", "ExplicitParticles"}):
        raise ValueError("BINDING_NONPARTICLE_REQUIRES_SEPARATE_SOURCE_CONTRACT")
    variables = {name: struct_fields(fields[name]) for name in (
        "ParamMapVariable", "DataSetVariable", "RootVariable")}
    names = {name: json.loads(v["Name"]) for name, v in variables.items()}
    if (names["ParamMapVariable"] != "Particles." + names["DataSetVariable"] or
            names["RootVariable"] != names["DataSetVariable"] or not names["RootVariable"]):
        raise ValueError("BINDING_NAMESPACE_OR_ROOT_UNBOUND")
    handles = [v["TypeDefHandle"] for v in variables.values()]
    if len(set(handles)) != 1 or not re.fullmatch(r"\(RegisteredTypeIndex=\d+\)", handles[0]):
        raise ValueError("BINDING_TYPE_HANDLE_JOIN_CHANGED")
    return {"parameter_map_name": names["ParamMapVariable"],
            "dataset_name": names["DataSetVariable"], "source_type_handle": handles[0],
            "root_default_bytes": variables["RootVariable"].get("VarData", "OMITTED"),
            "source_text_sha256": hashlib.sha256(raw.encode()).hexdigest()}


def binding_sources(cache):
    texts = {}
    for name, expected in EXTRA_SOURCES.items():
        body = (cache / SOURCE_DIR / name).read_bytes()
        if hashlib.sha256(body).hexdigest() != expected:
            raise ValueError("BINDING_SOURCE_HASH_CHANGED:" + name)
        texts[name] = body.decode()
    layout = texts["NiagaraRendererProperties.cpp"]
    for needle in ("return InVariable.GetName() == Variable.GetName();",
                   "if (VariableBinding.IsParticleBinding())",
                   "VarInfo.DatasetOffset == Offset && VarInfo.bHalfType == bHalfVariable",
                   "GPULocation = CompiledData->SimTarget == ENiagaraSimTarget::CPUSim ? TotalVFComponents : Offset;",
                   "bUpload = false;"):
        if needle not in layout:
            raise ValueError("BINDING_LAYOUT_RULE_CHANGED:" + needle)
    if "return bBindingExistsOnSource && !bIsCachedParticleValue;" not in texts["../Public/NiagaraCommon.h"]:
        raise ValueError("BINDING_HOST_GATE_CHANGED")
    for needle in ("DataSetVariable = ParamMapVariable = (const FNiagaraVariableBase&)RootVariable;",
                   "bBindingExistsOnSource = false;", "Emitter->CanObtainParticleAttribute"):
        if needle not in texts["NiagaraCommon.cpp"]:
            raise ValueError("BINDING_CACHE_RULE_CHANGED:" + needle)
    return texts


def binding_slot(cls, prop):
    slot, typename, fallback = BINDINGS[prop]
    if prop.startswith("DynamicMaterial"):
        index = re.search(r"DynamicMaterial(\d*)Binding", prop).group(1) or "0"
        slot = ("DynamicParam" if cls == "NiagaraMeshRendererProperties" else "MaterialParam") + index
    return slot, typename, fallback


def binding_consumers(data, cls, prop):
    key = "RENDERER_PROPERTY::/Script/Niagara." + cls + "::" + prop
    row = data["stage2_active_dependency_worklist"]["items"].get(key)
    if row is None or VERSION not in row["source_versions"]:
        return None, []
    selected = []
    for effect in data["effects"]:
        if effect["saved_engine"] != VERSION:
            continue
        for emitter in effect["emitters"]:
            if not emitter["enabled"]:
                continue
            for renderer in emitter["renderers"]:
                props = renderer["source_properties"]
                if renderer["class"] != "/Script/Niagara." + cls or props.get("bIsEnabled") != "True":
                    continue
                if props.get("SourceMode") != "Particles":
                    raise ValueError("BINDING_EMITTER_MODE_REQUIRES_SEPARATE_CONTRACT:" + renderer["path"])
                binding = parse_particle_binding(props[prop])
                selected.append(dict(binding, effect=effect["asset_path"], renderer=renderer["path"]))
    expected = {e["asset_path"] for e in data["effects"] if e["saved_engine"] == VERSION} & set(row["effect_refs"])
    if not selected or {c["effect"] for c in selected} != expected:
        raise ValueError("BINDING_CONSUMER_JOIN_CHANGED:" + key)
    return key, selected


def binding_rule(cls, prop, consumers):
    slot, typename, fallback = binding_slot(cls, prop)
    return {
        "inputs": "Saved particle binding names and raw type handles, plus compiled dataset typed Variables/VariableLayouts and SimTarget",
        "defaults_overrides": "Native renderer fallback=" + fallback + "; RootVariable default bytes retained as provenance, NOT substituted for native fallback",
        "branch": "IsParticleBinding→dataset path; no host map bind for these particle consumers. Missing compiled data/name yields no layout entry; missing component offset yields INDEX_NONE. Custom sort layout includes sorting field; non-custom layout omits it",
        "ordering": "CacheValues resolves root/namespace/type; CacheFromCompiledData chooses VF slot; layout finalization publishes to render thread; current draw uniforms read layout offsets/defaults",
        "time": "Layout prepared from compiled data; particle buffers and draw view are current inputs, not cached final RGB",
        "units": "VF consumer " + slot + " expects " + typename + "; half vs float selected from compiled variable type; no inference from numeric registered-type ID",
        "space": "Position uses source local/world and LWC contracts; binding selection does not transform vectors or invent world state",
        "rng": "NOT_APPLICABLE: binding/layout producer draws no RNG",
        "state": "Renderer slot " + slot + "; compiled variable matched by NAME, actual component count/type/offset taken from compiled dataset. CPU upload packs selected columns; GPU uses real dataset offsets. Same offset and half-kind shares upload/location",
        "outputs": "Current attribute address or native fallback for slot " + slot + "; DynamicMaterial channels set corresponding validity mask only for successful dataset/host binding. Custom sort needs valid offset; no invented attribute value",
        "side_effects": "One upload per unique dataset offset+half-kind; renderer fallback selection, not final material evaluation or rendering parity",
        "resource_binding": "All enabled renderer paths joined to exact saved class/property/names; source_type_handle retained, not guessed as stable enum. Dataset values/types/layout supplied by existing compiled emitter dataset owner",
        "typed_external_inputs": "FNiagaraDataSetCompiledData Variables/VariableLayouts/SimTarget, typed current particle float/half buffers, sort layout/motion-vector policy; owner local-space transform/LWC tile and PivotInUVSpace where needed",
        "saved_consumers": consumers,
    }


def publish_binding_bundle(data, cache):
    texts = binding_sources(cache)
    receipts = []
    for cls in SOURCES:
        filename = cls + ".cpp"
        text = texts[filename]
        for prop in BINDINGS:
            key, consumers = binding_consumers(data, cls, prop)
            if not consumers:
                continue
            slot, _, _ = binding_slot(cls, prop)
            pattern = r"SetVariableFromBinding\(CompiledData, " + prop + r", ENiagara\w+VFLayout::" + slot + r"\)"
            if not re.search(pattern, text):
                raise ValueError("BINDING_VF_SLOT_SOURCE_JOIN_CHANGED:" + key)
            prior = data["stage2_active_dependency_worklist"]["items"][key]["control"]["version_proofs"][VERSION]
            refs = [str(SOURCE_DIR / name) + "@" + COMMIT + "#sha256=" + sha for name, sha in EXTRA_SOURCES.items()]
            refs += native_renderer_refs()
            refs += ["effects[].emitters[].renderers[].source_properties; exact particle namespace/type-handle/class consumer joins"]
            if (not version_rule_proven(prior) or
                    prior.get("writer") == "stage2_renderer_binding_bundle_v1" and
                    not set(refs) <= set(prior["evidence_refs"])):
                publish_version_proof(data, key, VERSION, binding_rule(cls, prop, consumers),
                    refs,
                    ["tools/ue_asset_tool/tests/test_ue_stage2_renderer_policy_contract.py"],
                    "stage2_renderer_binding_bundle_v1")
            receipts.append({"item_key": key, "source_version": VERSION, "slot": slot,
                             "renderers": len(consumers), "effects": len({c["effect"] for c in consumers})})
    return receipts


def verify_sources(cache):
    for filename, expected, needles in SOURCES.values():
        body = (cache / SOURCE_DIR / filename).read_bytes()
        if hashlib.sha256(body).hexdigest() != expected:
            raise ValueError("RENDERER_POLICY_SOURCE_HASH_CHANGED:" + filename)
        if any(needle not in body.decode() for needle in needles):
            raise ValueError("RENDERER_POLICY_SOURCE_ANCHOR_CHANGED:" + filename)


def saved_consumers(data, cls, prop):
    """Join every exact-version enabled renderer, never property-name-only proof."""
    selected = []
    for effect in data["effects"]:
        if effect["saved_engine"] != VERSION:
            continue
        for emitter in effect["emitters"]:
            if not emitter["enabled"]:
                continue
            for renderer in emitter["renderers"]:
                props = renderer["source_properties"]
                if (renderer["class"] != "/Script/Niagara." + cls or
                        props.get("bIsEnabled") != "True"):
                    continue
                value = props.get(prop)
                if value not in {"True", "False"}:
                    raise ValueError("RENDERER_POLICY_TYPED_BOOL_UNBOUND:" + renderer["path"])
                if prop == "bEnableCameraDistanceCulling" and value == "True":
                    for bound in ("MinCameraDistance", "MaxCameraDistance"):
                        try:
                            number = float(props[bound])
                        except (KeyError, ValueError):
                            raise ValueError("RENDERER_POLICY_DISTANCE_UNBOUND:" + renderer["path"])
                        if not (-float("inf") < number < float("inf")):
                            raise ValueError("RENDERER_POLICY_DISTANCE_NONFINITE:" + renderer["path"])
                selected.append({"effect": effect["asset_path"], "renderer": renderer["path"],
                                 "value": value,
                                 "dependent_saved_inputs": {k: props[k] for k in (
                                     "SourceMode", "SortMode", "MinCameraDistance", "MaxCameraDistance")
                                     if k in props}})
    key = "RENDERER_PROPERTY::/Script/Niagara." + cls + "::" + prop
    row = data["stage2_active_dependency_worklist"]["items"][key]
    expected = {e for e in row["effect_refs"] if next(
        x["saved_engine"] for x in data["effects"] if x["asset_path"] == e) == VERSION}
    if not selected or {c["effect"] for c in selected} != expected:
        raise ValueError("RENDERER_POLICY_CONSUMER_JOIN_CHANGED:" + key)
    return key, selected


def rule(cls, prop, consumers):
    mesh = cls == "NiagaraMeshRendererProperties"
    common = {
        "inputs": "Exact enabled renderer saved bool " + prop,
        "defaults_overrides": "Every selected saved value retained in consumer receipt; no constructor default substituted",
        "ordering": "Renderer construction copies saved policy; source-mode and runtime material/layout inputs gate downstream work",
        "time": "Policy cached at renderer construction; runtime preparation reevaluates particle-source/material/layout conditions",
        "units": "Typed boolean policy; distance range uses UE world units",
        "space": "No particle coordinate conversion performed by policy producer",
        "rng": "NOT_APPLICABLE: policy does not draw RNG",
        "state": "Renderer-local cached policy, not particle lifecycle or final appearance",
        "side_effects": "Sorting or distance-cull request only; does not prove full renderer execution",
        "resource_binding": "Exact saved enabled emitter→renderer class/path→property; independent materials and vertex layouts remain typed external inputs",
        "typed_external_inputs": "SourceMode/SortMode enums, MinCameraDistance/MaxCameraDistance floats, runtime material translucency/blend mode, available sorting attribute GPU offset and independent culling reasons; platform/GPU thresholds remain downstream inputs",
        "saved_consumers": consumers,
    }
    if prop == "bSortOnlyWhenTranslucent":
        common.update(
            branch=("In particle source mode: request_sort = SortMode!=None AND " +
                    ("(has_translucent_mesh_material OR !saved_flag)" if mesh else
                     "(blend in {AlphaComposite,AlphaHoldout,Translucent} OR !saved_flag)") +
                    "; final request additionally requires selected sort attribute GPU offset != INDEX_NONE. Emitter source does not enter particle-sort branch"),
            outputs="Boolean sort request; true flag does NOT force sorting. CustomAscending/CustomDecending choose custom attribute layout; other modes choose Position. Sorting keys/algorithm belong to SortMode consumer contract")
    else:
        common.update(
            branch="True loads saved MinCameraDistance/MaxCameraDistance into range; false keeps [0,FLT_MAX]. Other frustum/visibility/mesh culling reasons are independent",
            outputs=("Mesh true squares range and sets bEnableCulling=true; false does not turn independent culling off" if mesh else
                     "Sprite bEnableDistanceCulling=saved_flag; initializes bEnableCulling from it before visibility logic. True range passed to sorting/culling; false is not unconditional visibility"))
    return common


COMPONENT_GATE_PROPERTIES = ("EnabledBinding", "RendererEnabledBinding",
                             "RendererVisibility", "RendererVisibilityTagBinding",
                             "bIsEnabled", "SortOrderHint")
COMPONENT_SOURCES = {
    "NiagaraRendererComponents.cpp": "ed0f11e49dcf0a0fdc8f66deff3682e92c84d52459115b281a72769452e4f439",
    "NiagaraComponentRendererProperties.cpp": "22d27e66d36002255661234a8f7cdff9f012e79d4b35bdbe65d6ee8a4f4e4c30",
    "../Public/NiagaraComponentRendererProperties.h": "fecde1e5acaac0c508db63a8c43b838a594a84bc7de8ed3abb3fb432554d7028",
}


def component_gate_consumers(data, prop):
    key = "RENDERER_PROPERTY::/Script/Niagara.NiagaraComponentRendererProperties::" + prop
    row = data["stage2_active_dependency_worklist"]["items"][key]
    selected = []
    for effect in data["effects"]:
        if effect["saved_engine"] != VERSION:
            continue
        for emitter in effect["emitters"]:
            for renderer in emitter["renderers"]:
                props = renderer["source_properties"]
                if (not emitter["enabled"] or props.get("bIsEnabled") != "True" or
                        renderer["class"] != "/Script/Niagara.NiagaraComponentRendererProperties"):
                    continue
                value = props[prop]
                if prop in {"EnabledBinding", "RendererVisibilityTagBinding"}:
                    parsed = parse_particle_binding(value)
                    expected = "ComponentsEnabled" if prop == "EnabledBinding" else "VisibilityTag"
                    if parsed["dataset_name"] != expected:
                        raise ValueError("COMPONENT_GATE_SELECTED_BINDING_CHANGED:" + renderer["path"])
                elif prop == "RendererEnabledBinding":
                    fields = struct_fields(value)
                    if any("Name" in struct_fields(fields[n]) for n in (
                            "ParamMapVariable", "DataSetVariable", "RootVariable", "BoundVariable")):
                        raise ValueError("COMPONENT_GATE_NAMED_ENABLE_UNASSESSED:" + renderer["path"])
                elif prop in {"RendererVisibility", "SortOrderHint"}:
                    if not re.fullmatch(r"-?\d+", value) or not -2**31 <= int(value) < 2**31:
                        raise ValueError("COMPONENT_GATE_INT32_UNBOUND:" + renderer["path"])
                elif prop == "MotionVectorSetting":
                    if value not in {"AutoDetect", "Precise", "Approximate", "Disable"}:
                        raise ValueError("COMPONENT_MOTION_ENUM_UNKNOWN:" + renderer["path"])
                elif value != "True":
                    raise ValueError("COMPONENT_GATE_ENABLED_CHANGED:" + renderer["path"])
                selected.append({"effect": effect["asset_path"], "renderer": renderer["path"],
                                 "value": value})
    expected = {e["asset_path"] for e in data["effects"]
                if e["saved_engine"] == VERSION and e["asset_path"] in row["effect_refs"]}
    if not selected or {c["effect"] for c in selected} != expected:
        raise ValueError("COMPONENT_GATE_CONSUMER_JOIN_CHANGED:" + key)
    return key, selected


def component_gate_rule(prop, consumers):
    rule = {
        "inputs": "Exact saved ComponentRenderer " + prop + "; enabled emitter/class/path join",
        "defaults_overrides": "Saved consumer values retained; no component template/host activation invented",
        "branch": "CPU component side-effect consumer; system/template/attach component must exist; GPUComputeSim returns before reading particles",
        "ordering": "Enumeration gate first; PostSystemTick reads renderer enable and current particle dataset, filters each particle before pool assignment/property binding/activation",
        "time": "PostSystemTick_GameThread current dataset; not raster fragment or particle simulation update",
        "units": "Typed bool or int32 binding/policy; serialized registered type handles retained, not global type IDs",
        "space": "No transform computed by these predicates; property/LWC conversion remains separate",
        "rng": "NOT_APPLICABLE: no random draw", "state": "Current dataset and renderer-bound parameter store",
        "outputs": "Component particle eligibility, not proof of camera shake, rendered pixels or host scene activation",
        "side_effects": "Rejected particle does not enter subsequent component acquisition; lifecycle/property setters and camera-shake host behavior remain separate",
        "resource_binding": "UNiagaraComponentRendererProperties inherits renderer properties; CPU-only simulation support; actual template/attach component/current dataset required",
        "typed_external_inputs": "Host system/template/attach component, CPU target, current bool ComponentsEnabled and optional int32 VisibilityTag, platform policies and other activation gates",
        "saved_consumers": consumers,
    }
    if prop == "EnabledBinding":
        rule.update(branch="After host/CPU prerequisites: rendererEnabled && EnabledAccessor.GetSafe(particle,true). Missing bool reader value defaults true; false rejects before pool assignment",
                    outputs="Per-particle enable predicate from current dataset; RootVariable bytes are NOT injected as reader fallback")
    elif prop == "RendererEnabledBinding":
        rule.update(branch="All selected bindings have no named variable; IsValid false skips bound-store lookup and returns true. This does not override per-particle enable/visibility or host prerequisites",
                    outputs="Renderer enable gate true for selected unnamed binding, NOT unconditional component activation")
    elif prop in {"RendererVisibility", "RendererVisibilityTagBinding"}:
        rule.update(branch="Only after renderer/per-particle enabled: valid VisibilityTag reader requires GetSafe(particle,0)==saved RendererVisibility; missing reader bypasses tag predicate. Not mesh/sprite GPU culling offsets",
                    outputs="Optional current int32 tag equality; missing attribute is NOT replaced by RootVariable serialized default")
    elif prop == "bIsEnabled":
        rule.update(branch="Inherited GetIsEnabled returns saved bool. ForEachEnabledRenderer requires non-null pointer, enabled and supported simulation target; component supports CPUSim only",
                    time="Versioned emitter renderer enumeration/creation; no particle clock or final frame scheduling implied",
                    ordering="Versioned renderer enumeration gate, before renderer creation; runtime post-tick gates remain independent",
                    outputs="Renderer enumeration eligibility only; enabled does not prove component instantiated or effect executed")
    elif prop == "SortOrderHint":
        rule.update(branch="ComputeRenderersDrawOrder collects ForEachEnabledRenderer hints and original enumeration indices; sorts ascending by hint, no stable equal-key promise",
                    time="System ComputeRenderersDrawOrder rebuild; no host component tick clock implied",
                    ordering="System render-submission index permutation; NOT a promise about PostSystemTick component side-effect order",
                    outputs="Renderer draw-order permutation, not particle simulation, host component tick or camera-shake timing")
    else:
        raise ValueError("COMPONENT_GATE_PROPERTY_UNASSESSED:" + prop)
    return rule


def publish_component_motion_bundle(data, cache):
    """Base renderer flag only, not sprite/mesh precise-attribute layout."""
    sources = {**COMPONENT_SOURCES, "NiagaraRenderer.cpp": CONFIG_SOURCES["NiagaraRenderer.cpp"],
               "NiagaraRendererProperties.cpp": EXTRA_SOURCES["NiagaraRendererProperties.cpp"]}
    for name, expected in sources.items():
        if hashlib.sha256((cache / SOURCE_DIR / name).read_bytes()).hexdigest() != expected:
            raise ValueError("COMPONENT_MOTION_SOURCE_CHANGED:" + name)
    renderer = (cache / SOURCE_DIR / "NiagaraRenderer.cpp").read_text()
    component = (cache / SOURCE_DIR / "NiagaraRendererComponents.cpp").read_text()
    properties = (cache / SOURCE_DIR / "NiagaraComponentRendererProperties.cpp").read_text()
    inherited = (cache / SOURCE_DIR / "NiagaraRendererProperties.cpp").read_text()
    if ("bMotionBlurEnabled(InProps ? InProps->MotionVectorSetting != ENiagaraRendererMotionVectorSetting::Disable : false)" not in renderer
            or ": FNiagaraRenderer(FeatureLevel, InProps, Emitter)" not in component
            or "new FNiagaraRendererComponents(FeatureLevel, this, Emitter)" not in properties
            or "return MotionVectorSetting == ENiagaraRendererMotionVectorSetting::Precise;" not in inherited
            or "DefaultRendererMotionVectorSetting == ENiagaraDefaultRendererMotionVectorSetting::Precise" not in inherited):
        raise ValueError("COMPONENT_MOTION_CONSTRUCTOR_ROUTE_CHANGED")
    key, selected = component_gate_consumers(data, "MotionVectorSetting")
    rule = component_gate_rule("bIsEnabled", selected)
    rule.update(inputs="Selected component renderer MotionVectorSetting and non-null InProps at native construction",
        defaults_overrides="Actual saved enum joined to enabled class/version; no guessed project default",
        branch="Base constructor bMotionBlurEnabled=(InProps && MotionVectorSetting!=Disable); AutoDetect/Precise/Approximate true, Disable false. Null props false. Separate inherited NeedsPreciseMotionVectors query: AutoDetect uses project default==Precise, explicit uses saved==Precise; no claim that component calls the query",
        ordering="Component CreateEmitterRenderer constructs FNiagaraRendererComponents, which invokes FNiagaraRenderer base constructor before Initialize",
        time="Native renderer construction, not each particle update or a new effect clock",
        units="Typed enum -> boolean", state="Base renderer motion-blur flag; scene-component/render proxy state remains separate",
        outputs="Base bMotionBlurEnabled flag only; NOT a proof of motion-vector raster pass or host component velocity",
        side_effects="No birth, RNG, color or geometry changes certified by this flag",
        resource_binding="Component native constructor chain; NOT sprite/mesh Num_Max previous-attribute layout or NeedsPreciseMotionVectors project query",
        typed_external_inputs="Actual host scene component/template/proxy velocity and renderer lifetime remain independent; project default is required only if inherited precise query is called, not consumed by constructor boolean")
    refs = [str(SOURCE_DIR/n)+"@"+COMMIT+"#sha256="+h for n,h in sources.items()]
    publish_version_proof(data,key,VERSION,rule,refs,
        ["tools/ue_asset_tool/tests/test_ue_stage2_component_motion_contract.py"],"stage2_component_motion_contract_v1")
    return {"item_key":key,"renderers":len(selected),"effects":len({c["effect"] for c in selected})}


def publish_component_gate_bundle(data, cache):
    sources = {**COMPONENT_SOURCES, "NiagaraRenderer.cpp": CONFIG_SOURCES["NiagaraRenderer.cpp"],
               "NiagaraSystem.cpp": CONFIG_SOURCES["NiagaraSystem.cpp"],
               "../Classes/NiagaraEmitter.h": CONFIG_SOURCES["../Classes/NiagaraEmitter.h"],
               "../Public/NiagaraRendererProperties.h": CONFIG_SOURCES["../Public/NiagaraRendererProperties.h"]}
    for name, expected in sources.items():
        if hashlib.sha256((cache / SOURCE_DIR / name).read_bytes()).hexdigest() != expected:
            raise ValueError("COMPONENT_GATE_SOURCE_CHANGED:" + name)
    refs = [str(SOURCE_DIR / n) + "@" + COMMIT + "#sha256=" + h for n, h in sources.items()]
    receipts = []
    for prop in COMPONENT_GATE_PROPERTIES:
        key, consumers = component_gate_consumers(data, prop)
        proof = data["stage2_active_dependency_worklist"]["items"][key]["control"]["version_proofs"][VERSION]
        if not version_rule_proven(proof):
            publish_version_proof(data, key, VERSION, component_gate_rule(prop, consumers), refs,
                                  ["test_ue_stage2_renderer_policy_contract.py:component_gate"],
                                  "ue_stage2_component_gate_bundle_v1")
        receipts.append({"item_key": key, "consumers": consumers})
    return receipts


COMPONENT_PROPERTY_BINDINGS_SHA = "7c290cff9e2325715a12615e7137486d114628c45cc4a88b69f4498dfe02a92f"


def component_property_consumers(data):
    key = "RENDERER_PROPERTY::/Script/Niagara.NiagaraComponentRendererProperties::PropertyBindings"
    row = data["stage2_active_dependency_worklist"]["items"][key]
    selected = []
    for effect in data["effects"]:
        if effect["saved_engine"] != VERSION:
            continue
        for emitter in effect["emitters"]:
            for renderer in emitter["renderers"]:
                props = renderer["source_properties"]
                if not emitter["enabled"] or props.get("bIsEnabled") != "True" or renderer["class"] != "/Script/Niagara.NiagaraComponentRendererProperties":
                    continue
                raw = props["PropertyBindings"]
                if hashlib.sha256(raw.encode()).hexdigest() != COMPONENT_PROPERTY_BINDINGS_SHA:
                    raise ValueError("COMPONENT_PROPERTY_SAVED_BINDING_CHANGED:" + renderer["path"])
                selected.append({"effect":effect["asset_path"],"renderer":renderer["path"],
                                 "source_text_sha256":COMPONENT_PROPERTY_BINDINGS_SHA,"value":raw})
    expected = {e["asset_path"] for e in data["effects"] if e["saved_engine"] == VERSION and e["asset_path"] in row["effect_refs"]}
    if not selected or {c["effect"] for c in selected} != expected:
        raise ValueError("COMPONENT_PROPERTY_CONSUMER_JOIN_CHANGED")
    return key,selected


def component_property_rule(consumers):
    return {
        "inputs":"Ordered saved PropertyBindings: Particles.Scale→RelativeScale3D then Particles.Position→RelativeLocation; both target CoreUObject.Vector; exact source registered handles retained, not portable type IDs",
        "defaults_overrides":"Current dataset values, not RootVariable bytes; template/host/setter mapping and reflected resolved source types are explicit inputs",
        "branch":"Missing setter-map entry, invalid dataset variable or missing dataset attribute skips that binding, not writes zero. Selected supported source types read current value. Valid differing target type converts unless ignored; unfriendly top-level struct forces conversion",
        "ordering":"PostSystemTick after CPU/admission/pool acquisition, before Activate: iterate saved bindings in order; SetVariableByType→resolve target→ConvertVariableToType→setter or property memory branch",
        "time":"Current dataset at PostSystemTick_GameThread; not particle update or material shader clock",
        "units":"Scale dimensionless; Position caller simulation units. Vec3f→FVector widens; Position→FVector uses LWC conversion, not generic vector widening",
        "space":"Converter=SystemInstance.GetLWCConverter(emitter.bLocalSpace); Position uses ConvertSimulationPositionToWorld. Actual component template absolute/relative flags and parent transforms remain required; no universal local==world assumption",
        "rng":"NOT_APPLICABLE: no random draw",
        "state":"Existing acquired component and PropertyAddressMapping; setter discovery built from actual template reflection, not invented camera-shake implementation",
        "outputs":"Selected component scale/location property updates; not proof of resulting camera shake, scene activation or rendered pixels",
        "side_effects":"Metadata setter first then Set/K2_Set; mismatched first input can use source type or discard setter. Valid callable invokes ProcessEvent with saved/default parameter initialization; absent callable uses property memory if found. Host reaction remains external",
        "resource_binding":"Exact four enabled ComponentRenderer consumers joined to three UE5.1.1 effects; resolved current dataset type+template reflection+setter mapping required",
        "typed_external_inputs":"Actual FNiagaraTypeDefinition for source handles, current dataset/history, host template/setter/defaults, LWC converter and local-space flag; shader/cook/resource and original UE5.0 remain independent",
        "saved_consumers":consumers,
    }


def publish_component_property_bundle(data, cache):
    for name,digest in COMPONENT_SOURCES.items():
        if hashlib.sha256((cache/SOURCE_DIR/name).read_bytes()).hexdigest() != digest:
            raise ValueError("COMPONENT_PROPERTY_SOURCE_CHANGED:" + name)
    body=(cache/SOURCE_DIR/"NiagaraRendererComponents.cpp").read_text()
    for needle in ("Data.HasVariable(DataVariable)","SetVariableByType(DataVariable, Data, ParticleIndex);",
                   "LwcConverter.ConvertSimulationPositionToWorld(SourceVariable.GetValue<FNiagaraPosition>())",
                   "TickPropertyBindings(Properties, SceneComponent, Data, ParticleIndex, PoolEntry, LwcConverter);"):
        if needle not in body:raise ValueError("COMPONENT_PROPERTY_SOURCE_RULE_CHANGED")
    key,consumers=component_property_consumers(data)
    prior=data["stage2_active_dependency_worklist"]["items"][key]["control"]["version_proofs"][VERSION]
    if not version_rule_proven(prior):
        refs=[str(SOURCE_DIR/n)+"@"+COMMIT+"#sha256="+h for n,h in COMPONENT_SOURCES.items()]
        publish_version_proof(data,key,VERSION,component_property_rule(consumers),refs,
                              ["tools/ue_asset_tool/tests/test_ue_stage2_renderer_policy_contract.py:component_property"],
                              "ue_stage2_component_property_bundle_v1")
    return [{"item_key":key,"consumers":consumers}]


def validate_component_lifecycle(properties, path):
    expected = {"ComponentCountLimit": "1", "bAssignComponentsOnParticleID": "True",
                "bOnlyActivateNewlyAquiredComponents": "True",
                "bCreateComponentFirstParticleFrame": "False",
                "bOnlyCreateComponentsOnParticleSpawn": "True"}
    if any(properties.get(k) != v for k,v in expected.items()):
        raise ValueError("COMPONENT_LIFECYCLE_POLICY_CHANGED:" + path)


def component_lifecycle_rule(consumers):
    rule = component_property_rule(consumers)
    rule.update({
        "inputs": "Selected enabled CPUSim ComponentRenderer, actual post-load template and policy, current CPU dataset/UniqueID/ComponentsEnabled/VisibilityTag, attach component and pool",
        "defaults_overrides": "All four selected consumers: limit1, assignByID=true, onlyActivateNewlyAcquired=true, bCreateComponentFirstParticleFrame=false. Deprecated bOnlyCreateComponentsOnParticleSpawn=true is separate; PostLoad migrates it only for old custom versions. Never substitute legacy flag for current loaded flag",
        "branch": "Host system/template/attach prerequisites and CPU target first; GPU target returns. Existing enable/tag contracts admit particles. Selected actual new flag=false means no first-frame-only acquire restriction. Reuse assigned ID, then free slot, else duplicate template subject to component count limit",
        "ordering": "Release dead/disabled ID assignments before acquisition; duplicate attaches/registers/adds tick prerequisite; property bindings run before activation; activate(false) only for newly acquired/inactive selected component; assign ID/time; unused deactivate/hide or destroy; completion resets pool/owned actor",
        "time": "Game-thread PostSystemTick consumes current dataset. LastActiveTime and inactivity use World.GetRealTimeSeconds; destruction at elapsed>=runtime GNiagaraComponentRenderPoolInactiveTimeLimit(default5s), not particle age or nominal simulation delta",
        "units": "Count and particle ID integers; inactivity seconds; property conversion has its separately certified LWC/type contract",
        "state": "Pool entries weak component references, LastAssignedToParticleID, LastActiveTime and optional transient spawned owner. Externally destroyed components are recreated from template; no shared cross-renderer singleton component implied",
        "outputs": "Source allocation/property-update/activation/deactivation/destruction calls for selected component renderer class; not camera-shake response, rendered pixels or SOLUM execution",
        "side_effects": "SceneComponent lifecycle and host setter calls are real external side effects, not raster draws. Host camera/world and CameraShake class behavior remain independent typed dependencies. No visible-effect or backend parity credit",
        "resource_binding": "Exact four enabled CPUSim renderer instances/three UE5.1.1 effects; template component identity retained per consumer; property/gate/motion contracts remain independent proofs",
        "typed_external_inputs": "Actual host world/attach/owner/template reflection, current dataset attributes/IDs, setter mapping, LWC converter, runtime inactive-time CVar, camera/CameraShake behavior. Missing prerequisites cause native no-op, not fabricated components",
    })
    return rule


def verify_component_raw_owner(actual, selected):
    targets = [p.get("value_ue_text") for p in actual["selected_data"]["properties"] if p["name"] == "SimTarget"]
    if (actual["enabled"] is not True or selected["enabled"] is not True
            or actual["instance"] != selected["instance"]
            or actual["selected_version"] != selected["selected_version"]
            or targets != ["CPUSim"] or selected["sim_target"] != "CPUSim"):
        raise ValueError("COMPONENT_CLASS_RAW_OWNER_JOIN_CHANGED")


def publish_component_class_bundle(data, cache, inputs_cache):
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT:
        raise ValueError("COMPONENT_CLASS_SOURCE_COMMIT_CHANGED")
    for name,digest in COMPONENT_SOURCES.items():
        if hashlib.sha256((cache/SOURCE_DIR/name).read_bytes()).hexdigest() != digest:
            raise ValueError("COMPONENT_CLASS_SOURCE_CHANGED:" + name)
    body = (cache/SOURCE_DIR/"NiagaraRendererComponents.cpp").read_text()
    properties = (cache/SOURCE_DIR/"NiagaraComponentRendererProperties.cpp").read_text()
    for needle in ("SimTarget == ENiagaraSimTarget::GPUComputeSim", "GetRealTimeSeconds()",
                   "PoolIndex == -1 && Properties->bCreateComponentFirstParticleFrame",
                   "ComponentCount + ParticlesWithComponents.Num() >= MaxComponents",
                   "DuplicateObject<USceneComponent>(Properties->TemplateComponent, OwnerActor)",
                   "SceneComponent->AddTickPrerequisiteComponent(AttachComponent);",
                   "TickPropertyBindings(Properties, SceneComponent, Data, ParticleIndex, PoolEntry, LwcConverter);",
                   "SceneComponent->Activate(false);", "(CurrentTime - PoolEntry.LastActiveTime) >= GNiagaraComponentRenderPoolInactiveTimeLimit",
                   "ResetComponentPool(true);"):
        if needle not in body:
            raise ValueError("COMPONENT_CLASS_SOURCE_ROUTE_CHANGED:" + needle)
    if ("FNiagaraCustomVersion::ComponentRendererSpawnProperty" not in properties
            or "bCreateComponentFirstParticleFrame = bOnlyCreateComponentsOnParticleSpawn_DEPRECATED;" not in properties):
        raise ValueError("COMPONENT_CLASS_MIGRATION_CHANGED")
    if inputs_cache is None:
        raise ValueError("COMPONENT_CLASS_RAW_INPUT_CACHE_REQUIRED")
    manifest = json.loads((inputs_cache / "manifest.json").read_text())
    if manifest.get("archive_sha256") != "ba47fc0bdb66b92a4f6e9d61f4996bec7334c392278c8bebca7d916d6861f613":
        raise ValueError("COMPONENT_CLASS_ARCHIVE_IDENTITY_CHANGED")
    documents = {}
    for entry in manifest["files"]:
        if Path(entry["file"]).name != entry["file"]:
            raise ValueError("COMPONENT_CLASS_INPUT_PATH_UNSAFE")
        raw = (inputs_cache / entry["file"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != entry["raw_sha256"]:
            raise ValueError("COMPONENT_CLASS_RAW_INPUT_HASH_CHANGED")
        doc = json.loads(raw)
        if (not re.fullmatch(r"5\.1\.1-23901901\s*\+{2,3}UE5\+Release-5\.1", doc["engine_version"])
                or doc["system"]["path"] != entry["system_path"]):
            raise ValueError("COMPONENT_CLASS_RAW_SYSTEM_VERSION_CHANGED")
        joined = [(r["path"], (emitter,r)) for emitter in doc["emitters"] for r in emitter["renderers"]]
        if len(dict(joined)) != len(joined):
            raise ValueError("COMPONENT_CLASS_DUPLICATE_RAW_RENDERER")
        documents[entry["system_path"]] = dict(joined)
    if len(documents) != 3:
        raise ValueError("COMPONENT_CLASS_RAW_INPUT_SCOPE_CHANGED")
    key = "RENDERER_CLASS::/Script/Niagara.NiagaraComponentRendererProperties"
    row = data["stage2_active_dependency_worklist"]["items"][key]
    consumers = []
    for effect in data["effects"]:
        if effect["saved_engine"] != VERSION:
            continue
        for emitter in effect["emitters"]:
            for renderer in emitter["renderers"]:
                saved = renderer["source_properties"]
                if (not emitter["enabled"] or saved.get("bIsEnabled") != "True"
                        or renderer["class"] != row["key"]):
                    continue
                joined = documents[effect["asset_path"]].get(renderer["path"])
                if joined is None:
                    raise ValueError("COMPONENT_CLASS_RAW_RENDERER_JOIN_CHANGED")
                actual_owner, actual = joined
                verify_component_raw_owner(actual_owner, emitter)
                if actual["class"] != renderer["class"]:
                    raise ValueError("COMPONENT_CLASS_RAW_RENDERER_JOIN_CHANGED")
                p = {v["name"]:v.get("value_ue_text") for v in actual["properties"]}
                if any(p.get(k) != v for k,v in saved.items()):
                    raise ValueError("COMPONENT_CLASS_SAVED_PROPERTY_JOIN_CHANGED")
                if emitter["sim_target"] != "CPUSim" or not p.get("TemplateComponent") or p["TemplateComponent"] == "None":
                    raise ValueError("COMPONENT_CLASS_SELECTED_HOST_CHANGED:" + renderer["path"])
                validate_component_lifecycle(p, renderer["path"])
                consumers.append({"effect":effect["asset_path"],"emitter":emitter["instance"],
                                  "renderer":renderer["path"],"template":p["TemplateComponent"],
                                  "effective_first_frame_only":False,"deprecated_only_on_spawn":True})
    expected = {e["asset_path"] for e in data["effects"] if e["saved_engine"] == VERSION and e["asset_path"] in row["effect_refs"]}
    if len(consumers) != 4 or {c["effect"] for c in consumers} != expected or len(expected) != 3:
        raise ValueError("COMPONENT_CLASS_SELECTED_SCOPE_CHANGED")
    refs = [str(SOURCE_DIR/n)+"@"+COMMIT+"#sha256="+h for n,h in COMPONENT_SOURCES.items()]
    refs += ["RAW_EDITOR_ROOT:"+r["source_member"]+":sha256="+r["raw_sha256"] for r in manifest["files"]]
    publish_version_proof(data,key,VERSION,component_lifecycle_rule(consumers),refs,
                          ["test_ue_stage2_renderer_policy_contract.py:component_lifecycle"],
                          "ue_stage2_component_class_contract_v1")
    data["stage2_component_class_contract_v1"] = {
        "status":"SOURCE_ALLOCATION_LIFECYCLE_PASS_NOT_CAMERA_EFFECT",
        "consumers":consumers,"limits":"Host camera/world/template behavior and observed execution remain independent"}
    legacy = data.get("stage2_component_renderer_source_contract")
    if legacy:
        legacy["selected_properties_common_to_all_four"]["bCreateComponentFirstParticleFrame"] = False
        legacy["effective_policy_note"] = "Current loaded new flag=false; deprecated true is NOT effective first-frame policy"
    return derive(data)


def build(data, cache):
    if data["stage2_native_source_batch"]["ue_commit"] != COMMIT:
        raise ValueError("RENDERER_POLICY_SOURCE_COMMIT_CHANGED")
    verify_sources(cache)
    receipts = []
    for cls, (filename, expected, _) in SOURCES.items():
        for prop in PROPERTIES:
            key, consumers = saved_consumers(data, cls, prop)
            prior = data["stage2_active_dependency_worklist"]["items"][key]["control"]["version_proofs"][VERSION]
            if not version_rule_proven(prior):
                publish_version_proof(data, key, VERSION, rule(cls, prop, consumers),
                    [str(SOURCE_DIR / filename) + "@" + COMMIT + "#sha256=" + expected,
                     "effects[].emitters[].renderers[].source_properties; exact enabled consumer join"],
                    ["tools/ue_asset_tool/tests/test_ue_stage2_renderer_policy_contract.py"],
                    "stage2_renderer_policy_contract_v1")
            receipts.append({"item_key": key, "source_version": VERSION,
                             "renderers": len(consumers), "effects": len({c["effect"] for c in consumers})})
    data["stage2_renderer_policy_contract_v1"] = {
        "status": "SOURCE_POLICY_PASS_NOT_RENDERER_PARITY", "ue_commit": COMMIT,
        "receipts": receipts, "limits": "Original UE5.0 untouched; material, shader, sort algorithm and full rendering remain separate requirements"}
    data["stage2_renderer_binding_bundle_v1"] = {
        "status": "SOURCE_BINDING_LAYOUT_RULES_PASS_NOT_RENDERER_PARITY",
        "ue_commit": COMMIT, "receipts": publish_binding_bundle(data, cache),
        "limits": "Particle current bindings only. UE5.0, previous-frame, host-only, visibility/mesh-index/component bindings and full shader consumers remain separate contracts"}
    data["stage2_renderer_presentation_bundle_v1"] = {
        "status": "SOURCE_ATLAS_PRECISION_RULES_PASS_NOT_VISUAL_PARITY",
        "ue_commit": COMMIT, "receipts": publish_presentation_bundle(data, cache),
        "limits": "Exact UE5.1.1 source formulas; material texture addressing/selected shaders and original5.0 remain separate"}
    data["stage2_renderer_config_bundle_v1"] = {
        "status": "SOURCE_SELECTED_CONFIG_BRANCHES_PASS_NOT_RENDERER_PARITY",
        "ue_commit": COMMIT, "receipts": publish_config_bundle(data, cache),
        "limits": "Selected fixed branches only; current simulation/material/presentation and original5.0 contracts remain separate"}
    data["stage2_sprite_material_selection_bundle_v1"] = {
        "status": "SOURCE_RESOURCE_SELECTION_PASS_NOT_MATERIAL_SHADER_PARITY",
        "ue_commit": COMMIT, "receipts": publish_sprite_material_bundle(data, cache),
        "limits": "Selected unnamed bindings only; material shader/dependency and downstream fallback remain separate"}
    data["stage2_sort_mode_bundle_v1"] = {
        "status": "SOURCE_SELECTED_SORT_MODE_RULE_PASS_NOT_FRAME_PARITY",
        "ue_commit": COMMIT, "receipts": publish_sort_mode_bundle(data, cache),
        "limits": "None/ViewDistance selected rules only; actual dispatch/culling/transform inputs and tie equivalence remain separate"}
    data["stage2_component_gate_bundle_v1"] = {
        "status": "UE511_COMPONENT_SELECTION_PREDICATES_PROVEN_NOT_HOST_EFFECT",
        "receipts": publish_component_gate_bundle(data, cache),
        "limits": "MotionVectorSetting/PropertyBindings/component lifetime/host camera-shake/materials remain independent; no UE5.0 promotion or SOLUM execution proof"}
    data["stage2_component_property_bundle_v1"] = {
        "status":"UE511_SELECTED_COMPONENT_PROPERTY_ROUTE_PROVEN_NOT_HOST_EFFECT",
        "receipts":publish_component_property_bundle(data,cache),
        "limits":"Reflected source type/LWC/template/setter inputs remain external; camera shake, motion vectors, component lifetime and host execution remain independent"}
    data["stage2_component_motion_bundle_v1"] = {
        "status":"BASE_CONSTRUCTOR_FLAG_PROVEN_NOT_MOTION_PASS",
        "receipt":publish_component_motion_bundle(data,cache)}
    return derive(data)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", type=Path, required=True)
    parser.add_argument("--source-cache-root", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--component-class-only", action="store_true")
    parser.add_argument("--component-inputs-cache", type=Path)
    args = parser.parse_args()
    original = args.requirements.read_bytes()
    result = (publish_component_class_bundle(json.loads(original), args.source_cache_root, args.component_inputs_cache)
              if args.component_class_only else build(json.loads(original), args.source_cache_root))
    if args.write:
        write_atomic(args.requirements, original, result)
    print_status(result)


if __name__ == "__main__":
    main()
