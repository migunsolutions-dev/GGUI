import os

root = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2"
logs = {
    "keep": os.path.join(root, "hemi_keep_seed", "log.blastFoam.extend"),
    "interval": os.path.join(root, "hemi_interval_12_long", "log.blastFoam"),
    "domain": os.path.join(root, "hemi_domain_4d_long", "log.blastFoam"),
}
for name, path in logs.items():
    last = "missing"
    cells = ""
    if os.path.isfile(path):
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if line.startswith("Time = "):
                    last = line.strip()
                elif line.startswith("Refined from") or line.startswith("Unrefined from"):
                    cells = line.strip()
    print(name, last, "|", cells)
