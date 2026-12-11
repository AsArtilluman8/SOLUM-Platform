import copy
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import ue_stage2_radial_material_source_contract as r


class Values(unittest.TestCase):
    def test_selected_distance_preview_not_angle_and_not_clamped(self):
        self.assertEqual(r.distance_reference((.5, .5)), 0.)
        self.assertEqual(r.distance_reference((1.5, .5)), 2.)
        self.assertEqual(r.distance_reference((.5, 0.)), 1.)

    def test_red_mask_normal_dynamic_and_fractional_row(self):
        queries = []
        def query(uv):
            queries.append(uv)
            return (2., .1, .2, .3)
        out = r.evaluate(uv=(.5, 0.), particle_color=(1., 2., 3., .5),
            refraction_parameter=(.1, .2, .3, 4.), dynamic_slots={0: (3., 0., 0., 0.)},
            compiled_mask=1, valid_mask=1, resolved_atlas_row=2.5, atlas_height=8., atlas_query=query)
        self.assertEqual(queries, [(1., .375)])
        self.assertEqual(out['emissive'], (2., 4., 6.))
        self.assertEqual(out['opacity'], 1.)
        self.assertEqual(out['normal'], (.1, .2, .3))
        self.assertAlmostEqual(out['refraction'], 1.6)

    def test_missing_dynamic_uses_default_not_zero(self):
        out = r.evaluate(uv=(.5, .5), particle_color=(1., 1., 1., 1.),
            refraction_parameter=(0., 0., 0., 2.), dynamic_slots={}, compiled_mask=0,
            valid_mask=0, resolved_atlas_row=0., atlas_height=16., atlas_query=lambda uv: (1., 0., 0., 0.))
        self.assertAlmostEqual(out['refraction'], 1.1)


@unittest.skipUnless(os.getenv('SOLUM_STAGE2_LEDGER'), 'source snapshot required')
class Saved(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runtime = Path('/root/.local/state/solum-codex/644af050bc09e8fe')
        cls.data = json.loads(Path(os.environ['SOLUM_STAGE2_LEDGER']).read_bytes())
        cls.index = json.loads(Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/editor_native_export_v1/run_repair_v1/index.json').read_bytes())
        cls.audit = json.loads((cls.runtime / 'stage2_material_instance_chain_audit.json').read_bytes())
        cls.rows, cls.hashes = r.inspect(cls.data, cls.runtime / 'stage2_export_cache', cls.index,
                                       cls.runtime / 'stage2_ue_source', cls.audit)

    def test_only_matching_graph_changes_no_renderer_claim(self):
        d = copy.deepcopy(self.data)
        r.publish(d, self.rows, self.hashes)
        key = 'MATERIAL_CHAIN_OBJECT::' + r.PATH
        for k, item in self.data['stage2_active_dependency_worklist']['items'].items():
            if k != key:
                self.assertEqual(item, d['stage2_active_dependency_worklist']['items'][k])
        proof = d['stage2_active_dependency_worklist']['items'][key]['control']['version_proofs'][r.VERSION]
        self.assertEqual(proof['ue_rule'], 'PROVEN')

    def test_modified_output_or_source_epoch_rejected(self):
        rows = copy.deepcopy(self.rows)
        rows[r.PATH]['outputs']['Refraction'] = '()'
        with self.assertRaisesRegex(ValueError, 'PUBLISH_GRAPH_CHANGED'):
            r.publish(self.data, rows, self.hashes)
        bad = {'stage2_native_source_batch': {'ue_commit': 'other'}}
        with self.assertRaisesRegex(ValueError, 'SOURCE_VERSION_CHANGED'):
            r.inspect(bad, self.runtime / 'stage2_export_cache', self.index,
                      self.runtime / 'stage2_ue_source', self.audit)


if __name__ == '__main__':
    unittest.main()
