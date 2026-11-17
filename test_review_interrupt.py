"""Interrupt requests a restart write, and never serves as remap handoff."""
import tempfile
import unittest
from unittest.mock import patch, Mock
from completion_1d import CompletionRecord,write_completion_record
from remap_snapshot_1d import resolve_remap_source,write_snapshot_after_run,snapshot_exists
from test_remap_snapshot_1d import _write_time_dir

class InterruptTests(unittest.TestCase):
    def test_stop_is_nonblocking_and_does_not_kill_before_write(self):
        from solver_runner import SolverRunner
        with tempfile.TemporaryDirectory() as root:
            runner=SolverRunner(root)
            runner._proc=Mock()
            runner._proc.poll.return_value=None
            with patch('solver_runner.terminate_process_tree') as kill:
                runner.stop()
                kill.assert_not_called()
            self.assertTrue(runner.keep_running)
            self.assertTrue(runner._stop_requested)

    def test_worker_requests_write_once_then_waits_before_termination(self):
        from solver_runner import SolverRunner
        with tempfile.TemporaryDirectory() as root:
            runner = SolverRunner(root)
            runner._proc = Mock()
            runner._proc.poll.return_value = None
            runner.stop()
            with patch('solver_runner.request_solver_write_and_stop', return_value=True) as write, \
                 patch('solver_runner.terminate_process_tree') as kill, \
                 patch('solver_runner.time.monotonic', side_effect=[100., 101., 111.]):
                runner._maybe_stop_after_manual_request()
                runner._maybe_stop_after_manual_request()
                write.assert_called_once_with(root, preserve_write_interval=True)
                kill.assert_not_called()
                runner._maybe_stop_after_manual_request()
                kill.assert_called_once_with(runner._proc)

    def test_resume_restores_stop_at_end_time(self):
        from execution_plan import build_execution_plan, ExecutionIntent
        with tempfile.TemporaryDirectory() as root:
            _write_time_dir(root, '0.1')
            plan = build_execution_plan(root, 1, ExecutionIntent.RESUME)
            self.assertIn('-entry stopAt -set endTime', plan.command)
            self.assertIn('-entry startFrom -set latestTime', plan.command)

    def test_manual_write_request_preserves_output_interval(self):
        from pathlib import Path
        from solver_runner import request_solver_write_and_stop
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'system/controlDict'
            path.parent.mkdir()
            path.write_text('stopAt endTime;\nwriteInterval 0.005;\n')
            self.assertTrue(request_solver_write_and_stop(root,preserve_write_interval=True))
            self.assertIn('writeInterval 0.005;',path.read_text())
            self.assertIn('stopAt writeNow;',path.read_text())

    def test_manual_checkpoint_is_not_a_remap_source(self):
        with tempfile.TemporaryDirectory() as root:
            _write_time_dir(root,'0.1')
            record=CompletionRecord(stop_reason='user_stopped',final_solver_time_s=.1)
            write_completion_record(root,record)
            result=resolve_remap_source(root)
            self.assertTrue(result.blocked)
            self.assertIn('manual',result.message.lower())
            write_snapshot_after_run(root,record,user_stopped=True)
            self.assertFalse(snapshot_exists(root))

if __name__=='__main__':unittest.main()
