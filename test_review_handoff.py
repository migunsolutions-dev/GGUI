import tempfile
import unittest
from unittest.mock import patch
from completion_1d import CompletionRecord,write_completion_record,read_completion_record,finalize_completion_record,wave_radius_stop_is_success
from test_completion_1d import _write_probe

class HandoffTests(unittest.TestCase):
    def test_end_time_cannot_be_reclassified_from_arrival_history(self):
        with tempfile.TemporaryDirectory() as root:
            write_completion_record(root,CompletionRecord(wave_radius_reached=True,detected_arrival_time_s=.1,remap_for_2d=True))
            record=finalize_completion_record(root,return_code=0,user_stopped=False,final_solver_time_s=.2,reached_end_time=True)
            self.assertFalse(wave_radius_stop_is_success(record))

    def test_handoff_requires_live_accepted_stop_request(self):
        with tempfile.TemporaryDirectory() as root:
            write_completion_record(root,CompletionRecord(wave_radius_reached=True,detected_arrival_time_s=.1,remap_for_2d=True))
            record=finalize_completion_record(root,return_code=0,user_stopped=False,final_solver_time_s=.11,reached_end_time=False)
            self.assertFalse(wave_radius_stop_is_success(record))

    def test_live_success_and_forced_stop_have_distinct_outcomes(self):
        from completion_1d import reset_completion_for_new_run
        for accepted,forced,code,expected in [(True,False,0,True),(False,False,0,False),(True,True,0,False),(True,False,1,False)]:
            with self.subTest(accepted=accepted,forced=forced,code=code),tempfile.TemporaryDirectory() as root:
                write_completion_record(root,CompletionRecord(wave_radius_reached=True,detected_arrival_time_s=.1,remap_for_2d=True,watchdog_write_requested=accepted,watchdog_forced_stop=forced))
                record=finalize_completion_record(root,return_code=code,user_stopped=False,final_solver_time_s=.11,reached_end_time=False)
                self.assertEqual(wave_radius_stop_is_success(record),expected)
                reset_completion_for_new_run(root)
                reset=read_completion_record(root)
                self.assertFalse(reset.watchdog_write_requested)
                self.assertFalse(reset.watchdog_forced_stop)

    def test_remap_selection_blocks_unverified_handoff_even_with_saved_fields(self):
        from test_review_restart import checkpoint
        from remap_snapshot_1d import resolve_remap_source
        with tempfile.TemporaryDirectory() as root:
            checkpoint(root)
            write_completion_record(root,CompletionRecord(stop_reason='wave_radius_reached',wave_radius_reached=True,detected_arrival_time_s=.1,final_solver_time_s=.1,remap_for_2d=True,return_code=0))
            self.assertTrue(resolve_remap_source(root).blocked)

    def test_watchdog_observes_crossing_in_middle_of_chunk(self):
        from solver_runner import SolverRunner
        with tempfile.TemporaryDirectory() as root:
            write_completion_record(root,CompletionRecord(requested_stop_radius_m=.8))
            _write_probe(root,fo_name='watchdog_probe',location='.8 0 0',samples=[(.0,101325),(.1,120000),(.2,101325)])
            runner=SolverRunner(root)
            with patch('solver_runner.request_solver_write_and_stop',return_value=True) as stop:
                runner._check_watchdog_trigger(root)
                stop.assert_called_once_with(root)
            record=read_completion_record(root)
            self.assertEqual(record.detected_arrival_time_s,.1)

if __name__=='__main__':unittest.main()
