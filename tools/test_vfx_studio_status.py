"""V2 package progress is fixed, never a test/node/AAA count."""
import copy
import unittest
try:
    from .vfx_authoring_status import status
except ImportError:
    from vfx_authoring_status import status


class StudioStatusTests(unittest.TestCase):
    def baseline(self):
        return dict(schema='solum.vfx-studio-work/v2',baseline_version=1,
                    total_packages=6,closed_packages=0,progress_percent=0,current='V01',
                    visual_status='NOT_RUN_V2',packages=[dict(id=f'V{i:02}',state='OPEN') for i in range(1,7)])

    def test_partial_work_never_increases_percentage(self):
        d=self.baseline();d['packages'][0].update(state='IN_PROGRESS',tests_passed=1000)
        self.assertEqual(status(d)['percent'],0)
        d['packages'][0].update(state='CLOSED',evidence='scope-map')
        d.update(closed_packages=1,progress_percent=16.67)
        self.assertEqual(status(d)['percent'],16.67)

    def test_missing_or_invented_baseline_rejects(self):
        d=self.baseline();d['packages'][-1]['id']='EXTRA'
        with self.assertRaisesRegex(ValueError,'FIXED_BASELINE'):status(d)
        d=self.baseline();d['progress_percent']=100
        with self.assertRaisesRegex(ValueError,'PROGRESS_MISMATCH'):status(d)

    def test_closed_without_evidence_rejects(self):
        d=copy.deepcopy(self.baseline());d['packages'][0]['state']='CLOSED'
        with self.assertRaisesRegex(ValueError,'WITHOUT_EVIDENCE'):status(d)
