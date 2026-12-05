"""Show the stored 1D to 2D handoff on the Remap Validation page."""
import json
import os
import sys

os.environ.pop("QT_QPA_PLATFORM", None)
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from PyQt5.QtWidgets import QApplication

from inspect_delivery import REMAP_2D, _app_window, _dialogs, _table, _wait

OUT = HERE


def main() -> None:
    _dialogs()
    app = QApplication.instance() or QApplication([])
    window = _app_window(app)
    window.tabs.setCurrentWidget(window.tab_validation)
    tab = window.tab_validation
    tab.combo_mode.setCurrentText("Remap Validation")
    window.active_case_dir_2d = REMAP_2D
    tab.refresh_current_run(reset_manual=True)
    _wait(app, 0.5)
    report = {
        "case": REMAP_2D,
        "times": tab.lbl_remap_times.text(),
        "status": tab.lbl_status.text(),
        "table": _table(tab),
    }
    tab.plot_canvas.grab().save(os.path.join(OUT, "remap_real.png"))
    path = os.path.join(OUT, "remap_note_report.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print(json.dumps(report, indent=2), flush=True)
    window.close()


if __name__ == "__main__":
    main()
