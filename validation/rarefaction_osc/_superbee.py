from pathlib import Path
p = Path(r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\OscIG_superbee_20261003_152722\log.blastFoam")
text = p.read_text(encoding="utf-8", errors="replace")
idx = text.rfind("FOAM FATAL")
print(text[idx:idx+700] if idx >= 0 else text[-700:])
print("--- fields IG ---")
ig = Path(r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\OscIG_dx1mm_20261003_152640")
for child in ig.iterdir():
    if child.is_dir() and child.name[0].isdigit():
        print(child.name, sorted(x.name for x in child.iterdir())[:20])
