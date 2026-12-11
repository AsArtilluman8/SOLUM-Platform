import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ueassettool.dependency_plan import (
    prepare_material_dependencies, material_dependencies_cache_fresh,
)


class DependencyPlanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.content = self.root / "Content"
        effect = self.content / "Fx/Effect.uasset"
        effect.parent.mkdir(parents=True)
        effect.write_bytes(b"effect")
        self.summary = {"source": {"path": str(effect), "package": "/Game/Fx/Effect"},
                        "game_dependencies": [{"object": "/Game/Fx/MI.MI",
                                               "class": "MaterialInstanceConstant"}]}
        self.identity = {
            "MI": "/Game/Fx/MI.MI",
            "M": "/Game/Fx/M.M",
            "F": "/Game/Fx/F.F",
        }
        for name in self.identity:
            (self.content / f"Fx/{name}.uasset").write_bytes(name.encode())

    def _export(self, source):
        name = source.stem
        document = {"source": {"path": str(source),
                               "sha256": hashlib.sha256(source.read_bytes()).hexdigest()},
                    "roots": [{"object": self.identity[name]}]}
        if name == "MI":
            document["material_instances"] = [
                {"object": self.identity[name], "parent": {"object": self.identity["M"]}}]
        elif name == "M":
            document["graph"] = {"nodes": [
                {"class": "MaterialExpressionMaterialFunctionCall",
                 "attributes": {"MaterialFunction": {"object": self.identity["F"]}}}]}
        return document

    def test_exact_transitive_material_family_and_cache_invalidation(self):
        with patch("ueassettool.dependency_plan.export_material_contract", side_effect=self._export) as export:
            first = prepare_material_dependencies(self.summary, self.root / "import")
            self.assertEqual(first["verified_count"], 3)
            self.assertEqual(first["blocker_counts"], {})
            self.assertTrue(material_dependencies_cache_fresh(self.summary, first))
            second = prepare_material_dependencies(self.summary, self.root / "import", first)
            self.assertTrue(all(row["cache_hit"] for row in second["contracts"]))
            self.assertEqual(export.call_count, 3)
            function = self.content / "Fx/F.uasset"
            function.write_bytes(b"revised function")
            self.assertFalse(material_dependencies_cache_fresh(self.summary, second))
            third = prepare_material_dependencies(self.summary, self.root / "import", second)
            self.assertEqual(export.call_count, 4)
            self.assertEqual(third["verified_count"], 3)

    def test_renderer_game_material_is_queued_without_guessed_class_tag(self):
        document={'source':self.summary['source'],
                  'renderers':[{'object':'renderer','material':{'object':self.identity['MI']}}]}
        with patch('ueassettool.dependency_plan.export_material_contract',side_effect=self._export):
            result=prepare_material_dependencies(document,self.root/'direct-renderer')
        self.assertEqual(result['verified_count'],3)
        self.assertEqual(result['blocker_counts'],{})
        self.assertEqual(result['contracts'][0]['role'],'RENDERER_MATERIAL')

    def test_missing_or_wrong_identity_fails_closed(self):
        (self.content / "Fx/MI.uasset").unlink()
        missing = prepare_material_dependencies(self.summary, self.root / "import")
        self.assertEqual(missing["blocker_counts"], {"MATERIAL_DEPENDENCY_PACKAGE_MISSING": 1})
        (self.content / "Fx/MI.uasset").write_bytes(b"MI")
        with patch("ueassettool.dependency_plan.export_material_contract",
                   return_value={"source": {"path": "wrong", "sha256": "bad"}, "roots": []}):
            wrong = prepare_material_dependencies(self.summary, self.root / "import")
        self.assertEqual(wrong["blocker_counts"],
                         {"MATERIAL_DEPENDENCY_SOURCE_IDENTITY_MISMATCH": 1})
        self.assertFalse((self.root / "import/contracts/Fx/MI.material.json").exists())

    def test_legacy_none_package_uses_unique_mount_and_exact_root_class(self):
        effect = self.root / "PortalVFX/NS/Effect.uasset"
        effect.parent.mkdir(parents=True)
        effect.write_bytes(b"effect")
        materials = []
        for name in ("A", "B"):
            path = self.root / f"PortalVFX/Mat/{name}.uasset"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(name.encode())
            materials.append({"object": f"/Game/PortalVFX/Mat/{name}.{name}",
                              "class": "Material"})
        summary = {"source": {"path": str(effect), "package": "None"},
                   "game_dependencies": materials}

        def legacy(source):
            return {"status": "VERIFIED",
                    "source": {"path": str(source), "package": "None",
                               "sha256": hashlib.sha256(source.read_bytes()).hexdigest()},
                    "roots": [{"class": "Material", "object": "None." + source.stem}]}

        with patch("ueassettool.dependency_plan.export_material_contract", side_effect=legacy):
            result = prepare_material_dependencies(summary, self.root / "legacy_import")
        self.assertEqual(result["verified_count"], 2)
        self.assertEqual(result["blocker_counts"], {})
        self.assertTrue(all(row["identity_provenance"] ==
                            "UNIQUE_MOUNT_EXACT_PATH_AND_ROOT_CLASS" for row in result["contracts"]))

    def test_none_instance_root_and_instance_view_are_one_identity(self):
        def decoded(source):
            identity = 'None.' + source.stem
            return dict(status='VERIFIED', source=dict(path=str(source), package='None',
                        sha256=hashlib.sha256(source.read_bytes()).hexdigest()),
                        roots=[dict(object=identity, **{'class': 'MaterialInstanceConstant'})],
                        material_instances=[dict(object=identity, **{'class': 'MaterialInstanceConstant'})])
        with patch('ueassettool.dependency_plan.export_material_contract', side_effect=decoded):
            result = prepare_material_dependencies(self.summary, self.root / 'duplicate_views')
        self.assertEqual(result['verified_count'], 1)
        self.assertEqual(result['blocker_counts'], {})

    def test_engine_function_missing_mount_is_not_reported_as_game_identity_error(self):
        def engine_function(source):
            doc = self._export(source)
            if source.stem == "M":
                doc["graph"]["nodes"][0]["attributes"]["MaterialFunction"]["object"] = (
                    "/Engine/Functions/Gradient/Radial.Radial")
            return doc

        with patch("ueassettool.dependency_plan.export_material_contract",
                   side_effect=engine_function):
            result = prepare_material_dependencies(self.summary, self.root / "engine_import")
        self.assertEqual(result["blocker_counts"],
                         {"ENGINE_MATERIAL_FUNCTION_SOURCE_MOUNT_UNAVAILABLE": 1})

    def test_explicit_engine_mount_verifies_exact_ribbon_material_and_cache(self):
        mounted = self.root / "NiagaraContent"
        package = mounted / "DefaultAssets/DefaultRibbonMaterial.uasset"
        package.parent.mkdir(parents=True)
        package.write_bytes(b"ribbon")
        identity = "/Niagara/DefaultAssets/DefaultRibbonMaterial.DefaultRibbonMaterial"
        summary = {**self.summary, "game_dependencies": [], "renderers": [
            {"material": {"object": identity}}]}

        def export(source):
            return {"status": "VERIFIED", "source": {
                "path": str(source), "package": "None",
                "sha256": hashlib.sha256(source.read_bytes()).hexdigest()},
                "roots": [{"class": "Material", "object": "None.DefaultRibbonMaterial"}]}

        mounts = {"Niagara": mounted}
        with patch("ueassettool.dependency_plan.export_material_contract", side_effect=export):
            first = prepare_material_dependencies(summary, self.root / "mounted_import",
                                                  mount_roots=mounts)
            self.assertEqual(first["verified_count"], 1)
            self.assertEqual(first["blocker_counts"], {})
            self.assertTrue(material_dependencies_cache_fresh(summary, first, mount_roots=mounts))
            self.assertFalse(material_dependencies_cache_fresh(summary, first))
            package.write_bytes(b"changed")
            self.assertFalse(material_dependencies_cache_fresh(summary, first, mount_roots=mounts))


if __name__ == "__main__":
    unittest.main()
