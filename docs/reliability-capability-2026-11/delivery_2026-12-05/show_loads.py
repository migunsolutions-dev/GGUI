"""Screenshot the scanned peak and impulse on the written maxX wall."""
import os
import sys

os.environ.pop("QT_QPA_PLATFORM", None)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)
OUT = os.path.dirname(os.path.abspath(__file__))
CASE = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_3D_20261205_184732"

from PyQt5.QtWidgets import QApplication

from main_new import BlastFoamApp


def shot(viewer, name):
    path = os.path.join(OUT, name)
    viewer._plotter.screenshot(path)
    print("WROTE", path, viewer._surface_scan["title"] if viewer._surface_scan else None, flush=True)
    if viewer._surface_scan:
        print(viewer._surface_scan["caption"], flush=True)


def main() -> None:
    app = QApplication.instance() or QApplication([])
    window = BlastFoamApp()
    window.show()
    window.tabs.setCurrentWidget(window.tab_3d)
    for _ in range(12):
        app.processEvents()
    tab = window.tab_3d
    viewer = tab.viewer
    viewer.surface_loads_active = True
    viewer.sections = []
    tab.combo_surface.setCurrentText("maxX")
    tab.combo_load_quantity.setCurrentText("Peak reflected overpressure")
    viewer.load_case(CASE, charge_center=(0.04, 0.04, 0.04), cell_size=0.005)
    viewer._last_refresh_time = None
    viewer._first_load = True
    viewer.refresh_view()
    for _ in range(8):
        app.processEvents()
    shot(viewer, "wall_peak.png")
    tab.combo_load_quantity.setCurrentText("Positive-phase impulse")
    viewer._last_refresh_time = None
    viewer._first_load = True
    viewer.refresh_view()
    for _ in range(8):
        app.processEvents()
    shot(viewer, "wall_impulse.png")
    window.close()


if __name__ == "__main__":
    main()
