"""Score a saved 3D hemisphere resume without opening the GUI.

The criterion is the dictionary, the init log, and two solver invocations.
A live viewport refresh is a different claim and is not accepted here.
"""
from __future__ import annotations

import json
import os
import re
import sys

ROOT = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"
OUT = os.path.dirname(os.path.abspath(__file__))
VERIFY_REPORT = os.path.join(OUT, "stage2_hemi3d_verify.json")
RECORDED_CASE = os.path.join(ROOT, "Case_3D_20261205_111612")


def verify_case(case: str) -> dict:
    report = {"case": case, "exists": os.path.isdir(case)}
    if not report["exists"]:
        report["analysis_complete"] = False
        report["criterion_passed"] = False
        report["ok"] = False
        return report
    fields_path = os.path.join(case, "system", "setFieldsDict")
    if os.path.isfile(fields_path):
        with open(fields_path, encoding="utf-8") as handle:
            fields = handle.read()
    else:
        fields = ""
    report["selector"] = "hemisphericalMassToCell" in fields and "normal (0 0 1);" in fields
    report["spherical_selector"] = re.search(r"(?<!hemi)sphericalMassToCell", fields) is not None
    log_text = ""
    for name in ("log.setRefinedFields", "log.initialize"):
        path = os.path.join(case, name)
        if os.path.isfile(path):
            with open(path, encoding="utf-8", errors="replace") as handle:
                log_text += handle.read()
    warned = re.search(r"set mass is ([0-9.eE+-]+), ([0-9.eE+-]+)% different", log_text)
    selected = re.search(r"Selected (\d+) cells", log_text)
    volume_line = re.search(r"Set volume of cell: ([0-9.eE+-]+)", log_text)
    if warned:
        report["solver_set_mass_kg"] = float(warned.group(1))
    elif volume_line:
        report["solver_set_volume_m3"] = float(volume_line.group(1))
        report["solver_set_mass_kg"] = 1630.0 * float(volume_line.group(1))
    if selected:
        report["solver_selected_cells"] = int(selected.group(1))
    blast_path = os.path.join(case, "log.blastFoam")
    if os.path.isfile(blast_path):
        with open(blast_path, encoding="utf-8", errors="replace") as handle:
            blast = handle.read()
    else:
        blast = ""
    report["foam_fatal"] = "FOAM FATAL" in blast
    report["solver_invocations"] = blast.count("Exec   : blastFoam")
    report["mesh_open_times"] = re.findall(r"Create mesh for time = ([^\n\r]+)", blast)
    opened = []
    for token in report["mesh_open_times"]:
        try:
            opened.append(float(token))
        except ValueError:
            opened.append(None)
    times = []
    for name in os.listdir(case):
        try:
            value = float(name)
        except ValueError:
            continue
        if value > 0 and os.path.isdir(os.path.join(case, name)):
            times.append(value)
    times.sort()
    report["latest_time_s"] = times[-1] if times else None
    report["saved_time_count"] = len(times)
    resumed = False
    if len(opened) >= 2 and opened[0] == 0.0 and opened[1] not in (None, 0.0):
        resumed = any(abs(value - opened[1]) <= 1.0e-12 for value in times)
        if resumed and times:
            resumed = times[-1] > opened[1] + 1.0e-12
    report["resumed_past_saved_time"] = resumed
    cells = report.get("solver_selected_cells")
    mass = report.get("solver_set_mass_kg")
    report["analysis_complete"] = bool(
        report["exists"] and os.path.isfile(fields_path) and os.path.isfile(blast_path)
    )
    report["criterion_passed"] = bool(
        report["analysis_complete"]
        and report["selector"]
        and report["spherical_selector"] is False
        and cells is not None
        and cells >= 200
        and mass is not None
        and abs(mass - 1.0) <= 0.06
        and not report["foam_fatal"]
        and report["solver_invocations"] >= 2
        and resumed
    )
    report["viewport_refresh_checked"] = False
    report["ok"] = report["criterion_passed"]
    return report


def main() -> int:
    case = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else RECORDED_CASE
    if "--report" in sys.argv:
        destination = sys.argv[sys.argv.index("--report") + 1]
    else:
        destination = VERIFY_REPORT
    report = verify_case(case)
    with open(destination, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print(json.dumps(report, indent=2), flush=True)
    return 0 if report.get("criterion_passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
