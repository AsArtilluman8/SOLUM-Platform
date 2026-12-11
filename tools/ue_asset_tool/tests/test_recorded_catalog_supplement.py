"""Preparation/independent-failure contracts, not a UE build certificate."""
import ast
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'tools/ue_asset_tool/scripts'))
sys.path.insert(0,str(ROOT/'tools/device_reality_lab'))
import ue_recorded_catalog_resource_supplement as supplement
import collect_recorded_source_aliases as aliases


class CatalogSupplementTests(unittest.TestCase):
    def test_batch_embeds_header_inside_class_and_preserves_partial_errors(self):
        plugin={'Source/SolumNiagaraTruth/Public/SolumNiagaraTruthLibrary.h':
                    'class Test {\n    static FString ExportPackage(const FString& PackageName);\n};',
                'Source/SolumNiagaraTruth/Private/SolumNiagaraTruthLibrary.cpp':'// existing'}
        base='SOLUM_PLUGIN_FILES = '+repr(plugin)+'\nEDITOR_SCRIPT = '+repr('old editor')+"\nindex={}\nif index['counts']['roots'] != 4:\n raise RuntimeError()\n"
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);f=root/'functions.json';request=root/'request.json';inventory=root/'resources.json'
            f.write_text(json.dumps(dict(current_source_gitdeps_locations=dict(source_revision='bd14f12b6ec2153ef168a4ae958be8f68d3cd68b',
                rows=[dict(path='Engine/Content/Functions/Test.uasset')]))))
            request.write_text(json.dumps(dict(native_header_roots=[dict(asset='/Game/Test.A',folder='1'*32)],engine_functions_receipt=str(f))))
            inventory.write_text(json.dumps(dict(rows=[dict(remaining_join_actions=['ORIGINAL_GEOMETRY_PAYLOAD_NOT_PREPARED'],source_meshes=['/Game/M.M'])])))
            with patch.object(supplement.resources,'bundle',return_value=(base,{})):
                source,receipt=supplement.bundle(request,inventory)
            data={}
            for n in ast.parse(source).body:
                if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name):
                    data[n.targets[0].id]=ast.literal_eval(n.value)
            header=data['SOLUM_PLUGIN_FILES']['Source/SolumNiagaraTruth/Public/SolumNiagaraTruthLibrary.h']
            self.assertLess(header.index('ExportRecordedRendererHeader'),header.index('};'))
            self.assertNotIn('ExportRecordedRendererHeader',plugin['Source/SolumNiagaraTruth/Public/SolumNiagaraTruthLibrary.h'])
            self.assertIn('errors=errors',data['EDITOR_SCRIPT'])
            self.assertIn("index['counts']['roots'] != 1",source)
            self.assertIn('particles_simulated',data['SOLUM_PLUGIN_FILES']['Source/SolumNiagaraTruth/Private/SolumNiagaraTruthLibrary.cpp'])
            self.assertEqual(receipt['headers'],1);self.assertFalse(receipt['particles_recaptured'])
            self.assertEqual(receipt['function_paths'],['/Engine/Functions/Test'])
            compile(data['EDITOR_SCRIPT'],'editor','exec')

    def test_alias_transport_rejects_wrong_original_bytes_before_decode(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/'test.uasset';p.write_bytes(b'not original')
            with self.assertRaisesRegex(ValueError,'HASH_MISMATCH'):
                aliases.extract_aliases(p,'0'*64)


if __name__=='__main__':unittest.main()
