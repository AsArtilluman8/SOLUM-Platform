import json
from pathlib import Path
import tempfile
import unittest

from ueassettool.import_preflight import preflight, resolve_instance_chain
from ueassettool.errors import UEAssetError


class ImportPreflightTests(unittest.TestCase):
    def test_nested_instances_keep_nearest_valid_override_and_enabled_parent_properties(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);paths={name:root/(name+'.json') for name in ('base','parent','child')}
            base=dict(status='VERIFIED',source=dict(engine='5.1.1-test'),roots=[dict(object='base',class_='Material')])
            base['roots'][0]['class']=base['roots'][0].pop('class_')
            parameter=lambda kind,name,value:dict(kind=kind,name=name,value=value,status='VERIFIED',association='GlobalParameter')
            instance=lambda name,parent,values:dict(status='VERIFIED',source=dict(engine='5.1.1-test'),
                material_instances=[dict(object=name,parent=dict(object=parent),dynamic_parameters=values,
                    static_parameters=[],base_property_overrides=dict(override_flags={},serialized_fields={},
                    provenance=dict(container=dict(decode_status='decoded'))))])
            parent=instance('parent','base',[parameter('scalar','S',2),parameter('texture','T',dict(object='texture'))])
            parent['material_instances'][0]['base_property_overrides'].update(
                override_flags={'bOverride_BlendMode':True},serialized_fields={'BlendMode':'BLEND_Additive'})
            parent['material_instances'][0]['static_parameters']=[dict(kind='static_switch',name='switch',override=True,value={'Value':True})]
            child=instance('child','parent',[parameter('scalar','S',3),parameter('texture','T',dict(object=None))])
            child['material_instances'][0]['base_property_overrides'].update(
                override_flags={'bOverride_BlendMode':False},serialized_fields={'BlendMode':'BLEND_Opaque'})
            child['material_instances'][0]['static_parameters']=[dict(kind='static_switch',name='switch',override=False,value={'Value':False})]
            documents={paths[k]:v for k,v in dict(base=base,parent=parent,child=child).items()}
            for path,data in documents.items():path.write_text(json.dumps(data))
            before=json.dumps(child,sort_keys=True)
            _,effective,receipt=resolve_instance_chain(paths['child'],documents,lambda target:{paths[target]})
            record=effective['material_instances'][0]
            values={p['name']:p['value'] for p in record['dynamic_parameters']}
            self.assertEqual(values,{'S':3,'T':{'object':'texture'}})
            self.assertEqual(record['base_property_overrides']['serialized_fields']['BlendMode'],'BLEND_Additive')
            self.assertEqual(record['static_parameters'][0]['value']['Value'],True)
            self.assertEqual(record['parent']['object'],'base');self.assertEqual(len(receipt['chain']),2)
            self.assertEqual(json.dumps(child,sort_keys=True),before)
            parent['material_instances'][0]['parent']['object']='child'
            with self.assertRaisesRegex(UEAssetError,'MATERIAL_INSTANCE_PARENT_CYCLE'):
                resolve_instance_chain(paths['child'],documents,lambda target:{paths[target]})
            parent['material_instances'][0]['parent']['object']='base';parent['source']['engine']='5.0.3-test'
            with self.assertRaisesRegex(UEAssetError,'MATERIAL_INSTANCE_CHAIN_VERSION_UNPROVEN'):
                resolve_instance_chain(paths['child'],documents,lambda target:{paths[target]})

    def write(self, folder, name, identity, target):
        path = Path(folder) / name
        path.write_text(json.dumps({"schema": "ueassettool.material-contract/v1",
                                   "status": "VERIFIED", "roots": [{"object": identity}],
                                   "binding": {"object_path": target}}))
        return path

    def test_transitive_cycle_and_nested_soft_reference(self):
        with tempfile.TemporaryDirectory() as folder:
            root = self.write(folder, "a.json", "/Game/A.A", "/Game/B.B")
            self.write(folder, "b.json", "/Game/B.B", "/Game/A.A")
            result = preflight(root, folder)
            self.assertEqual(len(result["contracts"]), 2)
            self.assertFalse(result["ready_for_capture"])
            self.assertNotIn("MISSING_CONTRACT", result["dependency_counts"])

    def test_ambiguous_identity_is_not_arbitrarily_selected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = self.write(folder, "a.json", "/Game/A.A", "/Game/B.B")
            self.write(folder, "b.json", "/Game/B.B", "/Game/B.B")
            self.write(folder, "other.json", "/Game/B.B", "/Game/B.B")
            result = preflight(root, folder)
            self.assertEqual(len(result["contracts"]), 1)
            self.assertEqual(result["dependency_counts"]["AMBIGUOUS"], 1)

    def test_generated_report_does_not_certify_missing_input(self):
        with tempfile.TemporaryDirectory() as folder:
            root = self.write(folder, "a.json", "/Game/A.A", "/Game/Missing.Missing")
            output = Path(folder) / "report.json"
            first = preflight(root, folder)
            output.write_text(json.dumps(first))
            second = preflight(root, folder)
            self.assertEqual(first, second)
            self.assertEqual(second["dependency_counts"]["MISSING_CONTRACT"], 1)

    def test_exact_source_path_resolves_cooked_none_package_reference(self):
        with tempfile.TemporaryDirectory() as folder:
            root = self.write(folder, "root.json", "/Game/Scene.Scene",
                              "/Game/PortalVFX/Materials/M.M")
            source = Path(folder) / "material.json"
            source.write_text(json.dumps({
                "schema": "ueassettool.material-contract/v1", "status": "VERIFIED",
                "source": {"path": "/verified/PortalVFX/Materials/M.uasset"},
                "roots": [{"object": "None.M"}],
            }))
            result = preflight(root, folder)
            self.assertEqual(len(result["contracts"]), 2)
            self.assertNotIn("MISSING_CONTRACT", result["dependency_counts"])

    def test_directly_referenced_base_material_gets_execution_plan(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "effect.json"
            root.write_text(json.dumps({
                "schema": "solum.niagara-translation-summary/v2",
                "game_dependencies": [{"object": "/Game/Vfx/M_Lava.M_Lava"}],
            }))
            material = Path(folder) / "lava.json"
            material.write_text(json.dumps({
                "schema": "ueassettool.material-contract/v1", "status": "VERIFIED",
                "roots": [{"object": "/Game/Vfx/M_Lava.M_Lava"}],
                "graph": {
                    "nodes": [{"object": "constant", "class": "MaterialExpressionConstant",
                               "parse_status": "decoded_properties", "attributes": {"R": 1.0},
                               "inputs": []}],
                    "material_outputs": [{"slot": "Opacity", "connected": True,
                                          "expression": {"object": "constant"}}],
                },
            }))
            result = preflight(root, folder)
            self.assertEqual(len(result["material_plans"]), 1)
            self.assertEqual(result["material_plans"][0]["source_kind"], "DIRECT_MATERIAL")
            self.assertEqual(result["material_plans"][0]["material"], str(material))
            self.assertEqual(result["material_plans"][0]["plan"]["status"], "PLANNED_NOT_LOWERED")

    def test_verified_mesh_slot_material_enters_closure_but_blocked_slot_does_not(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "effect.json"
            root.write_text(json.dumps({
                "schema": "solum.niagara-translation-summary/v2",
                "mesh_material_slots": [
                    {"status": "VERIFIED_SINGLE_SLOT", "material": "/Game/Vfx/Chain.Chain"},
                    {"status": "BLOCKED", "material": "/Game/Vfx/Unknown.Unknown"}],
            }))
            material = Path(folder) / "chain.json"
            material.write_text(json.dumps({
                "schema": "ueassettool.material-contract/v1", "status": "VERIFIED",
                "roots": [{"object": "/Game/Vfx/Chain.Chain"}],
                "graph": {"nodes": [{"object": "constant", "class": "MaterialExpressionConstant",
                                     "parse_status": "decoded_properties", "attributes": {"R": 1.0},
                                     "inputs": []}],
                          "material_outputs": [{"slot": "Opacity", "connected": True,
                                                "expression": {"object": "constant"}}]},
            }))
            result = preflight(root, folder)
            self.assertEqual(len(result["contracts"]), 2)
            self.assertEqual(len(result["material_plans"]), 1)
            self.assertEqual(result["material_plans"][0]["material"], str(material))
            self.assertNotIn("MISSING_CONTRACT", result["dependency_counts"])


if __name__ == "__main__":
    unittest.main()
