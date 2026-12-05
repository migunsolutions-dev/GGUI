"""Reuse the completed AMR case from Run Plan, then render its written field."""
import json
import os
import sys

os.environ.pop("QT_QPA_PLATFORM", None)
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from PyQt5.QtWidgets import QApplication, QFileDialog

from inspect_delivery import _shot
from inspect_final import _click, _dialogs, _prepare, _wait_rows
from run_plan import case_identity, case_supports_row, measure_case, requested_record

CASE = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_3D_20261205_204635"
OUT = HERE


def _diff(left, right) -> dict:
    keys = sorted(set(left) | set(right))
    found = {}
    for key in keys:
        if left.get(key) != right.get(key):
            found[key] = {"requested": left.get(key), "measured": right.get(key)}
    return found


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
    row = plan.plan.rows[0]
    row.case_dir = CASE
    row.status = "completed"
    row.result_fingerprint = ""
    identity = case_identity(CASE)
    supports = case_supports_row(CASE, plan.plan, row)
    report = {"identity": identity, "supports": supports, "case": CASE}
    if not supports:
        report["diff"] = _diff(requested_record(plan.plan, row), measure_case(CASE) or {})
        print(json.dumps(report, indent=2), flush=True)
        window.close()
        return
    before = set(os.listdir(os.path.dirname(CASE)))
    _click(plan, "Run selected")
    rows = _wait_rows(app, plan, 180)
    after = set(os.listdir(os.path.dirname(CASE)))
    report["rows"] = rows
    report["new_cases"] = sorted(after - before)
    path = os.path.join(OUT, "delivery_amr.ggui.json")
    QFileDialog.getSaveFileName = lambda *args, **kwargs: (path, "")
    window._on_save_model_as()
    window.tabs.setCurrentWidget(window.tab_3d)
    app.processEvents()
    viewer = window.tab_3d.viewer
    viewer.surface_loads_active = False
    viewer.load_case(CASE, charge_center=(0.04, 0.04, 0.04), cell_size=0.005)
    viewer.is_simulating = True
    viewer._last_refresh_time = None
    viewer._first_load = True
    viewer.refresh_view()
    for _ in range(30):
        app.processEvents()
    report["field"] = _shot(viewer._plotter, os.path.join(OUT, "amr_field.png"))
    out = os.path.join(OUT, "amr_reuse_report.json")
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print(json.dumps(report, indent=2), flush=True)
    window.close()


if __name__ == "__main__":
    main()
