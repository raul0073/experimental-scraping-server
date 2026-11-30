# Form on top of the ticket

11309 fixtures, 292 weeks, 1819..2526, four leagues. Ticket = top-4 draws at the 30% floor with the home-only 8% gap cap; form features computed before each fixture from the results on disk.

## 1. Shape: the ticket's legs by tercile of each feature

| feature | tercile | range | legs | landed | stated |
|---|---|---|---|---|---|
| d8_home | low | 0.00..2.00 | 466 | 36.3% | 31.9% |
| d8_home | mid | 3.00..3.00 | 196 | 31.6% | 32.0% |
| d8_home | high | 4.00..6.00 | 122 | 32.8% | 32.2% |
| d8_away | low | 0.00..2.00 | 486 | 35.2% | 32.0% |
| d8_away | mid | 3.00..3.00 | 179 | 33.0% | 32.0% |
| d8_away | high | 4.00..6.00 | 122 | 34.4% | 31.9% |
| d8_sum | low | 0.00..4.00 | 418 | 34.7% | 31.9% |
| d8_sum | mid | 5.00..5.00 | 155 | 38.1% | 31.9% |
| d8_sum | high | 6.00..12.00 | 210 | 31.9% | 32.2% |
| gpg8_home | low | 0.62..2.25 | 279 | 35.1% | 32.1% |
| gpg8_home | mid | 2.29..2.75 | 257 | 36.2% | 31.9% |
| gpg8_home | high | 2.88..4.38 | 248 | 32.3% | 31.8% |
| gpg8_away | low | 1.25..2.38 | 303 | 32.3% | 32.1% |
| gpg8_away | mid | 2.50..2.88 | 249 | 33.3% | 31.9% |
| gpg8_away | high | 3.00..4.88 | 235 | 38.7% | 31.8% |
| tempo | low | 1.44..2.38 | 273 | 34.1% | 32.2% |
| tempo | mid | 2.38..2.75 | 252 | 31.4% | 32.0% |
| tempo | high | 2.81..4.06 | 258 | 38.4% | 31.7% |
| drawpct_home | low | 0.00..0.23 | 211 | 37.4% | 31.6% |
| drawpct_home | mid | 0.23..0.32 | 211 | 32.7% | 31.6% |
| drawpct_home | high | 0.32..0.67 | 209 | 36.4% | 31.9% |
| drawpct_away | low | 0.00..0.23 | 213 | 34.7% | 31.7% |
| drawpct_away | mid | 0.23..0.33 | 228 | 34.2% | 31.7% |
| drawpct_away | high | 0.34..0.83 | 191 | 38.2% | 31.7% |
| ppg_home | low | 0.33..1.07 | 211 | 37.4% | 31.5% |
| ppg_home | mid | 1.07..1.26 | 210 | 36.2% | 31.8% |
| ppg_home | high | 1.27..2.71 | 210 | 32.9% | 31.8% |
| ppg_away | low | 0.25..1.16 | 211 | 37.0% | 31.8% |
| ppg_away | mid | 1.17..1.36 | 210 | 33.3% | 31.9% |
| ppg_away | high | 1.37..2.71 | 211 | 36.5% | 31.5% |
| ppg_diff | low | 0.00..0.11 | 211 | 31.8% | 32.1% |
| ppg_diff | mid | 0.12..0.26 | 209 | 39.7% | 31.6% |
| ppg_diff | high | 0.26..1.00 | 209 | 34.9% | 31.4% |
| pos_diff | low | 1.00..2.00 | 282 | 35.1% | 32.0% |
| pos_diff | mid | 3.00..4.00 | 189 | 35.4% | 31.7% |
| pos_diff | high | 5.00..12.00 | 158 | 36.1% | 31.3% |
| streak_home | low | -8.00..-2.00 | 273 | 34.8% | 31.9% |
| streak_home | mid | -1.00..1.00 | 286 | 30.8% | 32.0% |
| streak_home | high | 2.00..8.00 | 225 | 39.1% | 32.0% |
| streak_away | low | -8.00..-1.00 | 299 | 34.4% | 32.0% |
| streak_away | mid | 1.00..2.00 | 293 | 35.8% | 31.9% |
| streak_away | high | 3.00..8.00 | 195 | 32.8% | 32.0% |

## 2. Information: landed ~ logit(stated) + feature, fit <= 2223, scored after (top-8 draw pool)

| model | test log loss | standardised coefficients |
|---|---|---|
| stated only | 0.62611 | [0.069] |
| d8_home | 0.62413 | [0.082, -0.065] |
| d8_away | 0.62651 | [0.073, 0.037] |
| d8_sum | 0.62434 | [0.082, -0.025] |
| gpg8_home | 0.62481 | [0.08, 0.016] |
| gpg8_away | 0.62394 | [0.081, 0.115] |
| tempo | 0.62327 | [0.092, 0.09] |
| drawpct_home | 0.61559 | [0.144, -0.027] |
| drawpct_away | 0.61679 | [0.143, 0.061] |
| ppg_home | 0.61773 | [0.138, 0.067] |
| ppg_away | 0.62133 | [0.147, 0.114] |
| ppg_diff | 0.61556 | [0.156, 0.052] |
| pos_diff | 0.61542 | [0.154, 0.051] |
| streak_home | 0.62510 | [0.086, 0.124] |
| streak_away | 0.62603 | [0.072, 0.004] |
| all | 0.62207 | [0.203, -0.058, -0.023, -0.055, 0.013, 0.048, 0.041, 0.023, 0.136, -0.068, 0.138, 0.02, 0.029, 0.189, -0.097] |

## 3. Rules: the advisor's money

| rule | legs (all) | landed (all) | closing ROI all | median | 10th | test landed | test closing ROI | test winner ROI | test weeks 2/4 / singles |
|---|---|---|---|---|---|---|---|---|---|
| today (floor + home cap) | 788 | 34.5% | +38.7% | 1405 | 781 | 35.9% | +48.3% | +56.2% | 47 / 15 |
| skip tempo >= 3.0 | 689 | 31.9% | +12.0% | 1060 | 660 | 33.6% | +15.2% | +21.2% | 38 / 12 |
| skip tempo >= 3.25 | 749 | 33.4% | +20.0% | 1155 | 682 | 35.5% | +35.9% | +43.4% | 46 / 12 |
| need d8_sum >= 3 | 731 | 33.1% | +28.3% | 1243 | 735 | 34.5% | +41.2% | +48.9% | 44 / 11 |
| need d8_sum >= 4 | 632 | 32.6% | +13.4% | 1081 | 700 | 34.1% | +22.6% | +29.1% | 35 / 13 |
| need a draw in each last 8 | 718 | 32.7% | +21.6% | 1177 | 712 | 33.6% | +23.7% | +30.4% | 42 / 11 |
| skip ppg_diff >= 1.0 | 788 | 34.5% | +38.7% | 1376 | 783 | 35.9% | +48.3% | +56.2% | 47 / 15 |
| skip pos_diff >= 10 | 786 | 34.6% | +38.7% | 1383 | 787 | 35.9% | +48.3% | +56.2% | 47 / 15 |
| skip |streak| >= 5 either side | 671 | 34.3% | +17.7% | 1124 | 725 | 34.3% | -0.7% | +4.5% | 34 / 11 |
| rank: stated + 0.5pt per d8_sum | 788 | 33.5% | +27.1% | 1285 | 751 | 33.6% | +26.7% | +33.3% | 47 / 15 |
| rank: stated - 1pt per tempo goal | 788 | 33.8% | +24.9% | 1234 | 691 | 35.6% | +31.2% | +38.1% | 47 / 15 |
| rank: stated + 1pt per drawpct 10% | 788 | 32.9% | +19.1% | 1189 | 664 | 33.6% | +20.0% | +26.2% | 47 / 15 |
