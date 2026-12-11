import importlib.util
from pathlib import Path
import sys
import unittest

SCRIPTS=Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0,str(SCRIPTS))
import ue_runtime_owner_resources as resources


class OwnerResourceTests(unittest.TestCase):
    def test_selected_resource_inputs_are_readonly_and_bounded(self):
        source,receipt=resources.bundle(True)
        compile(source,'selected-owner-resource-inputs','exec')
        self.assertTrue(1<=len(receipt['owner_mesh_identities'])<=16)
        self.assertIn('GetBounds()',source)
        self.assertIn('Good64x64TilingNoiseHighFreq',source)
        self.assertIn('owner_mesh_bounds.json',source)
        self.assertNotIn('SavePackage',resources.RESOURCE_INPUT_EDITOR)
        self.assertNotIn('capture_owner_runtime(',resources.RESOURCE_INPUT_EDITOR)

    def test_source_resource_bundle_is_bounded_readonly_and_not_particle_recapture(self):
        source,receipt=resources.bundle()
        compile(source,'owner-resource-test','exec')
        self.assertEqual(len(receipt['functions']),3)
        self.assertEqual(len(set(receipt['functions'])),3)
        self.assertIn('Engine/StaticMesh.h',resources.CPP)
        self.assertNotIn('M->WaitUntilAsyncPropertyReleased(',resources.CPP)
        self.assertIn('FStaticMeshRenderData* D=M->GetRenderData();',resources.CPP)
        self.assertIn('GetArrayView()',resources.CPP)
        self.assertIn('GetIndexDataSize()',resources.CPP)
        self.assertIn('N>65535',resources.CPP)
        self.assertIn('Indices[I]>=N',resources.CPP)
        self.assertNotIn('SavePackage',resources.CPP)
        self.assertNotIn('capture_runtime(',resources.EDITOR)
        self.assertNotIn('capture_owner_runtime(',resources.EDITOR)
        self.assertNotIn('compile_material',resources.EDITOR)
        self.assertIn("if index['counts']['roots'] != 4:",source)
        self.assertIn('SOLUM_UE_ENGINE_ROOT=str(engine)',source)
        self.assertIn("'CURRENT_SOURCE_CONFIG_REQUIRED'",Path(SCRIPTS.parents[1]/'device_reality_lab/stage_recorded_vfx_materials.py').read_text())
        self.assertEqual(receipt['source_capture'],'illuman8/solum-source-owner-synchronized-capture/1')
