# Shot xG from WhoScored events — 2026-12-07 11:23

152,398 shots, 16,813 goals over 4 seasons and five leagues. 150,101 fitted (own goals and 1,803 penalties aside; penalties take 0.784).

## Hold-out 2526

log-loss 0.2560 against 0.3218 for the goal rate alone; mean xG 0.1007, goal rate 0.0985.

| decile | mean xG | goal rate | shots |
|---|---|---|---|
| 1 | 0.019 | 0.018 | 4350 |
| 2 | 0.028 | 0.026 | 4350 |
| 3 | 0.033 | 0.033 | 4350 |
| 4 | 0.039 | 0.036 | 4350 |
| 5 | 0.044 | 0.041 | 4350 |
| 6 | 0.051 | 0.051 | 4350 |
| 7 | 0.061 | 0.065 | 4350 |
| 8 | 0.080 | 0.078 | 4349 |
| 9 | 0.209 | 0.209 | 4349 |
| 10 | 0.443 | 0.426 | 4349 |

## Calibration to Understat (matches both cover)

| league | matches | slope | intercept | r | mean abs diff after | WhoScored short names unmapped |
|---|---|---|---|---|---|---|
| ENG-Premier League | 468 | 1.087 | +0.049 | 0.960 | 0.173 | — |
| ESP-La Liga | 481 | 1.088 | +0.039 | 0.961 | 0.174 | — |
| ITA-Serie A | 473 | 1.110 | +0.018 | 0.967 | 0.161 | — |
| GER-Bundesliga | 376 | 1.086 | +0.049 | 0.957 | 0.219 | — |
| FRA-Ligue 1 | 381 | 1.056 | +0.045 | 0.960 | 0.185 | — |

## Filled

| league | season | Understat rows | filled from WhoScored | first | last |
|---|---|---|---|---|---|
| ENG-Premier League | 2627 | 88 | 52 | 2026-11-01 | 2026-12-06 |
| ESP-La Liga | 2627 | 104 | 46 | 2026-11-01 | 2026-12-06 |
| ITA-Serie A | 2627 | 93 | 45 | 2026-11-01 | 2026-12-06 |
| GER-Bundesliga | 2627 | 70 | 38 | 2026-11-01 | 2026-12-06 |
| FRA-Ligue 1 | 2627 | 76 | 42 | 2026-08-23 | 2026-12-06 |

model: `data\models\shot_xg.json` · 133s
