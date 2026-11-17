# HARD GATE: BF-JWL E0 units — approval required before any IG vs JWL physics conclusion

Status: **not applied**. This task does not change the JWL production path and does not tune JWL to IG.

Until a correction is approved, BF-JWL may be plotted only as the **CURRENT LEGACY IMPLEMENTATION**. It is not an energy-matched validation baseline for BF-IG.

This gate is based on the installed blastFoam source and the dictionaries GGUI actually writes. It is not based on VIPER, UFC, or Kingery-Bulmash.

## 1. Installed blastFoam E0 / e0 semantics

File: `~/OpenFOAM/naor-9/run/blastfoam/src/thermodynamicModels/activationModels/activationModel/activationModel.C`

```
e0_
(
    dict.found("E0")
  ? dimensionedScalar("E0", dimPressure, dict)
   /dimensionedScalar("rho0", dimDensity, <products.equationOfState.rho0
                       else reactants.equationOfState.rho0>)
  : dimensionedScalar("e0", dimEnergy/dimMass, dict)
)
```

And:

```
activationModel::ESource() const { return ddtLambda()*e0_; }
noneActivation::initESource()     { return e0_*(1.0 - lambda_); }
```

Meaning:

- Uppercase `E0` is **Pa = J/m³**. blastFoam converts `e0 = E0 / rho0` to J/kg.
- Lowercase `e0` is already J/kg.
- Chemical energy **added** when λ goes 0 → 1 is `e0` [J/kg], not a replacement of the cell internal energy.
- Reactant cells already have a BM3 + eConst initial internal energy (`Cv=1400`, `K0=8.04e9`, `K0Prime=7.97`) **before** that add. For TNT at 1630 kg/m³ and 288 K that initial `e` is **5.868981e6 J/kg**. That is not `E_charge`.

GGUI writes the same `rho0` on products and reactants, so the `rho0` used in `E0/rho0` is the charge density.

## 2. Generated GGUI JWL dictionaries (this audit)

Same GUI inputs: TNT, `E_charge = 4.29e6 J/kg`, `rho = 1630 kg/m³`.

| Dimension | Writer | Written `initiation E0` | blastFoam `e0 = E0/rho0` | Chemical add / (`W * E_charge`) |
|---|---|---|---|---|
| 1D | `Generator1D` writes `inputs.energy_j_per_kg` | **4.29e6** | **2631.9 J/kg** | **0.06135%** |
| 2D | `Generator2D` writes `JWL_PARAMETERS[TNT]["E0"]` | **4.29e9** | **2.6319e6 J/kg** | **61.35%** |
| 3D | `Generator3D` writes `JWL_PARAMETERS[TNT]["E0"]` | **4.29e9** | **2.6319e6 J/kg** | **61.35%** |

Generated excerpts:

```
1D: E0 4290000.0;
2D: E0 4290000000;
3D: E0 4290000000.0;
```

1D and 2D/3D are **not energy-equivalent to each other**. A 1D JWL case at the GUI TNT energy deposits three orders of magnitude less chemical energy than the 2D/3D case of the same material.

## 3. If the GUI / catalog `E_charge` is J/kg, what E0 must mean

blastFoam:

    e0 [J/kg] = E0 [Pa] / rho0 [kg/m³]

If the intended chemical add is the GUI `E_charge` [J/kg]:

    E0_correct [Pa] = E_charge * rho0
    TNT: 4.29e6 * 1630 = 6.9927e9 Pa

Alternatively, write lowercase `e0 4.29e6;` and do not write `E0` at all.

The catalog `JWL_PARAMETERS["TNT"]["E0"] = 4.29e9` is neither the GUI J/kg value nor `E_charge * rho0`. It is the GUI value times 1000, so `e0` comes out to 61.35% of `E_charge`.

C4 is worse: GUI energy 4.52e6 J/kg, catalog `E0` 9.0e9 Pa → `e0 = 5.62e6 J/kg` (124% of the GUI energy). That is a separate catalog inconsistency; it is not solved by the 1D writer.

## 4. Detonation-energy addition currently represented

For TNT, `W = 1 kg`, `E_charge = 4.29e6 J/kg`:

| Quantity | 1D legacy | 2D/3D legacy | Intended if `E_charge` is J/kg |
|---|---|---|---|
| `e0` added [J/kg] | 2.632e3 | 2.632e6 | 4.29e6 |
| `W * e0` [J] | 2.632e3 | 2.632e6 | 4.29e6 |
| Reactant `e_init` [J/kg] | 5.869e6 | 5.869e6 | 5.869e6 (unchanged; BM3) |
| After complete burn `e_init + e0` [J/kg] | 5.872e6 | 8.501e6 | 10.159e6 |

IG, by contrast, uses the locked production convention:

    e_initial = Cv * T_atm
    e_source  = e_initial + E_charge
    DeltaE    = W * E_charge

For the same TNT 1 kg: `E_initial_sensible = 2.06784e5 J`, `E_detonation_added = 4.29e6 J`, `E_final_internal = 4.496784e6 J`, `DeltaE error = 0`.

Same GUI `W`, `rho`, `E_charge` therefore does **not** make BF-JWL energy-equivalent to BF-IG in any dimension.

## 5. Proposed correction — for approval only, not applied

Do **not** implement this in the IG task.

1. Treat GUI / `MATERIALS["energy"]` as J/kg everywhere.
2. In every dimension, write one of:
   - `E0 = E_charge * rho0` with dimensions Pa, or
   - lowercase `e0 = E_charge` and omit `E0`.
3. Stop writing `JWL_PARAMETERS["E0"]` into the activation slot unless that catalog field is redefined as volumetric energy and documented as Pa.
4. Keep the 1D / 2D / 3D JWL EOS coefficients as they are. This correction is only the activation energy slot.
5. After the writer is consistent, re-audit `W * e0` versus `W * E_charge` in 1D, 2D and 3D before any IG-vs-JWL comparison.
6. Even after that, JWL is still not IG: reactant BM3 `e_init`, product JWL EOS, and a finite detonation speed remain. Energy-matched is a necessary condition, not a sufficient one.

## 6. Gate rule for Phase D

BF-JWL series may be generated and plotted only with the label **CURRENT LEGACY IMPLEMENTATION**.

They must not be used as:

- an energy-matched BF-IG comparator
- a reason to retune IG
- a go/no-go on IG physics

Phase D IG-vs-JWL physical conclusions are blocked until this correction is approved and applied in a separate change.
