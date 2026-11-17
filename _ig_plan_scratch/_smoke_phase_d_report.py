"""Smoke-test report helpers on completed Near only."""
from write_phase_d_report import BASE, _case, _export_overlays, _viper_case, os

ig = os.path.join(BASE, "matrix", "near", "tnt_1kg_ig_near")
jwl = os.path.join(BASE, "matrix", "near", "tnt_1kg_jwl_near")
rec = _case("smoke IG", ig, end_time_s=1.5e-3, dx=0.0005)
print("ig_exit", rec["log"]["exit_ok"], "gauges", len(rec["gauges"]), "front", len(rec["shock_front"]))
if rec["gauges"]:
    g = rec["gauges"][-1]
    print("Z1", {k: g.get(k) for k in ("over_Pmax_Pa", "t_arrival_s", "t_plus_s", "I_plus_Pa_s", "history_status", "decay_I_over_Pt")})
vp = _viper_case("near")
print("viper_ok", vp["method_ok"], "gauges", len(vp["gauges"]))
if vp["gauges"]:
    g = min(vp["gauges"], key=lambda row: abs(row["r_m"] - 1.0))
    print("viper_Z1", {k: g.get(k) for k in ("r_m", "over_Pmax_Pa", "t_arrival_s", "I_plus_Pa_s")})
ov = _export_overlays("near", 1.0, ig, jwl, vp["case"])
print("overlay", ov)
