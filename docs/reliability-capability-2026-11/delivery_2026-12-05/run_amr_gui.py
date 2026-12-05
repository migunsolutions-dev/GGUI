"""One short 3D AMR row through the Run Plan tab."""
import json
import os
import sys

os.environ.pop("QT_QPA_PLATFORM", None)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)

from PyQt5.QtWidgets import QApplication, QMessageBox

from inspect_final import _click, _dialogs, _prepare, _wait_rows
from validation.probes import merged_probe_history

OUT = os.path.dirname(os.path.abspath(__file__))


def main() -> None:
    _dialogs()
    app = QApplication.instance() or QApplication([])
    window, tab = _prepare(app)
    tab.grp_relief.setChecked(False)
    tab.rad_dyn_mesh.setChecked(True)
    plan = window.tab_run_plan
    window.tabs.setCurrentWidget(plan)
    plan.stage.setCurrentText("3D")
    app.processEvents()
    _click(plan, "Use current stage setup")
    plan.add_resolution()
    plan.table.item(0, 2).setText("AMR")
    plan.table.item(0, 4).setText("1")
    plan.table.item(0, 0).setCheckState(2)
    _click(plan, "Run selected")
    rows = _wait_rows(app, plan, 700)
    print("ROWS", json.dumps(rows), flush=True)
    case = rows[0]["case"] if rows else ""
    report = {"rows": rows}
    if case:
        fields = os.path.join(case, "system", "setFieldsDict")
        dynamic = os.path.join(case, "constant", "dynamicMeshDict")
        control = os.path.join(case, "system", "controlDict")
        report["setfields_buffer"] = "nBufferLayers 3" in open(fields, encoding="utf-8").read()
        report["probes_in_control"] = "probes3d" in open(control, encoding="utf-8").read()
        report["fieldminmax"] = "fieldMinMax" in open(control, encoding="utf-8").read()
        report["surfaces"] = "cuttingPlane" in open(control, encoding="utf-8").read()
        log = open(os.path.join(case, "log.blastFoam"), encoding="utf-8", errors="replace").read()
        report["ended"] = "\nEnd\n" in log or log.rstrip().endswith("End")
        report["unrefined"] = "Unrefined from" in log
        report["fatal"] = "FOAM FATAL" in log or "Floating point" in log
        try:
            locations, times, columns = merged_probe_history(case, "probes3d", "p")
            report["probe_locations"] = locations
            report["probe_samples"] = len(times)
            report["probe_last"] = columns[0][-1] if columns and columns[0] else None
        except Exception as exc:
            report["probe_error"] = repr(exc)
    path = os.path.join(OUT, "amr_gui_report.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print(json.dumps(report, indent=2), flush=True)
    window.close()


if __name__ == "__main__":
    main()
