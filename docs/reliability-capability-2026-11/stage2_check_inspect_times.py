import os
import re
import shutil

CASE = r"\\wsl.localhost\Ubuntu-20.04\home\naor\OpenFOAM\naor-9\run\Work\_ggui_stage2\hemi_ref_L4_inspect"


def declared(path: str):
    text = open(path, encoding="utf-8", errors="replace").read()
    match = re.search(r"\n(\d+)\s*\n\(", text)
    return None if match is None else int(match.group(1))


def main() -> None:
    for name in sorted(os.listdir(CASE)):
        level = os.path.join(CASE, name, "polyMesh", "cellLevel")
        if os.path.isfile(level):
            print(name, declared(level))
    # Remove only the accidental propagated time. Time 0 stays.
    for name in os.listdir(CASE):
        path = os.path.join(CASE, name)
        if not os.path.isdir(path):
            continue
        try:
            value = float(name)
        except ValueError:
            continue
        if value > 0.0:
            shutil.rmtree(path)
            print("removed", name)
    post = os.path.join(CASE, "postProcessing")
    if os.path.isdir(post):
        shutil.rmtree(post)
        print("removed postProcessing")


if __name__ == "__main__":
    main()
