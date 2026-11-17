# GGUI architecture implementation plan and audit register

Status: implementation not complete. This is the initial plan, not a completion report.

## Baseline

- Branch: feat/ig-isothermal-burst
- Starting HEAD: e774b1ec1da93b43bfc05dfe9ecae8eba8fc3e8a (same as review).
- No tracked modifications at start. Preserve _gui_verify_1d/, _gui_verify_freeair_kb/, _gui_verify_remap_2d/, _ig_plan_scratch/, _retest_1d/, _viper_compare/, triplePointShockInteration/.
- No commits, pushes, PRs, history changes or physical calibration.
- Independent atmospheric inputs per dimension; common rules only.
- Installed BlastFoam source HEAD: 4e6ee07a0c1fc4629ee7206804f4f1fe802ec64c; OpenFOAM9 on Ubuntu-20.04. Executable found; smoke not yet performed.

## Evidence and change record policy

For each batch record issue IDs, exact changed files, behavior and numerical implications, baseline and new tests, exact commands, outcome and limitations. Keep actual logs. Record solver evidence separately from mocks and dictionary assertions. No resolved claim while integration or acceptance remains pending.

## Dependency order

0 baseline and guardrails -> 1 shared material/source/atmosphere/field/mesh contracts -> 2 lifecycle -> 3 remap integrity -> 4 mesh transparency -> 5 import/STL -> 6 outputs/viewer -> 7 incremental architecture/legacy -> 8 runtime/environment/performance/CI.

Measure Phase D dr discrepancies and performance before numerical or performance edits. Establish failing regression first for confirmed P0s. Central fixes may resolve overlapping IDs; only mark implemented after caller integration and acceptance.

## Eight subjects

1. State/lifecycle: phase 2.
2. Physics/materials/atmosphere: phase 1.
3. Mesh/initialization: shared plan phase 1, effective-value transparency phase 4.
4. Remap: phase 3, shared-core migration phase 7.
5. Import/geometry: phase 5.
6. Outputs/fields/viewers: registry phase 1, integration phase 6.
7. Architecture/duplication: phase 7 after correctness tests.
8. Performance/runtime: phase 8; baseline runtime detection begins in phase 0.

## Findings

### R-013 — phase 2

Historical finding: R-013 / R-078 — שינוי קלט לאחר Initialize/Open עלול להשאיר תיק ישן שניתן להרצה

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: main_new.py; state_machine_2d.py; execution_plan.py; tab_3d_general.py

Root cause: ב־3D, ובחלק ממסלולי ה־2D, ניתן לשנות בממשק נתונים שמשפיעים על הקבצים שנוצרו, בעוד המערכת עדיין רואה את התיק כמאותחל. כתוצאה מכך הממשק עלול להציג ערכים חדשים בעוד BlastFoam מריץ קבצים שנוצרו מהערכים הישנים.

Target / implementation: Case session stores initialized input fingerprint and explicit edit impact; all Run entry points require valid session; cores invalidate decomposition. Explicit runtime patches update the fingerprint only after verified writes.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Initialize/edit/Run in each dimension, camera exemption, cores 4->8, loaded cases and output edits.

### R-078 — phase 2

Historical finding: R-013 / R-078 — שינוי קלט לאחר Initialize/Open עלול להשאיר תיק ישן שניתן להרצה

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: main_new.py; state_machine_2d.py; execution_plan.py; tab_3d_general.py

Root cause: ב־3D, ובחלק ממסלולי ה־2D, ניתן לשנות בממשק נתונים שמשפיעים על הקבצים שנוצרו, בעוד המערכת עדיין רואה את התיק כמאותחל. כתוצאה מכך הממשק עלול להציג ערכים חדשים בעוד BlastFoam מריץ קבצים שנוצרו מהערכים הישנים.

Target / implementation: Case session stores initialized input fingerprint and explicit edit impact; all Run entry points require valid session; cores invalidate decomposition. Explicit runtime patches update the fingerprint only after verified writes.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Initialize/edit/Run in each dimension, camera exemption, cores 4->8, loaded cases and output edits.

### R-043 — phase 2

Historical finding: R-043 — עצירה ידנית אינה מנוהלת כיום כ־Pause/Resume אמיתי בכל הממדים

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: main_new.py:run_1d_process; solver_runner.py; execution_plan.py

Root cause: בייחוד ב־1D, Run חדש יכול ליצור תיק חדש במקום להמשיך את התיק שנעצר, והעצירה אינה מבטיחה שנכתב restart תקין.

Target / implementation: Owned Interrupt requests stopAt writeNow, verifies restart fields, persists interruption; Resume uses same directory and execution plan.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Tiny real solver Run/Interrupt/Run; missing checkpoint rejection; stale resume rejection.

### R-099 — phase 2

Historical finding: R-099 — שינוי מספר הליבות לאחר Initialize עלול לא להתאים ל־`decomposeParDict`

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: main_new.py; state_machine_2d.py; execution_plan.py; tab_3d_general.py

Root cause: מספר הליבות בזמן Run יכול להיות שונה מזה שלפיו נוצר `decomposeParDict`.

Target / implementation: Case session stores initialized input fingerprint and explicit edit impact; all Run entry points require valid session; cores invalidate decomposition. Explicit runtime patches update the fingerprint only after verified writes.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Initialize/edit/Run in each dimension, camera exemption, cores 4->8, loaded cases and output edits.

### R-017 — phase 2

Historical finding: R-017 / R-077 — שינוי פלטים, גששים, חתכים ומכשולים אינו מסווג לפי ההשפעה שלו על התיק

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: main_new.py; state_machine_2d.py; execution_plan.py; tab_3d_general.py

Root cause: חלק מהשינויים הם תצוגה בלבד, חלקם ניתנים לעדכון בטוח בזמן ריצה, וחלקם מחייבים יצירה מחדש של קבצים או Mesh — אך כיום אין סיווג מרכזי.

Target / implementation: Case session stores initialized input fingerprint and explicit edit impact; all Run entry points require valid session; cores invalidate decomposition. Explicit runtime patches update the fingerprint only after verified writes.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Initialize/edit/Run in each dimension, camera exemption, cores 4->8, loaded cases and output edits.

### R-077 — phase 2

Historical finding: R-017 / R-077 — שינוי פלטים, גששים, חתכים ומכשולים אינו מסווג לפי ההשפעה שלו על התיק

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: main_new.py; state_machine_2d.py; execution_plan.py; tab_3d_general.py

Root cause: חלק מהשינויים הם תצוגה בלבד, חלקם ניתנים לעדכון בטוח בזמן ריצה, וחלקם מחייבים יצירה מחדש של קבצים או Mesh — אך כיום אין סיווג מרכזי.

Target / implementation: Case session stores initialized input fingerprint and explicit edit impact; all Run entry points require valid session; cores invalidate decomposition. Explicit runtime patches update the fingerprint only after verified writes.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Initialize/edit/Run in each dimension, camera exemption, cores 4->8, loaded cases and output edits.

### R-075 — phase 2

Historical finding: R-075 — `deltaT` שנטען מתיק קיים עלול להישאר סמכותי גם לאחר שינוי הרשת

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: tab_3d_general.py; project_io.py; initialization_plan.py

Root cause: לאחר טעינת תיק קיים, `deltaT` יכול להישמר כערך נטען גם אם המשתמש משנה Cell Size או refinement.

Target / implementation: Distinguish explicit user deltaT from derived/loaded deltaT; recompute derived value through resolved mesh after relevant edits.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Load/change mesh/initialize; explicit valid user override round-trip.

### R-079 — phase 1

Historical finding: R-079 — זיהוי חומר מתיק חיצוני יכול להיעשות על סמך צפיפות בלבד

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: case_loader.py:_detect_material; material_catalog.py; tab_1d.py; generator_1d.py

Root cause: חומר חיצוני בעל צפיפות קרובה ל־TNT עלול להיות מזוהה כ־TNT, ולאחר מכן לקבל אנרגיה/פרמטרים מהקטלוג למרות שלא הוכח שזה אותו חומר.

Target / implementation: Migrate duplicate definitions to catalog; identify imports only by complete consistent physical signature, preserving Custom and missing energy without fabrication.

Dependencies: Phase 0 regression baseline; existing frozen IG/JWL contracts

Regression / acceptance: Same named material across dimensions; TNT density with different JWL remains Custom; unknown energy stays missing.

### R-081 — phase 1

Historical finding: R-081 — אין חוזה מרכזי אחד שמגדיר מהו מודל המקור ומהם הפרמטרים המחייבים שלו

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: models.py; material_validation.py; bf_option_discovery.py; generator_3d.py

Root cause: ב־1D קיימת בחירה מפורשת בין JWL לבין Ideal-Gas, בעוד 2D/3D עדיין מאפשרים בחירות נמוכות יותר של EOS, activation ו־thermo. כך ניתן ליצור שילובים שאינם מייצגים מודל מקור נתמך ואחיד.

Target / implementation: Source contract specifies dimension support, EOS/thermo/activation and required material fields; unsupported discoveries disabled and generator guarded.

Dependencies: Phase 0 regression baseline; existing frozen IG/JWL contracts

Regression / acceptance: IG validates without JWL; incompatible combinations rejected; imported unsupported tokens preserved.

### R-091 — phase 1

Historical finding: R-091 — צפיפות האוויר נכתבת בחלק מהמסלולים כ־`1.225` קבוע

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: generator_1d.py:308; generator_2d.py:248; generator_3d.py:1988; ig_source_state.py:ambient_state

Root cause: המשתמש יכול להגדיר לחץ וטמפרטורה אטמוספריים שונים, אך `rho_air` עלול להישאר קבוע ולכן המצב התרמודינמי אינו עקבי.

Target / implementation: Extract common EOS-consistent atmosphere calculation; preserve independent dimension inputs and frozen IG definition. Use gamma/Cv actually written to solver, never generic gas constant.

Dependencies: Phase 0 regression baseline; existing frozen IG/JWL contracts

Regression / acceptance: Generated rho matches p/((gamma-1)*Cv*T) in 1D/2D/3D; nonstandard atmosphere; invalid state blocked; tiny solver smoke.

### R-018 — phase 1

Historical finding: R-018 — מנגנון אימות החומרים עדיין בנוי בעיקר סביב JWL

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: models.py; material_validation.py; bf_option_discovery.py; generator_3d.py

Root cause: אימות חומר דורש פרמטרים כמו `A/B/R1/R2/omega` גם כאשר מודל המקור אינו JWL.

Target / implementation: Source contract specifies dimension support, EOS/thermo/activation and required material fields; unsupported discoveries disabled and generator guarded.

Dependencies: Phase 0 regression baseline; existing frozen IG/JWL contracts

Regression / acceptance: IG validates without JWL; incompatible combinations rejected; imported unsupported tokens preserved.

### R-092 — phase 1

Historical finding: R-092 — אפשרויות ש־BlastFoam יודע עליהן אינן בהכרח אפשרויות ש־GGUI תומך בהן

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: models.py; material_validation.py; bf_option_discovery.py; generator_3d.py

Root cause: Discovery יכול למצוא EOS/activation/thermo נוספים, אך GGUI לא בהכרח יודע לכתוב עבורם dictionary מלא ונכון.

Target / implementation: Source contract specifies dimension support, EOS/thermo/activation and required material fields; unsupported discoveries disabled and generator guarded.

Dependencies: Phase 0 regression baseline; existing frozen IG/JWL contracts

Regression / acceptance: IG validates without JWL; incompatible combinations rejected; imported unsupported tokens preserved.

### R-014 — phase 4

Historical finding: R-014 — נקודת הצתה מחוץ לתחום יכולה להיות מוזזת אוטומטית לתוך התחום

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: generator_3d.py:2135; tab_3d_general.py

Root cause: שינוי שקט של נקודת ההצתה משנה את הפיזיקה שהמשתמש ביקש.

Target / implementation: Reject invalid initiation instead of clamping; distinguish mesh locationInMesh adjustment from physical initiation.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Outside and nonfinite initiation rejected; valid boundary policy verified against solver.

### R-090 — phase 1

Historical finding: R-090 — חישוב `deltaT` וה־Mesh Plan אינם תמיד משתמשים באותה רשת אפקטיבית שה־generator בונה

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: initialization_plan.py; charge_seed_plan.py; mesh_domain.py; generator_3d.py; tab_3d_general.py

Root cause: הממשק יכול לחשב `deltaT` לפי refinement משוער, בעוד generator משתמש ב־Charge Seed Plan אחר ולכן התא הקטן בפועל שונה.

Target / implementation: Resolved mesh/init plan owns effective mesh mode, extent, cells, capture and ignition radii plus reasons; consume in generator and GUI and dt calculation. Preserve proven mesh safeguards.

Dependencies: Phase 0 regression baseline; existing frozen IG/JWL contracts

Regression / acceptance: Plan/dictionary/GUI equality; fixed/dynamic legacy migration; requested/effective round-trip; generated numerical baseline diffs reviewed.

### R-015 — phase 1

Historical finding: R-015 — רדיוס ההצתה המבוקש והאפקטיבי אינם מנוהלים במקום אחד

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: initialization_plan.py; charge_seed_plan.py; mesh_domain.py; generator_3d.py; tab_3d_general.py

Root cause: במצב Auto, רדיוס ההצתה יכול לגדול כדי להכיל מספר מינימלי של תאים; ההתאמה כנראה מוצדקת נומרית אך אינה מוצגת באופן מלא.

Target / implementation: Resolved mesh/init plan owns effective mesh mode, extent, cells, capture and ignition radii plus reasons; consume in generator and GUI and dt calculation. Preserve proven mesh safeguards.

Dependencies: Phase 0 regression baseline; existing frozen IG/JWL contracts

Regression / acceptance: Plan/dictionary/GUI equality; fixed/dynamic legacy migration; requested/effective round-trip; generated numerical baseline diffs reviewed.

### R-049 — phase 1

Historical finding: R-049 — גבולות תחום 3D בפועל יכולים להיות שונים מהגבולות שהמשתמש הזין

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: initialization_plan.py; charge_seed_plan.py; mesh_domain.py; generator_3d.py; tab_3d_general.py

Root cause: התאמת אורך התחום למספר שלם של תאים יכולה להגדיל או להקטין את התחום, והממשק וה־generator אף משתמשים בנוסחאות שונות לחישוב מספר תאים.

Target / implementation: Resolved mesh/init plan owns effective mesh mode, extent, cells, capture and ignition radii plus reasons; consume in generator and GUI and dt calculation. Preserve proven mesh safeguards.

Dependencies: Phase 0 regression baseline; existing frozen IG/JWL contracts

Regression / acceptance: Plan/dictionary/GUI equality; fixed/dynamic legacy migration; requested/effective round-trip; generated numerical baseline diffs reviewed.

### R-050 — phase 1

Historical finding: R-050 — Charge Capture כולל minimum אוטומטי שאינו שקוף למשתמש

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: initialization_plan.py; charge_seed_plan.py; mesh_domain.py; generator_3d.py; tab_3d_general.py

Root cause: factor שהמשתמש מזין יכול לקבל בפועל minimum גבוה יותר מסיבה נומרית, אך הפקד אינו מסביר זאת.

Target / implementation: Resolved mesh/init plan owns effective mesh mode, extent, cells, capture and ignition radii plus reasons; consume in generator and GUI and dt calculation. Preserve proven mesh safeguards.

Dependencies: Phase 0 regression baseline; existing frozen IG/JWL contracts

Regression / acceptance: Plan/dictionary/GUI equality; fixed/dynamic legacy migration; requested/effective round-trip; generated numerical baseline diffs reviewed.

### R-054 — phase 1

Historical finding: R-054 — יש יותר ממקור אחד לקביעה האם Dynamic Mesh פעיל

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: initialization_plan.py; charge_seed_plan.py; mesh_domain.py; generator_3d.py; tab_3d_general.py

Root cause: `InitializationPlan` ו־`Generator3D` יכולים להסיק מצב Dynamic Mesh לפי תנאים שונים, במיוחד ב־legacy/imported state.

Target / implementation: Resolved mesh/init plan owns effective mesh mode, extent, cells, capture and ignition radii plus reasons; consume in generator and GUI and dt calculation. Preserve proven mesh safeguards.

Dependencies: Phase 0 regression baseline; existing frozen IG/JWL contracts

Regression / acceptance: Plan/dictionary/GUI equality; fixed/dynamic legacy migration; requested/effective round-trip; generated numerical baseline diffs reviewed.

### R-062 — phase 4

Historical finding: R-062 — `Cell Size` ב־1D אינו בהכרח `dr` האמיתי של הרשת

Status: NEEDS_ENGINEERING_DECISION; delivery: PENDING.

Evidence: Static candidate confirmed; measurement or physical policy verification required before alteration.

Files: generator_1d.py; ig_source_state.py; remap_handoff_1d.py; tab_1d.py

Root cause: המשתמש מזין `dx`, אבל מספר התאים מחושב כמספר שלם ולכן `dr_actual` יכול להיות שונה. מנגנונים כמו Remap buffer ו־IG source משתמשים כיום ב־`dx` כאילו הוא `dr_actual`.

Target / implementation: Resolved1DMesh records actual dr, physical domain versus padding, min cells and wedge constants; quantify Phase D differences before changing consumers; expose effective discrete IG state.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Frozen IG source-energy regression; Phase D requested/actual dr audit; buffer inside physical radius; truthful cell labels.

### R-063 — phase 4

Historical finding: R-063 — קיימת דרישה נסתרת למינימום 20 תאים ב־1D

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: generator_1d.py; ig_source_state.py; remap_handoff_1d.py; tab_1d.py

Root cause: ייתכן שמדובר בהגנה נומרית מוצדקת, אך המשתמש יכול לבקש רשת גסה יותר ובפועל לקבל 20 תאים ללא הצגה ברורה.

Target / implementation: Resolved1DMesh records actual dr, physical domain versus padding, min cells and wedge constants; quantify Phase D differences before changing consumers; expose effective discrete IG state.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Frozen IG source-energy regression; Phase D requested/actual dr audit; buffer inside physical radius; truthful cell labels.

### R-074 — phase 4

Historical finding: R-074 — ערך refinement של אפס עלול להתפרש כ־"השתמש בברירת מחדל"

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: tab_3d_general.py; charge_seed_plan.py; project_io.py

Root cause: שימוש ב־`value or default` גורם לכך ש־0 חוקי אינו נשמר כערך מפורש.

Target / implementation: Use None for absence at active value boundaries; preserve explicit zero refinement during loading and generation.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Zero obstacle refinement round-trip and generated level zero.

### R-098 — phase 4

Historical finding: R-098 — כשל בחישוב Charge Capture יכול להיות מוצג כ־Safe

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: tab_3d_general.py:1223; startup_capture_guard.py

Root cause: מסלול שגיאה יכול להפוך חוסר יכולת לחשב למצב חיובי.

Target / implementation: Planner failure produces unavailable with error provenance and blocks dependent Initialize.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Injected capture exception never displays Safe; initialization cannot proceed without required plan.

### R-026 — phase 4

Historical finding: R-026 — תחום 1D standalone כולל padding נומרי שאינו מוצג מספיק

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: generator_1d.py; ig_source_state.py; remap_handoff_1d.py; tab_1d.py

Root cause: המשתמש מגדיר רדיוס פיזיקלי, אך הרשת יכולה להימשך מעבר לו לצורכי boundary/probe.

Target / implementation: Resolved1DMesh records actual dr, physical domain versus padding, min cells and wedge constants; quantify Phase D differences before changing consumers; expose effective discrete IG state.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Frozen IG source-energy regression; Phase D requested/actual dr audit; buffer inside physical radius; truthful cell labels.

### R-027 — phase 4

Historical finding: R-027 — קיימים פרמטרים נומריים קשיחים של גיאומטריית ה־1D wedge

Status: NEEDS_ENGINEERING_DECISION; delivery: PENDING.

Evidence: Static candidate confirmed; measurement or physical policy verification required before alteration.

Files: generator_1d.py; ig_source_state.py; remap_handoff_1d.py; tab_1d.py

Root cause: פרמטרים כמו epsilon/זווית/גיאומטריית wedge אינם מוצגים ואולי הם פרטי מימוש נדרשים.

Target / implementation: Resolved1DMesh records actual dr, physical domain versus padding, min cells and wedge constants; quantify Phase D differences before changing consumers; expose effective discrete IG state.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Frozen IG source-energy regression; Phase D requested/actual dr audit; buffer inside physical radius; truthful cell labels.

### R-028 — phase 4

Historical finding: R-028 — `Charge Cells` ב־1D אינו תמיד מספר תאי המקור בפועל

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: generator_1d.py; ig_source_state.py; remap_handoff_1d.py; tab_1d.py

Root cause: הכיתוב יכול להתפרש כמספר תאי מטען בפועל למרות שהוא לעיתים מדד של תאים לרוחב המטען.

Target / implementation: Resolved1DMesh records actual dr, physical domain versus padding, min cells and wedge constants; quantify Phase D differences before changing consumers; expose effective discrete IG state.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Frozen IG source-energy regression; Phase D requested/actual dr audit; buffer inside physical radius; truthful cell labels.

### R-029 — phase 4

Historical finding: R-029 — ב־IG ה־preview מציג ערכים פיזיקליים לפני discretization ולא תמיד את מצב המקור האפקטיבי

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: generator_1d.py; ig_source_state.py; remap_handoff_1d.py; tab_1d.py

Root cause: צפיפות/לחץ המקור בפועל נגזרים מנפח תאי המקור שנבחרו, ולכן יכולים להיות שונים מעט מהערכים המוצגים לפני Initialize.

Target / implementation: Resolved1DMesh records actual dr, physical domain versus padding, min cells and wedge constants; quantify Phase D differences before changing consumers; expose effective discrete IG state.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Frozen IG source-energy regression; Phase D requested/actual dr audit; buffer inside physical radius; truthful cell labels.

### R-031 — phase 3

Historical finding: R-031 — Snapshot יכול להמציא שדות פיזיקליים חסרים

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: remap_snapshot_1d.py:capture_arrays_from_time_dir; remap_fields_2d.py

Root cause: אם `p`, ‏`T`, ‏`U` או density חסרים, מסלול snapshot יכול למלא ערכי סביבה/אפסים ולייצר snapshot שנראה תקין מבנית.

Target / implementation: Strict model-aware capture: required fields, finite consistent lengths, actual coordinates; uniform existing fields may expand, missing fields may not; no fabricated phase arrays.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Delete each field/coordinates; malformed/nonfinite/length mismatch; valid uniform vector; standalone copied module tests.

### R-032 — phase 3

Historical finding: R-032 — אם קריאת קואורדינטות הרשת נכשלת, ניתן להמציא רדיוסים

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: remap_snapshot_1d.py:capture_arrays_from_time_dir; remap_fields_2d.py

Root cause: fallback מסוג אינדקס תאים/מרחק מדומה יכול ליצור remap במיקום פיזיקלי שגוי.

Target / implementation: Strict model-aware capture: required fields, finite consistent lengths, actual coordinates; uniform existing fields may expand, missing fields may not; no fabricated phase arrays.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Delete each field/coordinates; malformed/nonfinite/length mismatch; valid uniform vector; standalone copied module tests.

### R-042 — phase 3

Historical finding: R-042 — ריצת 1D יכולה להסתיים ב־End Time ולהיות מסווגת בדיעבד כ־handoff מוצלח

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: completion_1d.py; solver_runner.py; remap_snapshot_1d.py

Root cause: סריקה בדיעבד של probe history יכולה למצוא שהגל עבר את נקודת ה־handoff בעבר ולסמן הצלחה, גם אם watchdog לא עצר בזמן וה־snapshot נלקח מאוחר מדי.

Target / implementation: Explicit live handoff stop provenance and front audit required; manual checkpoint and solver result separate from snapshot result.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: EndTime with earlier crossing is not handoff; manual stop is resumable only; postprocess failure keeps solver success separately.

### R-037 — phase 3

Historical finding: R-037 — ב־3D מוצגת אפשרות Remap מ־2D שאינה ממומשת באמת

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: dialogs.py; models.py:remap_source_type; generator_3d.py

Root cause: הבחירה `Cylindrical 2D` קיימת ב־GUI אך generator עדיין מפעיל mapping רדיאלי של 1D.

Target / implementation: Central source dimension/model gates used by dialog and generator before files are written; keep 2D->3D and IG downstream disabled.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Programmatic and GUI attempts rejected; valid JWL 1D downstream remains supported.

### R-040 — phase 3

Historical finding: R-040 — 3D Remap יכול לקבל IG למרות ש־IG Remap עדיין לא אושר

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: dialogs.py; models.py:remap_source_type; generator_3d.py

Root cause: feature gate של 2D קיים, אך 3D אינו חוסם באותה קשיחות מקור IG.

Target / implementation: Central source dimension/model gates used by dialog and generator before files are written; keep 2D->3D and IG downstream disabled.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Programmatic and GUI attempts rejected; valid JWL 1D downstream remains supported.

### R-041 — phase 3

Historical finding: R-041 — עצירה ידנית אינה הוכחת Remap handoff

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: completion_1d.py; solver_runner.py; remap_snapshot_1d.py

Root cause: checkpoint של Interrupt עלול להיראות structurally valid ולהתקבל כמקור remap למרות שלא נעצר בנקודת handoff.

Target / implementation: Explicit live handoff stop provenance and front audit required; manual checkpoint and solver result separate from snapshot result.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: EndTime with earlier crossing is not handoff; manual stop is resumable only; postprocess failure keeps solver success separately.

### R-033 — phase 3

Historical finding: R-033 — כשל בטעינת snapshot קיים יכול ליפול בשקט למסלול fallback אחר

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: remap_snapshot_1d.py:resolve_remap_source; generator_3d.py; remap_fields_2d.py

Root cause: "snapshot לא קיים" ו־"snapshot קיים אך פגום" מטופלים לעיתים באופן דומה.

Target / implementation: Distinguish absent/valid/corrupt snapshot; corrupt blocks fallback; specific time exact within documented representation tolerance.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Corrupt NPZ/JSON or only one file blocks; absent fallback explicit; missing specific time rejects.

### R-034 — phase 3

Historical finding: R-034 — בחירת זמן Specific יכולה לבחור זמן קרוב במקום הזמן שביקש המשתמש

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: remap_snapshot_1d.py:resolve_remap_source; generator_3d.py; remap_fields_2d.py

Root cause: המשתמש מבקש זמן מסוים, אך המערכת יכולה לבחור directory קרוב.

Target / implementation: Distinguish absent/valid/corrupt snapshot; corrupt blocks fallback; specific time exact within documented representation tolerance.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Corrupt NPZ/JSON or only one file blocks; absent fallback explicit; missing specific time rejects.

### R-039 — phase 3

Historical finding: R-039 — רדיוס ה־Remap האפקטיבי ב־3D אינו מוצג מספיק

Status: NEEDS_ENGINEERING_DECISION; delivery: PENDING.

Evidence: Static candidate confirmed; measurement or physical policy verification required before alteration.

Files: case_loader.py; generator_3d.py; remap_snapshot_1d.py

Root cause: כאשר אין metadata מפורש, המיפוי יכול להשתמש ב־profile max ואף לכלול padding נומרי.

Target / implementation: Resolve remap by explicit provenance; expose physical radius versus padded field extent and source/target/time; missing physical radius needs explicit decision instead of silent redefinition.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: activation none alone remains unknown; radius/provenance persisted; no padding copied beyond declared radius.

### R-100 — phase 3

Historical finding: R-100 — `activationModel none` אינו הוכחה מספקת לכך שהתיק הוא Remap

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: case_loader.py; generator_3d.py; remap_snapshot_1d.py

Root cause: הגדרה נמוכה של solver משמשת לזיהוי workflow גבוה.

Target / implementation: Resolve remap by explicit provenance; expose physical radius versus padded field extent and source/target/time; missing physical radius needs explicit decision instead of silent redefinition.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: activation none alone remains unknown; radius/provenance persisted; no padding copied beyond declared radius.

### R-019 — phase 3

Historical finding: R-019 — Snapshot schema עדיין מסוגל לייצג שדות phase כאפס גם כאשר הם אינם קיימים במודל

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: remap_snapshot_1d.py:capture_arrays_from_time_dir; remap_fields_2d.py

Root cause: "השדה אינו קיים" אינו שווה ל־"השדה קיים וערכו אפס".

Target / implementation: Strict model-aware capture: required fields, finite consistent lengths, actual coordinates; uniform existing fields may expand, missing fields may not; no fabricated phase arrays.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Delete each field/coordinates; malformed/nonfinite/length mismatch; valid uniform vector; standalone copied module tests.

### R-020 — phase 3

Historical finding: R-020 — כשל post-run בכתיבת snapshot יכול להיראות ככשל solver

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: completion_1d.py; solver_runner.py; remap_snapshot_1d.py

Root cause: solver יכול להסתיים בהצלחה ואז snapshot/remap post-processing ייכשל ויטשטש את מצב הריצה.

Target / implementation: Explicit live handoff stop provenance and front audit required; manual checkpoint and solver result separate from snapshot result.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: EndTime with earlier crossing is not handoff; manual stop is resumable only; postprocess failure keeps solver success separately.

### R-030 — phase 3

Historical finding: R-030 — watchdog בודק בעיקר את השורה האחרונה של probe chunk

Status: NEEDS_ENGINEERING_DECISION; delivery: PENDING.

Evidence: Static candidate confirmed; measurement or physical policy verification required before alteration.

Files: solver_runner.py:_poll_wave_radius_stop; completion_1d.py

Root cause: תיאורטית crossing קצר עלול להתגלות באיחור.

Target / implementation: Measure chunk crossing loss; if confirmed process every complete new sample in order and preserve partial trailing lines.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Synthetic multi-sample crossing plus tiny runtime watchdog trace.

### R-088 — phase 5

Historical finding: R-088 — ייבוא 3D חיצוני אינו בהכרח ניתן להמרה מלאה למודל GGUI

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: case_loader.py; main_new.py; external_case_workflow_2d.py; project_io.py

Root cause: רשת מרובת blocks, grading, patches או dictionaries שאינם נתמכים יכולים להצטמצם למודל GGUI פשוט יותר.

Target / implementation: Shared import capability/provenance categorizes editable/preserved/resume-only; regeneration rejects unsupported geometry/dictionaries/physics without modifying source.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Multiblock/grading/custom patches unsupported; original source hashes unchanged; saved capability round-trip.

### R-059 — phase 5

Historical finding: R-059 — כשל בהמרת STL עלול לגרום ל־solver לקבל גיאומטריה שונה מה־preview

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: generator_3d.py:_setup_obstacles; tab_3d_general.py:3314; models.py:ObstacleData

Root cause: אם טרנספורמציית STL נכשלת, קיים fallback שעלול להעתיק את הקובץ המקורי בעוד ה־viewer מציג scale/offset.

Target / implementation: Explicit units/scale provenance; verified transformed artifact shared by preview and solver; requested transformation failure blocks without raw-copy fallback.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: m/cm/mm/custom round-trip; transform read/save failure; transformed coordinates match solver artifact; identity-copy behavior.

### R-093 — phase 5

Historical finding: R-093 — יחידות STL אינן נבחרות במפורש

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: generator_3d.py:_setup_obstacles; tab_3d_general.py:3314; models.py:ObstacleData

Root cause: STL אינו כולל יחידות, והנחת `0.001` אוטומטית עלולה להקטין קובץ שכבר במטרים פי 1000.

Target / implementation: Explicit units/scale provenance; verified transformed artifact shared by preview and solver; requested transformation failure blocks without raw-copy fallback.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: m/cm/mm/custom round-trip; transform read/save failure; transformed coordinates match solver artifact; identity-copy behavior.

### R-089 — phase 1

Historical finding: R-089 — שדות שהצפיין מציע אינם תמיד תואמים למודל המקור או לשדות שקיימים בתיק

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: physical_fields.py; output_options.py; dialogs.py; viewer_widget.py

Root cause: לדוגמה `alpha.c4` רלוונטי ל־JWL דו־פאזי אך לא ל־IG חד־פאזי.

Target / implementation: Authoritative capability registry drives probe/output/viewer availability, intersecting actual case fields; disable unsupported choices before generation.

Dependencies: Phase 0 regression baseline; existing frozen IG/JWL contracts

Regression / acceptance: IG excludes phase fields in UI and files; JWL fields retained; unavailable output cannot silently disappear.

### R-055 — phase 6

Historical finding: R-055 — גרף 1D חי יכול להציג לחץ נכון במיקום רדיאלי שגוי

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: tab_1d.py; solver_runner.py; probe_sampling.py

Root cause: generator יכול להוסיף נקודות Validation לא אחידות, בעוד הגרף משחזר ציר רדיוס אחיד לפי מספר הדגימות.

Target / implementation: Read true probe coordinates; JWL preview describes geometry/activation without ideal-gas pressure; IG preview retains its own physical definition.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Nonuniform validation probes plot at actual radii; JWL has no fabricated initial pressure plot; IG unchanged.

### R-056 — phase 6

Historical finding: R-056 — JWL pre-run pressure preview משתמש בתצוגה שאינה מייצגת את מצב JWL בפועל

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: tab_1d.py; solver_runner.py; probe_sampling.py

Root cause: preview משתמש בקשר ideal-gas גם במצב JWL ועלול ליצור רושם שזה הלחץ ההתחלתי של JWL.

Target / implementation: Read true probe coordinates; JWL preview describes geometry/activation without ideal-gas pressure; IG preview retains its own physical definition.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Nonuniform validation probes plot at actual radii; JWL has no fabricated initial pressure plot; IG unchanged.

### R-082 — phase 6

Historical finding: R-082 — אפשרויות "Peak" אינן מייצגות כיום בהכרח שיא בזמן

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: output_options.py; dialogs.py; generator_3d.py

Root cause: `overpressure` הוא שדה רגעי ו־`impulse` הוא אינטגרל מצטבר; הכיתובים "Peak overpressure" ו־"Peak impulse" עלולים להבטיח יותר ממה שנכתב.

Target / implementation: Use actual signed impulse semantics; disable unimplemented temporal peak and duplicate arrival quantity; verify solver function-object source before labels.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: All Peak choices have real temporal max or disabled; signed and positive-phase impulse distinct; arrival labels match actual algorithm.

### R-025 — phase 6

Historical finding: R-025 — "Impulse" אינו בהכרח האימפולס החיובי ההנדסי `I+`

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: output_options.py; dialogs.py; generator_3d.py

Root cause: שדה `impulse` של BlastFoam הוא cumulative signed impulse, ולא בהכרח positive-phase impulse לפי UFC.

Target / implementation: Use actual signed impulse semantics; disable unimplemented temporal peak and duplicate arrival quantity; verify solver function-object source before labels.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: All Peak choices have real temporal max or disabled; signed and positive-phase impulse distinct; arrival labels match actual algorithm.

### R-101 — phase 6

Historical finding: R-101 — שתי אפשרויות Arrival שונות ב־UI מתנקזות למסלול output יחיד

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: output_options.py; dialogs.py; generator_3d.py

Root cause: `Arrival time (initial)` ו־`Arrival time (peak)` מוצגות כשתי כמויות אך generator משתמש ב־`write_arrival` אחד.

Target / implementation: Use actual signed impulse semantics; disable unimplemented temporal peak and duplicate arrival quantity; verify solver function-object source before labels.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: All Peak choices have real temporal max or disabled; signed and positive-phase impulse distinct; arrival labels match actual algorithm.

### R-076 — phase 1

Historical finding: R-076 — ניתן לבחור output שאינו קיים במודל ואז הוא מוסר מאוחר יותר

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: physical_fields.py; output_options.py; dialogs.py; viewer_widget.py

Root cause: לדוגמה Mass Fractions ניתן לסימון ב־IG אף שאין `alpha.c4`.

Target / implementation: Authoritative capability registry drives probe/output/viewer availability, intersecting actual case fields; disable unsupported choices before generation.

Dependencies: Phase 0 regression baseline; existing frozen IG/JWL contracts

Regression / acceptance: IG excludes phase fields in UI and files; JWL fields retained; unavailable output cannot silently disappear.

### R-069 — phase 6

Historical finding: R-069 — כאשר Surfaces מופעל אך אין Sections, נוצר Section אוטומטי נסתר

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: output_options.py; generator_3d.py:3741; main_new.py

Root cause: המשתמש לא הגדיר חתך אך הקוד יכול ליצור `midXY` ולייצר I/O.

Target / implementation: ResolvedOutputPlan derives function objects from visible requested outputs and sections; no hidden midXY; retain independent gauge cadence.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Empty sections writes none; all postprocess entry points yield same plan; gauge cadence unaffected by spatial writes.

### R-071 — phase 6

Historical finding: R-071 — יש יותר ממקור אחד שמפעיל post-processing

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: output_options.py; generator_3d.py:3741; main_new.py

Root cause: Output Options ו־Execution Advanced יכולים להשפיע על אותו `enable_post_processing`, ולכן בחירה במקום אחד משנה משמעות של מקום אחר.

Target / implementation: ResolvedOutputPlan derives function objects from visible requested outputs and sections; no hidden midXY; retain independent gauge cadence.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Empty sections writes none; all postprocess entry points yield same plan; gauge cadence unaffected by spatial writes.

### R-060 — phase 6

Historical finding: R-060 — תצוגת Cylinder ב־3D אינה משתמשת תמיד באותה גיאומטריה פיזיקלית כמו generator

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: physical_charge_geometry.py; tab_3d_general.py; viewer_widget.py

Root cause: preview יכול להשתמש בגיאומטריית cylinder מקורבת בעוד generator משתמש במסה/צפיפות/`L/D`.

Target / implementation: Preview consumes canonical physical charge geometry including mass/density/L:D.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Cylinder axes and dimensions match generated geometry for multiple masses/densities.

### R-080 — phase 1

Historical finding: R-080 — קיימים כמה מקורות לנתוני חומר ו־JWL

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: case_loader.py:_detect_material; material_catalog.py; tab_1d.py; generator_1d.py

Root cause: אותו חומר יכול לקבל פרמטרים שונים לפי הממד או מסלול הקוד.

Target / implementation: Migrate duplicate definitions to catalog; identify imports only by complete consistent physical signature, preserving Custom and missing energy without fabrication.

Dependencies: Phase 0 regression baseline; existing frozen IG/JWL contracts

Regression / acceptance: Same named material across dimensions; TNT density with different JWL remains Custom; unknown energy stays missing.

### R-083 — phase 1

Historical finding: R-083 — הגדרת השדות הפיזיקליים מפוזרת בכמה מקומות

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: physical_fields.py; output_options.py; dialogs.py; viewer_widget.py

Root cause: הידע על pressure/density/temperature/phase fields מופיע ב־`physical_fields.py` ובמקביל ב־output, probes, viewer, remap ועוד.

Target / implementation: Authoritative capability registry drives probe/output/viewer availability, intersecting actual case fields; disable unsupported choices before generation.

Dependencies: Phase 0 regression baseline; existing frozen IG/JWL contracts

Regression / acceptance: IG excludes phase fields in UI and files; JWL fields retained; unavailable output cannot silently disappear.

### R-096 — phase 7

Historical finding: R-096 — `main_new.py` אחראי על יותר מדי תחומים

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: main_new.py; models.py:CaseInputs3D; project_io.py

Root cause: אותו אובייקט מנהל UI, פרויקטים, Initialize, Run, Import, WSL, תוצאות ו־validation. שינוי במקום אחד עלול לפגוע במסלול אחר.

Target / implementation: Incremental session/run/import/environment responsibility extraction and nested 3D configuration with legacy-load adapters.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Session integration and project round-trip/migration; no physics or UI layout changes.

### R-097 — phase 7

Historical finding: R-097 — `CaseInputs3D` גדול מדי ומכיל תחומי אחריות רבים

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: main_new.py; models.py:CaseInputs3D; project_io.py

Root cause: מטען, אטמוספרה, רשת, AMR, Remap, output, decomposition, mesh quality ועוד נמצאים באותו מבנה.

Target / implementation: Incremental session/run/import/environment responsibility extraction and nested 3D configuration with legacy-load adapters.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Session integration and project round-trip/migration; no physics or UI layout changes.

### R-094 — phase 7

Historical finding: R-094 — נשארו מסלולי refinement/init ישנים לצד המסלול החדש

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: generator_3d.py; charge_seed_plan.py; initialization_plan.py; models.py; project_io.py

Root cause: קוד legacy מתאר ומחשב מדיניות היסטורית במקביל ל־`ChargeSeedPlan/InitializationPlan`.

Target / implementation: Prove legacy reachability, migrate callers then remove redundant planning and runtime cadence state; compatibility at loading boundary.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Caller scan and old-project migration plus generated dictionaries unchanged for equivalent active inputs.

### R-066 — phase 7

Historical finding: R-066 — נשארו שדות cadence ישנים שאינם חלק מה־UI הפעיל

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: generator_3d.py; charge_seed_plan.py; initialization_plan.py; models.py; project_io.py

Root cause: מבני הנתונים עדיין מכילים תדירויות נפרדות ל־Surface/VTK אף שהמדיניות הנוכחית היא cadence משותף.

Target / implementation: Prove legacy reachability, migrate callers then remove redundant planning and runtime cadence state; compatibility at loading boundary.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Caller scan and old-project migration plus generated dictionaries unchanged for equivalent active inputs.

### R-048 — phase 7

Historical finding: R-048 — 3D Remap מיישם מחדש לוגיקת remap שכבר קיימת במסלול 2D

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: generator_3d.py:remap script; remap_fields_2d.py

Root cause: parsing, time resolution, interpolation ו־fallbacks מיושמים שוב בתוך script גדול של 3D.

Target / implementation: Package shared Qt-free parsing/time/interpolation core into generated standalone cases; preserve numerical interpolation.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Execute copied core outside repo; profile golden comparisons; same strict integrity policy in 2D and 3D.

### R-095 — phase 7

Historical finding: R-095 — תוצרי ריצה, scratch ודוחות נמצאים קרוב מדי לעץ המקור

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: .gitignore; .github/workflows; existing scratch directories

Root cause: קיים סיכון ל־commit בטעות, סריקות איטיות ורעש בחיפוש.

Target / implementation: Use external scratch root for new tests, extend ignored artifact patterns and CI guard without removing user artifacts.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: No existing research deleted; tracked artifact check and final status review.

### R-038 — phase 8

Historical finding: R-038 — Initialize של 3D עדיין מבצע פעולות WSL כבדות על Thread של הממשק

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: main_new.py:on_initialize_model_3d; preparation_worker_qt.py; preparation_service_2d.py

Root cause: `blockMesh`, ‏`snappyHexMesh`, ‏`setRefinedFields` ו־remap יכולים להקפיא את הממשק ולאפשר ביטול פחות נקי מהמסלול של 2D.

Target / implementation: Owned async preparation worker using unchanged command order and verified cancellation.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: UI remains responsive; cancel before/during utility; no orphan; tiny 3D prepare.

### R-087 — phase 8

Historical finding: R-087 — CI אינו מריץ smoke אמיתי של BlastFoam/OpenFOAM

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: .github/workflows; wsl_runtime.py; main_new.py

Root cause: `compileall` ו־unit tests אינם מזהים dictionary שגוי, field חסר או כשל שמופיע רק בעת הפעלת solver.

Target / implementation: Central environment configuration/detection; opt-in self-hosted solver smoke with explicit unavailable status and tiny 1D JWL/IG plus 2D/3D cases.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Record executable/source revisions, commands, dictionaries, logs and exit codes; CI does not pass skipped smoke as verified.

### R-086 — phase 8

Historical finding: R-086 — הגדרות סביבת WSL/OpenFOAM מקודדות בחלקן בתוך ה־Main Window

Status: CONFIRMED_CURRENT; delivery: PENDING.

Evidence: Historical review is against exact current HEAD; current paths re-inspected. Runtime/policy validation remains explicit.

Files: .github/workflows; wsl_runtime.py; main_new.py

Root cause: distro, bashrc ו־work root תלויים במחשב הפיתוח.

Target / implementation: Central environment configuration/detection; opt-in self-hosted solver smoke with explicit unavailable status and tiny 1D JWL/IG plus 2D/3D cases.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Record executable/source revisions, commands, dictionaries, logs and exit codes; CI does not pass skipped smoke as verified.

### R-084 — phase 8

Historical finding: R-084 — live reconstruction בריצה מקבילית אינו demand-driven לחלוטין

Status: NEEDS_ENGINEERING_DECISION; delivery: PENDING.

Evidence: Static candidate confirmed; measurement or physical policy verification required before alteration.

Files: solver_runner.py; viewer_widget.py:460; bf_option_discovery.py

Root cause: `reconstructPar -newTimes` יכול לרוץ גם כאשר אין צורך מיידי במסגרת חדשה לצפיין.

Target / implementation: Measure solver-only/viewer/reconstruct/reader/discovery; optimize only demonstrated repeated cost with same sampling fidelity.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Before/after timings and output equality; no optimization claim without benchmark.

### R-085 — phase 8

Historical finding: R-085 — 3D viewer יוצר/טוען OpenFOAM reader מחדש בתדירות גבוהה

Status: NEEDS_ENGINEERING_DECISION; delivery: PENDING.

Evidence: Static candidate confirmed; measurement or physical policy verification required before alteration.

Files: solver_runner.py; viewer_widget.py:460; bf_option_discovery.py

Root cause: refresh יכול להוביל ל־I/O ובניית reader חוזרת.

Target / implementation: Measure solver-only/viewer/reconstruct/reader/discovery; optimize only demonstrated repeated cost with same sampling fidelity.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Before/after timings and output equality; no optimization claim without benchmark.

### R-061 — phase 8

Historical finding: R-061 — Discovery של אפשרויות BlastFoam סורק את אותם roots מספר פעמים

Status: NEEDS_ENGINEERING_DECISION; delivery: PENDING.

Evidence: Static candidate confirmed; measurement or physical policy verification required before alteration.

Files: solver_runner.py; viewer_widget.py:460; bf_option_discovery.py

Root cause: EOS/activation/thermo/decomposition discovery יכול לבצע מספר `os.walk` על אותם עצים בזמן startup.

Target / implementation: Measure solver-only/viewer/reconstruct/reader/discovery; optimize only demonstrated repeated cost with same sampling fidelity.

Dependencies: Phase 0 regression baseline; central contracts from phase 1

Regression / acceptance: Before/after timings and output equality; no optimization claim without benchmark.

## Unnumbered review items

Compatibility aliases/hidden holders: prove active use; migrate load-only compatibility and update obsolete tests before removal. Historical comments/tooltips: update after final behavior settles. Acceptance: caller scan, project migration, GUI checks. Phase 7.

## Initial test evidence

Initial targeted baseline: 140 tests, 7 import errors because bundled Python lacked PyQt5; not a product failure claim. Dependencies installed into task workspace only; full baseline running. No production changes at this point.
