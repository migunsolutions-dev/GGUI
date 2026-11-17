# 1D GGUI / VIPER comparison

VIPER executable: `C:\Program Files\viperblast_1.31\viperblast.exe`
Base .vip container: `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\viper\tnt_1kg_viper_ig_near\model.vip`
User models: `C:\Users\migun\Desktop\1.json`, `2.json`, `3.json` (VIPER_JSON modifiers, not standalone .vip files).

## Input equivalence

| Case | Mass | Density | Energy | Method | Domain | dx | CFL | P | T | Fair |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---|
| ig_1kg_r1 | 1 kg | 1600 | 4.52e+06 J/kg | IG (method 1) | 1 m | 0.001 m | 0.5 | 101325 Pa | 288 K | yes |
| ig_8kg_r1 | 8 kg | 1600 | 4.52e+06 J/kg | IG (method 1) | 1 m | 0.001 m | 0.5 | 101325 Pa | 288 K | yes |
| ig_comp1_r2 | 1 kg | 1580 | 6.06e+06 J/kg | IG (method 1) | 2 m | 0.001 m | 0.5 | 101325 Pa | 288 K | yes |
| jwl_tnt_r1 | 1 kg | 1630 | 4.29e+06 J/kg | JWLAB (method 2) | 1 m | 0.001 m | 0.5 | 101325 Pa | 288 K | no |

Both 1D models are spherical. VIPER's left boundary is reflecting spherical symmetry and the right boundary is terminating. GGUI uses its 1D wedge with Terminate at radius. Gauge overpressure is Δp. Positive impulse is the first positive overpressure lobe, integrated the same way for both. Arrival is the first sample at or above 8 kPa overpressure. Curves are not time-shifted.

## Gauge metrics

### ig_1kg_r1

VIPER 1D method 1 is the ideal-gas solver (manual example 7). GGUI uses IG_ISOTHERMAL_BURST with the same mass, density and specific energy.

| r [m] | ta VIPER [s] | ta GGUI [s] | Δta | Δta % | P+ VIPER [Pa] | P+ GGUI [Pa] | ΔP % | I+ VIPER [Pa·s] | I+ GGUI [Pa·s] | ΔI % | t+ note |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.25 | 5.646e-05 | 5.623e-05 | -2.321e-07 | -0.411 | 7.669e+06 | 8.222e+06 | 7.22 | 134.3 | 121.7 | -9.35 | V:closed G:closed Δt+=-1.417e-05 s |
| 0.50 | 0.0001615 | 0.0001613 | -2.185e-07 | -0.135 | 3.964e+06 | 4.405e+06 | 11.1 | 132.7 | 130.6 | -1.58 | V:closed G:closed Δt+=7.325e-06 s |
| 0.75 | 0.000306 | 0.0003071 | 1.138e-06 | 0.372 | 2.021e+06 | 1.943e+06 | -3.83 | 141.6 | 133.5 | -5.76 | V:open at stop G:open at stop Δt+=— s |

### ig_8kg_r1

Same composition and atmosphere as 1.json. Only the charge mass changes, so the scaled-distance regime changes.

| r [m] | ta VIPER [s] | ta GGUI [s] | Δta | Δta % | P+ VIPER [Pa] | P+ GGUI [Pa] | ΔP % | I+ VIPER [Pa·s] | I+ GGUI [Pa·s] | ΔI % | t+ note |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.30 | 4.86e-05 | 4.775e-05 | -8.559e-07 | -1.76 | 1.098e+07 | 1.241e+07 | 13.1 | 839.3 | 790 | -5.88 | V:open at stop G:open at stop Δt+=— s |
| 0.55 | 0.000132 | 0.0001297 | -2.307e-06 | -1.75 | 7.324e+06 | 9.015e+06 | 23.1 | 239.3 | 232.3 | -2.95 | V:open at stop G:open at stop Δt+=— s |
| 0.80 | 0.0002317 | 0.0002286 | -3.074e-06 | -1.33 | 5.229e+06 | 6.079e+06 | 16.3 | 231 | 231.9 | 0.419 | V:open at stop G:closed Δt+=— s |

### ig_comp1_r2

VIPER method 1 again. Density 1580 kg/m3 and energy 6.06e6 J/kg are the burst inputs. The JWL block in 2.json is not the active EOS for method 1.

| r [m] | ta VIPER [s] | ta GGUI [s] | Δta | Δta % | P+ VIPER [Pa] | P+ GGUI [Pa] | ΔP % | I+ VIPER [Pa·s] | I+ GGUI [Pa·s] | ΔI % | t+ note |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.40 | 9.979e-05 | 9.989e-05 | 1.031e-07 | 0.103 | 6.869e+06 | 8.409e+06 | 22.4 | 134.2 | 130.1 | -3.08 | V:closed G:closed Δt+=-3.994e-05 s |
| 0.80 | 0.0002961 | 0.0002992 | 3.16e-06 | 1.07 | 2.328e+06 | 2.302e+06 | -1.14 | 180.7 | 168.8 | -6.63 | V:closed G:closed Δt+=9.06e-05 s |
| 1.40 | 0.0008484 | 0.0008838 | 3.54e-05 | 4.17 | 5.463e+05 | 5.105e+05 | -6.56 | 110.5 | 101 | -8.57 | V:open at stop G:closed Δt+=— s |

### jwl_tnt_r1

VIPER method 2 from the installed LLNL TNT example (composition 10, rho 1630 kg/m3, e0 4.29448e6 J/kg, A/B/R/omega matching the GGUI TNT table). Not a fair scored error: VIPER detonation velocity is 6930 m/s with afterburn factor 1 and afterburn time 1 s; GGUI initiation velocity is the generator's fixed 7850 m/s with a pressure-based reaction rate. Desktop 3.json (composition 0, rho 1540, e0 5.4e6, method 2) did not produce a physical history: the time column stayed at 1e9 s and the gauges read vacuum.

| r [m] | ta VIPER [s] | ta GGUI [s] | Δta | Δta % | P+ VIPER [Pa] | P+ GGUI [Pa] | ΔP % | I+ VIPER [Pa·s] | I+ GGUI [Pa·s] | ΔI % | t+ note |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 0.25 | 4.874e-05 | 3.516e-05 | -1.358e-05 | -27.9 | 1.068e+07 | 2.01e+07 | 88.3 | 138 | 216.3 | 56.7 | V:closed G:closed Δt+=-1.395e-05 s |
| 0.50 | 0.0001497 | 0.0001064 | -4.333e-05 | -28.9 | 3.642e+06 | 7.967e+06 | 119 | 138.6 | 195 | 40.7 | V:closed G:closed Δt+=-1.854e-05 s |
| 0.75 | 0.0003038 | 0.0002156 | -8.819e-05 | -29 | 1.763e+06 | 3.662e+06 | 108 | 142.3 | 194.4 | 36.6 | V:open at stop G:open at stop Δt+=— s |

## Remap state

VIPER stores the finished 1D mesh in `remap1d.vip` when the run reaches the terminating boundary. Time 0.000493224 s, domain 0.99 m, method 1, cells 990, datasets ['r1d_UA', 'r1d_UB', 'r1d_UC'].

Field identity, checked on an undisturbed outer cell of this run: `r1d_UA` is density (1.226 kg/m3), `r1d_UB` is radial velocity (about 0), and `(gamma-1)*r1d_UC` equals 101325 Pa with gamma=1.4, so `r1d_UC` is volumetric internal energy, not pressure. Two ghost cells are stored at each end. Interior cell centres are (i+0.5)·dx. There is no explosive mass-fraction dataset in this ideal-gas remap.

GGUI remap handoff stops 10 cells inside the requested radius (`R_handoff = R - 10·dx`). This pair sets the VIPER domain to that handoff radius so both states are captured with the shock at the same physical outer radius. GGUI time 0.000526586 s. Shock radius VIPER 0.9865 m, GGUI 0.9978 m.

- p: {'max_abs': 1086582.7794390016, 'max_rel_to_viper_peak': 0.594129233154839, 'at_radius': {'0.2': {'viper': 3753.090218422979, 'ggui': 935.255535586822}, '0.4': {'viper': 9477.416034559239, 'ggui': 928.179810177359}, '0.6': {'viper': 18508.38956634762, 'ggui': 70938.99142020736}, '0.8': {'viper': 466195.67110604246, 'ggui': 324439.7001654073}}}
- rho: {'max_abs': 2.5606596194125815, 'max_rel_to_viper_peak': 0.5319360876761497, 'at_radius': {'0.2': {'viper': 0.05797745190257888, 'ggui': 0.03645649517590424}, '0.4': {'viper': 0.05577668498663212, 'ggui': 0.03603182494490828}, '0.6': {'viper': 0.05362970760720263, 'ggui': 0.2758674283095074}, '0.8': {'viper': 0.9014569114207451, 'ggui': 0.802743940078563}}}
- U: {'max_abs': 3293.7677774412964, 'max_rel_to_viper_peak': 0.8344034699281845, 'at_radius': {'0.2': {'viper': 24.168136946026703, 'ggui': 387.71927703260405}, '0.4': {'viper': 46.71830894184123, 'ggui': 763.6352900524515}, '0.6': {'viper': 67.41275044524289, 'ggui': 21.127802707435194}, '0.8': {'viper': 463.7360088929797, 'ggui': 379.46574855079376}}}
- e_from_p_rho_gamma_1_4: {'max_abs_j_per_kg': 745933.1597427193, 'note': 'Derived. Neither remap file is treated as storing this energy directly.'}

## Run summaries

- ig_1kg_r1: VIPER ok=True wall=1.70s; GGUI ok=True wall=19.40s
- ig_8kg_r1: VIPER ok=True wall=1.50s; GGUI ok=True wall=8.40s
- ig_comp1_r2: VIPER ok=True wall=5.70s; GGUI ok=True wall=177.00s
- jwl_tnt_r1: VIPER ok=True wall=3.81s; GGUI ok=True wall=31.50s
