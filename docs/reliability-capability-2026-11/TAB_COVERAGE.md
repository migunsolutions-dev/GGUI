# Tab coverage — Stage 1, 10 Nov 2026

Opening a tab, or seeing the correct status sentence on it, is not verification of that tab's contents. This matrix uses the checks already on record. It does not start a new review.

The attempted live walk, `live_tab_coverage.py`, initialized a fixed-mesh partial-cell JWL case and then aborted. Windows exit code `3221226505` (`0xC0000409`). The abort is after initialization returns. The same day's partial-cell and seeded-mass windows completed, so this is not treated as an always-on failure and it is not fixed here. That walk produced no tab-content report.

## Interface

Main tabs, in order: Spherical – 1D, Cylindrical – 2D, General 3D, Time History Viewer, Validation & Verification, PI-Curves, Monte-Carlo, Jotter, Plotter.

Nested:

- 1D: Execution Controls.
- 2D: Setup, Output & Probes, Execution Controls.
- 3D: Model Setup, Obstacles; Execution Controls, Viewport Options, Cross-Sections. Mesh Properties opens AMR & Obstacle and Geometry & Mesh Quality.
- Time History: Gauges, Add Data, Appearance.
- Validation modes: Kingery-Bulmash, CONWEP, HOB / Single Reflection, Remap Validation, Numerical.

PI-Curves, Monte-Carlo, and Plotter are placeholder pages. They have no workflow. `TabProbes` is constructed and is not a main tab. Output options and time-history locations are toolbar dialogs, not tabs.

## Matrix

| Surface | Action | Expected | What was checked | Method | Result | Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| 1D Execution | Initialize, run, stop, resume, save | October program | Not repeated | Live, October | Passed for that program | WORK_PLAN |
| 1D after a 2D run | 1D inputs stay put | Unchanged 1D case | Status line only | Live, 9 Nov | Not tested for contents | F-2D-VAL-DIRECT |
| 2D Setup | Fixed / AMR, Direct / From 1D, partial-cell | Option follows the mode | Checkbox, inputs, save/load | Live | Passed | Case_2D_20261110_104940 |
| 2D Setup | Charge notice | Density, both masses, factor 36 | Label text | Live | Passed | Case_2D_20261110_104955 |
| 2D Setup | Short JWL run | Done, density 1630 | Status, fields, log end | Live | Passed | Case_2D_20261110_104940 |
| 2D Output & Probes | Probe table and field checks | Table matches the case | Not read | — | Not tested | — |
| 2D Execution | End-time ceiling | Sentence stays | Status on later tabs | Live | Passed for the sentence | 9 Nov case |
| 2D viewer | Mesh after init | Field is drawn | Viewer stayed black; this walk aborted in the redraw | Live | Unresolved | 0xC0000409 |
| 3D Model Setup | Fixed serial lifecycle | Init, interrupt, resume | Status and time directories | Live | Passed | Case_3D_20261109_145337 |
| 3D Model Setup | AMR, 2 cores, balance off | `balance no`, no redistribution | Dict, log, status | Live | Passed | Case_3D_20261110_105121 |
| 3D Obstacles | Import, delete | Table edits stay on 3D | Not exercised | — | Not tested | — |
| 3D Viewport | Camera and visibility | Toggles affect only the 3D view | Not exercised | — | Not tested | — |
| 3D Cross-Sections | Add and remove | Section list | Not exercised | — | Not tested | — |
| 3D warning chip | Configuration warning | Explains itself | Seen, text not recorded | Live | Not tested | Screenshot 18 |
| Time History Gauges | Catalog and plot for the run | Rows match probes; series is finite | Status line only | Live | Not tested | 3D and 2D runs |
| Time History Add Data | Open a completed case | Series load | Not exercised | — | Not tested | — |
| Time History Appearance | Legend and title | Controls redraw | Not exercised | — | Not tested | — |
| Validation Kingery-Bulmash | Current-run mass and gauges | Case mass, not a sibling radius | Gauge list for one Direct Charge case | Live | Passed for that list | Case_2D_20261109_135946 |
| Validation Remap | Direct Charge | No 1D remap to compare | That sentence | Live | Passed | Same case |
| Validation CONWEP, HOB, Numerical | Mode contents | Each mode uses the current case | Not switched | — | Not tested | — |
| Validation after edit | Stale setup | Old result is not shown as the new setup | Not exercised | — | Not tested | — |
| Jotter | Solver log | Log text from the run | Tab was opened; text not read | Live | Not tested | 9 Nov status walk |
| PI-Curves, Monte-Carlo, Plotter | None | Placeholder only | Not opened | — | Not applicable | Pages say not yet implemented |
| Status line | Same sentence after a tab change | Not replaced by a generic failure | Label text | Live | Passed | Ceiling case; 3D interrupt/resume |

## Cross-tab

Verified: the status sentence survived Time History, Validation, 1D, 3D, and Jotter for the end-time ceiling, and General 3D, Time History, and Validation for 3D interrupt and resume. Direct Charge validation did not inherit a 1D radius. Partial-cell stayed off when the 2D mode left fixed-mesh Direct Charge, including after save and reload.

Not verified: gauge rows, plotted samples, validation mode data, the Jotter text, probe-table contents, obstacle and section edits, and whether an edit after initialization clears or marks those results. Switching tabs was not shown to preserve those contents, because the contents were not read.
