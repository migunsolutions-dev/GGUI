# GGUI implementation checkpoint — 2026-09-11

## Executive status

NOT COMPLETE. This is a resumable implementation checkpoint, not the final architecture-review sign-off. Confirmed P0 findings remain, including lifecycle, material identity/catalog, handoff validity and other snapshot paths. No claim of full BlastFoam compatibility or engineering validation.

Initial complete plan covers all 66 issue IDs and all eight subjects. See GGUI_REVIEW_REGISTER.json for per-issue phase, root cause, target, dependencies, acceptance and current delivery status.

## Repository

- Starting HEAD: e774b1ec1da93b43bfc05dfe9ecae8eba8fc3e8a
- Current HEAD: e774b1ec1da93b43bfc05dfe9ecae8eba8fc3e8a
- Branch: feat/ig-isothermal-burst
- No commits/pushes/PRs/history changes. Existing seven untracked research directories preserved.
- Changes live in the original local working tree.

## Implemented batches and numerical meaning

1. R-091: atmosphere.py owns the eConst/idealGas calculation. Extracted the existing IG expression without altering source energy, EOS constants, shell geometry or exception API. 1D and 3D replace constant 1.225; 2D replaces R=287.05 with the solver-implied R=(1.4-1)*718=287.2. This is an intentional correction of inconsistent ambient initialization, not calibration. Inputs remain independent per dimension. Invalid atmospheres reject before file creation.
2. R-031/R-032/R-033 (partial): strict ASCII capture validates actual scalar/vector values and lengths. Existing uniform velocity expands correctly. Missing fields/coordinates return unavailable instead of fabricated environment/zeros/index radii. An incomplete snapshot pair is corrupt/present, not absent. Legacy synthetic time fixtures now explicitly supply their actual coordinates; the existing polyMesh test still exercises polyMesh.
3. R-059: STL transform failures cannot fall back to original geometry. Finite coordinates, positive scale and post-write bounds/area/cell-count verification required. A successful scale/translation round-trip and failure cases tested. No STL source was modified.
4. R-037/R-040: explicit remap capability guard; UI disables unsupported 2D source, 3D generator checks requested source dimension and consistent model evidence before writing. This gate does not establish valid handoff, conservative transfer or dimensional provenance of arbitrary external cases.
5. R-014: invalid manual initiation fails before generation; valid user points remain unchanged in phaseProperties. Requested-domain and effective-domain validity checked. No changes to activation energy, ignition radius policy, COM behavior or solver algorithms.

6. Lifecycle (partial): case_session.py provides detached input snapshots and conservative edit classification; native Run rejects stale/uninitialized cases. 1D now has explicit asynchronous Initialize; Run uses the prepared case. preparation_result.py extracts shared results without pulling the 2D viewer into 1D preparation.
7. Interrupt (partial): GUI only queues the request; worker writes stopAt writeNow, grants ten seconds, then terminates on timeout with an explicit unverified-state message. Owned reconstruction children are cleaned up. Solver execution restores stopAt endTime. Manual interruption cannot export or select a 1D remap snapshot. No saved-time fallback to fresh execution after a recorded 1D interruption. Native ASCII restart field checks are now active; full mesh/boundary consistency and alternate formats remain pending.

8. Snapshot storage contract: write_snapshot, validate_snapshot and profile_from_snapshot require the seven actual current-format arrays, consistent lengths and finite values. Missing phase fields are errors; no zero filling. Invalid supplied/final physical time rejects before publication. Existing synthetic tests now explicitly provide their former zero-phase arrays. This is fixture disclosure, not a change to physics expectations. The current format still lacks complete model-specific field/provenance requirements and complete handoff metadata validation remains pending.

9. Restart verification: restart_state.py validates the exact saved source selected by the planner, never falling back to older complete files. Supported native JWL c4/air and single-phase idealGas contracts require actual ASCII p/T/U/density/phase values; JWL positive-time restarts also require lambda.c4 and uniform/detonationPoints.c4. Actual solver launch and Exact 1 opt into verification; planning-only calls remain read-only inventories. Truncated boundary blocks, invalid internal values, inconsistent field counts and ambiguous time labels reject. INITIALIZED_SOLVER_RUN rejects positive-time solver history. Native Run guards active preparation/solver operations. Full mesh topology and boundary value validation, compressed/binary restart support and arbitrary imported model support remain unresolved.
10. Manual stop preserves the original writeInterval. Manual output cadence is preserved. The subsequent watchdog batch below changes sample processing and completion provenance, not the physical arrival criterion. Tests cover preservation, no silent fresh restart, positive first native 2D/3D Run, and reaction-state loss. The first same-case 2D/3D Run inspection exposed an undefined local introduced by an earlier broad replacement; repaired with dimension-specific active paths and positive regression coverage.

11. R-030/R-042 (partial): watchdog evaluates every complete sample in each chunk, instead of only the last line. CompletionRecord records watchdog_write_requested and watchdog_forced_stop, cleared on a new run. End Time cannot become a radius-stop success retrospectively. A requested remap-for-2D handoff also requires accepted live writeNow, zero return code and no forced stop. Such unverified handoff is blocked at export and source selection. Existing general Terminate arrival semantics outside remap-for-2D still have legacy behavior and require further review; metadata-only legacy snapshots and the independent harness are not fully audited. No front-position/conservative-transfer validation is claimed.

12. Generated remap runtime: remap_runtime.py explicitly bundles dependencies; remap_native_io.py shares strict source/receiver/coordinate/boundary readers between 2D and 3D. Missing fields no longer become fabricated ambient values in generated paths. Specific time must equal the verified source time. Pure library defaults and full handoff radius/provenance validation remain pending.
13. Snapshot postprocessing: exceptions preserve the completed solver result, record a separate diagnostic JSON and show an explicit GUI warning. Tests cover failure, retry and successful solver completion with unavailable snapshot.

14. Handoff radius integrity: generated 3D remap reads radius through the shared runtime module. Present invalid metadata cannot silently expand mapped extent. Valid positive radius is preserved; absent legacy metadata retains previous full-extent behavior. This does not establish complete handoff validity or eliminate effective-radius clipping. Regression includes malformed JSON/object/value cases.

15. Imported-2D lifecycle: successful regeneration records the exact preparation input snapshot; imported exact END uses the central stale/busy guard before preflight or controlDict mutation. Tests verify busy/stale rejection and initialized imported Run without regeneration. Imported source copying remains separate from initialization.
16. R-079 material import: removed density-nearest catalog naming and fabricated 4.5e6 energy. Parsed properties remain Custom; only explicitly present energy is retained. Partial Custom GUI load replaces the previous dictionary; get_case_inputs does not invent energy/E0. Missing custom editor values show UNSET. Accepting an incomplete dialog leaves invalid zero values which validation blocks. Existing catalog and frozen IG/JWL constants are unchanged. Full source-signature recovery and unsupported external physics remain pending.

17. R-100: loader summary and 3D GUI no longer infer remap from activationModel none. Explicit persisted remap_enabled selects remap, while original activation metadata remains preserved. 19 focused import/lifecycle tests passed. External remap provenance recovery remains pending.

18. Last allocation: explicit 3D model support gate, source-specific IG material requirements, explicit STL units with common conversion and legacy scale preservation, actual live probe radii, no JWL ideal-gas pre-run curve, charge-capture error transparency, loaded deltaT invalidation, no hidden output section, and authoritative charge preview geometry. See current issue evidence for scope and remaining limitations.

## Eight review subjects

1. State/lifecycle: native case fingerprints, explicit 1D Initialize, same-case Run and graceful manual stop implemented partially. Imported workflows, restart completeness, all entry-point concurrency checks and parallel/AMR interrupted resume validation remain unresolved. Native Run now blocks during active preparation/solver work.
2. Physics/materials: shared atmosphere implemented for direct generators; material catalog, identity and full source contracts remain unresolved. TNT discrepancies require explicit authoritative evidence before numerical alteration.
3. Mesh/initialization: manual initiation correctness implemented; mesh/dt/ignition-radius and requested/effective unification pending.
4. Remap: capture and artifact-presence guardrails plus feature gates implemented as above; writer/profile zero filling is now removed; generated readers now share strict native I/O; complete live handoff provenance and physical transfer validation remain unresolved.
5. Import/geometry: STL transform guard implemented; explicit STL units and import capability/provenance pending.
6. Outputs/viewer: snapshot postprocessing exceptions now have a distinct GUI warning; field availability, peak/impulse/arrival semantics and physical coordinates/preview integration pending.
7. Architecture/duplication: shared atmosphere, lifecycle, restart and remap I/O modules introduced; major extraction, nested inputs, legacy deletion and remap-core unification pending. No user artifacts deleted.
8. Testing/runtime: local source and executable identified, broad regressions and five tiny solver cases prepared/run. Environment extraction, CI smoke and performance benchmarking pending. No performance optimization or speedup claimed.

## Tests and exact reproduction

Python: C:\Users\migun\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe (3.12.14).
Set PYTHONPATH to the task work/python-packages directory; QT_QPA_PLATFORM=offscreen; PYTHONDONTWRITEBYTECODE=1. Packages are task-local, pinned for primary libraries using repository constraints.txt. Initial unpinned environment and Qt reinstall attempts are not product defects.

From the repository:

```text
python -m unittest discover -v
python -m unittest test_review_atmosphere test_generator_1d test_generator_1d_ig test_generator_2d test_generator_3d test_ig_source_state test_jwl_activation_energy test_jwl_source_energy -q
python -m unittest test_review_integrity test_remap_snapshot_1d test_generator_3d test_generator_2d -q
python -m unittest test_review_remap_gates test_remap_snapshot_1d test_generator_3d test_output_file_options test_tab_3d_gui_correctness -q
python -m unittest test_review_initiation test_review_remap_gates test_review_integrity test_generator_3d test_3d_correctness test_checkpoint1_case_integrity test_checkpoint3_safeguards -q
```

- Initial targeted baseline: 140 tests, 7 missing-PyQt import errors; environment subsequently supplied.
- Initial broad baseline: 925 tests, 2 failures, 5 errors, 11 skipped.
- After atmosphere: 98 tests passed. New regression first failed in all three dimensions, then passed.
- Capture/STL integration: 42 tests passed; later actual STL success regression also passed (7 integrity tests).
- Remap gates integration: 55 tests passed; all three new gate tests failed on baseline.
- Initiation integration: 104 tests passed; four invalid-point cases first failed on baseline.
- Broad after capture/STL: 933 tests, same 2 failures, 5 errors, 11 skipped as baseline. Later broad lifecycle run: 947 tests, same 2 failures, 5 errors and 11 skipped as baseline. No new failure remains in that run.

- Focused lifecycle/interrupt/cancellation/snapshot/GUI-health suite: 53 tests passed.
- Intermediate run mistakenly requested nonexistent test_execution_plan; this harness error is retained in interrupt-after.log. Actual planning tests are included by discovery and new test_review_interrupt.
- Existing immediate-kill and manual-remap snapshot expectations were changed to the requested graceful-stop/non-handoff contract. Replacement tests retain timeout and child-process cleanup assertions; no numerical expectations were changed.
- Actual explicit 1D preparation plus initialized same-case solver execution succeeded for JWL and IG. See initialize-runtime.log and initialize-smoke/results.json. This does not verify actual interruption/resume.

- Snapshot contract: initial new tests failed (9 subtest failures, 1 missing-r KeyError). After fixes, 72 focused capture/snapshot/UI/generator tests passed, including all new contract tests.
- Broad snapshot intermediate run: 951 tests, 2 baseline failures, 5 baseline errors plus 2 incomplete UI test fixtures. The two fixtures were then made explicit and passed in the 72-test focused run. No final full rerun after these fixture-only fixes; do not describe this intermediate run as fully green.
- Real solver output from 43 cells was captured, written, validated and converted back; all seven arrays were bit-for-bit identical. Evidence: snapshot-runtime.log. Serialization fidelity is not physical handoff validation.

- Restart integration: 64 tests passed, then 69 focused tests passed after adding cadence/fresh-run/concurrency/first-run coverage.
- Final broad restart run completed: 959 tests, 2 failures, 5 errors, 11 skipped; the same baseline failures/errors. Three additional tests were then added and passed in the 69-test targeted suite; production code was unchanged after that broad run.
- An earlier broad run stopped without a unittest summary during a GUI layout test. It is not counted as a pass. The isolated layout run reproduced only its existing width failure; the subsequent full run with faulthandler completed with the baseline result above. Cause of the earlier incomplete run is not established.
- Actual 1D Interrupt/Resume: JWL saved t=1.11703e-7 and resumed to 2.17757e-7 s; IG saved t=1.82227e-6 and resumed to 1.94843e-6 s. No forced termination; manual remap blocked. Both retained writeInterval=0.005. The smoke extends endTime to saved time+1e-7 only in disposable test cases. Source/EOS/activation constants are unchanged.
- The elevated process could not read the sandbox-installed Qt package directory. A separate task-local solver-python-packages directory contains the same pinned Qt versions for actual WSL smoke. No system Python packages changed. One harness attempt misread the dictionary helper's changed-key result as missing keys; fixed in the harness.

- Handoff regression: all 3 initial new tests failed before implementation. 65 focused completion/handoff/snapshot/storage tests then passed. Added accepted/failed/forced/return-code/reset and source-selection coverage.
- Latest full regression after handoff: 967 tests, 2 failures, 5 errors, 11 skipped, matching baseline failure/error identities. This historical run predates the shared remap batch below.

- Latest full regression: 976 tests, 2 failures, 5 errors, 11 skipped; failure/error identities match baseline. Focused shared-remap suite: 61 passed. Intermediate fixture/string expectation failures were corrected without altering numerical expectations. git diff --check passed.
- Actual standalone generated remap under WSL Python: 3D 216 cells (160 outside), 2D 72 cells (50 outside). All six output fields are finite and complete; outside pressure 85000 Pa, temperature 310 K and corresponding density are preserved. These check native I/O and mapping on actual meshes, not physical handoff or subsequent solver propagation.

- After handoff-radius correction: 977 tests completed, with the same 2 failures, 5 errors and 11 skipped; baseline/current failure identities were compared directly. Existing script-text assertion migrated to shared reader call. Actual 3D OpenFOAM remap smoke was repeated; results in remap-runtime-radius.log. No EOS or activation constants changed.

- Import batches: 32 lifecycle tests and 34 material/mesh/generator tests passed, followed by 37 combined imported UI/material/lifecycle tests. Initial full run (981 tests) exposed two old fixtures that assumed implicit initialization/material energy. Fixtures now explicitly record prepared inputs and original geometry-test energy; assertions on original mesh dictionaries remain unchanged. The building3D fixture additionally asserts incomplete imported material rejects before explicit energy is supplied. Final broad result is listed below.
- Usage checkpoint: 87% of five-hour quota consumed when documentation was refreshed; one user-controlled reset remains. This is continuation documentation, not a final implementation report. The user subsequently redeemed the last reset; no resets remain in the final allocation.

- Last allocation focused suites: model capabilities 19 passed; source/material contracts 32 passed; units integration 29 passed; live profile/lifecycle/handoff 15 passed; timestep/surface integration 21 passed; explicit display contracts 4 passed; canonical preview integration 25 passed; final display/generator tests 28 passed.
- Broad intermediate display run: 992 tests, 4 failures / 8 errors / 11 skips. New failures were old expectations for the explicitly removed misleading JWL plot, omitted live coordinates and hidden section. Tests now assert the corrected physical meaning and retain IG formula, cadence and coalesced drawing coverage. No numerical solver expectation was fitted.
- Four fresh final solver smokes (JWL 1D, IG 1D, JWL 2D, JWL 3D) each exited 0 with End. Logs and generated dictionaries under final-solver-smoke. This repeats actual executable checks against current source; it is not engineering accuracy validation.

Recorded baseline/current errors:

```text
baseline-tests.log
ERROR: test_edge_overlay_has_no_triangulation_diagonals (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_edge_overlay_has_no_triangulation_diagonals)
ERROR: test_mirrored_scalars_and_edges_are_symmetric (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_mirrored_scalars_and_edges_are_symmetric)
ERROR: test_wedge0_matches_volume_cells_and_quad_topology (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_wedge0_matches_volume_cells_and_quad_topology)
ERROR: test_imported_editable_2d (unittest.loader._FailedTest.test_imported_editable_2d)
ERROR: test_ui_preview_selects_validation (test_tab_validation.MainWindowRegistrationTests.test_ui_preview_selects_validation)
FAIL: test_status_bar_clips_when_narrow_without_clamping_window (test_3d_window_resizing.Test3DWindowResizing.test_status_bar_clips_when_narrow_without_clamping_window) (width=1100)
FAIL: test_default_opening_size (test_ui_layout_consistency.TestUILayoutConsistency.test_default_opening_size)
Ran 925 tests in 31.345s
FAILED (failures=2, errors=5, skipped=11)
regression-after-integrity.log
ERROR: test_edge_overlay_has_no_triangulation_diagonals (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_edge_overlay_has_no_triangulation_diagonals)
ERROR: test_mirrored_scalars_and_edges_are_symmetric (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_mirrored_scalars_and_edges_are_symmetric)
ERROR: test_wedge0_matches_volume_cells_and_quad_topology (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_wedge0_matches_volume_cells_and_quad_topology)
ERROR: test_imported_editable_2d (unittest.loader._FailedTest.test_imported_editable_2d)
ERROR: test_ui_preview_selects_validation (test_tab_validation.MainWindowRegistrationTests.test_ui_preview_selects_validation)
FAIL: test_status_bar_clips_when_narrow_without_clamping_window (test_3d_window_resizing.Test3DWindowResizing.test_status_bar_clips_when_narrow_without_clamping_window) (width=1100)
FAIL: test_default_opening_size (test_ui_layout_consistency.TestUILayoutConsistency.test_default_opening_size)
Ran 933 tests in 30.693s
FAILED (failures=2, errors=5, skipped=11)
regression-lifecycle-final.log
ERROR: test_edge_overlay_has_no_triangulation_diagonals (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_edge_overlay_has_no_triangulation_diagonals)
ERROR: test_mirrored_scalars_and_edges_are_symmetric (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_mirrored_scalars_and_edges_are_symmetric)
ERROR: test_wedge0_matches_volume_cells_and_quad_topology (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_wedge0_matches_volume_cells_and_quad_topology)
ERROR: test_imported_editable_2d (unittest.loader._FailedTest.test_imported_editable_2d)
ERROR: test_ui_preview_selects_validation (test_tab_validation.MainWindowRegistrationTests.test_ui_preview_selects_validation)
FAIL: test_status_bar_clips_when_narrow_without_clamping_window (test_3d_window_resizing.Test3DWindowResizing.test_status_bar_clips_when_narrow_without_clamping_window) (width=1100)
FAIL: test_default_opening_size (test_ui_layout_consistency.TestUILayoutConsistency.test_default_opening_size)
Ran 947 tests in 31.849s
FAILED (failures=2, errors=5, skipped=11)
regression-snapshot-contract.log
ERROR: test_edge_overlay_has_no_triangulation_diagonals (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_edge_overlay_has_no_triangulation_diagonals)
ERROR: test_mirrored_scalars_and_edges_are_symmetric (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_mirrored_scalars_and_edges_are_symmetric)
ERROR: test_wedge0_matches_volume_cells_and_quad_topology (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_wedge0_matches_volume_cells_and_quad_topology)
ERROR: test_imported_editable_2d (unittest.loader._FailedTest.test_imported_editable_2d)
ERROR: test_remap_no_source_does_not_replace_mapped_radius_with_domain (test_tab_2d_workflow.Tab2DWorkflowTests.test_remap_no_source_does_not_replace_mapped_radius_with_domain)
ERROR: test_remap_status_reports_snapshot_from_last_solver_state (test_tab_2d_workflow.Tab2DWorkflowTests.test_remap_status_reports_snapshot_from_last_solver_state)
ERROR: test_ui_preview_selects_validation (test_tab_validation.MainWindowRegistrationTests.test_ui_preview_selects_validation)
FAIL: test_status_bar_clips_when_narrow_without_clamping_window (test_3d_window_resizing.Test3DWindowResizing.test_status_bar_clips_when_narrow_without_clamping_window) (width=1100)
FAIL: test_default_opening_size (test_ui_layout_consistency.TestUILayoutConsistency.test_default_opening_size)
Ran 951 tests in 31.232s
FAILED (failures=2, errors=7, skipped=11)
regression-restart-final.log
ERROR: test_edge_overlay_has_no_triangulation_diagonals (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_edge_overlay_has_no_triangulation_diagonals)
ERROR: test_mirrored_scalars_and_edges_are_symmetric (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_mirrored_scalars_and_edges_are_symmetric)
ERROR: test_wedge0_matches_volume_cells_and_quad_topology (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_wedge0_matches_volume_cells_and_quad_topology)
ERROR: test_imported_editable_2d (unittest.loader._FailedTest.test_imported_editable_2d)
ERROR: test_ui_preview_selects_validation (test_tab_validation.MainWindowRegistrationTests.test_ui_preview_selects_validation)
FAIL: test_status_bar_clips_when_narrow_without_clamping_window (test_3d_window_resizing.Test3DWindowResizing.test_status_bar_clips_when_narrow_without_clamping_window) (width=1100)
FAIL: test_default_opening_size (test_ui_layout_consistency.TestUILayoutConsistency.test_default_opening_size)
Ran 959 tests in 35.367s
FAILED (failures=2, errors=5, skipped=11)
regression-handoff.log
ERROR: test_edge_overlay_has_no_triangulation_diagonals (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_edge_overlay_has_no_triangulation_diagonals)
ERROR: test_mirrored_scalars_and_edges_are_symmetric (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_mirrored_scalars_and_edges_are_symmetric)
ERROR: test_wedge0_matches_volume_cells_and_quad_topology (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_wedge0_matches_volume_cells_and_quad_topology)
ERROR: test_imported_editable_2d (unittest.loader._FailedTest.test_imported_editable_2d)
ERROR: test_ui_preview_selects_validation (test_tab_validation.MainWindowRegistrationTests.test_ui_preview_selects_validation)
FAIL: test_status_bar_clips_when_narrow_without_clamping_window (test_3d_window_resizing.Test3DWindowResizing.test_status_bar_clips_when_narrow_without_clamping_window) (width=1100)
FAIL: test_default_opening_size (test_ui_layout_consistency.TestUILayoutConsistency.test_default_opening_size)
Ran 967 tests in 35.439s
FAILED (failures=2, errors=5, skipped=11)
regression-shared-remap.log
ERROR: test_edge_overlay_has_no_triangulation_diagonals (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_edge_overlay_has_no_triangulation_diagonals)
ERROR: test_mirrored_scalars_and_edges_are_symmetric (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_mirrored_scalars_and_edges_are_symmetric)
ERROR: test_wedge0_matches_volume_cells_and_quad_topology (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_wedge0_matches_volume_cells_and_quad_topology)
ERROR: test_imported_editable_2d (unittest.loader._FailedTest.test_imported_editable_2d)
ERROR: test_ui_preview_selects_validation (test_tab_validation.MainWindowRegistrationTests.test_ui_preview_selects_validation)
FAIL: test_status_bar_clips_when_narrow_without_clamping_window (test_3d_window_resizing.Test3DWindowResizing.test_status_bar_clips_when_narrow_without_clamping_window) (width=1100)
FAIL: test_default_opening_size (test_ui_layout_consistency.TestUILayoutConsistency.test_default_opening_size)
Ran 976 tests in 32.821s
FAILED (failures=2, errors=5, skipped=11)
regression-radius.log
ERROR: test_edge_overlay_has_no_triangulation_diagonals (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_edge_overlay_has_no_triangulation_diagonals)
ERROR: test_mirrored_scalars_and_edges_are_symmetric (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_mirrored_scalars_and_edges_are_symmetric)
ERROR: test_wedge0_matches_volume_cells_and_quad_topology (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_wedge0_matches_volume_cells_and_quad_topology)
ERROR: test_imported_editable_2d (unittest.loader._FailedTest.test_imported_editable_2d)
ERROR: test_ui_preview_selects_validation (test_tab_validation.MainWindowRegistrationTests.test_ui_preview_selects_validation)
FAIL: test_status_bar_clips_when_narrow_without_clamping_window (test_3d_window_resizing.Test3DWindowResizing.test_status_bar_clips_when_narrow_without_clamping_window) (width=1100)
FAIL: test_default_opening_size (test_ui_layout_consistency.TestUILayoutConsistency.test_default_opening_size)
Ran 977 tests in 33.831s
FAILED (failures=2, errors=5, skipped=11)
regression-import-final.log
ERROR: test_edge_overlay_has_no_triangulation_diagonals (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_edge_overlay_has_no_triangulation_diagonals)
ERROR: test_mirrored_scalars_and_edges_are_symmetric (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_mirrored_scalars_and_edges_are_symmetric)
ERROR: test_wedge0_matches_volume_cells_and_quad_topology (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_wedge0_matches_volume_cells_and_quad_topology)
ERROR: test_imported_editable_2d (unittest.loader._FailedTest.test_imported_editable_2d)
ERROR: test_ui_preview_selects_validation (test_tab_validation.MainWindowRegistrationTests.test_ui_preview_selects_validation)
FAIL: test_status_bar_clips_when_narrow_without_clamping_window (test_3d_window_resizing.Test3DWindowResizing.test_status_bar_clips_when_narrow_without_clamping_window) (width=1100)
FAIL: test_default_opening_size (test_ui_layout_consistency.TestUILayoutConsistency.test_default_opening_size)
Ran 981 tests in 33.455s
FAILED (failures=2, errors=5, skipped=11)
regression-final-allocation.log
```

Do not disable these tests or change numerical expectations to obtain a green suite. Some failures require external fixtures/WSL permissions and some GUI layout checks fail at the current screen metrics.

## BlastFoam evidence

- Distro Ubuntu-20.04; OpenFOAM /opt/openfoam9/etc/bashrc.
- BlastFoam source HEAD 4e6ee07a0c1fc4629ee7206804f4f1fe802ec64c.
- Executable /home/naor/OpenFOAM/naor-9/platforms/linux64GccDPInt32Opt/bin/blastFoam.
- Read installed src/thermodynamicModels/specie/equationOfStates/MGEquationOfStates/idealGas/idealGasI.H: p=(gamma-1)*rho*e. Existing eConst contract e=Cv*T, Hf=0 matches written dictionaries.
- Smoke pressure 85000 Pa, temperature 310 K, endTime 1e-7 s; tiny fixed meshes and serial runs. 1D JWL, 1D IG, 2D JWL and 3D JWL each returned exit 0 and End. Additional manual-init 3D case logs included when complete.
- Commands per new case: blockMesh; cp -r 0.orig/. 0/; setFields; timeout 45 blastFoam. Run through wsl -d Ubuntu-20.04 after sourcing OpenFOAM. Full helper scripts and dictionaries/logs in evidence.
- Earlier harness attempts failed due environment-source return status and copying 0.orig into an existing 0 directory; fixed in the harness, no solver files/algorithms changed for those failures.
- Actual JWL solver time directory captured successfully: 43 cells, physical polyMesh radii, all six required JWL fields. This tests strict reader against real solver output.
- These are short startup/stepping smoke checks, not Phase D validation, remap handoff validation, AMR coverage, parallel restart coverage or long-time engineering accuracy evidence.

## Installed BlastFoam restart source evidence

At installed source HEAD 4e6ee07a0c1fc4629ee7206804f4f1fe802ec64c:
- src/compressibleSystem/compressibleSystem/compressibleSystem.C: U is MUST_READ/AUTO_WRITE; rhoU, rhoE and phi are NO_READ and reconstructed. Requiring those derived outputs as independent restart inputs would be misleading.
- src/thermodynamicModels/derived/twoPhaseFluidBlastThermo/twoPhaseFluidBlastThermo.C: both phase densities are MUST_READ/AUTO_WRITE.
- src/thermodynamicModels/activationModels/activationModel/activationModel.C, constructor: lambda is READ_IF_PRESENT with zero default. detonationPoints in uniform is also READ_IF_PRESENT. Missing files can therefore silently lose reaction history, which is why the GUI restart guard requires them at positive time.

## Exact next work and decisions

1. Full import regression completed: 981 tests, same 2 failures / 5 errors / 11 skips as baseline, with identities compared. Subsequent R-100 correction and 19 focused tests passed; no full rerun after that small change. R-100 now uses explicit remap_enabled; imported activation none is preserved without inferring radial provenance. Next implement supported/discovered generation model gating (R-092), then complete central source contracts.
2. Continue phase 1 central source/material/field/mesh contracts. Resolve the 1D TNT versus central-catalog signature against frozen validation records BEFORE changing its coefficients. Reuse atmosphere.py; do not reimplement it.
3. Continue lifecycle phase 2 from case_session.py, preparation_service_1d.py and current Run guards. Extend restart_state.py from verified native ASCII field checks to full mesh consistency, AMR and parallel evidence. Regenerated imported-2D session guard is implemented; finish remaining entry-point concurrency guards and import fidelity. Serial 1D JWL/IG Interrupt/Resume is verified; coverage across all dimensions is NOT established.
4. Continue handoff metadata and model-aware schema work. Generated 2D/3D readers now share strict native I/O, but complete physical transfer validity remains unproven. Require live handoff provenance and front position; manual interruption is not handoff. Preserve buffer inside physical radius and feature gates.
5. Continue remaining phases per register. Do not remove legacy implementations until caller migration and regression protection.

Standalone dependency issue repaired with explicit runtime bundle and actual WSL execution in both dimensions. 3D handoff radius metadata now fails explicitly if present but malformed, missing its radius, nonpositive, boolean or nonfinite. Absent legacy metadata still uses full source extent; complete provenance and front-position verification remain pending.

## Preserved and remaining risks

No physical calibration; IG energy/shell definitions and JWL V2 activation energy unchanged. Gauge/spatial output cadence unchanged. No design changes beyond required disabled remap control. No benchmark or performance optimization. Imported Custom properties now preserve absence instead of inheriting defaults; older complete Custom project dictionaries remain supported. No automatic atmospheric propagation across dimensions.

Remaining P0 issues mean the software should not be represented as review-complete. External review must inspect all pending register items, not just the modified files.

## Diff/stat at checkpoint

```text
 case_loader.py                             |  55 ++---
 completion_1d.py                           |  17 +-
 dialogs.py                                 |   3 +
 execution_plan.py                          |  33 ++-
 generator_1d.py                            |   4 +-
 generator_2d.py                            |  14 +-
 generator_3d.py                            | 360 +++++++----------------------
 ig_source_state.py                         |  55 +----
 main_new.py                                | 230 ++++++++++++++----
 material_validation.py                     |   8 +-
 models.py                                  |   1 +
 preparation_service_2d.py                  |  11 +-
 project_io.py                              |   2 +
 remap_fields_2d.py                         | 187 ++-------------
 remap_snapshot_1d.py                       | 256 ++++++++++----------
 solver_runner.py                           | 146 ++++++++----
 tab_1d.py                                  |  47 ++--
 tab_3d_general.py                          | 108 ++++++---
 test_3d_correctness.py                     |   4 +
 test_building3d_loader_roundtrip.py        |   7 +
 test_case_loader_dynamic_mesh_roundtrip.py |   2 +
 test_external_working_copy_2d.py           |   1 +
 test_generator_3d.py                       |   1 +
 test_gui_health_audit.py                   |  20 +-
 test_remap_fields_2d.py                    |   4 +
 test_remap_snapshot_1d.py                  |  42 +++-
 test_tab_1d_graph.py                       |  69 ++----
 test_tab_2d_workflow.py                    |   6 +
 viewer_widget.py                           |  46 ++--
 29 files changed, 841 insertions(+), 898 deletions(-)

```

git diff --stat excludes new untracked source/tests/documents; they are listed below.

```text
 M case_loader.py
 M completion_1d.py
 M dialogs.py
 M execution_plan.py
 M generator_1d.py
 M generator_2d.py
 M generator_3d.py
 M ig_source_state.py
 M main_new.py
 M material_validation.py
 M models.py
 M preparation_service_2d.py
 M project_io.py
 M remap_fields_2d.py
 M remap_snapshot_1d.py
 M solver_runner.py
 M tab_1d.py
 M tab_3d_general.py
 M test_3d_correctness.py
 M test_building3d_loader_roundtrip.py
 M test_case_loader_dynamic_mesh_roundtrip.py
 M test_external_working_copy_2d.py
 M test_generator_3d.py
 M test_gui_health_audit.py
 M test_remap_fields_2d.py
 M test_remap_snapshot_1d.py
 M test_tab_1d_graph.py
 M test_tab_2d_workflow.py
 M viewer_widget.py
?? _gui_verify_1d/
?? _gui_verify_freeair_kb/
?? _gui_verify_remap_2d/
?? _ig_plan_scratch/
?? _retest_1d/
?? _viper_compare/
?? atmosphere.py
?? case_session.py
?? docs/architecture-review-2026-09-10/
?? geometry_units.py
?? preparation_result.py
?? preparation_service_1d.py
?? remap_capabilities.py
?? remap_native_io.py
?? remap_runtime.py
?? restart_state.py
?? source_capabilities.py
?? test_review_atmosphere.py
?? test_review_dt_surfaces.py
?? test_review_embedded_remap.py
?? test_review_handoff.py
?? test_review_import_material.py
?? test_review_initiation.py
?? test_review_integrity.py
?? test_review_interrupt.py
?? test_review_lifecycle.py
?? test_review_live_profiles.py
?? test_review_model_capabilities.py
?? test_review_remap_gates.py
?? test_review_restart.py
?? test_review_snapshot_contract.py
?? test_review_snapshot_failure.py
?? test_review_stl_units.py
?? triplePointShockInteration/

```

## Manual verification checklist

- Inspect per-dimension atmosphere inputs and generated rho.air for different P/T.
- Confirm IG energy and written source state match frozen reference.
- Try outside/nonfinite and valid manual initiation; check exact written point.
- Test scaled/translated real STL; transformation failure must block Initialize.
- Confirm Cylindrical 2D remap disabled and IG source rejected.
- Delete a required field or coordinate source in a disposable copy; capture must fail.
- Remove one snapshot artifact in a disposable copy; fallback must be blocked.
- Verify independent unchanged research directories; no commits or discarded changes.
- Track remaining stale/Interrupt/Resume and handoff issues explicitly before sign-off.
