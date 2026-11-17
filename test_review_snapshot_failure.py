import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from completion_1d import CompletionRecord,write_completion_record,read_completion_record
from solver_runner import SolverRunner


class SnapshotFailureTests(unittest.TestCase):
    def test_snapshot_io_failure_preserves_solver_completion(self):
        with tempfile.TemporaryDirectory() as root:
            record=CompletionRecord(mode='reflect',right_boundary='Reflect',stop_reason='end_time_reached',return_code=0,final_solver_time_s=.1)
            write_completion_record(root,record)
            runner=SolverRunner(root)
            with patch('solver_runner.write_snapshot_after_run',side_effect=OSError('disk full')):
                message=runner._capture_final_snapshot(record)
            self.assertIn('snapshot capture failed',message)
            self.assertIn('disk full',runner.snapshot_error)
            after=read_completion_record(root)
            self.assertEqual(after.stop_reason,'end_time_reached')
            self.assertEqual(after.return_code,0)
            status=json.loads((Path(root)/'ggui_snapshot_status.json').read_text())
            self.assertEqual(status['status'],'failed')

    def test_successful_recheck_clears_old_warning(self):
        with tempfile.TemporaryDirectory() as root:
            runner=SolverRunner(root);runner.snapshot_error='previous failure'
            with patch('solver_runner.write_snapshot_after_run',return_value='Remap snapshot written'):
                runner._capture_final_snapshot(CompletionRecord())
            self.assertEqual(runner.snapshot_error,'')
            self.assertEqual(json.loads((Path(root)/'ggui_snapshot_status.json').read_text())['status'],'checked')

if __name__=='__main__':unittest.main()
