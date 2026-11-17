import tempfile
import unittest
from pathlib import Path
import numpy as np
from test_remap_snapshot_1d import _write_time_dir,_write_scalar
from restart_state import verify_selected_restart,RestartStateError


def checkpoint(root,label='0.1'):
    _write_time_dir(str(root),label)
    path=Path(root)/label
    (Path(root)/'constant').mkdir(exist_ok=True)
    (Path(root)/'constant/phaseProperties').write_text('phases (c4 air); c4 { type detonating; equationOfState JWL; }')
    _write_scalar(str(path/'lambda.c4'),'lambda.c4',np.full(8,.5))
    (path/'uniform').mkdir(exist_ok=True)
    (path/'uniform/detonationPoints.c4').write_text('FoamFile { format ascii; object detonationPoints.c4; }\n1 ((0 0 0) 1 0 .01)')
    return path


class RestartTests(unittest.TestCase):
    def test_launch_plan_cannot_reset_advanced_case_without_checkpoint(self):
        from execution_plan import build_execution_plan,ExecutionIntent,ExecutionPreparationError
        with tempfile.TemporaryDirectory() as root:
            (Path(root)/'log.blastFoam').write_text('Time = 0.01\n')
            with self.assertRaisesRegex(ExecutionPreparationError,'already advanced'):
                build_execution_plan(root,1,ExecutionIntent.INITIALIZED_SOLVER_RUN)

    def test_verified_plan_rejects_missing_reaction_state(self):
        from execution_plan import build_execution_plan,ExecutionIntent,ExecutionPreparationError
        with tempfile.TemporaryDirectory() as root:
            (checkpoint(root)/'lambda.c4').unlink()
            with self.assertRaisesRegex(ExecutionPreparationError,'lambda.c4'):
                build_execution_plan(root,1,ExecutionIntent.RESUME,verify_restart=True)

    def test_complete_checkpoint_accepted(self):
        with tempfile.TemporaryDirectory() as root:
            saved=checkpoint(root)
            self.assertEqual(verify_selected_restart(root,1,.1),(str(saved),))

    def test_missing_reaction_state_cannot_reset_to_zero(self):
        for field in ('lambda.c4','uniform/detonationPoints.c4','rho.air','U'):
            with self.subTest(field=field),tempfile.TemporaryDirectory() as root:
                (checkpoint(root)/field).unlink()
                with self.assertRaisesRegex(RestartStateError, field.split("/")[-1]):verify_selected_restart(root,1,.1)

    def test_corrupt_latest_does_not_use_older_complete_checkpoint(self):
        with tempfile.TemporaryDirectory() as root:
            checkpoint(root,'0.1');saved=checkpoint(root,'0.2')
            (saved/'p').write_text('FoamFile { format ascii; object p; } internalField uniform 100000; boundaryField {')
            with self.assertRaises(RestartStateError):verify_selected_restart(root,1,.2)

    def test_incomplete_parallel_rank_blocks_resume(self):
        with tempfile.TemporaryDirectory() as root:
            checkpoint(root)
            for rank in (0,1):checkpoint(Path(root)/f'processor{rank}')
            (Path(root)/'processor1/0.1/lambda.c4').unlink()
            with self.assertRaises(RestartStateError):verify_selected_restart(root,2,.1)

    def test_duplicate_numeric_time_labels_are_ambiguous(self):
        with tempfile.TemporaryDirectory() as root:
            checkpoint(root,'0.1');checkpoint(root,'1e-1')
            with self.assertRaises(RestartStateError):verify_selected_restart(root,1,.1)

if __name__=='__main__':unittest.main()
