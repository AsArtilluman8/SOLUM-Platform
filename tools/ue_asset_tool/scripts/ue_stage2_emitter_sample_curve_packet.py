#!/usr/bin/env python3
"""Bounded all-50 EmitterState SampleCurve source packet, not execution parity."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import tarfile

from ue_stage2_di_default_join import unique_default
from ue_stage2_status_ready import derive, write_atomic


ITEM = ("REACHABLE_SCRIPTLESS_SIGNATURE::/Niagara/Modules/Emitter/"
        "EmitterState.EmitterState@00000000000000000000000000000000:"
        "D7EE4B6B40280C9E9C94E192DF04354E:SampleCurve")
GRAPH_ITEM = ("GRAPH_FUNCTION_VERSION::/Niagara/Modules/Emitter/"
              "EmitterState.EmitterState@00000000000000000000000000000000")
GRAPH_SHA = "94adcb23da7de19411b0b8f62aefdcc4c0409750a4a48893a7c20259a83fcfae"
SOURCE_SHA = {
    "NiagaraDataInterfaceCurve.cpp": "dba6437fa325fe1f1d9fca58aa8e771069a0b76928ec691c196602da369ab8e2",
    "NiagaraDataInterfaceCurveBase.cpp": "f2dffc1fbce77455d93c76cd17052a374d016804a9e4f6ee49d1c463bae92f9d",
    "NiagaraDataInterfaceCurveTemplate.ush": "432f23ce825b6a1ef29ccdf82bb05e901aa1892081fff6adfd3fb3994aa45bd9",
}
SOURCE_PATHS = {
    "NiagaraDataInterfaceCurve.cpp": "Source/Niagara/Private/NiagaraDataInterfaceCurve.cpp",
    "NiagaraDataInterfaceCurveBase.cpp": "Source/Niagara/Private/NiagaraDataInterfaceCurveBase.cpp",
    "NiagaraDataInterfaceCurveTemplate.ush": "Shaders/Private/NiagaraDataInterfaceCurveTemplate.ush",
}
SAMPLE_GUID = "D7EE4B6B40280C9E9C94E192DF04354E"
COMPILED_OWNER_SUFFIX = "Spawn Count Scale By Distance"


def sha_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_graph(data, archive_path):
    worklist = data["stage2_active_dependency_worklist"]
    row = worklist["items"][GRAPH_ITEM]
    if (sha_file(archive_path) != worklist["source_archive_sha256"] or
            row["source_graph"]["graph_sha256"] != GRAPH_SHA):
        raise ValueError("SAMPLE_CURVE_ARCHIVE_OR_GRAPH_IDENTITY_CHANGED")
    target = "export/" + row["source_graph_file"]
    with tarfile.open(archive_path, "r|gz") as archive:
        for member in archive:
            if member.name == target:
                body = archive.extractfile(member).read()
                if hashlib.sha256(body).hexdigest() != GRAPH_SHA:
                    raise ValueError("SAMPLE_CURVE_GRAPH_HASH_CHANGED")
                return json.loads(body)
    raise ValueError("SAMPLE_CURVE_GRAPH_MISSING")


def verify_graph(graph):
    if graph["node_count"] != 294 or len(graph["nodes"]) != 294:
        raise ValueError("SAMPLE_CURVE_GRAPH_SIZE_CHANGED")
    pins = {pin["key"]: (node, pin) for node in graph["nodes"]
            for pin in node.get("pins", [])}

    def linked(key, name, links):
        node, pin = pins[key]
        if pin["name"] != name or sorted(pin["linked_pin_keys"]) != sorted(links):
            raise ValueError("SAMPLE_CURVE_PIN_CHANGED:" + key)
        return node, pin

    curve_node, curve_pin = linked("121:0", "Curve", ["107:4"])
    linked("121:1", "X", ["107:6"])
    linked("121:2", "Value", ["122:1"])
    linked("107:4", "Module.Spawn Count Scale By Distance", ["121:0"])
    linked("107:6", "Emitter.Scalability.DistanceFraction", ["121:1"])
    linked("107:3", "Module.bApplySpawnCountScaleByDistance", ["122:0"])
    _, false_pin = linked("122:2", "float if False", [])
    linked("122:3", "float", ["123:1"])
    linked("123:2", "Result", ["101:2"])
    linked("219:0", "Input", ["107:5"])
    if (curve_node["guid"] != SAMPLE_GUID or
            curve_node["class"] != "NiagaraNodeFunctionCall" or
            false_pin["default_value"] != "1.000000"):
        raise ValueError("SAMPLE_CURVE_CONDITIONAL_OR_SIGNATURE_CHANGED")
    props = {p["name"]: p["value_ue_text"] for p in
             curve_node["native_properties"]["properties"]}
    input_props = {p["name"]: p["value_ue_text"] for p in
                   pins["219:0"][0]["native_properties"]["properties"]}
    if (props["FunctionScript"] != "None" or
            'Name="SampleCurve"' not in props["Signature"] or
            'Name="ScaleSpawnCountCurve"' not in input_props["Input"] or
            "NiagaraDataInterfaceCurve" not in str(curve_pin["type"])):
        raise ValueError("SAMPLE_CURVE_DI_SIGNATURE_CHANGED")


def verify_source(source_dir):
    for name, expected in SOURCE_SHA.items():
        path = source_dir / SOURCE_PATHS[name]
        if sha_file(path) != expected:
            raise ValueError("SAMPLE_CURVE_SOURCE_HASH_CHANGED:" + name)
    curve = (source_dir / SOURCE_PATHS["NiagaraDataInterfaceCurve.cpp"]).read_text()
    base = (source_dir / SOURCE_PATHS["NiagaraDataInterfaceCurveBase.cpp"]).read_text()
    gpu = (source_dir / SOURCE_PATHS["NiagaraDataInterfaceCurveTemplate.ush"]).read_text()
    required = (
        (curve, 'Sig.Name = SampleCurveName;'),
        (curve, 'TCurveUseLUTBinder<NDI_FUNC_BINDER(UNiagaraDataInterfaceCurve, SampleCurve)>'),
        (curve, 'return Curve.Eval(X);'),
        (curve, 'float RemappedX = FMath::Clamp(NormalizeTime(X) * LUTNumSamplesMinusOne'),
        (base, 'if (bUseLUT)'),
        (base, 'ShaderLUT = BuildLUT(CurveLUTDefaultWidth);'),
        (base, 'bUseLUT set to true for GPU sims.'),
        (gpu, 'saturate((Time - {ParameterName}_MinTime) * {ParameterName}_InvTimeRange)'),
        (gpu, 'Value = lerp(SampleCurveLUT_{ParameterName}(IndexA + i),'),
    )
    if any(text not in body for body, text in required):
        raise ValueError("SAMPLE_CURVE_SOURCE_RULE_CHANGED")


def load_di_rows(data, archive_path):
    if sha_file(archive_path) != data["stage2_di_default_binding_closure"]["di_archive_sha256"]:
        raise ValueError("SAMPLE_CURVE_DI_ARCHIVE_HASH_CHANGED")
    rows = {}
    with tarfile.open(archive_path, "r:gz") as archive:
        for member in archive:
            if not member.isfile() or not member.name.startswith("stage2/systems_di/"):
                continue
            row = json.load(archive.extractfile(member))
            if row["status"] != "OBSERVED" or row["system"] in rows:
                raise ValueError("SAMPLE_CURVE_DI_SYSTEM_DUPLICATE_OR_INVALID")
            rows[row["system"]] = row
    if set(rows) != {effect["asset_path"] for effect in data["effects"]}:
        raise ValueError("SAMPLE_CURVE_DI_ROOTS_CHANGED")
    return rows


def load_system_update_hlsl(data, archive_path):
    if sha_file(archive_path) != data["stage2_editor_supplement"]["archive_sha256"]:
        raise ValueError("SAMPLE_CURVE_COMPILED_ARCHIVE_HASH_CHANGED")
    rows = {}
    with tarfile.open(archive_path, "r:gz") as archive:
        for member in archive:
            if not member.isfile() or not member.name.startswith("stage2/systems/"):
                continue
            document = json.load(archive.extractfile(member))
            root = document["system_path"]
            if root in rows:
                raise ValueError("SAMPLE_CURVE_COMPILED_SYSTEM_DUPLICATE")
            rows[root] = {
                row["path"] + "@" + row["version"]: row
                for row in document["after"] if row["path"].endswith("SystemUpdateScript")
            }
    if set(rows) != {effect["asset_path"] for effect in data["effects"]}:
        raise ValueError("SAMPLE_CURVE_COMPILED_ROOTS_CHANGED")
    return rows


def verify_hlsl_call(program, row, owner):
    code = row["vm_fields"].get("LastHlslTranslation", "")
    expected = program["compiled_code_sha256"].get("LastHlslTranslation")
    if (not expected or hashlib.sha256(code.encode()).hexdigest() != expected or
            row["compile_status"] != "NCS_UpToDate" or
            not row["source_synchronized"]):
        raise ValueError("SAMPLE_CURVE_SYSTEM_UPDATE_HLSL_IDENTITY_CHANGED")
    symbol = "SampleCurve_" + owner.replace(".", "_").replace(" ", "")
    if (not re.search(r"\bvoid\s+" + re.escape(symbol) + r"\s*\(", code) or
            not re.search(r"(?m)^\s*" + re.escape(symbol) + r"\s*\(", code)):
        raise ValueError("SAMPLE_CURVE_HLSL_CALLSITE_NOT_FOUND:" + owner)
    return symbol


def curve_default(program, stage, owner):
    matches = unique_default(stage["cached_default_data_interfaces"], owner)
    if (len(matches) != 1 or matches[0]["class"] !=
            "/Script/Niagara.NiagaraDataInterfaceCurve" or not matches[0]["object"]):
        raise ValueError("SAMPLE_CURVE_DEFAULT_NOT_UNIQUE:" + program["script"] + ":" + owner)
    entry = matches[0]
    props = {p["name"]: p["value_ue_text"] for p in
             entry["properties"]["properties"]}
    required = ("Curve", "ShaderLUT", "bUseLUT", "LUTMinTime", "LUTMaxTime",
                "LUTInvTimeRange", "LUTNumSamplesMinusOne")
    if any(not props.get(name) for name in required):
        raise ValueError("SAMPLE_CURVE_DEFAULT_PROPERTIES_MISSING:" + owner)
    return {
        "compiled_owner": owner,
        "compiled_script": program["script"],
        "default_object": entry["object"],
        "user_ptr_index": entry["user_ptr_index"],
        "curve_ue_text": props["Curve"],
        "shader_lut_text_sha256": hashlib.sha256(props["ShaderLUT"].encode()).hexdigest(),
        "bUseLUT": props["bUseLUT"],
        "lut_min_time": props["LUTMinTime"],
        "lut_max_time": props["LUTMaxTime"],
        "lut_inv_time_range": props["LUTInvTimeRange"],
        "lut_samples_minus_one": props["LUTNumSamplesMinusOne"],
    }


def packet(data, di_rows, hlsl_rows):
    if (len(data["effects"]) != 50 or
            data["stage2_active_dependency_worklist"]["items"][ITEM]["kind"] !=
            "REACHABLE_SCRIPTLESS_SIGNATURE"):
        raise ValueError("SAMPLE_CURVE_ALL50_SCOPE_CHANGED")
    per_effect = {}
    for effect in data["effects"]:
        asset = effect["asset_path"]
        selected = []
        emitter_names = {emitter["instance"]: emitter["name"]
                         for emitter in effect["emitters"]}
        for stage in effect["stages"]:
            for call in stage.get("module_calls", []):
                if (call["script_path"].endswith("/EmitterState.EmitterState") and
                        any(row["guid"] == SAMPLE_GUID for row in
                            call["source_selection"]["calls"])):
                    selected.append({"stage_owner": stage["owner"],
                                     "emitter_name": emitter_names[stage["owner"]],
                                     "source_stage_version": stage["script_key"].rsplit("@", 1)[1]})
        compiled_di = []
        vm_external = []
        defaults = []
        hlsl_calls = []
        di_stages = {(stage["script"], stage["version"]): stage
                     for stage in di_rows[asset]["stages"]}
        for program in data["stage2_compiled_domain_inventory"]["per_effect"][asset]["program_bindings"]:
            if program["usage"] != "SystemUpdateScript":
                continue
            di = {owner: klass for owner, klass in program["di_owners"]}
            script, version = program["script"].rsplit("@", 1)
            stage = di_stages.get((script, version))
            if stage is None:
                raise ValueError("SAMPLE_CURVE_COMPILED_STAGE_NOT_IN_DI_EXPORT")
            hlsl = hlsl_rows[asset].get(program["script"])
            if hlsl is None:
                raise ValueError("SAMPLE_CURVE_COMPILED_SYSTEM_UPDATE_MISSING")
            for owner, klass in program["di_owners"]:
                if (owner.endswith(COMPILED_OWNER_SUFFIX) and
                        klass.endswith("NiagaraDataInterfaceCurve")):
                    compiled_di.append(owner)
                    defaults.append(curve_default(program, stage, owner))
                    hlsl_calls.append({"owner": owner, "symbol":
                                       verify_hlsl_call(program, hlsl, owner)})
            for function, owner in program["external_calls"]:
                if function == "SampleCurve" and owner.endswith(COMPILED_OWNER_SUFFIX):
                    if not di.get(owner, "").endswith("NiagaraDataInterfaceCurve"):
                        raise ValueError("SAMPLE_CURVE_COMPILED_DI_CLASS_MISMATCH")
                    vm_external.append(owner)
        if selected or compiled_di:
            selected_names = {row["emitter_name"] for row in selected}
            compiled_names = {owner.removesuffix("." + COMPILED_OWNER_SUFFIX)
                              .removesuffix(".EmitterState") for owner in compiled_di}
            if selected_names != compiled_names or len(selected) != len(compiled_di):
                raise ValueError("SAMPLE_CURVE_GRAPH_TO_COMPILED_DI_OWNER_MISMATCH:" + asset)
            if not set(vm_external).issubset(set(compiled_di)):
                raise ValueError("SAMPLE_CURVE_VM_EXTERNAL_WITHOUT_DI_OWNER:" + asset)
            per_effect[asset] = {
                "selected_graph_owners": sorted(selected, key=lambda row: row["stage_owner"]),
                "compiled_system_update_di_owners": sorted(compiled_di),
                "compiled_vm_external_owners": sorted(vm_external),
                "compiled_default_curve_objects": sorted(defaults,
                                                        key=lambda row: row["compiled_owner"]),
                "compiled_hlsl_callsites": sorted(hlsl_calls,
                                                  key=lambda row: row["owner"]),
                "di_owners_without_vm_external": sorted(set(compiled_di) - set(vm_external)),
            }
    counts = {
        "selected_graph_calls": sum(len(x["selected_graph_owners"]) for x in per_effect.values()),
        "compiled_system_update_di_owners": sum(len(x["compiled_system_update_di_owners"])
                                                for x in per_effect.values()),
        "compiled_vm_external_calls": sum(len(x["compiled_vm_external_owners"])
                                          for x in per_effect.values()),
        "affected_effects": len(per_effect),
        "effects_with_di_owner_without_vm_external": sum(
            bool(x["di_owners_without_vm_external"]) for x in per_effect.values()),
        "compiled_default_curve_objects": sum(len(x["compiled_default_curve_objects"])
                                              for x in per_effect.values()),
        "compiled_hlsl_callsites": sum(len(x["compiled_hlsl_callsites"])
                                       for x in per_effect.values()),
    }
    expected = {"selected_graph_calls": 87, "compiled_system_update_di_owners": 87,
                "compiled_vm_external_calls": 77, "affected_effects": 21,
                "effects_with_di_owner_without_vm_external": 6,
                "compiled_default_curve_objects": 87,
                "compiled_hlsl_callsites": 87}
    if counts != expected:
        raise ValueError("SAMPLE_CURVE_SAVED_SELECTION_OR_BINDING_CHANGED:" + str(counts))
    if sum(len(row["di_owners_without_vm_external"]) for row in per_effect.values()) != 10:
        raise ValueError("SAMPLE_CURVE_VM_EXTERNAL_GAP_COUNT_CHANGED")
    authored_versions = {}
    for effect in data["effects"]:
        if effect["asset_path"] in per_effect:
            version = effect["saved_engine"]
            authored_versions[version] = authored_versions.get(version, 0) + 1
    if authored_versions != {"5.0.0-19505902 ++UE5+Release-5.0": 21}:
        raise ValueError("SAMPLE_CURVE_AFFECTED_SOURCE_VERSIONS_CHANGED")
    return {
        "status": "UE511_LOADED_UE50_87_DEFAULTS_77_VM_BINDINGS_10_NOT_BOUND",
        "source_graph_sha256": GRAPH_SHA,
        "source_cpp_shader_sha256": SOURCE_SHA,
        "ue_version": "5.1.1-23901901 ++UE5+Release-5.1",
        "affected_authored_versions": authored_versions,
        "item_id": data["stage2_active_dependency_worklist"]["items"][ITEM]["control"]["id"],
        "graph_rule": "If Module.bApplySpawnCountScaleByDistance, sample Curve="
                      "Module.Spawn Count Scale By Distance at X=Emitter.Scalability.DistanceFraction;"
                      " else use 1.0. Multiply by Module.Spawn Count Scale and write"
                      " Transient.ScalabilityEmitterSpawnCountScale.",
        "cpu_rule": "UNiagaraDataInterfaceCurve SampleCurve: bUseLUT selects clamped"
                    " normalized-time LUT interpolation; otherwise Curve.Eval(X).",
        "gpu_rule": "NiagaraDataInterfaceCurveTemplate uses saturated normalized time,"
                    " adjacent LUT entries and lerp; GPU requires LUT-enabled curve DI.",
        "vm_binding_rule": "UE5.1.1 VectorVM bytecode compiler creates a CalledVMFunctionTable"
                           " entry only for an external operation retained after its"
                           " output-use check; the Niagara compiler copies that table"
                           " into CalledVMExternalFunctions. NiagaraScript binds only"
                           " those entries. Therefore an HLSL callsite alone does not"
                           " prove a bound CPU VM call.",
        "vm_binding_source": {
            "version": "5.1.1-release",
            "vector_vm_backend_path": "Engine/Source/Developer/ShaderFormatVectorVM/Private/"
                                      "ir_vm_gen_bytecode_visitor.cpp",
            "vector_vm_backend_blob_sha": "48f7074dc347d79a7c9c7706a1b12ee4a684b372",
            "niagara_compiler_path": "Engine/Plugins/FX/Niagara/Source/NiagaraEditor/"
                                     "Private/NiagaraCompiler.cpp",
            "niagara_compiler_blob_sha": "2277daaa8143d92a128bc89900a0bd85917a6e30",
            "niagara_runtime_path": "Engine/Plugins/FX/Niagara/Source/Niagara/"
                                    "Private/NiagaraScript.cpp",
        },
        "counts": counts,
        "per_effect": per_effect,
        "unproven": ["Why each of ten exact DI owners was not retained as a"
                     " bound CPU VM external call; no VM bytecode or output-use"
                     " trace has been captured for those owners",
                     "Host/user overrides of 87 saved default Curve-DI objects",
                     "Whether the runtime bool branch invokes SampleCurve on a given frame",
                     "Original UE5.0 source behavior"],
    }


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--requirements", required=True, type=Path)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--curve-source", required=True, type=Path)
    parser.add_argument("--di-archive", required=True, type=Path)
    parser.add_argument("--supplement-archive", required=True, type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    original = args.requirements.read_bytes()
    data = derive(json.loads(original))
    verify_graph(load_graph(data, args.archive))
    verify_source(args.curve_source)
    data["stage2_emitter_sample_curve_packet"] = packet(
        data, load_di_rows(data, args.di_archive),
        load_system_update_hlsl(data, args.supplement_archive))
    data = derive(data)
    if args.write:
        write_atomic(args.requirements, original, data)
    print("SAMPLE_CURVE_PACKET=" + data["stage2_emitter_sample_curve_packet"]["status"])
    print("COUNTS=" + json.dumps(data["stage2_emitter_sample_curve_packet"]["counts"],
                                  sort_keys=True))
    print("STRICT_PROVEN_LINKS=" + str(data["stage2_status_ready_v1"]["proven_effect_links"]))


if __name__ == "__main__":
    main()
