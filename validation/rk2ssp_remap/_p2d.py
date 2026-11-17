from pathlib import Path

def scalar_stats(path: Path):
    text = path.read_text(encoding="utf-8", errors="replace")
    start = text.find("internalField")
    body = text[start:]
    if "nonuniform" not in body[:80]:
        return "uniform"
    lb = body.find("(")
    rb = body.rfind(")")
    vals = [float(tok) for tok in body[lb+1:rb].split()]
    return f"n={len(vals)} min={min(vals):.0f} max={max(vals):.0f}"

for name in (
    r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\RkReg2D_20261003_155016",
    r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\RkReg2D_20261003_155018",
):
    case = Path(name)
    print(case.name)
    for child in sorted(case.iterdir(), key=lambda p: p.name):
        if (child / "p").is_file() and child.name[:1].isdigit():
            print(" ", child.name, scalar_stats(child / "p"))
