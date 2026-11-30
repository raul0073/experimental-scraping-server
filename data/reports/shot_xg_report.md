# Shot xG from WhoScored events — 2026-11-30 11:33

150,624 shots, 16,643 goals over 4 seasons and five leagues. 148,352 fitted (own goals and 1,784 penalties aside; penalties take 0.784).

## Hold-out 2526

log-loss 0.2560 against 0.3218 for the goal rate alone; mean xG 0.1010, goal rate 0.0985.

| decile | mean xG | goal rate | shots |
|---|---|---|---|
| 1 | 0.019 | 0.018 | 4350 |
| 2 | 0.028 | 0.026 | 4350 |
| 3 | 0.033 | 0.034 | 4350 |
| 4 | 0.039 | 0.037 | 4350 |
| 5 | 0.044 | 0.041 | 4350 |
| 6 | 0.051 | 0.052 | 4350 |
| 7 | 0.061 | 0.065 | 4350 |
| 8 | 0.080 | 0.078 | 4349 |
| 9 | 0.210 | 0.208 | 4349 |
| 10 | 0.444 | 0.427 | 4349 |

## Calibration to Understat (matches both cover)

| league | matches | slope | intercept | r | mean abs diff after | WhoScored short names unmapped |
|---|---|---|---|---|---|---|
| ENG-Premier League | 468 | 1.086 | +0.049 | 0.960 | 0.173 | — |
| ESP-La Liga | 481 | 1.086 | +0.039 | 0.961 | 0.174 | — |
| ITA-Serie A | 473 | 1.108 | +0.018 | 0.967 | 0.161 | — |
| GER-Bundesliga | 376 | 1.085 | +0.049 | 0.957 | 0.219 | — |
| FRA-Ligue 1 | 381 | 1.054 | +0.045 | 0.960 | 0.185 | — |

## Filled

| league | season | Understat rows | filled from WhoScored | first | last |
|---|---|---|---|---|---|
| ENG-Premier League | 2627 | 88 | 32 | 2026-11-01 | 2026-11-29 |
| ESP-La Liga | 2627 | 104 | 34 | 2026-11-01 | 2026-11-29 |
| ITA-Serie A | 2627 | 93 | 35 | 2026-11-01 | 2026-11-29 |
| GER-Bundesliga | 2627 | 70 | 29 | 2026-11-01 | 2026-11-29 |
| FRA-Ligue 1 | 2627 | 76 | 33 | 2026-08-23 | 2026-11-29 |

model: `data\models\shot_xg.json` · 178s
