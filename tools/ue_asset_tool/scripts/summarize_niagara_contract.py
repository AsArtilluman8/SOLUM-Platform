#!/usr/bin/env python3
"""Reduce one verified Niagara JSON contract to a compact translation recipe.

The full contract remains authority.  This summary contains only decoded
systems, emitter render resources, rich curves and selected rapid-iteration
parameters useful when implementing an equivalent effect in another runtime.
"""

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from typing import Any, Iterable


def load(path: Path) -> dict[str, Any]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as source:
        value = json.load(source)
    contracts = value.get("contracts", {})
    contract = contracts.get("niagara") or value.get("contract") or value
    if "niagara-contract" not in str(contract.get("schema")):
        raise ValueError("input does not contain a Niagara contract")
    return contract


def properties(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    return {
        str(item.get("name")): item.get("value")
        for item in value.get("properties", [])
        if isinstance(item, dict) and item.get("name") is not None
    }


def walk(value: Any, path: str = "$") -> Iterable[tuple[str, Any]]:
    yield path, value
    if isinstance(value, dict):
        for key, child in value.items():
            yield from walk(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk(child, f"{path}[{index}]")


def object_references(value: Any) -> list[str]:
    result = []
    for _path, child in walk(value):
        if isinstance(child, dict) and isinstance(child.get("object"), str):
            object_name = child["object"]
            if object_name.startswith("/Game/") and object_name not in result:
                result.append(object_name)
    return result


def decoded_value(parameter: dict[str, Any]) -> Any:
    value = parameter.get("value")
    if not isinstance(value, dict):
        return None
    if value.get("status") != "VERIFIED":
        return {"status": value.get("status"), "reason": value.get("reason")}
    return value.get("value")


def pin_summary(pin: dict[str, Any]) -> dict[str, Any]:
    type_value = pin.get("type", {})
    return {
        "name": pin.get("name"),
        "direction": pin.get("direction"),
        "type": type_value.get("object") or type_value.get("category"),
        "value_source": pin.get("value_source"),
        "literal": pin.get("literal"),
        "serialized_default": pin.get("serialized_default"),
        "default_object": pin.get("default_object")
            if pin.get("default_object_index") not in (None, 0) else None,
        "links": pin.get("links", []),
        "provenance": pin.get("provenance"),
    }


def function_summary(call: dict[str, Any]) -> dict[str, Any]:
    function_script = call.get("function_script")
    return {
        "node": call.get("node"),
        "node_class": call.get("node_class"),
        "display_name": call.get("display_name"),
        "function_script": function_script.get("object")
            if isinstance(function_script, dict) else function_script,
        "selected_script_version": call.get("selected_script_version"),
        "signature": call.get("signature"),
        "function_specifiers": call.get("function_specifiers"),
        "input_pins": [
            pin_summary(pin) for pin in call.get("input_pins", [])
            if pin.get("name") != "InputMap"
        ],
        "output_pins": [
            pin_summary(pin) for pin in call.get("output_pins", [])
            if pin.get("name") != "OutputMap"
        ],
    }


def renderer_summary(export: dict[str, Any]) -> dict[str, Any]:
    from copy import deepcopy
    values = properties(export)
    serialized_names=sorted(values)
    native_defaults=export.get('native_renderer_defaults') or {}
    if native_defaults.get('status')=='SOURCE_PROVEN_NATIVE_CDO_DEFAULTS':
        for name,value in native_defaults.get('values',{}).items():
            values.setdefault(name,value)
    # Keep the typed renderer material even when it lives under /Niagara or
    # /Engine. The generic /Game-only dependency list deliberately excludes
    # engine assets; that filter previously erased the real default ribbon.
    material = values.get("Material")
    if not isinstance(material, dict) or not isinstance(material.get("object"), str):
        material = None
    ribbon_fields = (
        "RibbonIdBinding", "RibbonLinkOrderBinding", "RibbonWidthBinding",
        "NormalizedAgeBinding", "PositionBinding", "ColorBinding",
        "FacingMode", "Shape", "UV0Settings", "UV1Settings",
        "bUseGPUInit", "bEnableAccurateGeometry", "WidthSegmentationCount",
        "TubeSubdivisions", "MultiPlaneCount", "CurveTension",
        "TessellationMode", "TessellationFactor",
    )
    return {
        "class": export.get("class"),
        "object": export.get("object"),
        "truth_status": export.get("truth_status"),
        "alignment": values.get("Alignment"),
        "facing_mode": values.get("FacingMode"),
        "sort_mode": values.get("SortMode"),
        "sub_image_size": values.get("SubImageSize"),
        "sub_image_blend": values.get("bSubImageBlend"),
        "material": material,
        "material_user_parameter": values.get("MaterialUserParamBinding"),
        # Preserve exactly serialized renderer bindings. A missing entry needs
        # a versioned UE class default, not a guessed zero/None interpreted as
        # the actual binding. This is source data, not a runtime parity receipt.
        "serialized_property_names": serialized_names,
        "native_renderer_defaults": deepcopy(export.get('native_renderer_defaults')),
        "ribbon_serialized_bindings": ({name: values[name] for name in ribbon_fields if name in values}
                                       if export.get("class") == "NiagaraRibbonRendererProperties" else None),
        # Preserve component class/template/property bindings rather than only
        # listing their names. This is serialized inventory, not an assertion
        # that every property executes or that missing native defaults are known.
        "component_serialized_bindings": (deepcopy(values)
            if export.get("class") == "NiagaraComponentRendererProperties" else None),
        "mesh_serialized_bindings": (deepcopy(values)
            if export.get("class") == "NiagaraMeshRendererProperties" else None),
        "references": object_references(values),
    }


def emitter_summary(export: dict[str, Any]) -> dict[str, Any]:
    """Expose the active emitter-space contract without flattening guessed defaults.

    Niagara stores bLocalSpace and simulation settings inside the selected VersionData
    item rather than directly on the emitter export.  Losing this fact made a locally
    attached combat effect execute as WORLD-space geometry in the downstream proof.
    """
    values = properties(export)
    exposed = values.get("ExposedVersion")
    version_data = values.get("VersionData")
    candidates = version_data.get("items", []) if isinstance(version_data, dict) else []
    selected = None
    for candidate in candidates:
        candidate_values = properties(candidate)
        version = properties(candidate_values.get("Version"))
        if exposed is not None and version.get("VersionGuid") == exposed:
            selected = candidate_values
            break
    if selected is None and len(candidates) == 1:
        selected = properties(candidates[0])
    selected = selected or {}
    version = properties(selected.get("Version"))
    native_defaults = export.get("native_emitter_defaults") or {}
    native_values = native_defaults.get("values", {}) if native_defaults.get("status") == \
        "SOURCE_PROVEN_NATIVE_CDO_DEFAULTS" else {}
    # Older serialized emitters store these fields directly on the emitter.
    # Prefer the selected version when present; never synthesize a default.
    def active(name: str) -> Any:
        return selected[name] if name in selected else values[name] if name in values else native_values.get(name)
    def script_ref(name: str) -> str | None:
        script = properties(active(name)).get("Script")
        return script.get("object") if isinstance(script, dict) else None
    return {
        "class": export.get("class"),
        "object": export.get("object"),
        "truth_status": export.get("truth_status"),
        "version_guid": version.get("VersionGuid") or exposed,
        # Script namespace is serialized independently of UObject/display name.
        "unique_emitter_name": values.get("UniqueEmitterName"),
        "local_space": active("bLocalSpace"),
        "deterministic": active("bDeterminism"),
        "random_seed": active("RandomSeed"),
        "native_emitter_defaults": export.get("native_emitter_defaults"),
        "sim_target": active("SimTarget"),
        "interpolated_spawning": active("bInterpolatedSpawning"),
        "persistent_ids": active("bRequiresPersistentIDs"),
        "calculate_bounds_mode": active("CalculateBoundsMode"),
        # UE5.0 often serializes selected UpdateScript as UpdateScript_1/_2,
        # alongside older nested template scripts. Its explicit emitter
        # ScriptProps pointer, not a filename suffix, owns execution.
        "spawn_script": script_ref("SpawnScriptProps"),
        "update_script": script_ref("UpdateScriptProps"),
        "emitter_spawn_script": script_ref("EmitterSpawnScriptProps"),
        "emitter_update_script": script_ref("EmitterUpdateScriptProps"),
    }


def curve_summary(export: dict[str, Any], source_engine: str | None = None) -> dict[str, Any]:
    values = properties(export)
    channels = []
    for name, value in values.items():
        if name not in ("Curve", "XCurve", "YCurve", "ZCurve", "RedCurve", "GreenCurve", "BlueCurve", "AlphaCurve"):
            continue
        curve = properties(value)
        keys = curve.get("Keys")
        items = keys.get("items", []) if isinstance(keys, dict) else []
        # UE5.1.1 FRealCurve constructor initializes both modes to RCCE_Constant;
        # Eval then holds the endpoint, as does Niagara's LUT path. Keep
        # explicit non-constant modes visible so the SOLUM lowerer rejects them.
        post = curve.get("PostInfinityExtrap")
        pre = curve.get("PreInfinityExtrap")
        if post is None and export.get("parse_status") == "decoded_properties" \
                and isinstance(source_engine, str) and source_engine.startswith("5.1."):
            post = "RCCE_Constant"
        if pre is None and export.get("parse_status") == "decoded_properties" \
                and isinstance(source_engine, str) and source_engine.startswith("5.1."):
            pre = "RCCE_Constant"
        channels.append({
            "channel": name,
            "pre_infinity_extrap": pre,
            "post_infinity_extrap": post,
            "keys": [
                {
                    "time": item.get("time"),
                    "value": item.get("value"),
                    "interp_mode": item.get("interp_mode"),
                    "tangent_mode": item.get("tangent_mode"),
                    "arrive_tangent": item.get("arrive_tangent"),
                    "leave_tangent": item.get("leave_tangent"),
                }
                for item in items if isinstance(item, dict)
            ],
        })
    return {
        "class": export.get("class"),
        "object": export.get("object"),
        "channels": channels,
    }


def system_summaries(contract: dict[str, Any]) -> list[dict[str, Any]]:
    """Recover legacy Instance handles from decoded exports if an old contract omitted them."""
    exports = {item.get("object"): item for item in contract.get("exports", [])
               if item.get("class") == "NiagaraSystem"}
    result = []
    for system in contract.get("systems", []):
        raw = exports.get(system.get("object"))
        raw_handles = properties(raw).get("EmitterHandles") if raw else None
        by_id = {}
        for item in raw_handles.get("items", []) if isinstance(raw_handles, dict) else []:
            fields = properties(item)
            versioned = properties(fields.get("VersionedInstance"))
            if isinstance(fields.get("Id"), str):
                by_id[fields["Id"]] = versioned.get("Emitter") or fields.get("Instance")
        copy = dict(system)
        copy["emitters"] = []
        for handle in system.get("emitters", []):
            value = dict(handle)
            if value.get("emitter") is None and handle.get("id") in by_id:
                value["emitter"] = by_id[handle.get("id")]
            copy["emitters"].append(value)
        result.append(copy)
    return result


def summarize(contract: dict[str, Any]) -> dict[str, Any]:
    systems = system_summaries(contract)
    handles = [handle for system in systems for handle in system.get("emitters", [])
               if handle.get("enabled") is True]
    active_emitter_paths = {
        handle["emitter"]["object"] for handle in handles
        if isinstance(handle.get("emitter"), dict)
        and isinstance(handle["emitter"].get("object"), str)
    }
    active_handles_verified = bool(systems) and all(
        isinstance(handle.get("emitter"), dict)
        and isinstance(handle["emitter"].get("object"), str)
        for handle in handles
    )
    emitters = [
        emitter_summary(item) for item in contract.get("exports", [])
        if item.get("class") == "NiagaraEmitter"
    ]
    all_renderers = [
        renderer_summary(item) for item in contract.get("exports", [])
        if str(item.get("class", "")).endswith("RendererProperties")
    ]
    # UE packages can retain old nested emitter/renderer exports. Only system
    # handles identify the live instances; unresolved handles are not guessed.
    renderers = ([item for item in all_renderers
                  if item["object"].rsplit(".", 1)[0] in active_emitter_paths]
                 if active_handles_verified else all_renderers)
    curves = [
        curve_summary(item, (contract.get("source") or {}).get("engine"))
        for item in contract.get("exports", [])
        if str(item.get("class", "")).startswith("NiagaraDataInterface")
        and "Curve" in str(item.get("class", ""))
    ]
    scripts = []
    for script in contract.get("scripts", []):
        parameters = []
        store = script.get("rapid_iteration_parameters", {})
        for parameter in store.get("parameters", []):
            name = str(parameter.get("name", ""))
            parameters.append({
                "name": name,
                "type": parameter.get("type", {}).get("object"),
                "value": decoded_value(parameter),
            })
        scripts.append({
            "object": script.get("object"),
            "usage": script.get("usage"),
            "status": script.get("status"),
            "source": script.get("source"),
            "graph": script.get("graph"),
            # Do not erase ParameterMapSet/Get or InputMap/OutputMap links: these carry the
            # actual per-module input ownership and stage order required by a translator.
            "binding_graph": script.get("binding_graph"),
            "binding_status": "PRESENT" if script.get("binding_graph") is not None
                else "MISSING_REEXPORT_FULL_CONTRACT",
            "function_calls": [
                function_summary(call) for call in script.get("function_calls", [])
            ],
            "rapid_iteration_status": store.get("status"),
            "rapid_iteration_parameters": parameters,
        })
    game_dependencies = []
    for item in contract.get("dependencies", []):
        object_name = item.get("object") if isinstance(item, dict) else None
        if isinstance(object_name, str) and object_name.startswith("/Game/"):
            game_dependencies.append(item)
    module_count = sum(len(item["function_calls"]) for item in scripts)
    pin_count = sum(
        len(call["input_pins"]) + len(call["output_pins"])
        for item in scripts for call in item["function_calls"]
    )
    return {
        "schema": "solum.niagara-translation-summary/v2",
        "source": contract.get("source"),
        "contract_status": contract.get("status"),
        "systems": systems,
        "emitters": emitters,
        "renderers": renderers,
        "curves": curves,
        "scripts": scripts,
        "game_dependencies": game_dependencies,
        "coverage": {
            **contract.get("coverage", {}),
            "emitter_contract_count": len(emitters),
            "renderer_count": len(renderers),
            "renderer_export_count": len(all_renderers),
            "active_emitter_handle_status": "VERIFIED" if active_handles_verified else "UNKNOWN",
            "curve_count": len(curves),
            "module_call_count": module_count,
            "module_pin_count": pin_count,
            "game_dependency_count": len(game_dependencies),
        },
        "limits": {
            "authority": "full compressed Niagara contract",
            "unknown_native_data_preserved_elsewhere": contract.get("status") != "VERIFIED",
            "not_hlsl_decompilation": True,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--compact", action="store_true", help="write storage-bounded JSON without indentation")
    args = parser.parse_args()
    result = summarize(load(args.contract))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_name(args.output.name + ".tmp")
    temporary.write_text(json.dumps(result, ensure_ascii=False,
                                   separators=(",", ":") if args.compact else None,
                                   indent=None if args.compact else 2) + "\n", encoding="utf-8")
    temporary.replace(args.output)
    print(
        f"NIAGARA_SUMMARY_PASS systems={len(result['systems'])} renderers={len(result['renderers'])} "
        f"curves={len(result['curves'])} scripts={len(result['scripts'])} output={args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
