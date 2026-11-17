from pathlib import Path
import h5py
import numpy as np

SRC = Path(r"C:\Users\migun\Desktop\1TEST\TEST2.vip")

def show(ds):
    val = ds[()]
    if isinstance(val, bytes):
        return val.decode("utf-8", errors="replace")
    if isinstance(val, np.ndarray) and val.size > 20:
        return f"ndarray{val.shape} {val.dtype}"
    return val.tolist() if hasattr(val, "tolist") else val

with h5py.File(SRC, "r") as f:
    g = f["vipermodel"]
    for n in sorted(g.keys()):
        if "remap" in n.lower() or n in {
            "twodremapoption", "shape", "boun_bottom", "boun_top", "boun_right", "boun_left"
        }:
            print(f"{n:40s} {g[n].shape} {g[n].dtype} {show(g[n])!r}")
