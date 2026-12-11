"""Saved native resource-binding contracts; no source payload/RHI parity claims."""
import copy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import ue_stage2_mesh_resource_contract as subject


ENV=("SOLUM_STAGE2_LEDGER", "SOLUM_STAGE2_UE_SOURCE", "SOLUM_STAGE2_EDITOR_ARCHIVE")
@unittest.skipUnless(all(os.environ.get(x) for x in ENV), "saved inputs required")
class SavedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads(Path(os.environ["SOLUM_STAGE2_LEDGER"]).read_text())
        cls.cache=Path(os.environ["SOLUM_STAGE2_UE_SOURCE"])
        cls.native_cache=Path(cls.data["stage2_material_variant_acquisition"]["cache_manifest"]).parent
        archive=Path(os.environ["SOLUM_STAGE2_EDITOR_ARCHIVE"])
        cls.roots,cls.refs=subject.owner.load_raw_roots(cls.data,archive,archive.with_name("index.json"))
        cls.snapshots=subject.native_meshes(cls.data,cls.native_cache)

    def candidate(self):
        data=dict(self.data)
        worklist=dict(data["stage2_active_dependency_worklist"])
        worklist["items"]=dict(worklist["items"])
        for k,row in list(worklist["items"].items()):
            if row["kind"]=="RENDERER_RESOURCE":
                worklist["items"][k]=copy.deepcopy(row)
        data["stage2_active_dependency_worklist"]=worklist
        return data

    def test_selected29_native45_links81_and_boundaries(self):
        data=self.candidate()
        report=subject.build_proof(data,self.cache,self.native_cache,self.roots,self.refs)
        self.assertEqual((len(report["keys"]),report["required_links"],report["missing"]),(29,81,[]))
        self.assertEqual(len(self.snapshots),45)
        for key in report["keys"]:
            row=data["stage2_active_dependency_worklist"]["items"][key]
            self.assertTrue(subject.version_rule_proven(row["control"]["version_proofs"][subject.VERSION]))
            rule=row["control"]["version_proofs"][subject.VERSION]["rule"]
            self.assertIn("NOT vertex payload equality",rule["outputs"])
            self.assertIn("currentFirstLOD",rule["typed_external_inputs"])
            for version,proof in row["control"]["version_proofs"].items():
                if version!=subject.VERSION:
                    self.assertEqual(proof,self.data["stage2_active_dependency_worklist"]["items"][key]["control"]["version_proofs"][version])

    def test_acquisition_identity_negative(self):
        data=dict(self.data,stage2_material_variant_acquisition=dict(
            self.data["stage2_material_variant_acquisition"],archive_sha256="0"*64))
        with self.assertRaisesRegex(ValueError,"ACQUISITION_IDENTITY_CHANGED"):
            subject.native_meshes(data,self.native_cache)

    def test_missing_snapshot_not_fake_geometry(self):
        one=next(iter(subject.selected_meshes(self.data,self.roots)))
        reduced=dict(self.snapshots)
        del reduced[one]
        with mock.patch.object(subject,"native_meshes",return_value=reduced):
            result=subject.build_proof(self.candidate(),self.cache,self.native_cache,self.roots,self.refs)
        self.assertEqual(result["missing"],[dict(key="RENDERER_RESOURCE::"+one,reason="EXACT_NATIVE_RENDERDATA_SNAPSHOT_MISSING")])
        self.assertNotIn("RENDERER_RESOURCE::"+one,result["keys"])

    def test_current_entry_child_proof_required(self):
        data=self.candidate()
        key="RENDERER_PROPERTY::"+subject.CLS+"::Meshes"
        row=copy.deepcopy(data["stage2_active_dependency_worklist"]["items"][key])
        row["control"]["version_proofs"][subject.VERSION]["check"]="NOT_RUN"
        data["stage2_active_dependency_worklist"]["items"][key]=row
        with self.assertRaisesRegex(ValueError,"CURRENT_ENTRY_DEFAULTS_NOT_PROVEN"):
            subject.build_proof(data,self.cache,self.native_cache,self.roots,self.refs)

    def test_source_commit_negative(self):
        data=dict(self.data,stage2_native_source_batch=dict(self.data["stage2_native_source_batch"],ue_commit="0"*40))
        with self.assertRaisesRegex(ValueError,"SOURCE_IDENTITY_REQUIRED"):
            subject.build_proof(data,self.cache,self.native_cache,self.roots,self.refs)

    def test_native_snapshot_hash_negative(self):
        original=Path.read_bytes
        def changed(path):
            raw=original(path)
            return raw+b" " if "mesh_sections" in path.parts else raw
        with mock.patch.object(Path,"read_bytes",changed):
            with self.assertRaisesRegex(ValueError,"NATIVE_SNAPSHOT_HASH_CHANGED"):
                subject.native_meshes(self.data,self.native_cache)


if __name__=="__main__":
    unittest.main()
