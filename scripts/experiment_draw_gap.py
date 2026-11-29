"""Does the gap between the favourite and the draw carry information the
stated draw probability misses? And if so, what rule should the ticket apply?

THE QUESTION (user, 2026-11-29): Paderborn v Schalke went on the draw ticket
at 32% while the home side stood at 42%. "Look at the gap between the X and
the 1 — we still went X."

THE FIRST LOOK (902 top-four draw legs at the 30% floor, 1819..2526):
    gap fav-draw   legs   landed   stated   ROI@closing
    < 2pt           133    33.1%    33.5%      +7.6%
    2-5pt           308    38.0%    32.2%     +23.5%
    5-10pt          373    28.7%    31.2%      -5.2%
    >= 10pt          88    25.0%    30.8%     -17.7%
The model's draw number is honest on average and wrong by shape: close games
draw MORE than it says, lopsided games LESS. That is a selection rule waiting
to be written, so this script writes the candidates and scores them the way
the strategy grid did — the advisor's rule (four qualifying draws play שיטה
2/4, three play singles, fewer sit out) over 34-week seasons from a 1,000
bankroll, at closing prices and at the Winner-like assumption.

RULES TRIED, all on the 30% floor, top four by P(draw), no team twice:
    gap cap      a leg whose favourite leads the draw by >= cap is skipped
                 (cap in none / .12 / .10 / .08 / .06 / .05)
    gap rank     rank by P(draw) - lambda x gap instead of P(draw) alone
                 (lambda in .25 / .5 / 1.0), same floor, no cap

Usage (from repo root):
    .venv\\Scripts\\python.exe scripts\\experiment_draw_gap.py
Writes data/reports/experiment_draw_gap.{json,md}. Changes nothing.
"""
import json
import sys
from collections import defaultdict
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np

from experiment_accumulators import load_rows   # noqa: E402
from experiment_strategies import (BANKROLL, BOOTS, SEASON_WEEKS,   # noqa: E402
                                   WINNER, winner_price)

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "data" / "reports" / "experiment_draw_gap.json"
REPORT_MD = ROOT / "data" / "reports" / "experiment_draw_gap.md"
FLOOR = 0.30
N = 4


def gap_of(r):
    p = r["p"]
    return max(p["home"], p["away"]) - p["draw"]


def pool(week_rows, cap=None, lam=0.0):
    score = (lambda r: r["p"]["draw"] - lam * gap_of(r))
    cands = sorted(week_rows, key=lambda r: -score(r))
    out, used = [], set()
    for r in cands:
        if r["p"]["draw"] < FLOOR:
            continue
        if cap is not None and gap_of(r) >= cap:
            continue
        if r["home"] in used or r["away"] in used:
            continue
        used.update((r["home"], r["away"]))
        out.append(r)
        if len(out) == N:
            break
    return out


def settle(legs, k, prices):
    lines = list(combinations(range(len(legs)), k))
    ret = 0.0
    for c in lines:
        if all(legs[i] for i in c):
            ret += float(np.prod([prices[i] for i in c]))
    return len(lines), ret


def advisor_week(picks, regime):
    """The advisor's rule: 4 -> 2/4, 3 -> singles, else sit out. Returns
    (lines, units back) at one unit a line, or None."""
    if len(picks) < 3:
        return None
    hits, prices = [], []
    for r in picks:
        o = r["o"]["draw"]
        inv = sum(1 / v for v in r["o"].values())
        prices.append(o if regime == "closing" else winner_price(o, "draw", (1 / o) / inv))
        hits.append(r["y"] == "draw")
    return settle(hits, 2 if len(picks) == 4 else 1, prices)


def season_paths(results, rng):
    pnl = []
    for r in results:
        if r is None:
            pnl.append(0.0)
            continue
        lines, ret = r
        unit = 60.0 / lines
        pnl.append(ret * unit - lines * unit)
    pnl = np.array(pnl)
    idx = rng.integers(0, len(pnl), size=(BOOTS, SEASON_WEEKS))
    boot = BANKROLL + pnl[idx].cumsum(axis=1)
    busted = (boot <= 0).any(axis=1)
    end = np.where(busted, 0.0, boot[:, -1])
    staked = sum(60.0 for r in results if r)
    returned = sum(r[1] * (60.0 / r[0]) for r in results if r)
    return {
        "roi": round(returned / staked - 1, 4) if staked else None,
        "weeks_bet": int(sum(1 for r in results if r)),
        "weeks_profit": round(float(np.mean([x > 0 for x in pnl])), 4),
        "median_end": round(float(np.median(end)), 0),
        "p10_end": round(float(np.percentile(end, 10)), 0),
        "p90_end": round(float(np.percentile(end, 90)), 0),
        "p_season_up": round(float((end > BANKROLL).mean()), 4),
        "p_bust": round(float(busted.mean()), 4),
    }


def main() -> int:
    rows = load_rows()
    by_week = defaultdict(list)
    for r in rows:
        by_week[(r["season"], r["week"])].append(r)
    weeks = [k for k in sorted(by_week) if len(by_week[k]) >= 10]
    rng = np.random.default_rng(0)

    rules = [("no gap rule (today)", None, 0.0)]
    rules += [(f"gap cap {c:.2f}", c, 0.0) for c in (0.12, 0.10, 0.08, 0.06, 0.05)]
    rules += [(f"rank p(draw) - {l} x gap", None, l) for l in (0.25, 0.5, 1.0)]
    rules += [(f"gap cap {c:.2f} + rank -{l} x gap", c, l) for c in (0.10, 0.08) for l in (0.5,)]

    out = []
    for name, cap, lam in rules:
        legs = []
        for key in weeks:
            for r in pool(by_week[key], cap, lam):
                legs.append((r["p"]["draw"], r["y"] == "draw", gap_of(r)))
        legs_n = len(legs)
        landed = sum(1 for _, h, _ in legs if h) / legs_n if legs_n else None
        stated = sum(p for p, _, _ in legs) / legs_n if legs_n else None
        four = sum(1 for key in weeks if len(pool(by_week[key], cap, lam)) == 4)
        three = sum(1 for key in weeks if len(pool(by_week[key], cap, lam)) == 3)
        entry = {"rule": name, "cap": cap, "lambda": lam, "legs": legs_n,
                 "landed": round(landed, 4), "stated": round(stated, 4),
                 "weeks_four": four, "weeks_three": three,
                 "mean_gap": round(float(np.mean([g for _, _, g in legs])), 4)}
        for regime in ("closing", "winner-like"):
            res = [advisor_week(pool(by_week[key], cap, lam), regime) for key in weeks]
            entry[regime] = season_paths(res, rng)
        out.append(entry)
        print(f"{name:34s} legs {legs_n:4d} landed {landed:.1%} stated {stated:.1%} "
              f"| closing ROI {entry['closing']['roi']:+.1%} med {entry['closing']['median_end']:.0f} "
              f"p10 {entry['closing']['p10_end']:.0f} | winner ROI {entry['winner-like']['roi']:+.1%} "
              f"med {entry['winner-like']['median_end']:.0f} p10 {entry['winner-like']['p10_end']:.0f} "
              f"up {entry['winner-like']['p_season_up']:.0%} | weeks 4/3: {four}/{three}", flush=True)

    REPORT.write_text(json.dumps({"floor": FLOOR, "n": N, "winner_assumption": WINNER, "rules": out},
                                 indent=1), encoding="utf-8")
    L = ["# The gap between the favourite and the draw", "",
         f"{len(rows)} fixtures, {len(weeks)} weeks, 1819..2526, walk-forward. Top-{N} draws at the "
         f"{FLOOR:.0%} floor, the advisor's rule (4 -> שיטה 2/4, 3 -> singles, fewer sit out), 60 a week, "
         f"{SEASON_WEEKS}-week seasons bootstrapped {BOOTS} times from a {BANKROLL:.0f} bankroll.", "",
         "| rule | legs | landed | stated | weeks 4 / 3 | closing ROI | median | 10th | winner ROI | median | 10th | season up |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for e in out:
        c, w = e["closing"], e["winner-like"]
        L.append(f"| {e['rule']} | {e['legs']} | {e['landed']:.1%} | {e['stated']:.1%} | {e['weeks_four']} / {e['weeks_three']} | "
                 f"{c['roi']:+.1%} | {c['median_end']:.0f} | {c['p10_end']:.0f} | {w['roi']:+.1%} | {w['median_end']:.0f} | "
                 f"{w['p10_end']:.0f} | {w['p_season_up']:.0%} |")
    REPORT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"-> {REPORT_MD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
