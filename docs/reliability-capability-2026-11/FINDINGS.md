# Findings tracker

Each row keeps four statuses. A live window is required before a GUI item is called verified. Offscreen Qt is an automated test, not that check.

| ID | Implementation | Automated test | Real solver | Live GUI |
|---|---|---|---|---|
| F-2D-VAL-DIRECT | done | passed | not a solver defect | verified 9 Nov |
| F-2D-STOP-STATUS | done | passed | verified on the short Terminate case | verified 9 Nov |
| F-2D-IG-MASS | density normalization removed | passed | whole-cell fields are 1630 kg/m³ | notice shows requested and represented mass |
| F-2D-JWL-FIXED-MASS | disclosed; seeded mass is measured after initialization | passed | seed 1 measured +0.16% at density 1630 | notice verified on a shown window |
| F-2D-AMR-FILL | unchanged | none | 3 Oct observation | not this batch |
| F-2D-PROBE-SEGFAULT | cause identified, not fixed | none | redistribution ran; signal 11 did not recur | not applicable |
| F-2D-BALANCE-SWITCH | done | passed | parallel run respects balance no | not a separate window check |
| F-2D-AUDIT-CORE | unchanged | October | October | October |
| F-1D-LIFECYCLE | unchanged | `test_completion_1d` passed | October | October |
| F-3D-RELIABILITY | balance off written | passed for the dictionary | AMR, two cores, no redistribution | interrupt and resume verified 10 Nov |

## F-2D-VAL-DIRECT

Observed on 4 Oct, case `Case_2D_20261004_171512` (that directory was not on disk in the locations searched on 9 Nov). Direct Charge, empty `remap_region`, but the project still held a 1D case path. Validation called `copied_1d2d_radius_m` with that 1D case, read `remap_radius_m = 1.0`, and dropped every gauge at or inside 1.0 m plus one 10 mm cell.

Cause in current code: `get_case_inputs` always fills `mapping.case_path` from the last 1D path, and `_remap_receive_2d` used that path, or the open 1D case, even for Direct Charge. The generator already passed `None` for Direct Charge when it built the sampling plan. The draw path did not.

Fix:

- `case_2d.json` `initialization_source` wins. Direct Charge returns no receive radius.
- If no case file exists yet, the GUI value `initialization_source_2d` is used.
- The validation snapshot does not attach the 1D path when the combo is Direct Charge.
- The Remap Validation page says there is nothing to compare for a Direct Charge case.

A From 1D case still uses its own handoff. The test with a 1.0 m 1D handoff and a 0.6 m 2D handoff returns 0.6 m.

Live window, 9 Nov, case `Work\_ggui_stage1_verify\Case_2D_20261109_135946`. A linked 1D handoff of 1.0 m was set before Initialize. The written `mapping.case_path` is empty. Remap Validation says there is no 1D remap to compare. Kingery-Bulmash lists automatic 2D gauges from 0.147 m. Those ranges would have been dropped by the old 1.0 m handoff. The same status sentence was still the window status after Time History, Validation, Spherical 1D, General 3D, Jotter, and a return to Cylindrical 2D.

## F-2D-STOP-STATUS

`Case_2D_20261004_171512` exited 0 at `endTime` 0.001 s with `end_time_reached_without_wave_arrival`. The runner emitted a specific sentence, then `finished(False)`. The finished handler replaced it with `Stopped/Failed`.

The radius criterion is still a failure. The 2D simulation state stays Failed. A non-zero return code keeps `Stopped/Failed`.

The finish handler is the last status write on that path. The runner emits its own sentence, then `finished(False)`. Both connections are queued, in that order, so the handler replaces the runner sentence. It replaces it with the ceiling sentence, not with `Stopped/Failed`.

The first wording was too wide for the status bar and was clipped. The sentence now shown is "End Time reached; radius stop was not met." On the live window it is fully visible above the 2D viewer and in the bottom bar after the tab is changed. The state line under the buttons wraps onto "met." The run is not labeled Done.

The radio label is "Terminate at outer radius". The ceiling behavior is in the tooltip.

Live window: the same case as F-2D-VAL-DIRECT, End Time 2 µs, Terminate at outer radius. After the solver returned, the status was the ceiling sentence. Opening the other tabs did not replace it.

## F-2D-IG-MASS

The provisional density normalization has been removed. Whole-cell Ideal-Gas initialization writes the user density into every selected cell. Specific energy stays `Cv*T + E_charge`. The sphere radius, the mesh, and the material catalog are not adjusted to recover the requested mass.

E-01 and E-02 remain the record of the withdrawn policy. At 15 mm that policy wrote 1895.89 kg/m³. At 10 mm it wrote 1599.66 kg/m³. The current generator does not do that. The whole-cell rows of the partial-cell study, produced by the current `setFields` path, measured a maximum cell density of 1630 kg/m³, 0.85975 kg (−14.02%) at 15 mm and 1.01897 kg (+1.90%) at 10 mm.

The info panel states the user density, the requested mass, the represented mass, and the signed percentage. After a seeded JWL initialization it also states the mass measured from the refined fields, separately from the base-mesh estimate.

## F-2D-JWL-FIXED-MASS

The default is still whole-cell. Fixed-mesh JWL at 15 mm initializes 0.860 kg at density 1630 kg/m³. The seed-2 result of +0.70% is a finer set of whole cells, not a general fix. There is no acceptance percentage.

Partial-cell initialization is a separate, default-off option for fixed-mesh Direct Charge. It is recorded under the partial-cell study. It is not applied to AMR. The run is not blocked.

Seed level 1 on the 15 mm base mesh, case `Case_2D_20261110_104955`. The base mesh would represent 0.7566 kg (−24.34%) in 16 cells. After `setRefinedFields`, the field sum is 1.0016 kg (+0.16%) in 78 cells. `rho.c4` is 1630 kg/m³ on the charge cells. The shown-window notice states both figures, the sector mass 0.02782 kg, and the factor 36. Time History kept the status `2D Initialized`.

## Fixed-mesh partial-cell study

Worth adopting as an explicit option, not as the new default. Supported for 2D fixed-mesh Direct Charge: Ideal-Gas sphere, JWL sphere, and JWL cylinder. Not AMR, not From 1D, and not 3D. A saved enabled value is cleared when the workflow is no longer fixed-mesh Direct Charge. Existing projects stay whole-cell because the field defaults off.

The benefit that was demonstrated is removal of the stair-step mass error. At 15 mm the whole-cell mass is 0.85975 kg (−14.02%). Partial-cell mass is 0.99493 kg (−0.507%) for the sphere and for the L/D = 1 cylinder, for both models, and after a 6 mm shift of the charge. The −0.507% equals the 5° straight-wedge volume relative to a circular revolution. It is not removed by changing density.

Fractions stayed in [0, 1]. Charge density stayed 1630 kg/m³. Added energy tracked the represented mass. Initialization was not slower than `setFields`. Short 80 µs runs exited 0.

The same runs show that closer mass is not solution accuracy. Ideal-Gas at 15 mm gained about 16% mass and the gauge peak rose about 9.5%. Ideal-Gas at 10 mm changed mass from 1.019 kg to 0.995 kg and the peak fell from 51.5 MPa to 34.7 MPa. JWL at 15 mm gained about 16% mass and the peak rose about 46%. Those peak changes are not identified with one cause. A different represented mass and a different initial distribution both change between whole-cell and partial-cell, and the study has no comparison that changes only one of them. One hypothesis for the 10 mm Ideal-Gas peak, where the mass barely changed, is the spatial distribution. One hypothesis for the larger JWL peak change is the fractional `alpha.c4`. Neither is established.

The 6 mm height shift left the same 18 whole cells and the same partial-cell mass. That is one alignment on this 15 mm mesh. It does not show that whole-cell selection is insensitive to shifts in general.

On the initialized Ideal-Gas case `Case_2D_20261109_144558`, the mesh-sector charge mass is 0.027637 kg. Multiplying by 36 gives 0.994932 kg. The Euclidean charge, mass divided by 1630, is 1 kg. The straight-wedge factor `sin(a) cos(a) / a` at 5° is 0.994931. The reported −0.507% is that factor. Cell density still reaches 1630 kg/m³. The GUI states the sector mass and the factor 36 beside the full-charge figure.

Live window, Ideal-Gas: the checkbox sits under Fixed Mesh. The info panel says partial-cell, 1630 kg/m³, requested 1 kg, represented 0.9949 kg (−0.51%), and 14 full + 14 partial cells. Case `Work\_ggui_stage1_verify\Case_2D_20261109_144558` has rho from 1.224 to 1630 kg/m³, with 14 cells between those values.

Live window, JWL, 10 Nov, case `Case_2D_20261110_104940`: `alpha.c4` has 14 fractional cells, `rho.c4` is 1630 kg/m³ throughout, and the recorded method is `partial-cell`. A short run with the detonation point at the charge height finished `Done`. Save/load restored the option. Dynamic Mesh and From 1D cleared it, and switching back to Fixed Mesh left it off.

## F-2D-PROBE-SEGFAULT

Not resolved. The October case directory is no longer on disk, so the stack was not re-read from a log.

The installed sources say why that run entered `probes::updateMesh` during balance:

- `fvMeshBalance::read` sets `balance` to true when the `loadBalance` dictionary does not contain `balance`. A missing dictionary is therefore balance-on for a parallel run.
- GGUI's Balance switch defaults off and, until this batch, wrote no `loadBalance` block. Parallel AMR was balancing even with the switch off.
- `fvMeshRefiner::balance` calls `mesh_.clearGeom()` and then `fvMeshBalance::distribute()`.
- OpenFOAM 9 `probes::updateMesh` uses `fixedLocations` true unless the dictionary says otherwise. GGUI does not set it. `updateMesh` then calls `findElements`, which calls `mesh.findCell`.

That is the crash path named in the October report: signal 11 in `probes::updateMesh` while `fvMeshBalance` redistributes a mesh whose geometry was just cleared. A later level-1 parallel run in that study completed with probes still enabled, so the presence of probes is not itself the defect. No change disables AMR, parallel execution, balancing when the user asked for it, or probes.

The off switch now writes `loadBalance { balance no; }`. A two-core Ideal-Gas AMR run with the switch off refined from 192 cells through several levels and never printed `Maximum imbalance` or `Mapping the fields`. Exit code 0. The same mesh with the switch on printed `Maximum imbalance`. With the written 0.2 limit the 7% imbalance did not redistribute. The dictionary was then set to 0.05 so redistribution would run. `Mapping the fields` ran, `probes::findElements` warned that the probe at (0.1 0.16 0) was not in any cell, and the solver continued to 80 µs. Exit code 0. No signal 11.

That is a reproduced call into `probes::findElements` during balance, and a warning rather than a crash. It does not reproduce the October signal 11. The source reading remains an unconfirmed hypothesis for that crash. Turning balance off is not a fix for the crash. Exercising the callback is not a reproduction of the crash.

## Missing-probe warning

Separate from the October signal 11. The warning is from the balance-on rerun in `%TEMP%\ggui_balance_check\balance_on`, after `allowableImbalance` was set to 0.05 so redistribution would run.

The probe at (0.1, 0.16, 0) is inside the wedge. The mesh extends to 0.179 m radially and 0.24 m in height. The point is on the midplane, and at 0.1 m the 5° wedge half-width is about 0.0087 m.

`probes::findElements` warned once, during `Distributing the mesh`, that the location was in no cell. The probe file still has a sample at the next logged time, 8.699 µs. `postProcessing/probes2d/0/p` contains 165 finite positive samples from 0 to 80 µs. The largest gap is one time step. Pressure stays near the atmosphere until the wave arrives, then rises. The location was missed while the mesh was being redistributed and was found again on the following step. The output series is complete. Exit code 0 is not that evidence.

This warning does not confirm a root cause for the October crash. The October case is still gone, and signal 11 did not recur.

## F-3D-RELIABILITY

Fixed-mesh, one core, domain −0.4 m to 0.4 m, cell size 0.1 m, end time 0.02 s. Case `Work\_ggui_stage1_verify\Case_3D_20261109_145337`.

Initialize reported `3D Initialized`. Run was interrupted while the solver was still advancing. The window status was `Interrupted`, and saved time directories were still present. Resume set `startFrom latestTime`. The second log continues from about 0.0123 s, the last saved time, and reaches the end. The status after resume was `Done` on General 3D, Time History, and Validation.

An earlier attempt with end time 0.0005 s finished before the interrupt and is not the lifecycle evidence. The viewer stayed black on this short case. The setup page showed one configuration warning; the run still initialized and completed.

3D dynamic meshes now write `loadBalance { balance no; }` when balancing is off. `enableBalancing` is not written. A headless two-rank run, `%TEMP%\ggui_balance_3d\balance_off2`, refined from 512 to 3634 cells with no `Maximum imbalance` and no `Mapping the fields`.

The same setting through the GUI, case `Work\_ggui_stage1_verify\Case_3D_20261110_105121`: dynamic mesh, two cores, seed off, balance off. Initialize reported `3D Initialized`. Interrupt while the solver was running left status `Interrupted` on General 3D, Time History, and Validation, with saved times still present. Resume used `latestTime` and finished `Done`. The log shows `nProcs : 2` and refinement, and it does not show redistribution. The configuration warning was still on the setup page.
