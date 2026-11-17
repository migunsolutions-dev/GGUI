"""Offscreen check that the 2D tab accepts an Ideal-Gas handoff."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
from pathlib import Path
sys.path.insert(0, r"C:\Users\migun\Desktop\GGUI")
from PyQt5.QtWidgets import QApplication
from axisymmetric_2d import FIXED_MESH, REMAP_SOURCE
from tab_2d import Tab2D

IG = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\RkReg_IG_RK2SSP_20261003_154911"
JWL = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\RkReg_JWL_RK2SSP_20261003_154945"
app = QApplication([])
tab = Tab2D()
print("spin_mapped_radius", hasattr(tab, "spin_mapped_radius"))
for label, path in (("IG", IG), ("JWL", JWL)):
    tab.cmb_source.setCurrentText(REMAP_SOURCE)
    tab.set_case_inputs({
        "initialization_source": REMAP_SOURCE,
        "mesh_mode": FIXED_MESH,
        "radius": 1.2,
        "height": 1.2,
        "cell_size": 0.05,
        "mapping": {"case_path": path, "time_mode": "latest", "mapped_radius": 0.25},
    })
    app.processEvents()
    inputs = tab.get_case_inputs()
    print(label, "mapped", inputs.mapping.mapped_radius, "status", tab.lbl_remap_status.text()[:180])
print("GUI_SMOKE_DONE")
