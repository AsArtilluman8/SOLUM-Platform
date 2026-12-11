import unittest
from pathlib import Path
import tempfile
from unittest import mock

from ueassettool.module_graph import advance_module_graphs, compile_graph_contract, reuse_source_policy_graphs, selected_system_stage_chain


def graph_fixture():
    identity = "/Niagara/Modules/Foo.Foo"
    source = identity + ".NiagaraScriptSource_0"
    def pin(index, name, direction):
        return {"reference": {"pin_id": f"pin-{index}-{name}"},
                "name": name, "direction": direction,
                "type": {"subcategory_object": "/Script/Niagara.NiagaraFloat"}}
    return {"status": "VERIFIED", "scripts": [{"object": identity,
            "exposed_version": "v1",
            "versions": [{"version": {"guid": "v1"}, "source": {"object": source}}]}],
            "graph": {"status": "VERIFIED", "graphs": [{
                "graph": source + ".NiagaraGraph_0", "nodes": [
                    {"export_index": 2, "class": "NiagaraNodeOp",
                     "properties": {"OpName": "Numeric::Add"},
                     "pins": [pin(2, "A", "input"), pin(2, "Result", "output")]},
                    {"export_index": 1, "class": "NiagaraNodeInput", "pins": [pin(1, "Value", "output")]}],
                "edges": [{"from_node": 2, "from_pin_id": "pin-2-A",
                           "to_node": 1, "to_pin_id": "pin-1-Value", "target_resolved": True}]}]}}


class ModuleGraphTest(unittest.TestCase):
    def test_legacy_empty_versions_require_exact_source_owner(self):
        doc=graph_fixture();script=doc['scripts'][0];identity=script['object'];source=script['versions'][0]['source']['object']
        script['versions']=[]
        script['source']=dict(status='VERIFIED',export_index=11,candidate_count=1,
            node_graph={'object':source+'.NiagaraGraph_0'})
        doc['exports']=[dict(export_index=11,**{'class':'NiagaraScriptSource'},object=source)]
        result=compile_graph_contract(doc,identity,None)
        self.assertIsNone(result['selected_version'])
        self.assertEqual(result['version_mode'],'LEGACY_UNVERSIONED_NATIVE_SOURCE')
        with self.assertRaisesRegex(ValueError,'VERSION_NOT_FOUND'):compile_graph_contract(doc,identity,'invented')
        doc['exports']=[]
        with self.assertRaisesRegex(ValueError,'LEGACY_SOURCE_OWNER_UNVERIFIED'):compile_graph_contract(doc,identity,None)

    def test_default_binding_payload_retains_selected_graph_only(self):
        doc = graph_fixture()
        graph = doc['graph']['graphs'][0]['graph']
        payload = [{'name': 'DefaultBinding', 'value': {'name': 'Emitter.LoopedAge'}}]
        doc['exports'] = [
            {'class': 'NiagaraScriptVariable', 'object': graph + '.Variable_0',
             'truth_status': 'VERIFIED', 'export_index': 10, 'properties': payload},
            {'class': 'NiagaraScriptVariable', 'object': '/Other.Graph.Variable_0',
             'truth_status': 'VERIFIED', 'export_index': 11, 'properties': payload}]
        result = compile_graph_contract(doc, doc['scripts'][0]['object'], 'v1')
        defaults = result['script_variable_defaults']
        self.assertEqual(len(defaults), 1)
        self.assertEqual(defaults[0]['properties'], payload)
        payload[0]['name'] = 'changed'
        self.assertEqual(defaults[0]['properties'][0]['name'], 'DefaultBinding')
        doc['exports'][0]['truth_status'] = 'UNSUPPORTED'
        with self.assertRaisesRegex(ValueError, 'MODULE_SCRIPT_VARIABLE_SOURCE_UNVERIFIED'):
            compile_graph_contract(doc, doc['scripts'][0]['object'], 'v1')

    def test_null_direct_graph_uses_only_selected_version_owner(self):
        doc = graph_fixture()
        script = doc['scripts'][0]
        script['source'] = {'node_graph': None}
        result = compile_graph_contract(doc, script['object'], 'v1')
        self.assertEqual(result['source_graph'], doc['graph']['graphs'][0]['graph'])
        script['source']['node_graph'] = 'invalid-reference'
        with self.assertRaisesRegex(ValueError, 'MODULE_SOURCE_GRAPH_REFERENCE_INVALID'):
            compile_graph_contract(doc, script['object'], 'v1')

    def test_original_shared_system_graph_selects_usage_and_exact_handles(self):
        import copy,json
        base=Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/warrior/slash_heavy_proj')
        source_path=base/'PS_Projectile_Ground.niagara.summary.json'
        if not source_path.is_file():self.skipTest('saved original system source unavailable')
        source=json.loads(source_path.read_bytes())
        graph=json.loads((base/'import_pipeline/module_graphs/source_system_update_original.json').read_bytes())
        usage='ENiagaraScriptUsage::SystemUpdateScript'
        result=selected_system_stage_chain(graph,source,usage)
        self.assertEqual(result['calls'][0]['function_script'],'/Niagara/Modules/System/SystemState.SystemState')
        emitters=[c for c in result['calls'] if c['kind']=='EMITTER']
        self.assertEqual((len(emitters),sum(c['enabled'] for c in emitters)),(9,8))
        renamed=copy.deepcopy(source)
        for h in renamed['systems'][0]['emitters']:h['name']='SAME_DISPLAY_NAME'
        self.assertEqual(result,selected_system_stage_chain(graph,renamed,usage))
        bad=copy.deepcopy(source);bad['source']['sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'SOURCE_UNVERIFIED'):selected_system_stage_chain(graph,bad,usage)
        bad=copy.deepcopy(graph)
        emitter=next(n for n in bad['nodes'] if n['kind']=='NiagaraNodeEmitter'
                     and n['source_properties']['ScriptType']=='ENiagaraScriptUsage::EmitterUpdateScript')
        emitter['source_properties']['EmitterHandleId']='0'*32
        with self.assertRaisesRegex(ValueError,'CALL_MISMATCH'):selected_system_stage_chain(bad,source,usage)
        bad=copy.deepcopy(graph)
        output=next(n for n in bad['nodes'] if n['kind']=='NiagaraNodeOutput'
                    and n['source_properties']['ScriptType']==usage)
        bad['edges']=[e for e in bad['edges'] if e['target_node']!=output['id']]
        with self.assertRaisesRegex(ValueError,'INPUT_UNBOUND'):selected_system_stage_chain(bad,source,usage)

    def test_exact_system_graph_reference_uses_selected_source_not_name_guess(self):
        import copy
        doc=graph_fixture();script=doc['scripts'][0]
        owner=script['versions'][0]['source']['object']
        graph=doc['graph']['graphs'][0];graph['graph']=owner+'.SystemScriptGraph'
        script['source']={'status':'VERIFIED','candidate_count':1,
            'node_graph':{'object':graph['graph']}}
        result=compile_graph_contract(doc,script['object'],'v1')
        self.assertEqual(result['source_graph'],graph['graph'])
        wrong=copy.deepcopy(doc);wrong['scripts'][0]['source']['node_graph']['object']='/Other.Source.SystemScriptGraph'
        with self.assertRaisesRegex(ValueError,'MODULE_VERSION_GRAPH_NOT_UNIQUE'):
            compile_graph_contract(wrong,script['object'],'v1')
        wrong=copy.deepcopy(doc);wrong['scripts'][0]['source']['candidate_count']=2
        with self.assertRaisesRegex(ValueError,'MODULE_VERSION_GRAPH_NOT_UNIQUE'):
            compile_graph_contract(wrong,script['object'],'v1')

    def test_reuse_matches_version_and_bytes_and_is_atomic(self):
        import copy
        import hashlib
        engine="5.1.1-23901901 ++UE5+Release-5.1"
        identity="/Niagara/Modules/Foo.Foo"
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'Modules').mkdir();(root/'Enums').mkdir()
            path=root/'Modules/Foo.uasset';path.write_bytes(b'exact-source-fixture')
            graph={'schema':'solum.niagara-versioned-graph-ir/v1','status':'STRUCTURAL_IR_ONLY',
                'source_identity':identity,'selected_version':'v1','version_mode':'SERIALIZED_SELECTED',
                'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                'source_enum_root':str(root/'Enums'),'nodes':[]}
            key=identity+'|v1'
            candidate={'source_engine':engine,'source_module_graphs':{key:graph}}
            motion={'source_engine':engine,'stages':[{'function_calls':[
                {'function_script':identity,'selected_script_version':'v1'},
                {'function_script':identity,'selected_script_version':'v2'}]}]}
            result=reuse_source_policy_graphs(motion,[candidate])
            self.assertEqual(result['joined'],[key]);self.assertEqual(result['remaining_direct_keys'],[identity+'|v2'])
            self.assertFalse(result['runtime_admitted'])
            child=copy.deepcopy(graph);child['source_identity']=identity
            parent={'nodes':[{'kind':'NiagaraNodeFunctionCall','function_script':identity,
                              'selected_script_version':'v1'}]}
            nested={'source_engine':engine,'stages':[],
                    'source_module_graphs':{'parent|v1':parent}}
            nested_result=reuse_source_policy_graphs(nested,[candidate])
            self.assertEqual(nested_result['joined'],[key])
            self.assertEqual(nested_result['remaining_nested_keys'],[])
            self.assertIsNot(motion['source_module_graphs'][key],graph)
            motion['source_module_graphs'][key]['nodes'].append('local')
            self.assertEqual(graph['nodes'],[])
            clean={k:v for k,v in motion.items() if k!='source_module_graphs'}
            bad=copy.deepcopy(candidate);bad['source_module_graphs'][key]['source_sha256']='0'*64
            before=copy.deepcopy(clean)
            with self.assertRaisesRegex(ValueError,'SOURCE_BYTES_MISMATCH'):
                reuse_source_policy_graphs(clean,[candidate,bad])
            self.assertEqual(clean,before)
            wrong=copy.deepcopy(candidate);wrong['source_module_graphs'][key]['selected_version']='v2'
            with self.assertRaisesRegex(ValueError,'GRAPH_IDENTITY_MISMATCH'):
                reuse_source_policy_graphs(clean,[wrong])
            self.assertEqual(reuse_source_policy_graphs(clean,[dict(candidate,source_engine='5.0')])['joined'],[])

    def test_reuse_traverses_new_parents_and_rolls_back_invalid_nested_source(self):
        import copy
        import hashlib
        engine="5.1.1-23901901 ++UE5+Release-5.1"
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'Modules').mkdir();(root/'Enums').mkdir()
            graphs={}
            for name, child in (('Parent','Child'),('Child','Leaf'),('Leaf','Parent')):
                identity='/Niagara/Modules/'+name+'.'+name
                path=root/'Modules'/(name+'.uasset');path.write_bytes(name.encode())
                graphs[identity+'|v1']={'schema':'solum.niagara-versioned-graph-ir/v1',
                    'status':'STRUCTURAL_IR_ONLY','source_identity':identity,
                    'selected_version':'v1','version_mode':'SERIALIZED_SELECTED',
                    'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                    'source_enum_root':str(root/'Enums'),
                    'nodes':[{'kind':'NiagaraNodeFunctionCall',
                        'function_script':'/Niagara/Modules/'+child+'.'+child,
                        'selected_script_version':'v1'}]}
            motion={'source_engine':engine,'stages':[{'function_calls':[
                {'function_script':'/Niagara/Modules/Parent.Parent','selected_script_version':'v1'}]}]}
            candidate={'source_engine':engine,'source_module_graphs':graphs}
            result=reuse_source_policy_graphs(motion,[candidate])
            self.assertEqual(set(result['joined']),set(graphs))
            self.assertEqual(result['remaining_nested_keys'],[])
            self.assertFalse(result['runtime_admitted'])
            fresh={k:copy.deepcopy(v) for k,v in motion.items() if k!='source_module_graphs'}
            before=copy.deepcopy(fresh)
            wrong=copy.deepcopy(candidate)
            wrong['source_module_graphs']['/Niagara/Modules/Leaf.Leaf|v1']['source_sha256']='0'*64
            with self.assertRaisesRegex(ValueError,'SOURCE_BYTES_MISMATCH'):
                reuse_source_policy_graphs(fresh,[wrong])
            self.assertEqual(fresh,before)

    def test_same_package_generated_graphs_decode_once_and_cache(self):
        source = graph_fixture()
        first_identity = source["scripts"][0]["object"]
        second_identity = "None.OtherAssignment"
        source["scripts"].append({**source["scripts"][0], "object": second_identity})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "effect.uasset"
            path.write_bytes(b"verified-fixture")
            import hashlib
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            inventory = {"schema": "solum.niagara-module-sources/v1", "functions": [
                {"identity": identity, "selected_script_version": "v1", "source_sha256": digest,
                 "source_path": str(path), "source_scope": "SAME_PACKAGE", "call_count": 1,
                 "state": "PRESENT_HASHED_GRAPH_UNVERIFIED", "reason_code": None}
                for identity in (first_identity, second_identity)]}
            with mock.patch("ueassettool.module_graph.export_niagara_contract", return_value=source) as decode:
                result = advance_module_graphs(inventory, Path(directory) / "graphs", "decoder", 2)
                self.assertEqual(result["structural_ir_ready_count"], 2)
                self.assertEqual(decode.call_count, 1)
                source["source"] = {"path": str(path), "sha256": digest}
                prepared = advance_module_graphs(inventory, Path(directory) / "prepared", "decoder", 2,
                                                 source_contracts={str(path): source})
                self.assertEqual(prepared["structural_ir_ready_count"], 2)
                self.assertEqual(decode.call_count, 1)
                bad = {**source, "source": {"path": str(path), "sha256": "other"}}
                prepared = advance_module_graphs(inventory, Path(directory) / "bad", "decoder", 2,
                                                 source_contracts={str(path): bad})
                self.assertEqual(prepared["blocked_count"], 2)
                self.assertTrue(all("PREPARED_CONTRACT_MISMATCH" in row["reason_code"]
                                    for row in prepared["functions"]))
                result = advance_module_graphs(inventory, Path(directory) / "graphs", "decoder", 2)
                self.assertEqual(result["new_compile_attempts"], 0)
                self.assertEqual(decode.call_count, 1)
                path.write_bytes(b"changed-source")
                result = advance_module_graphs(inventory, Path(directory) / "graphs", "new-decoder", 2)
                self.assertEqual(result["blocked_count"], 2)
                self.assertTrue(all("HASH_CHANGED" in row["reason_code"] for row in result["functions"]))
                self.assertEqual(decode.call_count, 1)

    def test_incremental_budget_and_cache_do_not_recompile_success(self):
        inventory = {"schema": "solum.niagara-module-sources/v1", "functions": [
            {"identity": f"/Niagara/Modules/Foo{i}.Foo{i}",
             "selected_script_version": "v1", "source_sha256": str(i),
             "source_path": f"/nonexistent/{i}.uasset", "call_count": 2 - i,
             "state": "PRESENT_HASHED_GRAPH_UNVERIFIED", "reason_code": "MODULE_GRAPH_NOT_LOWERED"}
            for i in range(2)]}
        with tempfile.TemporaryDirectory() as temporary:
            with mock.patch("ueassettool.module_graph.compile_module_source",
                            return_value={"schema": "solum.niagara-versioned-graph-ir/v1"}) as compile_one:
                first = advance_module_graphs(inventory, temporary, "decoder-v1", 1)
                self.assertEqual(first["structural_ir_ready_count"], 1)
                self.assertEqual(first["pending_count"], 1)
                second = advance_module_graphs(inventory, temporary, "decoder-v1", 1)
                self.assertEqual(second["structural_ir_ready_count"], 2)
                third = advance_module_graphs(inventory, temporary, "decoder-v1", 1)
                self.assertEqual(third["new_compile_attempts"], 0)
                self.assertEqual(compile_one.call_count, 2)
                self.assertTrue((Path(temporary) / "index.json").is_file())

    def test_versioned_graph_normalizes_edge_direction(self):
        result = compile_graph_contract(graph_fixture(), "/Niagara/Modules/Foo.Foo", "v1")
        self.assertEqual([node["id"] for node in result["nodes"]], [1, 2])
        self.assertEqual(result["math_op_counts"], {"Numeric::Add": 1})
        self.assertEqual(result["edges"][0]["source_node"], 1)
        self.assertFalse(result["executable"])

    def test_ir_preserves_unlinked_literal_and_nested_call_identity(self):
        source = graph_fixture()
        graph = source["graph"]["graphs"][0]
        math_input = graph["nodes"][0]["pins"][0]
        math_input["persistent_guid"] = "authored-guid"
        math_input["default_value"] = "2.5"
        math_input["autogenerated_default_value"] = "1.0"
        graph["nodes"].append({"export_index": 3, "class": "NiagaraNodeFunctionCall",
                               "properties": {"FunctionScript": {"object": "/Niagara/Functions/Foo.Foo"},
                                              "SelectedScriptVersion": "function-version",
                                              "Signature": {"properties": [{"name": "Name", "value": "Foo",
                                                                             "decode_status": "decoded"}]}},
                               "pins": []})
        result = compile_graph_contract(source, "/Niagara/Modules/Foo.Foo", "v1")
        math = next(node for node in result["nodes"] if node["id"] == 2)
        self.assertEqual(math["pins"][0]["literal"], "2.5")
        self.assertEqual(math["pins"][0]["persistent_guid"], "authored-guid")
        self.assertEqual(math["pins"][0]["value_source"], "LITERAL_OVERRIDE")
        function = next(node for node in result["nodes"] if node["id"] == 3)
        self.assertEqual(function["function_script"], "/Niagara/Functions/Foo.Foo")
        self.assertEqual(function["selected_script_version"], "function-version")
        self.assertEqual(function["signature"]["name"], "Foo")
        self.assertFalse(result["executable"])

    def test_ir_retains_active_semantic_properties_for_unlowered_nodes(self):
        source = graph_fixture()
        graph = source["graph"]["graphs"][0]
        cases = [
            ("NiagaraNodeCustomHlsl", {"CustomHlsl": "Out = In * 2;"}),
            ("NiagaraNodeConvert", {"Connections": [{"SourcePropertyId": "x"}]}),
            ("NiagaraNodeIf", {"ConditionPinGuid": "condition-guid",
                                "PathAssociatedPinGuids": [{"InputTruePinGuid": "true-guid"}]}),
            ("NiagaraNodeSelect", {"SelectorPinGuid": "selector-guid",
                                    "NumOptionsPerVariable": 3}),
        ]
        for index, (kind, properties) in enumerate(cases, 3):
            graph["nodes"].append({"export_index": index, "class": kind,
                                   "properties": properties, "pins": []})
        result = compile_graph_contract(source, "/Niagara/Modules/Foo.Foo", "v1")
        for index, (_, properties) in enumerate(cases, 3):
            self.assertEqual(next(node for node in result["nodes"]
                                  if node["id"] == index)["source_properties"], properties)
        self.assertFalse(result["executable"])

    def test_missing_version_or_bad_edge_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "MODULE_SELECTED_VERSION_NOT_FOUND"):
            compile_graph_contract(graph_fixture(), "/Niagara/Modules/Foo.Foo", "v2")
        source = graph_fixture()
        source["graph"]["graphs"][0]["edges"][0]["target_resolved"] = False
        with self.assertRaisesRegex(ValueError, "MODULE_GRAPH_EDGE_UNRESOLVED"):
            compile_graph_contract(source, "/Niagara/Modules/Foo.Foo", "v1")

    def test_missing_serialized_version_is_structural_only_single_version(self):
        source = graph_fixture()
        source["scripts"][0]["object"] = "None.Foo"
        result = compile_graph_contract(source, "/Niagara/Modules/Foo.Foo", None)
        self.assertEqual(result["selected_version"], "v1")
        self.assertEqual(result["version_mode"], "SINGLE_AVAILABLE_VERSION_UNVERIFIED_RUNTIME_SELECTION")
        self.assertFalse(result["executable"])

    def test_missing_serialized_version_never_guesses_exposed_for_multiversion(self):
        source = graph_fixture()
        source["scripts"][0]["versions"].append(
            {"version": {"guid": "v2"}, "source": {"object": "another-source"}})
        with self.assertRaisesRegex(ValueError, "MODULE_SELECTED_VERSION_MISSING_MULTIPLE_AVAILABLE"):
            compile_graph_contract(source, "/Niagara/Modules/Foo.Foo", None)


if __name__ == "__main__":
    unittest.main()
