"""The 1D Initialize path must import and must not abort the GUI process."""
from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest import mock

from models import SOURCE_MODEL_IG, SOURCE_MODEL_JWL
from preparation_service_1d import prepare_native_1d_case
from wsl_runtime import WslCancelToken, WslRunResult


def _ok(command: str) -> WslRunResult:
    return WslRunResult(ok=True, exit_code=0, safe_command=command)


class PrepareNative1DTests(unittest.TestCase):
    def test_handler_import_is_present(self):
        import preparation_service_1d

        self.assertIs(preparation_service_1d.prepare_native_1d_case, prepare_native_1d_case)

    def _run(self, source_model: str):
        inputs = SimpleNamespace(source_model=source_model)
        token = WslCancelToken()
        notes = []
        with mock.patch("preparation_service_1d.SimulationService") as service_cls, mock.patch(
            "preparation_service_1d.run_wsl_command",
            side_effect=lambda case, command, **kwargs: _ok(command),
        ) as run:
            service_cls.return_value.make_case_name.return_value = "Case_1D_stamp"
            service_cls.return_value.generate_case.return_value = r"C:\work\Case_1D_stamp"
            result = prepare_native_1d_case(inputs, r"C:\work", "/opt/openfoam9/etc/bashrc", token, notes.append)
        return result, notes, run

    def test_jwl_case_uses_alpha_check_and_returns_the_case(self):
        result, notes, run = self._run(SOURCE_MODEL_JWL)
        self.assertTrue(result.ok)
        self.assertEqual(result.payload["case_dir"], r"C:\work\Case_1D_stamp")
        self.assertIs(result.payload["inputs"].source_model, SOURCE_MODEL_JWL)
        commands = [call.args[1] for call in run.call_args_list]
        self.assertEqual(notes, ["Generating 1D case", "Mesh", "Initial fields", "Source-cell check"])
        self.assertIn("blockMesh", commands[0])
        self.assertIn("setFields", commands[1])
        self.assertIn("check_alpha_c4.sh", commands[2])
        self.assertNotIn("check_ig_source.sh", commands[2])

    def test_ideal_gas_case_uses_the_burst_check(self):
        result, _notes, run = self._run(SOURCE_MODEL_IG)
        self.assertTrue(result.ok)
        self.assertIn("check_ig_source.sh", run.call_args_list[2].args[1])

    def test_cancelled_before_start_does_not_generate(self):
        token = WslCancelToken()
        token.cancel()
        with mock.patch("preparation_service_1d.SimulationService") as service_cls:
            result = prepare_native_1d_case(
                SimpleNamespace(source_model=SOURCE_MODEL_JWL),
                r"C:\work",
                "/opt/openfoam9/etc/bashrc",
                token,
                lambda _note: None,
            )
        self.assertTrue(result.cancelled)
        service_cls.assert_not_called()


if __name__ == "__main__":
    unittest.main()
