# Work plan

## Stage 1 — reliability

Done in the October program and not reopened:

- 1D initialize, run, end-time edit, radius stop, save/open, interrupt/resume, validation and time history.
- 2D fixed and dynamic mesh, serial and parallel, resume, gauges, time history, save/open, JWL and Ideal-Gas remap.

Done this batch:

- Direct Charge validation no longer uses a leftover 1D remap radius.
- Terminate status names an End Time ceiling miss instead of a generic failure.
- Radio label no longer relies on a sentence that the form clipped.
- Both of those 2D fixes were checked on a shown window.
- Ideal-Gas whole-cell density is the user density again.
- Fixed-mesh partial-cell initialization is available and off by default.
- Balance off was confirmed in a parallel run, including a 3D AMR case.
- 3D fixed serial, and 3D AMR with two cores, were interrupted and resumed on a shown window.
- Seeded JWL mass is measured after initialization and shown apart from the base-mesh estimate.
- Partial-cell JWL was initialized, run briefly, saved, and reloaded on a shown window.

Still open:

- Parallel AMR `probes::updateMesh` signal 11. A redistribution run reached `probes::findElements`, warned once, and the probe series stayed complete. Signal 11 was not reproduced. Balance off is not the fix. The root cause remains an unconfirmed hypothesis.
- Tab contents other than the status line. The inventory and the gaps are in `TAB_COVERAGE.md`.

## Stage 1 pause

Paused on 10 Nov by an explicit decision. The open list above, including `TAB_COVERAGE.md`, stays open. Stage 2 does not wait for those items.

## Stage 2 — charge mesh and AMR

Started.

1. Hemisphere on a reflecting ground is a separate shape. Sphere volume is unchanged. Sphere, Hemisphere, and Cylinder share Ideal-Gas and JWL on 2D. `Work\_ggui_stage2\hemi_ref_L4` finished at 100 µs with initiation at the origin. The default buffers filled that 20-cell domain once the front arrived. Separate cases then showed that `beginUnrefine` keeps the startup charge, a higher unrefine threshold removes it, and a 4D domain keeps coarse cells at the same time. 3D still has no Hemisphere.
2. Startup `level` and runtime `maxRefinement` are both counts from the base mesh. The first reconstruction uses 4 and 4, not 4 plus another 4.
3. Comparison uses the written mesh description. The images are not required.
4. Platform and GPU notes stay separate from the mesh change. No migration without a measurement.
