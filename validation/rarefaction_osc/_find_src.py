from pathlib import Path

root = Path(r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\blastfoam\src")
# Find time integrator registrations without walking the whole tree twice.
hits = []
for path in root.rglob("*TimeIntegrator*"):
    if path.suffix in {".C", ".H"} and "lnInclude" not in path.parts:
        hits.append(path)
print("files", len(hits))
for path in hits:
    print(path)
    text = path.read_text(encoding="utf-8", errors="replace")
    for i, line in enumerate(text.splitlines(), 1):
        if "TypeName" in line or "addToRunTimeSelectionTable" in line or "timeIntegrator" in line:
            print(f"  {i}: {line.strip()}")
