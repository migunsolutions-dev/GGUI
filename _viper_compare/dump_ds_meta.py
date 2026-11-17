from pathlib import Path
import h5py

SRC = Path(r"C:\Users\migun\Desktop\1TEST\TEST2.vip")
with h5py.File(SRC, "r") as f:
    g = f["vipermodel"]
    for name in ("thlocx_1d", "th1dlabel_0", "numthloc_1d", "outputQuantitiesFlag_1D_Gauges_Pressure"):
        ds = g[name]
        print(name, "maxshape", ds.maxshape, "chunks", ds.chunks, "attrs", dict(ds.attrs), "fill", ds.fillvalue)
