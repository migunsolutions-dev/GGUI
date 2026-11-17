import os
import subprocess

from wsl_runtime import build_case_command_argv

CASE = r"//wsl$/Ubuntu-20.04/home/naor/OpenFOAM/naor-9/run/Work/Case_1D_valRemap_20261113_152937"


def main() -> int:
    argv, mapped, safe = build_case_command_argv(
        CASE,
        "postProcess -func writeCellCentres -time '0:'",
        openfoam_bashrc="/opt/openfoam9/etc/bashrc",
    )
    print("mapped", mapped, "safe", safe, flush=True)
    result = subprocess.run(argv, capture_output=True, text=True)
    print("rc", result.returncode, flush=True)
    if result.stdout:
        print(result.stdout[-2000:], flush=True)
    if result.stderr:
        print(result.stderr[-2000:], flush=True)
    for label in ("0", "0.000108896"):
        path = os.path.join(CASE, label, "C")
        print(label, "C", os.path.isfile(path), flush=True)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
