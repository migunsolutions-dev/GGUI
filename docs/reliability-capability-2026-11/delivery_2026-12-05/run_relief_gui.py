"""Closed and opening relief cases through the 3D tab, then the history marker."""
import json
import os
import sys

os.environ.pop("QT_QPA_PLATFORM", None)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)

from PyQt5.QtWidgets import QApplication, QFileDialog

from inspect_final import _dialogs, _prepare
from inspect_followup import _solve, _wait
from validation.burst_panel import recorded_opening

OUT = os.path.dirname(os.path.abspath(__file__))


def _save(window, name: str) -> None:
    QFileDialog.getSaveFileName = lambda *args, **kwargs: (os.path.join(OUT, name), "")
    window._on_save_model_as()


def main() -> None:
    _dialogs()
    app = QApplication.instance() or QApplication([])
    window, tab = _prepare(app)
    tab.grp_relief.setChecked(True)
    tab.radio_relief_higher.setChecked(True)
    tab.rad_fixed_mesh.setChecked(True)
    tab.spin_relief_p.setValue(1.0e12)
    closed_status = _solve(app, window, tab)
    closed = getattr(window, "active_case_dir_3d", "")
    _save(window, "delivery_relief_closed.ggui.json")
    tab.spin_relief_p.setValue(2.0e5)
    open_status = _solve(app, window, tab)
    opened = getattr(window, "active_case_dir_3d", "")
    _save(window, "delivery_relief_open.ggui.json")
    history = window.tab_time_history
    history._run_cases["3d"] = opened or ""
    history.load_completed_case(opened or "")
    for series in history._imported:
        series.plotted = series.field == "p"
    window.tabs.setCurrentWidget(history)
    history._redraw_plot()
    _wait(app, 0.6)
    history.canvas.grab().save(os.path.join(OUT, "relief_history.png"))
    report = {
        "closed_status": closed_status,
        "closed_case": closed,
        "closed_opening": recorded_opening(closed) if closed else None,
        "open_status": open_status,
        "open_case": opened,
        "open_opening": recorded_opening(opened) if opened else None,
    }
    cache = os.path.join(opened or "", "ggui_relief_opening.json")
    if opened and os.path.isfile(cache):
        report["open_evidence"] = json.load(open(cache, encoding="utf-8"))
    path = os.path.join(OUT, "relief_gui_report.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print(json.dumps(report, indent=2), flush=True)
    window.close()


if __name__ == "__main__":
    main()
