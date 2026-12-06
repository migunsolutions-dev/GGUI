"""Unsolved blastFoam tutorials run through their own Allrun."""
import os
import tempfile
import unittest

from execution_plan import case_needs_tutorial_allrun, path_is_under, tutorial_allrun_cores


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


class TutorialAllrunTests(unittest.TestCase):
    def test_unsolved_blastfoam_case_uses_allrun(self):
        with tempfile.TemporaryDirectory() as root:
            _write(os.path.join(root, "Allrun"), "runApplication blockMesh\nrunApplication $(getApplication)\n")
            _write(os.path.join(root, "system", "controlDict"), "application blastFoam;\nendTime 0.0005;\n")
            self.assertTrue(case_needs_tutorial_allrun(root))
            self.assertEqual(tutorial_allrun_cores(root), 1)

    def test_parallel_allrun_uses_decompose_par_dict(self):
        with tempfile.TemporaryDirectory() as root:
            _write(os.path.join(root, "Allrun"), "runParallel $(getApplication)\n")
            _write(os.path.join(root, "system", "controlDict"), "application blastFoam;\n")
            _write(os.path.join(root, "system", "decomposeParDict"), "numberOfSubdomains 4;\n")
            self.assertEqual(tutorial_allrun_cores(root), 4)

    def test_saved_time_or_other_solver_is_not_an_allrun_launch(self):
        with tempfile.TemporaryDirectory() as root:
            _write(os.path.join(root, "Allrun"), "runApplication $(getApplication)\n")
            _write(os.path.join(root, "system", "controlDict"), "application blastFoam;\n")
            os.makedirs(os.path.join(root, "0.001"))
            self.assertFalse(case_needs_tutorial_allrun(root))
        with tempfile.TemporaryDirectory() as root:
            _write(os.path.join(root, "Allrun"), "runApplication $(getApplication)\n")
            _write(os.path.join(root, "system", "controlDict"), "application blastEulerFoam;\n")
            self.assertFalse(case_needs_tutorial_allrun(root))

    def test_work_child_is_under_the_case_root(self):
        self.assertTrue(path_is_under(r"C:\Work\batch\freeField", r"C:\Work"))
        self.assertFalse(path_is_under(r"C:\Work", r"C:\Work"))
        self.assertFalse(path_is_under(r"D:\other\freeField", r"C:\Work"))


if __name__ == "__main__":
    unittest.main()
