# JWL energy-semantics audit

Status: **report only**. No production JWL change. No Phase D campaign. BF-IG convention frozen.

BF-JWL remains the **CURRENT LEGACY IMPLEMENTATION** until a correction is explicitly approved.

No parameter was fitted to UFC, KB, VIPER, IG, or any waveform.

---

## 1. BF-IG Phase C T/e sanity check — pass

Existing case `_ig_plan_scratch/phase_c_ig/tnt_1kg_ig`. No rerun.

`setFields` writes only `p` and `rho`. `0.setFields/T` stays `uniform 288`. blastFoam reconstructs `e` and `T` from `p=(γ-1)ρe` and `e=Cv T`.

| Quantity | Expected (analytic) | Actual | Rel. error |
|---|---|---|---|
| `e_source` | `Cv*T_atm + E_charge` = **4,496,784 J/kg** | **4,496,778.99 J/kg** from written `p,ρ` | **−1.11e-6** |
| `T_source` | `T_atm + E_charge/Cv` = **6262.930 K** | **6262.923 K** from `e/Cv` | **−1.11e-6** |
| first-step solver `max(T)` | 6262.930 K | **6262.92 K** (log) | **−1.65e-6** |
| `p == (γ-1)ρe` | identity | max rel. error **0** on reconstructed `e` | — |

Source cells share one `e` and one `T`. The accepted IG convention is reconstructed. **No IG defect. Do not change IG.**

---

## 2–6. blastFoam E0 / e0 / lambda / activation

Installed files (not generic JWL lore):

| Role | File |
|---|---|
| Read `E0`/`e0`, store `e0_`, `ESource=ddtLambda*e0` | `src/thermodynamicModels/activationModels/activationModel/activationModel.C` |
| `lambda` field, `lambdaExp`, `cellLambdaPow` | same + `activationModel.H` |
| `pressureBased` (GGUI default) uses base `initESource=0` | `pressureBasedActivation.C` |
| `none` (GGUI remap): `lambda=1`, `initESource=e0*(1-λ)`, `ESource=0` | `noneActivation.C` |
| Init `e` = blended `initializeEnergy` + `initESource` | `detonatingFluidBlastThermo.C::calce` |
| Runtime source | `detonatingFluidBlastThermo.C::ESource` = `(activation.ESource + afterburn.ESource)*ρ` |
| Conserved energy | `compressibleBlastSystem.C` / `twoPhaseCompressibleSystem.C`: `deltaRhoE = div(ρEφ) − ESource`; then `ρE -= Δt·deltaRhoE` so **`ρE += Δt·ESource`** |

### Units of E0

```
e0_ = dict.found("E0")
    ? dimensionedScalar("E0", dimPressure, dict) / dimensionedScalar("rho0", dimDensity, products.EOS.rho0 else reactants.EOS.rho0)
    : dimensionedScalar("e0", dimEnergy/dimMass, dict)
```

**`E0` is Pa = J/m³.** blastFoam workshop comment: `E0 9.0e9; // detonation energy in units of pressure`.

### rho0 in e0 = E0/rho0

Products `equationOfState.rho0` if present, else reactants. GGUI writes the same `rho0 = rho_charge` on both. For TNT that is **1630 kg/m³**.

### Meaning of activation e0

Specific chemical / detonation energy **added** as reaction progress increases. Dimensions **J/kg**.

### Lambda

`lambda` starts at **0** (`READ_IF_PRESENT`, default 0). It is the reacted fraction of the detonating phase, limited to [0, 1]. Blend weight is `x = λ^lambdaExp` (`lambdaExp` default 1).

- `x=0` → reactant thermo (`thermoType1`, BirchMurnaghan3 + eConst)
- `x=1` → product thermo (`thermoType2`, JWL + ePolynomial)

Lambda changes **both** the EOS blend **and** the explicit energy source.

### Activation energy equation

```
activation::ESource  = ddtLambda * e0          [J/kg/s]
ddtLambda            = max(λ − λ_old, 0) / Δt   (positive-only)
thermo::ESource      = (that + afterburn) * ρ  [J/m³/s]
Δ(ρE)               += Δt * thermo::ESource
```

### Integrated add from λ=0 to 1

If λ increases monotonically 0→1 in a cell and mass is not lost:

    Δe_chemical = e0   [J/kg]

No other activation term is added on the `pressureBased` path (`initESource = 0`). Afterburn is a separate unused model (GGUI does not enable Miller/constant afterburn).

`noneActivation` adds leftover `e0*(1-λ)` **at initialization** and then holds `ESource=0`. That is the remap path, not the 1D/2D/3D direct JWL path.

---

## 7–10. Reactant ~5.87 MJ/kg

`initializeEnergy` (`thermoModelI.H`):

1. `Eest = Es(ρ, e, T)`
2. If `|dpde|` is small, **return `Eest` without matching `p`**
3. Else Newton-solve `p(ρ,e)=p_given`

BirchMurnaghan3: `dpde` is `NotImplemented` → 0. So reactant init **does not use the `p` field**.

eConst:

    Es = Cv*(T − Tref) + Esref + EOS::E(ρ)
    GGUI: Cv=1400, Hf=0, Tref default 0, Esref default 0

BirchMurnaghan3::E at `ρ=ρ0`:

    E = [ (9/16) K0 (K0Prime − 6) − pRef ] / ρ0

With GGUI hard-coded `K0=8.04e9`, `K0Prime=7.97`, `pRef=101298`, `ρ0=1630`:

| Piece | Value | What it is |
|---|---|---|
| BM3 cold / reference `E(ρ0)` | **5,465,781 J/kg** | EOS reference offset. Nonzero at `ρ=ρ0` because `K0Prime ≠ 6`. Mechanical cold-curve reference, **not** heat of detonation. |
| `Cv T_atm` | **403,200 J/kg** | Sensible energy of the unreacted solid in the eConst reference |
| **reactant `e_init`** | **5,868,981 J/kg** | Sum. This is the **~5.87 MJ/kg**. |

It is **not** a blast-energy reservoir and **not** `E_charge`. It is the thermodynamic `Es` of the unreacted solid at `(ρ_charge, T_atm)` in the BM3+eConst reference.

BM3 pressure does not depend on `e` (`p = pRef + cold curve`, `dpdT=0`). That 5.87 MJ/kg does **not** set the unreacted pressure.

---

## 9–10. Product JWL energy reference

JWL (`JWLI.H`, `JWL.C`):

    p = ω ρ e − Π(ρ,e)
    Π includes − ω ρ e0_jwl
    EOS::E = (A/R1 exp(−R1 V) + B/R2 exp(−R2 V))/ρ0 − e0_jwl

`e0_jwl` default is **0** (`lookupOrDefault("e0", 0.0)`). GGUI does not write product `e0`. So product EOS reference offset is 0.

ePolynomial: `Es = eCoeffs(T) + EOS::E`. GGUI `CvCoeffs (413.15 2.1538 …)`, `Hf=0`.

This JWL `e0_jwl` is a **different symbol** from activation `e0_`. They live in different classes. Do not add them.

---

## 10 / 23. Are reactant and product energies directly comparable?

**No, not as a single physical budget.**

The conserved field `e` is one number. When λ rises:

1. that same `e` is reinterpreted by JWL `p=ωρe−Π`
2. activation **adds** `e0` into `ρE`

The 5.87 MJ/kg stays in `e` and is then seen by JWL. That is an **EOS-reference mismatch**, not chemical energy sitting in the charge.

Therefore:

- Do **not** write “total energy = 5.87 + 4.29 MJ/kg” as a physical identity.
- Do **not** subtract 5.87 from `E_charge` when forming activation `E0`.
- blastFoam tutorials add `E0` **on top of** whatever reactant `Es` already is.

Adding `e0 = E_charge` does **not** double-count the chemical energy of the 5.87 MJ/kg, because that 5.87 is not chemical. It **does** leave a residual reference-state effect in product pressure. That residual is a separate, pre-existing GGUI/blastFoam two-EOS issue. It is not resolved by the E0 unit fix.

---

## 11. Intended GGUI `Energy [J/kg]`

Evidence in the codebase:

| Location | Evidence |
|---|---|
| `tab_1d.py` | label `Energy` + `(J/kg)`; table stores TNT `E0: 4.29e6` |
| `tab_2d.py` | `Energy:` + unit `J/kg`; default `4.29e6` from `MATERIALS["energy"]` |
| `tab_3d_general.py` | Custom editor: **`Energy E0 [J/kg]`**, range `1e5–1e8` (J/kg scale) |
| `material_catalog.MATERIALS` | `energy` values 3.79e6–6.11e6 |
| `material_validation.py` | `"energy_j_per_kg": "Charge energy"` |
| 1D generator | writes that number into initiation `E0` |
| IG derivation | treats it as specific detonation energy **added** |

**Intended user quantity: specific detonation / chemical energy, J/kg.** Not blastFoam `E0` [Pa], not final product `e`, not BM3 `Es`.

The catalog field `JWL_PARAMETERS["E0"]` is a **second** store used only by 2D/3D. It is not what the Energy spin displays.

---

## 12–17. Trace GUI → generated E0

### 1D

```
tab_1d Energy (J/kg)
  → CaseInputs1D.energy_j_per_kg
  → Generator1D.generate(..., inputs.energy_j_per_kg, ...)
  → write_constant_files(..., energy, ...)
  → phaseProperties initiation { E0 {energy}; }     # generator_1d.py ~412
```

TNT: **E0 = 4.29e6** written into a **Pa** slot.  
`rho0 = 1630` → **e0 = 2631.9 J/kg** = `E_charge/ρ` = **0.06135%** of `E_charge`.  
Activation energy for 1 kg: **2632 J**.

1D does **not** call `jwl_parameters()`. Local `tab_1d` material table `E0` is already J/kg.

### 2D

```
tab_2d Energy (J/kg)
  → CaseInputs2D.energy_j_per_kg
  → Generator2D._write_phase_properties
  → j = jwl_parameters(inputs.material_name, inputs.material_props)
  → E0 {j['E0']}     # generator_2d.py ~307
```

For catalog TNT/C4/PETN/ANFO, `jwl_parameters` returns `JWL_PARAMETERS[name]` and **ignores `energy_j_per_kg`**. Changing the 2D Energy spin does not change written `E0`.

TNT: **E0 = 4.29e9 Pa**.  
**e0 = 2.6319e6 J/kg** = **61.35%** of `E_charge`.  
Activation energy for 1 kg: **2.632e6 J**.

### 3D

```
tab_3d catalog → jwl_parameters(name) → JWL_PARAMETERS E0
Custom → material_props["energy"] as E0 (J/kg scale) → jwl_parameters Custom
  → Generator3D e0_val = j["E0"]     # generator_3d.py ~2092
  → initiation { E0 {e0_val}; }      # ~2167
```

Catalog TNT is the same as 2D: **E0 = 4.29e9**, **e0 = 2.6319e6 J/kg**, **2.632 MJ per 1 kg**.

Custom 3D writes the **J/kg** number into `E0`, i.e. the 1D defect, not the 2D catalog path.

### Root cause of 1D vs 2D/3D

Two independent writers plus a catalog that is not in the GUI unit.

| Material | `MATERIALS.energy` (J/kg) | `JWL_PARAMETERS.E0` | `energy * 1000` | `energy * rho` | blastFoam tutorial/validation |
|---|---|---|---|---|---|
| TNT | 4.29e6 | **4.29e9** | **4.29e9** | 6.9927e9 | KB: **7.0e9** (`e0=4.294e6`) |
| PETN | 6.11e6 | **6.11e9** | **6.11e9** | 1.081e10 | — |
| ANFO | 3.79e6 | **3.79e9** | **3.79e9** | 3.184e9 | — |
| C4 | 4.52e6 | **9.0e9** | 4.52e9 | 7.237e9 | tutorials: **9.0e9** (`e0=5.621e6`) |

TNT/PETN/ANFO catalog `E0` is exactly **`energy * 1000`**. That is a hidden kilo-conversion, not `×ρ`. C4 catalog `E0` copies the blastFoam C4 tutorial (9 GJ/m³), not `×1000`.

1D writes the GUI J/kg value. 2D/3D write the catalog Pa-like value. **There is no legitimate 1D/2D/3D physics reason for this.**

---

## 8–9. Dimensional analysis (TNT baseline)

| Symbol | Value | Input units | Operation | Output | Expected | Valid? |
|---|---|---|---|---|---|---|
| `E_charge` | 4.29e6 | J/kg | (user) | J/kg | J/kg | yes |
| `ρ0` | 1630 | kg/m³ | (user) | kg/m³ | kg/m³ | yes |
| 1D written `E0` | 4.29e6 | J/kg | stuffed into `dimPressure` | treated as Pa | Pa | **NO** |
| 2D/3D written `E0` | 4.29e9 | catalog “E0” | stuffed into `dimPressure` | treated as Pa | Pa | number is Pa-scale; **value ≠ ρ E_charge** |
| blastFoam `e0` from 1D | 2631.9 | Pa / (kg/m³) | `E0/ρ0` | J/kg | J/kg | math valid; **value wrong** |
| blastFoam `e0` from 2D/3D | 2.632e6 | Pa / (kg/m³) | `E0/ρ0` | J/kg | J/kg | math valid; **value ≠ E_charge** |
| proposed `E0` | 6.9927e9 | (J/kg)·(kg/m³) | `ρ0 * E_charge` | J/m³ = Pa | Pa | **yes** |
| catalog `E0` via `×1000` | 4.29e9 | J/kg · 1000 | implicit kilo | ? | Pa | **NO** (1000 has no unit role) |
| BM3 `E` | 5.466e6 | J/m³ / (kg/m³) | cold/ρ | J/kg | J/kg (EOS ref) | yes, different quantity |
| JWL `e0_jwl` | 0 | J/kg | default | J/kg | EOS offset | yes, unused by GGUI |
| `ρE` | — | J/m³ | `ρ(e + ½\|U\|²)` | J/m³ | J/m³ | yes |
| `p` (IG) | — | — | `(γ−1)ρe` | Pa | Pa | yes |
| `p` (JWL products) | — | — | `ωρe − Π` | Pa | Pa | yes |
| `p` (BM3 reactants) | — | — | cold curve, **no `e`** | Pa | Pa | yes |

---

## 10. Energy budget (1 kg TNT) — what can be stated

Quantities that **are** well-defined from blastFoam:

| | 1D legacy | 2D/3D legacy | If `e0=E_charge` |
|---|---|---|---|
| Reactant `Es` at `(ρ0,T_atm)` | 5.869e6 J/kg | same | same |
| Activation add `e0` | **2.632e3 J/kg** | **2.632e6 J/kg** | **4.29e6 J/kg** |
| `W·e0` | 2.632 kJ | 2.632 MJ | 4.29 MJ |
| Kinetic at t=0 | 0 | 0 | 0 |

Quantities that are **not** valid as one scalar “available blast energy”:

- `e_init + e0` as “product internal energy” — EOS references differ
- comparing that sum to IG `e_source = Cv_air T_atm + E_charge` — different gas, different `Cv`, different EOS
- `ρE` after burn vs `W E_charge` — includes reactant reference `Es`

Chemically released energy **as blastFoam defines it** is **`W · e0`**, nothing else.

---

## 18–20. Defect classification

| Question | Answer |
|---|---|
| Is 1D definitely defective? | **Yes.** GUI J/kg written as blastFoam Pa. Chemical add is `E_charge/ρ` (~0.06%). |
| Are 2D/3D defective or another convention? | **Defective vs GUI J/kg intent** (Energy spin unused). **Pa-scale numbers**, but TNT/PETN/ANFO are `energy×1000`, not `ρ·E_charge` and not KB 7.0e9. C4 9.0e9 **is** the blastFoam C4 tutorial convention, still not the GUI 4.52e6 J/kg. |
| Same-input 1D/2D/3D energy-equivalent? | **No.** |
| Legitimate 1D/2D/3D mapping difference? | **No.** Implementation history. |

---

## 21–24. Proposed mapping (not applied)

**If** GGUI `Energy [J/kg]` remains specific detonation energy `E_charge` — which the GUI labels and `MATERIALS.energy` already say — and **if** blastFoam activation `e0` remains the chemical add — which the solver source says — then:

    e0 = E_charge                 [J/kg]
    E0 = ρ0 * E_charge            [Pa] = [J/m³]

or write lowercase `e0 E_charge;` and omit `E0`.

Derivation: `e0 = E0/ρ0` and `e0` must equal the GUI specific energy. Units: `(J/kg)·(kg/m³) = J/m³ = Pa`.

TNT: `E0 = 1630 × 4.29e6 = 6.9927e9 Pa`, `e0 = 4.29e6 J/kg`.  
blastFoam KB uses 7.0e9 / 1630 = 4.294e6 J/kg — the same physical scale.

**Double-count chemical energy?** No. Reactant 5.87 MJ/kg is not `E_charge`. Vendor cases add `E0` on top of reactant `Es`.

**Do not choose `E0 = ρ(E_charge − 5.87e6)`.** That subtracts an EOS reference from a chemical input.

**Do not choose the mapping from UFC/VIPER/IG waveforms.**

Unresolved (does **not** block the unit fix; **does** block claiming JWL≡IG):

- BM3 reference `Es` remains in conserved `e` and is seen by JWL
- product JWL `A,B,R1,R2,ω` set pressure independently of `E_charge`
- finite `vDet` / `pressureBased` rate
- air vs product `Cv`

---

## 12. blastFoam authoritative E0 examples

| Case | Material / ρ0 | E0 | e0=E0/ρ0 | Comment |
|---|---|---|---|---|
| `building3DWorkshop` | C4, 1601 | 9.0e9 | 5.62e6 | “detonation energy in units of pressure” |
| `axisymmetricCharge`, `freeField`, `building3D`, … | C4, 1601 | 9.0e9 | 5.62e6 | same |
| `KingeryBulmash_*` | TNT, 1630 | **7.0e9** | **4.29e6** | matches TNT J/kg |
| `twoChargeDetonation` ch.2 | 1601 | 7.0e9 | 4.37e6 | pressureBased |
| `twoChargeDetonation` ch.1 | 1160 | 4.0e9 | 3.45e6 | linear |
| `rateStick_*` |  | 4.0e9 | (depends) | |
| `solidImpact` |  | lowercase **e0 117900** | already J/kg | proves the `e0` branch |
| FSI Wardlaw |  | E0 10.1e9 **and** a different `e0 3.542e5` on another model | do not conflate | |

blastFoam is internally consistent: **`E0` is volumetric detonation energy [Pa]**. GGUI 1D is not. GGUI 2D/3D TNT is not the KB value.

---

## 15. Impact of existing results (no new campaign)

| Family | Classification |
|---|---|
| BF-IG 1D Phase C | **unaffected** |
| 1D JWL direct | **definitely generated with inconsistent source-energy semantics** (e0 ≈ 0.06% of GUI) |
| 2D/3D JWL direct, catalog TNT/PETN/ANFO | **definitely inconsistent** with GUI J/kg (`×1000` not `×ρ`) |
| 2D/3D JWL C4 | **potentially affected** vs GUI 4.52e6; matches blastFoam C4 tutorial 9e9 |
| 3D Custom | **definitely** 1D-style J/kg-into-Pa if energy is ~1e6 |
| 1D→2D / 1D→3D remap | **definitely affected**: inherit 1D burned state; `none` activation adds `e0*(1-λ)` only. If λ≈1, **2D catalog e0 is not applied** |
| Validation overlays using those JWL cases | **requires rerun after correction** |
| UFC/KB reference curves themselves | **unaffected** (external data) |

Possible effects of under-stated `e0` (qualitative, not demonstrated here): weaker `Pmax`, lower impulse, slower/weaker source front, later arrival, shorter or weaker positive phase. **Do not claim this explains any previous impulse discrepancy.**

Minimum reruns after an approved fix: one matched 1D JWL pair (legacy vs corrected) as specified in the task; then any Validation series that will be used as JWL evidence; remap chains after 1D is corrected.

---

## 26–28. Production architecture (proposal only)

One function, e.g. `jwl_activation_energy(E_charge_j_per_kg, rho0) -> E0_pa, e0_j_per_kg`:

    E0_pa = E_charge_j_per_kg * rho0
    e0_j_per_kg = E_charge_j_per_kg

Same call from `generator_1d`, `generator_2d`, `generator_3d`. No scattered `*1000`. Catalog `JWL_PARAMETERS["E0"]` must stop being the activation energy, or be redefined as Pa and documented; GUI Energy remains J/kg.

Metadata on every generated JWL case:

- `user E_charge [J/kg]`
- `generated E0 [J/m³]`
- `resulting e0 [J/kg]`
- `rho0 used`
- `jwl_energy_schema`: `JWL_ENERGY_SCHEMA_LEGACY` | `JWL_ENERGY_SCHEMA_V2`

Load old projects as LEGACY. Do not rewrite old case folders. Identify completed legacy cases from missing/old schema in completion/audit JSON.

### Tests that would have caught 1D vs 2D/3D

- same `W,ρ,E_charge` → same written `e0` (or `E0/ρ0`) in 1D, 2D, 3D
- `E0 == E_charge * rho0` (Pa identity)
- TNT numbers: `E0=6.9927e9`, `e0=4.29e6`
- Custom explosive uses the same function
- catalog `JWL_PARAMETERS["E0"]` is not silently copied into initiation
- GUI label remains J/kg
- legacy project loads as LEGACY
- JWL A,B,R1,R2,ω unchanged
- IG cases unchanged

---

## 30. Unresolved physics (does not authorize calibration)

1. Reactant BM3 `Es` and product JWL `Es` are not built on one chemical reference. A unit-correct `E0` does not make JWL energy-equivalent to IG.
2. Whether GGUI’s hard-coded BM3 `K0`/`K0Prime` should be material-specific is a **separate** EOS question. Do not change it to chase waveforms.
3. C4 catalog `E0=9e9` vs GUI `4.52e6` needs an explicit product decision: keep tutorial volumetric C4, or drive C4 from GUI J/kg via `ρ E_charge`.
4. JWL product `e0_jwl` (EOS offset) is unused; do not silently start writing it.

None of these is a reason to delay **reporting** the unit defect. All of them are reasons **not** to treat corrected JWL as an IG/UFC target.

---

## Required answers (checklist)

1. Phase C T/e: **pass** (`e` 4,496,779 vs 4,496,784; `T` 6262.92 vs 6262.93).
2. Files: `activationModel.C/.H`, `detonatingFluidBlastThermo.C`, `compressibleBlastSystem.C`, `thermoModelI.H`, `BirchMurnaghan3I.H`, `JWLI.H`/`JWL.C`.
3. `E0` units: **Pa = J/m³**.
4. `e0` units/meaning: **J/kg**, specific chemical energy added with `λ`.
5. `ESource = dλ/dt · e0`; `ρE += Δt · ρ · e0 · dλ/dt`.
6. `λ`: reacted fraction, blend weight, starts at 0, [0,1].
7. Reactant init: `Es = Cv T + BM3::E`, no `p` iteration.
8. 5.87 MJ/kg: **EOS reference + sensible**, not detonation energy.
9. Product JWL: `p=ωρe−Π`; EOS `e0_jwl` default 0.
10. Reactant/product `e` **not** directly comparable as blast energy.
11. GGUI Energy: **specific detonation energy, J/kg**.
12. 1D `E0=4.29e6` from `energy_j_per_kg`.
13. 2D `E0=4.29e9` from `JWL_PARAMETERS`.
14. 3D catalog same as 2D; Custom uses J/kg as `E0`.
15. `e0`: 2632 J/kg (1D), 2.632e6 J/kg (2D/3D TNT).
16. Per 1 kg TNT: 2.632 kJ (1D), 2.632 MJ (2D/3D).
17. Root cause: 1D writes GUI J/kg; 2D/3D write catalog; catalog TNT is `energy×1000`.
18. 1D: **definitely defective**.
19. 2D/3D: **defective vs GUI J/kg**; C4 happens to match tutorials.
20. 1D/2D/3D **not** energy-equivalent.
21. Proposed: `E0 = ρ0 · E_charge`.
22. Units: `(J/kg)·(kg/m³)=Pa`.
23. Does **not** double-count chemical energy of the 5.87 MJ/kg.
24. TNT: `E0=6.9927e9 Pa`, `e0=4.29e6 J/kg`.
25. Impact table above.
26. One conversion module; metadata; no scattered `×1000`.
27. `JWL_ENERGY_SCHEMA_LEGACY` / `JWL_ENERGY_SCHEMA_V2`.
28. Tests listed (especially 1D vs 2D/3D identity).
29. Isolated 1D legacy-vs-corrected pair first; then any JWL Validation/remap to be trusted.
30. EOS-reference mismatch remains; do not equate JWL to IG even after the unit fix.

---

**STOP.** No production JWL correction. No Phase D. No commit. No push.

Approval required before implementing `E0 = ρ0 · E_charge` or any catalog change.
