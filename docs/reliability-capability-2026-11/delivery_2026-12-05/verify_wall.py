"""Independent peak and impulse of the written maxX pressure."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)

from validation.surface_loads import patch_pressure_series, patch_type, reduce_patch

CASE = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\Case_3D_20261205_184732"
times, values, velocity = patch_pressure_series(CASE, "maxX")
loads = reduce_patch(times, values, 101325.0)
gauge = values - 101325.0
report = {
    "times": len(times),
    "faces": int(values.shape[1]) if values.size else 0,
    "patch_type": velocity or patch_type(CASE, "maxX"),
    "first_time": float(times[0]) if len(times) else None,
    "last_time": float(times[-1]) if len(times) else None,
    "raw_peak_gauge_Pa": float(gauge.max()) if gauge.size else None,
    "peak_Pa": max(item.peak_gauge_pa for item in loads) if loads else None,
    "impulse_Pa_s": max(item.impulse_pa_s for item in loads) if loads else None,
    "truncated_faces": sum(1 for item in loads if item.truncated),
}
print(json.dumps(report, indent=2))
