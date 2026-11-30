# The gap inside the draw number: walk-forward test

Fit on every season before the test season, scored on the test season alone; test seasons 2122, 2223, 2324, 2425, 2526. Correction: logit(p_draw) + a + b*gap_home + c*gap_away, home/away renormalised. Dirichlet recalibration as the no-gap baseline.

## The numbers (pooled over the test seasons)

| variant | 3-way log loss | draw Brier | argmax accuracy | draw calls | draw-call precision |
|---|---|---|---|---|---|
| raw | 0.98423 | 0.18843 | 52.9% | 19 | 26.3% |
| recal | 0.98169 | 0.18841 | 52.7% | 3 | 66.7% |
| gap | 0.98479 | 0.18861 | 52.9% | 114 | 32.5% |
| recal+gap | 0.98197 | 0.18849 | 52.7% | 9 | 33.3% |

## Landed against stated by gap bucket (draws stated >= 30%, test seasons)

| variant | bucket | n | stated | landed |
|---|---|---|---|---|
| raw | <5pt | 319 | 32.2% | 37.0% |
| raw | 5-8pt | 296 | 31.1% | 25.0% |
| raw | 8-12pt | 255 | 30.7% | 29.0% |
| raw | >=12pt | 87 | 30.5% | 23.0% |
| recal | <5pt | 349 | 32.0% | 31.5% |
| recal | 5-8pt | 376 | 31.2% | 29.2% |
| recal | 8-12pt | 354 | 30.9% | 28.2% |
| recal | >=12pt | 124 | 30.5% | 28.2% |
| gap | <5pt | 487 | 32.7% | 31.8% |
| gap | 5-8pt | 350 | 31.5% | 26.9% |
| gap | 8-12pt | 327 | 31.1% | 29.1% |
| gap | >=12pt | 138 | 30.7% | 23.9% |
| recal+gap | <5pt | 430 | 32.2% | 31.6% |
| recal+gap | 5-8pt | 408 | 31.3% | 30.6% |
| recal+gap | 8-12pt | 374 | 31.0% | 28.6% |
| recal+gap | >=12pt | 139 | 30.6% | 26.6% |

## The money (advisor's rule, 60 a week, test seasons summed)

### closing prices

| selection | P&L | seasons up | worst season | weeks 2/4 | weeks singles | legs landed |
|---|---|---|---|---|---|---|
| raw + filter (today) | +1816 | 5/5 | +17 | 69 | 28 | 34.5% |
| raw, no filter | +1393 | 4/5 | -6 | 101 | 22 | 32.2% |
| recal, no filter | +754 | 3/5 | -593 | 121 | 32 | 30.6% |
| recal + filter | +998 | 4/5 | -346 | 81 | 35 | 32.7% |
| gap, no filter | +475 | 3/5 | -582 | 139 | 23 | 30.0% |
| gap + filter | +1227 | 4/5 | -195 | 109 | 28 | 31.3% |
| recal+gap, no filter | +138 | 3/5 | -822 | 141 | 23 | 29.7% |
| recal+gap + filter | +1113 | 3/5 | -563 | 103 | 25 | 31.4% |

### winner-like prices

| selection | P&L | seasons up | worst season | weeks 2/4 | weeks singles | legs landed |
|---|---|---|---|---|---|---|
| raw + filter (today) | +2225 | 5/5 | +74 | 69 | 28 | 34.5% |
| raw, no filter | +1889 | 5/5 | +93 | 101 | 22 | 32.2% |
| recal, no filter | +1314 | 4/5 | -502 | 121 | 32 | 30.6% |
| recal + filter | +1411 | 4/5 | -288 | 81 | 35 | 32.7% |
| gap, no filter | +1069 | 3/5 | -485 | 139 | 23 | 30.0% |
| gap + filter | +1753 | 4/5 | -95 | 109 | 28 | 31.3% |
| recal+gap, no filter | +717 | 3/5 | -741 | 141 | 23 | 29.7% |
| recal+gap + filter | +1606 | 3/5 | -512 | 103 | 25 | 31.4% |

## Fitted parameters per test season (a, b*gap_home, c*gap_away)

- 2122: gap [0.0978, -0.3131, -1.0814] · recal+gap [0.0433, -0.1324, -0.2624]
- 2223: gap [0.1099, -0.3402, -0.8446] · recal+gap [0.0346, -0.1079, -0.2119]
- 2324: gap [0.0539, -0.1342, -0.5043] · recal+gap [0.021, -0.0554, -0.1457]
- 2425: gap [0.0798, -0.1217, -0.5721] · recal+gap [0.0201, -0.0531, -0.1419]
- 2526: gap [0.0732, -0.0887, -0.5317] · recal+gap [0.0134, -0.0333, -0.0976]
