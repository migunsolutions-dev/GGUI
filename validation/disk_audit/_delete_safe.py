"""Delete classified local solver trees and write a size manifest.

Does not touch .git, tracked source, or the VIPER model the comparison scripts read.
"""
from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(r"C:\Users\migun\Desktop\GGUI")
MANIFEST = ROOT / "validation" / "disk_audit" / "deleted_manifest.txt"

# (relative path, size_gb from the audit)
TARGETS = [
    ("_amr_tuning_run01/variants", 65.096),
    ("_val_b4/b4a", 22.133),
    ("_val_b4/b4b_archive_invalid", 0.235),
    ("_val_b4/b4b_fine", 0.063),
    ("_val_b4/b4b_coarse", 0.032),
    ("_val_band_seed/B4", 2.389),
    ("_val_band_seed/Cbk", 0.331),
    ("_val_band_seed/B5", 0.053),
    ("_val_band_seed/A", 0.013),
    ("_val_band_seed/C5", 0.001),
    ("_val_band_seed/C4", 0.001),
    ("_val_band_seed/D", 0.001),
    ("_val_m2/B4", 2.389),
    ("_val_m2/C4new", 0.188),
    ("_val_m2/sph05_s5", 0.003),
    ("_val_b2/b2ext_release", 1.540),
    ("_val_b2/b2_release", 0.374),
    ("_audit_building3d_ggui/mimic_building3d", 1.823),
    ("_audit_building3d_roundtrip", 0.055),
    ("_val_release_spatial/sdp_medium", 1.538),
    ("_val_ex1/ex1_seed2_bandON", 0.149),
    ("_val_ex1/ex1_seed0_bandON", 0.149),
    ("_val_ex1/ex1_seed2_bandOFF", 0.149),
    ("_val_ex1/ex1b_band_seed", 0.094),
    ("_val_ex1/ex1b_new", 0.085),
    ("_val_ex1/ex1b_legacy", 0.075),
    ("_val_ex1/ex1_seed0_bandOFF", 0.002),
    ("_val_b1/b1_scaledDelta_p", 0.150),
    ("_val_b1/b1_densityGradient", 0.149),
    ("_val_b1/b1_scaledDelta_rho", 0.142),
    ("_ig_plan_scratch/phase_d/mass", 1.845),
    ("_ig_plan_scratch/phase_d/matrix", 1.573),
    ("_ig_plan_scratch/phase_d/resolution", 0.196),
    ("_ig_plan_scratch/Sedov_2D", 0.009),
    ("_ig_plan_scratch/jwl_v2_1d_acceptance", 0.006),
    ("_ig_plan_scratch/phase_c_ig", 0.001),
    ("validation/viper_1d/cases", 0.274),
    ("_gui_verify_1d", 0.001),
    ("_gui_verify_freeair_kb", 0.003),
    ("_gui_verify_remap_2d", 0.002),
]


def main() -> None:
    lines = ["path\tsize_gb\tremoved"]
    removed = 0.0
    for rel, size in TARGETS:
        path = ROOT / rel
        if not path.exists():
            lines.append(f"{rel}\t{size:.3f}\tmissing")
            print("missing", rel, flush=True)
            continue
        shutil.rmtree(path)
        removed += size
        lines.append(f"{rel}\t{size:.3f}\tremoved")
        print(f"removed {size:8.3f} GB  {rel}", flush=True)
    lines.append(f"TOTAL\t{removed:.3f}\tremoved")
    MANIFEST.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"TOTAL {removed:.3f} GB", flush=True)


if __name__ == "__main__":
    main()
