# Continuation checkpoint — 2026-11-10

The current Stage 2 decision list is the status section at the top of `STAGE2.md` (5 Dec 2026). This file is the 10 Nov checkpoint. It does not cancel later measurements recorded there.

Stage 1 is **paused, not completed**. Stage 2 has started. Do not close Stage 1 by finishing its remaining checks, and do not consolidate branches.

## Repository

- Branch: `feat/ig-isothermal-burst`
- HEAD: `0ee1b17` Add a direct 2D Ideal-Gas burst that does not require a 1D remap.
- Local modifications from the September architecture review and later research are still uncommitted. This batch edited files on top of that tree. Do not revert unrelated dirty files.
- Production JWL decision, unchanged: BirchMurnaghan3 corrected + pressureBased + JWL + Euler.

## This batch

3D dynamic meshes write an explicit `balance no`. A two-rank AMR run refined without redistributing, including interrupt and resume on a shown window. Seeded JWL mass is measured after `setRefinedFields` and shown apart from the base-mesh estimate. Partial-cell JWL was checked through the GUI, including save/load and mode switches. The −0.507% figure is the straight-wedge factor. The missing-probe warning was separated from the October crash: the probe is inside the wedge, ownership returns on the next step, and the sample series is complete. Signal 11 remains unreproduced.

Details are in `FINDINGS.md`, `DECISIONS.md` and `EXPERIMENTS.md`.

## Stage 1

Closed for the scope that was actually tested:

- Direct Charge validation does not inherit a sibling 1D remap radius.
- The End Time ceiling sentence stays visible.
- 2D Ideal-Gas whole-cell fields keep the user density.
- 2D and 3D dynamic meshes write `loadBalance { balance no; }` when balancing is off. A 3D two-rank AMR run refined from 512 to 3634 cells without redistribution.
- Seeded JWL mass is read from `alpha.c4`, `rho.c4`, and cell volumes after `setRefinedFields`. The panel shows that measurement apart from the base-mesh estimate.
- 3D fixed serial, and 3D AMR with two cores: Initialize, Run, Interrupt, Resume. Status stayed consistent on General 3D, Time History, and Validation.
- Partial-cell JWL was initialized and run for a short end time through the GUI. Save/load restores the option. Switching to AMR or From 1D clears it and does not restore it on the way back.

Still open:

- The October `probes::updateMesh` signal 11. The later reproducer warned once during redistribution, then kept a complete probe series. That is not a reproduced crash. The root cause is an unconfirmed hypothesis. Balance off is not a fix.
- Tab contents beyond the status line. Time History gauges and plots, Validation modes other than the Direct Charge remap sentence, Jotter log text, 2D Output & Probes, and the 3D Obstacles, Viewport, and Cross-Sections panels were not verified. A live walk of those contents aborted with exit code `0xC0000409` after 2D initialization. See `TAB_COVERAGE.md`.
- AMR filling a small domain remains Stage 2.
- Partial-cell improves represented mass. It does not establish solution accuracy. Peak differences are not assigned to one cause.

## Partial-cell decision

Adopted as a default-off mesh option for 2D fixed-mesh Direct Charge, Ideal-Gas sphere and JWL sphere or cylinder. Not adopted for AMR, From 1D, or 3D. The demonstrated benefit is removal of the stair-step mass error down to the −0.507% straight-wedge factor. Gauge peaks also changed. The study does not isolate mass from the spatial distribution, so those peak changes stay unexplained. Ideal-Gas and JWL were both checked on a shown window. This is not a claim that the short runs are an accurate blast solution.

## Formal Stage 1 completion

Paused by an explicit decision on 10 Nov. Not met. The October signal 11 is still unreproduced. Tab contents and cross-tab data, as distinct from the status line, are not covered. The matrix remains `TAB_COVERAGE.md`. The 2D viewer redraw can abort with `0xC0000409`; that walk did not finish, and earlier windows the same day did complete, so the abort is unresolved rather than an always-on failure. The partial-cell study is not a claim of solution accuracy.

Outstanding Stage 1 items stay open:

- Missing functional coverage of tabs and nested pages (`TAB_COVERAGE.md`).
- Unresolved black 2D viewer.
- `live_tab_coverage.py` exit `0xC0000409`.
- Historical unreproduced `probes::updateMesh` signal 11.
- Partial-cell peak-pressure changes are not assigned to one cause.

## Stage 2

Hemisphere, Sphere, and Cylinder share Ideal-Gas and JWL. The reconstruction case `Work\_ggui_stage2\hemi_ref_L4` was initialized with initiation at `(0 0 0)` and propagated with the default buffers. Measurements are in `STAGE2.md`. Stage 1 remains paused.

## Next action

- The 13 Nov audit and the hemisphere clip are in `STAGE2.md`. Interval 3 and the startup defaults stay. The fixed-mesh convergence run was not started.
- General 3D now has Hemisphere. The centre must lie on one reflecting face. `hemisphericalMassToCell` drops cells on the negative side of that face. 2D dictionaries are unchanged.
- `hemi_ref_L4` stays the finished 100 µs reconstruction. `hemi_ref_L4_inspect` stays stopped at `4.107363455e-05` with `stopAt writeNow`. The six `hemi_ivrep_*` cases stay as the interval repeats. Do not rerun them.
- New check cases, separate from those, are `hemi3d_ground_clip`, `hemi3d_clip_probe`, and `hemi2d_clip_check`.
- `beginUnrefine` is not a default. The 84.8 MPa pulse is unresolved. The density-residual threshold is exhausted on the tested charge; that is not a solved coarsening capability. Saved sectors do not show coverage between updates. Impulse through 40 µs is truncated.
- The AMR restart crash stays closed. The October signal 11 is still the paused Stage 1 item.
- The smallest remaining check, only if the new shape needs the same run coverage as the 3D sphere, is one short hemisphere init through the visible window: interrupt, resume, and a time change. It was not run. Do not open an indicator sweep or the deferred 320 by 320 reference unless that comparison is requested.
