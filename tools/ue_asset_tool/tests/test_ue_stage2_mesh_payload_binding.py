"""Acquisition evidence must never become source/render proof credit."""
import copy
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_mesh_payload_binding as subject


class MeshPayloadBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ledger = os.environ.get("SOLUM_STAGE2_LEDGER")
        receipts = os.environ.get("SOLUM_STAGE2_MESH_RECEIPTS")
        if not ledger or not receipts:
            raise unittest.SkipTest("Pinned ledger and payload inputs required")
        cls.data = json.loads(Path(ledger).read_bytes())
        cls.paths = sorted(Path(receipts).glob("*.mesh.json"))
        root = Path(ledger).parents[1]
        exported = root / "editor_native_export_v1/run_repair_v1"
        cls.provenance = subject.load_provenance(cls.data, root / "translated/three_pack_effect_catalog.json",
            exported / "input_manifest.json", exported / "index.json",
            Path(os.environ["SOLUM_STAGE2_EXPORT_CACHE"]), cls.paths)
        cls.report = subject.build_report(cls.data, cls.paths, cls.provenance)

    def test_six_payloads_not_execution_proof(self):
        self.assertEqual(self.report["count"], 6)
        self.assertEqual(self.report["proof_credit"], 0)
        for row in self.report["resources"].values():
            self.assertEqual(row["renderer_execution"], "NOT_TESTED")
            self.assertTrue(row["authored_consumers"])

    def test_source_bytes_changed_rejected(self):
        receipt = json.loads(self.paths[0].read_bytes())
        with patch.object(subject, "sha", return_value="0" * 64):
            with self.assertRaisesRegex(ValueError, "SOURCE_BYTES_CHANGED"):
                subject.verify_payload(receipt, self.paths[0])

    def test_payload_sha_changed_rejected(self):
        receipt = json.loads(self.paths[0].read_bytes())
        receipt["geometry"]["glb_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "OUTPUT_BYTES_CHANGED"):
            subject.verify_payload(receipt, self.paths[0])

    def test_version_mismatch_rejected(self):
        data = copy.deepcopy(self.data)
        key = next(iter(self.report["resources"]))
        data["stage2_active_dependency_worklist"]["items"][key]["source_versions"] = ["UE5.0"]
        with self.assertRaisesRegex(ValueError, "SOURCE_VERSION_NOT_SELECTED"):
            subject.build_report(data, self.paths, self.provenance)

    def test_duplicate_receipt_rejected(self):
        with self.assertRaisesRegex(ValueError, "DUPLICATE_RECEIPT"):
            subject.build_report(self.data, [self.paths[0], self.paths[0]], self.provenance)

    def test_missing_full_path_authority_rejected(self):
        with self.assertRaisesRegex(ValueError, "PROVENANCE_REQUIRED"):
            subject.build_report(self.data, self.paths)

    def test_wrong_full_path_cannot_match_same_basename(self):
        provenance = copy.deepcopy(self.provenance)
        identity = provenance[str(self.paths[0])]
        identity["object_path"] = "/Game/Other/" + identity["object_path"].rsplit("/", 1)[-1]
        with self.assertRaisesRegex(ValueError, "RESOURCE_IDENTITY_UNKNOWN"):
            subject.build_report(self.data, self.paths, provenance)


if __name__ == "__main__":
    unittest.main()
