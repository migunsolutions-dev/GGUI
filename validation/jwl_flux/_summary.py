import json
import sys
from pathlib import Path

sys.path[:0] = [
    r"C:\Users\migun\Desktop\GGUI",
    r"C:\Users\migun\Desktop\GGUI\validation\viper_1d",
    r"C:\Users\migun\Desktop\GGUI\validation\jwl_internal",
    r"C:\Users\migun\Desktop\GGUI\validation\jwl_flux",
]
import postprocess as pp

P = 101325.0
for name, path in pp.CASES.items():
    prof = pp.profile(path)
    r, p = prof["r"], prof["p"]
    outer = None
    for i in range(len(p) - 1, 0, -1):
        if p[i] > 2 * P:
            outer = i
            break
    width = float(r[outer + 1] - r[outer - 1])
    print(
        name,
        "width_mm", round(width * 1e3, 2),
        "contact", round(prof["contact_radius_m"], 3),
        "vel_ext", prof["shocked_velocity_extrema"],
        "rho_ext", prof["inner_density_extrema"],
    )

m = json.loads(Path(r"C:\Users\migun\Desktop\GGUI\validation\jwl_flux\results\metrics.json").read_text())
print("---")
for name, row in m.items():
    cons = row["conserved"]
    print(
        name,
        "solver", row["solver_s"],
        "minp", row["min_p_pa"],
        "steps", row["n_steps"],
        "mass", round(cons["mass_kg"], 3),
        "EMJ", round(cons["energy_j"] / 1e6, 3),
        "texit", cons["time_s"],
    )
    for g in row["gauges"]:
        ov = g["overshoot_ratio"]
        wig = g["decay_wiggle_pa"]
        print(
            " ",
            g["radius_m"],
            "arr_us", round(g["arrival_s"] * 1e6, 2),
            "peak_MPa", round(g["peak_pa"] / 1e6, 2),
            "I", round(g["impulse_pas"], 1),
            g["duration_note"],
            "ov", None if ov is None else round(ov, 3),
            "wig_MPa", None if wig is None else round(wig / 1e6, 2),
            "ext", g["decay_extrema"],
        )
