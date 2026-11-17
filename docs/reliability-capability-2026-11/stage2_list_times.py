import os
root = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"
for name in ("hemi_ref_L4", "hemi_ref_L4_inspect", "hemi_keep_seed", "hemi_buffer_6", "hemi_interval_12", "hemi_domain_4d", "hemi_hold_band", "hemi_base_eq_d"):
    case = os.path.join(root, name)
    print("==", name)
    for entry in sorted(os.listdir(case)):
        path = os.path.join(case, entry)
        if not os.path.isdir(path):
            continue
        mesh = os.path.isdir(os.path.join(path, "polyMesh"))
        print(f"  {entry} mesh={mesh}")
