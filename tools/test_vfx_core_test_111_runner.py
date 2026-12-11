"""Small deterministic harness regressions;not VFX/runtime acceptance."""
import signal
import unittest

from vfx_core_test_111 import call_test_method_bounded,functional_findings,SOURCE_PROFILE_MISMATCHES


class WatchdogContractTests(unittest.TestCase):
    def test_source_mapping_errors_remain_open_without_false_engine_obligation(self):
        cases=[dict(id=name,status='REQUIRED_PROFILE_REJECTED',reason='retained fail-closed hook')
               for name in SOURCE_PROFILE_MISMATCHES]
        findings=functional_findings({'java_public_profiles':{'cases':cases}})
        self.assertEqual(len(findings),3)
        self.assertTrue(all(f['REASON_CODE']=='SOURCE_REQUIREMENT_PROFILE_MISMATCH_REQUIRES_REPLACEMENT'
                            and f['whole_group_credit']==0 for f in findings))
        self.assertTrue(all(f['OWNER'].startswith('tools/') for f in findings))

    def test_normal_return_disarms_before_framework_recording(self):
        result=call_test_method_bounded(lambda method:method(),lambda:23,30)
        self.assertEqual(result,23)
        self.assertEqual(signal.alarm(0),0)

    def test_body_exception_disarms_before_framework_recording(self):
        def fail():raise AssertionError('original assertion remains an error')
        with self.assertRaisesRegex(AssertionError,'original assertion'):
            call_test_method_bounded(lambda method:method(),fail,30)
        self.assertEqual(signal.alarm(0),0)

    def test_timeout_is_attributed_and_independent_sibling_runs(self):
        class ControlledBudget(Exception):pass
        class Cases(unittest.TestCase):
            def test_1_timeout(self):signal.raise_signal(signal.SIGALRM)
            def test_2_sibling(self):self.assertTrue(True)
        class RecordingResult(unittest.TestResult):
            def __init__(self):super().__init__();self.pending_at_record=[]
            def addSuccess(self,test):
                self.pending_at_record.append(signal.alarm(0));super().addSuccess(test)
            def addError(self,test,error):
                self.pending_at_record.append(signal.alarm(0));super().addError(test,error)
        def deadline(*_):raise ControlledBudget('controlled watchdog')
        old=signal.signal(signal.SIGALRM,deadline)
        try:
            cases=[Cases(name)for name in unittest.defaultTestLoader.getTestCaseNames(Cases)]
            for case in cases:
                def bounded(method,original=case._callTestMethod):
                    return call_test_method_bounded(original,method,30)
                case._callTestMethod=bounded
            result=RecordingResult();unittest.TestSuite(cases).run(result)
            self.assertEqual(result.testsRun,2)
            self.assertEqual(len(result.errors),1)
            self.assertEqual(result.failures,[])
            self.assertIn('ControlledBudget: controlled watchdog',result.errors[0][1])
            self.assertEqual(result.pending_at_record,[0,0])
            self.assertEqual(signal.alarm(0),0)
        finally:signal.alarm(0);signal.signal(signal.SIGALRM,old)


if __name__=='__main__':unittest.main()
