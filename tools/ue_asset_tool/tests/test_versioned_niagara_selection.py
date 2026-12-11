import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from ueassettool.niagara51_inventory import CONTENT_PREFIX
from ueassettool.versioned_niagara_selection import select_builtin_paths,select_script_data_record


class VersionedNiagaraSelectionTests(unittest.TestCase):
    def test_script_data_entrypoint_is_not_interchangeable_with_function_call_fixup(self):
        first='11111111-11111111-11111111-11111111'
        exposed='22222222-22222222-22222222-22222222'
        deleted='33333333-33333333-33333333-33333333'
        versions=[dict(version=dict(guid=first),source={'object':'SourceFirst'}),
                  dict(version=dict(guid=exposed),source={'object':'SourceExposed'})]
        inputs=dict(versioning_enabled=True,exposed_guid=exposed,requested_guid=None)
        direct=select_script_data_record(versions,**inputs,entrypoint='GET_SCRIPT_DATA')
        fixed=select_script_data_record(versions,**inputs,entrypoint='FUNCTION_CALL_FIXUP_THEN_GET_SCRIPT_DATA',postload_reset_selection=False)
        self.assertEqual(direct['record_index'],1)
        self.assertEqual(fixed['record_index'],0)
        self.assertFalse(fixed['graph_execution_proven'])
        inputs['requested_guid']=deleted
        self.assertIsNone(select_script_data_record(versions,**inputs,entrypoint='GET_SCRIPT_DATA')['record_index'])
        fixed=select_script_data_record(versions,**inputs,entrypoint='FUNCTION_CALL_FIXUP_THEN_GET_SCRIPT_DATA',postload_reset_selection=False)
        self.assertEqual(fixed['record_index'],1)
        self.assertEqual(fixed['invalid_script_version_reference'],deleted)
        inputs['requested_guid']=exposed
        reset=select_script_data_record(versions,**inputs,entrypoint='FUNCTION_CALL_FIXUP_THEN_GET_SCRIPT_DATA',postload_reset_selection=True)
        self.assertEqual(reset['record_index'],0)
        inputs['versioning_enabled']=False
        self.assertEqual(select_script_data_record(versions,**inputs,entrypoint='GET_SCRIPT_DATA')['record_index'],0)

    def test_script_data_missing_proof_is_not_native_default_or_empty_migration(self):
        inputs=dict(versioning_enabled=True,exposed_guid=None,requested_guid=None)
        self.assertIsNone(select_script_data_record([],**inputs,entrypoint='GET_SCRIPT_DATA')['record_index'])
        with self.assertRaisesRegex(ValueError,'POSTLOAD_MIGRATION_REQUIRED'):
            select_script_data_record([],**inputs,entrypoint='FUNCTION_CALL_FIXUP_THEN_GET_SCRIPT_DATA',postload_reset_selection=False)
        with self.assertRaisesRegex(ValueError,'VERSIONING_STATE_NOT_PROVEN'):
            select_script_data_record([],versioning_enabled=None,exposed_guid=None,requested_guid=None,entrypoint='GET_SCRIPT_DATA')
        with self.assertRaisesRegex(ValueError,'POSTLOAD_VERSION_RESET_NOT_PROVEN'):
            select_script_data_record([],**inputs,entrypoint='FUNCTION_CALL_FIXUP_THEN_GET_SCRIPT_DATA')
        with self.assertRaisesRegex(ValueError,'GUID_ENCODING_INVALID'):
            select_script_data_record([],versioning_enabled=True,exposed_guid=None,requested_guid='guess',entrypoint='GET_SCRIPT_DATA')

    def test_direct_and_nested_source_only_with_exact_receipt(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "effect.uasset"
            motion = root / "motion.json"
            motion.write_text(json.dumps({"schema": "solum.niagara-motion-bindings/v2",
                                          "stages": [{"function_calls": [
                                              {"function_script": "/Niagara/Modules/SpawnRate.SpawnRate"},
                                              {"function_script": "/Game/Fx/Local.Local"}]}]}))
            artifact = root / "graph.json"
            artifact.write_text(json.dumps({"state": "STRUCTURAL_IR_READY",
                                            "source_sha256": "sha", "identity": "/Niagara/Modules/SpawnRate.SpawnRate",
                                            "selected_script_version": "v1", "graph": {"nodes": [{
                                                "kind": "NiagaraNodeFunctionCall",
                                                "function_script": "/Niagara/Functions/Math/SaturateFloat.SaturateFloat"}]}}))
            index = root / "index.json"
            index.write_text(json.dumps({"schema": "solum.niagara-module-graph-progress/v1",
                                         "functions": [{"state": "STRUCTURAL_IR_READY",
                                                        "source_sha256": "sha",
                                                        "identity": "/Niagara/Modules/SpawnRate.SpawnRate",
                                                        "selected_script_version": "v1",
                                                        "artifact": str(artifact)}]}))
            package = mock.MagicMock()
            package.__enter__.return_value.summary.saved_by_engine_version.display = "5.0.0-test"
            with mock.patch("ueassettool.versioned_niagara_selection.UnrealPackage",
                            return_value=package):
                paths = select_builtin_paths([(source, motion)], graph_indexes=[index])
                self.assertEqual(paths, [CONTENT_PREFIX + "Functions/Math/SaturateFloat.uasset",
                                         CONTENT_PREFIX + "Modules/SpawnRate.uasset"])
                package.__enter__.return_value.summary.saved_by_engine_version.display = "5.1.1-test"
                with self.assertRaisesRegex(ValueError, "SOURCE_ENGINE_MISMATCH"):
                    select_builtin_paths([(source, motion)])
                package.__enter__.return_value.summary.saved_by_engine_version.display = "5.0.0-test"
                artifact.write_text(artifact.read_text().replace('"sha"', '"wrong"'))
                with self.assertRaisesRegex(ValueError, "GRAPH_RECEIPT_MISMATCH"):
                    select_builtin_paths([(source, motion)], graph_indexes=[index])


if __name__ == "__main__":
    unittest.main()
