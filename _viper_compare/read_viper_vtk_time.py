import struct
from pathlib import Path

root = Path(r"C:\Program Files\viperblast_1.31")
for path in sorted(root.glob("viper2d_*.vtk")):
    data = path.read_bytes()
    marker = b"TIME 1 1 float\n"
    i = data.find(marker)
    t = None
    if i >= 0:
        raw = data[i + len(marker): i + len(marker) + 4]
        t = struct.unpack(">f", raw)[0]
    print(f"{path.name} size={path.stat().st_size} t={t}")
