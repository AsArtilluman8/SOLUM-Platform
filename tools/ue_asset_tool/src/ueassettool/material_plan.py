"""Output-rooted material execution plan. No shader/execution claims from traversal."""
from collections import Counter
import math
import re
from pathlib import Path
from .errors import UEAssetError


def source_matches_game_reference(document, reference):
    """Match a decoded root to a /Game reference when UE serialized package name is None.

    The source file must have the exact content-relative path and asset basename;
    no fuzzy asset-name or directory search participates in this identity proof.
    """
    if not isinstance(reference, str) or not reference.startswith("/Game/"):
        return False
    package, separator, asset = reference.rpartition(".")
    if not separator or not package or asset != package.rsplit("/", 1)[-1]:
        return False
    source = document.get("source", {}).get("path")
    return (document.get("status") == "VERIFIED"
            and isinstance(source, str)
            and source.replace("\\", "/").endswith(package[len("/Game"):] + ".uasset"))


def source_matches_mount_reference(document, reference, mount_roots=None):
    """Resolve a non-Game identity only against an explicitly supplied mount.

    A cooked package can serialize its own name as ``None``.  Its basename is
    not proof of an arbitrary Engine/Niagara asset: the caller must supply the
    exact content root, and the decoded source path must match that root.
    """
    if source_matches_game_reference(document, reference):
        return True
    if not isinstance(reference, str) or not reference.startswith("/"):
        return False
    package, dot, asset = reference.rpartition(".")
    components = package.strip("/").split("/")
    if (not dot or len(components) < 2 or asset.casefold() != components[-1].casefold()
            or any(part in ("", ".", "..") or "\\" in part for part in components)):
        return False
    mount, relative = components[0], components[1:]
    root = (mount_roots or {}).get(mount)
    source = document.get("source") or {}
    if mount == "Game" or root is None or document.get("status") != "VERIFIED":
        return False
    # Explicit content mounts may contain verified read-only overlay links.
    # Compare both fully resolved file paths, not physical versus logical path.
    expected = Path(root).resolve().joinpath(*relative).with_suffix(".uasset").resolve()
    return isinstance(source.get("path"), str) and Path(source["path"]).resolve() == expected


def plan_material(material, instance=None, mount_roots=None):
    if material.get("status") != "VERIFIED":
        raise UEAssetError("MATERIAL_PLAN_REQUIRES_VERIFIED_CONTRACT")
    graph = material.get("graph", {})
    nodes = {}
    for node in graph.get("nodes", []):
        identity = node.get("object")
        if not identity or identity in nodes:
            raise UEAssetError("MATERIAL_PLAN_DUPLICATE_OR_MISSING_NODE")
        nodes[identity] = node
    if len(nodes) > 4096:
        raise UEAssetError("MATERIAL_PLAN_NODE_BUDGET")
    overrides, switches = {}, {}
    if instance is not None:
        records = instance.get("material_instances", [])
        if instance.get("status") != "VERIFIED" or len(records) != 1:
            raise UEAssetError("MATERIAL_PLAN_INSTANCE_NOT_VERIFIED")
        record = records[0]
        roots = {r.get("object") for r in material.get("roots", [])}
        parent_reference = record.get("parent", {}).get("object")
        if parent_reference not in roots and not source_matches_mount_reference(
                material, parent_reference, mount_roots):
            raise UEAssetError("MATERIAL_PLAN_PARENT_MISMATCH")
        for parameter in record.get("dynamic_parameters", []):
            if parameter.get("status") != "VERIFIED" or parameter.get("association") != "GlobalParameter":
                raise UEAssetError("MATERIAL_PLAN_PARAMETER_UNVERIFIED_OR_NON_GLOBAL")
            key = (parameter["kind"], parameter["name"])
            if key in overrides:
                raise UEAssetError("MATERIAL_PLAN_DUPLICATE_PARAMETER")
            overrides[key] = parameter["value"]
        for parameter in record.get("static_parameters", []):
            if not parameter.get("override"):
                continue
            value = parameter.get("value", {}).get("Value")
            if parameter.get("kind") != "static_switch" or type(value) is not bool or parameter.get("status") != "VERIFIED" or parameter.get("association") != "GlobalParameter":
                raise UEAssetError("MATERIAL_PLAN_STATIC_PARAMETER_UNSUPPORTED")
            if parameter["name"] in switches:
                raise UEAssetError("MATERIAL_PLAN_DUPLICATE_SWITCH")
            switches[parameter["name"]] = value
    visited, visiting, ordered, blockers, decisions = set(), set(), [], [], []
    defaults_used = []
    # Source contract identifies the serialized engine. UE 5.0/5.1 constructors leave
    # this reflected bitfield zero-initialized; no property override means false.
    engine = material.get("source", {}).get("engine", "")
    # Root render properties are material truth, not graph operations. UE5.1
    # Material.cpp initializes opaque/default-lit/one-sided/clip=0.3333; a
    # MaterialInstance inherits each parent property unless its matching
    # bOverride_* flag is active (MaterialInstance.cpp::UpdateOverridableBaseProperties).
    # Serialized override values alone do not activate an override.
    material_contract = None
    source_roots = [r for r in material.get("roots", []) if r.get("class") == "Material"]
    if len(source_roots) == 1 and engine.startswith(("5.0.", "5.1.")):
        attributes = source_roots[0].get("attributes", {})
        properties = {"BlendMode": attributes.get("BlendMode", "BLEND_Opaque"),
                      "ShadingModel": attributes.get("ShadingModel", "MSM_DefaultLit"),
                      "TwoSided": attributes.get("TwoSided", False),
                      "OpacityMaskClipValue": attributes.get("OpacityMaskClipValue", 0.3333)}
        provenance = {key: "serialized_parent" if key in attributes else
                      ("UE5.0_UMaterial_constructor" if engine.startswith("5.0.")
                       else "UE5.1_UMaterial_constructor")
                      for key in properties}
        certified = attributes.get("bUseMaterialAttributes", False) is False
        if instance is not None:
            instance_engine = instance.get("source", {}).get("engine", "")
            loaded=instance.get('source',{}).get('loaded_execution')
            if loaded is not None:
                aliases={'5.1.1-23901901 ++UE5+Release-5.1','5.1.1-23901901+++UE5+Release-5.1'}
                if (not isinstance(loaded,dict) or loaded.get('authority')!='HASH_BOUND_UNCHANGED_EDITOR_INSTANCE'
                        or loaded.get('original_source_sha256')!=instance['source'].get('sha256')
                        or engine not in aliases or loaded.get('engine') not in aliases
                        or any(not isinstance(loaded.get(k),str) or not re.fullmatch(r'[0-9a-f]{64}',loaded[k])
                               for k in ('original_source_sha256','loaded_graph_sha256','index_sha256'))):
                    raise UEAssetError('INSTANCE_LOADED_EXECUTION_PROOF_INVALID')
                # Saved package origin is unchanged; only this exact loaded
                # Editor build supplies execution/constructor semantics.
                instance_engine=loaded['engine']
            base = record.get("base_property_overrides")
            if not instance_engine.startswith(("5.0.", "5.1.")):
                certified = False
            elif base is not None:
                container = base.get("provenance", {}).get("container", {})
                flags = base.get("override_flags")
                fields = base.get("serialized_fields", {})
                if container.get("decode_status") != "decoded" or not isinstance(flags, dict):
                    certified = False
                else:
                    for flag, active in flags.items():
                        name = flag.removeprefix("bOverride_")
                        if active is not True:
                            continue
                        # UE5.1 MaterialShared.cpp5117 constructor initializes
                        # TwoSided=0. Tagged serialization omits that default
                        # even when bOverride_TwoSided=true; inheriting the
                        # parent's true value would be incorrect.
                        instance_defaults={'TwoSided':False,'BlendMode':'BLEND_Opaque',
                            'ShadingModel':'MSM_DefaultLit','OpacityMaskClipValue':0.33333298563957214}
                        if name in instance_defaults and name not in fields and engine.startswith('5.1.'):
                            properties[name]=instance_defaults[name]
                            provenance[name]='UE5.1_FMaterialInstanceBasePropertyOverrides_constructor'
                            continue
                        if name not in properties or name not in fields:
                            certified = False
                            break
                        properties[name] = fields[name]
                        provenance[name] = "verified_instance_override"
        blend = {"BLEND_Opaque": "opaque", "BLEND_Masked": "masked",
                 "BLEND_Translucent": "transparent", "BLEND_Additive": "add"}.get(
                     properties["BlendMode"])
        shading = {"MSM_Unlit": "unlit", "MSM_DefaultLit": "lit"}.get(
            properties["ShadingModel"])
        clip = properties["OpacityMaskClipValue"]
        if (certified and blend and shading and type(properties["TwoSided"]) is bool
                and type(clip) in (int, float) and 0.0 < clip < 1.0):
            material_contract = {"blend": blend, "shading": shading,
                "two_sided": properties["TwoSided"], "mask_threshold": float(clip),
                "property_provenance": provenance,
                "threshold_source": provenance["OpacityMaskClipValue"],
                "source_path": "Engine/Source/Runtime/Engine/Private/Materials/Material.cpp",
                "instance_source_path": "Engine/Source/Runtime/Engine/Private/Materials/MaterialInstance.cpp"
                    if instance is not None else None}
            # Domain belongs to the base UMaterial, not MI blend/shading overrides.
            # Preserve saved decal/volume/postprocess domains for renderer admission.
            if "MaterialDomain" in attributes:
                material_contract["domain"] = attributes["MaterialDomain"]
                provenance["MaterialDomain"] = "serialized_parent"
            # Parent material inputs, not MI blend/shading overrides. Preserve
            # these before admitting Normal/Refraction consumers. UE5.1
            # Material.cpp ctor explicitly sets true and 0 respectively.
            for key, default in (("bTangentSpaceNormal", True), ("RefractionDepthBias", 0.0),
                                 ("bDisableDepthTest", False)):
                if key in attributes or engine.startswith("5.1."):
                    value = attributes.get(key, default)
                    valid = (type(value) is bool if key in ("bTangentSpaceNormal","bDisableDepthTest") else
                             type(value) in (float, int) and math.isfinite(value))
                    if not valid:
                        raise UEAssetError("MATERIAL_SOURCE_INPUT_PROPERTY_INVALID:" + key)
                    material_contract[key] = value
                    provenance[key] = ("serialized_parent" if key in attributes else
                                       "UE5.1_UObject_zero_bitfield" if key=='bDisableDepthTest' else
                                       "UE5.1_UMaterial_constructor")
            # UE5.1 EngineTypes.h ERefractionMode starts with IOR=0;
            # UMaterial leaves this reflected enum zero-initialized. It is a
            # base-material property, never an inferred MI opacity setting.
            if "RefractionMode" in attributes or engine.startswith("5.1."):
                mode = attributes.get("RefractionMode", "RM_IndexOfRefraction")
                if mode not in ("RM_IndexOfRefraction", "RM_PixelNormalOffset"):
                    raise UEAssetError("MATERIAL_SOURCE_REFRACTION_MODE_UNSUPPORTED")
                material_contract["RefractionMode"] = mode
                provenance["RefractionMode"] = ("serialized_parent" if "RefractionMode" in attributes
                                                else "UE5.1_UObject_zero_enum_EngineTypes")

    def boolean_value(node,chain=()):
        attributes = node.get("attributes", {})
        if node['object'] in chain or len(chain)>=32:return None,'static_control_cycle_or_budget'
        if node['class']=='MaterialExpressionReroute':
            edges=[i for i in node.get('inputs',[]) if i.get('connected') and i['slot']=='Input']
            if len(edges)==1:
                target=nodes.get(edges[0].get('expression',{}).get('object'))
                if target:return boolean_value(target,chain+(node['object'],))
            return None,'static_reroute_unbound'
        if node['class']=='MaterialExpressionStaticBool' and engine.startswith('5.1.'):
            value=attributes.get('Value',False)
            return (value,'UE5.1_StaticBool_Value') if type(value) is bool else (None,'invalid_static_bool')
        name = attributes.get("ParameterName")
        if name in switches:
            return switches[name], "instance"
        if type(attributes.get("DefaultValue")) is bool:
            return attributes["DefaultValue"], "serialized_default"
        if engine.startswith(("5.0.", "5.1.")) and node["class"] in (
                "MaterialExpressionStaticBoolParameter", "MaterialExpressionStaticSwitchParameter"):
            ue50 = engine.startswith("5.0.")
            defaults_used.append({"object": node["object"], "property": "DefaultValue", "value": False,
                                  "source_commit": ("05ce24e3038cb1994a7c71d4d0058dbdb112f52b" if ue50
                                                    else "9bd9c8450210e0785ab2f53e71a6f5e4dd880df4"),
                                  "source": "Engine/Source/Runtime/Engine/Private/Materials/MaterialExpressions.cpp",
                                  "basis": "UE5.0/5.1 UObject zero initialization; constructor does not override bitfield"})
            return False, "UE5.0_class_default" if ue50 else "UE5.1_class_default"
        return None, "unknown"

    def visit(identity):
        if identity in visited:
            return
        if identity in visiting:
            raise UEAssetError("MATERIAL_PLAN_GRAPH_CYCLE:" + identity)
        if identity not in nodes:
            blockers.append({"reason": "MISSING_CONNECTED_NODE", "object": identity})
            return
        visiting.add(identity)
        node = nodes[identity]
        attributes = node.get("attributes", {})
        inputs = [i for i in node.get("inputs", []) if i.get("connected")]
        if node.get("parse_status") != "decoded_properties":
            blockers.append({"reason": "NODE_DECODE_NOT_VERIFIED", "object": identity})
        if node["class"] == "MaterialExpressionStaticSwitchParameter":
            name = attributes.get("ParameterName")
            value, source = boolean_value(node)
            if type(value) is bool:
                selected = "A" if value else "B"
                inputs = [i for i in inputs if i["slot"] == selected]
                decisions.append({"object": identity, "parameter": name,
                                  "selected": selected, "source": source})
            else:
                blockers.append({"reason": "STATIC_DEFAULT_REQUIRES_CLASS_DEFAULT", "object": identity})
        elif node["class"] == "MaterialExpressionStaticSwitch":
            control = next((i for i in inputs if i["slot"] == "Value"), None)
            control_node = nodes.get((control or {}).get("expression", {}).get("object"))
            value, source = boolean_value(control_node) if control_node else (None, "unknown")
            if type(value) is bool:
                selected = "A" if value else "B"
                inputs = [i for i in inputs if i["slot"] in (selected, "Value")]
                decisions.append({"object": identity, "parameter": control_node["attributes"].get("ParameterName"),
                                  "selected": selected, "source": source})
            else:
                blockers.append({"reason": "STATIC_CONTROL_NOT_RESOLVED", "object": identity})
        for item in inputs:
            target = item.get("expression", {}).get("object")
            if target:
                visit(target)
        if node["class"] == "MaterialExpressionMaterialFunctionCall":
            blockers.append({"reason": "FUNCTION_BODY_LOWERING_REQUIRED", "object": identity,
                             "function": attributes.get("MaterialFunction", {}).get("object")})
        visiting.remove(identity)
        visited.add(identity)
        ordered.append({"object": identity, "class": node["class"], "inputs": inputs,
                        "attributes": attributes, "attribute_provenance": node.get("attribute_provenance", {}),
                        "execution_state": "NOT_LOWERED"})

    outputs = graph.get("material_outputs", [])
    if not outputs:
        raise UEAssetError("MATERIAL_PLAN_NO_OUTPUTS")
    for output in outputs:
        if output.get("connected"):
            target = output.get("expression", {}).get("object")
            if not target:
                raise UEAssetError("MATERIAL_PLAN_OUTPUT_TARGET_MISSING")
            visit(target)
    requirements = {}
    required_inputs = {
        "MaterialExpressionVertexColor": "AUTHORED_MESH_VERTEX_COLOR",
        "MaterialExpressionParticleColor": "PER_PARTICLE_COLOR_SEPARATE_FROM_VERTEX_COLOR",
        "MaterialExpressionParticleRandom": "SOURCE_RENDERER_MATERIAL_RANDOM_BINDING",
        "MaterialExpressionWorldPosition": "SOURCE_WORLD_POSITION_MODE_STAGE_BASIS_LWC",
        "MaterialExpressionDynamicParameter": "PER_PARTICLE_DYNAMIC_PARAMETER_VECTOR",
        "MaterialExpressionDepthFade": "LINEAR_SCENE_DEPTH_AND_FRAGMENT_DEPTH",
        "MaterialExpressionTextureCoordinate": "SOURCE_UV_CONVENTION_AND_CHANNEL",
        "MaterialExpressionCurveAtlasRowParameter": "VERSIONED_CURVE_ATLAS_TEXTURE_AND_ROW_BINDING",
        "MaterialExpressionTextureSampleParameterSubUV": "SUBUV_FRAME_AND_BLEND_BINDING",
        "MaterialExpressionTime": "MATERIAL_TIME_DOMAIN",
    }
    for item in ordered:
        requirement = required_inputs.get(item["class"])
        if requirement:
            requirements.setdefault(requirement, []).append(item["object"])
    return {"schema": "solum.material-execution-plan/v1", "status": "PLANNED_NOT_LOWERED",
            "source_engine": engine,
            "source_instance_loaded_execution": (instance.get('source',{}).get('loaded_execution')
                                                 if instance is not None else None),
            "material_contract": material_contract,
            "ready_for_capture": False, "nodes": ordered, "outputs": outputs,
            "active_node_count": len(visited), "unreachable_nodes": sorted(set(nodes) - visited),
            "class_counts": dict(Counter(n["class"] for n in ordered)),
            "switch_decisions": decisions, "blockers": blockers,
            "class_defaults_used": defaults_used,
            "required_executor_inputs": [{"requirement": key, "consumers": value,
                                          "binding_verified": False}
                                         for key, value in sorted(requirements.items())],
            "parameter_overrides": [{"kind": k[0], "name": k[1], "value": v} for k, v in sorted(overrides.items())],
            "missing_proof": ["class defaults", "function body lowering", "shader and runtime bindings",
                              "material output consumption rules", "physical visual parity"]}
