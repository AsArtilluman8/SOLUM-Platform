"""Exact saved graph/source and negative tests; no runtime or visual verdict."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_shape_box_completion_contract as subject


class FormulaTests(unittest.TestCase):
    def test_inline_nine_outputs_non_cube_and_negative_dimensions_not_clamped(self):
        self.assertEqual(subject.slab_reference((10, 20, 30), 2, 1),
                         ((200, 260, 416), ((0, 0, 28), (0, 18, 2), (8, 2, 2)),
                          ((10, 20, 2), (10, 2, 26), (2, 16, 26))))
        areas, _, dimensions = subject.slab_reference((10, 20, 30), 20, 0)
        self.assertEqual(areas, (200, -100, 200))
        self.assertEqual(dimensions[2], (20, -20, -10))

    def test_region_exact_thresholds_are_strict_and_endpoint_zero_weights_retained(self):
        self.assertEqual([subject.region_reference((200, 260, 416), value)
                          for value in (0, 199.9, 200, 459.9, 460, 876)], [0, 0, 1, 1, 2, 2])
        self.assertEqual(subject.region_reference((0, 0, 0), 0), 2)
        self.assertEqual(subject.region_reference((200, -100, 200), 200), 2)

    def test_surface_all_six_faces_normal_tangent_and_midpoint_order(self):
        size = (10, 20, 30)
        axes = (2, 1, 0)
        for region, draw in enumerate((100, 300, 600)):
            axis = axes[region]
            for side in (0, 1):
                result = subject.box_reference(size, (.5, .5, .5), True, thickness=2,
                                               rounded_side=side, slab_draw=(.5, .5, .5), area_draw=draw)
                normal = tuple((1 if side else -1) if i == axis else 0 for i in range(3))
                self.assertEqual(result[1], normal)
                tangent = subject.cross(normal, (0, 1, 0) if region == 0 else (0, 0, 1))
                self.assertEqual(result[2], tangent)
                moved = subject.box_reference(size, (1, -2, .25), True, thickness=2,
                                              rounded_side=side, slab_draw=(.5, .5, .5), area_draw=draw)
                self.assertEqual(moved[1:], result[1:])
                self.assertEqual(moved[0], tuple(result[0][i] + size[i]*(.5-(1, -2, .25)[i]) for i in range(3)))
        # Negative Z face has cross(-Z,+Y)=+X, not an inferred tangent orientation.
        self.assertEqual(subject.box_reference(size, (0, 0, 0), True, thickness=2,
                                               rounded_side=0, slab_draw=(.5, .5, .5), area_draw=100)[2], (1, 0, 0))

    def test_volume_signed_magnitude_ties_and_source_zero_tangent_not_repaired(self):
        args = ((10, 10, 10), (.5, .5, .5), False)
        self.assertEqual(subject.box_reference(*args, volume_draw=(9, 6, 5)), ((4, 1, 0), (.8, 0, 0), (0, 0, .8)))
        normal = subject.box_reference(*args, volume_draw=(9, 9, 5))[1]
        self.assertEqual(normal, (.8, .8, 0))
        self.assertEqual(subject.box_reference(*args, volume_draw=(5, 9, 5))[2], (0, 0, 0))
        self.assertEqual(subject.box_reference(*args, volume_draw=(5, 5, 10))[2], (0, 0, 0))
        self.assertEqual(subject.box_reference(*args, volume_draw=(5, 5, 5))[1:], ((0, 0, 0), (0, 0, 0)))

    def test_static_selector_and_sample_inputs_are_not_invented(self):
        for value in (None, 0, 1, "true"):
            with self.assertRaisesRegex(ValueError, "SURFACE_BINDING_REQUIRED"):
                subject.box_reference((1, 1, 1), (0, 0, 0), value)
        with self.assertRaisesRegex(ValueError, "SURFACE_SAMPLE_BINDING_REQUIRED"):
            subject.box_reference((1, 1, 1), (0, 0, 0), True)
        with self.assertRaisesRegex(ValueError, "VOLUME_SAMPLE_BINDING_REQUIRED"):
            subject.box_reference((1, 1, 1), (0, 0, 0), False)

    def test_position_all18_space_cases_scale_pair_translation_and_w1_no_divide(self):
        full = (((2, 0, 0, 100), (0, 3, 0, 200), (0, 0, 4, 300), (10, 20, 30, 9)),
                ((5, 0, 0, 100), (0, 6, 0, 200), (0, 0, 7, 300), (-10, -20, -30, 9)))
        no_scale = (((1, 0, 0, 100), (0, 1, 0, 200), (0, 0, 1, 300), (10, 20, 30, 9)),
                    ((1, 0, 0, 100), (0, 1, 0, 200), (0, 0, 1, 300), (-10, -20, -30, 9)))
        for local in (False, True):
            for src in ("Simulation", "World", "Local"):
                for dst in ("Simulation", "World", "Local"):
                    effective = lambda s: ("Local" if local else "World") if s == "Simulation" else s
                    bypass = effective(src) == effective(dst)
                    forward = effective(src) == "Local" and effective(dst) == "World"
                    for apply in (False, True):
                        want = (1, 2, 3) if bypass else ((12, 26, 42) if forward and apply else
                                                       ((11, 22, 33) if forward else ((-5, -8, -9) if apply else (-9, -18, -27))))
                        self.assertEqual(subject.position_reference((1, 2, 3), src, dst, local, apply, full, no_scale), want)
        for local, apply in ((None, False), (False, None), (1, False), (False, 0)):
            with self.assertRaisesRegex(ValueError, "BOOLEAN_BINDING_REQUIRED"):
                subject.position_reference((1, 2, 3), "World", "Local", local, apply, full, no_scale)


ENV = ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE", "SOLUM_STAGE2_UE_SOURCE")


@unittest.skipUnless(all(os.environ.get(name) for name in ENV), "pinned inputs not selected")
class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = Path(os.environ[ENV[0]])
        raw = cls.path.read_bytes()
        cls.disk_sha = hashlib.sha256(raw).hexdigest()
        cls.data = json.loads(raw)
        cls.source = Path(os.environ[ENV[2]])
        cls.graphs = subject.shared.load_graphs(cls.data, Path(os.environ[ENV[1]]), subject.SPECS)
        cls.shape_graph = subject.shared.load_graphs(cls.data, Path(os.environ[ENV[1]]), {subject.SHAPE: subject.SHAPE_SPEC})[subject.SHAPE]
        items = cls.data["stage2_active_dependency_worklist"]["items"]
        cls.parent_before = copy.deepcopy(items[subject.SHAPE]['control']['version_proofs'][subject.VERSION])
        cls.candidates = (subject.INLINE, subject.BOX, subject.POSITION)
        cls.old_versions = {key: copy.deepcopy(value["control"]["version_proofs"].get("5.0.0-19505902 ++UE5+Release-5.0"))
                            for key, value in items.items()}
        cls.unrelated_sha = cls.unrelated(items)
        cls.before = cls.data["stage2_status_ready_v1"]["proven_effect_links"]
        cls.expected_delta = sum(not subject.version_rule_proven(items[key]["control"]["version_proofs"][subject.VERSION])
                                 and items[key]["control"]["inventory_by_effect"][effect] in ("SELECTED", "CONDITIONAL")
                                 for key in cls.candidates for effect in items[key]["effect_refs"] if "/Game/Barbar/" in effect)
        cls.proof = subject.build_proof(cls.data, cls.graphs, cls.source)

    @classmethod
    def unrelated(cls, items):
        return hashlib.sha256(json.dumps({key: value["control"]["version_proofs"] for key, value in items.items()
                                         if key not in cls.candidates}, sort_keys=True).encode()).hexdigest()

    def clone_item(self, key):
        data = dict(self.data)
        data["stage2_active_dependency_worklist"] = dict(self.data["stage2_active_dependency_worklist"])
        items = dict(self.data["stage2_active_dependency_worklist"]["items"])
        items[key] = copy.deepcopy(items[key])
        data["stage2_active_dependency_worklist"]["items"] = items
        return data

    def change_pin(self, key, node, name, field, value):
        graph = copy.deepcopy(self.graphs[key])
        next(pin for pin in graph["nodes"][node]["pins"] if pin["name"] == name)[field] = value
        return graph

    def test_positive_dry_candidates_only_all_old_versions_unrelated_and_disk_unchanged(self):
        items = self.proof["stage2_active_dependency_worklist"]["items"]
        for key in self.candidates:
            self.assertTrue(subject.version_rule_proven(items[key]["control"]["version_proofs"][subject.VERSION]))
        self.assertEqual({key: value["control"]["version_proofs"].get("5.0.0-19505902 ++UE5+Release-5.0")
                          for key, value in items.items()}, self.old_versions)
        self.assertEqual(self.unrelated(items), self.unrelated_sha)
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).hexdigest(), self.disk_sha)
        self.assertEqual(self.proof["stage2_status_ready_v1"]["proven_effect_links"]-self.before, self.expected_delta)
        rules = {key: items[key]["control"]["version_proofs"][subject.VERSION]["rule"] for key in self.candidates}
        self.assertIn("signedmagnitude", rules[subject.BOX]["ordering"])
        self.assertIn("mayzero", rules[subject.BOX]["units"])
        self.assertIn("w1 INCLUDINGtranslation", rules[subject.POSITION]["units"])
        self.assertEqual(rules[subject.POSITION]["pin_map_sha256"], subject.PIN_MAP_SHA)
        self.assertEqual(set(rules[subject.BOX]["child_static_propagation"]), {"28", "29", "30"})

    def test_exact_box_slab_selection_strict_ties_pivot_and_outputs_fail_closed(self):
        changes = ((4, "A", "linked_pin_keys", ["28:7"]),
                   (5, "B", "linked_pin_keys", ["13:1"]),
                   (6, "B", "default_value", "1"),
                   (8, "Pos if True", "linked_pin_keys", ["3:9"]),
                   (21, "A", "linked_pin_keys", ["8:5"]),
                   (26, "Point if true", "linked_pin_keys", ["29:7"]),
                   (39, "B", "default_value", "1.000000"),
                   (66, "B", "linked_pin_keys", ["65:0"]),
                   (0, "Normal", "linked_pin_keys", ["45:5"]))
        for node, name, field, value in changes:
            with self.subTest(node=node, name=name), self.assertRaisesRegex(ValueError, "SEMANTICS_CHANGED"):
                subject.verify_graph(subject.BOX, self.change_pin(subject.BOX, node, name, field, value))

    def test_exact_generic_rng_specialization_and_static_propagation_fail_closed(self):
        for node, name, field, value in ((28, "Range Max", "default_value", "1.000000,1.000000,1.000000"),
                                       (29, "Seed", "linked_pin_keys", []),
                                       (30, "Float Max", "linked_pin_keys", [])):
            with self.subTest(node=node), self.assertRaisesRegex(ValueError, "SEMANTICS_CHANGED"):
                subject.verify_graph(subject.BOX, self.change_pin(subject.BOX, node, name, field, value))
        for node in (28, 29, 30):
            graph = copy.deepcopy(self.graphs[subject.BOX])
            props = graph["nodes"][node]["native_properties"]["properties"]
            next(row for row in props if row["name"] == "PropagatedStaticSwitchParameters")["value_ue_text"] = ""
            with self.assertRaisesRegex(ValueError, "SEMANTICS_CHANGED"):
                subject.verify_graph(subject.BOX, graph)

    def test_exact_volume_magnitude_tangent_threshold_and_cross_orientation_fail_closed(self):
        for node, name, field, value in ((48, "B", "default_value", "0.00001"),
                                       (49, "B", "default_value", "1"),
                                       (57, "B", "default_value", "1.000000"),
                                       (59, "Vector3f if True", "default_value", "0.000,0.000,1.000000"),
                                       (52, "A", "linked_pin_keys", ["59:3"]),
                                       (45, "Normal if false", "linked_pin_keys", ["34:7"])):
            with self.subTest(node=node, name=name), self.assertRaisesRegex(ValueError, "SEMANTICS_CHANGED"):
                subject.verify_graph(subject.BOX, self.change_pin(subject.BOX, node, name, field, value))

    def test_inline_code_include_signature_and_conversion_mapping_fail_closed(self):
        for node, prop in ((3, "CustomHlsl"), (3, "AbsoluteIncludeFilePaths"), (3, "VirtualIncludeFilePaths"),
                           (3, "Signature"), (20, "Connections")):
            graph = copy.deepcopy(self.graphs[subject.BOX])
            row = next(row for row in graph["nodes"][node]["native_properties"]["properties"] if row["name"] == prop)
            row["value_ue_text"] += " changed"
            with self.subTest(prop=prop), self.assertRaisesRegex(ValueError, "SEMANTICS_CHANGED"):
                subject.verify_graph(subject.BOX, graph)
        data = self.clone_item(subject.INLINE)
        data["stage2_active_dependency_worklist"]["items"][subject.INLINE]["code_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "INLINE_BODY_OR_INCLUDES_CHANGED"):
            subject.build_proof(data, self.graphs, self.source)

    def test_position_full_noscale_bypass_direction_and_w1_operator_fail_closed(self):
        for node, name, value in ((5, "LocalToWorldTransform", ["10:6"]),
                                  (5, "bLocalSpace", []), (6, "Vector if True", ["7:2"]),
                                  (7, "M", ["10:5"]), (10, "Matrix if False", ["8:1"])):
            with self.subTest(node=node, name=name), self.assertRaisesRegex(ValueError, "SEMANTICS_CHANGED"):
                subject.verify_graph(subject.POSITION, self.change_pin(subject.POSITION, node, name, "linked_pin_keys", value))
        graph = copy.deepcopy(self.graphs[subject.POSITION])
        row = next(row for row in graph["nodes"][7]["native_properties"]["properties"] if row["name"] == "OpName")
        row["value_ue_text"] = "Matrix::TransformVector"
        with self.assertRaisesRegex(ValueError, "SEMANTICS_CHANGED"):
            subject.verify_graph(subject.POSITION, graph)

    def test_position_actual_persistent_defaults_not_adjacent_none_pin_guess(self):
        defaults, sha = subject.shared.parameter_map_defaults(self.data, self.graphs[subject.POSITION], (8,))
        self.assertEqual(sha, subject.PIN_MAP_SHA)
        self.assertEqual(defaults["Emitter.LocalSpace"], ("false", []))
        self.assertTrue(all(value == ("", []) for name, value in defaults.items() if name != "Emitter.LocalSpace"))
        with mock.patch.object(subject.shared, "parameter_map_defaults", return_value=({**defaults, "Emitter.LocalSpace": ("true", [])}, sha)):
            with self.assertRaisesRegex(ValueError, "POSITION_MAP_DEFAULTS_CHANGED"):
                subject.position_contract(self.data, self.graphs[subject.POSITION])

    def test_each_required_child_version_missing_and_extra_edge_reject_before_publication(self):
        for owner, children in subject.CHILDREN.items():
            for child in children:
                if child == subject.INLINE:
                    continue
                data = self.clone_item(child)
                data["stage2_active_dependency_worklist"]["items"][child]["control"]["version_proofs"][subject.VERSION]["ue_rule"] = "UNASSESSED"
                with self.subTest(child=child), self.assertRaisesRegex(ValueError, "CHILD_NOT_PROVEN"):
                    subject.build_proof(data, self.graphs, self.source)
            data = self.clone_item(owner)
            data["stage2_active_dependency_worklist"]["items"][owner]["control"]["outgoing_graph_edges"].append("unexpected")
            with self.assertRaisesRegex(ValueError, "DEPENDENCY_CHANGED"):
                subject.build_proof(data, self.graphs, self.source)

    def test_source_commit_graph_version_and_real_source_hash_reject(self):
        data = dict(self.data)
        data["stage2_native_source_batch"] = {**data["stage2_native_source_batch"], "ue_commit": "wrong"}
        with self.assertRaisesRegex(ValueError, "SOURCE_IDENTITY_CHANGED"):
            subject.build_proof(data, self.graphs, self.source)
        for key in subject.SPECS:
            for field, value in (("requested_version", "0"*32), ("resolved_version", "0"*32), ("engine_version", "5.0.0")):
                graph = dict(self.graphs[key], **{field: value})
                with self.subTest(key=key, field=field), self.assertRaisesRegex(ValueError, "VERSION_CHANGED"):
                    subject.verify_graph(key, graph)
        actual_sha = subject.shared.sha_file
        selected = self.source / subject.shared.SOURCE["NiagaraEditorCommon.cpp"][0]
        with mock.patch.object(subject.shared, "sha_file", side_effect=lambda path: "wrong" if path == selected else actual_sha(path)):
            with self.assertRaisesRegex(ValueError, "SOURCE_CHANGED:NiagaraEditorCommon"):
                subject.verify_source(self.source)

    def test_shape_parent_all_switch_candidates_remain_unassessed_even_all_children_proven(self):
        audit = subject.shape_audit(self.proof, self.shape_graph)
        self.assertEqual(audit["proof_credit"], 0)
        self.assertEqual(audit["state"], "UNASSESSED")
        self.assertTrue(all(child["proven"] for child in audit["children"]))
        self.assertGreater(len(audit["static_switches"]), 30)
        self.assertTrue(all(row["state"] == "UNASSESSED" for row in audit["static_switches"]))
        self.assertTrue(all(row["candidates"] for row in audit["static_switches"]))
        parent = self.proof["stage2_active_dependency_worklist"]["items"][subject.SHAPE]["control"]["version_proofs"][subject.VERSION]
        self.assertEqual(parent,self.parent_before)


@unittest.skipUnless(all(os.environ.get(name) for name in ENV),'pinned inputs not selected')
class ParentSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = Path(os.environ[ENV[0]])
        cls.original = cls.path.read_bytes()
        cls.data = json.loads(cls.original)
        cls.source = Path(os.environ[ENV[2]])
        cls.graph = subject.shared.load_graphs(cls.data,Path(os.environ[ENV[1]]),
            {subject.SHAPE:subject.SHAPE_SPEC})[subject.SHAPE]
        cls.packet = subject.shape_parent_source_program(cls.data,cls.graph,cls.source)

    def test_complete_parent_program_not_operator_inventory(self):
        p = self.packet
        self.assertEqual(len(p['program']),693)
        self.assertEqual(len(p['reads']),192)
        self.assertEqual(len(p['state_writes']),60)
        self.assertEqual(len(p['calls']),59)
        self.assertEqual(len(p['children']),20)
        self.assertEqual(p['gaps'],[])
        self.assertEqual(p['execution'],'NOT_TESTED')
        for row in p['program']:
            self.assertTrue(row['rule'])
            self.assertTrue(all(k in p['pin_definitions'] for k in row['inputs']+row['outputs']))
        self.assertLess(len(json.dumps(p)),3_000_000)

    def test_periodic_radian_matrix_and_state_semantics_not_flattened(self):
        ops = {r['operation']:r for r in self.packet['program'] if r['class_name']=='NiagaraNodeOp'}
        self.assertEqual(ops['Numeric::Sine']['hlsl'],['sin({0}*(TWO_PI/{1}))'])
        self.assertEqual(ops['Numeric::Sine(Radians)']['hlsl'],['sin({0})'])
        self.assertEqual(ops['Matrix::TransformPosition']['hlsl'],['mul(float4({1},1.0),{0}).xyz'])
        self.assertEqual(ops['Matrix::TransformVector']['hlsl'],['mul(float4({1},0.0),{0}).xyz'])
        names = {w['name'] for r in self.packet['state_writes'] for w in r['writes']}
        self.assertIn('StackContext.Position',names)
        self.assertTrue(any('ShapePosition' in n for n in names))
        selectors = [r for r in self.packet['program'] if r['class_name']=='NiagaraNodeStaticSwitch']
        self.assertTrue(any(r['descriptor'].get('SwitchConstant')=='"Script.Usage"' for r in selectors))

    def test_wrong_engine_or_child_rule_cannot_certify_parent(self):
        data = dict(self.data,stage2_native_source_batch=dict(self.data['stage2_native_source_batch'],ue_commit='5.0'))
        with self.assertRaisesRegex(ValueError,'ENGINE_SOURCE_VERSION_CHANGED'):
            subject.shape_parent_source_program(data,self.graph,self.source)
        data = dict(self.data)
        data['stage2_active_dependency_worklist'] = dict(self.data['stage2_active_dependency_worklist'])
        items = dict(data['stage2_active_dependency_worklist']['items'])
        child = next(iter(self.packet['children']))
        items[child] = copy.deepcopy(items[child])
        items[child]['control']['version_proofs'][subject.VERSION]['ue_rule']='UNASSESSED'
        data['stage2_active_dependency_worklist']['items'] = items
        with self.assertRaisesRegex(ValueError,'CHILD_SOURCE_UNPROVEN'):
            subject.shape_parent_source_program(data,self.graph,self.source)

    def test_persistent_default_association_cannot_be_replaced_by_pin_id(self):
        import ue_stage2_current_pin_map as mapping
        actual = mapping.load_graph_pin_map
        def missing(*args):
            ids = actual(*args)
            ids['2:2'] = 'WRONG_PERSISTENT_GUID'
            return ids
        with mock.patch.object(mapping,'load_graph_pin_map',side_effect=missing):
            with self.assertRaisesRegex(ValueError,'PERSISTENT_DEFAULT_MISSING'):
                subject.shape_parent_source_program(self.data,self.graph,self.source)

    def test_dependency_metadata_must_match_actual_call(self):
        graph = copy.deepcopy(self.graph)
        graph['function_dependencies'][0]['script_path']=subject.BOX.split('::',1)[1].split('@')[0]
        with self.assertRaisesRegex(ValueError,'CALL_DEPENDENCY_SOURCE_CHANGED'):
            subject.shape_parent_source_program(self.data,graph,self.source)

    def test_publication_changes_only_parent_current_version_and_refuses_changed_program(self):
        data = dict(self.data)
        data['stage2_active_dependency_worklist'] = dict(self.data['stage2_active_dependency_worklist'])
        items = dict(data['stage2_active_dependency_worklist']['items'])
        items[subject.SHAPE] = copy.deepcopy(items[subject.SHAPE])
        data['stage2_active_dependency_worklist']['items'] = items
        subject.publish_shape_parent_source(data,self.graph,self.source,self.packet)
        self.assertTrue(subject.version_rule_proven(items[subject.SHAPE]['control']['version_proofs'][subject.VERSION]))
        for key,row in self.data['stage2_active_dependency_worklist']['items'].items():
            if key!=subject.SHAPE:self.assertEqual(row['control'],items[key]['control'])
        old = '5.0.0-19505902 ++UE5+Release-5.0'
        self.assertEqual(self.data['stage2_active_dependency_worklist']['items'][subject.SHAPE]['control']['version_proofs'].get(old),items[subject.SHAPE]['control']['version_proofs'].get(old))
        bad = dict(self.packet, scheduling='Invented eager RNG draw order')
        with self.assertRaisesRegex(ValueError,'SOURCE_PROGRAM_CHANGED'):
            subject.publish_shape_parent_source(data,self.graph,self.source,bad)
        self.assertEqual(self.path.read_bytes(),self.original)


if __name__ == "__main__":
    unittest.main()
