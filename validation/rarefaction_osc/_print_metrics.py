import json
from pathlib import Path

rows = json.loads(Path(r"C:\Users\migun\Desktop\GGUI\validation\rarefaction_osc\results\ab_metrics.json").read_text(encoding="utf-8"))
for row in rows:
    log = row.get("log") or {}
    cons = row.get("conservation") or {}
    print(
        f"{row['case']:22} solver={log.get('solver_execution_s')} steps={log.get('n_steps')} "
        f"min_dt={log.get('min_deltaT_s')} min_p={log.get('min_p_pa')} warn={log.get('warnings')} "
        f"mass={None if cons.get('mass_change') is None else round(cons['mass_change'], 6)} "
        f"energy={None if cons.get('energy_change') is None else round(cons['energy_change'], 6)} "
        f"peak_MPa={row.get('profile_peak_pa', 0)/1e6:.3f} post_MPa={row.get('postshock_p_pa', 0)/1e6:.3f}"
    )
    for g in row.get("gauges") or []:
        if abs(g.get("gauge_m", 0) - 0.25) > 1e-6:
            continue
        print(
            "   r0.25",
            "arrival", None if g["arrival_s"] is None else round(g["arrival_s"] * 1e6, 2),
            "us peak_kPa", None if g["peak_pa"] is None else round(g["peak_pa"] / 1e3, 1),
            "I", None if g["impulse_pas"] is None else round(g["impulse_pas"], 2),
            g.get("duration_note"),
        )
