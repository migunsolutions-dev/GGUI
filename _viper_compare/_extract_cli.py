import re
from pathlib import Path

p = Path(r"C:\Program Files\viperblast_1.31\Manual\assets\js\cd66f6bc.25c855a5.js")
t = p.read_text(encoding="utf-8", errors="replace")
t = t.replace("\\n", "\n").replace('\\"', '"')
out = Path(__file__).with_name("viper_cli_manual.txt")
# Keep readable chunks around command-line keywords.
keys = ("nogui", "viperblast", "file=", "json=", "1d", "2d", "3d")
chunks = []
for m in re.finditer(r".{0,40}(nogui|file=|json=).{0,200}", t, re.I):
    chunks.append(m.group(0))
out.write_text("\n---\n".join(chunks), encoding="utf-8")
print("wrote", out, "n=", len(chunks))
