#!/usr/bin/env bash
# Pre-solver sanity: alpha.c4 must have at least one positive internalField value (no explosive mass -> blastFoam "No mass was found in the domain")
if [ ! -f 0/alpha.c4 ]; then
  echo "FATAL: alpha.c4 has no positive internalField values (no explosive mass). File 0/alpha.c4 is missing."
  exit 1
fi
awk '
BEGIN { in_list = 0; found = 0; }
/^internalField[ \t]+uniform[ \t]/ {
  n = $3; gsub(/[;]/, "", n);
  found = ((n + 0) > 0) ? 1 : 0;
  exit;
}
/^internalField[ \t]+nonuniform/ {
  in_list = 0;
  next;
}
in_list && /^[ \t]*\)/ {
  next;
}
# Match lines that start with a number (no $ so trailing space/CR does not break)
in_list && /^[0-9eE+.\t -]+/ {
  for (i = 1; i <= NF; i++) {
    if ($i + 0 > 0) { found = 1; break; }
  }
  next;
}
/\(/ {
  in_list = 1;
  next;
}
END { exit (found ? 0 : 1); }
' 0/alpha.c4 || {
  echo "FATAL: No cells captured inside the charge volume. Increase charge pre-refinement (Inside/Outside), increase Outside extent, or refine base mesh near the charge."
  exit 1
}
