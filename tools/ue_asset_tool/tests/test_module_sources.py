import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from ueassettool.module_sources import (inventory_module_sources, inventory_nested_module_sources,
                                         merge_module_inventories)


class ModuleSourcesTest(unittest.TestCase):
    def test_embedded_script_uses_same_package_not_a_missing_mount(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "Fx.uasset"
            source.write_bytes(b"same package")
            identity = "None.Fx.Emitter.Assignment.SetVariables_GUID"
            motion = {"schema": "solum.niagara-motion-bindings/v2",
                "local_function_sources": [identity], "stages": [{"function_calls": [
                    {"function_script": identity, "selected_script_version": "v1"}]}]}
            result = inventory_module_sources(motion, source)
            row = result["functions"][0]
            self.assertEqual(row["source_scope"], "SAME_PACKAGE")
            self.assertEqual(row["source_path"], str(source))
            self.assertEqual(row["source_sha256"], hashlib.sha256(b"same package").hexdigest())
            self.assertEqual(row["selected_script_version"], "v1")
            self.assertFalse(result["executable"])
            motion["local_function_sources"] = []
            blocked = inventory_module_sources(motion, source)
            self.assertEqual(blocked["functions"][0]["reason_code"], "MODULE_IDENTITY_INVALID")

    def test_resolves_explicit_mount_by_identity_and_keeps_version(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "Content" / "Fx" / "Effect.uasset"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"effect")
            builtin = root / "Niagara" / "Modules" / "AddVelocity.uasset"
            builtin.parent.mkdir(parents=True)
            builtin.write_bytes(b"module")
            motion = {"schema": "solum.niagara-motion-bindings/v2", "stages": [
                {"function_calls": [{"function_script": "/Niagara/Modules/AddVelocity.AddVelocity",
                                     "selected_script_version": "guid-v1"},
                                    {"function_script": "/Niagara/Modules/AddVelocity.AddVelocity",
                                     "selected_script_version": "guid-v1"}]}]}
            result = inventory_module_sources(motion, source, {"Niagara": builtin.parent.parent})
            self.assertEqual(result["function_count"], 1)
            self.assertEqual(result["present_hashed_count"], 1)
            self.assertEqual(result["functions"][0]["call_count"], 2)
            self.assertEqual(result["functions"][0]["selected_script_version"], "guid-v1")
            self.assertEqual(result["functions"][0]["source_sha256"],
                             hashlib.sha256(b"module").hexdigest())
            self.assertFalse(result["executable"])

    def test_unknown_mount_or_path_is_explicit_blocker(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "Content" / "Effect.uasset"
            source.parent.mkdir()
            source.write_bytes(b"effect")
            motion = {"schema": "solum.niagara-motion-bindings/v2", "stages": [
                {"function_calls": [{"function_script": "/Engine/Fx/Foo.Foo"},
                                    {"function_script": "/Game/../Bad.Bad"}]}]}
            result = inventory_module_sources(motion, source)
            self.assertEqual(result["present_hashed_count"], 0)
            self.assertEqual(result["blocker_counts"]["MODULE_SOURCE_MOUNT_UNAVAILABLE"], 1)
            self.assertEqual(result["blocker_counts"]["MODULE_IDENTITY_INVALID"], 1)

    def test_game_mount_explicit_for_pack_without_content_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "pack" / "PortalVFX" / "NS" / "Effect.uasset"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"effect")
            function = root / "pack" / "PortalVFX" / "NE" / "LocalFunction.uasset"
            function.parent.mkdir(parents=True)
            function.write_bytes(b"module")
            motion = {"schema": "solum.niagara-motion-bindings/v2", "stages": [{
                "function_calls": [{"function_script":
                    "/Game/PortalVFX/NE/LocalFunction.LocalFunction"}]}]}
            blocked = inventory_module_sources(motion, source)
            self.assertEqual(blocked["blocker_counts"], {"MODULE_SOURCE_MOUNT_UNAVAILABLE": 1})
            result = inventory_module_sources(motion, source, {"Game": root / "pack"})
            self.assertEqual(result["present_hashed_count"], 1)
            self.assertEqual(result["functions"][0]["source_path"], str(function))

    def test_longest_namespace_mount_separates_two_game_packs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "effect.uasset"
            source.write_bytes(b"source")
            for namespace in ("PortalVFX", "HealPositive"):
                path = root / namespace / "NE" / "Shared.uasset"
                path.parent.mkdir(parents=True)
                path.write_bytes(namespace.encode())
            motion = {"schema": "solum.niagara-motion-bindings/v2", "stages": [{
                "function_calls": [{"function_script": f"/Game/{namespace}/NE/Shared.Shared"}
                                   for namespace in ("PortalVFX", "HealPositive")]}]}
            mounts = {"Game/PortalVFX": root / "PortalVFX",
                      "Game/HealPositive": root / "HealPositive"}
            result = inventory_module_sources(motion, source, mounts)
            self.assertEqual(result["present_hashed_count"], 2)
            self.assertEqual({Path(row["source_path"]).parts[-3] for row in result["functions"]},
                             {"PortalVFX", "HealPositive"})

    def test_nested_calls_use_same_source_identity_and_version_rules(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "Content" / "Fx" / "Effect.uasset"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"effect")
            mount = root / "Niagara"
            function = mount / "Functions" / "Foo.uasset"
            function.parent.mkdir(parents=True)
            function.write_bytes(b"function")
            artifact = root / "module_graph.json"
            artifact.write_text(json.dumps({
                "state": "STRUCTURAL_IR_READY", "source_sha256": "module-sha",
                "identity": "/Niagara/Modules/Parent.Parent",
                "selected_script_version": "parent-version", "graph": {"nodes": [
                    {"kind": "NiagaraNodeFunctionCall", "function_script": "/Niagara/Functions/Foo.Foo",
                     "selected_script_version": "nested-version"},
                    {"kind": "NiagaraNodeFunctionCall", "function_script": "/Niagara/Functions/Foo.Foo",
                     "selected_script_version": "nested-version"},
                    {"kind": "NiagaraNodeFunctionCall", "function_script": None,
                     "signature": {"name": "SampleCurve", "member_function": True}},
                    {"kind": "NiagaraNodeFunctionCall", "function_script": None}]}}))
            progress = {"schema": "solum.niagara-module-graph-progress/v1", "functions": [{
                "state": "STRUCTURAL_IR_READY", "source_sha256": "module-sha",
                "identity": "/Niagara/Modules/Parent.Parent",
                "selected_script_version": "parent-version", "artifact": str(artifact)}]}
            result = inventory_nested_module_sources(progress, source, {"Niagara": mount})
            self.assertEqual(result["function_count"], 1)
            self.assertEqual(result["present_hashed_count"], 1)
            self.assertEqual(result["functions"][0]["call_count"], 2)
            self.assertEqual(result["functions"][0]["selected_script_version"], "nested-version")
            self.assertEqual(result["missing_identity_call_count"], 1)
            self.assertEqual(result["signature_call_count"], 1)
            self.assertEqual(result["signature_calls"][0]["name"], "SampleCurve")
            self.assertFalse(result["executable"])

    def test_merge_reuses_exact_source_and_rejects_conflicting_same_identity(self):
        row = {"identity": "/Niagara/Modules/Foo.Foo", "selected_script_version": "v1",
               "call_count": 2, "source_path": "/fixed/Foo.uasset", "source_sha256": "sha",
               "state": "PRESENT_HASHED_GRAPH_UNVERIFIED", "reason_code": "MODULE_GRAPH_NOT_LOWERED"}
        inventory = {"schema": "solum.niagara-module-sources/v1", "functions": [row],
                     "missing_identity_call_count": 0}
        result = merge_module_inventories([inventory, inventory])
        self.assertEqual(result["function_count"], 1)
        self.assertEqual(result["functions"][0]["call_count"], 4)
        conflict = {**inventory, "functions": [{**row, "source_sha256": "different"}]}
        with self.assertRaisesRegex(ValueError, "MODULE_MERGE_SOURCE_COLLISION"):
            merge_module_inventories([inventory, conflict])


if __name__ == "__main__":
    unittest.main()
