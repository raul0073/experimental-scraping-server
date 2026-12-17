# Shot xG from WhoScored events — 2026-12-17 13:24

153,921 shots, 16,980 goals over 4 seasons and five leagues. 151,596 fitted (own goals and 1,822 penalties aside; penalties take 0.784).

## Hold-out 2526

log-loss 0.2560 against 0.3218 for the goal rate alone; mean xG 0.1006, goal rate 0.0985.

| decile | mean xG | goal rate | shots |
|---|---|---|---|
| 1 | 0.019 | 0.019 | 4350 |
| 2 | 0.028 | 0.025 | 4350 |
| 3 | 0.033 | 0.033 | 4350 |
| 4 | 0.039 | 0.038 | 4350 |
| 5 | 0.044 | 0.040 | 4350 |
| 6 | 0.051 | 0.052 | 4350 |
| 7 | 0.061 | 0.065 | 4350 |
| 8 | 0.080 | 0.079 | 4349 |
| 9 | 0.209 | 0.209 | 4349 |
| 10 | 0.443 | 0.426 | 4349 |

## Calibration to Understat (matches both cover)

| league | matches | slope | intercept | r | mean abs diff after | WhoScored short names unmapped |
|---|---|---|---|---|---|---|
| ENG-Premier League | 468 | 1.087 | +0.050 | 0.960 | 0.173 | — |
| ESP-La Liga | 481 | 1.088 | +0.039 | 0.961 | 0.175 | — |
| ITA-Serie A | 473 | 1.110 | +0.018 | 0.967 | 0.161 | — |
| GER-Bundesliga | 376 | 1.086 | +0.050 | 0.957 | 0.219 | — |
| FRA-Ligue 1 | 381 | 1.056 | +0.045 | 0.960 | 0.185 | — |

## Filled

| league | season | Understat rows | filled from WhoScored | first | last |
|---|---|---|---|---|---|
| ENG-Premier League | 2627 | 88 | 62 | 2026-11-01 | 2026-12-14 |
| ESP-La Liga | 2627 | 104 | 57 | 2026-11-01 | 2026-12-14 |
| ITA-Serie A | 2627 | 93 | 57 | 2026-11-01 | 2026-12-14 |
| GER-Bundesliga | 2627 | 70 | 47 | 2026-11-01 | 2026-12-13 |
| FRA-Ligue 1 | 2627 | 76 | 51 | 2026-08-23 | 2026-12-13 |

model: `data\models\shot_xg.json` · 123s
