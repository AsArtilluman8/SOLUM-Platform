import copy
import unittest

from ueassettool.curve_lut import compile_curve_lut
from ueassettool.errors import UEAssetError


def fixture(mode=0):
    return {"schema": "ueassettool.curve-contract/v1", "status": "VERIFIED", "channels": [
        {"index": 0, "name": "value", "status": "VERIFIED", "key_count": 2, "keys": [
            {"time": t, "value": t, "arrive_tangent": 0, "leave_tangent": 0,
             "interp_mode": {"value": mode}, "tangent_weight_mode": {"value": 0}}
            for t in (0, 1)]}]}


class CurveLutTests(unittest.TestCase):
    def test_ue51_half_open_grid_and_empty_alpha_override(self):
        f = fixture()
        base = f["channels"][0]
        f["channels"] = [dict(copy.deepcopy(base), index=i, name=name)
                         for i, name in enumerate("rgba")]
        f["channels"][3].update(keys=[], key_count=0, default_value=0)
        f["source"] = {"engine": "5.1.1-test"}
        f["asset"] = {"class": "CurveLinearColor"}
        result = compile_curve_lut(f, samples=4, sampling="ue51_atlas")
        self.assertEqual(result["values"], [[0, 0, 0, 1], [.25, .25, .25, 1],
                                           [.5, .5, .5, 1], [.75, .75, .75, 1]])
        self.assertFalse(result["runtime_bound"])
        f["source"]["engine"] = "5.7.0"
        with self.assertRaisesRegex(UEAssetError, "REQUIRES_VERSIONED"):
            compile_curve_lut(f, sampling="ue51_atlas")

    def test_linear_deterministic_and_not_runtime_claim(self):
        a = compile_curve_lut(fixture(), samples=5)
        self.assertEqual(a, compile_curve_lut(fixture(), samples=5))
        self.assertEqual(a["values"], [[0], [.25], [.5], [.75], [1]])
        self.assertFalse(a["runtime_bound"])

    def test_constant_boundary(self):
        self.assertEqual(compile_curve_lut(fixture(1), samples=3)["values"], [[0], [0], [1]])

    def test_unweighted_cubic(self):
        self.assertEqual(compile_curve_lut(fixture(2), samples=5)["values"][1], [.15625])

    def test_unknowns_fail_closed(self):
        for field, value in (("tangent_weight_mode", {"value": 3}),
                             ("interp_mode", {"value": 3}), ("value", float("nan")), ("time", 1)):
            f = fixture()
            f["channels"][0]["keys"][0][field] = value
            with self.assertRaises(UEAssetError):
                compile_curve_lut(f)

    def test_explicit_empty_default(self):
        f = fixture()
        f["channels"][0].update(keys=[], key_count=0)
        with self.assertRaises(UEAssetError):
            compile_curve_lut(f)
        a = compile_curve_lut(f, samples=2, empty_default=1)
        self.assertEqual(a["values"], [[1], [1]])
        self.assertTrue(a["assumptions"])

    def test_extrapolation_requires_explicit_policy(self):
        with self.assertRaises(UEAssetError):
            compile_curve_lut(fixture(), start=-1)
        a = compile_curve_lut(fixture(), samples=3, start=-1, clamp_endpoints=True)
        self.assertEqual(a["values"], [[0], [0], [1]])

    def test_bounded_and_input_unchanged(self):
        f = fixture()
        saved = copy.deepcopy(f)
        compile_curve_lut(f)
        self.assertEqual(f, saved)
        for count in (0, 1, 4097, True):
            with self.assertRaises(UEAssetError):
                compile_curve_lut(f, samples=count)


if __name__ == "__main__":
    unittest.main()
