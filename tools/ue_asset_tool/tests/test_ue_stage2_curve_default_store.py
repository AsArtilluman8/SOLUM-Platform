import copy
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import ue_stage2_curve_default_store as subject


class CurveDefaultStoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        keys=("SOLUM_STAGE2_LEDGER","SOLUM_STAGE2_UE_SOURCE","SOLUM_STAGE2_DI_ARCHIVE","SOLUM_STAGE2_COMPILED_ARCHIVE")
        if not all(os.environ.get(k) for k in keys):raise unittest.SkipTest("Pinned inputs required")
        ledger,root,di,compiled=(Path(os.environ[k]) for k in keys)
        cls.data=json.loads(ledger.read_bytes());cls.defaults=subject.load_di_rows(cls.data,di)
        cls.programs=subject.load_programs(cls.data,compiled)
        cls.report=subject.build(cls.data,root,cls.defaults,cls.programs)

    def small(self):
        row=self.report["records"][0]
        effect=next(e for e in self.data["effects"] if e["asset_path"]==row["effect"])
        program=next(p for p in self.data["stage2_compiled_domain_inventory"]["per_effect"][row["effect"]]["program_bindings"] if p["script"]==row["script"])
        raw=copy.deepcopy(self.programs[(row["effect"],row["script"])])
        observed=copy.deepcopy(next(s for s in self.defaults[row["effect"]]["stages"] if s["script"]+"@"+s["version"]==row["script"]))
        return effect,raw,observed,program,row["index"]

    def test_default_receiver_counts_and_limits(self):
        self.assertEqual(self.report["count"],999)
        self.assertEqual(self.report["retained_vm_calls"],575)
        self.assertEqual(sorted(self.report["counts"].values()),[53,136,810])
        ultimate=[r for r in self.report["records"] if "PS_BarBar_Ultimate_Chain_Shield." in r["effect"]]
        self.assertEqual(len(ultimate),102)
        self.assertEqual(sum(len(r["retained_vm_calls"]) for r in ultimate),37)
        self.assertIn("no subsequent overriding bind",self.report["scope"])
        self.assertTrue(any("not exact float bits" in s for s in self.report["limits"]))

    def test_wrong_positional_identity_or_type_rejected(self):
        for field,value,reason in (("name","UNKNOWN","POSITIONAL_OWNER"),("class","/Script/Niagara.Unknown","POSITIONAL_TYPE")):
            effect,raw,observed,program,index=self.small()
            observed["cached_default_data_interfaces"][index][field]=value
            with self.assertRaisesRegex(ValueError,reason):subject.join_program(effect,raw,observed,program)

    def test_user_pointer_and_registered_overrides_not_default(self):
        for field,value,reason in (("user_ptr_index",0,"USER_DATA_REQUIRED"),("registered_parameter_map_read","User.Curve","OVERRIDE_BRANCH")):
            effect,raw,observed,program,index=self.small()
            observed["cached_default_data_interfaces"][index][field]=value
            with self.assertRaisesRegex(ValueError,reason):subject.join_program(effect,raw,observed,program)

    def test_direct_curve_branch_not_silently_assumed_lut(self):
        effect,raw,observed,program,index=self.small()
        props=observed["cached_default_data_interfaces"][index]["properties"]["properties"]
        next(p for p in props if p["name"]=="bUseLUT")["value_ue_text"]="False"
        with self.assertRaisesRegex(ValueError,"LUT_BRANCH_NOT_EXPORTED"):
            subject.join_program(effect,raw,observed,program)

    def test_retained_signature_arity_cannot_change(self):
        effect,raw,observed,program,index=self.small()
        raw["vm_fields"]["CalledVMExternalFunctions"]=raw["vm_fields"]["CalledVMExternalFunctions"].replace("NumOutputs=1","NumOutputs=9")
        with self.assertRaisesRegex(ValueError,"SIGNATURE_CHANGED"):
            subject.join_program(effect,raw,observed,program)

    def test_compiled_call_inventory_cannot_be_stale(self):
        effect,raw,observed,program,index=self.small()
        program=copy.deepcopy(program)
        program["external_calls"]=[]
        with self.assertRaisesRegex(ValueError,"CALL_INVENTORY_CHANGED"):
            subject.join_program(effect,raw,observed,program)

    def test_balanced_array_quotes_and_corruption(self):
        self.assertEqual(subject.array_entries('((Name="A,B"),(Name="C"))'),['(Name="A,B")','(Name="C")'])
        for value in ('((Name="unclosed))','((A=1),((B=2))'):
            with self.assertRaises(ValueError):subject.array_entries(value)


if __name__=="__main__":unittest.main()
