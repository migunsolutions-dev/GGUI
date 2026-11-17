# Technical decisions — reliability and capability program

## D-01 Production JWL configuration

Decision: keep BirchMurnaghan3 with the corrected reactant energy reference (integration constant removed, Cv·T kept), pressureBased activation, JWL products, Euler time integration.

Status: preserved. This batch did not change EOS, activation, schemes, or energy constants.

Source: the October fixed-mesh comparison. A constant energy shift removed the fast/strong wave versus VIPER; the physical correction is to drop the Birch–Murnaghan integration constant and keep Cv·T. RK2SSP was tested and not adopted as the production integrator.

Applies to the blastFoam version wired into this tree. Do not copy VIPER numerics onto this configuration.

## D-02 Direct Charge is not a remap

Fact: a Direct Charge 2D case can still store the last 1D path on `mapping.case_path`. That path is how the user picks a remap source later. It is not evidence that the current 2D fields were copied.

Decision: Validation excludes gauges for independent propagation only when the 2D case was initialized From 1D. The case file `initialization_source` is authoritative for an existing case. The GUI combo is used only when that field is absent.

Consequence: near-field Direct Charge gauges are plotted. A later switch of the combo does not reclassify an existing case. Re-initialize writes a new case file.

## D-03 Missed radius stop is not a solver crash and is not success

Fact: Terminate mode keeps End Time as a ceiling. `solver_run_succeeded` is false when the wave has not reached the outer probe.

Decision: keep that success rule. Change only the status text for return code 0 and `end_time_reached_without_wave_arrival`.

Consequence: Done is still reserved for a verified arrival, or for Reflect/end-time mode that reached End Time. The orange status explains the ceiling.

## D-04 Ideal-Gas discrete density — withdrawn

E-01 and E-02 record the provisional policy. It wrote requested mass divided by the selected full-revolution volume, so the cell density was 1895.89 kg/m³ at 15 mm and 1599.66 kg/m³ at 10 mm. That policy is withdrawn.

Current policy: write the user density and the prescribed specific energy. Do not change the charge radius, the mesh, or the specific energy to hide the whole-cell mass difference. The info panel reports requested mass, represented mass, and the signed percentage. The 1D shell-volume density is a separate derivation and was not changed.

## D-05 Fixed-mesh JWL mass is shown and not gated

The fixed-mesh whole-cell mass can differ from the requested mass. No percentage cutoff was added. The 2D info panel states nominal density, whole-cell mass, and requested mass before initialization. A seeded run states that the base-mesh mass is not the mass the refinement will write.

## D-06 Parallel balance follows the checkbox

blastFoam `fvMeshBalance::read` defaults `balance` to yes when the key is absent. An omitted block is not "balancing off". Dynamic 2D and 3D meshes now write `balance no` when the switch is off and `balance yes` when it is on. `balanceInterval` is a top-level `dynamicMeshDict` entry because `fvMeshRefiner::readDict` reads it there. `enableBalancing` is not a blastFoam key and is no longer written. A missing `loadBalance` block on an adaptive 3D mesh loads as balancing on, matching the solver default. A parallel run confirmed that `balance no` does not enter redistribution while refinement still occurs. This does not close the `probes::updateMesh` crash for a run that balances. A later run that did redistribute produced a missed-probe warning and exited 0. The October signal 11 was not reproduced.

## D-07 Partial-cell charge initialization is opt-in

Fixed-mesh Direct Charge may use geometric overlap for boundary cells. The option defaults off. It is hidden and forced off for Dynamic Mesh and From 1D, so a saved true value is not applied after that switch. Ideal-Gas mixes density and energy by volume and keeps the charge portion at the user density and specific energy. JWL writes `alpha.c4` as the overlap and leaves `rho.c4` at the user density. AMR initialization is unchanged. 3D is not included. The remaining −0.507% is the wedge metric and is not corrected by rescaling density. Closer mass and a short stable run are not a claim of solution accuracy. Peak-pressure differences between whole-cell and partial-cell are not assigned to one cause.
