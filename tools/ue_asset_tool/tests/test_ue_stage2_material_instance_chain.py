import copy
import hashlib
import io
import json
import os
import tarfile
import tempfile
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ue_stage2_material_instance_chain as subject
from ue_stage2_material_instance_chain import ARRAYS, BASE, MI, EDITOR, editor_static_parameters, parameter_info, resolve_chain, validate_instance


def properties(parent="/Game/Base.Base", static="False"):
    return {**{key: "" for key in ARRAYS}, "Parent": "/Script/Engine.Material'" + parent + "'",
            "bHasStaticPermutationResource": static, "StaticParametersRuntime": "(MaterialLayers=())",
            "BasePropertyOverrides": "(BlendMode=BLEND_Additive)"}


def obj(path, cls, values):
    return {"path": path, "class": cls,
            "properties": [{"name": key, "value_ue_text": value} for key, value in values.items()]}


class MaterialChainTests(unittest.TestCase):
    def test_null_texture_delegates_and_disabled_static_does_not_override(self):
        entry = {'identity': {'name': 'Texture'}, 'serialized_fields': {'ParameterValue': 'None'}}
        self.assertIsNone(subject.local_override_reference('TextureParameterValues', [entry], 'Texture'))
        entry['serialized_fields']['ParameterValue'] = '/Game/Texture.Texture'
        self.assertEqual(subject.local_override_reference('TextureParameterValues', [entry], 'Texture'), entry['serialized_fields'])
        static = {'identity': {'name': 'Switch'}, 'values': {'Value': True, 'bOverride': False}}
        self.assertIsNone(subject.local_override_reference('StaticSwitchParameters', [static], 'Switch'))
        static['values']['bOverride'] = True
        self.assertEqual(subject.local_override_reference('StaticSwitchParameters', [static], 'Switch'), static['values'])
        with self.assertRaisesRegex(ValueError, 'FONT_RESOURCE_STATE_REQUIRED'):
            subject.local_override_reference('FontParameterValues', [entry], 'Texture')
    def test_native_chain_matches_and_rejects_owner_or_hash_change(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            path = '/Game/Child.Child'
            file = 'materials/' + hashlib.sha256(path.encode()).hexdigest()[:32] + '.json'
            target = directory / file
            target.parent.mkdir()
            raw = json.dumps({'path': path, 'base_material': '/Game/Base.Base', 'static_owner': '/Game/Base.Base'}).encode()
            target.write_bytes(raw)
            manifest = {'archive_sha256': 'test-authority', 'files': [{'file': file, 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}]}
            (directory / 'manifest.json').write_text(json.dumps(manifest))
            packet = {'instances': {'MATERIAL_CHAIN_OBJECT::'+path: {'base': '/Game/Base.Base', 'static_owner': '/Game/Base.Base'}}}
            authority = {'archive_sha256': 'test-authority'}
            rows = subject.compare_native_chains(packet, directory, authority)
            self.assertEqual(next(iter(rows.values()))['status'], 'NATIVE_CHAIN_IDENTITY_MATCH')
            bad = copy.deepcopy(packet)
            next(iter(bad['instances'].values()))['static_owner'] = path
            with self.assertRaisesRegex(ValueError, 'CHAIN_DISAGREEMENT'):
                subject.compare_native_chains(bad, directory, authority)
            target.write_bytes(raw+b' ')
            with self.assertRaisesRegex(ValueError, 'RECEIPT_BYTES_CHANGED'):
                subject.compare_native_chains(packet, directory, authority)
            with self.assertRaisesRegex(ValueError, 'ARCHIVE_IDENTITY_CHANGED'):
                subject.compare_native_chains(packet, directory, {'archive_sha256': 'changed'})

    def test_original_package_rejects_compact_tampering_and_raw_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            member = 'packages/test.json'
            doc = {'package': '/Game/Test', 'objects': [obj('/Game/Test.Test', BASE, {})]}
            raw = json.dumps(doc).encode()
            archive = directory / 'source.tar.gz'
            with tarfile.open(archive, 'w:gz') as stream:
                info = tarfile.TarInfo('export/' + member)
                info.size = len(raw)
                stream.addfile(info, io.BytesIO(raw))
            inputs = {member: {'source_sha256': hashlib.sha256(raw).hexdigest()}}
            with mock.patch.object(subject, 'ARCHIVE', hashlib.sha256(archive.read_bytes()).hexdigest()), mock.patch.object(subject, 'read_cached', return_value=doc):
                self.assertEqual(subject.verify_original_packages(archive, directory, inputs), inputs)
                with mock.patch.object(subject, 'read_cached', return_value={**doc, 'package': '/Wrong'}):
                    with self.assertRaisesRegex(ValueError, 'COMPACT_PACKAGE_CONTENT_CHANGED'):
                        subject.verify_original_packages(archive, directory, inputs)
                with self.assertRaisesRegex(ValueError, 'ORIGINAL_MEMBER_IDENTITY_CHANGED'):
                    subject.verify_original_packages(archive, directory, {member: {'source_sha256': '0'*64}})

    def test_editor_static_owner_and_false_value_default(self):
        path = '/Game/Test.Test:EditorData'
        values = {'EditorOnlyData': "/Script/Engine.MaterialInstanceEditorOnlyData'" + path + "'"}
        objects = {path: obj(path, EDITOR, {'StaticParameters': '(StaticSwitchParameters=((ParameterInfo=(Name="Use Dynamic Offset"),bOverride=True)),MaterialLayers=())'})}
        row = editor_static_parameters(values, objects)
        self.assertEqual(row['parameters']['StaticSwitchParameters'][0]['values'], {'Value': False, 'bOverride': True})
        self.assertEqual(row['owner'], path)
        with self.assertRaisesRegex(ValueError, 'OWNER_UNBOUND'):
            editor_static_parameters(values, {})

    def test_editor_layer_and_bad_switch_reject(self):
        path = '/Game/Test.Test:EditorData'
        values = {'EditorOnlyData': "/Script/Engine.MaterialInstanceEditorOnlyData'" + path + "'"}
        for data in ('(MaterialLayers=(Layer=Unknown))', '(StaticSwitchParameters=((ParameterInfo=(Name="Switch"),Value=Unknown)))'):
            with self.assertRaises(ValueError):
                editor_static_parameters(values, {path: obj(path, EDITOR, {'StaticParameters': data})})
    def test_omitted_info_uses_source_default_not_asset_guess(self):
        self.assertEqual(parameter_info('(Name="Noise")'),
                         {"name": '"Noise"', "association": "GlobalParameter", "index": -1})
        for value in ('(Name="Noise",Association=LayerParameter)', '(Name="Noise",Index=0)', '()'):
            with self.assertRaises(ValueError):
                parameter_info(value)

    def test_serialized_blend_without_flag_is_not_override(self):
        result = validate_instance(properties())
        self.assertFalse(result["base_override_flags"]["BlendMode"])
        values = properties()
        values["BasePropertyOverrides"] = "(bOverride_BlendMode=True,BlendMode=BLEND_Additive)"
        self.assertTrue(validate_instance(values)["base_override_flags"]["BlendMode"])

    def test_preserves_curve_atlas_and_omitted_scalar(self):
        values = properties()
        values["ScalarParameterValues"] = '((ParameterInfo=(Name="CurveOffset"),AtlasData=(bIsUsedAsAtlasPosition=True)))'
        row = validate_instance(values)["typed_parameters"]["ScalarParameterValues"][0]
        self.assertNotIn("ParameterValue", row["serialized_fields"])
        self.assertIn("AtlasData", row["serialized_fields"])

    def test_unknown_static_owner_missing_arrays_layers_reject(self):
        for change in ({"bHasStaticPermutationResource": ""}, {"ScalarParameterValues": None},
                       {"StaticParametersRuntime": "(MaterialLayers=(Layer=Foo))"}):
            with self.assertRaises((ValueError, TypeError)):
                validate_instance({**properties(), **change})

    def test_nearest_static_owner_and_parent_base(self):
        objects = {"/Game/Child.Child": obj("/Game/Child.Child", MI, properties("/Game/Parent.Parent")),
                   "/Game/Parent.Parent": obj("/Game/Parent.Parent", MI, properties(static="True")),
                   "/Game/Base.Base": obj("/Game/Base.Base", BASE, {})}
        result = resolve_chain("/Game/Child.Child", objects)
        self.assertEqual(result["static_owner"], "/Game/Parent.Parent")
        self.assertEqual(result["base"], "/Game/Base.Base")
        self.assertEqual(len(result["instances"]), 2)
        changed = copy.deepcopy(objects)
        changed["/Game/Child.Child"] = obj("/Game/Child.Child", MI, properties("/Game/Parent.Parent", "True"))
        self.assertEqual(resolve_chain("/Game/Child.Child", changed)["static_owner"], "/Game/Child.Child")

    def test_cycle_and_missing_parent_do_not_get_fake_material(self):
        objects = {"/Game/Child.Child": obj("/Game/Child.Child", MI, properties("/Game/Child.Child"))}
        with self.assertRaisesRegex(ValueError, "CYCLE"):
            resolve_chain("/Game/Child.Child", objects)
        with self.assertRaisesRegex(ValueError, "MISSING"):
            resolve_chain("/Game/Missing.Missing", {})


@unittest.skipUnless(os.getenv('SOLUM_STAGE2_LEDGER') and os.getenv('SOLUM_STAGE2_SOURCE_ROOT'), 'saved source inputs required')
class SavedChainSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(Path(os.environ['SOLUM_STAGE2_LEDGER']).read_bytes())
        authority = cls.data['stage2_material_instance_chain_audit']
        raw = Path(authority['audit_path']).read_bytes()
        if hashlib.sha256(raw).hexdigest() != authority['audit_sha256']:
            raise ValueError('MI_TEST_AUDIT_BYTES_CHANGED')
        cls.packet = json.loads(raw)
        cls.root = Path(os.environ['SOLUM_STAGE2_SOURCE_ROOT'])
        cls.sha = authority['audit_sha256']

    def test_only_mi_ue511_chain_proofs_change_base_remains_unproven(self):
        data = copy.deepcopy(self.data)
        subject.source_chain_rules(data, self.packet, self.root, self.sha)
        before = self.data['stage2_active_dependency_worklist']['items']
        after = data['stage2_active_dependency_worklist']['items']
        selected = set(self.packet['instances'])
        for key in before:
            for version, proof in before[key]['control']['version_proofs'].items():
                if key in selected and version == '5.1.1-23901901 ++UE5+Release-5.1':
                    self.assertEqual(after[key]['control']['version_proofs'][version]['ue_rule'], 'PROVEN')
                else:
                    self.assertEqual(proof, after[key]['control']['version_proofs'][version])

    def test_original_authority_and_independent_required_base_guard(self):
        with self.assertRaisesRegex(ValueError, 'AUDIT_AUTHORITY_CHANGED'):
            subject.source_chain_rules(self.data, self.packet, self.root, 'wrong')
        packet = copy.deepcopy(self.packet)
        packet['original_package_verification'] = {}
        with self.assertRaisesRegex(ValueError, 'ORIGINAL_PACKAGES_UNVERIFIED'):
            subject.source_chain_rules(self.data, packet, self.root, self.sha)
        key = next(iter(self.packet['instances']))
        base = 'MATERIAL_CHAIN_OBJECT::' + self.packet['instances'][key]['base']
        items = self.data['stage2_active_dependency_worklist']['items']
        small = {'stage2_native_source_batch': self.data['stage2_native_source_batch'],
                 'stage2_material_instance_chain_audit': self.data['stage2_material_instance_chain_audit'],
                 'stage2_active_dependency_worklist': {'items': {key: items[key]}}}
        packet = {**self.packet, 'instances': {key: self.packet['instances'][key]}}
        with self.assertRaisesRegex(ValueError, 'INDEPENDENT_BASE_REQUIREMENT_MISSING'):
            subject.source_chain_rules(small, packet, self.root, self.sha)

if __name__ == "__main__":
    unittest.main()
