"""Check that the End Time sentence and the density notice fit without a new solve."""
from __future__ import annotations

import os
import sys

os.environ.pop("QT_QPA_PLATFORM", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from completion_1d import END_TIME_BEFORE_WAVE_STATUS
from main_new import BlastFoamApp

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "live-gui")


def fits(label) -> bool:
    app.processEvents()
    return (
        label.fontMetrics().horizontalAdvance(label.text()) <= label.width()
        and label.width() > 40
        and label.height() > 12
    )


app = QApplication.instance() or QApplication([])
window = BlastFoamApp()
window.resize(1440, 900)
window.show()
tab = window.tab_2d
window.tabs.setCurrentWidget(tab)
tab.cmb_source.setCurrentText("Direct Charge")
tab.cmb_mesh_mode.setCurrentText("Fixed Mesh")
tab.cmb_method.setCurrentText("Ideal-Gas")
tab.spin_radius.setValue(0.30)
tab.spin_height.setValue(0.40)
tab.spin_cell.setValue(0.015)
tab.spin_hob.setValue(0.20)
tab.spin_mass.setValue(1.0)
tab.spin_density.setValue(1630.0)
tab._refresh_derived()
window.status_bar.set_status(END_TIME_BEFORE_WAVE_STATUS, "#e67e22")
tab.lbl_state.setText("State: Failed — " + END_TIME_BEFORE_WAVE_STATUS)
for _ in range(20):
    app.processEvents()
window.grab().save(os.path.join(OUT, "06_wrapped_2d.png"))
notice = tab.lbl_charge_representation
status = window.status_bar.lbl_status
print("notice", fits(notice), notice.width(), notice.height(), notice.text())
print("status_on_2d", fits(status), status.width(), status.height(), status.text())
window.tabs.setCurrentWidget(window.tab_validation)
for _ in range(20):
    app.processEvents()
window.grab().save(os.path.join(OUT, "07_wrapped_validation.png"))
print(
    "advance",
    status.fontMetrics().horizontalAdvance(status.text()),
    "bar",
    window.status_bar.width(),
)
window.tabs.setCurrentWidget(window.tab_time_history)
for _ in range(10):
    app.processEvents()
rect = status.fontMetrics().boundingRect(
    0, 0, max(status.width(), 1), 400, int(Qt.TextWordWrap), status.text()
)
print(
    "status_on_history",
    status.width(),
    status.height(),
    status.heightForWidth(status.width()),
    rect.height(),
)
