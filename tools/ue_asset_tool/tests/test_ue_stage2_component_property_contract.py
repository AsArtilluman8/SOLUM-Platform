"""Selected ComponentRenderer property source gate; no host execution claim."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import ue_stage2_renderer_policy_contract as subject


class RuleTests(unittest.TestCase):
    def test_position_is_not_scale_and_skip_is_not_zero(self):
        rule=subject.component_property_rule([])
        self.assertIn("not writes zero",rule["branch"])
        self.assertIn("ConvertSimulationPositionToWorld",rule["space"])
        self.assertIn("before Activate",rule["ordering"])
        self.assertIn("resolved source types",rule["defaults_overrides"])
        self.assertIn("not portable type IDs",rule["inputs"])


@unittest.skipUnless(os.getenv("SOLUM_STAGE2_LEDGER") and os.getenv("SOLUM_STAGE2_SOURCE_CACHE_ROOT"),"saved inputs required")
class SavedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path=Path(os.environ['SOLUM_STAGE2_LEDGER']);cls.raw=cls.path.read_bytes()
        cls.data=json.loads(cls.raw);cls.cache=Path(os.environ['SOLUM_STAGE2_SOURCE_CACHE_ROOT'])
        cls.key,cls.consumers=subject.component_property_consumers(cls.data)
        # Only the selected binding consumers/proof row: no repeated full ledger clones.
        cls.fixture={'effects':[], 'stage2_active_dependency_worklist':{'items':{
            cls.key:copy.deepcopy(cls.data['stage2_active_dependency_worklist']['items'][cls.key])}}}
        paths={c['renderer'] for c in cls.consumers}
        for e in cls.data['effects']:
            emitters=[{'enabled':m['enabled'],'renderers':[copy.deepcopy(r) for r in m['renderers'] if r['path'] in paths]}
                      for m in e['emitters'] if any(r['path'] in paths for r in m['renderers'])]
            if emitters:cls.fixture['effects'].append({'asset_path':e['asset_path'],'saved_engine':e['saved_engine'],'emitters':emitters})

    def test_exact_four_consumers_and_versioned_publication(self):
        data=copy.deepcopy(self.fixture)
        rows=subject.publish_component_property_bundle(data,self.cache)
        self.assertEqual(len(rows[0]['consumers']),4)
        self.assertEqual(len({c['effect'] for c in rows[0]['consumers']}),3)
        self.assertTrue(subject.version_rule_proven(data['stage2_active_dependency_worklist']['items'][self.key]['control']['version_proofs'][subject.VERSION]))
        self.assertEqual(self.path.read_bytes(),self.raw)
        again=subject.publish_component_property_bundle(data,self.cache)
        self.assertEqual(rows,again)

    def test_changed_attribute_property_type_or_order_fails_closed(self):
        original=self.consumers[0]['value']
        for altered in (original.replace('Particles.Position','Particles.Velocity'),
                        original.replace('RelativeLocation','WorldLocation'),
                        original.replace('RegisteredTypeIndex=81','RegisteredTypeIndex=78'),
                        original.replace('RelativeScale3D','RelativeLocation'),
                        original.replace('CoreUObject.Vector','CoreUObject.Vector3f')):
            data=copy.deepcopy(self.fixture)
            target=next(r for e in data['effects'] for m in e['emitters'] for r in m['renderers'] if r['path']==self.consumers[0]['renderer'])
            target['source_properties']['PropertyBindings']=altered
            with self.assertRaisesRegex(ValueError,'SAVED_BINDING_CHANGED'):subject.component_property_consumers(data)

    def test_wrong_native_source_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises((ValueError,FileNotFoundError)):
                subject.publish_component_property_bundle(self.data,Path(directory))


if __name__=='__main__':unittest.main()
