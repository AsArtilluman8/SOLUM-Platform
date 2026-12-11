import copy
import unittest
try:
    from .vfx_authoring_status import status
except ImportError:
    from vfx_authoring_status import status


class StatusTests(unittest.TestCase):
    def setUp(self):
        self.doc = dict(schema='solum.vfx-authoring-work/v1', baseline_version=1,
            total_packages=2, closed_packages=1, progress_percent=50., current='B',
            runtime_visual_status='NOT_RUN', packages=[
                dict(id='A', state='CLOSED', evidence='Owner map recorded'),
                dict(id='B', state='IN_PROGRESS', tests_passed=1000)])

    def test_partial_and_test_counts_do_not_increase_progress(self):
        self.assertEqual(status(self.doc)['percent'], 50.)

    def test_invented_progress_rejected(self):
        self.doc['progress_percent'] = 99
        with self.assertRaisesRegex(ValueError, 'PROGRESS_MISMATCH'):status(self.doc)

    def test_duplicate_baseline_or_missing_evidence_rejected(self):
        for change in ('duplicate', 'evidence', 'count'):
            doc = copy.deepcopy(self.doc)
            if change == 'duplicate':doc['packages'][1]['id'] = 'A'
            elif change == 'evidence':doc['packages'][0].pop('evidence')
            else:doc['total_packages'] = 3
            with self.assertRaises(ValueError):status(doc)


if __name__ == '__main__':unittest.main()
