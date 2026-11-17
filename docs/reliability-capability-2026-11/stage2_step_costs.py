"""Split blastFoam ExecutionTime into stepping, adaptation, and writing."""
import os
import sys

path = sys.argv[1]
previous = 0.0
adapt = write = plain = 0.0
n_adapt = n_write = n_plain = 0
max_step = 0.0
pending_adapt = False
pending_write = False
with open(path, encoding="utf-8", errors="replace") as handle:
    for line in handle:
        if line.startswith("Refined from") or line.startswith("Unrefined from") or line.startswith("Selected "):
            pending_adapt = True
        elif line.startswith("Writing "):
            pending_write = True
        elif line.startswith("ExecutionTime = "):
            now = float(line.split()[2])
            delta = max(0.0, now - previous)
            previous = now
            max_step = max(max_step, delta)
            if pending_write:
                write += delta
                n_write += 1
            elif pending_adapt:
                adapt += delta
                n_adapt += 1
            else:
                plain += delta
                n_plain += 1
            pending_adapt = False
            pending_write = False
print(
    {
        "execution_s": round(previous, 2),
        "step_s": round(plain, 2),
        "step_count": n_plain,
        "adapt_s": round(adapt, 2),
        "adapt_count": n_adapt,
        "write_s": round(write, 2),
        "write_count": n_write,
        "max_step_s": round(max_step, 3),
    }
)
