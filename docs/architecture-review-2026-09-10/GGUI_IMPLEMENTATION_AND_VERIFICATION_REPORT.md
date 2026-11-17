# GGUI architecture review — implementation and verification report

Date: 2026-09-11. This report closes the available work allocation, **not the engineering review**.

## Executive summary

**INCOMPLETE — NOT APPROVED FOR REVIEW SIGN-OFF.** The requested complete 66-issue implementation was not achieved within the available allocations. Confirmed priority work remains. No claim of full BlastFoam compatibility, physical calibration, complete handoff validity or production readiness is made.

Completed changes strengthen native/imported case consistency, manual Interrupt/Resume, snapshot and remap input integrity, atmospheric initialization, imported material preservation, unsupported-model generation guards, STL units/transforms, probe-coordinate display and charge geometry preview. Shared contracts replace several local fallback paths. Frozen IG source-energy definitions and JWL V2 activation physics were preserved.

Delivery counts from the register: **{"PARTIALLY_IMPLEMENTED": 21, "IMPLEMENTED": 10, "PENDING": 35}**. Partially implemented issues remain open. In the coverage table, BLOCKED means unfinished at the resource boundary; it does not imply every such issue needs user approval or an engineering decision. R-080 is a specific unresolved numerical/material identity decision.

Four fresh tiny solver cases (JWL 1D, IG 1D, JWL 2D and JWL 3D) exited 0 and printed End. Final isolated regression executed 93 modules and reported 992 tests. Incomplete modules: 1. New failure/error identities relative to the original baseline: 2. Exact limitations and results follow.

## Repository state and artifacts

- Starting HEAD: e774b1ec1da93b43bfc05dfe9ecae8eba8fc3e8a.
- Ending HEAD: e774b1ec1da93b43bfc05dfe9ecae8eba8fc3e8a.
- Branch: feat/ig-isothermal-burst.
- Working repository: C:/Users/migun/Desktop/GGUI.
- No commits, pushes, pull requests, resets or history rewrites. Changes remain in the original working tree.
- Existing research directories were preserved: _gui_verify_1d, _gui_verify_freeair_kb, _gui_verify_remap_2d, _ig_plan_scratch, _retest_1d, _viper_compare and triplePointShockInteration.
- GGUI_REVIEW_REGISTER.json contains all issue definitions, targets, dependencies and acceptance criteria. GGUI_IMPLEMENTATION_PLAN.md is the original full plan. GGUI_IMPLEMENTATION_CHECKPOINT.md contains detailed chronological implementation evidence.
- GGUI_CHANGES.patch contains tracked-file changes. **It does not contain untracked new modules**; the ZIP source directory and GGUI_SOURCE_SHA256.json include them. Use the ZIP or working tree for complete review.

## Review coverage — every issue

| Issue | Final disposition | Actual delivery | Evidence / remaining scope |
|---|---|---|---|
| R-013 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | Native and regenerated imported-2D cases now record central CaseSession inputs. Imported exact END also checks stale/busy state before dictionary writes. Core/physics changes require Initialize. Complete import/runtime patch and all lifecycle entry-point audit remains pending. |
| R-078 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | Native and regenerated imported-2D cases now record central CaseSession inputs. Imported exact END also checks stale/busy state before dictionary writes. Core/physics changes require Initialize. Complete import/runtime patch and all lifecycle entry-point audit remains pending. |
| R-043 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | Interrupt queues stopAt writeNow on worker, permits ten-second grace, and cleans owned reconstruction child. Resume command restores stopAt endTime. Manual 1D checkpoints cannot be remap sources; absent saved time cannot silently restart interrupted 1D from zero. Actual solver launch and Exact 1 now verify required native ASCII fields, finite values, compatible counts, boundary structure, lambda.c4 and saved detonation-point state. Advanced cases cannot silently run fresh. Serial 1D JWL and IG interrupted without forced termination and resumed to later times; configured output interval preserved. Parallel/AMR runtime coverage and complete mesh/boundary consistency remain pending. |
| R-099 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | Native and regenerated imported-2D cases now record central CaseSession inputs. Imported exact END also checks stale/busy state before dictionary writes. Core/physics changes require Initialize. Complete import/runtime patch and all lifecycle entry-point audit remains pending. |
| R-017 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | CaseSession stores detached input snapshots and stale state; native Run paths require explicit Initialize. 1D Initialize prepares in a worker and Run uses the same case. Regenerated imported 2D now has session coverage; full edit/runtime patch coverage remains pending. |
| R-077 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | CaseSession stores detached input snapshots and stale state; native Run paths require explicit Initialize. 1D Initialize prepares in a worker and Run uses the same case. Regenerated imported 2D now has session coverage; full edit/runtime patch coverage remains pending. |
| R-075 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | Loaded deltaT survives unchanged load but is invalidated when recorded relevant geometry/refinement signature changes. Regression covers cell-size edit. Full effective mesh/time-step unification is R-090 and remains pending. |
| R-079 | IMPLEMENTED | IMPLEMENTED | 3D case loader no longer identifies catalog materials by density or invents energy. Imported values remain Custom; partial properties replace previous GUI values instead of merging. Missing energy stays unavailable and regeneration validation rejects it. Regression covers catalog-like densities, explicit energy and partial GUI load. Complete external model/provenance support remains R-088. |
| R-081 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | Added central source-specific material requirements and explicit 3D generation model contract. Complete source/activation/field contract unification remains pending. |
| R-091 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | Shared atmosphere covers direct generators; generated remap now preserves actual receiver fields rather than inserting atmospheric defaults. Actual 2D/3D mesh smokes preserve outside pressure, temperature and density. Full caller audit remains pending. |
| R-018 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | Central material validation now accepts generic rho/energy for IG Custom without requiring JWL keys. Existing JWL requirements retained. Full UI/model adoption remains pending. |
| R-092 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | source_capabilities.py distinguishes discovered from supported (without claiming validated). 3D generator rejects unsupported EOS/activation/thermo before writes; dropdowns disable unsupported discovered tokens while preserving loaded selection. Other dimensions and complete imported physics require further audit. |
| R-014 | IMPLEMENTED | IMPLEMENTED | Invalid/nonfinite manual initiation rejected before writing; removed physical point clamping; valid coordinates preserved. 104 focused tests passed. Tiny manual-init solver result is recorded separately. |
| R-090 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-015 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-049 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-050 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-054 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-062 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-063 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-074 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-098 | IMPLEMENTED | IMPLEMENTED | Failed charge-capture calculation now displays Unavailable — check inputs and its error tooltip, never Safe (Auto). |
| R-026 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-027 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-028 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-029 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-031 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | Shared strict native readers now serve generated 2D/3D remap; incomplete source/receiver fields, coordinates and corrupt snapshot pairs reject. Standalone runtime dependencies copied explicitly and verified in WSL Python. Model-specific schemas, library-only defaults and complete handoff metadata validation remain pending. |
| R-032 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | Shared strict native readers now serve generated 2D/3D remap; incomplete source/receiver fields, coordinates and corrupt snapshot pairs reject. Standalone runtime dependencies copied explicitly and verified in WSL Python. Model-specific schemas, library-only defaults and complete handoff metadata validation remain pending. |
| R-042 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | End Time takes precedence over retrospective wave arrival in Terminate completion. Remap-for-2D requires a live accepted write request, exit code zero, and no forced stop. Source resolution/export rejects unverified requested handoff. Reset clears provenance. Independent harness, metadata-only legacy sources and physical front-position audit remain pending. |
| R-037 | IMPLEMENTED | IMPLEMENTED | 2D radio disabled; direct 3D generator rejects requested 2D source before directory creation. Legacy stored selection preserved and generator blocked. |
| R-040 | IMPLEMENTED | IMPLEMENTED | 3D generation requires consistent supported source-model evidence; IG and conflicts blocked before directory creation. Specific model/provenance regressions pass. Does not assert handoff correctness. |
| R-041 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | Manual 1D interruption is blocked from remap resolution/export, verified both in tests and real JWL/IG serial Interrupt/Resume smokes. Complete provenance/schema treatment across embedded and imported paths remains pending. |
| R-033 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | Shared strict native readers now serve generated 2D/3D remap; incomplete source/receiver fields, coordinates and corrupt snapshot pairs reject. Standalone runtime dependencies copied explicitly and verified in WSL Python. Model-specific schemas, library-only defaults and complete handoff metadata validation remain pending. |
| R-034 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | Generated 2D/3D remap requires exact verified specific time; nearest-time fallback removed. 3D generation rejects mismatched specific time. Broader UI and preflight consistency remains pending. |
| R-039 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-100 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | Removed activationModel none as proof of remap in loader summary and GUI. Explicit remap_enabled is preserved; original activation metadata remains unchanged. Focused tests pass. External source provenance recovery and unsupported-model generation gating remain pending. |
| R-019 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-020 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | Snapshot exceptions after solver exit preserve solver completion and write ggui_snapshot_status.json; GUI reports Done — remap snapshot unavailable. Failure/retry and GUI regression coverage added. Other postprocessing failure paths remain to audit. |
| R-030 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | GUI watchdog now evaluates every complete probe sample, preserving the existing physical criterion and recording the first crossing. Middle-of-chunk regression failed before and passed after. Independent command-line harness audit remains pending. |
| R-088 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-059 | IMPLEMENTED | IMPLEMENTED | Failed STL read/transform/save/verification raises; missing backend cannot transform; successful PyVista cube scale+translation test passes. Source unchanged. Runtime snappy obstacle smoke remains desirable. |
| R-093 | IMPLEMENTED | IMPLEMENTED | Explicit source-unit choice when adding STL; shared unit conversion for preview and generation, persisted units, metre offsets. Legacy saved scale retained with default metre basis. Real PyVista conversion equivalence and serialization tests pass. |
| R-089 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-055 | BLOCKED — remaining implementation at allocation limit | PARTIALLY_IMPLEMENTED | Runner reads actual OpenFOAM probe coordinates in header order; live 1D plot uses their radii and refuses a missing/mismatched coordinate set. Nonuniform-radius regression passes. Broader restart/header-change runtime validation remains pending. |
| R-056 | IMPLEMENTED | IMPLEMENTED | JWL pre-run plot no longer shows ideal-gas pressure as JWL state; explicit unavailable-until-initialized title. IG retains ambient-plus-charge-energy sketch. Tests assert both behaviors. |
| R-082 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-025 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-101 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-076 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-069 | IMPLEMENTED | IMPLEMENTED | Removed automatic midXY fallback; only explicitly defined enabled sections are exported. Surface cadence test now explicitly defines its section and retains all cadence assertions. |
| R-071 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-060 | IMPLEMENTED | IMPLEMENTED | Preview consumes physical_charge_geometry used by generator; cylinder uses mass/rho/LbyD and selected axis, cuboid uses canonical dimensions. PyVista bounds test confirms cylinder dimensions and axis. |
| R-080 | NEEDS FURTHER ENGINEERING DECISION | PENDING | Further engineering verification required: 1D TNT uses A=371.2e9 B=3.23e9 R2=0.95 omega=0.30, central catalog uses A=373.77e9 B=3.7471e9 R2=0.90 omega=0.35. Do not silently switch frozen numerical definitions; establish authoritative validated material signature first. |
| R-083 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-096 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-097 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-094 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-066 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-048 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-095 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-038 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-087 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-086 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-084 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-085 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |
| R-061 | BLOCKED — remaining implementation at allocation limit | PENDING | Not implemented in this checkpoint; see phase/dependencies/tests in initial plan. |

## Changes by the eight review subjects

### 1. State, lifecycle and consistency

CaseSession stores detached initialized inputs and conservative edit impacts. Native Run and regenerated imported-2D Run require a matching initialized session. Stale edits, including cores, block Run before runtime writes; display choices remain exempt. 1D gained explicit asynchronous Initialize and runs the same prepared directory. Imported-2D successful generation records its input snapshot. MainWindow still owns substantial coordination and is not fully decomposed.

Manual stop queues writeNow on the runner thread, preserves configured output cadence, waits for graceful exit, then marks forced termination unverified. Resume restores stopAt endTime and selects the same case. Native ASCII saved-state verification checks required fields, counts, finite values and basic boundary structure. Positive-time JWL restarts also require lambda.c4 and saved detonation-point state. No silent fresh run after recorded progress. Actual serial 1D JWL/IG interrupt/resume evidence exists; parallel/AMR and all imported models are not verified.

### 2. Physics, materials, atmosphere and source models

atmosphere.py centralizes the original IG ideal-gas relation R=(1.4-1)*718, while each dimension retains independent P/T. Direct generators and generated remap receiver paths no longer insert the inconsistent atmospheric defaults previously identified. No propagation of user inputs between dimensions.

Imported material naming based on density was removed. Parsed values remain Custom, absent energy remains absent, and partial Custom dictionaries replace prior values rather than inheriting unrelated defaults. The dialog shows missing values as UNSET; incomplete acceptance remains invalid and generation validation blocks it. This is not a complete external-case lossless importer.

source_capabilities.py separates discovered, supported and validated vocabulary; only supported 3D generation contracts are selectable. No model is promoted to validated by discovery. Unsupported EOS/activation/thermo choices are rejected before case writes and imported tokens remain visible. IG Custom validation requires generic density/energy instead of unrelated JWL coefficients. Full model-wide schema and catalog unification remain open.

**R-080 decision:** 1D TNT uses A=371.2e9, B=3.23e9, R2=0.95, omega=0.30; central TNT uses A=373.77e9, B=3.7471e9, R2=0.90, omega=0.35. These were not silently unified because doing so changes frozen numerical definitions. An authoritative material signature and validation history must decide whether these are distinct parameterizations or an implementation defect. Other unfinished tasks can proceed independently.

### 3. Mesh, initialization and requested/effective values

Manual initiation outside requested/effective domain or nonfinite coordinates now rejects rather than relocating ignition. Valid coordinates are preserved. Loaded deltaT remains unchanged until relevant geometry/refinement inputs change, then is invalidated. Charge-capture calculation failure no longer displays Safe.

Existing technical policies for mesh alignment, minimum cells, charge capture and ignition buffers were retained. Full common resolved mesh/init planning and requested/effective reporting were not completed. Automatic adjustment is not considered an error merely because it exists.

### 4. Remap and dimensional integrity

Snapshot presence is distinct from validity: half-written/corrupt pairs block fallback. Capture requires actual native fields and physical coordinates; array writing/validation requires all seven fields of the current supported format. No invented radius or zero phase field in those paths. Generated 2D/3D scripts share strict source/receiver parsing and an explicit standalone dependency bundle. Specific time must match the verified source; nearest-time substitution was removed. Invalid present handoff-radius metadata rejects rather than becoming full extent. Absent legacy metadata still has legacy behavior and is not proof of handoff.

Manual interruptions cannot supply a remap handoff. Requested remap-for-2D completion requires an accepted live write request, zero exit code and no forced stop; End Time cannot become a handoff success through retrospective arrival history. All complete watchdog samples are checked. IG downstream remap and unsupported 2D-to-3D remain gated. activationModel none is no longer treated as remap provenance.

Outstanding: complete model-specific schemas, legacy metadata-only provenance, physical front-position validation, conservative-transfer verification, effective-radius transparency, library-only defaults and independent command-line harness paths. The standalone mesh smokes demonstrate native I/O and outside-state preservation, not engineering handoff correctness.

### 5. External import and STL

STL read/transform/write/verification failures block instead of copying untransformed geometry. Explicit m/cm/mm/in selection uses geometry_units.py in both viewer and generator; offsets are metres and scale is an additional multiplier. Old saved scale values retain their numerical effect through default metre units. Units persist in obstacle data/project records. PyVista equivalence tests confirm explicit millimetres produce the same output as the previous total scale conversion. Imported arbitrary physics, boundaries and geometry provenance still need a full lossless-regeneration gate.

### 6. Outputs, probes, viewer and semantics

Live 1D pressure plots use actual OpenFOAM probe-header coordinates in recorded order. Missing/mismatched coordinates show unavailable instead of an invented uniform radial grid. JWL pre-run pressure no longer displays ideal-gas estimates; the existing IG sketch remains, with its discretization limitations. Canonical physical_charge_geometry now supplies 3D preview dimensions, including cylinder L/D and axis. Hidden automatic midXY output was removed; enabled user sections alone determine section output.

Peak/arrival/impulse semantics, field availability in every dialog/viewer and output-plan unification remain open. In particular existing Peak choices and two Arrival options must not be interpreted as verified engineering temporal metrics. These remaining issues are explicitly in the register, not silently relabeled as fixed.

### 7. Architecture, duplication and cleanup

New shared modules: atmosphere, case_session, preparation_result, preparation_service_1d, restart_state, remap_capabilities, remap_runtime, remap_native_io, source_capabilities and geometry_units. Existing physical_charge_geometry is reused. Generated remap parser duplication was reduced after caller migration/tests. MainWindow extraction, nested 3D input configurations, remaining legacy refinement/cadence cleanup and repository hygiene are incomplete. No research artifacts were deleted to make the tree appear clean.

### 8. Performance, environment and reliability

Local WSL/OpenFOAM/BlastFoam source and executable were identified and used. Heavy 3D preparation is still not fully moved off the UI thread. Environment configuration extraction, actual CI smoke integration, discovery benchmarks/cache review and viewer/reconstruction demand profiling remain pending. **No performance optimization or speedup is claimed.** No before/after benchmark exists because measurement-driven performance work was not completed. Sampling fidelity was not intentionally reduced.

## Requested → effective policies and numerical preservation

| Input / policy | Result in this work |
|---|---|
| Independent P/T per dimension | Same original ideal-gas relation derives that dimension's density. |
| Valid manual ignition point | Written unchanged; invalid point rejects. |
| STL coordinates, source units, scale | Coordinates × unit-to-metre factor × multiplier; metre offsets added. |
| Legacy STL scale | Existing total numeric conversion preserved. |
| Loaded deltaT with changed mesh/source signature | Loaded override invalidated; existing automatic calculation used. Complete mesh-plan unification still pending. |
| Specific remap time | Exact verified time required; no nearest selection. |
| Physical remap buffer | Existing inside-radius policy preserved; no calibration or policy redesign. |
| Surface output without sections | No hidden plane created. |
| Cylinder preview | Canonical mass/density/LbyD dimensions and selected axis. |

IG shell/energy definitions, JWL V2 activation, EOS coefficients, BlastFoam discretization and solver algorithms were not calibrated. No UFC/KB/VIPER/experimental agreement was used to tune coefficients. Existing synthetic fixtures were changed only to make inputs explicit or assert the requested corrected behavior; no solver numeric expectations were fitted.

## Persistence and compatibility

Old source-model normalization remains at loading boundaries. New obstacle units default to metres so saved scale arithmetic is unchanged. Complete Custom dictionaries still load; incomplete dictionaries now stay incomplete. Imported activation metadata is retained while explicit remap_enabled controls remap selection. Lifecycle input snapshots are in-memory contracts, not a complete persisted ProjectSession implementation. Old remap metadata and arbitrary external restart formats remain limited.

## Verification environment and exact commands

Python 3.12.14: C:/Users/migun/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe.
Task-local packages follow repository constraints; PYTHONPATH points to work/python-packages, QT_QPA_PLATFORM=offscreen, PYTHONDONTWRITEBYTECODE=1. Actual elevated Qt runtime uses work/solver-python-packages due package-directory access restrictions; same pinned Qt versions, no system Python changes.

```text
python -X faulthandler -m unittest discover -v
python work/run_isolated_regression.py
python -m unittest test_review_model_capabilities test_generator_1d_ig test_checkpoint3_safeguards test_review_import_material -q
python -m unittest test_review_stl_units test_review_integrity test_generator_3d test_review_model_capabilities test_review_lifecycle -q
python -m unittest test_tab_1d_graph test_generator_3d test_review_live_profiles test_review_stl_units -q
python work/generate_final_smoke.py
wsl -d Ubuntu-20.04 -- bash /mnt/c/Users/migun/Documents/Codex/2026-09-10/new-chat/work/run_final_smoke.sh
git diff --check
```

Run unittest module commands from the repository; task scripts from the task directory. The isolated runner launches each test module in a fresh subprocess (two independent subprocesses concurrently), with a 90-second per-module timeout and retained logs. All changed/new Python sources were also compiled in memory without creating bytecode; git diff --check passed. These static checks do not replace solver runs.

## Test results and unresolved failures

Initial baseline: 925 tests, 2 failures, 5 errors, 11 skipped. Later complete runs: 981 and 988 tests with the same baseline identities. The 992-test intermediate display run exposed expected old graph/hidden-section assertions; corrected tests preserve formula/cadence checks while reflecting explicit new contracts. The final single-process run ended during a GUI layout test with no unittest summary. Its cause is unestablished; it is not a pass.

Final isolated run: **93 modules; 992 reported tests; 1 incomplete modules.**

Failure/error identities:
```text
ERROR: test_artifact_policy_debug_summary_untracked (test_checkpoint3_safeguards.LoggingAndImportTests.test_artifact_policy_debug_summary_untracked)
ERROR: test_edge_overlay_has_no_triangulation_diagonals (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_edge_overlay_has_no_triangulation_diagonals)
ERROR: test_mirrored_scalars_and_edges_are_symmetric (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_mirrored_scalars_and_edges_are_symmetric)
ERROR: test_ui_preview_selects_validation (test_tab_validation.MainWindowRegistrationTests.test_ui_preview_selects_validation)
ERROR: test_wedge0_matches_volume_cells_and_quad_topology (test_axisymmetric_mesh_mirror.MeridionalMeshOverlayTests.test_wedge0_matches_volume_cells_and_quad_topology)
FAIL: test_default_opening_size (test_ui_layout_consistency.TestUILayoutConsistency.test_default_opening_size)
FAIL: test_gitignore_covers_ui_review_dir (test_ui_review_mode.UIReviewModeTests.test_gitignore_covers_ui_review_dir)
FAIL: test_status_bar_clips_when_narrow_without_clamping_window (test_3d_window_resizing.Test3DWindowResizing.test_status_bar_clips_when_narrow_without_clamping_window) (width=1100)
```

New identities relative to baseline:
```text
ERROR: test_artifact_policy_debug_summary_untracked (test_checkpoint3_safeguards.LoggingAndImportTests.test_artifact_policy_debug_summary_untracked)
FAIL: test_gitignore_covers_ui_review_dir (test_ui_review_mode.UIReviewModeTests.test_gitignore_covers_ui_review_dir)
```

Incomplete modules:
```text
[
  {
    "module": "test_imported_editable_2d",
    "exit_code": 1,
    "tests": null,
    "problems": [],
    "complete": false
  }
]
```

Baseline limitations include two GUI-width assertions, three unavailable external viewer fixtures, a WSL UNC import access failure, and sandbox access to the UI preview session file. Isolated module results can differ where test order previously affected the layout; exact logs remain authoritative. The two additional isolated Git checks returned exit 128 when Git could not access repository metadata from the spawned harness. A direct rerun from the repository of test_checkpoint3_safeguards and test_ui_review_mode passed all 36 tests (git-tests-direct.log). The incomplete imported module is the same WSL UNC permission failure as baseline. These were not hidden or counted as passes in the isolated summary. Tests were not disabled to force green results.

## BlastFoam / OpenFOAM verification

- Ubuntu-20.04; /opt/openfoam9/etc/bashrc.
- BlastFoam source HEAD 4e6ee07a0c1fc4629ee7206804f4f1fe802ec64c.
- Executable /home/naor/OpenFOAM/naor-9/platforms/linux64GccDPInt32Opt/bin/blastFoam.
- Final fresh JWL 1D, IG 1D, JWL 2D, JWL 3D: all return code 0 and End. Commands: blockMesh, copy 0.orig contents, setFields, timeout 45 blastFoam. P=85000 Pa, T=310 K, endTime=1e-7 s; tiny serial fixed meshes.
- Earlier manual 3D ignition solver smoke passed.
- Actual JWL/IG serial 1D Interrupt/Resume advanced from saved times with no forced termination and retained writeInterval=.005. Exact times/logs are in checkpoint evidence.
- Actual 43-cell JWL snapshot roundtrip retained all seven arrays bit-for-bit.
- Standalone generated remap: 216-cell 3D / 72-cell 2D meshes, complete finite fields, preserved P/T/rho outside the mapped region in 160 / 50 cells respectively.
- No long-time accuracy, parallel/AMR resume, subsequent remap propagation or complete physical handoff validation is claimed.

## Changed files

- atmosphere.py
- case_loader.py
- case_session.py
- completion_1d.py
- dialogs.py
- execution_plan.py
- generator_1d.py
- generator_2d.py
- generator_3d.py
- geometry_units.py
- ig_source_state.py
- main_new.py
- material_validation.py
- models.py
- preparation_result.py
- preparation_service_1d.py
- preparation_service_2d.py
- project_io.py
- remap_capabilities.py
- remap_fields_2d.py
- remap_native_io.py
- remap_runtime.py
- remap_snapshot_1d.py
- restart_state.py
- solver_runner.py
- source_capabilities.py
- tab_1d.py
- tab_3d_general.py
- test_3d_correctness.py
- test_building3d_loader_roundtrip.py
- test_case_loader_dynamic_mesh_roundtrip.py
- test_external_working_copy_2d.py
- test_generator_3d.py
- test_gui_health_audit.py
- test_remap_fields_2d.py
- test_remap_snapshot_1d.py
- test_review_atmosphere.py
- test_review_dt_surfaces.py
- test_review_embedded_remap.py
- test_review_handoff.py
- test_review_import_material.py
- test_review_initiation.py
- test_review_integrity.py
- test_review_interrupt.py
- test_review_lifecycle.py
- test_review_live_profiles.py
- test_review_model_capabilities.py
- test_review_remap_gates.py
- test_review_restart.py
- test_review_snapshot_contract.py
- test_review_snapshot_failure.py
- test_review_stl_units.py
- test_tab_1d_graph.py
- test_tab_2d_workflow.py
- viewer_widget.py

## Plan deviations and next implementation steps

Correctness barriers and isolated shared contracts were implemented incrementally before completing every earlier phase, because native/imported lifecycle and remap dependencies overlapped. This was not a big-bang rewrite. Resource limits prevented full plan execution; untouched phases are explicitly listed instead of reported as complete.

1. Review current source and manifest; do not rerun mutation scripts blindly or revert preserved user artifacts.
2. Finish physical handoff/provenance and model-aware snapshot contracts, including standalone/legacy paths.
3. Complete authoritative material identity decision R-080 without silently changing frozen TNT coefficients; finish source/field contracts in every dimension.
4. Finish resolved mesh/init/output planning and remaining automatic-adjustment transparency.
5. Finish lossless import gates, field/output semantics (Peak, I+, Arrival), lifecycle coverage and 3D preparation threading.
6. Profile viewer/reconstruction/discovery before optimizing; centralize environment and add real CI solver smoke.
7. Repeat final regression and engineering validation after each remaining batch. The current report is not an approval to release.

## Risks requiring external review and manual checklist

- Compare per-issue evidence with remaining P0 findings; do not equate a passing tiny solver case with validated engineering output.
- Initialize/edit/Run/Interrupt/Resume each dimension and imported 2D; test core-count and output edits, display-only edits, missing restart files and forced stop.
- Verify atmosphere independently per tab; confirm frozen IG/JWL definitions against existing references.
- Load partial/unknown external materials and unsupported model tokens; ensure regeneration rejects missing physics rather than substituting values.
- Import m/mm/cm/in STL, inspect preview versus generated coordinates, test project roundtrip and legacy scale.
- Inspect cylinder axis/dimensions against canonical initialization, actual probe radii, and no fabricated JWL pre-run pressure.
- Corrupt one snapshot artifact or remove a required field/coordinate; remap must fail. Test specific-time mismatch and invalid radius metadata.
- Audit remaining Peak/Arrival/Impulse names and actual available fields before using exported quantities for engineering decisions.
- Check independent research directories remain untouched and inspect every source diff, new module and regression fixture update.

## git diff --stat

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

## git status --short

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

Tracked diff statistics exclude untracked new files. The source manifest and archive cover both.
