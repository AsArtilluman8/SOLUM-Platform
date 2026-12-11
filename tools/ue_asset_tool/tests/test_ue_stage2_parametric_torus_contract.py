import copy
import json
import math
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_parametric_torus_contract as subject


class TorusEquationTests(unittest.TestCase):
    def test_torus_axes_and_source_cross_order(self):
        pos, tangent, bitangent, normal = subject.reference(subject.TORUS, 2., 5., 0., 0.)
        self.assertEqual(pos, (7., 0., 0.))
        self.assertEqual(tangent, (-0., 1., 0.))
        self.assertEqual(bitangent, (-0., -0., 1.))
        self.assertEqual(normal, (1., 0., 0.))

    def test_turns_not_radians(self):
        pos, *_ = subject.reference(subject.TORUS, 2., 5., .25, .25)
        for actual, expected in zip(pos, (0., 5., 2.)):
            self.assertAlmostEqual(actual, expected)

    def test_knot_windings_not_swapped(self):
        pos, tangent, bitangent, normal = subject.reference(subject.KNOT, 2., 5., 0., p=2, q=3)
        self.assertEqual(pos, (7., 0., 0.))
        self.assertAlmostEqual(tangent[1]/tangent[2], 21/4)
        self.assertEqual(normal, (1., 0., 0.))
        self.assertEqual(bitangent, subject.cross(normal, tangent))

    def test_knot_derivative_direction_and_literal_normal(self):
        t, epsilon = .083, 1e-7
        pos, tangent, bitangent, normal = subject.reference(subject.KNOT, 2., 5., t, p=2, q=3)
        following = subject.reference(subject.KNOT, 2., 5., t+epsilon, p=2, q=3)[0]
        derivative = subject.normalize(tuple(b-a for a, b in zip(pos, following)))
        for actual, expected in zip(tangent, derivative):
            self.assertAlmostEqual(actual, expected, places=5)
        self.assertAlmostEqual(sum(x*x for x in normal), 1.)
        self.assertEqual(bitangent, subject.cross(normal, tangent))
        # No invented Gram-Schmidt correction / normalized binormal.
        self.assertLess(sum(x*x for x in bitangent), .999)

    def test_invalid_host_fixture_does_not_invent_source_fallback(self):
        with self.assertRaisesRegex(ValueError, "DEGENERATE"):
            subject.reference(subject.KNOT, 0., 0., 0., p=0, q=0)
        for q in (1.5, True, 40000):
            with self.assertRaisesRegex(ValueError, "INTEGER_DOMAIN"):
                subject.reference(subject.KNOT, 1., 4., .1, p=2, q=q)
        with self.assertRaisesRegex(ValueError, "INPUT_UNSUPPORTED"):
            subject.reference(subject.TORUS, math.nan, 4., .1, .2)


ENV = ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE", "SOLUM_STAGE2_UE_SOURCE")


@unittest.skipUnless(all(os.getenv(name) for name in ENV), "exact saved inputs not selected")
class TorusSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(Path(os.environ[ENV[0]]).read_text())
        cls.root = Path(os.environ[ENV[2]])
        cls.graphs = subject.shared.load_graphs(cls.data, Path(os.environ[ENV[1]]), subject.SPECS)

    def test_exact_graph_source_and_inline_owners(self):
        subject.verify_source(self.root)
        for key, graph in self.graphs.items():
            self.assertEqual(subject.verify_graph(key, graph), subject.CODE_SHA[key])

    def test_only_exact_version_graph_and_inline_promoted(self):
        updated = subject.build(copy.deepcopy(self.data), self.graphs, self.root)
        for item in subject.SPECS:
            for owner in (item, subject.inline_item(item)):
                before = self.data["stage2_active_dependency_worklist"]["items"][owner]["control"]["version_proofs"]
                after = updated["stage2_active_dependency_worklist"]["items"][owner]["control"]["version_proofs"]
                self.assertEqual(after[subject.VERSION]["ue_rule"], "PROVEN")
                self.assertEqual(after[subject.VERSION]["check"], "SOURCE_CONTRACT_PASS")
                for version in before:
                    if version != subject.VERSION:
                        self.assertEqual(before[version], after[version])
        delta = updated['stage2_status_ready_v1']['proven_effect_links']-self.data['stage2_status_ready_v1']['proven_effect_links']
        owners = set(subject.SPECS) | {subject.inline_item(item) for item in subject.SPECS}
        expected = sum(len(row['effect_refs'])
                       for bundle in self.data['stage2_status_ready_v1']['batch_coverage_plan']['bundles']
                       for row in bundle['consumer_checklist']
                       if row['item_key'] in owners and row['source_version'] == subject.VERSION
                       and not row['local_rule_proven'])
        self.assertEqual(delta, expected)

    def test_changed_engine_and_script_version_rejected(self):
        for key in subject.SPECS:
            for field, replacement in (("engine_version", "5.0"), ("requested_version", "FF"), ("resolved_version", "FF")):
                graph = copy.deepcopy(self.graphs[key]); graph[field] = replacement
                with self.assertRaisesRegex(ValueError, "VERSION_CHANGED"):
                    subject.verify_graph(key, graph)

    def test_changed_inline_code_rejected(self):
        for key in subject.SPECS:
            graph = copy.deepcopy(self.graphs[key])
            node = next(n for n in graph["nodes"] if n["class"] == "NiagaraNodeCustomHlsl")
            entry = next(p for p in node["native_properties"]["properties"] if p["name"] == "CustomHlsl")
            entry["value_ue_text"] = entry["value_ue_text"].replace("cross(", "-cross(")
            with self.assertRaisesRegex(ValueError, "SEMANTICS_CHANGED"):
                subject.verify_graph(key, graph)

    def test_changed_output_swizzle_type_or_period_rejected(self):
        for key in subject.SPECS:
            for mode in ("edge", "type", "period"):
                graph = copy.deepcopy(self.graphs[key])
                if mode == "edge":
                    graph["nodes"][0]["pins"][0]["linked_pin_keys"] = graph["nodes"][0]["pins"][1]["linked_pin_keys"][:]
                elif mode == "type":
                    graph["nodes"][0]["pins"][0]["type"]["PinSubCategoryObject"] = "float"
                else:
                    node = next(n for n in graph["nodes"] if any(p["name"] == "Period" for p in n["pins"]))
                    next(p for p in node["pins"] if p["name"] == "Period")["default_value"] = "6.283185"
                with self.assertRaisesRegex(ValueError, "SEMANTICS_CHANGED"):
                    subject.verify_graph(key, graph)

    def test_changed_native_source_rejected(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(FileNotFoundError):
                subject.verify_source(Path(temp))
        with mock.patch.object(subject.shared, "sha_file", return_value="0"*64):
            with self.assertRaisesRegex(ValueError, "NATIVE_SOURCE_CHANGED"):
                subject.verify_source(self.root)

    def test_changed_dependency_owner_or_serialized_default_rejected(self):
        for key in subject.SPECS:
            graph = copy.deepcopy(self.graphs[key])
            graph["function_dependencies"][0]["selected_version"] = "FF"
            with self.assertRaisesRegex(ValueError, "DEPENDENCY_OWNER_CHANGED"):
                subject.verify_graph(key, graph)
            graph = copy.deepcopy(self.graphs[key])
            node = next(n for n in graph['nodes'] if n['class'] == 'NiagaraNodeInput')
            entry = next(p for p in node['native_properties']['properties'] if p['name'] == 'Input')
            entry['value_ue_text'] = entry['value_ue_text'].replace('VarData=(0,0,0,0)', 'VarData=(0,0,128,63)')
            with self.assertRaisesRegex(ValueError, "SEMANTICS_CHANGED"):
                subject.verify_graph(key, graph)

    def test_build_rejects_wrong_commit_or_graph_set_before_promotion(self):
        data = dict(self.data)
        data['stage2_native_source_batch'] = dict(data['stage2_native_source_batch'], ue_commit='wrong')
        with self.assertRaisesRegex(ValueError, "PINNED_COMMIT_CHANGED"):
            subject.build(data, self.graphs, self.root)
        with self.assertRaisesRegex(ValueError, "GRAPH_SET_CHANGED"):
            subject.build(self.data, {}, self.root)

    def test_build_rejects_unjoined_inline_owner_hash_or_graph(self):
        for mode in ('edge', 'code', 'graph'):
            data = dict(self.data)
            data['stage2_active_dependency_worklist'] = dict(data['stage2_active_dependency_worklist'])
            items = data['stage2_active_dependency_worklist']['items'] = dict(data['stage2_active_dependency_worklist']['items'])
            if mode == 'edge':
                items[subject.TORUS] = copy.deepcopy(items[subject.TORUS])
                items[subject.TORUS]['control']['outgoing_graph_edges'] = []
            else:
                key = subject.inline_item(subject.TORUS)
                items[key] = copy.deepcopy(items[key])
                items[key]['code_sha256' if mode == 'code' else 'source_graph_sha256'] = 'wrong'
            with self.assertRaisesRegex(ValueError, "DEPENDENCY_JOIN_CHANGED"):
                subject.build(data, self.graphs, self.root)


if __name__ == "__main__":
    unittest.main()
