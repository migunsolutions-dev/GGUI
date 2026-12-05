"""Show the recorded opening on the existing pressure history."""
import json
import os
import sys

os.environ.pop("QT_QPA_PLATFORM", None)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)
OUT = os.path.dirname(os.path.abspath(__file__))

from PyQt5.QtWidgets import QApplication, QFileDialog

from main_new import BlastFoamApp
from validation.burst_panel import recorded_opening

OPEN = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_3D_20261205_193053"
PROJECT = os.path.join(OUT, "delivery_runplan.ggui.json")


def main() -> None:
    app = QApplication.instance() or QApplication([])
    window = BlastFoamApp()
    window.show()
    window.resize(1400, 900)
    for _ in range(8):
        app.processEvents()
    history = window.tab_time_history
    history._run_cases["3d"] = OPEN
    history.load_completed_case(OPEN)
    for series in history._imported:
        series.plotted = series.field == "p"
    window.tabs.setCurrentWidget(history)
    history._redraw_plot()
    for _ in range(10):
        app.processEvents()
    history.canvas.grab().save(os.path.join(OUT, "relief_history.png"))
    opening = recorded_opening(OPEN)
    QFileDialog.getOpenFileName = lambda *args, **kwargs: (PROJECT, "")
    window._on_open_model()
    for _ in range(12):
        app.processEvents()
    rows = [
        {"name": row.name, "status": row.status, "case": row.case_dir, "fingerprint": row.result_fingerprint}
        for row in window.tab_run_plan.plan.rows
    ]
    report = {"opening": opening, "reopened_rows": rows}
    with open(os.path.join(OUT, "opening_report.json"), "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print(json.dumps(report, indent=2), flush=True)
    window.close()


if __name__ == "__main__":
    main()
