# Experiments

## E-01 Charge discretization — 9 Nov 2026

Initialization only. `blockMesh`, `setFields` or `setRefinedFields`, then `postProcess -func writeCellVolumes`. blastFoam was not started. No time stepping.

Environment: Windows host, WSL, OpenFOAM bashrc `/opt/openfoam9/etc/bashrc`, `setFields` from the OpenFOAM 9 platform build, one core. Cases under `%TEMP%\ggui_e01_charge`. Script: `e01_init_mass.py`.

Common charge: 1 kg sphere, nominal density 1630 kg/m³, geometric radius 0.052712 m, added specific energy 4.29 MJ/kg. Domain request 0.30 m by 0.40 m, height of burst 0.20 m. Wedge half-angle 5°. Full-revolution mass is wedge mass times 36.

| Case | Mesh | Cells | Selected | Mass before | Mass after |
|---|---|---|---|---|---|
| Ideal-Gas, 15 mm | fixed, `sphereToCell` | 540 | 18 | 0.85975 kg (−14.02%) | 1.00000 kg |
| Ideal-Gas, 10 mm | fixed, `sphereToCell` | 1200 | 44 | 1.01897 kg (+1.90%) | 1.00000 kg |
| JWL, 15 mm, seed off | fixed, `sphereToCell` | 540 | 18 | 0.85975 kg (−14.02%) | unchanged |
| JWL, 15 mm, manual seed 2 | dynamic, `sphericalMassToCell` | 1464 | 312 | 1.00699 kg (+0.70%) | unchanged |

Before the Ideal-Gas correction, added energy missed by the same fraction as mass (3.688 MJ and 4.371 MJ). After the correction both added energies are 4.290 MJ. Discrete densities are 1895.89 kg/m³ at 15 mm and 1599.66 kg/m³ at 10 mm. Specific energy was not changed. The sphere radius was not changed.

The analytic selected volume matches the OpenFOAM cell volumes to 1e-12 kg on these two meshes. That check is `test_selected_volume_matches_openfoam_cell_volumes`.

JWL fixed mesh still uses whole-cell `sphereToCell` and keeps the −14% miss. JWL with a startup seed already uses the mass-conserving region and is within 0.7% here. That is a smaller-cell result for this one seed, not a general fix. The propagation below does not include JWL.

## E-01b Can fixed-mesh JWL use the mass region without refining?

Same 15 mm JWL case, after E-01. Two probes, not production changes.

1. `setFields` with `sphericalMassToCell` and no `refineInternal`. Exit code 1. OpenFOAM 9 `setFields` does not know that source. Its list includes `sphereToCell` and `targetVolumeToCell`.
2. `setRefinedFields -noRefine` with `sphericalMassToCell`, rho 1630, mass 1 kg, backup radius 0.08 m. Exit code 0. It selected the same 18 cells, set volume 1.465e-5 m³ (0.000527 m³ full revolution), and warned: requested mass 1, set mass 0.85975, 14.02% different. Without refinement the utility does not move mass onto a partial cell.

Conclusion: a fixed JWL mesh cannot recover the missing mass through the installed topoSet. The +0.7% seed-2 result comes from smaller cells, not from a fractional alpha write. A fractional-alpha writer would be a new mechanism and was not added.

## E-02 Short Ideal-Gas propagation — 9 Nov 2026

Same charge and domain as E-01. End time 120 µs. Writes at 0, 40, 80 and 120 µs. One gauge at radius 0.10 m, height 0.20 m. Serial `blastFoam`. Script: `e01_propagation.py`. Cases under `%TEMP%\ggui_e01_propagation`.

The corrected cases use the current generator. The baseline cases are copies whose `setFieldsDict` was hand-edited back to nominal density 1630 kg/m³ and the matching pressure, then `setFields` was run again. Mass and added energy differ on purpose. JWL was not generated.

| Case | Initialized density | Added energy | Gauge peak |
|---|---|---|---|
| 15 mm corrected | 1895.89 kg/m³ | 4.290 MJ | 87.34 MPa at 25.3 µs |
| 15 mm baseline | 1630 kg/m³ | 3.688 MJ | 74.98 MPa at 24.4 µs |
| 10 mm corrected | 1599.66 kg/m³ | 4.290 MJ | 50.58 MPa at 22.8 µs |
| 10 mm baseline | 1630 kg/m³ | 4.371 MJ | 51.48 MPa at 22.8 µs |

Every run returned exit code 0 and wrote the 120 µs fields. No `FOAM FATAL` was recorded. `ground`, `outerRadius` and `top` are `patch` boundaries. Domain-integrated mass fell on every run, which is mass leaving those patches, not a density correction. The 15 mm correction raises mass and raises the peak. The 10 mm correction lowers density relative to 1630 and the peak is slightly lower. The two corrected meshes do not agree with each other. This is the effect of the initialization change. It is not a test that the source is physically adequate.

## Prior measurement, not repeated

4 Oct, Direct 2D Ideal-Gas versus VIPER method 4, fixed mesh, 1 kg, nominal density 1630 kg/m³, added specific energy 4.29 MJ/kg.

- GGUI `sphereToCell` at the default 6-cell minimum (15 mm): about −14% mass.
- GGUI at 10 mm: 44 cells, about +1.9% mass. Six cell centres outside the geometric sphere.
- VIPER method 4 filled the 0.05 m by 0.10 m cylinder, about +28% volume at the same density. That run was not renormalized to either requested mass.

These numbers are from the prior session report. They are not a new measurement.

## E-01 Charge discretization, next run

Purpose: separate geometric centre inclusion from mass-conserving topoSet, without spending solver time.

Cases, all new directories under a scratch folder created for this experiment:

1. JWL, fixed mesh, `sphereToCell`.
2. JWL, dynamic mesh, seed level high enough to call `setRefinedFields` and `sphericalMassToCell`.
3. Ideal-Gas, fixed mesh, current `sphereToCell`.

Same charge: 1 kg sphere, density 1630 kg/m³, one base cell size near 10 mm and one at the 6-cell minimum. Stop after `setFields` or `setRefinedFields`. Do not run blastFoam in E-01.

Record: base cell count, selected cell count, full-revolution volume, mass, and added energy. Repeat the Ideal-Gas initialization once if the volume count is ambiguous.

Hardware, core count, and output settings are not meaningful until a propagation run. E-01 is initialization only.

Do not claim an AMR improvement from E-01.

## E-03 Fixed-mesh partial cells — 9 Nov 2026

Isolated prototype, then the same comparison from the current whole-cell generator. Script `partial_cell_study.py`. Cases under `%TEMP%\ggui_partial_cell`. Charge 1 kg, density 1630 kg/m³, specific energy 4.29 MJ/kg, domain 0.30 m by 0.40 m, end time 80 µs, one core. Every run exited 0. No FOAM FATAL.

| Case | Mode | Mass kg | Discrepancy | Full / partial / empty | Added energy | Gauge peak |
|---|---|---|---|---|---|---|
| Ideal-Gas sphere, 15 mm | whole | 0.85975 | −14.02% | 18 / 0 / 522 | 3.688 MJ | 74.98 MPa at 24.4 µs |
| Ideal-Gas sphere, 15 mm | partial | 0.99493 | −0.507% | 14 / 14 / 512 | 4.268 MJ | 82.11 MPa at 25.1 µs |
| Ideal-Gas sphere, 10 mm | whole | 1.01897 | +1.90% | 44 / 0 / 1156 | 4.371 MJ | 51.48 MPa at 22.8 µs |
| Ideal-Gas sphere, 10 mm | partial | 0.99493 | −0.507% | 34 / 22 / 1144 | 4.268 MJ | 34.73 MPa at 22.8 µs |
| Ideal-Gas sphere, 15 mm, HOB 0.206 m | whole | 0.85975 | −14.02% | 18 / 0 / 522 | 3.688 MJ | 74.98 MPa |
| Ideal-Gas sphere, 15 mm, HOB 0.206 m | partial | 0.99493 | −0.507% | 14 / 14 / 512 | 4.268 MJ | 81.96 MPa |
| JWL sphere, 15 mm | whole | 0.85975 | −14.02% | 18 / 0 / 522 | 3.688 MJ | 120.8 MPa at 15.7 µs |
| JWL sphere, 15 mm | partial | 0.99493 | −0.507% | 14 / 14 / 512 | 4.268 MJ | 176.9 MPa at 15.9 µs |
| JWL cylinder, L/D 1, 15 mm | whole | 0.92853 | −7.15% | 18 / 0 / 522 | 3.983 MJ | not parsed |
| JWL cylinder, L/D 1, 15 mm | partial | 0.99493 | −0.507% | 15 / 13 / 512 | 4.268 MJ | not parsed |

Charge density in the charge portion was 1630 kg/m³ in every row. Fraction minimum 0 and maximum 1. The 6 mm shift did not change the whole-cell selection. The constant −0.507% is the 5° wedge hex compared with a circular revolution. Initialization after the first cold start was about 1.1–1.9 s. Solver time was about 1.3–1.6 s.

The 10 mm Ideal-Gas peak fell while the mass barely changed. The JWL peak rose by more than the mass change. Both a different represented mass and a different initial distribution are present, and this study does not separate them. Completing 80 µs does not establish solution accuracy. The unchanged whole-cell selection after the 6 mm shift is one alignment on the 15 mm mesh.

## E-04 Wedge factor on an initialized partial-cell field — 10 Nov 2026

Case `Work\_ggui_stage1_verify\Case_2D_20261109_144558`, Ideal-Gas, partial-cell, user density 1630 kg/m³. Script `wedge_mass_audit.py`.

| Quantity | Value |
|---|---|
| Euclidean charge volume, requested mass / 1630 | 6.1350e-4 m³ |
| Euclidean charge mass | 1 kg |
| Mesh-sector charge volume, from `0/V` and the mixture fraction | 1.6955e-5 m³ |
| Mesh-sector charge mass | 0.027637 kg |
| Full-charge factor | 36 |
| Full-charge mass, sector mass times 36 | 0.994932 kg |
| Straight-wedge factor `sin(a) cos(a) / a` at 5° | 0.994931 |

The −0.507% is the straight-wedge volume against the circular revolution used to size the charge. The maximum cell density in the file is 1630 kg/m³. No density, energy, or fraction was rescaled.

## E-05 3D parallel AMR with balance off — 10 Nov 2026

Case `%TEMP%\ggui_balance_3d\balance_off2`. Two ranks, `adaptiveFvMesh`, `loadBalance { balance no; }`, no `enableBalancing` key. The mesh refined from 512 to 3634 cells. The log has no `Maximum imbalance` and no `Mapping the fields`. Exit code 0. A first attempt with the charge centred on a mesh node aborted in `detonationPoint::check` before any time step; that run is not the balance evidence.

## E-06 Seeded JWL mass and partial-cell JWL through the GUI — 10 Nov 2026

Partial-cell JWL, case `Case_2D_20261110_104940`. `alpha.c4` runs from 0 to 1 with 14 cells strictly between. `rho.c4` is uniform 1630 kg/m³. Recorded mass 0.994932 kg. A short run with the detonation point at the charge height reached `End` and the window status was `Done`. An earlier run with the default detonation height 0.5 m aborted because that point is outside this 0.24 m domain. Saving the project and reloading restored the option on Fixed Mesh. Dynamic Mesh and From 1D cleared it, and returning to Fixed Mesh left it off.

Seeded JWL, manual level 1, case `Case_2D_20261110_104955`. Base-mesh estimate 0.7566 kg in 16 cells. Measured after initialization 1.0016 kg in 78 cells, density 1630 kg/m³, discrepancy +0.16%. The panel shows both.
