# Phase D report

Reference comparisons are validation only. No physical parameter was changed to improve agreement with UFC, KB, VIPER, IG, legacy JWL, or any waveform. JWL V2 uses E0 = rho0 * E_charge.

Frozen inputs: TNT `W=1 kg`, `ρ=1630`, `E_charge=4.29e6 J/kg`, `maxCo=0.5`.
JWL V2: `E0 = ρ0 · E_charge = 6.9927e9 Pa`. No parameter was fitted.
UFC = Fig 2-7 spherical free-air. KB/Swisdak = hemispherical overlay only.

## Runtime

| Run | wall [s] | steps | dt(t=0) | dt min | dt median | JWL/IG | exit |
|---|---|---|---|---|---|---|---|
| BF_IG_near | 386 | 28808 | 5e-09 | 5e-09 | 2.522e-08 | 2.028 | yes |
| BF_JWL_V2_near | 783 | 40055 | 5e-09 | 5e-09 | 2.534e-08 | — | yes |
| VIPER_IG_near | 5.096 | — | — | — | — | — | — |
| BF_IG_mid | 2094 | 138471 | 2e-08 | 2e-08 | 1.024e-07 | 1.648 | yes |
| BF_JWL_V2_mid | 3451 | 158211 | 2e-08 | 2e-08 | 9.119e-08 | — | yes |
| VIPER_IG_mid | 19.25 | — | — | — | — | — | — |
| BF_IG_far | 6124 | 299691 | 5e-08 | 5e-08 | 3.374e-07 | 2.283 | yes |
| BF_JWL_V2_far | 1.398e+04 | 391527 | 5e-08 | 5e-08 | 2.543e-07 | — | yes |
| VIPER_IG_far | 43.67 | — | — | — | — | — | — |

## Failures (not retuned)

- `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\mass\series_a\tnt_10kg_ig_A` W=10.0 aborted at t=0.009556. blastFoam aborted in thermoModel::T after dt collapse. Physics were not retuned. Remaining cases continued.

## Scaled-distance matrix

### near

| Z | BF-IG ΔPmax | BF-JWL V2 | VIPER-IG | UFC 2-7 | KB/Swisdak | IG/JWL | IG/VIPER | IG/UFC | JWL/UFC | VIPER/UFC |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.1 | 2.985e+07 | 7.392e+07 | 2.962e+07 | — | — | -0.5962 | 0.007943 | — | — | — |
| 0.15 | 1.192e+07 | 4.317e+07 | 1.044e+07 | 2.1e+07 | — | -0.724 | 0.1417 | -0.4326 | 1.055 | -0.5031 |
| 0.2 | 9.958e+06 | 3.143e+07 | 8.754e+06 | 1.53e+07 | 1.731e+07 | -0.6832 | 0.1376 | -0.3492 | 1.054 | -0.4279 |
| 0.3 | 7.883e+06 | 1.925e+07 | 6.489e+06 | 8.999e+06 | 1.018e+07 | -0.5906 | 0.2147 | -0.1241 | 1.139 | -0.2789 |
| 0.4 | 6.163e+06 | 1.221e+07 | 4.97e+06 | 5.75e+06 | 6.853e+06 | -0.4952 | 0.2401 | 0.07185 | 1.123 | -0.1357 |
| 0.6 | 3.713e+06 | 7.896e+06 | 2.954e+06 | 2.748e+06 | 3.613e+06 | -0.5298 | 0.257 | 0.3513 | 1.874 | 0.07504 |
| 0.8 | 2.353e+06 | 4.169e+06 | 1.708e+06 | 1.523e+06 | 2.129e+06 | -0.4356 | 0.3779 | 0.5445 | 1.737 | 0.1209 |
| 1 | 1.427e+06 | 2.973e+06 | 1.003e+06 | 9.36e+05 | 1.354e+06 | -0.5202 | 0.4226 | 0.5241 | 2.177 | 0.07131 |

Arrival / duration / impulse (relative differences):

| Z | IG ta/UFC | JWL ta/UFC | VIPER ta/UFC | IG t+/UFC | JWL t+/UFC | IG I+/UFC | JWL I+/UFC | VIPER I+/UFC | IG I+ hist |
|---|---|---|---|---|---|---|---|---|---|
| 0.1 | — | — | — | — | — | — | — | — | ok |
| 0.15 | -0.06877 | -0.3404 | -0.0591 | -0.2298 | -0.1495 | 0.07566 | 0.7966 | 0.1442 | ok |
| 0.2 | 0.047 | -0.3283 | 0.05861 | -0.2363 | -0.112 | -0.1946 | 0.4547 | -0.1533 | ok |
| 0.3 | 0.1094 | -0.3218 | 0.1212 | -0.4277 | -0.2388 | -0.2798 | 0.2894 | -0.2659 | ok |
| 0.4 | 0.09417 | -0.3173 | 0.1065 | -0.8526 | -0.5811 | -0.1735 | 0.3566 | -0.1745 | ok |
| 0.6 | 0.02668 | -0.3197 | 0.03937 | -0.6117 | -0.7897 | -0.07394 | 0.441 | -0.06029 | ok |
| 0.8 | -0.0189 | -0.3308 | -0.009861 | -0.5837 | -0.1294 | -0.2454 | 0.344 | — | ok |
| 1 | -0.03324 | -0.3311 | -0.02894 | -0.6456 | -0.4573 | -0.3186 | 0.1387 | — | ok |

Waveform / impulse quality:

| Z | IG I+/(P t+) | JWL I+/(P t+) | VIPER I+/(P t+) | IG samples in t+ | IG I+ conv | IG native/python I+ |
|---|---|---|---|---|---|---|
| 0.1 | 0.2608 | 0.1485 | 0.2645 | 555 | yes | -0.01313 |
| 0.15 | 0.1988 | 0.083 | 0.2278 | 492 | yes | -0.09772 |
| 0.2 | 0.1262 | 0.06213 | 0.1425 | 430 | yes | -0.2819 |
| 0.3 | 0.1303 | 0.07181 | 0.1484 | 300 | yes | -0.7155 |
| 0.4 | 0.5463 | 0.1593 | 0.3378 | 93 | no | -0.8501 |
| 0.6 | 0.2005 | 0.2708 | 0.3317 | 354 | yes | -0.3521 |
| 0.8 | 0.1114 | 0.05357 | — | 706 | yes | -0.07836 |
| 1 | 0.1311 | 0.06864 | — | 1635 | yes | -0.03139 |

Shock-front passage (gauge arrival):

| r [m] | IG ta | JWL ta | VIPER ta | IG U_front | JWL U_front |
|---|---|---|---|---|---|
| 0.1 | 1.033e-05 | 1.054e-05 | 1.052e-05 | — | — |
| 0.15 | 2.441e-05 | 1.729e-05 | 2.466e-05 | 3551 | 7412 |
| 0.2 | 4.027e-05 | 2.584e-05 | 4.072e-05 | 3152 | 5849 |
| 0.3 | 7.606e-05 | 4.65e-05 | 7.687e-05 | 2794 | 4839 |
| 0.4 | 0.000117 | 7.299e-05 | 0.0001183 | 2444 | 3776 |
| 0.6 | 0.0002162 | 0.0001433 | 0.0002189 | 2015 | 2846 |
| 0.8 | 0.0003456 | 0.0002357 | 0.0003488 | 1546 | 2163 |
| 1 | 0.0005143 | 0.0003559 | 0.0005166 | 1185 | 1664 |

### mid

| Z | BF-IG ΔPmax | BF-JWL V2 | VIPER-IG | UFC 2-7 | KB/Swisdak | IG/JWL | IG/VIPER | IG/UFC | JWL/UFC | VIPER/UFC |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.6 | 2.866e+06 | 4.991e+06 | 2.809e+06 | 2.748e+06 | 3.613e+06 | -0.4258 | 0.02027 | 0.04303 | 0.8164 | 0.02231 |
| 1 | 1.014e+06 | 1.869e+06 | 9.558e+05 | 9.36e+05 | 1.354e+06 | -0.4577 | 0.06057 | 0.08297 | 0.9969 | 0.02112 |
| 1.5 | 2.926e+05 | 5.5e+05 | 3.367e+05 | 3.735e+05 | 5.514e+05 | -0.4679 | -0.1309 | -0.2165 | 0.4726 | -0.09844 |
| 2 | 1.466e+05 | 2.492e+05 | 1.691e+05 | 1.95e+05 | 2.837e+05 | -0.4119 | -0.1332 | -0.2482 | 0.2783 | -0.1327 |
| 3 | 6.669e+04 | 1.023e+05 | 7.253e+04 | 8.169e+04 | 1.157e+05 | -0.3483 | -0.08048 | -0.1836 | 0.2527 | -0.1121 |
| 4 | 3.846e+04 | 5.808e+04 | 4.295e+04 | 4.66e+04 | 6.489e+04 | -0.3379 | -0.1046 | -0.1748 | 0.2463 | -0.0784 |
| 5 | 2.72e+04 | 3.937e+04 | 2.956e+04 | 3.133e+04 | 4.323e+04 | -0.3091 | -0.08001 | -0.1319 | 0.2565 | -0.05645 |

Arrival / duration / impulse (relative differences):

| Z | IG ta/UFC | JWL ta/UFC | VIPER ta/UFC | IG t+/UFC | JWL t+/UFC | IG I+/UFC | JWL I+/UFC | VIPER I+/UFC | IG I+ hist |
|---|---|---|---|---|---|---|---|---|---|
| 0.6 | 0.03865 | -0.3086 | 0.02051 | -0.5145 | 2.629 | -0.08234 | 0.8682 | -0.05857 | ok |
| 1 | -0.007102 | -0.3043 | -0.03937 | -0.6326 | -0.4835 | -0.3614 | 0.03916 | -0.2947 | ok |
| 1.5 | 0.007456 | -0.2576 | -0.02725 | -0.4059 | -0.3772 | -0.3231 | 0.006617 | -0.268 | ok |
| 2 | 0.04163 | -0.1956 | -0.002493 | -0.2622 | -0.2692 | -0.2817 | 0.0502 | -0.2135 | ok |
| 3 | 0.05076 | -0.1289 | 0.01203 | -0.2756 | -0.2368 | -0.2601 | 0.1199 | -0.1799 | ok |
| 4 | 0.03793 | -0.1 | 0.006887 | -0.2335 | -0.1628 | -0.2637 | 0.1317 | -0.1809 | ok |
| 5 | 0.02667 | -0.08519 | 0.0004708 | -0.2081 | -0.1148 | -0.2705 | 0.1302 | — | ok |

Waveform / impulse quality:

| Z | IG I+/(P t+) | JWL I+/(P t+) | VIPER I+/(P t+) | IG samples in t+ | IG I+ conv | IG native/python I+ |
|---|---|---|---|---|---|---|
| 0.6 | 0.2058 | 0.0322 | 0.3328 | 96 | yes | -1.008 |
| 1 | 0.1668 | 0.1047 | 0.1877 | 568 | yes | -1.033 |
| 1.5 | 0.2795 | 0.211 | 0.2701 | 2105 | yes | -1.194 |
| 2 | 0.3315 | 0.2878 | 0.3177 | 2597 | yes | -1.159 |
| 3 | 0.3672 | 0.3438 | 0.3672 | 3755 | yes | -1.061 |
| 4 | 0.406 | 0.3783 | 0.3925 | 4549 | yes | -0.8888 |
| 5 | 0.4129 | 0.3953 | — | 5147 | yes | -0.4779 |

Shock-front passage (gauge arrival):

| r [m] | IG ta | JWL ta | VIPER ta | IG U_front | JWL U_front |
|---|---|---|---|---|---|
| 0.6 | 0.0002187 | 0.0001456 | 0.0002149 | — | — |
| 1 | 0.0005282 | 0.0003701 | 0.0005111 | 1292 | 1782 |
| 1.5 | 0.001148 | 0.000846 | — | 806.7 | 1051 |
| 1.5 | — | — | 0.001108 | — | — |
| 2 | 0.002025 | 0.001564 | 0.00194 | 569.9 | 696.3 |
| 3 | 0.00419 | 0.003474 | — | 461.9 | 523.6 |
| 3 | — | — | 0.004036 | — | — |
| 4 | — | — | 0.00644 | — | — |
| 4 | 0.006638 | 0.005756 | — | 408.5 | 438.2 |
| 5 | 0.009236 | 0.00823 | — | 385 | 404.3 |
| 5 | — | — | 0.009 | — | — |

### far

| Z | BF-IG ΔPmax | BF-JWL V2 | VIPER-IG | UFC 2-7 | KB/Swisdak | IG/JWL | IG/VIPER | IG/UFC | JWL/UFC | VIPER/UFC |
|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 1.438e+05 | 2.198e+05 | 1.62e+05 | 1.95e+05 | 2.837e+05 | -0.3456 | -0.1119 | -0.2622 | 0.1275 | -0.1692 |
| 3 | 6.362e+04 | 9.12e+04 | 7.009e+04 | 8.169e+04 | 1.157e+05 | -0.3024 | -0.09224 | -0.2211 | 0.1165 | -0.142 |
| 4 | 3.79e+04 | 5.272e+04 | 4.161e+04 | 4.66e+04 | 6.489e+04 | -0.281 | -0.08907 | -0.1868 | 0.1312 | -0.1072 |
| 5 | 2.639e+04 | 3.585e+04 | 2.867e+04 | 3.133e+04 | 4.323e+04 | -0.2637 | -0.07944 | -0.1577 | 0.1441 | -0.08497 |
| 8 | 1.312e+04 | 1.719e+04 | 1.397e+04 | 1.509e+04 | 2.042e+04 | -0.237 | -0.06083 | -0.1306 | 0.1394 | -0.07428 |
| 12 | 7468 | 9634 | 7891 | 8724 | 1.167e+04 | -0.2248 | -0.05362 | -0.144 | 0.1043 | -0.09551 |
| 16 | 5106 | 6530 | 5364 | 5994 | 8074 | -0.2181 | -0.04806 | -0.1481 | 0.08946 | -0.1051 |
| 20 | 3832 | 4874 | 4009 | 4454 | 6102 | -0.2138 | -0.04408 | -0.1396 | 0.0944 | -0.09989 |
| 25 | 2895 | 3663 | 12.34 | 3275 | 4599 | -0.2097 | 233.7 | -0.1161 | 0.1184 | -0.9962 |

Arrival / duration / impulse (relative differences):

| Z | IG ta/UFC | JWL ta/UFC | VIPER ta/UFC | IG t+/UFC | JWL t+/UFC | IG I+/UFC | JWL I+/UFC | VIPER I+/UFC | IG I+ hist |
|---|---|---|---|---|---|---|---|---|---|
| 2 | 0.0313 | -0.1731 | -0.02084 | -0.2605 | -0.2549 | -0.2865 | -0.01929 | -0.2157 | ok |
| 3 | 0.04237 | -0.1084 | -0.002191 | -0.2688 | -0.228 | -0.263 | 0.04087 | -0.181 | ok |
| 4 | 0.0336 | -0.08216 | -0.004814 | -0.2265 | -0.1586 | -0.2679 | 0.04793 | -0.1815 | ok |
| 5 | 0.02293 | -0.0706 | -0.00922 | -0.2015 | -0.1158 | -0.2744 | 0.04526 | -0.1867 | ok |
| 8 | 0.01093 | -0.04846 | -0.01132 | -0.1762 | -0.06646 | -0.2885 | 0.03101 | -0.2 | ok |
| 12 | 0.01337 | -0.02733 | -0.002569 | -0.1767 | -0.05172 | -0.2994 | 0.01692 | -0.2115 | ok |
| 16 | 0.01532 | -0.01588 | 0.002802 | -0.1905 | -0.05612 | -0.3044 | 0.01027 | -0.2167 | ok |
| 20 | 0.01312 | -0.0122 | 0.002547 | -0.205 | -0.06905 | -0.3068 | 0.007246 | -0.2188 | ok |
| 25 | 0.006372 | -0.01409 | -0.002433 | -0.22 | -0.08402 | -0.3074 | 0.006613 | — | ok |

Waveform / impulse quality:

| Z | IG I+/(P t+) | JWL I+/(P t+) | VIPER I+/(P t+) | IG samples in t+ | IG I+ conv | IG native/python I+ |
|---|---|---|---|---|---|---|
| 2 | 0.3348 | 0.2988 | 0.3196 | 961 | yes | -1.133 |
| 3 | 0.3798 | 0.3544 | 0.3667 | 1364 | yes | -1.061 |
| 4 | 0.4058 | 0.384 | 0.3908 | 1646 | yes | -1.034 |
| 5 | 0.4197 | 0.402 | 0.4058 | 1857 | yes | -1.023 |
| 8 | 0.4395 | 0.4288 | 0.429 | 2229 | yes | -1.012 |
| 12 | 0.4559 | 0.4453 | 0.4437 | 2410 | yes | -1.009 |
| 16 | 0.4678 | 0.4556 | 0.4523 | 2369 | yes | -1.011 |
| 20 | 0.476 | 0.4643 | 0.4584 | 2337 | yes | -1.297 |
| 25 | 0.4829 | 0.4723 | — | 2342 | yes | -1.358 |

Shock-front passage (gauge arrival):

| r [m] | IG ta | JWL ta | VIPER ta | IG U_front | JWL U_front |
|---|---|---|---|---|---|
| 2 | 0.002005 | 0.001608 | 0.001904 | — | — |
| 3 | 0.004157 | 0.003556 | — | 464.8 | 513.4 |
| 3 | — | — | 0.003979 | — | — |
| 4 | — | — | 0.006365 | — | — |
| 4 | 0.006611 | 0.00587 | — | 407.6 | 432.1 |
| 5 | 0.009202 | 0.008361 | — | 385.9 | 401.5 |
| 5 | — | — | 0.008913 | — | — |
| 8 | — | — | 0.01699 | — | — |
| 8 | 0.01738 | 0.01636 | — | 367 | 375.2 |
| 12 | — | — | 0.0282 | — | — |
| 12 | 0.02865 | 0.0275 | — | 354.9 | 359 |
| 16 | — | — | 0.0396 | — | — |
| 16 | 0.04009 | 0.03886 | — | 349.5 | 352 |
| 20 | — | — | 0.0511 | — | — |
| 20 | 0.05164 | 0.05035 | — | 346.5 | 348.3 |
| 25 | — | — | 0.06553 | — | — |
| 25 | 0.06611 | 0.06477 | — | 345.5 | 346.7 |

## Resolution spread vs source-model difference

Near-domain gauges. 0.5 mm reused from Near. Statement: IG-vs-JWL difference relative to the IG dx-halving change.

| Z | IG Pmax 4→0.25 spread | last dx-halving | IG vs JWL V2 | (model)/(spread) | (model)/(last half) |
|---|---|---|---|---|---|
| 0.3 | 0.3505 | 0.1613 | 0.5906 | 1.685 | 3.661 |
| 0.6 | 0.3533 | 0.02185 | 0.5298 | 1.5 | 24.24 |
| 1.0 | 0.4532 | 0.01609 | 0.5202 | 1.148 | 32.34 |

IG Pmax vs dx:

| Z | 4 mm | 2 mm | 1 mm | 0.5 mm | 0.25 mm |
|---|---|---|---|---|---|
| 0.3 | 6.164e+06 | 5.946e+06 | 6.807e+06 | 7.883e+06 | 9.154e+06 |
| 0.6 | 2.454e+06 | 2.96e+06 | 3.386e+06 | 3.713e+06 | 3.794e+06 |
| 1.0 | 7.927e+05 | 9.099e+05 | 1.297e+06 | 1.427e+06 | 1.45e+06 |

## Hopkinson mass scaling

### Series A

| W | Z | Pmax | ta / W^(1/3) | t+ / W^(1/3) | I+ / W^(1/3) | exit |
|---|---|---|---|---|---|---|
| 0.1 | 0.3 | 6.272e+06 | 7.502e-05 | 9.425e-05 | 106.9 | yes |
| 0.1 | 0.6 | 2.818e+06 | 0.0002188 | 0.0002349 | 141.8 | yes |
| 0.1 | 1 | 1.027e+06 | 0.0005274 | 0.0006696 | 112 | yes |
| 0.1 | 2 | 1.457e+05 | 0.002027 | 0.001368 | 66.25 | yes |
| 0.1 | 4 | 3.919e+04 | 0.00664 | 0.002353 | 36.66 | yes |
| 1.0 | 0.3 | 6.228e+06 | 7.502e-05 | 9.873e-05 | 106.8 | yes |
| 1.0 | 0.6 | 2.818e+06 | 0.0002188 | 0.0002406 | 141.7 | yes |
| 1.0 | 1 | 8.675e+05 | 0.0005246 | 0.0006854 | 112.6 | yes |
| 1.0 | 2 | 1.442e+05 | 0.002028 | 0.001358 | 66.19 | yes |
| 1.0 | 4 | 3.89e+04 | 0.006642 | 0.002345 | 36.66 | yes |
| 10.0 | 0.3 | 1.462e+51 | 7.502e-05 | 9.775e-05 | 106.9 | no |
| 10.0 | 0.6 | 2.289e+35 | 0.0002169 | 0.0002389 | 141.8 | no |
| 10.0 | 1 | 2.904e+32 | 0.000528 | 0.0006666 | 112.5 | no |
| 10.0 | 2 | 2.963e+14 | 0.002031 | 0.001337 | 66.06 | no |
| 10.0 | 4 | 0 | — | — | — | no |

Collapse spread in Pmax(Z):

- Z≈0.300: n=2 Pmax rel spread=0.006971
- Z≈0.600: n=2 Pmax rel spread=0.0001384
- Z≈1.000: n=2 Pmax rel spread=0.1842
- Z≈2.000: n=2 Pmax rel spread=0.01007
- Z≈4.000: n=2 Pmax rel spread=0.007481

### Series B

| W | Z | Pmax | ta / W^(1/3) | t+ / W^(1/3) | I+ / W^(1/3) | exit |
|---|---|---|---|---|---|---|
| 0.1 | 0.3 | 5.723e+06 | 7.488e-05 | 9.697e-05 | 108.1 | yes |
| 0.1 | 0.6 | 3.837e+06 | 0.0002179 | 0.0002399 | 142.4 | yes |
| 0.1 | 1 | 1.008e+06 | 0.0005261 | 0.000715 | 110.9 | yes |
| 0.1 | 2 | 1.475e+05 | 0.002021 | 0.00134 | 66.37 | yes |
| 0.1 | 4 | 3.882e+04 | 0.006634 | 0.002326 | 36.76 | yes |
| 1.0 | 0.3 | 6.869e+06 | 7.617e-05 | 9.717e-05 | 105.4 | yes |
| 1.0 | 0.6 | 2.891e+06 | 0.0002197 | 0.0002396 | 142.6 | yes |
| 1.0 | 1 | 1.206e+06 | 0.0005252 | 0.0006297 | 111.7 | yes |
| 1.0 | 2 | 1.534e+05 | 0.002032 | 0.001304 | 66.46 | yes |
| 1.0 | 4 | 4.041e+04 | 0.00664 | 0.002343 | 36.95 | yes |
| 10.0 | 0.3 | 7.758e+06 | 7.585e-05 | 0.0001057 | 109.8 | yes |
| 10.0 | 0.6 | 4.062e+06 | 0.0002161 | 0.0001862 | 145.8 | yes |
| 10.0 | 1 | 1.223e+06 | 0.0005138 | 0.0006495 | 119.8 | yes |
| 10.0 | 2 | 1.69e+05 | 0.001975 | 0.001349 | 70.61 | yes |
| 10.0 | 4 | 4.241e+04 | 0.006528 | 0.002372 | 39.54 | yes |

Collapse spread in Pmax(Z):

- Z≈0.300: n=3 Pmax rel spread=0.2623
- Z≈0.600: n=3 Pmax rel spread=0.2884
- Z≈1.000: n=3 Pmax rel spread=0.1756
- Z≈2.000: n=3 Pmax rel spread=0.1268
- Z≈4.000: n=3 Pmax rel spread=0.08456

## Overlap (same Z, different series)

- `near_mid_ig_Z0.6`: Pmax=0.2956  ta=-0.01153  I+=0.009158
- `near_mid_jwl_Z0.6`: Pmax=0.5822  ta=—  I+=—
- `near_mid_ig_Z1.0`: Pmax=0.4073  ta=-0.02633  I+=0.06697
- `near_mid_jwl_Z1.0`: Pmax=0.5907  ta=—  I+=—
- `mid_far_ig_Z2.0`: Pmax=0.01892  ta=0.01002  I+=0.006729
- `mid_far_ig_Z5.0`: Pmax=0.03054  ta=0.003662  I+=0.005283

## P(t) overlays

- near: `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\overlays\near_Z0.3_Pt.csv`  plot: `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\overlays\near_Z0.3_Pt.png`
- near: `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\overlays\near_Z0.6_Pt.csv`  plot: `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\overlays\near_Z0.6_Pt.png`
- near: `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\overlays\near_Z1_Pt.csv`  plot: `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\overlays\near_Z1_Pt.png`
- mid: `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\overlays\mid_Z1_Pt.csv`  plot: `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\overlays\mid_Z1_Pt.png`
- mid: `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\overlays\mid_Z2_Pt.csv`  plot: `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\overlays\mid_Z2_Pt.png`
- mid: `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\overlays\mid_Z5_Pt.csv`  plot: `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\overlays\mid_Z5_Pt.png`
- far: `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\overlays\far_Z5_Pt.csv`  plot: `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\overlays\far_Z5_Pt.png`
- far: `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\overlays\far_Z12_Pt.csv`  plot: `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\overlays\far_Z12_Pt.png`
- far: `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\overlays\far_Z25_Pt.csv`  plot: `C:\Users\migun\Desktop\GGUI\_ig_plan_scratch\phase_d\overlays\far_Z25_Pt.png`

## Notes

- KB/Swisdak is hemispherical surface-burst. UFC Fig 2-7 is spherical free-air, the correct family for these 1D cases. Overlay both; do not merge labels.
- Incomplete t+/I+ means the positive phase did not recross zero before endTime. Those impulse numbers are not used as UFC/KB comparable values.
- 0.5 mm resolution cases reuse Near (R=1.2 m, same mesh). They were not rerun.
- blastFoam native impulse last-sample is not I+: it continues through the negative phase. Python trapezoidal I+ over [ta, t0] is the comparison quantity.
- VIPER Far Z=25 ΔPmax is not a usable peak (domain-edge / incomplete capture). Do not use that row for Pmax pairing.
- Series A W=10 kg is excluded from Hopkinson collapse because the run aborted.
- BF-IG Series A W=10 kg aborted at t=0.009556 s (endTime 0.02585 s).
blastFoam: Maximum number of iterations exceeded in thermoModel::T
dt collapsed to ~1e-16; max(p)~1e59; min(p)=0; min(T)=0.
Not retuned. Remaining 1 kg Far series continues independently.
