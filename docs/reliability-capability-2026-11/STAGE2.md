# Stage 2 — charge mesh and AMR

Stage 1 is paused. This file records Stage 2 evidence. It does not close Stage 1. The sections below are the investigation record. This status is the current decision list. A historical checkpoint does not reopen a closed measurement or authorize a deferred run.

## Requirements — 5 Dec 2026

The approved appearance is `ui_review_2026-12-05/ggui_appearance_review.pdf`. The illustrative conservation table in that review uses total mass 1.082 / 1.070 kg and product mass 0.9981 / 0.9912 kg. The application does not display those constants. It reads the selected case. The screenshots from the working application are in `delivery_2026-12-05/`.

| Requirement | Implementation | Evidence | Limit |
| --- | --- | --- | --- |
| Remap conservation | Validation tab, Remap Validation. `validation/remap.py` and `tab_validation.py` | GUI on `Case_2D_valRemap_20261113_153140`, source `Case_1D_valRemap_20261113_152937`. Both sides are at physical time 0.0001089 s; the OpenFOAM target time is 0. Volume 0.5131 m³ on both sides. Total mass 1.25 kg to 1.198 kg, −4.09%. Energy 3.033e6 J to 2.852e6 J, −5.97%. Product mass 0.5854 kg to 0 kg, −100%. The page states that the destination product fraction is identically zero because this handoff stores the mixture in the air density and does not keep a product phase. The mass and energy rows are the shell sums of the densities and pressures that were written. `delivery_2026-12-05/remap_note_report.json` and `remap_real.png`. | The −4.09% mass and −5.97% energy are kept. They are the written fields, not a page error. The product row is that stored representation, from `carry_mixture_mass_in_air`, not a dropped 0.585 kg. This is the stored handoff, not a new solve. |
| Surface loads and `loads.k` | General 3D viewport. `viewer_widget.py`, `tab_3d_general.py`, `validation/surface_loads.py` | On `Case_3D_20261205_184732` the selected maxX wall is coloured in context. Its velocity type is `inletOutlet`, so the scale is peak overpressure, not peak reflected. Nine written times and 256 faces. The maximum gauge peak is 299925675 Pa, and the same maximum is the raw maximum of pressure minus 101325 Pa. The largest positive-phase impulse is 3960.013 Pa·s. All 256 faces are still above atmosphere at 40 µs, so the impulse is truncated. `wall_peak.png` and `wall_impulse.png`. The GUI export of `lsdyna_example/facade_quads.txt` still reads back to (1000, 4000, 0) N, difference zero. | Keyword reconstruction in `validation/surface_loads.py`. LS-DYNA was not executed. The impulse through 40 µs is not a completed positive phase. The colour-bar title is clipped; the corner caption states the quantity, the window, and that the face is transmitting. |
| AMR behind a front | Existing density-residual refinement. No new control | Interval 3 remains the default. On the tested charge the residual threshold could not release the wake and keep the front. A refined region behind the front can still hold a gradient, so location is not grounds to coarsen. The 3D abort repaired below is a setup failure on unrefine. It does not change this coarsening rule. | Coarsening behind an arbitrary front stays open. The 320×320 run stays deferred and was not started. |
| Opening panel | 3D Boundaries, Relief panel. `validation/burst_panel.py`, `generator_3d.py` | Both cases were initialized and run from the GUI with `useDelta no`. The boundary dictionaries carry that choice. Closed: `Case_3D_20261205_205211`, pBurst 1e12 Pa. The larger of the two centre-cell pressures stays below pBurst, and the history has no opening line. Opening: `Case_3D_20261205_205910`, pBurst 200000 Pa. The line on `relief_history.png` is 6.66667e-8 s. That is the first probe sample at the panel centre, (0.055, 0.04, 0.04) and (0.065, 0.04, 0.04), where the larger side pressure exceeds pBurst. At that sample the upstream pressure is 1.19505e10 Pa and the downstream pressure is still 101325 Pa. At time 0 both are about 101325 Pa. minZ remains `slip`. The intact patch velocity remains `slip`. | The East gauge at (0.07, 0.04, 0.04) reaches 155808 Pa at 1.46237e-7 s. That point is not a side cell, and 155808 Pa is below pBurst, so it is not the opening. The cutting plane is still omitted because the installed burst patch aborts in `pointIntact`. The solver writes no burst instant. |
| 3D Run Plan | Existing Run Plan tab. Startup buffer clamp in `generator_3d.py`. A missing `maxCells` is read as 200000000 in `run_plan.py` | Fixed row `Case_3D_20261205_190545` reached 40 µs, fingerprint `1e8a58a70f543a7b`, and was reused. AMR row `Case_3D_20261205_204635` was run from the same tab and reached `End`. The startup buffer is written as 3, not 5. The probes function object, `fieldMinMax`, and the cutting plane are absent from `controlDict`. The log contains `Unrefined from` and no `FOAM FATAL`. One step records min(p) 0; the following step returns to 101325 Pa and the run continues. The East gauge is sampled from the written field: 9 times, last absolute pressure 2119990 Pa. Running that row again marked it reused, fingerprint `251f377df1c9be7c`, and created no new directory. `amr_field.png` is the render-window pressure at 40 µs. The fixed-mesh gauge check on `Case_3D_20261205_184732` is unchanged: probe 3810070 Pa, history overpressure 3708745 Pa. | The earlier row `Case_3D_20261205_190820` aborted in `fvPatch::nf` after a buffer of 5 refined onto the boundary. A legal unrefine still crashes the installed probes function object and `fieldMinMax`, so those objects are not registered and the gauge is a nearest-cell sample at the written times. 3D AMR does not draw the mid-plane cutting surface. Coarsening behind a front, and the 320×320 run, stay open. |

The Qt grab of the 3D widget is black because the OpenGL image is not in the Qt backing store. The viewport itself was also empty until the tab was shown, because the plotter is created at that moment and the preview drawn before then was discarded. The preview is stored and drawn when the viewport is created. The pictures above are screenshots of that render window. `amr_field.png`, `wall_peak.png`, and `wall_impulse.png` are the same kind of screenshot. The projects that reopen the repaired rows are `delivery_2026-12-05/delivery_amr.ggui.json`, `delivery_relief_closed.ggui.json`, and `delivery_relief_open.ggui.json`. The relief projects restore the criterion. The solved directories are the cases named in the table.

The sections below this table are the earlier checkpoint. They are not rewritten.

## Status — 5 Dec 2026

Verified, with the limit stated:

- 2D Sphere, Hemisphere, and Cylinder share Ideal-Gas and JWL. The level-4 JWL hemisphere `hemi_ref_L4` finished at 100 µs. Startup level and runtime `maxRefinement` are both 4, counted from the base mesh. Represented mass stays 1.00181 kg until products leave the domain. This is one charge, not a general accuracy claim.
- Repeatability of interval 3 and interval 12, three fresh runs each, to 40 µs. The three interval-3 histories match each other, and the three interval-12 histories match each other. Interval 12 is faster and its peaks differ from interval 3. That comparison is repeatability, not numerical convergence and not a physical validation. The default interval stays 3.
- `beginUnrefine`, a higher unrefine threshold, a wider domain, runtime buffer 6, and base cell = D were measured. None of them replaced the defaults. The density-residual threshold cannot release the wake and keep the front on this charge. No new coarsening rule was added.
- The AMR restart crash, stale `tetBasePtIs` after opening a saved refined mesh, is fixed. Resumes of the completed interval-12 and 4D cases, and one interrupt/resume, exited 0 with probes left on. The October `probes::updateMesh` signal 11 stays the paused Stage 1 item.
- A 3D hemisphere whose centre lies on one reflecting face is generated. `hemisphericalMassToCell` drops cells on the negative side of that face. Density stays 1630 kg/m³. The represented-mass error is the whole-cell stair step: 0.815 kg at 0.05 m (−18.5%, 4 cells), 1.0432 kg at 0.02 m (+4.32%, 80 cells), and 0.98452 kg at 0.01 m (−1.55%, 604 cells). An interior probe at 0.01 m kept 604 of 1208 ball centres and filled none below the plane. That is mass geometry on these meshes, not a blast-solution claim. The 2D dictionary does not write a normal.
- One short fixed-mesh hemisphere was run from the existing controls. Domain 0.2 m, cell 0.01 m, 20×20×20, 604 charge cells, 0.98452 kg. Initialize, Run, Interrupt, and Resume were used. The log contains two `Exec   : blastFoam` invocations. The first opens time 0 and writes through 15.677 µs. Resume opens that time and reaches 15.970 µs. There is no `FOAM FATAL`. `stage2_hemi3d_verify.py` re-reads that case and its criterion passes. A live viewport refresh was not checked. The pictures of the window are black.
- From 8 to 12 µs, `hemi_front_steps` writes every step of the level-4 hemisphere. It is a copy of `hemi_ref_L4` with the end time and the top-level write control changed. The startup mesh has 6464 level-4 cells. The refiner message belongs to the following written time. On all 136 steps with no refiner call, and on the 69 updated steps, the ground, axis, and 45° fronts stay inside the level-4 outer face. The smallest between-update face leads are 0.0934, 0.0937, and 0.1007 h0, about one and a half level-4 cells. One updated step keeps 5587 cells after refining to 6202 and unrefining back. The ground front at 9.9995 µs matches the baseline 10 µs ground front. The 45° face at that step does not, and the cell count is 6208 against 6382. This is that early window, not the gap between the 40 µs writes.
- `SolverRunner` was passing `verify_restart` to `build_execution_plan`, which does not take that argument. The worker thread raised `TypeError` and the process aborted with `0xC0000409` before `blastFoam` started. The extra argument was removed. The same unused argument was removed from the one-step preparation call.

Open. The decision each one still needs:
- Numerical convergence. One fixed mesh at the current finest spacing, 320 by 320 to 40 µs, was described and explicitly deferred. It is not started. Starting it needs a request to spend that run. One such mesh would remove adaptation as a variable. It would not by itself prove convergence.
- Coarsening behind an arbitrary front. The density-residual threshold is exhausted on the tested charge. A different indicator or a distance rule is a new mechanism and was not added.
- The 84.8 MPa keep-seed pulse. It is real in the probe file and absent from the baseline. Its cause is not identified. `beginUnrefine` stays off. A diagnostic rerun is not required to keep that default.
- Positive-phase impulse. Every impulse quoted through 40 µs is truncated. Closing the positive phase would be a longer run on a domain the wave has not left. It is not started.
- The gap between the saved 40 µs field writes. The 8 to 12 µs window was written every step and is listed above. An every-step write through 40 µs was not started.
- Physical agreement with the reference curves in the Validation tab. Not established. VIPER was not used to choose a mesh setting.

Stage 2 is not complete while the deferred convergence comparison and the unsolved coarsening capability remain open. New Validation views and LS-DYNA export remain other work.

## Run Plan — 5 Dec 2026

The Run Plan tab compares one physical setup on more than one mesh. The saved plan is `docs/reliability-capability-2026-11/stage2_run_plan.ggui.json`. Open it with Open Model, choose the Run Plan tab, check Run 1 and Run 2, select G1 and G33, and set the metric to peak overpressure. Reference run A is Run 1 and comparison run B is Run 2.

| Row | Mesh | What happened | Case | Clock |
| --- | --- | --- | --- | --- |
| Run 1 | AMR, base cell 0.013283 m, level 4, interval 3 | Reused | `_ggui_stage2/hemi_ivrep_3_a` | 363 s |
| Run 2 | AMR, same base and level, interval 12 | Reused | `_ggui_stage2/hemi_ivrep_12_a` | 197 s |
| Run 3 | Fixed, base cell 0.006641 m | Executed by the tab, then reused on reopen | `Work/Case_2D_20261205_133255` | 2 s |
| Run 4 | AMR, level 3, interval 3 | Left pending | none | — |

Run 1 and Run 2 change only the AMR update interval. The tab labels that pair a difference. On G1, 0.178514 m, the peak overpressure is 2.75915e7 Pa against 2.11419e7 Pa. The absolute difference is 6.44958e6 Pa and the signed deviation of Run 2 from Run 1 is −23.38%. On G33, 0.214413 m, the peaks are 2.27675e7 Pa and 2.04296e7 Pa, the absolute difference is 2.33794e6 Pa, and the deviation is −10.27%. Swapping A and B keeps the absolute difference and changes the G1 deviation to +30.51%, using Run 2 as the denominator. Those displayed peaks were recalculated from the probe files without the tab's metric function: G1 arrivals 24.394 µs and 25.311 µs, peaks 27591477.11 Pa and 21141899.69 Pa. The positive-phase impulse on both gauges is shown as truncated. The overpressure is still about 2 MPa at 40 µs, so the integral is not a completed positive-phase impulse. The farthest saved gauge has no arrival by 40 µs.

This is mesh sensitivity for one charge and one changed interval. It is not a numerical convergence result and it is not agreement with a Validation-tab reference. Interval 12 costs about half the clock time and lowers these peaks by roughly 10 to 23 percent. The existing default, interval 3, stays in place. The fixed row reaches 40 µs, but the current fixed-mesh generator writes `sphereToCell` rather than the hemisphere mass selector used by the two AMR cases, so its solution is not a refinement of those runs. Run 4 was not started.

The 320×320 fixed mesh of this hemisphere is still the smallest run that would remove adaptation as a variable. It was not started. One such run would not by itself prove convergence.

## Run Plan acceptance

The comparison above remains the Stage 2 mesh record. It is not re-adopted automatically. Reuse now requires the case's own evidence, and the hemisphere cases use `hemisphericalMassToCell` while a captured Sphere plan expects `sphericalMassToCell` or `sphereToCell`. The Run Plan tab no longer searches `_ggui_stage2`.

The project to open for the corrected tab is `docs/reliability-capability-2026-11/runplan_accept.ggui.json`. Its peaks are functional fixtures, not Stage 2 measurements. Open Model, choose that file, and open the Run Plan tab. Run A, Run B, and Run C are already checked and marked reused. The gauges East1, East2, North, and Up are selected. The metric is peak overpressure, tolerance is 5%, reference A is Run B, and comparison B is Run A. The last column is `Run A vs Run B (%)`.

East1 and North are both 0.1 m from the source at (0.4, 0.2, 0.3): East1 is (0.5, 0.2, 0.3) and North is (0.4, 0.2, 0.4). East2 is (0.7, 0.2, 0.3), 0.3 m along East1's ray. The plot connects East1 to East2. North and Up stay separate markers. East1 reads 100000, 110000, and 120000 Pa for Run A, Run B, and Run C. With A = Run A and B = Run B the absolute difference is 10000 Pa and the signed deviation is 10%. The saved pair is swapped, so the deviation is −9.091% and the absolute difference stays 10000 Pa. A fourth row, Different mass, points at a case whose charge mass is 2 kg. That case is not reused.

A separate GUI pass, recorded in `runplan_accept_gui.json`, used the ordinary 2D Initialise and exact END buttons on a 0.2 kg, 0.2 m domain, 0.008 m cell, ground burst, end time 5 µs. The case is `Case_2D_20261205_163854`. The 2D inputs and the empty plan were unchanged. The same setup was then run from Run Plan: fixed mesh `Case_2D_20261205_164554` and AMR level 1 `Case_2D_20261205_164611` both reached `End` and were marked completed, with fingerprints `296303e2068be59c` and `188161628763a3b0`. Running the same two rows again marked both reused and kept those cases. The 2D base case, probe, and settings were unchanged. `test_run_plan.py` and `test_stage2_acceptance.py` were run together: 27 tests, all passing. The 320×320 mesh was not started.

## Written specification

The comparison target is the written description. The reference images are not required.

The behaviour being compared is: a fine mesh inside and around the charge, several intermediate sizes between that mesh and the coarse base, refinement that advances with the wave and extends ahead of the front, a broad refined region near and behind the front, local unrefinement behind the front where the criteria allow it, and coarse cells in the distant region. An outer transition of about two to three base-cell widths is an investigation target, not a hard limit.

## Level counting

Installed blastFoam, `setRefinedFields.C`: a region's `level` is stored as `maxCellLevel` for the selected cells. The utility refines until cells reach that level. It does not add the level on top of an already refined mesh.

`fvMeshRefiner::setMaxCellLevel`: when no per-cell field is present, every cell's ceiling is `dynamicMeshDict` `maxRefinement`. Refinement proceeds while `cellLevel < maxRefinement`. That ceiling is also counted from the base mesh.

The first reconstruction therefore sets startup level 4 and runtime `maxRefinement` 4. Level 4 is `h0/16` (`D/160`). Level 5 would be `h0/32` (`D/320`). A later candidate can raise both numbers together. Raising only the runtime value would allow the wave to refine past the startup mesh. Raising startup without raising `maxRefinement` would ask for a level the runtime ceiling does not keep.

## Hemisphere

A Sphere still uses `V = M/ρ = (4/3) π R³`. Putting that sphere on the ground leaves the upper half in the domain, so the domain charge is about half of `M`. That is the existing ground-sphere behaviour and it was not changed.

A Hemisphere uses `V = M/ρ = (2/3) π R³`, so `R = (3M / (2 π ρ))^(1/3)`. `M` is the full hemisphere. The 10° wedge holds `M/36`. blastFoam's `hemisphericalMassToCell` uses the same radius formula (`cbrt(volume * 6/4/π)` in `hemisphericalMassToCell.H`) and then `sphereToCell`. On a mesh that starts at the ground, that sphere selection is the upper half.

The shape requires charge-centre height 0 and a reflecting bottom. Those are geometric conditions.

Sphere, Hemisphere, and Cylinder use the same physical methods. Ideal-Gas writes the user density and the same specific-energy pressure into a `sphereToCell` region for a sphere or hemisphere, and into a `cylinderToCell` region for a cylinder. The hemisphere radius is the hemisphere formula, not the full-sphere radius. JWL is unchanged: `sphericalMassToCell`, `hemisphericalMassToCell`, or `cylindericalMassToCell` when the startup seed refines, and the matching whole-cell selector on a fixed mesh. Switching shape does not change density, specific energy, or the selected method. Ideal-Gas has no detonation point, so the detonation-height control stays hidden for that method only.

Partial-cell remains optional, off by default, and limited to fixed-mesh Direct Charge. It is available for Sphere, Hemisphere, and Cylinder. On a fixed mesh of about `D/20`, the geometric overlap represents 0.99493 kg for each of the three shapes. The shortfall is the straight-wedge factor, about −0.507%, and the density stays 1630 kg/m³. AMR still does not use partial-cell initialization.

## First case

`Work\_ggui_stage2\hemi_ref_L4`. These settings are for this case. They are not new defaults.

| Input | Value |
| --- | --- |
| Mass | 1 kg, the full hemisphere. Sector mass is 1/36 kg |
| Density | 1630 kg/m³, not rescaled |
| Radius | 0.066413 m. A full sphere of the same mass and density would be 0.052715 m |
| Diameter | 0.132825 m |
| Domain | 0.265651 m by 0.265651 m, 20 by 20 base cells |
| Base cell | 0.013283 m (`D/10`), 20 by 20 divisions |
| Model | JWL, the existing production selection |
| Domain | 0.265651 m by 0.265651 m (`2D`) |
| Startup level | 4, manual |
| Runtime max level | 4 |
| Startup `nBufferLayers` | 5, the current GUI default, measured below |
| Runtime `nBufferLayers` | 2, the current GUI default, measured below |
| Refine and unrefine thresholds | both 0.1, the current GUI defaults |
| Bottom | Reflecting slip wall |
| Outer and top | Open |
| Wedge | 10° full angle, the existing axisymmetric construction |
| Initiation | `(0 0 0)`, with the existing activation radius |

## Initiation at the origin

`activationModel::detonationPoint::check` has two branches. When `radius` is greater than `SMALL`, it sums `alphaRho` over cells whose centres lie inside that radius. When `radius` is 0, it calls `mesh.findCell`. A point that lies on a node is not inside a cell, and that branch stops with “No cells will be activated”.

The generator already writes a radius for every JWL direct charge: `max(0.01, 3 * cell_size / 2^maxRefinement)`. On this mesh that expression is 0.01 m, because three level-4 cells are 0.0025 m. The radius was not enlarged and the point was not moved. The nearest refined cell centre is 0.69 mm from the origin, inside both the 0.01 m radius and the charge.

The solver log records `Initiation Points: 1((0 0 0))`, `Radii: 1(0.01)`, and `activating point (0 0 0)`. The first step ran. The origin is a mesh node, and that did not require a different point.

## Mesh before propagation

`setRefinedFields` produced 7042 cells. Density inside the charge is 1630 kg/m³ in every charge cell. The represented full-hemisphere mass is 1.00181 kg (+0.181%). At the prescribed specific energy of 4.29 MJ/kg, that mass carries 4.2978 MJ. Nothing was rescaled to force 1.000 kg.

| Level | Cells | Farthest cell centre |
| --- | --- | --- |
| 4 | 6464 | 5.76 `h0` |
| 3 | 120 | 5.99 `h0` |
| 2 | 66 | 6.44 `h0` |
| 1 | 31 | 7.29 `h0` |
| 0 | 361 | 27.5 `h0` (domain corner) |

The charge radius is 5.0 `h0`. All 5045 charge cells are level 4. The fine region extends about 0.76 `h0` past the charge. Levels 3, 2, and 1 form the connection to the base mesh. The gap from the outermost level-4 centre to the innermost level-0 centre is 1.34 `h0`. The startup buffer of 5 did not fill the 20 by 20 domain.

## Propagation with the default buffers

The front is the farthest ground or axis cell whose pressure exceeds 1.5 atm. `h0 = D/10` and the domain side is 20 `h0`, so `0.25L`, `0.50L`, and `0.80L` are 5, 10, and 16 `h0`.

| Time | Cells | Front | Level-4 extent | Level-4 cells | Level-0 cells |
| --- | --- | --- | --- | --- | --- |
| 10 µs | 6382 | 6.09 `h0` | 6.54 `h0` | 5348 | 353 |
| 20 µs | 28075 | 11.59 `h0` | 12.08 `h0` | 27336 | 264 |
| 30 µs | 49669 | 15.53 `h0` | 16.13 `h0` | 48660 | 168 |
| 40 µs | 73324 | 19.41 `h0` | 19.59 `h0` | 72260 | 72 |
| 70 µs | 100621 | at the boundary | 27.58 `h0` | 100148 | 0 |
| 100 µs | 98515 | at the boundary | 28.19 `h0` | 97764 | 0 |

The run reached the requested end time of 100 µs and exited normally. Solver clock time was 1407 s. The peak written size was 100621 cells at 70 µs.

Until the front arrives, level 4 stays about 0.5–0.6 `h0` ahead of it and the intermediate levels form a shell about 1.5 `h0` thick. That is short of the 2–3 `h0` investigation target. The shell is the 2:1 cascade from level 4 to level 0. `nBufferLayers` adds cells at the current level; it does not insert a gentler jump than one level between neighbours.

The front reaches the boundary between 30 and 40 µs. After that the remaining coarse cells are refined. At 70 µs the base level is gone and 100148 of 100621 cells are level 4. By 100 µs a little unrefinement has returned near the centre: 3 cells at level 1, 121 at level 2, and 627 at level 3, against 97764 cells still at level 4. The distant region is not coarse once the front has crossed this 20-cell domain.

Before the wave had a gradient, the runtime criterion unrefined the uniform charge: 7042 → 3160 → 2317 → 2161 cells. The wave then rebuilt the level-4 region. With both thresholds at 0.1, the criteria do not release a broad region behind the front.

`min(p)` and `min(T)` reached 0 while the wave was strong. At 100 µs the minimum pressure was 26.8 kPa and the minimum temperature was 352 K. That recovery is a solution observation, not a mesh result. The level-5 candidate was not started. On this domain the level-4 run already refined essentially every cell, so a finer ceiling would multiply that cost without a coarse far field to preserve.

## Restrictions

Removed: Ideal-Gas no longer forces a sphere or hides the shape control, and Hemisphere is no longer excluded from fixed-mesh partial-cell. Both were GUI policy. The solver accepts the same Ideal-Gas state in a hemisphere or cylinder region, and the partial-cell overlap applies with the hemisphere radius.

Kept, with the condition that requires them:

- Hemisphere height 0 and a reflecting bottom. A raised hemisphere is a different geometry.
- Detonation height hidden for Ideal-Gas. That method has no activation model.
- Startup seed hidden for Ideal-Gas. There is no explosive volume fraction to seed. Runtime AMR is still selected by the mesh mode.
- Partial-cell hidden for Dynamic Mesh and From 1D. The supported scope is unchanged.
- The activation radius formula. The origin case works with the existing value.

The startup buffer of 5 and the runtime buffer of 2 were measured, not adopted as a tuned result and not changed.

## Task matrix — 10 Nov, after the inspection window

Stage 1 stays paused. `hemi_ref_L4` is the completed 100 µs reconstruction. `hemi_ref_L4_inspect` is a separate stopped partial run: latest time 4.107e-5 s, `stopAt writeNow`, `endTime` still 0.0001. Its 10 µs and 40 µs meshes match `hemi_ref_L4`. It was not continued.

| Item | State |
| --- | --- |
| Hemisphere / Sphere / Cylinder share Ideal-Gas and JWL on 2D | Done earlier |
| Origin initiation, activation radius 0.01 m on the level-4 reconstruction | Done earlier |
| Threshold meaning read from the installed solver | Done |
| Indicator measured on the saved meshes | Done |
| Separate cases for early unrefine, threshold split, domain size, base cell = D | Done |
| Runtime buffer and refine interval | Measured at 10 µs. Neither is a new default |
| 3D Hemisphere | Kept off. The installed selector does not clip to a half-space |
| GPU acceleration | Not available in this solver. The machine has an RTX 5060; blastFoam has no CUDA path |
| `probes::updateMesh` signal 11 | Still the paused Stage 1 item. Balance off is not a fix |

## Threshold semantics

`densityGradient::update` builds a dimensionless curvature residual. `errorEstimator::normalize` then maps it before the refiner runs:

- residual below `unrefineLevel` becomes −1 (unrefine)
- residual above `lowerRefineLevel` and below `upperRefineLevel` becomes +1 (refine)
- the closed interval between the two thresholds becomes 0 (hold)

`adaptiveFvMesh` passes that −1/0/1 field into the refiner. The refiner's own numeric defaults are not the dictionary values. A hold band exists only when `unrefineLevel` is below `lowerRefineLevel`. With both values at 0.1, a uniform field (residual 0) is unrefined and any residual above 0.1 is refined. Raising `unrefineLevel` unrefines more cells. Lowering it keeps more cells.

## Indicator on the saved 2D-domain run

Residual before normalization, `hemi_ref_L4`. The far region is more than 3 base cells ahead of the front.

| Time | Front | Behind, median / fraction above 0.1 | Front, median | Far, level 0 |
| --- | --- | --- | --- | --- |
| 10 µs | 6.09 h0 | 0.83 / 1.00 | 1.48 | 336 cells |
| 20 µs | 11.59 h0 | 0.72 / 0.999 | 0.80 | 230 cells |
| 40 µs | 19.41 h0 | 0.78 / 0.992 | 0.69 | 38 cells |
| 100 µs | at the boundary | 0.32 / 0.944 | 0.55 | none |

The wake and the front overlap. A higher unrefine threshold cannot release only the wake. Ahead of the front the residual is about 0, so the far field stays coarse until the front arrives. On this 20-cell domain the front arrives between 30 and 40 µs.

At 10 µs the ground transition from the outer level-4 centre (6.27 h0) to the inner level-0 centre (8.38 h0) is about 2.1 h0. Levels 2 and 3 also occur inside the charge because the startup mesh was unrefined before the wave rebuilt it. A 2:1 hex cascade cannot make that shell several base cells thick; `nBufferLayers` adds cells at the marked level.

## Controlled cases

Same charge, density, energy, initiation point, and production JWL as `hemi_ref_L4`. New directories under `Work\_ggui_stage2`. Initialization was 10–12 s wall in each case, including `writeCellVolumes`. Host: Intel i7-14700HX, 14 cores, WSL reporting 15 GiB. One rank. No load balancing.

| Case | Change | Result |
| --- | --- | --- |
| `hemi_keep_seed` | `beginUnrefine 1e-5`, end 12 µs | Mesh stays 7042 cells at 2 µs and 7270 at 8 µs. All 5047 charge cells are still level 4 at 8 µs. At 10 µs, when unrefine is first allowed, the mesh is 9529 cells with 8912 at level 4. The baseline at 10 µs was 6382 cells with 5348 at level 4, after falling to 2161. Solve wall 23 s. Init mass 1.00181 kg at 1630 kg/m³ |
| `hemi_hold_band` | unrefine 1.0, refine 1.5, `beginUnrefine 5e-6`, end 20 µs | Preserved until 5 µs, then the charge was coarsened. At 20 µs: 5560 cells and 26 s, against the baseline 28075 cells and 71 s. Charge cells are levels 0–2 only. The cost fell because the charge resolution was removed |
| `hemi_domain_4d` | domain side 4D, 40 by 40 base, same thresholds, end 20 µs | Init 8242 cells: the same 6464 level-4 cells as the 2D domain, plus 1561 level-0 cells. At 20 µs: 29260 cells, 27300 at level 4, 1464 still at level 0. The baseline at 20 µs had 27336 level-4 cells and 264 level-0 cells. Solve wall 85 s against 71 s. The coarse exterior survives when the boundary is farther out |
| `hemi_base_eq_d` | base cell = D, domain 4D, 4 by 4 base, level 4, end 5 µs | Init 319 cells, 52 charge cells, all level 4, density 1630 kg/m³, represented mass 1.049 kg. The existing activation-radius formula becomes 0.0249 m because `3 * cell / 2^4` exceeds 0.01 m. The point stays `(0 0 0)`. At 5 µs the charge cells are still level 4 and 13 level-0 cells remain. Solve wall 1.1 s |

`beginUnrefine` is the control that keeps the startup charge. It was not made a default. The higher thresholds were not adopted. The 4D domain was not adopted. Snapshots, without mirroring, are in `stage2-meshes/`.

The startup-unrefine paragraph is no longer drawn in the Info panel. The mass and indicator calculations are unchanged, and the threshold tooltips still state the normalize rules. Nothing is written differently unless the user enables Begin unrefine or edits a threshold.

## Buffer and refine interval

Both cases use the reconstruction charge and the default thresholds. Only the named runtime entry differs. Compared at 10 µs with the original run, whose front is 6.09 `h0` and whose level-4 region extends 0.45 `h0` ahead of it.

| Case | Setting | Cells | Level 4 | Front | Level-4 lead | Solve |
| --- | --- | --- | --- | --- | --- | --- |
| `hemi_ref_L4` | buffer 2, interval 3 | 6382 | 5348 | 6.09 `h0` | 0.45 `h0` | 14 s |
| `hemi_buffer_6` | runtime `nBufferLayers` 6 | 8053 | 7132 | 6.09 `h0` | 0.61 `h0` | 17 s |
| `hemi_interval_12` | refine and unrefine every 12 steps | 7285 | 6376 | 6.76 `h0` | 0.22 `h0` | 10 s |

The startup `setFields` buffer stays 5 in both new cases. Raising the runtime buffer from 2 to 6 adds fine cells at the front: the lead grows by 0.16 `h0` and the level-0 count stays 351 against 353. It does not build a transition several base cells wide. Updating the mesh every 12 steps instead of every 3 leaves the fine region only 0.22 `h0` ahead of the front. The defaults were not changed.

## Why 3D Hemisphere stays out

`hemisphericalMassToCell` computes the hemisphere radius and then calls `sphereToCell`. It does not cut the selection at a plane. `calcAngleFraction` returns 1 on a mesh that is not a wedge, so the mass check treats the selected volume as the whole charge. On the axisymmetric ground mesh the domain itself is the upper half, and the represented mass is 1.00181 kg. On a 3D box that continues below the centre, the same selector would fill a full sphere of that radius. The shape is therefore available in Cylindrical 2D, where the ground mesh supplies the missing half-space. It is not added to General 3D.

## GPU

The host has an NVIDIA GeForce RTX 5060 Laptop GPU with 8151 MiB. The installed blastFoam sources contain no CUDA path. Turning that GPU on would be an engine port, not a GGUI setting. No GPU run was attempted.

## Zero pressure and temperature

`thermoModel::p` calls the equation of state with limiting on, and JWL, ideal gas, and Birch–Murnaghan return `max(p, 0)` in that mode. `ePolynomial` temperature returns `max(T, 0)`. The printed minima are those limited fields.

On `hemi_ref_L4` the first exact zero is pressure at 13.2 µs and temperature at 13.4 µs. The 20 µs file has 417 cells at p = 0, nearest 9.21 h0, with the front at 11.59 h0. Temperature has 26 exact zeros, nearest 9.70 h0. At 100 µs there are no exact zeros: minimum pressure 26.8 kPa, minimum temperature 352 K. The floor is active behind the front while the wave is strong. A normal exit does not mean the floor was unused. No equation of state was changed.

## Performance of the existing 100 µs run

One rank, same host. Clock time is the solver's `ClockTime`.

| Time | Cells | Clock |
| --- | --- | --- |
| 10 µs | 6382 | 14 s |
| 20 µs | 28075 | 71 s |
| 40 µs | 73324 | 363 s |
| 70 µs | 100621 | 962 s |
| 100 µs | 98515 | 1407 s |

2723 steps. Median step CPU 0.39 s, maximum 2.38 s. The cost follows the refined-cell count. Initialization of both the 319-cell and 7042-cell cases was about 11 s wall, so process and WSL startup dominate case setup at this size. Parallel AMR and GPU execution were not remeasured. Load balancing remains off in these serial cases and is not a fix for the unreproduced `probes::updateMesh` signal 11.

## Restrictions still in place

Kept, because the solver requires them or they are not a universal mesh policy:

- Capture backup radius `max(1.05 R, 1.5 times the half-diagonal)`. It only makes `setRefinedFields` select a cell. Mass still comes from the mass keyword.
- Activation radius `max(0.01, 3 * cell / 2^level)`. On the reconstruction it is 0.01 m. On `hemi_base_eq_d` the same formula is 0.0249 m.
- 2D level spins stop at 8. 3D startup refinement is capped at 6 and will say so when capture still fails.
- Estimator list is `densityGradient` only. The other installed estimators were not given a GUI path in this batch.
- 3D has no Hemisphere. The startup-capture split still accepts Sphere and Cylinder only.

Removed earlier: Ideal-Gas no longer forces a sphere, and fixed-mesh partial-cell is no longer hidden for a hemisphere.

## Cases and what each one actually finished

All of these are under `Work\_ggui_stage2`. Completion is the last written time and `stopAt`, not the value of `endTime` by itself.

| Case | What differs | stopAt | Last written time | State |
| --- | --- | --- | --- | --- |
| `hemi_ref_L4` | reconstruction defaults: runtime buffer 2, interval 3, thresholds 0.1, no `beginUnrefine` | `endTime` | `0.0001` | Finished. Exit 0. Clock 1407 s |
| `hemi_ref_L4_inspect` | same geometry | `writeNow` | `4.107363455e-05` | Stopped. `endTime` is still `0.0001`. Not continued |
| `hemi_keep_seed` | `beginUnrefine 1e-5` only | `endTime` | `4e-05` | The first solve stopped at `1.2e-05`. Its log is `log.blastFoam.before_0`. The OpenFOAM time directories from that solve were no longer on disk; the VTK export was. The extension solved again from time 0 to 40 µs. Wall 421 s, exit 0. Cell counts at 8, 10, and 12 µs match the preserved log |
| `hemi_buffer_6` | runtime `nBufferLayers` 6 | `endTime` | `1e-05` | Preliminary. One saved time |
| `hemi_interval_12` | interval 12 | `endTime` | `1e-05` | Preliminary. Left as the 10 µs record. A resume from that time crashed; see below |
| `hemi_interval_12_long` | same interval, end 40 µs, new directory | `endTime` | `4e-05` | Finished. Init 1.17 s, solve 241 s |
| `hemi_domain_4d` | domain side 4D, end 20 µs | `endTime` | `2e-05` | Finished short record. A resume crashed |
| `hemi_domain_4d_long` | same domain, end 40 µs, new directory | `endTime` | `4e-05` | Finished. Init 1.22 s, solve 432 s |

The first resumes of `hemi_interval_12` and `hemi_domain_4d` crashed in `probes::updateMesh` → `findCell` → `findTet`. Those two cases were left as the completed short records. The copies used to find and check the fix are `hemi_interval_12_crash_repro` and `hemi_domain_4d_crash_repro`. A run that starts at time 0, including the long cases, does not hit this crash. The October `probes::updateMesh` signal 11 stays the paused Stage 1 item: the same function is on the stack, and that is not evidence of the same cause.

Defaults are unchanged. Buffer 6 and interval 12 remain experiments.

## What keep-seed changes

`beginUnrefine` is read only by `fvMeshRefiner::canUnrefine`. Unrefinement returns false while the time is below that value. Refinement is not gated. `setRefinedFields` does not read the keyword, so initialization is the same 7042-cell mesh as the baseline: 6464 cells at level 4, represented mass 1.0018146 kg, density 1630 kg/m³ in every charge cell.

On the extended solve the charge radius stays entirely at level 4 through the 10 µs file (5045 cells). The detonation has left the charge by then: the 1.5-atm front is at 6.59 h0, and the integrated `rhoE` has reached the plateau it holds afterwards. The first unrefine is the step after 10 µs. The preserved log records it: 9619 cells refined, then 6943 after unrefine. The 12 µs file is after that release. Cells whose centres are still inside the original charge are no longer all level 4: 2213 at level 4 and 132 at levels 0–3, and the count is lower because coarse cells replace several fine ones. By 20 µs that interior is mostly level 4 again (4313 of the cells inside the charge radius). By 40 µs the whole mesh is 73618 cells against the baseline's 73324. The later meshes converge. Protection does not have to stay on, and it was not left on: after 10 µs the same 0.1 threshold decides.

Ten microseconds is this charge's transit time, about `R / 6930 m/s`. It is not a general default. The user control remains `beginUnrefine`. An automatic release would have to follow the reaction front; that was not added.

## Mass and energy across the mesh changes

Explosive mass is `36 * sum(alpha.c4 * rho.c4 * V)` over the wedge. It is not divided by a target mass. On `hemi_keep_seed` it is 1.0018146 kg at 8, 10, 12, 20, 30, and 40 µs, including the release unrefine. The same value holds on the baseline through 40 µs and on the 4D domain through 40 µs. At 70 µs on the small domain it is 0.885 kg, and at 100 µs 0.658 kg, because products have left through the transmissive boundary. The 4D domain has not reached its boundary at 40 µs, and the mass is still 1.0018146 kg.

`rhoE` is the mixture energy density. It rises while the charge reacts: 4.582 MJ at 8 µs on the keep-seed wedge-revolved integral, then 4.958 MJ at 10 µs. From 10 µs to 40 µs it stays on that plateau (4.958 to 4.961 MJ). On the 4D domain the plateau is 5.051 MJ from 10 µs to 40 µs; the extra is the larger air mass, not a different charge. The 5 µs value on that domain is 1.568 MJ, which is before the detonation has crossed the charge. Nothing was rescaled.

## Front, margin, and the far field

The front is the farthest ground cell (`y < h0`) or axis cell (`r < h0`) whose pressure exceeds 1.5 atm. The level-4 extent is the farthest level-4 cell centre. The lead is the difference. `h0 = D/10 = 0.01328 m`.

| Case | Time | Front | Level-4 lead | Level 4 | Level 0 | Cells inside the charge at level 4 |
| --- | --- | --- | --- | --- | --- | --- |
| `hemi_ref_L4` | 10 µs | 6.09 h0 | 0.45 h0 | 5348 | 353 | 2265, mixed with coarser cells |
| `hemi_keep_seed` | 10 µs | 6.59 h0 | 0.20 h0 | 8912 | 348 | 5045, all of them |
| `hemi_ref_L4` | 20 µs | 11.59 h0 | 0.49 h0 | 27336 | 264 | 4233 |
| `hemi_keep_seed` | 20 µs | 11.61 h0 | 0.68 h0 | 28004 | 261 | 4313 |
| `hemi_domain_4d_long` | 20 µs | 11.59 h0 | 0.49 h0 | 27300 | 1464 | 4209 |
| `hemi_interval_12_long` | 20 µs | 11.43 h0 | 0.91 h0 | 27500 | 260 | 4249 |
| `hemi_ref_L4` | 40 µs | 19.41 h0 | 0.19 h0 | 72260 | 72 | 3517 |
| `hemi_keep_seed` | 40 µs | 18.71 h0 | 1.17 h0 | 72524 | 67 | 3177 |
| `hemi_interval_12_long` | 40 µs | 18.47 h0 | 1.12 h0 | 70460 | 68 | 2433 |
| `hemi_domain_4d_long` | 40 µs | 19.41 h0 | 0.15 h0 | 72256 | 1269 | 3465 |

On the 20 h0 domain the level-0 count collapses once the front reaches the boundary. On the 40 h0 domain, at the same front position of 19.41 h0, 1269 level-0 cells remain and the level-4 count matches the small domain (72256 against 72260). The lost coarse cells on the reconstruction are the boundary arriving, not a refusal to coarsen the exterior.

Cells more than 2 h0 behind the front are still almost all level 4 at 20 and 40 µs on every case. The wake residual stays above 0.1, so the 0.1 unrefine threshold does not release that region. That agrees with the earlier indicator table. Lowering the unrefine threshold would keep still more cells.

The 10 µs interval-12 lead of 0.22 h0 does not persist. At 20 µs the same setting leads by 0.91 h0, and at 40 µs by 1.12 h0. A single snapshot between adaptations understated the margin. The 40 µs lead on the 4D domain is only 0.15 h0, about two level-4 cells. The front is still inside the finest region at every saved time, and the margin between adaptations is thin.

## Transition layers

The outer band is measured on ground cells, from the outermost level-4 centre outward. It is not inferred from the level-0 count.

At 10 µs on the baseline the first level-0 ground cell is 2.17 h0 outside the level-4 edge. The level-3 ground cells in that band span 0.08 to 0.22 h0 past the edge, level 2 spans 0.38 to 0.65 h0, and level 1 spans 0.98 to 1.53 h0. Each intermediate level is about one cell thick. The same thin cascade appears on keep-seed, buffer 6, interval 12, and the 4D domain. Buffer 6 moves the level-4 edge out by 0.16 h0 and leaves the level-0 count at 351. It thickens the fine region. It does not add a wider graded band.

`nBufferLayers` is applied as both the refine and the unrefine buffer unless the specific keys are set. `setRefinedFields` extends the startup region by marking neighbours at the same level. Hex refinement then enforces a 2:1 jump, so the path from level 4 to level 0 is one cell of each intermediate level. No GGUI setting inserts extra cells of levels 1–3. The 2–3 h0 figure is the width of that whole cascade, and the saved meshes already have it. It is not a verified source default and it was not written into the dictionaries.

`hemi_base_eq_d` keeps the 52 charge cells at level 4 through 5 µs when the base cell equals the charge diameter. The represented mass is 1.049 kg because the stair-step at that spacing is larger. Density is still 1630 kg/m³. The activation radius from the existing formula is 0.0249 m. The point is still `(0 0 0)`.

## Performance

Host LenovoPC, Intel i7-14700HX, 14 cores / 28 threads, WSL reporting 15 GiB. Every new solve is one rank. `loadBalance` is `balance no`. The log has no separate timer for adaptation or for writing fields.

| Run | Init wall | Solve wall | Solve CPU | Cells at 40 µs |
| --- | --- | --- | --- | --- |
| `hemi_ref_L4` to 40 µs | cold init was about 11 s | clock 363 s | included in the 1405 s full run | 73324 |
| `hemi_keep_seed` to 40 µs | time 0 already existed | 421 s | 409 s | 73618 |
| `hemi_interval_12_long` | 1.17 s, WSL already warm | 241 s | 240 s | 71836 |
| `hemi_domain_4d_long` | 1.22 s, warm | 432 s | 431 s | 74548 |

The warm initializations are an order of magnitude under the earlier cold ones, so the 11 s figure is process and WSL startup, not the 7042-cell refinement. These solves were not repeated, so the 241 s against 363 s is one pair. It lines up with the adaptation count: 116 steps follow a mesh change in the interval-12 run, against several hundred when the interval is 3. The final meshes differ by a few percent. Interval 12 is not adopted. Keep-seed is slower and ends on the same mesh; its benefit is the first 10 µs.

On the finished 100 µs baseline, 908 steps follow a refine or unrefine line and account for 945 s of the following `ExecutionTime` deltas. The other 1817 steps account for 460 s. Those deltas mix the mesh change with the next flux step. They are not a pure adaptation cost. There is no `Writing` line to split the output. Viewer loading was not given its own timer in this batch.

Zero pressure on these runs is the equation-of-state floor, behind the front. On the 4D domain at 40 µs there are 439 cells at p = 0, the nearest 15.2 h0 while the front is at 19.4 h0. They are not in the charge. The same floor is present on the keep-seed and interval runs. Those runs are usable as mesh comparisons. They are not clean baselines for a quantity that depends on the limited pressure or temperature.

CPU parallelism was not remeasured. The earlier two-rank AMR result still stands: refinement without redistribution when balancing is off, and the probe crash is not cured by turning balancing off. Load balancing stays off in these serial cases.

A GPU port is not started. The machine has an RTX 5060 Laptop GPU with 8151 MiB and the installed sources have no CUDA path. The work that dominates these runs is mesh adaptation and the flux step on the refined cells, plus OpenFOAM field IO. A realistic first port would be the per-cell equation of state and the flux on a fixed mesh. Adaptive topology, load balancing, and the case writer would remain on the CPU. An 8 GiB laptop GPU does not change that split. No engine rewrite was begun.

## 3D hemisphere

`hemisphericalMassToCell::applyToSet` calls `sphereToCell::applyToSet` and then `checkMass`. The radius is `cbrt(3V / 2π)`, so the ball has twice the hemisphere volume. `checkMass` warns when the selected mass differs by more than 10 percent. It does not change density. `calcAngleFraction` returns 1 when the mesh is not a wedge. On a 3D box that extends below the centre, the selector fills that lower half at the user density and the represented mass is about twice the requested hemisphere.

There is no half-space mass source in the installed cell sources. A later `boxToCell` could clear `z` below the centre, but `setRefinedFields` assigns a region with no `level` the global maximum level. A clearing box without an explicit level 0 would refine the lower domain. That workaround was not added. Hemisphere stays out of General 3D. Cylindrical 2D is unchanged: the ground mesh is the half-space, and the represented mass is 1.00181 kg.

VIPER was not used to set a threshold or a mass. The installed solver's normalize rules and these runs decide the mesh settings. No VIPER number was copied.

## AMR restart crash

The failing step is the first refine or unrefine after `blastFoam` is opened on a time directory that already contains `polyMesh/tetBasePtIs`. Both original failures were that step: `hemi_interval_12` had reached `endTime` 10 µs, and `hemi_domain_4d` had reached `endTime` 20 µs. Each was resumed with `startFrom latestTime`, the same `validationGauges2d` probes, and a later `endTime`. The logs are `log.blastFoam.extend` in those two cases. The meshes were not overwritten. The stack is `probes::updateMesh` → `findElements` → `findCell` → `findTet`.

`polyMesh::updateMesh` clears the in-memory tet decomposition and then notifies function objects. The next `tetBasePtIs()` builds a `labelIOList` with `READ_IF_PRESENT` at `mesh.instance()`. That instance stays at the time where the mesh object was constructed. On a restart that time is the saved directory, and the file is there, so the old list is read back. It is not recomputed for the refined mesh. `findTet` then indexes a face past the end of the list. A diagnostic on the interval copy printed `tetBase=29371` while the refined mesh had 38802 faces; 29371 is the face count stored in `1e-05/polyMesh/owner`. A run opened at time 0 keeps `instance()` at `0`. `0/polyMesh` has no `tetBasePtIs`, so every rebuild is computed and those runs do not crash. The mesh topology itself was legal: 0 bad point references, 0 bad face references, 0 faces shorter than 3.

Clearing the primitive geometry while `fvMesh::V()` still aliases the volume array was tried and reverted. It moved the segfault earlier and was a use-after-free, not the restart cause. Disabling probes, AMR, or balancing was not used.

The fix is in `fvMeshHexRefiner` and in the poly `refinement` path. Before `updateMesh`, and again after the primitive geometry is dropped, the refiner removes `<mesh instance>/polyMesh/tetBasePtIs` and clears the tet-base and cell-tree caches. Probe locations stay fixed. The search runs after the centres match the new mesh, so it builds a decomposition of that mesh. `libblastDynamicMesh.so` was rebuilt. The written `2e-05/polyMesh/tetBasePtIs` on the interval copy has 113601 entries, the same as that mesh's face count. The stale file at `1e-05` on the copy was removed by this step; the original `hemi_interval_12` and `hemi_domain_4d` still have theirs.

Verified resumes, probes left enabled, one rank, `loadBalance` off:

| Case | Start mesh | New end | Result |
| --- | --- | --- | --- |
| `hemi_interval_12_crash_repro` | completed 10 µs, 7285 cells | 20 µs | Exit 0 in 34 s. 28336 cells. Fresh `hemi_interval_12_long` at 20 µs has 28366 cells and `max(p)` 4.71167e9; the resume has `max(p)` 4.71148e9 |
| `hemi_domain_4d_crash_repro` | completed 20 µs, 29260 cells, identical to `hemi_domain_4d_long` | 30 µs | Exit 0 in 130 s. The old crash step, refine 31318 → 31663, completed. 30 µs has 51124 cells against 51046 on the fresh run |
| `hemi_interval_12_interrupt` | copy of the preserved 10 µs case | interrupted, then 30 µs | `stopAt writeNow` was published after the file-monitor skew. The log says it re-read `controlDict` and stopped at `2.218081353e-05`, 32692 cells. The resume log starts `Create mesh for time = 2.218081353e-05`, refines, and reaches 30 µs, 49408 cells, exit 0 |

OpenFOAM's `timeStamp` monitor treats a `controlDict` change as unmodified unless its mtime is more than `fileModificationSkew` (10 s) newer than the watched copy. A `writeNow` published inside that window is ignored. The interrupt above was published after 12 s.

Probe files were not removed. On the domain resume the 66 gauge locations match across the restart. The sample at 20 µs is identical on both sides of the join (difference 0; the gauges are still at 101325 Pa because the front has not reached 0.178 m). The resumed file then records 355 samples through 30 µs, and 10 gauges leave ambient. Gauge 0 at 25 µs is 2.669e7 Pa against 2.659e7 Pa on the fresh run (0.4%). At 30 µs the same gauge is 6.38e6 Pa against 6.58e6 Pa (3.2%) on meshes that differ by 78 cells. On the interval resume the 66 locations match and the series runs from 10 µs to 20 µs; those gauges are still ahead of the front, so every value stays 101325 Pa. The interrupt series continues in a new file from `2.218081353e-05` to 30 µs.

The visible 2D window was opened on `hemi_interval_12_crash_repro` without starting `blastFoam`. Selecting `1e-05` loaded 7285 owner cells and 7285 surface cells from that time's `polyMesh`. Selecting `2e-05` loaded 28336 and 28336. Selecting `1e-05` again returned to 7285. The window was then left on `2e-05` with field `p`, mirror off, and mesh lines on. The info panel showed 28,336 total cells, and the colour scale ran from 0 to 4.71e9, the same peak as the solver log. A notice that `cellLevel` is unavailable at time 0 remained on the panel; `cellLevel` is not a saved solver field.

## Task matrix — 10 Nov, after the 40 µs comparisons

Stage 1 stays paused. The earlier matrix in this file is the previous checkpoint.

| Item | State |
| --- | --- |
| Baseline `hemi_ref_L4` and stopped `hemi_ref_L4_inspect` preserved | Done |
| `beginUnrefine` explained and followed through release to 40 µs | Done. Not a default. 10 µs is this charge's transit time |
| Mass and `rhoE` across the early mesh changes | Done. Mass holds at 1.00181 kg until the wave leaves the domain |
| Larger domain through 40 µs | Done on `hemi_domain_4d_long`. Coarse far field remains. Wake stays fine |
| Interval 3 versus 12 past the 10 µs snapshot | Done on `hemi_interval_12_long`. Similar mesh, one faster run. Not a default |
| Buffer 6 | Preliminary, 10 µs only. It thickens level 4 and does not widen levels 1–3 |
| Transition width of levels 1–3 | Measured. One cell of each level. No dictionary change |
| Base cell equal to the charge diameter | Done earlier on `hemi_base_eq_d` |
| 3D hemisphere geometric clip | Blocked. The installed selector fills a full ball and does not change density |
| GPU | Feasibility only. No port |
| AMR restart crash in `probes::findCell` | Fixed in the hex and poly refiners. Confirmed on both completed-case resumes and on an interrupt/resume. Probes stay on. The October signal 11 is not this cause |
| Visible GUI check of the 40 µs keep-seed mesh | Done. The open window shows time `4e-05`, 73618 owner cells and 73618 surface cells from that time's polyMesh, field `cellLevel`, mirror off, mesh lines on, `beginUnrefine` 1e-5, no dialog. The info panel still quotes the base-mesh centre count of 1.027 kg because this case has no stored measured-mass record. The field integral is 1.00181 kg |

## A–E checkpoint — 13 Nov

Stage 1 stays paused. No default was changed. The 3D hemisphere selector was not started. Preserved cases were only read. The new directories are `hemi_ivrep_3_a`, `hemi_ivrep_12_a`, `hemi_ivrep_12_b`, `hemi_ivrep_3_b`, `hemi_ivrep_3_c`, and `hemi_ivrep_12_c`, run in that order. None failed.

Evidence: `stage2_remaining_measures.json`, `stage2_interval_repeats.json`, `stage2_error_bands.json`, `stage2_audit_read.py`, each new case's `log.blastFoam`, `hemi_keep_seed/log.blastFoam.extend`, and `postProcessing/validationGauges2d/0/p`. The density residual is built from `rho` in `densityGradient::update`, not from pressure.

### A. Startup protection — comparison done, default retained, cause of the late pulse open

`hemi_keep_seed` against `hemi_ref_L4`, gauges through 40 µs. The positive phase is still open at 40 µs on the inner gauges. Every impulse number below is a truncated impulse: the integral of `max(p − 101325, 0)` from 0 to 40 µs. It is not the full positive-phase impulse. Sixty-six gauges run from 0.1785 m to 0.2590 m. Both probe files sample every time step, so the peak and the truncated impulse are not limited by the field write interval. The field files are: keep-seed every 2 µs, baseline every 10 µs.

On the innermost gauge the baseline peak is 27.69 MPa and the delayed-unrefine run is 24.78 MPa (−10.5%). Truncated impulse is 108.8 Pa·s against 104.2 Pa·s (−4.3%). Across the 37 gauges inside 0.22 m the median peak change is −7.5% and the median truncated-impulse change is +0.3%. That spread is not a demonstrated benefit, and it is not evidence that the delay is unnecessary. Gauges at 0.186–0.193 m on the delayed run rise again near 39 µs. The audit of that pulse is below. The delayed run's own log, `log.blastFoam.extend`, ends at ExecutionTime 409.11 s and ClockTime 409 s. The earlier 421 s was the host timer around that invocation. The baseline reaches 40 µs at ExecutionTime 362.67 s and ClockTime 363 s inside its 100 µs log. Ten microseconds remains this charge's `R/6930` transit time. It is not a default and it is not applied to Ideal-Gas.

### B. Coarsening behind the front — this threshold is exhausted, the capability is not solved

The saved residuals on `hemi_ref_L4` already overlap. Behind the front the median residual is 0.83 at 10 µs, 0.72 at 20 µs, and 0.78 at 40 µs, and 99–100% of those cells are above 0.1. The front median at those times is 1.48, 0.80, and 0.69. At 40 µs the front median is below the wake median, so no `unrefineLevel` can release the wake and keep the front. Raising the threshold unrefines more cells everywhere. `hemi_hold_band` did that and removed the charge resolution: 5560 cells and 26 s at 20 µs, against 28075 cells and 71 s, with the charge at levels 0–2 only.

On the 40 µs ground line, cells more than 2 h0 behind the front are still 4016 at level 4 and 84 at level 3. A distance-based or second-field unrefine rule was not added.

### C. Full-front width — saved times only, no change

Ground, a ±8° band about 45°, and the axis, on the saved meshes. The front is the farthest sector cell above 1.5 atm. The level-4 edge is the outermost level-4 centre in that sector, and the outer face is the outermost face of that cell. At every written time that was measured, including buffer 6 and interval 12, the sector front was inside that face. Nothing was saved between writes, and nothing was saved between adaptations, so these sectors do not show that the front stayed inside level 4 between updates. No extra solve was run.

At 10 µs on the baseline ground line the level-4 centre is at 6.20 h0 and the first level-0 centre is 2.17 h0 farther out. The centres past that edge span 0.14 h0 at level 3, 0.27 h0 at level 2, and 0.55 h0 at level 1, which is about one cell of each level (`h0/8`, `h0/4`, `h0/2`). The axis matches. The 45° band has the same order; the angular slice makes the spans a little wider. Buffer 6 moves the ground lead from 0.12 h0 to 0.37 h0 and leaves the level-3 span at 0.14 h0. It thickens level 4. It does not add intermediate cells. At 40 µs the small domain has lost level 0 on the ground because the boundary has arrived. The 4D domain still starts level 0 at 2.17 h0 past the level-4 edge. That domain was not adopted.

### D. Interval repeats — COMPLETED, not a default

Six fresh time-0 runs to 40 µs. Same charge, domain, level 4, buffer 2, thresholds 0.1, no `beginUnrefine`, write interval 10 µs, one rank, balancing off. Order was 3, 12, 12, 3, 3, 12. Within these six the dictionary audit found one difference: `constant/dynamicMeshDict` is one hash for the three interval-3 cases and another for the three interval-12 cases. `system/controlDict`, `constant/phaseProperties`, `system/fvSchemes`, and `system/fvSolution` are the same hash on all six. Solver `ClockTime` is the last `ClockTime` printed by blastFoam. CPU is the last `ExecutionTime`. The host timer around the WSL invocation tracked ClockTime within about a second and is not listed separately. Initialization was 1.0–4.0 s and is not in the table.

| Run | Interval | Clock | CPU | Cells at 10 / 20 / 40 µs | Peak cells | Final max(p) |
| --- | --- | --- | --- | --- | --- | --- |
| `hemi_ivrep_3_a` | 3 | 363 s | 363 s | 6382 / 28075 / 73324 | 73750 | 2.272e8 Pa |
| `hemi_ivrep_12_a` | 12 | 197 s | 196 s | 7285 / 28366 / 71836 | 72601 | 2.058e8 Pa |
| `hemi_ivrep_12_b` | 12 | 212 s | 211 s | 7285 / 28366 / 71836 | 72601 | 2.058e8 Pa |
| `hemi_ivrep_3_b` | 3 | 381 s | 382 s | 6382 / 28075 / 73324 | 73750 | 2.272e8 Pa |
| `hemi_ivrep_3_c` | 3 | 388 s | 388 s | 6382 / 28075 / 73324 | 73750 | 2.272e8 Pa |
| `hemi_ivrep_12_c` | 12 | 224 s | 224 s | 7285 / 28366 / 71836 | 72601 | 2.058e8 Pa |

Median clock is 381 s for interval 3 (range 25 s) and 212 s for interval 12 (range 27 s). The three interval-3 pressure histories match each other to the reported precision, and the three interval-12 histories match each other. The timing scatter is real. The pressure difference is the setting, not run noise.

On the 37 gauges inside 0.22 m, interval 12 peaks are 4.8% to 36% below interval 3, median −16%. Truncated impulse to 40 µs is −19% to +17%, median −5.5%. Final `max(p)` is 9.4% lower. The ground-sector front at the 40 µs write is 18.21 h0 against 18.96 h0, inside the level-4 face at that write (lead 0.19 h0 on both). That sector cut is not the combined front used in the earlier 40 µs notes. The audit below shows the repeats reproduce those earlier numbers. Matching another AMR setting would not be a converged reference. These two settings do not match. The default interval stays 3.

### E. Pressure floor — COMPLETED, no change

`densityGradient::update` reads `rho`. The printed pressure floor is `max(p, 0)` from the equation of state and is not the refine mark. On the baseline, 10 µs has no exact zero (`min(p)` is 101325 Pa). At 20 µs there are 417 exact zeros, all level 4, none inside the charge, the nearest 0.80 h0 behind the front. At 40 µs there are 385, still all level 4, the nearest 2.50 h0 behind. The 4D mesh at 40 µs has 439, same placement. The thermodynamic model was not edited.

## Evidence audit — 13 Nov, no new solves

Read-only. No solver was started. The script is `stage2_audit_read.py`. It reads the probe files, the written fields, the logs, and sha256 prefixes of the five dictionaries.

### The 84.8 MPa pulse

Probe 9 is the dictionary point `(0.187955 0 0)`. `validationGauges2d` sets no `fixedLocations` and no `interpolationScheme`. OpenFOAM 9 defaults are `fixedLocations true` and scheme `cell`, and `probes::updateMesh` re-finds the containing cell after a mesh update. Each sample is that cell's pressure, not an interpolated point value. The cell index at 38.87 µs was not written.

From 30 to 40 µs the keep-seed probe file has 322 samples and a median step of 0.0308 µs. Probe 9 exceeds 40 MPa on 22 samples spanning 0.605 µs, peaking at 84.77 MPa at 38.87 µs. Probe 8 peaks at 73.88 MPa at the same time, probe 10 at 80.71 MPa at 38.93 µs, and probe 14 at 45.33 MPa at 39.49 µs. The peak moves outward and falls. The baseline has no sample above 40 MPa in this window; its probe-9 maximum there is 27.94 MPa at 30.0 µs.

The written fields do not contain the peak. At 38.0 µs the probe reads 2.77 MPa, the nearest ground-cell centre is 0.19 mm away at level 4 and reads 1.37 MPa, and the maximum in a 3 mm band is 3.90 MPa. At 40.0 µs the probe reads 15.10 MPa, the nearest centre reads 4.85 MPa, and the band maximum is 17.39 MPa. The 84.8 MPa sample sits between those writes. On the baseline at 40 µs the same band maximum is 2.16 MPa.

`log.blastFoam` for keep-seed stops at 12 µs. The 40 µs log is `log.blastFoam.extend`. At 38.870 µs that log prints `max(p)` of 257.3 MPa, falling smoothly from 267.8 MPa at 38.61 µs to 245.4 MPa at 39.18 µs. The gauge value is below the domain maximum and is not that maximum. The mesh update on that step is the ordinary one: 70858 to 71596 to 71104 cells, the same few-hundred-cell refine and unrefine as the neighbouring steps.

The ground front at the 40 µs write is 18.71 h0, about 0.249 m. The domain side is 2D, about 0.266 m. The outbound front has not reached `outerRadius` or `top` by the time of the pulse, so a reflection from those patches is not at r = 0.188 m. The boundary file names those patches as `patch` and the axis cut as `wedge`.

Confirmed: a spatially coherent, outward-moving pulse of about 0.6 µs, sampled every step on several gauges, absent from the baseline, absent from the 38 µs and 40 µs field files, and not a domain-maximum or outer-boundary reflection. Unresolved: whether it is a secondary wave after the delayed unrefine or a numerical excursion during ordinary adaptation. The cell that owned the point at 38.87 µs is not on disk. The lack of a consistent gauge gain does not show that the startup delay is unnecessary.

### Why the repeats looked different from the earlier 40 µs notes

They are the same results under a different front cut. The earlier notes used the combined front, the farther of the ground cell and the axis cell, and the lead of the farthest level-4 centre in the whole mesh. At 40 µs that front is 19.4062 h0 with lead 0.1877 h0 on both `hemi_ref_L4` and `hemi_ivrep_3_a` (73324 cells, 72260 at level 4), and 18.4688 h0 with lead 1.1151 h0 on both `hemi_interval_12_long` and `hemi_ivrep_12_a` (71836 cells, 70460 at level 4). Final `max(p)` matches to the printed digits: 227180049.301 Pa for the baseline at exactly 40 µs and for `hemi_ivrep_3_a`, and 205818554.173 Pa for the old interval-12 run and for `hemi_ivrep_12_a`. The 18.96 h0 and 18.21 h0 figures in section D are the ground-sector fronts, and their 0.19 h0 leads are sector leads.

All nine cases share one `phaseProperties`, one `fvSchemes`, and one `fvSolution` hash. The three interval-3 repeats share `dynamicMeshDict` with `hemi_ref_L4`. The three interval-12 repeats share it with `hemi_interval_12_long`. The six repeats share one `controlDict`. `hemi_ref_L4` has a different `controlDict` because it continues to 100 µs. `hemi_keep_seed` differs in both, because of `beginUnrefine`, the 2 µs write, and `endTime` 40 µs. Every log, old and new, prints `Build : 9-b456138dc4bc`. The blastFoam binary is dated 18 Jan 2026. `libblastDynamicMesh.so` was rebuilt at 23:06 on 10 Nov, after the 10 Nov solves and before the 13 Nov repeats. The matching cell counts, fronts, and final pressures are the evidence that this rebuild did not change these written results. A byte comparison of every field was not done.

## Task matrix — 13 Nov, after the audit

| Item | State |
| --- | --- |
| A. Startup `beginUnrefine` | Comparison done. Not a default. The late pulse is unresolved, so the comparison does not show that the delay is unnecessary |
| B. Coarsen the wake with the density residual | This threshold option is exhausted on this charge. A general coarsening capability is not solved. No new mechanism |
| C. Full-front transition | Saved-time sectors only. One cell of each level on ground, axis, and mid-angle at those writes. Between-update coverage was not measured. No setting change |
| D. Interval 12, three repeats against three interval-3 repeats | Done. Only the adaptation interval differs inside the six. Faster, and a systematically different pressure. The repeats reproduce the earlier 40 µs combined-front numbers. Not a default and not a reference |
| E. Pressure floor | Done. Explains the zeros. Does not set the refine mark. Equation of state unchanged |
| F. 3D hemisphere clip | Done for a centre on one reflecting face. See the hemisphere-clip section. Coarse init only |
| AMR restart crash | Done earlier. Not reopened |
| GPU | Feasibility only. No port |
| Stage 1 October signal 11 | Still paused. Not this crash |

## Next action — not launched

The hemisphere clip below supersedes the pause on F. Do not rerun the six `hemi_ivrep_*` cases. The fixed-mesh reference below was not started.

One finer AMR mesh would not say which solution is right, and it would not establish convergence. The smallest reference reuses the interval-3 result, which `hemi_ref_L4` and the three interval-3 repeats already agree on, and adds one fixed mesh of this same 1 kg hemisphere at the current finest spacing. The domain is 20 h0 on a side and that spacing is h0/16, so the mesh is 320 by 320, about 102400 cells, run once to 40 µs and scored on the same 66 gauges for peak and truncated impulse. The interval-3 runs peaked at 73750 cells and spent their early time on a few thousand, with a solver clock of 363–388 s. The fixed mesh carries the full count from the start, so it should cost more than one of those runs. That cost was not measured. This one comparison removes adaptation as a variable. It does not by itself prove convergence.

The convergence step after that, still one run, is a second fixed mesh one level finer or one level coarser, scored the same way. Only after those two fixed meshes and the existing AMR result agree closely enough to use is a generalization worth doing: one run, one change, either the 4D domain or one other charge mass, at the reference spacing. Not a sweep.

## Coverage and AMR policy — 13 Nov, after the hemisphere clip

The fixed-mesh convergence run proposed above was not started. This batch maps the exposed workflows, keeps the runtime AMR defaults, and adds the 3D hemisphere half-space that the installed selector did not provide.

### What is exposed

| Path | State |
| --- | --- |
| Cylindrical 2D, Sphere / Hemisphere / Cylinder, JWL and Ideal-Gas, fixed and dynamic | Supported. Hemisphere and Ideal-Gas dictionaries were checked again. A level-1 JWL hemisphere initialized in `hemi2d_clip_check` |
| General 3D, Sphere / Cylinder / Cuboid, JWL | Supported before this batch. Not re-run here |
| General 3D, Hemisphere, JWL, centre on one reflecting face | Added in this batch. Fixed and seeded dictionaries are tested. A fixed init ran |
| General 3D Ideal-Gas direct burst | Not a 3D source path. Not added |
| Partial-cell | 2D fixed Direct Charge only. Not AMR, not 3D |
| From 1D remap | Separate path. Hemisphere was not added to it |
| GPU, Stage 3 | Not in this batch |

### Mesh lifecycle, and who owns it

GGUI chooses the shape, mass, density, energy, levels, thresholds, interval, buffers, and whether balancing is on. The generators write `blockMeshDict`, `setFieldsDict`, `dynamicMeshDict`, and the Allrun command. blastFoam owns the selection and the refinement.

Base mesh: `blockMesh`. 2D is a 10° wedge with the ground at height 0. 3D is a box; each face is a wall when the GUI says Reflecting.

Charge: JWL dynamic startup uses `sphericalMassToCell`, `hemisphericalMassToCell`, or `cylindericalMassToCell` inside `setRefinedFields`. Fixed 2D uses `sphereToCell` or `cylinderToCell` inside `setFields`, and the wedge supplies the missing half of a hemisphere. Fixed 3D hemisphere uses `setRefinedFields -noRefine` so the blast selector runs without refining. Ideal-Gas writes density and pressure directly and does not seed an explosive fraction.

Startup refinement marks the selected cells and then `nBufferLayers` extra neighbour layers at the charge level. The hex refiner also requires a one-level jump, so levels 3, 2, and 1 appear outside that shell. The `backup` radius is used only when the physical selector finds no cells. On `hemi_ref_L4` the charge is about 10 base cells across, so the backup did not create the fine shell.

Runtime: `densityGradient` on `rho`, interval 3, thresholds 0.1/0.1, runtime buffer 2. `beginUnrefine` is optional and off. Balancing is off unless the user turns it on. Restart after the stale-`tetBasePtIs` fix stays closed and was not reopened.

### Charge shell versus the later cell count

On the level-4 hemisphere the charge radius is 5.0 h0. Level-4 centres reach 5.76 h0. 5045 of the 6464 level-4 cells are inside the charge, so 1419 are outside it. Startup `nBufferLayers` is 5. The refiner extends the refine mark by that many neighbours at the current cell size, which accounts for a shell of that order. The cascade beyond it is the required 2:1 join, about one cell of each lower level. That shell is real and is not the 73324 cells at 40 µs. Those are the runtime indicator, which still marks the wake: at 40 µs, 99% of the cells behind the front have a residual above 0.1, and the front median is below the wake median.

### Decision

Retain `densityGradient`, interval 3, thresholds 0.1/0.1, startup buffer 5, runtime buffer 2, and no default `beginUnrefine`.

`hemi_hold_band` showed that raising the unrefine threshold removes the charge. `beginUnrefine` keeps the startup seed, but the 40 µs comparison did not show a consistent gauge benefit, and the 84.8 MPa pulse is still unexplained. Interval 12 is faster and changes the peaks. Neither is a reference. A radial “behind the front” rule was not added: the residual does not separate the wake from the front, and a distance rule would be wrong for a reflected or non-spherical wave. The other installed estimators (`scaledDelta`, `Lohner`, `fieldValue`, `delta`, `multicomponent`) were not given a GUI path. Switching to one of them without a comparison would be a new sweep.

The change that was required is the 3D hemisphere. `hemisphericalMassToCell` built the hemisphere radius and then selected the full ball. It now drops cells whose centres lie on the negative side of the ground normal. The default normal is `(0 1 0)`, which is the 2D ground. The 2D dictionary still does not write a normal. General 3D writes the inward normal of the one reflecting face the centre lies on, in both the region and the backup. A centre in the interior, or on an edge or corner, is rejected instead of being filled as a sphere. The outer snappy band, when the user turns it on, is the hemisphere’s box rather than a sphere that crosses the ground. Density, specific energy, the activation-radius formula, and the production JWL selection were not changed.

### Verification

`test_hemisphere_3d.py` checks the face rule, the fixed and seeded dictionaries, the box-shaped outer band, and save/reopen. The existing 2D hemisphere dictionary tests still pass. An offscreen 3D page lists Hemisphere, shows the hemisphere radius, rejects the default centre because it is not on one face, and accepts a centre on reflecting `minZ`.

`Work\_ggui_stage2\hemi3d_ground_clip` is the GUI-legal fixed case: centre on `minZ`, domain from 0 to 0.4 m, cell 0.05 m. `setRefinedFields -noRefine` selected 4 cells, volume 0.0005 m³, mass 0.815 kg at 1630 kg/m³. The 18.5% gap is the whole-cell stair step on this coarse mesh. Density was not rescaled.

`Work\_ggui_stage2\hemi3d_clip_probe` is not a GUI-legal setup. The centre was moved to `(0.2 0.2 0.2)` inside the same box, with normal `(0 0 1)`, to see the clip where cells exist on both sides. The ball of this radius contains 8 cell centres. The selector kept 4, all at z = 0.225 m, and none below the plane. Mass is again 0.815 kg, not two hemispheres.

`Work\_ggui_stage2\hemi2d_clip_check` is a level-1 axisymmetric hemisphere. The dictionary has `hemisphericalMassToCell` and no `normal`. The final reported full-charge volume is 0.0006438 m³, mass 1.049 kg at 1630 kg/m³, inside the 10% mass warning. The mesh was refined from 256 to 448 cells. This does not repeat the level-4 reconstruction.

`libblastFiniteVolume.so` was rebuilt for the clip. The preserved `hemi_ref_L4`, `hemi_ref_L4_inspect`, and `hemi_ivrep_*` cases were not rerun.

Interrupt, resume, and a live time-slider check of the new 3D shape were not exercised. Earlier 3D sphere coverage of those actions is unchanged and is not evidence for the hemisphere.

## Task matrix — 13 Nov, hemisphere clip

| Item | State |
| --- | --- |
| Runtime AMR defaults | Retained. Interval 3, thresholds 0.1, no `beginUnrefine` |
| Coarsening behind an arbitrary front | Not solved. The density-residual threshold is exhausted on the tested charge |
| Startup fine shell outside the charge | Explained as the startup buffer plus the 2:1 cascade. Not the source of the 40 µs cell count. Buffer defaults unchanged |
| 3D hemisphere half-space | Implemented for a centre on one reflecting face. Coarse init checked. Mass error on that mesh is the stair step |
| 2D hemisphere | Preserved. Level-1 init still uses the old dictionary shape |
| 84.8 MPa keep-seed pulse | Recorded. Cause unresolved |
| Impulse through 40 µs | Truncated. Not the full positive phase |
| Saved-time front coverage | 8 to 12 µs was written every step. The front stays inside the level-4 face between updates in that window. The 40 µs gap was not |
| One finer mesh | Not a convergence proof. The deferred fixed-mesh reference was not started |
| Finer 3D mass check, interrupt/resume of the new shape | Mass measured at 0.02 m and 0.01 m. One short GUI run at 0.01 m, 604 charge cells. See the 5 Dec section |

## 3D mass and a short run — 5 Dec

The 0.05 m init is kept only as the coarse end of the stair step. It is not a case to solve. A run in this batch had to start from a charge of hundreds of cells and a mass within a few percent of 1 kg.

Same 1 kg hemisphere, density 1630 kg/m³, centre on reflecting `minZ`, normal `(0 0 1)`. New directories under `Work\_ggui_stage2`. `blockMesh` and `setRefinedFields -noRefine` only. No `blastFoam`. The field integral is `sum(alpha.c4 * rho.c4 * V)`. `rho.c4` is uniform 1630, including outside the charge. Explosive mass uses `alpha.c4`, and the charge cells are 1630 kg/m³. Nothing was rescaled. The script is `stage2_hemi3d_mass.py`. The numbers are `stage2_hemi3d_mass.json`.

| Case | Cell | Mesh | Charge cells | Mass | Error | Below the plane |
| --- | --- | --- | --- | --- | --- | --- |
| `hemi3d_ground_clip` | 0.05 m | 8³ | 4 | 0.815 kg | −18.5% | no cells exist below `minZ` |
| `hemi3d_mass_dx002` | 0.02 m | 20³ on a 0.4 m box | 80 | 1.0432 kg | +4.32% | 0 |
| `hemi3d_mass_dx001` | 0.01 m | 40³ on a 0.4 m box | 604 | 0.98452 kg | −1.55% | 0 |
| `hemi3d_clip_dx001` | 0.01 m | same box, centre moved to `(0.2 0.2 0.2)` | 604 | 0.98452 kg | −1.55% | 604 of 1208 ball centres are below the plane; none of them are filled |

`hemi3d_clip_dx001` is not a GUI-legal setup. It is the same development probe as `hemi3d_clip_probe`, at the finer spacing. The selector still keeps one half. The mass error shrinks as the cell gets smaller, and it changes sign between 0.02 m and 0.01 m. That is the stair step. It is not a converged mass and it is not a reason to change density or to add 3D partial-cell.

The short solve uses the 0.01 m spacing on a smaller box, so the charge is the same 604 cells and the mesh is 20×20×20 instead of 40³. `Case_3D_20261205_111612`. The Initialize button wrote `hemisphericalMassToCell`, normal `(0 0 1)`, and `setRefinedFields -noRefine`. The panel's planned count was 613. The solver selected 604, volume 0.000604 m³, mass 0.98452 kg. Fixed mesh, one core. End time stayed 0.03 s and was not reached. Writes were every step so a restart file existed within a few seconds of wall time. The physical window is about 16 µs, inside the charge transit, and it is not a pressure or impulse comparison.

Run, Interrupt, and Resume went through the existing buttons. The first log opens `Create mesh for time = 0` and writes through 15.677 µs. Resume opens `Create mesh for time = 1.56765509643e-05` and the last written time is 15.970 µs. There is no `FOAM FATAL`. A later read of that case with the OpenFOAM reader reported 8000 cells at 15.970 µs. The 3D view has no time list; it follows the latest time. The pictures show the same 0.01 m setup, 8000 cells, Interrupted after the first stop and Done after the second, at 15.97 µs. The viewport in them is black, so they record the controls and the status line. The charge geometry is the dictionary, the init log, the solver log, and the reader counts.

Before that run, Run aborted the process with `0xC0000409` and never started `blastFoam`. `SolverRunner.run` called `build_execution_plan(..., verify_restart=True)`. The function has no such parameter, so the worker raised `TypeError`. That argument was added in `e32e64e` and was not implemented. It is removed there and on the one-step preparation call. No label, default, or message was changed.

Several earlier `Case_3D_20261205_110*` and `1110*` directories were 0.05 m inits with 4 charge cells, created while the abort was being traced. They were not solved and they are not results.

The GUI script's first report exited 1. The hemisphere selector and the resume were already in the case. The script also required a viewport time, and that time stayed empty because the view was released while the solver ran. One flag treated `hemisphericalMassToCell` as a spherical selector. `stage2_hemi3d_verify.py` reads `Case_3D_20261205_111612` without starting Qt or `blastFoam`. The criterion requires the hemisphere region, at least 200 charge cells, mass within 0.06 kg of 1 kg, no `FOAM FATAL`, two solver invocations, and a second mesh open at a saved time that the case then runs past. That check passes. Removing the log, leaving one invocation, or adding `FOAM FATAL` fails it. Those failures are in `test_stage2_acceptance.py`. A passing solver resume is not a passing live viewport refresh. `viewport_refresh_checked` is false.

## Front between updates — 5 Dec

The saved fields on `hemi_ref_L4` are every 10 µs. Adaptation is every 3 steps. Those writes show the front inside the level-4 face. On the baseline ground line at 10 µs the face lead is 0.1557 h0. They do not show the steps in between.

The question for this run was whether, in that thin-lead window, the front leaves the level-4 outer face on a step that does not update the mesh. `hemi_front_steps` is a new directory. It copies `0`, `constant`, and `system` from `hemi_ref_L4`. The startup mesh has 6464 level-4 cells. `dynamicMeshDict`, `phaseProperties`, `fvSchemes`, `fvSolution`, and `setFieldsDict` match the source. `endTime` is 12 µs and the top-level write is every step. `hemi_ref_L4` was not modified. The solver exited 0. There is no `FOAM FATAL`.

`blastFoam.C` calls `refineMesh`, then `runTime++`, then prints `Time =`, then `mesh.update()`, then the fluxes, then `runTime.write()`. `dynamicRefineMultiFvMesh::update` returns false. The refine and unrefine lines are printed inside `refine` and `unrefine`, before the time name of the mesh that gets written. The first report attached each line to the previous time. In all 67 adjacent steps where the cell count changes, the new count is on the following written time, and the logged destination count matches that time. The corrected tag follows the written time. A constant count is not treated as an unchanged mesh: at 9.312 µs the log says `Refined from 5587 to 6202` and `Unrefined from 6202 to 5587`, and the written mesh has 5587 cells.

The first published sector summary was not produced by the checked-in measurement. That measurement stored the ground sector only, and its `ok` flag did not read the outside-face count. The script now stores ground, axis, and 45° for every step. `criterion_passed` is false when any of those steps is outside the level-4 face, when the cell-count cross-check fails, or when the log does not end cleanly. A finished analysis with a planted outside-face count fails the criterion. That check is in `test_stage2_acceptance.py`. Two regenerations of `hemi_front_steps` wrote the same report.

From 8 to 12 µs there are 205 written steps. 136 have no refiner line before that time. 69 do. The front is the same sector cut as the 13 Nov audit: the farthest sector cell above 1.5 atm, against the outer face of the farthest level-4 cell in that sector.

| Sector | Steps with no refiner call | Front outside the level-4 face | Smallest face lead |
| --- | --- | --- | --- |
| Ground | 136 | 0, and 0 on the 69 updated steps | 0.0934 h0 on both |
| Axis | 136 | 0, and 0 on the updated steps | 0.0937 h0 on both |
| 45° ± 8° | 136 | 0, and 0 on the updated steps | 0.1007 h0 between updates, 0.1123 h0 on an update |

The previous tag put the 45° leads the other way around, 0.1123 between updates and 0.1007 on an update, and it counted 137 quiet steps. Those two figures were the shifted tag. The front still does not leave the face under the corrected tag.

A level-4 cell is `h0/16`, so 0.0934 h0 is about one and a half fine cells. The ground front at 9.9995 µs is 6.0706 h0 and the ground level-4 face is 6.2262 h0, the same figures as the baseline write at 10 µs. That step has 6208 cells. The baseline write has 6382. The 45° front there is 6.2083 h0 and its face is 6.4474 h0, against 6.2289 h0 and 6.3907 h0 on the baseline write. The ground line matches. The whole mesh does not. The smallest lead in the window is earlier than the 10 µs snapshot, near 9.6 µs, and it is still inside the face.

The other outcome, a front that crosses the finest face between updates, did not occur in this window. The gap between the later saved writes, including 40 µs, was not measured. An every-step write across that longer run was not started. This is one charge, interval 3, and the early window. It is not a convergence result.

Re-reading the saved mass cases with `stage2_hemi3d_mass.py --measure` returns the same 80 and 604 charge cells, 1.0432 kg and 0.98452 kg, and the interior probe's 1208 ball centres with 604 below the plane.
