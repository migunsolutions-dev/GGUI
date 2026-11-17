"""Print VIPER TEST2 physical and gauge datasets."""
from pathlib import Path
import h5py
import numpy as np

SRC = Path(r"C:\Users\migun\Desktop\1TEST\TEST2.vip")
KEYS = (
    "numthloc_1d", "numthloc_2d", "thlocx_1d", "thlocx_2d", "thlocy_2d",
    "cellsize_od", "domain_radius_od", "charge_mass_od", "charge_density_od",
    "charge_energy_od", "cfl_od", "atmosp_od", "atmost_od", "method_od",
    "jwlflag_od", "cellsize", "domain_height", "domain_radius", "charge_mass",
    "charge_density", "charge_energy", "charge_hob", "cfl", "atmosp", "atmost",
    "boun_bottom", "boun_left", "boun_right", "boun_top", "method", "shape",
    "endtime_2d", "remapflag", "remapflag_od", "remapFlags_2D", "det_2d_height",
    "det_2d_radius", "composition_od", "composition",
)


def show(ds):
    val = ds[()]
    if isinstance(val, bytes):
        return val.decode("utf-8", errors="replace")
    if isinstance(val, np.ndarray) and val.dtype.kind in {"S", "O"}:
        return [v.decode("utf-8", errors="replace") if isinstance(v, bytes) else v for v in val]
    return val.tolist() if hasattr(val, "tolist") else val


with h5py.File(SRC, "r") as f:
    g = f["vipermodel"]
    labels = sorted(n for n in g.keys() if "label" in n.lower() or n.startswith("th"))
    print("TH/label datasets:")
    for n in labels:
        print(f"  {n:40s} {g[n].shape} {g[n].dtype} {show(g[n])!r}")
    print("\nPhysical keys:")
    for n in KEYS:
        if n in g:
            print(f"  {n:40s} {g[n].shape} {g[n].dtype} {show(g[n])!r}")
        else:
            print(f"  {n:40s} MISSING")
