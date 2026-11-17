"""Mid vs Far IG overlap at Z=2 and Z=5. Validation only."""
from write_phase_d_report import BASE, _case, _nearest, _rel, os

mid = _case("mid", os.path.join(BASE, "matrix", "mid", "tnt_1kg_ig_mid"), end_time_s=1.5e-2, dx=0.002)
far = _case("far", os.path.join(BASE, "matrix", "far", "tnt_1kg_ig_far"), end_time_s=0.1, dx=0.005)
print("mid_ok", mid["log"]["exit_ok"], "far_ok", far["log"]["exit_ok"])
for z in (2.0, 3.0, 4.0, 5.0):
    m = _nearest(mid["gauges"], z)
    f = _nearest(far["gauges"], z)
    print(
        z,
        "midP", None if m is None else m.get("over_Pmax_Pa"),
        "farP", None if f is None else f.get("over_Pmax_Pa"),
        "Prel", _rel(None if f is None else f.get("over_Pmax_Pa"), None if m is None else m.get("over_Pmax_Pa")),
        "tarel", _rel(None if f is None else f.get("t_arrival_s"), None if m is None else m.get("t_arrival_s")),
        "Irel", _rel(None if f is None else f.get("I_plus_Pa_s"), None if m is None else m.get("I_plus_Pa_s")),
        "far_hist", None if f is None else f.get("history_status"),
    )
