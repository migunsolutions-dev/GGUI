from pathlib import Path
for name in (
    r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\RkReg3D_20261003_155020",
    r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\RkReg3D_20261003_155022",
):
    log = Path(name) / "log.blastFoam"
    print("\n====", Path(name).name, "log", log.is_file())
    text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    if not text:
        # Allrun may have failed before blastFoam.
        for child in Path(name).glob("log.*"):
            print(" ", child.name, child.stat().st_size)
        allrun = Path(name) / "log.Allrun"
    idx = text.rfind("FOAM FATAL")
    print(text[idx:idx+600] if idx >= 0 else text[-500:])
