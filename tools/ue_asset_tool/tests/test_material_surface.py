import unittest
from pathlib import Path
from ueassettool.material_surface import compose_surface_function
from ueassettool.errors import UEAssetError


class SurfaceMaterialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template = Path('_work/filament_v1714_patchcheck/libs/gltfio/materials/base.mat.in').read_text()

    def kernel(self):
        return dict(status='LOWERED_HOST_ONLY', shader_stage='fragment', source_engine='5.1.1',
                    outputs={'EmissiveColor':['vec3(1.0)',3], 'Opacity':['0.5',1]},
                    required_inputs=[], resources=[], glsl_body='', input_sha256='fixture')

    def test_preserves_pbr_and_alpha(self):
        shader=compose_surface_function(self.template,self.kernel())['shader']
        self.assertIn('material.emissive.rgb +=',shader)
        self.assertIn('vfxSurfaceWeight > 0.0',shader)
        for channel in ('baseColorMap','metallicRoughnessMap','normalMap','occlusionMap','clearCoatMap'):
            self.assertIn(channel,shader)
        self.assertIn('material.baseColor',shader)
        self.assertIn('clamp(0.5,0.0,1.0)',shader)

    def test_explicit_unused_slots_only(self):
        result=compose_surface_function(self.template,self.kernel(),absent_base_textures=('emissiveMap','clearCoatNormalMap'))
        self.assertEqual(result['required_absent_material_features'],['hasEmissiveTexture','hasClearCoatNormalTexture'])
        self.assertNotIn('name : emissiveMap',result['shader'])
        self.assertIn('name : clearCoatMap',result['shader'])
        with self.assertRaises(UEAssetError):
            compose_surface_function(self.template,self.kernel(),absent_base_textures=('normalMap',))

    def test_unknown_domain_rejected(self):
        kernel=self.kernel();kernel['required_inputs']=['sceneDepth']
        with self.assertRaises(UEAssetError):compose_surface_function(self.template,kernel)

    def test_vertex_motion_rejected(self):
        kernel=self.kernel();kernel['vertex_kernel']={'unresolved':True}
        with self.assertRaises(UEAssetError):compose_surface_function(self.template,kernel)


if __name__=='__main__': unittest.main()
