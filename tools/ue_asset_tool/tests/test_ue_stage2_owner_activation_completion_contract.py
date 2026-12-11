"""Narrow negative controls; topology/provenance is not full owner certification."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import ue_stage2_owner_activation_completion_contract as owner


@unittest.skipUnless(all(os.getenv(k) for k in ('SOLUM_STAGE2_LEDGER', 'SOLUM_STAGE2_EDITOR_ARCHIVE', 'SOLUM_STAGE2_SOURCE_ROOT')), 'exact saved source inputs required')
class PlacedMapComponentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(Path(os.environ['SOLUM_STAGE2_LEDGER']).read_bytes())
        cls.runtime = Path(os.environ['SOLUM_STAGE2_SOURCE_ROOT']).parent
        cls.root = Path(os.environ['SOLUM_STAGE2_SOURCE_ROOT'])/owner.COMMIT
        cls.audit = json.loads((cls.runtime/'stage2_owner_activation_completion_audit.json').read_bytes())
        wanted = {c['source_file'] for c in cls.audit['components'] if '/Maps/' in c['package']}
        cls.docs = owner.original_packages(Path(os.environ['SOLUM_STAGE2_EDITOR_ARCHIVE']), cls.runtime/'stage2_export_cache', wanted)

    def test_thirteen_native_roots_not_scs_or_activation_credit(self):
        d = copy.deepcopy(self.data)
        keys = owner.publish_map_component_contract(d, self.audit, self.docs, self.root)
        self.assertEqual(len(keys), 13)
        for k,r in self.data['stage2_active_dependency_worklist']['items'].items():
            if k not in keys:
                self.assertEqual(r['control']['version_proofs'], d['stage2_active_dependency_worklist']['items'][k]['control']['version_proofs'])

    def test_map_only_owner_credit_not_blueprint_owner(self):
        d=copy.deepcopy(self.data)
        keys=owner.publish_map_only_activation(d,self.audit,self.root)
        self.assertEqual(len(keys),10)
        for k,r in self.data['stage2_active_dependency_worklist']['items'].items():
            if k not in keys:self.assertEqual(r['control']['version_proofs'],d['stage2_active_dependency_worklist']['items'][k]['control']['version_proofs'])

    def test_map_owner_requires_proven_component_and_authored_activation(self):
        a=copy.deepcopy(self.audit)
        r=next(r for r in a['owner_requirements'] if r['owner_packages']==['/Game/Barbar/Maps/Showcase'])
        c=next(c for c in a['components'] if c['effect']==r['effect'])
        c['typed_properties']['bAutoActivate']['value_ue_text']='False'
        with self.assertRaisesRegex(ValueError,'AUTOACTIVATE_BRANCH_CHANGED'):owner.publish_map_only_activation(copy.deepcopy(self.data),a,self.root)
        d=copy.deepcopy(self.data)
        d['stage2_active_dependency_worklist']['items']['SOURCE_COMPONENT_INSTANCE::'+c['path']]['control']['version_proofs'][owner.VERSION]['ue_rule']='UNASSESSED'
        with self.assertRaisesRegex(ValueError,'COMPONENT_SOURCE_UNPROVEN'):owner.publish_map_only_activation(d,self.audit,self.root)

    def test_authored_root_identity_must_match(self):
        docs = copy.deepcopy(self.docs)
        component = next(c for c in self.audit['components'] if c['source_file'] in docs)
        actor_path = component['path'].rsplit('.',1)[0]
        actor = next(o for o in docs[component['source_file']]['objects'] if o['path'] == actor_path)
        next(p for p in actor['properties'] if p['name'] == 'RootComponent')['value_ue_text'] = 'WrongRoot'
        with self.assertRaisesRegex(ValueError, 'NOT_ACTOR_ROOT'):
            owner.publish_map_component_contract(copy.deepcopy(self.data), self.audit, docs, self.root)

    def test_current_typed_fields_not_replaced_by_class_defaults(self):
        audit = copy.deepcopy(self.audit)
        component = next(c for c in audit['components'] if c['source_file'] in self.docs)
        component['typed_properties']['bAutoActivate']['value_ue_text'] = 'False'
        with self.assertRaisesRegex(ValueError, 'TYPED_INPUT_CHANGED'):
            owner.publish_map_component_contract(copy.deepcopy(self.data), audit, self.docs, self.root)


def fixture():
    prop = {"name": "PinCategory", "type": "FName", "owner_type": "PinType", "value_ue_text": "exec"}
    pin = {"guid": "P", "name": "then", "direction": "OUTPUT", "default_value": "",
           "default_object_path": "None", "linked_owner_pin_guids": []}
    node = {"path": "BP:Event", "class_name": "Entry", "pins": [pin]}
    obj = {"path": "BP:Event", "class": "Entry", "pins": [dict(pin, type={"properties": [prop]})]}
    return {"nodes": [node]}, {"objects": [obj]}


class SavedTimelinePrograms(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runtime=Path('/root/.local/state/solum-codex/644af050bc09e8fe')
        marker=cls.runtime/'stage2_owner_activation_completion_audit.json'
        if not marker.exists():raise unittest.SkipTest('original owner cache required')
        cls.audit=json.loads(marker.read_bytes())
        index=json.loads(Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/editor_native_export_v1/run_repair_v1/index.json').read_bytes())
        cls.inputs=[]
        for package,topology in cls.audit['original_epoch_blueprints'].items():
            if not any(n['class'].endswith('.K2Node_Timeline') for g in topology['authored_graphs'] for n in g['nodes']):continue
            document=owner.cache_tool.read_cached(cls.runtime/'stage2_export_cache'/index['packages'][package]['file'])
            cls.inputs.append((topology,document))

    def test_six_real_templates_preserve_track_consumers_and_callbacks(self):
        programs=[r for t,d in self.inputs for r in owner.source_timeline_program(t,d)]
        self.assertEqual(len(programs),6)
        for p in programs:
            self.assertEqual(len(p['tracks']),1)
            self.assertTrue(p['tracks'][0]['output_pin']['linked_owner_pin_guids'])
            self.assertEqual([r['name'] for r in p['callbacks']],['Update','Finished'])
            self.assertEqual(p['proof_credit'],0)
        ultimate=next(p for p in programs if 'BP_BarBar_Skill_Ultimate.' in p['node'])
        self.assertEqual(ultimate['template_properties']['TimelineLength']['value_ue_text'],'0.800000')
        self.assertEqual(ultimate['template_properties']['bAutoPlay']['value_ue_text'],'False')

    def test_controls_do_not_invent_reset_and_values_have_source_authority(self):
        for op, position, reverse, playing in (
                ('Play', .4, False, True), ('PlayFromStart', 0., False, True),
                ('Reverse', .4, True, True), ('ReverseFromEnd', .8, True, True),
                ('Stop', .4, True, False)):
            self.assertEqual(owner.timeline_control_reference(op, .4, .8, True, False),
                             dict(position=position, reverse=reverse, playing=playing))
        with self.assertRaisesRegex(ValueError, 'CONTROL_REFERENCE_UNSUPPORTED'):
            owner.timeline_control_reference('GuessRestart', .4, .8, False, False)
        root=self.runtime/'stage2_ue_source'/owner.COMMIT
        proof=owner.verify_owner_value_sources(root)
        self.assertEqual(proof['proof_credit'],0)
        self.assertIn('bFireUpdate defaultTrue',proof['rules']['timeline_control'])


class SavedOwnerSourcePackets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runtime=Path('/root/.local/state/solum-codex/644af050bc09e8fe')
        marker=cls.runtime/'stage2_owner_activation_completion_audit.json'
        if not marker.exists():raise unittest.SkipTest('original owner cache required')
        cls.audit=json.loads(marker.read_bytes())
        index=json.loads(Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/editor_native_export_v1/run_repair_v1/index.json').read_bytes())
        cls.packages={p:owner.cache_tool.read_cached(cls.runtime/'stage2_export_cache'/index['packages'][p]['file'])
                      for p in cls.audit['original_epoch_blueprints']}
        cls.inputs=[(cls.audit['original_epoch_blueprints'][p],document)
                    for p,document in cls.packages.items()
                    if any(n['class'].endswith('.K2Node_Timeline')
                           for g in cls.audit['original_epoch_blueprints'][p]['authored_graphs']
                           for n in g['nodes'])]
        cls.packet=owner.source_owner_semantic_packet(cls.audit,cls.packages,
            cls.runtime/'stage2_ue_source'/owner.COMMIT)

    def test_all_caller_nodes_and_eight_boundaries_have_source_rules(self):
        self.assertEqual(self.packet['gaps'],[])
        self.assertEqual(len(self.packet['programs']),17)
        ops=[o for p in self.packet['programs'].values() for o in p['operations']]
        self.assertEqual(len(ops),197)
        self.assertTrue(all(o.get('source_rule') for o in ops))
        self.assertEqual(len(self.packet['boundaries']['helper_calls']),1)
        self.assertEqual(len(self.packet['boundaries']['spawns']),7)
        self.assertEqual(self.packet['proof_credit'],0)
        self.assertEqual(self.packet['execution'],'NOT_TESTED')

    def test_helper_guid_and_missing_exposed_input_are_not_silent(self):
        programs=copy.deepcopy(self.packet['programs'])
        caller=next(o for p in programs.values() for o in p['operations'] if 'blueprint_call' in o)
        caller['blueprint_call']['guid']='0'*32
        result=owner.source_owner_callee_bindings(programs,self.packages)
        self.assertIn('OWNER_HELPER_GRAPH_GUID_CHANGED',[r['reason'] for r in result['gaps']])
        programs=copy.deepcopy(self.packet['programs'])
        spawn=next(o for p in programs.values() for o in p['operations']
                   if 'spawned_package' in o and 'Projectiles' in o['spawned_package'])
        spawn['pins']=[p for p in spawn['pins'] if p['name']!='Projectile']
        result=owner.source_owner_callee_bindings(programs,self.packages)
        self.assertIn('OWNER_EXPOSED_SPAWN_INPUT_MISSING',[r['reason'] for r in result['gaps']])

    def test_unknown_native_member_not_reinterpreted_as_known_node_class(self):
        package_name=next(p for p,program in self.packet['programs'].items()
                          if any(o.get('native_operation')=='Delay' for o in program['operations']))
        doc=copy.deepcopy(self.packages[package_name])
        original=self.audit['original_epoch_blueprints'][package_name]
        node=next(n for g in original['authored_graphs'] for n in g['nodes']
                  if 'MemberName="Delay"' in str(n['properties'].get('FunctionReference')))
        obj=next(o for o in doc['objects'] if o['path']==node['path'])
        ref=next(p for p in obj['properties'] if p['name']=='FunctionReference')
        ref['value_ue_text']=ref['value_ue_text'].replace('MemberName="Delay"','MemberName="UnsupportedDelay"')
        topology=owner.original_blueprint_topology(doc)
        result=owner.source_owner_operation_inventory(topology,doc)
        self.assertIn('OWNER_FUNCTION_REFERENCE_UNASSESSED',[r['reason'] for r in result['gaps']])
        with self.assertRaisesRegex(ValueError,'ORIGINAL_TOPOLOGY_CHANGED'):
            owner.source_owner_operation_inventory(original,doc)

    def test_curve_key_end_is_not_timeline_finished(self):
        from ue_stage2_curve_contract import rich_curve_reference
        timelines=[t for p in self.packet['programs'].values() for t in p['timelines']]
        self.assertEqual(len(timelines),6)
        slash=next(t for t in timelines if 'BP_BarBar_Skill_SlashCrack.' in t['node'])
        curve=slash['tracks'][0]['curve_source_rule']
        self.assertEqual(curve['keys'],[dict(time=0.,value=1.,mode='Linear'),dict(time=.3,value=0.,mode='Linear')])
        self.assertEqual(float(slash['template_properties']['TimelineLength']['value_ue_text']),1.)
        self.assertEqual(rich_curve_reference(curve['keys'],.5,pre=curve['pre'],post=curve['post'],nearly_zero_tolerance=1e-8),0.)
        result=owner.timeline_step_reference(.2,1.,.3,1.,False,True)
        self.assertTrue(result['playing'])
        self.assertNotIn('FINISHED',result['callbacks'])
        track=copy.deepcopy(slash['tracks'][0])
        track['curve_properties']['FloatCurve']['value_ue_text']=track['curve_properties']['FloatCurve']['value_ue_text'].replace('Value=1.000000','InterpMode=RCIM_Cubic,Value=1.000000')
        with self.assertRaisesRegex(ValueError,'NONLINEAR_CURVE_RULE_REQUIRED'):
            owner.source_linear_timeline_curve(track)

    @unittest.skipUnless(os.getenv('SOLUM_STAGE2_LEDGER'),'source snapshot required')
    def test_publication_joins_twelve_authored_owners_preserves_other_proofs(self):
        data=json.loads(Path(os.environ['SOLUM_STAGE2_LEDGER']).read_bytes())
        # Reconstruct only the private publication baseline; the live ledger
        # now contains these accepted rules and publishers correctly skip them.
        for row in data['stage2_active_dependency_worklist']['items'].values():
            if row['kind'] != 'SYSTEM_OWNER_ACTIVATION':
                continue
            proof = row['control']['version_proofs'].get(owner.VERSION, {})
            if proof.get('writer') in ('ue_stage2_bound_blueprint_activation_v1',
                                       'ue_stage2_dynamic_asset_source_activation_v1',
                                       'ue_stage2_standalone_conditional_source_activation_v1'):
                proof['ue_rule'] = 'UNASSESSED'
        before={k:copy.deepcopy(v['control']['version_proofs'])
                for k,v in data['stage2_active_dependency_worklist']['items'].items()}
        result=owner.publish_bound_blueprint_activation(data,self.audit,self.packet,
            self.runtime/'stage2_ue_source'/owner.COMMIT)
        self.assertEqual(len(result['published']),12)
        self.assertEqual(len(result['deferred']),2)
        ultimate='SYSTEM_OWNER_ACTIVATION::/Game/Barbar/Particles/Ultimate_ChainShield/PS_BarBar_Ultimate_Chain_Shield.PS_BarBar_Ultimate_Chain_Shield'
        self.assertIn(ultimate,result['published'])
        for k,v in before.items():
            if k not in result['published']:
                self.assertEqual(v,data['stage2_active_dependency_worklist']['items'][k]['control']['version_proofs'])
        malformed=copy.deepcopy(self.packet)
        malformed['gaps']=[dict(reason='TEST_UNKNOWN_NATIVE_CALL')]
        with self.assertRaisesRegex(ValueError,'SOURCE_PACKET_INCOMPLETE'):
            owner.publish_bound_blueprint_activation(data,self.audit,malformed,
                self.runtime/'stage2_ue_source'/owner.COMMIT)

    def test_source_document_changes_outside_the_graph_are_not_accepted(self):
        packages=dict(self.packages)
        key=next(iter(packages));packages[key]=copy.deepcopy(packages[key])
        bp=next(o for o in packages[key]['objects'] if o['class']=='/Script/Engine.Blueprint')
        next(p for p in bp['properties'] if p['name']=='ParentClass')['value_ue_text']='UnknownParent'
        with self.assertRaisesRegex(ValueError,'SOURCE_DOCUMENT_CHANGED'):
            owner.source_owner_semantic_packet(self.audit,packages,self.runtime/'stage2_ue_source'/owner.COMMIT)

    def test_wrong_template_track_or_missing_curve_rejected(self):
        topology,document=self.inputs[0]
        t=copy.deepcopy(topology)
        node=next(n for g in t['authored_graphs'] for n in g['nodes'] if n['class'].endswith('.K2Node_Timeline'))
        node['properties']['TimelineName']['value_ue_text']='OtherTimeline'
        with self.assertRaisesRegex(ValueError,'TEMPLATE_BINDING_AMBIGUOUS'):owner.source_timeline_program(t,document)
        t=copy.deepcopy(topology)
        node=next(n for g in t['authored_graphs'] for n in g['nodes'] if n['class'].endswith('.K2Node_Timeline'))
        next(p for p in node['pins'] if p['name']=='NewTrack_0')['name']='OtherTrack'
        with self.assertRaisesRegex(ValueError,'TRACK_OUTPUT_UNBOUND'):owner.source_timeline_program(t,document)
        d=copy.deepcopy(document)
        d['objects']=[o for o in d['objects'] if o['class']!='/Script/Engine.CurveFloat']
        with self.assertRaisesRegex(ValueError,'CURVE_MISSING'):owner.source_timeline_program(topology,d)

    def test_terminal_update_precedes_finished_and_equality_does_not_finish(self):
        r=owner.timeline_step_reference(0.,.8,.8,1.,False,True)
        self.assertTrue(r['playing'])
        self.assertEqual(r['callbacks'],['TRACK_VALUES_AND_PROPERTY_WRITES','UPDATE'])
        r=owner.timeline_step_reference(.8,.8,.1,1.,False,True)
        self.assertEqual(r['position'],.8)
        self.assertFalse(r['playing'])
        self.assertEqual(r['callbacks'],['TRACK_VALUES_AND_PROPERTY_WRITES','UPDATE','FINISHED'])
        r=owner.timeline_step_reference(0.,.8,0.,1.,True,True)
        self.assertTrue(r['playing'])
        r=owner.timeline_step_reference(0.,.8,.1,1.,True,True)
        self.assertFalse(r['playing'])
        r=owner.timeline_step_reference(.4,.8,100.,1.,False,False)
        self.assertEqual(r,dict(position=.4,playing=False,callbacks=[]))


def original_fixture():
    def prop(name, value):
        return dict(name=name, type="fixture", owner_type="fixture", value_ue_text=value)
    def ref(path, kind):
        return "/Script/" + kind + "'\"" + path + "\"'"
    _, old = fixture()
    node = old['objects'][0]
    node['path'] = 'BP:EventGraph.Entry'
    node['properties'] = []
    graph = dict(path='BP:EventGraph', **{'class': '/Script/Engine.EdGraph'},
                 properties=[prop('Nodes', '(' + ref(node['path'], 'Entry') + ')')])
    blueprint = dict(path='BP', **{'class': '/Script/Engine.Blueprint'}, properties=[
        prop('UbergraphPages', '(' + ref(graph['path'], 'Engine.EdGraph') + ')')])
    generated = dict(path='BP:ExecuteUbergraph', **{'class': '/Script/Engine.EdGraph'}, properties=[])
    return dict(package='BP', objects=[blueprint, graph, node, generated])


def scs_fixture():
    package = original_fixture()
    def prop(name, value):
        return dict(name=name, type='fixture', owner_type='fixture', value_ue_text=value)
    def obj(path, kind, values):
        return dict(path=path, **{'class': '/Script/Engine.' + kind},
                    properties=[prop(k, v) for k, v in values.items()])
    package['objects'][0]['properties'].extend([
        prop('ParentClass', "/Script/CoreUObject.Class'/Script/Engine.Actor'"),
        prop('SimpleConstructionScript', "/Script/Engine.SimpleConstructionScript'BP_C:SCS'")])
    package['objects'].extend([
        obj('BP_C:SCS', 'SimpleConstructionScript', dict(
            RootNodes="(/Script/Engine.SCS_Node'BP_C:Root')",
            AllNodes="(/Script/Engine.SCS_Node'BP_C:Root',/Script/Engine.SCS_Node'BP_C:Child')")),
        obj('BP_C:Root', 'SCS_Node', dict(ComponentTemplate="/Script/Engine.SceneComponent'BP_C:RootTemplate'",
            InternalVariableName='root', ChildNodes="(/Script/Engine.SCS_Node'BP_C:Child')")),
        obj('BP_C:Child', 'SCS_Node', dict(ComponentTemplate="/Script/Engine.SceneComponent'BP_C:ChildTemplate'",
            InternalVariableName='child', ChildNodes='')),
        obj('BP_C:RootTemplate', 'SceneComponent', dict(RelativeLocation='(X=0,Y=0,Z=0)')),
        obj('BP_C:ChildTemplate', 'SceneComponent', dict(RelativeLocation='(X=0,Y=0,Z=400)'))])
    return package


class OwnerActivationContractTests(unittest.TestCase):
    def test_reachability_has_no_invented_entry_for_arbitrary_node(self):
        topology=owner.original_blueprint_topology(original_fixture())
        result=owner.source_owner_reachable_requirements(topology)
        self.assertEqual(result['roots'],[])
        self.assertEqual(result['control_nodes'],[])
        self.assertEqual(len(result['authored_only_nodes']),1)
        self.assertEqual(result['proof_credit'],0)

    def test_reachability_original_entry_is_conditional_not_execution(self):
        package=original_fixture()
        package['objects'][2]['class']='/Script/BlueprintGraph.K2Node_FunctionEntry'
        result=owner.source_owner_reachable_requirements(owner.original_blueprint_topology(package))
        self.assertEqual(result['control_nodes'],['BP:EventGraph.Entry'])
        self.assertEqual(result['data_closure_nodes'],result['control_nodes'])
        self.assertEqual(result['conditional_edges'],[])
        self.assertEqual(result['authored_only_nodes'],[])
        self.assertEqual(result['proof_credit'],0)

    def test_reachability_rejects_mixed_epoch(self):
        topology=owner.original_blueprint_topology(original_fixture())
        topology['source_epoch']='SUPPLEMENT'
        with self.assertRaisesRegex(ValueError,'SOURCE_EPOCH_OR_GAPS'):
            owner.source_owner_reachable_requirements(topology)

    def test_reachability_disconnected_disabled_entry_no_work(self):
        package=original_fixture()
        package['objects'][2]['class']='/Script/BlueprintGraph.K2Node_FunctionEntry'
        package['objects'][2]['properties']=[dict(name='EnabledState',type='enum',owner_type='node',value_ue_text='Disabled')]
        result=owner.source_owner_reachable_requirements(owner.original_blueprint_topology(package))
        self.assertEqual(result['control_nodes'],[])
        self.assertEqual(result['disconnected_disabled_nodes'],['BP:EventGraph.Entry'])

    def test_timeline_bindings_require_actual_curve_object_not_only_reference(self):
        def prop(name, value):
            return dict(name=name, type='fixture', owner_type='fixture', value_ue_text=value)
        curve = dict(path='BP:Curve', **{'class': '/Script/Engine.CurveFloat'},
                     properties=[prop('FloatCurve', '(Keys=((Value=1),(Time=0.8)))')])
        template = dict(path='BP:Timeline', **{'class': '/Script/Engine.TimelineTemplate'},
            properties=[prop('FloatTracks', "((CurveFloat=/Script/Engine.CurveFloat'BP:Curve'))")])
        doc = dict(package='BP', objects=[template, curve])
        result = owner.source_timeline_bindings(doc)
        self.assertEqual(result[0]['tracks'][0]['curve'], 'BP:Curve')
        self.assertEqual(result[0]['tracks'][0]['curve_properties']['FloatCurve']['value_ue_text'],
                         '(Keys=((Value=1),(Time=0.8)))')
        doc['objects'].pop()
        with self.assertRaisesRegex(ValueError, 'OWNER_TIMELINE_CURVE_MISSING'):
            owner.source_timeline_bindings(doc)

    def test_execution_compiler_rules_reject_wrong_engine_identity(self):
        with self.assertRaisesRegex(ValueError, 'OWNER_EXECUTION_COMPILER_VERSION_CHANGED'):
            owner.verified_execution_compiler_rules(Path('/tmp/not-the-source-commit'))

    def test_context_binding_compiler_precedence_and_static_guard(self):
        options=dict(linked=False, default_object=None, default_to_self=False,
                     world_context=True, static_graph=False, implements_get_world=True,
                     self_compatible=True, callable_without_world_context=False)
        self.assertEqual(owner.source_call_context_binding(**options), 'CURRENT_SELF')
        for changes, expected in [
            ({'linked':True}, 'LINKED_INPUT'),
            ({'default_object':'Asset'}, 'EXPLICIT_DEFAULT_OBJECT'),
            ({'static_graph':True}, 'COMPILE_ERROR_REQUIRED_CONTEXT_UNBOUND'),
            ({'implements_get_world':False}, 'COMPILE_ERROR_REQUIRED_CONTEXT_UNBOUND'),
            ({'static_graph':True,'callable_without_world_context':True}, 'ORDINARY_UNBOUND_LITERAL'),
            ({'self_compatible':False}, 'ORDINARY_UNBOUND_LITERAL'),
            ({'static_graph':True,'default_to_self':True}, 'CURRENT_SELF'),
            ({'static_graph':True,'auto_world_context':True,'auto_connection_succeeded':True}, 'STATIC_ENTRY_AUTO_WORLD_CONTEXT'),
            ({'static_graph':True,'auto_world_context':True,'auto_connection_succeeded':True,'default_object':'SavedObject'}, 'STATIC_ENTRY_AUTO_WORLD_CONTEXT'),
            ({'static_graph':True,'auto_world_context':True,'auto_connection_succeeded':True,'entry_count':2}, 'COMPILE_ERROR_REQUIRED_CONTEXT_UNBOUND'),
            ({'static_graph':True,'auto_world_context':True,'auto_connection_succeeded':False}, 'COMPILE_ERROR_REQUIRED_CONTEXT_UNBOUND'),
        ]:
            with self.subTest(changes=changes):
                self.assertEqual(owner.source_call_context_binding(**(options|changes)), expected)

    def test_owner_side_effect_rules_require_pinned_native_source(self):
        root = Path('/root/.local/state/solum-codex/644af050bc09e8fe/stage2_ue_source')/owner.COMMIT
        if not root.exists():
            self.skipTest('pinned source cache unavailable')
        rules = owner.verified_owner_side_effect_rules(root)
        self.assertEqual(rules['proof_credit'], 0)
        self.assertIn('not equality', rules['rules']['timeline'])
        self.assertIn('does not use that scale', rules['rules']['decal_fade'])
        self.assertIn('must precede FinishSpawning', rules['rules']['deferred_spawn'])
        self.assertIn('NEW MID, not reuse', rules['rules']['material_instance'])
        self.assertIn('no invented clamp', rules['rules']['scalar_parameter'])

    def test_execution_compiler_rules_reject_changed_source_before_claiming_rules(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / owner.COMMIT
            first = next(iter(owner.COMPILER_SOURCES))
            file = root / first
            file.parent.mkdir(parents=True)
            file.write_bytes(b'not the pinned compiler')
            with self.assertRaisesRegex(ValueError, 'OWNER_EXECUTION_COMPILER_SOURCE_CHANGED'):
                owner.verified_execution_compiler_rules(root)

    def test_execution_bindings_preserve_saved_sequence_order_not_pin_names(self):
        def pin(name, identity, links=()):
            return dict(name=name, identity=identity, direction='OUTPUT',
                        type={'PinCategory': {'value_ue_text': 'exec'}},
                        linked_owner_pin_guids=list(links))
        graph = dict(package='BP', source_epoch='ORIGINAL_EXPORT_ONLY', gaps=[],
                     authored_graphs=[dict(nodes=[dict(path='BP:Sequence',
                         **{'class': '/Script/BlueprintGraph.K2Node_ExecutionSequence'},
                         properties={}, pins=[pin('then_2', 'P2', ['B']), pin('then_0', 'P0', ['A'])])])],
                     edges=[dict(producer='P0', consumer='A', category='exec'),
                            dict(producer='P2', consumer='B', category='exec')])
        result = owner.source_execution_bindings(graph)
        self.assertEqual([p['name'] for p in result['nodes'][0]['exec_outputs']], ['then_2', 'then_0'])
        self.assertEqual(result['nodes'][0]['exec_outputs'][0]['consumers'], ['B'])
        self.assertEqual(result['proof_credit'], 0)

    def test_execution_bindings_reject_edges_disagreeing_with_original_pins(self):
        row = dict(package='BP', source_epoch='ORIGINAL_EXPORT_ONLY', gaps=[],
                   authored_graphs=[dict(nodes=[dict(path='BP:N', **{'class': 'Node'}, properties={},
                     pins=[dict(name='then', identity='P', direction='OUTPUT',
                       type={'PinCategory': {'value_ue_text': 'exec'}}, linked_owner_pin_guids=['A'])])])],
                   edges=[dict(producer='P', consumer='B', category='exec')])
        with self.assertRaisesRegex(ValueError, 'OWNER_EXECUTION_EDGE_CHANGED'):
            owner.source_execution_bindings(row)

    def test_component_contract_rejects_template_not_in_source_hierarchy(self):
        self.assertTrue(hasattr(owner, 'component_source_binding'), 'source component binding not implemented')
        hierarchy = owner.source_scs_hierarchy(scs_fixture())
        component = dict(path='BP_C:ChildTemplate', typed_properties=hierarchy['nodes'][1]['template_properties'])
        self.assertEqual(owner.component_source_binding(component, hierarchy)['parent_node'], 'BP_C:Root')
        with self.assertRaisesRegex(ValueError, 'COMPONENT_TEMPLATE_NOT_IN_SCS'):
            owner.component_source_binding(dict(component, path='BP_C:Absent'), hierarchy)

    def test_component_contract_rejects_stale_typed_properties(self):
        self.assertTrue(hasattr(owner, 'component_source_binding'), 'source component binding not implemented')
        hierarchy = owner.source_scs_hierarchy(scs_fixture())
        component = dict(path='BP_C:ChildTemplate', typed_properties={})
        with self.assertRaisesRegex(ValueError, 'COMPONENT_TYPED_TEMPLATE_CHANGED'):
            owner.component_source_binding(component, hierarchy)

    def test_typed_join_preserves_condition_and_type(self):
        supplement, package = fixture()
        rows = owner.blueprint_topology(supplement, package)
        self.assertEqual(rows[0]["inventory_state"], "CONDITIONAL_NOT_COMPILED_ACTIVE_PROOF")
        self.assertEqual(rows[0]["pins"][0]["type"]["PinCategory"]["value_ue_text"], "exec")

    def test_missing_node_rejected(self):
        supplement, package = fixture()
        package["objects"] = []
        with self.assertRaisesRegex(ValueError, "NODE_JOIN_CHANGED"):
            owner.blueprint_topology(supplement, package)

    def test_wrong_default_rejected(self):
        supplement, package = fixture()
        package["objects"][0]["pins"][0]["default_value"] = "wrong"
        with self.assertRaisesRegex(ValueError, "PIN_JOIN_CHANGED"):
            owner.blueprint_topology(supplement, package)

    def test_missing_generated_pin_remains_unassessed(self):
        supplement, package = fixture()
        package["objects"][0]["pins"] = []
        pin = owner.blueprint_topology(supplement, package)[0]["pins"][0]
        self.assertEqual(pin["type"], {})
        self.assertEqual(pin["typed_join"], "UNASSESSED_GENERATED_PIN_NOT_PRESENT_IN_ORIGINAL_EXPORT")

    def test_dangling_source_rejected(self):
        supplement, package = fixture()
        supplement["nodes"][0]["pins"][0]["linked_owner_pin_guids"] = ["outside:pin"]
        package["objects"][0]["pins"][0]["linked_owner_pin_guids"] = ["outside:pin"]
        with self.assertRaisesRegex(ValueError, "DANGLING_LINK"):
            owner.blueprint_topology(supplement, package)

    def test_duplicate_pin_rejected(self):
        supplement, package = fixture()
        supplement["nodes"][0]["pins"].append(copy.deepcopy(supplement["nodes"][0]["pins"][0]))
        with self.assertRaisesRegex(ValueError, "DUPLICATE_PIN"):
            owner.blueprint_topology(supplement, package)

    def test_duplicate_property_rejected(self):
        obj = {"properties": [dict(name="x", type="float", owner_type="Owner", value_ue_text="1")]}
        obj["properties"] *= 2
        with self.assertRaisesRegex(ValueError, "DUPLICATE_TYPED_PROPERTY"):
            owner.typed_properties(obj)

    def test_source_commit_boundary_rejected(self):
        with self.assertRaisesRegex(ValueError, "SOURCE_COMMIT_CHANGED"):
            owner.verify_source(Path("UE50"))

    def test_original_epoch_separates_generated_graph(self):
        result = owner.original_blueprint_topology(original_fixture())
        self.assertEqual(result['typed_pin_count'], 1)
        self.assertEqual(result['generated_or_undeclared_graphs'], ['BP:ExecuteUbergraph'])
        self.assertEqual(result['source_epoch'], 'ORIGINAL_EXPORT_ONLY')
        self.assertEqual(result['proof_credit'], 0)
        self.assertEqual(result['execution'], 'NOT_TESTED')

    def test_original_missing_declared_graph_rejected(self):
        package = original_fixture()
        del package['objects'][1]
        with self.assertRaisesRegex(ValueError, 'DECLARED_GRAPH_MISSING'):
            owner.original_blueprint_topology(package)

    def test_original_missing_type_rejected(self):
        package = original_fixture()
        package['objects'][2]['pins'][0]['type']['properties'] = []
        with self.assertRaisesRegex(ValueError, 'PIN_TYPE_MISSING'):
            owner.original_blueprint_topology(package)

    def test_original_generated_target_not_cross_joined(self):
        package = original_fixture()
        package['objects'][2]['pins'][0]['linked_owner_pin_guids'] = ['BP:ExecuteUbergraph.Entry:P']
        with self.assertRaisesRegex(ValueError, 'LINK_OUTSIDE_DECLARED_GRAPHS'):
            owner.original_blueprint_topology(package)

    def test_original_duplicate_object_rejected(self):
        package = original_fixture()
        package['objects'].append(copy.deepcopy(package['objects'][2]))
        with self.assertRaisesRegex(ValueError, 'DUPLICATE_OBJECT'):
            owner.original_blueprint_topology(package)

    def test_original_missing_node_is_explicit_gap(self):
        package = original_fixture()
        del package['objects'][2]
        result = owner.original_blueprint_topology(package)
        self.assertEqual(result['gaps'][0]['reason'], 'DECLARED_NODE_NOT_EXPORTED')
        self.assertEqual(result['proof_credit'], 0)

    def test_original_reciprocal_edge_required(self):
        package = original_fixture()
        first = package['objects'][2]
        second = copy.deepcopy(first)
        second['path'] = 'BP:EventGraph.Target'
        second['pins'][0]['direction'] = 'INPUT'
        first['pins'][0]['linked_owner_pin_guids'] = [second['path'] + ':P']
        package['objects'][1]['properties'][0]['value_ue_text'] = (
            "(/Script/Entry'\"BP:EventGraph.Entry\"',/Script/Entry'\"BP:EventGraph.Target\"')")
        package['objects'].append(second)
        with self.assertRaisesRegex(ValueError, 'NONRECIPROCAL'):
            owner.original_blueprint_topology(package)
        second['pins'][0]['linked_owner_pin_guids'] = [first['path'] + ':P']
        self.assertEqual(len(owner.original_blueprint_topology(package)['edges']), 1)

    def test_scs_preserves_relative_child_and_source_order(self):
        result = owner.source_scs_hierarchy(scs_fixture())
        self.assertEqual([n['variable'] for n in result['nodes']], ['root', 'child'])
        self.assertEqual(result['nodes'][1]['parent_node'], 'BP_C:Root')
        self.assertEqual(result['nodes'][1]['template_properties']['RelativeLocation']['value_ue_text'], '(X=0,Y=0,Z=400)')
        self.assertEqual(result['proof_credit'], 0)
        self.assertIn('NOT_WORLD_INSTANCE', result['state'])

    def test_scs_cycle_rejected(self):
        package = scs_fixture()
        package['objects'][6]['properties'][-1]['value_ue_text'] = "(/Script/Engine.SCS_Node'BP_C:Root')"
        with self.assertRaisesRegex(ValueError, 'SCS_CYCLE'):
            owner.source_scs_hierarchy(package)

    def test_scs_missing_template_rejected(self):
        package = scs_fixture()
        del package['objects'][-1]
        with self.assertRaisesRegex(ValueError, 'SCS_TEMPLATE_MISSING'):
            owner.source_scs_hierarchy(package)

    def test_scs_missing_all_nodes_entry_rejected(self):
        package = scs_fixture()
        package['objects'][4]['properties'][1]['value_ue_text'] = "(/Script/Engine.SCS_Node'BP_C:Root')"
        with self.assertRaisesRegex(ValueError, 'ALL_NODES_CLOSURE_CHANGED'):
            owner.source_scs_hierarchy(package)

    def test_scs_multiple_parent_rejected(self):
        package = scs_fixture()
        package['objects'][4]['properties'][0]['value_ue_text'] = "(/Script/Engine.SCS_Node'BP_C:Root',/Script/Engine.SCS_Node'BP_C:Child')"
        with self.assertRaisesRegex(ValueError, 'MULTIPLE_PARENTS'):
            owner.source_scs_hierarchy(package)


@unittest.skipUnless(os.getenv('SOLUM_STAGE2_LEDGER'),'saved source ledger required')
class InertBlueprintActivationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.state=Path('/root/.local/state/solum-codex/644af050bc09e8fe')
        cls.data=json.loads(Path(os.environ['SOLUM_STAGE2_LEDGER']).read_bytes())
        cls.audit=json.loads((cls.state/'stage2_owner_activation_completion_audit.json').read_bytes())
        cls.packet=json.loads((cls.state/'stage2_original_execution_bindings.json').read_bytes())
        cls.root=cls.state/'stage2_ue_source'/owner.COMMIT
    def test_only_inert_blueprint_owners_change(self):
        d=copy.deepcopy(self.data)
        keys=owner.publish_inert_blueprint_activation(d,self.audit,self.packet,self.root)
        self.assertEqual(len(keys),3)
        self.assertFalse(any('Ultimate' in k for k in keys))
        for key,row in self.data['stage2_active_dependency_worklist']['items'].items():
            for version,proof in row['control']['version_proofs'].items():
                if key not in keys or version!=owner.VERSION:self.assertEqual(proof,d['stage2_active_dependency_worklist']['items'][key]['control']['version_proofs'][version])
    def test_original_packet_cannot_be_replaced_with_invented_inert_graph(self):
        p=copy.deepcopy(self.packet);p['owners'][1]['nodes']=[]
        with self.assertRaisesRegex(ValueError,'EXECUTION_PACKET_CHANGED'):
            owner.publish_inert_blueprint_activation(copy.deepcopy(self.data),self.audit,p,self.root)


@unittest.skipUnless(os.getenv('SOLUM_STAGE2_LEDGER'),'saved source ledger required')
class TimedDestroyOwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.state=Path('/root/.local/state/solum-codex/644af050bc09e8fe')
        cls.audit=json.loads((cls.state/'stage2_owner_activation_completion_audit.json').read_bytes())
        cls.routes={c['package']:c['source_file'] for c in cls.audit['components']}
    def saved(self,package):
        topology=self.audit['original_epoch_blueprints'][package]
        if package in self.routes:
            filename=self.routes[package]
        else:
            # A dependency-only Blueprint is routed through the existing index,
            # never through a guessed MD5 path or generated pin supplement.
            index=json.loads(Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/editor_native_export_v1/run_repair_v1/index.json').read_bytes())
            filename=index['packages'][package]['file']
        return topology,owner.cache_tool.read_cached(self.state/'stage2_export_cache'/filename)
    def test_saved_buff_has_exact_five_second_latent_owner_delay(self):
        t,p=self.saved('/Game/Barbar/Blueprints/BP_BarBar_Skill_Buff')
        r=owner.source_timed_destroy_owner(t,p)
        self.assertEqual(r['duration'],dict(mode='SOURCE_DEFAULT_SECONDS',value=5.0))
        self.assertEqual(r['execution'],'NOT_TESTED')
    def test_extra_action_is_not_erased(self):
        t,p=self.saved('/Game/Barbar/Blueprints/BP_BarBar_Skill_Ultimate')
        with self.assertRaisesRegex(ValueError,'TIMELINE_NOT_SUPPORTED'):
            owner.source_timed_destroy_owner(t,p)
    def test_saved_radial_blur_reads_current_lifetime_not_pin_default(self):
        t,p=self.saved('/Game/Barbar/Blueprints/CameraEffects/BP_RadialBlur')
        r=owner.source_timed_destroy_owner(t,p)
        self.assertEqual(r['duration']['mode'],'CURRENT_ACTOR_MEMBER')
        self.assertIn('MemberName="Lifetime"',r['duration']['variable_reference']['value_ue_text'])
        self.assertEqual(r['duration']['unused_pin_default'],'0.2')
    def test_same_named_destroy_on_other_target_rejected(self):
        t,p=self.saved('/Game/Barbar/Blueprints/BP_BarBar_Skill_Buff')
        t=copy.deepcopy(t)
        target=next(n for g in t['authored_graphs'] for n in g['nodes'] if n['class'].endswith('.K2Node_Self'))
        target['class']='/Script/BlueprintGraph.K2Node_VariableGet'
        with self.assertRaisesRegex(ValueError,'SELF_TARGET_REQUIRED'):
            owner.source_timed_destroy_owner(t,p)
    def test_publication_changes_only_certified_timed_owner(self):
        data=json.loads(Path(os.environ['SOLUM_STAGE2_LEDGER']).read_bytes())
        buff='SYSTEM_OWNER_ACTIVATION::/Game/Barbar/Particles/Buff/PS_BarBar_Buff.PS_BarBar_Buff'
        # Exercise publication even after this source rule is accepted live.
        # Only this private test copy is changed, never the canonical ledger.
        data['stage2_active_dependency_worklist']['items'][buff]['control']['version_proofs'][owner.VERSION]['ue_rule']='UNASSESSED'
        ultimate='SYSTEM_OWNER_ACTIVATION::/Game/Barbar/Particles/Ultimate_ChainShield/PS_BarBar_Ultimate_Chain_Shield.PS_BarBar_Ultimate_Chain_Shield'
        data['stage2_active_dependency_worklist']['items'][ultimate]['control']['version_proofs'][owner.VERSION]['ue_rule']='UNASSESSED'
        changed=copy.deepcopy(data)
        result=owner.publish_timed_destroy_blueprint_activation(changed,self.audit,
            self.state/'stage2_export_cache',self.state/'stage2_ue_source'/owner.COMMIT)
        self.assertEqual(len(result['published']),1)
        self.assertIn('/Buff/PS_BarBar_Buff.',result['published'][0])
        self.assertTrue(result['unsupported'])
        for key,row in data['stage2_active_dependency_worklist']['items'].items():
            for version,proof in row['control']['version_proofs'].items():
                if key not in result['published'] or version!=owner.VERSION:
                    self.assertEqual(proof,changed['stage2_active_dependency_worklist']['items'][key]['control']['version_proofs'][version])

class DynamicAssetCallerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.state = Path('/root/.local/state/solum-codex/644af050bc09e8fe')
        cls.path = Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/three_pack_source_behavior_requirements.json')
        if not cls.path.exists():
            raise unittest.SkipTest('saved source ledger required')
        cls.data = json.loads(cls.path.read_bytes())
        cls.packet = cls.data['stage2_warrior_owner_semantic_program_v1']
        cls.audit = json.loads((cls.state/'stage2_owner_activation_completion_audit.json').read_bytes())
        cls.root = cls.state/'stage2_ue_source'/owner.COMMIT

    def test_source_override_is_not_the_component_default_or_unowned_asset(self):
        rows = owner.dynamic_asset_caller_bindings(self.packet)
        slash = [r for r in rows if '/PS_Projectile_Slash.' in r['effect']]
        self.assertEqual(len(slash), 1)
        self.assertIn(':EventGraph.', slash[0]['set_asset'])
        self.assertIn('ExposeOnSpawn', slash[0]['assignment']['declaration']['MetaDataArray'])
        self.assertFalse(any('RockSmash_Small' in r['effect'] for r in rows))

    def test_missing_asset_producer_rejected(self):
        packet = copy.deepcopy(self.packet)
        program = packet['programs']['/Game/Barbar/Blueprints/Projectiles/BP_BarBar_Projectile']
        op = next(o for o in program['operations'] if o.get('native_operation') == 'SetAsset')
        next(p for p in op['pins'] if p['name']=='InAsset')['linked_owner_pin_guids'] = ['missing:guid']
        with self.assertRaisesRegex(ValueError, 'PRODUCER_MISSING'):
            owner.dynamic_asset_caller_bindings(packet)

    def test_wrong_exposed_member_guid_does_not_authorize_override(self):
        packet = copy.deepcopy(self.packet)
        for spawn in packet['boundaries']['spawns']:
            for assignment in spawn['exposed_assignments']:
                if '/PS_Projectile_Slash.' in assignment['pin']['default_object_path']:
                    assignment['declaration']['VarGuid'] = 'WRONG'
        self.assertFalse(any('/PS_Projectile_Slash.' in r['effect']
                             for r in owner.dynamic_asset_caller_bindings(packet)))

    def test_publish_only_joined_effect_and_reject_mutated_packet(self):
        data = copy.deepcopy(self.data)
        key = 'SYSTEM_OWNER_ACTIVATION::/Game/Barbar/Particles/Projectiles/PS_Projectile_Slash.PS_Projectile_Slash'
        data['stage2_active_dependency_worklist']['items'][key]['control']['version_proofs'][owner.VERSION]['ue_rule'] = 'UNASSESSED'
        before = copy.deepcopy(data)
        self.assertEqual(owner.publish_dynamic_asset_activation(data, self.audit, self.packet, self.root), [key])
        for k, row in before['stage2_active_dependency_worklist']['items'].items():
            if k != key:
                self.assertEqual(row['control'], data['stage2_active_dependency_worklist']['items'][k]['control'])
        packet = copy.deepcopy(self.packet)
        packet['boundaries']['spawns'].pop()
        with self.assertRaisesRegex(ValueError, 'SOURCE_PACKET_CHANGED'):
            owner.publish_dynamic_asset_activation(copy.deepcopy(self.data), self.audit, packet, self.root)


class StandaloneBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.state = Path('/root/.local/state/solum-codex/644af050bc09e8fe')
        path = Path(os.getenv('SOLUM_STAGE2_LEDGER', '/storage/emulated/0/Download/SOLUM_VFX_DONORS/translated/three_pack_source_behavior_requirements.json'))
        if not path.exists():
            raise unittest.SkipTest('saved source ledger required')
        cls.data = json.loads(path.read_bytes())
        cls.packet = cls.data['stage2_warrior_owner_semantic_program_v1']
        cls.audit = json.loads((cls.state/'stage2_owner_activation_completion_audit.json').read_bytes())
        cls.root = cls.state/'stage2_ue_source'/owner.COMMIT
        cls.boundary = owner.standalone_source_activation_boundary(cls.data, cls.audit, cls.packet, cls.root)

    def test_unowned_asset_has_required_caller_not_fabricated_actor(self):
        self.assertEqual(len(self.boundary['boundaries']), 1)
        row = self.boundary['boundaries'][0]
        self.assertIn('RockSmash_Small.', row['effect'])
        self.assertFalse(row['observed_spawn'])
        self.assertEqual(row['owner_kind'], 'EXTERNAL_CALLER_BOUNDARY')
        self.assertIn('mandatory', owner.standalone_source_activation_boundary.__doc__)
        for field in ('WorldContextObject', 'Location', 'Rotation', 'Scale', 'AutoActivate', 'PoolingMethod', 'PreCullCheck'):
            self.assertIn(field, row['mandatory_frame'])
        self.assertEqual(self.boundary['execution'], 'NOT_TESTED')
        self.assertEqual(self.boundary['visual'], 'NOT_TESTED')

    def test_actual_native_factory_order_and_guards(self):
        body = (self.root/owner.STANDALONE_LIBRARY[0]).read_text()
        call = body[body.index('UNiagaraComponent* UNiagaraFunctionLibrary::SpawnSystemAtLocationWithParams'):]
        call = call[:call.index('UNiagaraComponent* UNiagaraFunctionLibrary::SpawnSystemAttached')]
        steps = ['Cast<UNiagaraSystem>', 'GetWorldFromContextObject', 'if (SpawnParams.bPreCullCheck)',
                 'if (!bShouldCull)', 'PSC = CreateNiagaraSystem', 'PSC->RegisterComponentWithWorld',
                 'PSC->SetAbsolute(true, true, true)', 'PSC->SetWorldLocationAndRotation',
                 'PSC->SetRelativeScale3D', 'if (SpawnParams.bAutoActivate)', 'PSC->Activate(true)']
        indices = [call.index(step) for step in steps]
        self.assertEqual(indices, sorted(indices))
        self.assertIn('ShouldForceAutoPooling', self.boundary['api_rules']['allocation'])
        self.assertIn('Invalid/unavailable ports block', self.boundary['api_rules']['current_ports'])

    def test_wrong_source_version_rejected(self):
        data = copy.deepcopy(self.data)
        data['stage2_native_source_batch']['ue_commit'] = '0'*40
        with self.assertRaisesRegex(ValueError, 'SOURCE_VERSION_CHANGED'):
            owner.standalone_source_activation_boundary(data, self.audit, self.packet, self.root)

    def test_changed_caller_program_rejected(self):
        packet = copy.deepcopy(self.packet)
        packet['boundaries']['spawns'].pop()
        with self.assertRaisesRegex(ValueError, 'CALLER_PACKET_CHANGED'):
            owner.standalone_source_activation_boundary(self.data, self.audit, packet, self.root)

    def test_boundary_mutation_rejected_before_publication(self):
        boundary = copy.deepcopy(self.boundary)
        boundary['boundaries'][0]['observed_spawn'] = True
        with self.assertRaisesRegex(ValueError, 'SOURCE_BOUNDARY_CHANGED'):
            owner.publish_standalone_activation_boundary(copy.deepcopy(self.data), self.audit, self.packet, self.root, boundary)

    def test_publication_only_changes_missing_source_rule_not_other_versions(self):
        data = copy.deepcopy(self.data)
        expected_key = 'SYSTEM_OWNER_ACTIVATION::'+self.boundary['boundaries'][0]['effect']
        # A rerun against the accepted live ledger must still exercise the
        # missing-rule path, without mutating that ledger or any other version.
        data['stage2_active_dependency_worklist']['items'][expected_key]['control']['version_proofs'][owner.VERSION]['ue_rule'] = 'UNASSESSED'
        keys = owner.publish_standalone_activation_boundary(data, self.audit, self.packet, self.root, self.boundary)
        self.assertEqual(keys, [expected_key])
        for key, row in self.data['stage2_active_dependency_worklist']['items'].items():
            for version, proof in row['control']['version_proofs'].items():
                if key not in keys or version != owner.VERSION:
                    self.assertEqual(proof, data['stage2_active_dependency_worklist']['items'][key]['control']['version_proofs'][version])
        rule = data['stage2_active_dependency_worklist']['items'][keys[0]]['control']['version_proofs'][owner.VERSION]['rule']
        self.assertIn('NOT_OBSERVED', rule['proof_scope'])


if __name__ == "__main__":
    unittest.main()
