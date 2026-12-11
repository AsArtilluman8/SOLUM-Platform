"""Source-bound curve graph tests and finite LUT numerical contract probes."""
import copy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_curve_contract as subject


class CurveNumericalTests(unittest.TestCase):
    def eval(self, keys, time, **kwargs):
        return subject.rich_curve_reference(keys,time,nearly_zero_tolerance=0.,**kwargs)

    def test_direct_defaults_single_key_and_secant_extrapolation(self):
        self.assertEqual(self.eval([],12),0.)
        self.assertEqual(self.eval([],12,default=7,incoming_default=9),7)
        self.assertEqual(self.eval([],12,incoming_default=9),9)
        keys=[{"time":0.,"value":1.,"leave":99.},{"time":2.,"value":5.,"arrive":99.}]
        self.assertEqual(self.eval(keys[:1],-100,pre="Linear"),1.)
        self.assertEqual(self.eval(keys,-1,pre="Linear"),-1.)
        self.assertEqual(self.eval(keys,3,post="Linear"),7.)
        self.assertEqual(self.eval(keys,3),5.)

    def test_direct_constant_cubic_and_duplicate_time_search(self):
        keys=[{"time":0.,"value":0.,"mode":"Cubic","leave":3.},
              {"time":1.,"value":1.,"arrive":0.}]
        self.assertEqual(self.eval(keys,.5),.875)
        keys[0]["mode"]="Constant"
        self.assertEqual(self.eval(keys,.5),0.)
        duplicate=[{"time":0.,"value":0.},{"time":1.,"value":10.},
                   {"time":1.,"value":20.},{"time":2.,"value":30.}]
        self.assertEqual(self.eval(duplicate,1.),20.)

    def test_direct_cycle_offset_oscillation_and_endpoint_correction(self):
        keys=[{"time":0.,"value":0.},{"time":2.,"value":10.}]
        self.assertEqual(self.eval(keys,3,post="Cycle"),5.)
        self.assertEqual(self.eval(keys,3,post="CycleWithOffset"),15.)
        self.assertEqual(self.eval(keys,-1,pre="CycleWithOffset"),-5.)
        self.assertEqual(self.eval(keys,2.5,post="Oscillate"),7.5)
        self.assertEqual(self.eval(keys,4,post="Cycle"),10.)
        self.assertEqual(self.eval(keys,-2,pre="Cycle"),0.)

    def test_cardano_branches_and_uninitialized_weighted_slot_not_fabricated(self):
        solve=lambda c: subject.cubic_reference(c,0.,1e-8)
        self.assertEqual(solve([0,0,0,1]),[0.])
        self.assertAlmostEqual(solve([-2,0,0,1])[0],2**(1/3))
        three=solve([0,-1,0,1])
        for value,expected in zip(sorted(three),[-1,0,1]):self.assertAlmostEqual(value,expected)
        self.assertEqual(subject.weighted_root_reference([1.5]),1.5)
        self.assertEqual(subject.weighted_root_reference([.2,.8,-1]),.8)
        self.assertEqual(subject.weighted_root_reference([-1,2,3]),0.)
        two=solve([2,-3,0,1])
        self.assertEqual(len(two),2)
        with self.assertRaisesRegex(ValueError,"UNINITIALIZED_RESULT_SLOT_UNKNOWN"):
            subject.weighted_root_reference(two)

    def test_direct_unknown_nonfinite_weighted_and_degenerate_cycle_rejected(self):
        keys=[{"time":0.,"value":0.,"mode":"Cubic","weight_mode":"Leave"},
              {"time":1.,"value":1.}]
        with self.assertRaisesRegex(ValueError,"WEIGHTED_REFERENCE_NOT_EXECUTED"):
            self.eval(keys,.5)
        for time in (float("inf"),float("nan")):
            with self.assertRaisesRegex(ValueError,"REFERENCE_INVALID"):self.eval(keys,time)
        with self.assertRaisesRegex(ValueError,"ZERO_DURATION_CYCLE_UNKNOWN"):
            self.eval([{"time":0.,"value":1.},{"time":0.,"value":2.}],1,post="Cycle")
        with self.assertRaisesRegex(ValueError,"REFERENCE_INVALID"):
            subject.rich_curve_reference([],0)

    def test_scalar_domain_endpoints_and_midpoints(self):
        for gpu in (False, True):
            for time, expected in ((1, 10), (2, 10), (3, 20), (4, 30), (6, 50), (7, 50)):
                self.assertEqual(subject.lut_reference([10, 30, 50], 1, 2, .25, 2, time, gpu),
                                 (expected,))

    def test_vector_stride_and_single_sample(self):
        for gpu in (False, True):
            self.assertEqual(subject.lut_reference([1, 10, 100, 3, 30, 300], 3, 2, .25, 1, 4, gpu),
                             (2, 20, 200))
            self.assertEqual(subject.lut_reference([7], 1, 2, .25, 0, -100, gpu), (7,))
            self.assertEqual(subject.lut_reference([7, 8, 9], 3, 2, .25, 0, 100, gpu), (7, 8, 9))

    def test_saved_inverse_controls_mapping(self):
        self.assertEqual(subject.lut_reference([0, 100], 1, 2, .5, 1, 3), (50,))

    def test_invalid_fixture_does_not_fabricate_a_sample(self):
        for values, n, time in (([], 0, 1), ([1], 1, 1), ([1], -1, 1),
                                ([1], .5, 1), ([float("nan")], 0, 1), ([1], 0, float("inf"))):
            with self.assertRaisesRegex(ValueError, "CURVE_REFERENCE_INVALID"):
                subject.lut_reference(values, 1, 0, 1, n, time)


ENV = ("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_EDITOR_ARCHIVE", "SOLUM_STAGE2_UE_SOURCE")
@unittest.skipUnless(all(os.environ.get(key) for key in ENV), "pinned source inputs not selected")
class CurveGraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(Path(os.environ[ENV[0]]).read_bytes())
        cls.graphs = subject.load_graphs(cls.data, Path(os.environ[ENV[1]]), subject.SPECS)
        cls.root = Path(os.environ[ENV[2]])

    def test_exact_sources_and_local_contract_keep_native_open(self):
        subject.verify_sources(self.root)
        subject.verify_direct_sources(self.root)
        result = subject.build(copy.deepcopy(self.data), self.graphs, self.root)
        for item in subject.SPECS:
            proof = result["stage2_active_dependency_worklist"]["items"][item]["control"][
                "version_proofs"][subject.VERSION]
            self.assertEqual(proof["ue_rule"], "PROVEN")
            self.assertIn("System→Engine.System.Age", proof["rule"]["branch"])
        self.assertEqual(result["stage2_status_ready_v1"]["proven_effect_links"],
                         self.data["stage2_status_ready_v1"]["proven_effect_links"])
        self.assertIn("DIRECT_EVAL", result["stage2_curve_sampling_contract"]["status"])
        packet=result["stage2_curve_sampling_contract"]
        self.assertIn("uninitialized",packet["direct_eval"]["two_root_unknown"])
        self.assertIn("WITH_EDITORONLY_DATA",packet["copy_binding_route"]["clone_branch"])
        self.assertIn("NOT an unconditional",packet["edge_cases"])

    def test_direct_source_hash_mutations_fail_closed(self):
        real=subject.sha_file
        for name in ("RichCurve.cpp","CurveEvaluation.cpp","RealCurve.cpp","ExecutionStore.cpp"):
            relative=subject.DIRECT[name][0]
            with mock.patch.object(subject,"sha_file",side_effect=lambda path: "0"*64 if str(path).endswith(relative) else real(path)):
                with self.assertRaisesRegex(ValueError,"DIRECT_SOURCE_HASH_CHANGED"):
                    subject.verify_direct_sources(self.root)

    def test_particle_clock_cannot_replace_system_clock(self):
        graph = copy.deepcopy(self.graphs[subject.FLOAT])
        next(p for p in graph["nodes"][6]["pins"] if p["name"] == "float if System")[
            "linked_pin_keys"] = ["8:1"]
        with self.assertRaisesRegex(ValueError, "PIN_CHANGED"):
            subject.verify_graph(self.data, subject.FLOAT, graph)

    def test_vector_signature_cannot_be_scalar(self):
        graph = copy.deepcopy(self.graphs[subject.VECTOR])
        prop = next(p for p in graph["nodes"][3]["native_properties"]["properties"]
                    if p["name"] == "Signature")
        prop["value_ue_text"] = prop["value_ue_text"].replace("SampleVectorCurve", "SampleCurve")
        with self.assertRaisesRegex(ValueError, "NATIVE_SIGNATURE_CHANGED"):
            subject.verify_graph(self.data, subject.VECTOR, graph)

    def test_scale_default_is_joined_by_persistent_guid(self):
        graph = copy.deepcopy(self.graphs[subject.FLOAT])
        graph["nodes"][2]["native_properties"]["properties"] = [
            dict(p, value_ue_text="()") if p["name"] == "PinOutputToPinDefaultPersistentId" else p
            for p in graph["nodes"][2]["native_properties"]["properties"]]
        with self.assertRaisesRegex(ValueError, "DEFAULT_ASSOCIATION_MISSING"):
            subject.verify_graph(self.data, subject.FLOAT, graph)


if __name__ == "__main__":
    unittest.main()
