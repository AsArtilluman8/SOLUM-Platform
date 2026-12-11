import hashlib
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from ueassettool.contracts import (
    _blueprint_component_template_indices,
    _niagara_binding_graph,
    _is_blueprint_contract_export,
    _niagara_compile_hash, _niagara_parameter_store, _niagara_scalar,
    _niagara_graph_slice, _niagara_pin_contract, _niagara_script_source_link,
    _niagara_variable_summary,
    _niagara_native_emitter_defaults,
    _niagara_native_script_versioning_defaults,
    _niagara_native_sprite_atlas_defaults,
)
from ueassettool.curve import _rich_curve


def _property(name: str, value: object) -> dict[str, object]:
    return {"name": name, "value": value, "decode_status": "decoded"}


def _type_definition(object_path: str) -> dict[str, object]:
    return {
        "properties": [
            _property("ClassStructOrEnum", {"package_index": -1, "object": object_path}),
            _property("UnderlyingType", 2),
            _property("Flags", 0),
        ],
        "terminated": True,
    }


def _offset_variable(name: str, object_path: str, offset: int) -> dict[str, object]:
    return {
        "serialization": "type-definition-registry",
        "name": name,
        "type_definition": _type_definition(object_path),
        "offset": offset,
    }


class NiagaraContractTests(unittest.TestCase):
    def test_script_versioning_native_default_requires_target_class_archetype_and_complete_property_stream(self):
        commit='bd14f12b6ec2153ef168a4ae958be8f68d3cd68b'
        export=SimpleNamespace(template_index=0,class_index=-1)
        package=SimpleNamespace(exports=[export],object_path=lambda index: {
            -1:'/Script/Niagara.NiagaraScript',2:'Custom.Archetype'}[index])
        decoded=dict(truth_status='VERIFIED',property_terminator_found=True,properties=[])
        result=_niagara_native_script_versioning_defaults(package,1,decoded,target_loader_commit=commit)
        self.assertFalse(result['values']['bVersioningEnabled'])
        self.assertEqual(result['target_loader_commit'],commit)
        self.assertIsNone(_niagara_native_script_versioning_defaults(package,1,decoded,target_loader_commit='other'))
        export.template_index=2
        self.assertIsNone(_niagara_native_script_versioning_defaults(package,1,decoded,target_loader_commit=commit))
        export.template_index=0
        decoded['properties']=[dict(name='bVersioningEnabled',decode_status='unsupported')]
        self.assertIsNone(_niagara_native_script_versioning_defaults(package,1,decoded,target_loader_commit=commit))
        decoded['properties']=[];decoded['property_terminator_found']=False
        self.assertIsNone(_niagara_native_script_versioning_defaults(package,1,decoded,target_loader_commit=commit))

    def test_sprite_atlas_native_defaults_are_version_archetype_and_stream_scoped(self):
        import copy
        export=SimpleNamespace(class_index=-1,template_index=0)
        package=SimpleNamespace(summary=SimpleNamespace(saved_by_engine_version=SimpleNamespace(
            display='5.1.1-23901901 ++UE5+Release-5.1')),exports=[export],
            object_path=lambda i:{0:'/Game/Actual.PackageRoot',-1:'/Script/Niagara.NiagaraSpriteRendererProperties',
                                  2:'Other.Template'}[i])
        decoded=dict(truth_status='VERIFIED',property_terminator_found=True,properties=[])
        result=_niagara_native_sprite_atlas_defaults(package,1,decoded)
        self.assertEqual(result['values'],{'SubImageSize':{'x':1.,'y':1.},'bSubImageBlend':False})
        decoded['properties']=[dict(name='bSubImageBlend',value=None,decode_status='unsupported')]
        self.assertNotIn('bSubImageBlend',_niagara_native_sprite_atlas_defaults(package,1,decoded)['values'])
        for field,value in (('truth_status','RAW_VERIFIED'),('property_terminator_found',False)):
            broken=copy.deepcopy(decoded);broken[field]=value
            self.assertIsNone(_niagara_native_sprite_atlas_defaults(package,1,broken))
        export.template_index=2
        self.assertIsNone(_niagara_native_sprite_atlas_defaults(package,1,decoded))
        export.template_index=0
        package.summary.saved_by_engine_version.display='5.0.0-19505902 ++UE5+Release-5.0'
        self.assertIsNone(_niagara_native_sprite_atlas_defaults(package,1,decoded))

    def test_native_defaults_require_exact_release_class_archetype_and_complete_stream(self):
        import copy
        export = SimpleNamespace(class_index=-1, template_index=0)
        package = SimpleNamespace(summary=SimpleNamespace(saved_by_engine_version=SimpleNamespace(
            display="5.0.0-19505902 ++UE5+Release-5.0")), exports=[export],
            object_path=lambda i: {0:"None", -1:"/Script/Niagara.NiagaraEmitter", 2:"Other.Template"}[i])
        decoded = {"truth_status":"VERIFIED", "property_terminator_found":True, "properties":[]}
        result = _niagara_native_emitter_defaults(package,1,decoded)
        self.assertEqual(result["values"],{"bDeterminism":False,"RandomSeed":0,
                                         "SimTarget":"ENiagaraSimTarget::CPUSim"})
        # A serialized but unsupported value must NOT become a class default.
        decoded["properties"].append({"name":"SimTarget","value":None,"decode_status":"unsupported"})
        self.assertNotIn("SimTarget",_niagara_native_emitter_defaults(package,1,decoded)["values"])
        for field,value in (("truth_status","RAW_VERIFIED"),("property_terminator_found",False)):
            broken=copy.deepcopy(decoded);broken[field]=value
            self.assertIsNone(_niagara_native_emitter_defaults(package,1,broken))
        decoded["properties"].append({"name":"VersionData","value":{}})
        self.assertIsNone(_niagara_native_emitter_defaults(package,1,decoded))
        decoded["properties"]=[];export.template_index=2
        self.assertIsNone(_niagara_native_emitter_defaults(package,1,decoded))
        export.template_index=0;package.summary.saved_by_engine_version.display="5.1.1-23901901"
        self.assertIsNone(_niagara_native_emitter_defaults(package,1,decoded))

    def test_real_ue50_emitter_native_defaults_are_not_inferred_from_gpu_script_presence(self):
        import json
        from ueassettool.package import UnrealPackage
        from ueassettool.contracts import _exports
        from tools.ue_asset_tool.scripts.summarize_niagara_contract import emitter_summary
        root=Path("/storage/emulated/0/Download/SOLUM_VFX_DONORS")
        catalogue=root/"translated/three_pack_effect_catalog.json"
        if not catalogue.is_file():self.skipTest("exact source catalogue absent")
        row=next(e for e in json.loads(catalogue.read_text())["niagara_systems"]
                 if e["pack"]=="Heal" and e["object"].endswith(".Vfx_HpUp"))
        with UnrealPackage(row["source_path"],hash_export_payloads=False) as package:
            emitters=_exports(package,lambda i,cls,obj: cls=="NiagaraEmitter" and obj.endswith(".NE_decal_bottom"))
        self.assertGreater(len(emitters),0)
        for emitter in emitters:
            summary=emitter_summary(emitter)
            self.assertFalse(summary["deterministic"])
            self.assertEqual(summary["random_seed"],0)
            self.assertEqual(summary["sim_target"],"ENiagaraSimTarget::CPUSim")
            self.assertEqual(summary["native_emitter_defaults"]["status"],"SOURCE_PROVEN_NATIVE_CDO_DEFAULTS")

    def test_binding_graph_keeps_semantic_payload_without_inventing_defaults(self):
        payload = {"AssignmentTargets": {"items": [{"name": "Particles.Color"}]},
                   "AssignmentDefaultValues": {"items": ["Engine.Owner.Color"]}}
        graph = {"nodes": [{"export_index": 1, "object": "Assignment",
                            "class": "NiagaraNodeAssignment", "properties": payload,
                            "pins": []}, {"export_index": 2, "object": "Unknown",
                            "class": "NiagaraNodeOp", "pins": []}]}
        result = _niagara_binding_graph(graph)
        self.assertEqual(result["nodes"][0]["source_properties"], payload)
        self.assertEqual(result["nodes"][1]["source_properties"], {})
        self.assertEqual(result["semantics"], "SERIALIZED_STAGE_GRAPH_NOT_EXECUTION_RECEIPT")

    def test_binding_graph_keeps_parameter_map_and_link_owner(self) -> None:
        graph = {"nodes": [{"export_index": 8, "object": "MapSet",
            "class": "NiagaraNodeParameterMapSet", "pins": [{
                "name": "Module.DynamicMaterialParameters.Param1", "direction": "input",
                "default_value": "123", "linked_to": [{"owning_node_index": 9,
                    "owning_node": "Curve", "pin_id": "target-guid"}]}]}],
            "edges": [{"from_node": 9, "to_node": 8}]}
        result = _niagara_binding_graph(graph)
        self.assertEqual(result["parameter_map_node_count"], 1)
        self.assertEqual(result["edges"], graph["edges"])
        pin = result["nodes"][0]["pins"][0]
        self.assertEqual(pin["value_source"], "LINKED_GRAPH")
        self.assertIsNone(pin["literal"])
        self.assertEqual(pin["links"][0]["node"], "Curve")

    def test_empty_terminated_rich_curve_is_verified_zero_key_curve(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            curve = _rich_curve(
                Path(directory) / "unused.uasset",
                {"properties": [], "terminated": True},
            )
        self.assertEqual(curve["status"], "VERIFIED")
        self.assertEqual(curve["key_count"], 0)
        self.assertEqual(curve["keys"], [])
        self.assertTrue(curve["empty_serialized_curve"])

    def test_function_pin_contract_preserves_literal_type_and_links(self) -> None:
        literal = _niagara_pin_contract({
            "name": "Mesh Scale Mode",
            "direction": "input",
            "source_index": -1,
            "type": {
                "category": "Enum",
                "subcategory": "None",
                "subcategory_object": "/Niagara/Enums/ENiagaraMeshScaleMode.ENiagaraMeshScaleMode",
                "container": "none",
                "is_reference": False,
                "is_const": False,
            },
            "default_value": "NewEnumerator3",
            "autogenerated_default_value": "NewEnumerator0",
            "default_object_index": 0,
            "default_object": "/Game/Test",
            "linked_to": [],
            "sub_pins": [],
            "parent_pin": None,
            "reference_pass_through": None,
            "persistent_guid": "literal-guid",
            "bitfield": 2,
            "reference": {"pin_id": "literal-pin"},
            "provenance": {"physical_offset": 123, "size": 24, "sha256": "a" * 64},
        })
        self.assertEqual(literal["name"], "Mesh Scale Mode")
        self.assertEqual(literal["type"]["object"], "/Niagara/Enums/ENiagaraMeshScaleMode.ENiagaraMeshScaleMode")
        self.assertEqual(literal["literal"], "NewEnumerator3")
        self.assertEqual(literal["value_source"], "LITERAL_OVERRIDE")
        self.assertEqual(literal["linked_count"], 0)
        self.assertEqual(literal["provenance"]["sha256"], "a" * 64)

        linked = _niagara_pin_contract({
            "name": "Scale Factor",
            "direction": "input",
            "source_index": -1,
            "type": {"category": "Type", "subcategory_object": "/Script/Niagara.NiagaraFloat"},
            "default_value": "99.0",
            "autogenerated_default_value": "1.0",
            "default_object_index": 0,
            "default_object": "/Game/Test",
            "linked_to": [{
                "owning_node_index": 44,
                "owning_node": "/Game/Test.DynamicInput",
                "pin_id": "source-pin",
            }],
            "sub_pins": [],
            "parent_pin": None,
            "reference_pass_through": None,
            "persistent_guid": "linked-guid",
            "bitfield": 2,
            "reference": {"pin_id": "linked-pin"},
            "provenance": {"physical_offset": 456, "size": 28, "sha256": "b" * 64},
        })
        self.assertIsNone(linked["literal"])
        self.assertEqual(linked["serialized_default"], "99.0")
        self.assertEqual(linked["value_source"], "LINKED_GRAPH")
        self.assertEqual(linked["linked_count"], 1)
        self.assertEqual(linked["links"][0]["node"], "/Game/Test.DynamicInput")

    def test_script_source_link_accepts_direct_emitter_and_sibling_ownership(self) -> None:
        package = SimpleNamespace(exports=[
            SimpleNamespace(class_name="NiagaraEmitter", outer_index=99),       # 1
            SimpleNamespace(class_name="NiagaraScript", outer_index=1),        # 2
            SimpleNamespace(class_name="NiagaraScript", outer_index=1),        # 3
            SimpleNamespace(class_name="NiagaraScriptSource", outer_index=1),  # 4 emitter shared
            SimpleNamespace(class_name="NiagaraScript", outer_index=99),       # 5 system spawn
            SimpleNamespace(class_name="NiagaraScript", outer_index=99),       # 6 system update
            SimpleNamespace(class_name="NiagaraScriptSource", outer_index=5),  # 7 direct/sibling
        ])
        emitter = _niagara_script_source_link(package, 2)
        self.assertEqual(emitter["status"], "VERIFIED")
        self.assertEqual(emitter["export_index"], 4)
        self.assertEqual(emitter["ownership"], "EMITTER_SHARED")
        direct = _niagara_script_source_link(package, 5)
        self.assertEqual(direct["export_index"], 7)
        self.assertEqual(direct["ownership"], "SCRIPT_DIRECT")
        sibling = _niagara_script_source_link(package, 6)
        self.assertEqual(sibling["export_index"], 7)
        self.assertEqual(sibling["ownership"], "SIBLING_SCRIPT_SHARED")

    def test_script_source_link_fails_closed_on_ambiguous_emitter_sources(self) -> None:
        package = SimpleNamespace(exports=[
            SimpleNamespace(class_name="NiagaraEmitter", outer_index=99),
            SimpleNamespace(class_name="NiagaraScript", outer_index=1),
            SimpleNamespace(class_name="NiagaraScriptSource", outer_index=1),
            SimpleNamespace(class_name="NiagaraScriptSource", outer_index=1),
        ])
        link = _niagara_script_source_link(package, 2)
        self.assertEqual(link["status"], "UNSUPPORTED")
        self.assertEqual(link["reason"], "AMBIGUOUS_EMITTER_SHARED_SOURCE")
        self.assertIsNone(link["export_index"])

    def test_graph_slice_follows_only_nodes_upstream_of_matching_usage_output(self) -> None:
        graph = {
            "nodes": [
                {"export_index": 10, "class": "NiagaraNodeFunctionCall"},
                {"export_index": 11, "class": "NiagaraNodeFunctionCall"},
                {"export_index": 12, "class": "NiagaraNodeOutput",
                 "properties": {"ScriptType": "ENiagaraScriptUsage::ParticleSpawnScript"}},
                {"export_index": 13, "class": "NiagaraNodeOutput",
                 "properties": {"ScriptType": "ENiagaraScriptUsage::ParticleUpdateScript"}},
                {"export_index": 14, "class": "NiagaraNodeParameterMapSet"},
            ],
            "edges": [
                # Native pin links are serialized from the owning pin, so a logical input link
                # can point away from its producer. Connectivity, not edge direction, owns stage.
                {"from_node": 14, "to_node": 10},
                {"from_node": 14, "to_node": 12},
                {"from_node": 11, "to_node": 13},
            ],
        }
        sliced = _niagara_graph_slice(
            graph, "ENiagaraScriptUsage::ParticleSpawnScriptInterpolated")
        self.assertEqual(sliced["status"], "VERIFIED")
        self.assertEqual(sliced["scope"], "USAGE_REACHABLE")
        self.assertEqual(
            [node["export_index"] for node in sliced["nodes"]], [10, 12, 14])
        self.assertEqual(len(sliced["edges"]), 2)

    def test_gpu_graph_slice_is_explicitly_combined_not_falsely_usage_exact(self) -> None:
        graph = {"nodes": [{"export_index": 10}], "edges": []}
        sliced = _niagara_graph_slice(
            graph, "ENiagaraScriptUsage::ParticleGPUComputeScript")
        self.assertEqual(sliced["status"], "RAW_VERIFIED")
        self.assertEqual(sliced["scope"], "GPU_COMBINED_GRAPH")
        self.assertEqual(sliced["reason"], "GPU_SCRIPT_SPANS_PARTICLE_STAGES")

    def test_blueprint_contract_includes_cdo_not_generated_instances(self) -> None:
        self.assertTrue(_is_blueprint_contract_export(
            "Ultra_Dynamic_Sky_C",
            "/Game/UDS/Ultra_Dynamic_Sky.Default__Ultra_Dynamic_Sky_C",
        ))
        self.assertFalse(_is_blueprint_contract_export(
            "Ultra_Dynamic_Sky_C",
            "/Game/UDS/Map.Ultra_Dynamic_Sky_C_0",
        ))
        self.assertTrue(_is_blueprint_contract_export(
            "K2Node_CallFunction", "/Game/UDS/BP.Graph.K2Node_CallFunction_0",
        ))

    def test_blueprint_component_templates_follow_only_scs_references(self) -> None:
        paths = {2: "/Game/BP.BP_C.Niagara_GEN_VARIABLE"}
        package = SimpleNamespace(exports=[object(), object()],
                                  object_path=lambda index: paths.get(index))
        node = {"class": "SCS_Node", "object": "/Game/BP.BP_C.SCS_Node_0",
                "properties": [_property("ComponentTemplate", {
                    "package_index": 2, "object": paths[2]})]}
        indices, refs = _blueprint_component_template_indices(package, [node])
        self.assertEqual(indices, {2})
        self.assertEqual(refs[0]["status"], "VERIFIED")
        self.assertEqual(refs[0]["template_object"], paths[2])
        bad = {**node, "properties": [_property("ComponentTemplate", {
            "package_index": 2, "object": "/Game/Other"})]}
        self.assertEqual(_blueprint_component_template_indices(package, [bad])[1][0]["reason"],
                         "SCS_COMPONENT_TEMPLATE_REFERENCE_INVALID")

    def test_bool_and_compile_hash_require_official_value_widths(self) -> None:
        for raw, expected in ((0, False), (-1, True)):
            decoded = _niagara_scalar(struct.pack("<i", raw), 0, "/Script/Niagara.NiagaraBool")
            self.assertEqual(decoded["status"], "VERIFIED")
            self.assertIs(decoded["value"], expected)
        self.assertEqual(_niagara_scalar(struct.pack("<i", 1), 0,
            "/Script/Niagara.NiagaraBool")["status"], "RAW_VERIFIED")
        invalid_bool = _niagara_scalar(struct.pack("<i", 2), 0, "/Script/Niagara.NiagaraBool")
        self.assertEqual(invalid_bool["status"], "RAW_VERIFIED")
        short_hash = {
            "properties": [_property("DataHash", {"items": list(range(19))})],
            "terminated": True,
        }
        self.assertEqual(_niagara_compile_hash(short_hash)["status"], "UNSUPPORTED")

    def test_parameter_store_decodes_offsets_and_checks_spans(self) -> None:
        data = struct.pack("<f4f", 0.25, 1.0, 0.5, 0.25, 1.0)
        store = {
            "properties": [
                _property("SortedParameterOffsets", {
                    "items": [
                        _offset_variable("NPC.Test.Amount", "/Script/Niagara.NiagaraFloat", 0),
                        _offset_variable("NPC.Test.Color", "/Script/CoreUObject.LinearColor", 4),
                    ],
                }),
                _property("ParameterData", {"items": list(data)}),
            ],
            "terminated": True,
        }
        decoded = _niagara_parameter_store(store)
        self.assertEqual(decoded["status"], "VERIFIED")
        self.assertEqual(decoded["parameter_count"], 2)
        self.assertEqual(decoded["parameters"][0]["value"]["value"], 0.25)
        self.assertEqual(decoded["parameters"][1]["value"]["value"], [1.0, 0.5, 0.25, 1.0])
        self.assertEqual(decoded["parameter_data"]["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(decoded["integrity"]["overlap_count"], 0)

    def test_parameter_store_rejects_out_of_bounds_value(self) -> None:
        store = {
            "properties": [
                _property("SortedParameterOffsets", {
                    "items": [_offset_variable("NPC.Test.Amount", "/Script/Niagara.NiagaraFloat", 4)],
                }),
                _property("ParameterData", {"items": [0, 0, 0, 0]}),
            ],
            "terminated": True,
        }
        decoded = _niagara_parameter_store(store)
        self.assertEqual(decoded["status"], "UNSUPPORTED")
        self.assertEqual(decoded["parameters"][0]["value"]["status"], "UNSUPPORTED")

    def test_variable_default_requires_matching_size_and_hash(self) -> None:
        data = struct.pack("<f", 2.5)
        variable = {
            "serialization": "type-definition-registry",
            "name": "NPC.Test.Amount",
            "type_definition": _type_definition("/Script/Niagara.NiagaraFloat"),
            "data_size": len(data),
            "data_hex": data.hex(),
            "data_sha256": hashlib.sha256(data).hexdigest(),
        }
        decoded = _niagara_variable_summary(variable)
        self.assertEqual(decoded["status"], "VERIFIED")
        self.assertEqual(decoded["default"]["value"], 2.5)
        variable["data_sha256"] = "0" * 64
        rejected = _niagara_variable_summary(variable)
        self.assertEqual(rejected["status"], "UNSUPPORTED")


if __name__ == "__main__":
    unittest.main()
