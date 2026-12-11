import copy
import json
import os
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import ue_stage2_slash_material_source_contract as s


class Values(unittest.TestCase):
    def test_red_channel_diagonal_offset_game_time_and_unclamped_outputs(self):
        calls=[]
        def query(resource,uv,sampler):
            calls.append((resource,uv,sampler))
            if resource=='Slash':return (.6,9.,8.,7.)
            if resource=='T_curve_dirt':return (.8,0.,0.,0.)
            return (4. if len(calls)==1 else 2.,0.,0.,0.)
        r=s.evaluate(uv=(.2,.4),current_game_time=2.,particle_color=(1.,2.,3.,.9),
            dynamic_slots={0:(.25,3.,2.,0.)},compiled_mask=1,valid_mask=1,texture_query=query)
        self.assertAlmostEqual(calls[0][1][0],-1.2)
        self.assertEqual(calls[0][1][1],.4)
        self.assertAlmostEqual(r['slash_uv'][0],.3)
        self.assertEqual(r['slash_uv'][1],.5)
        self.assertEqual(r['emissive'],(.6,1.2,1.7999999999999998))
        self.assertAlmostEqual(r['opacity'],1.08)
        self.assertAlmostEqual(r['refraction'],1.27)
        self.assertEqual(r['coverage'],1.)

    def test_equal_boundary_is_eroded_and_mask_default_is_ones(self):
        def query(resource,uv,sampler):return (0.,1.,1.,1.) if resource=='T_curve_dirt' else (1.,1.,1.,1.)
        for masks,slots in (((0,0),{}),((1,1),{0:(1.,1.,1.,1.)})):
            r=s.evaluate(uv=(0.,0.),current_game_time=0.,particle_color=(1.,1.,1.,1.),
                dynamic_slots=slots,compiled_mask=masks[0],valid_mask=masks[1],texture_query=query)
            self.assertEqual(r['remap'],0.)
            self.assertEqual(r['opacity'],0.)


@unittest.skipUnless(os.getenv('SOLUM_STAGE2_LEDGER'),'source snapshot required')
class Saved(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runtime=Path('/root/.local/state/solum-codex/644af050bc09e8fe')
        cls.data=json.loads(Path(os.environ['SOLUM_STAGE2_LEDGER']).read_bytes())
        cls.index=json.loads(Path('/storage/emulated/0/Download/SOLUM_VFX_DONORS/editor_native_export_v1/run_repair_v1/index.json').read_bytes())
        cls.audit=json.loads((cls.runtime/'stage2_material_instance_chain_audit.json').read_bytes())
        cls.row,cls.hashes=s.inspect(cls.data,cls.runtime/'stage2_export_cache',cls.index,cls.runtime/'stage2_ue_source',cls.audit)

    def test_only_matching_material_and_version_changes(self):
        d=copy.deepcopy(self.data);s.publish(d,self.row,self.hashes)
        target='MATERIAL_CHAIN_OBJECT::'+s.PATH
        for k,r in self.data['stage2_active_dependency_worklist']['items'].items():
            for v,p in r['control']['version_proofs'].items():
                if k!=target or v!=s.VERSION:self.assertEqual(p,d['stage2_active_dependency_worklist']['items'][k]['control']['version_proofs'][v])
        rule=d['stage2_active_dependency_worklist']['items'][target]['control']['version_proofs'][s.VERSION]
        self.assertEqual(rule['ue_rule'],'PROVEN')

    def test_changed_graph_or_epoch_rejected(self):
        r=copy.deepcopy(self.row);r['material']['TwoSided']='False'
        with self.assertRaisesRegex(ValueError,'PUBLISH_GRAPH_CHANGED'):s.publish(self.data,r,self.hashes)
        d={'stage2_native_source_batch':{'ue_commit':'other'}}
        with self.assertRaisesRegex(ValueError,'SOURCE_VERSION_CHANGED'):
            s.inspect(d,self.runtime/'stage2_export_cache',self.index,self.runtime/'stage2_ue_source',self.audit)


if __name__=='__main__':unittest.main()
