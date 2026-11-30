"""Should the gap between the favourite and the draw live INSIDE the draw
probability, instead of as a filter on the ticket?

THE QUESTION (user, 2026-11-30): the 8-point gap cap (experiment_draw_gap.py)
sits after the predictor. The predictor still says 32% for Paderborn v
Schalke at 42/32/27, the site still shows it, the fair price is still 3.15.
If the real rate for such a game is ~25%, the number itself is wrong and the
correction belongs in the number: one honest draw probability everywhere,
and the ticket needs no rule.

THE TEST, walk-forward so the answer is out of sample:
    for each test season s in 2122..2526, fit on every season before s and
    score on s alone. The correction is a shift on the draw's log-odds
        logit' = logit(p_draw) + a + b*gap_home + c*gap_away
    where gap_home = P(home) - P(draw) when the home side is the favourite
    (else 0) and gap_away likewise for an away favourite; home and away
    probabilities are renormalised in proportion. Three parameters, fitted
    by maximum likelihood on the three-way outcome.

    Baselines, so the gain is attributed honestly:
        raw        the published blend as it is
        recal      a Dirichlet recalibration of the triplet (experiment_
                   calibration.fit_dirichlet) - generic calibration, no gap
        gap        the gap correction on the raw blend
        recal+gap  the gap correction on top of the recalibration

SCORED THREE WAYS on the test seasons:
    numbers    three-way log loss, draw Brier, and landed-vs-stated by gap
               bucket (is the shape fixed?)
    calls      argmax accuracy overall; precision and count of draw calls
    money      the advisor's rule (top-4 draws >= 30%, 4 -> 2/4, 3 -> singles,
               else sit out) at closing and Winner-like prices, 60 a week:
               raw + the 8-point filter (today) against each corrected
               number with NO filter, and with the filter kept as a guard

Usage (from repo root):
    .venv\\Scripts\\python.exe scripts\\experiment_draw_gap_model.py
Writes data/reports/experiment_draw_gap_model.{json,md}. Changes nothing.
"""
import csv
import json
import sys
from collections import defaultdict
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
from scipy.optimize import minimize

from experiment_accumulators import load_rows                    # noqa: E402
from experiment_calibration import fit_dirichlet                 # noqa: E402
from experiment_strategies import WINNER, winner_price           # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "data" / "reports" / "_walk_forward_rows.csv"
REPORT = ROOT / "data" / "reports" / "experiment_draw_gap_model.json"
REPORT_MD = ROOT / "data" / "reports" / "experiment_draw_gap_model.md"
SIDES = ("home", "draw", "away")
YI = {"H": 0, "D": 1, "A": 2}
FLOOR = 0.30
CAP = 0.08
TEST_FROM = "2122"
EPS = 1e-6


# ------------------------------------------------------------------ data

def read_csv():
    rows = []
    with CSV.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            p = np.array([float(r["blend_H"]), float(r["blend_D"]), float(r["blend_A"])])
            rows.append({"season": r["season"], "y": YI[r["y"]], "p": p})
    return rows


def gaps(P):
    """gap_home, gap_away for an (n,3) array of triplets."""
    home_fav = P[:, 0] >= P[:, 2]
    fav = np.where(home_fav, P[:, 0], P[:, 2])
    g = fav - P[:, 1]
    return np.where(home_fav, g, 0.0), np.where(home_fav, 0.0, g)


# ------------------------------------------------------------ corrections

def apply_gap(P, theta):
    a, b, c = theta
    P = np.clip(P, EPS, 1 - EPS)
    gh, ga = gaps(P)
    d = P[:, 1]
    logit = np.log(d / (1 - d)) + a + b * gh + c * ga
    d2 = 1 / (1 + np.exp(-logit))
    rest = 1 - d2
    scale = rest / np.maximum(P[:, 0] + P[:, 2], EPS)
    Q = np.column_stack([P[:, 0] * scale, d2, P[:, 2] * scale])
    return Q / Q.sum(axis=1, keepdims=True)


def fit_gap(P, y):
    def nll(theta):
        Q = np.clip(apply_gap(P, theta), EPS, 1)
        return -np.log(Q[np.arange(len(y)), y]).mean()
    res = minimize(nll, x0=np.zeros(3), method="Nelder-Mead",
                   options={"xatol": 1e-6, "fatol": 1e-9, "maxiter": 4000})
    return res.x


def apply_dirichlet(P, W):
    """experiment_calibration's fitted map (fit_dirichlet returns the
    callable first); kept as a name so the call sites read the same."""
    return W(P)


# ---------------------------------------------------------------- scoring

def logloss(Q, y):
    return float(-np.log(np.clip(Q[np.arange(len(y)), y], EPS, 1)).mean())


def draw_brier(Q, y):
    return float(((Q[:, 1] - (y == 1)) ** 2).mean())


def by_gap_bucket(Q, y):
    gh, ga = gaps(Q)
    g = gh + ga
    out = {}
    for name, lo, hi in (("<5pt", 0, 0.05), ("5-8pt", 0.05, 0.08), ("8-12pt", 0.08, 0.12), (">=12pt", 0.12, 9)):
        m = (g >= lo) & (g < hi) & (Q[:, 1] >= FLOOR)
        if m.sum():
            out[name] = {"n": int(m.sum()), "stated": round(float(Q[m, 1].mean()), 4),
                         "landed": round(float((y[m] == 1).mean()), 4)}
    return out


def calls(Q, y):
    am = Q.argmax(axis=1)
    d = am == 1
    return {"accuracy": round(float((am == y).mean()), 4),
            "draw_calls": int(d.sum()),
            "draw_call_precision": round(float((y[d] == 1).mean()), 4) if d.sum() else None,
            "draws_in_zone_31": int((Q[:, 1] >= 0.31).sum())}


# ------------------------------------------------------------------ money

def pool(week_rows, pkey, cap):
    cands = sorted(week_rows, key=lambda r: -r[pkey][1])
    out, used = [], set()
    for r in cands:
        P = r[pkey]
        if P[1] < FLOOR:
            continue
        if cap is not None and max(P[0], P[2]) - P[1] >= cap:
            continue
        if r["home"] in used or r["away"] in used:
            continue
        used.update((r["home"], r["away"]))
        out.append(r)
        if len(out) == 4:
            break
    return out


def settle(hits, k, prices):
    lines = list(combinations(range(len(hits)), k))
    ret = sum(float(np.prod([prices[i] for i in c])) for c in lines if all(hits[i] for i in c))
    return len(lines), ret


def week_pnl(picks, regime):
    if len(picks) < 3:
        return None, 0, 0
    hits, prices = [], []
    for r in picks:
        o = r["o"]["draw"]
        inv = sum(1 / v for v in r["o"].values())
        prices.append(o if regime == "closing" else winner_price(o, "draw", (1 / o) / inv))
        hits.append(r["y"] == 1)
    lines, ret = settle(hits, 2 if len(picks) == 4 else 1, prices)
    unit = 60.0 / lines
    return ret * unit - lines * unit, int(len(picks) == 4), int(len(picks) == 3)


def money(by_week, weeks, pkey, cap, regime):
    pnl = 0.0
    n4 = n3 = 0
    legs = hits = 0
    for key in weeks:
        picks = pool(by_week[key], pkey, cap)
        p, a, b = week_pnl(picks, regime)
        if p is None:
            continue
        pnl += p
        n4 += a
        n3 += b
        legs += len(picks)
        hits += sum(1 for r in picks if r["y"] == 1)
    return {"pnl": round(pnl, 0), "weeks_24": n4, "weeks_singles": n3,
            "legs": legs, "legs_landed": round(hits / legs, 4) if legs else None}


# ------------------------------------------------------------------- main

def main() -> int:
    allrows = read_csv()
    seasons = sorted({r["season"] for r in allrows})
    tests = [s for s in seasons if s >= TEST_FROM]
    print(f"{len(allrows)} rows, seasons {seasons[0]}..{seasons[-1]}, test {tests}", flush=True)

    odds_rows = load_rows()
    for r in odds_rows:
        r["P_raw"] = np.array([r["p"][s] for s in SIDES])
        r["y"] = SIDES.index(r["y"])      # load_rows carries the side name

    fits = {}
    per_season = []
    for s in tests:
        tr = [r for r in allrows if r["season"] < s]
        te = [r for r in allrows if r["season"] == s]
        Ptr = np.array([r["p"] for r in tr]); ytr = np.array([r["y"] for r in tr])
        Pte = np.array([r["p"] for r in te]); yte = np.array([r["y"] for r in te])
        theta = fit_gap(Ptr, ytr)
        W, _ = fit_dirichlet(Ptr, ytr)
        Rtr = apply_dirichlet(Ptr, W)
        theta2 = fit_gap(Rtr, ytr)
        fits[s] = {"gap": [round(float(x), 4) for x in theta],
                   "recal+gap": [round(float(x), 4) for x in theta2]}
        variants = {
            "raw": Pte,
            "recal": apply_dirichlet(Pte, W),
            "gap": apply_gap(Pte, theta),
            "recal+gap": apply_gap(apply_dirichlet(Pte, W), theta2),
        }
        entry = {"season": s, "n": len(te), "fit": fits[s]}
        for name, Q in variants.items():
            entry[name] = {"logloss": round(logloss(Q, yte), 5), "draw_brier": round(draw_brier(Q, yte), 5),
                           "calls": calls(Q, yte), "buckets": by_gap_bucket(Q, yte)}
        # money on the odds-joined rows of this season
        srows = [r for r in odds_rows if r["season"] == s]
        for r in srows:
            P = r["P_raw"][None, :]
            r["P_recal"] = apply_dirichlet(P, W)[0]
            r["P_gap"] = apply_gap(P, theta)[0]
            r["P_recal+gap"] = apply_gap(apply_dirichlet(P, W), theta2)[0]
        by_week = defaultdict(list)
        for r in srows:
            by_week[(r["season"], r["week"])].append(r)
        weeks = [k for k in sorted(by_week) if len(by_week[k]) >= 10]
        entry["money"] = {}
        for regime in ("closing", "winner-like"):
            m = {"raw + filter (today)": money(by_week, weeks, "P_raw", CAP, regime),
                 "raw, no filter": money(by_week, weeks, "P_raw", None, regime)}
            for name in ("recal", "gap", "recal+gap"):
                m[f"{name}, no filter"] = money(by_week, weeks, f"P_{name}", None, regime)
                m[f"{name} + filter"] = money(by_week, weeks, f"P_{name}", CAP, regime)
            entry["money"][regime] = m
        per_season.append(entry)
        print(f"  {s}: theta={fits[s]['gap']} logloss raw {entry['raw']['logloss']:.5f} recal {entry['recal']['logloss']:.5f} "
              f"gap {entry['gap']['logloss']:.5f} recal+gap {entry['recal+gap']['logloss']:.5f} | "
              f"closing P&L today {entry['money']['closing']['raw + filter (today)']['pnl']:+.0f} "
              f"gap-no-filter {entry['money']['closing']['gap, no filter']['pnl']:+.0f} "
              f"gap+filter {entry['money']['closing']['gap + filter']['pnl']:+.0f}", flush=True)

    # pooled over the test seasons
    def pooled(name, key):
        return round(float(np.mean([e[name][key] for e in per_season])), 5)
    summary = {}
    for name in ("raw", "recal", "gap", "recal+gap"):
        n = sum(e["n"] for e in per_season)
        acc = sum(e[name]["calls"]["accuracy"] * e["n"] for e in per_season) / n
        dc = sum(e[name]["calls"]["draw_calls"] for e in per_season)
        dprec = (sum((e[name]["calls"]["draw_call_precision"] or 0) * e[name]["calls"]["draw_calls"] for e in per_season) / dc) if dc else None
        buckets = defaultdict(lambda: [0, 0.0, 0.0])
        for e in per_season:
            for b, v in e[name]["buckets"].items():
                buckets[b][0] += v["n"]; buckets[b][1] += v["stated"] * v["n"]; buckets[b][2] += v["landed"] * v["n"]
        summary[name] = {
            "logloss": pooled(name, "logloss"), "draw_brier": pooled(name, "draw_brier"),
            "accuracy": round(acc, 4), "draw_calls": dc, "draw_call_precision": round(dprec, 4) if dprec else None,
            "buckets": {b: {"n": v[0], "stated": round(v[1] / v[0], 4), "landed": round(v[2] / v[0], 4)} for b, v in buckets.items()},
        }
    money_sum = {}
    for regime in ("closing", "winner-like"):
        money_sum[regime] = {}
        for k in per_season[0]["money"][regime]:
            money_sum[regime][k] = {
                "pnl": sum(e["money"][regime][k]["pnl"] for e in per_season),
                "seasons_up": sum(1 for e in per_season if e["money"][regime][k]["pnl"] > 0),
                "worst": min(e["money"][regime][k]["pnl"] for e in per_season),
                "weeks_24": sum(e["money"][regime][k]["weeks_24"] for e in per_season),
                "weeks_singles": sum(e["money"][regime][k]["weeks_singles"] for e in per_season),
                "legs_landed": round(float(np.mean([e["money"][regime][k]["legs_landed"] or 0 for e in per_season])), 4),
            }

    REPORT.write_text(json.dumps({"test_seasons": tests, "floor": FLOOR, "cap": CAP, "winner_assumption": WINNER,
                                  "summary": summary, "money": money_sum, "per_season": per_season},
                                 indent=1, default=float), encoding="utf-8")
    L = ["# The gap inside the draw number: walk-forward test", "",
         f"Fit on every season before the test season, scored on the test season alone; test seasons {', '.join(tests)}. "
         f"Correction: logit(p_draw) + a + b*gap_home + c*gap_away, home/away renormalised. "
         "Dirichlet recalibration as the no-gap baseline.", "",
         "## The numbers (pooled over the test seasons)", "",
         "| variant | 3-way log loss | draw Brier | argmax accuracy | draw calls | draw-call precision |", "|---|---|---|---|---|---|"]
    for name, v in summary.items():
        L.append(f"| {name} | {v['logloss']:.5f} | {v['draw_brier']:.5f} | {v['accuracy']:.1%} | {v['draw_calls']} | "
                 f"{(v['draw_call_precision'] or 0):.1%} |")
    L += ["", "## Landed against stated by gap bucket (draws stated >= 30%, test seasons)", "",
          "| variant | bucket | n | stated | landed |", "|---|---|---|---|---|"]
    for name, v in summary.items():
        for b, bv in v["buckets"].items():
            L.append(f"| {name} | {b} | {bv['n']} | {bv['stated']:.1%} | {bv['landed']:.1%} |")
    L += ["", "## The money (advisor's rule, 60 a week, test seasons summed)", ""]
    for regime, m in money_sum.items():
        L += [f"### {regime} prices", "", "| selection | P&L | seasons up | worst season | weeks 2/4 | weeks singles | legs landed |",
              "|---|---|---|---|---|---|---|"]
        for k, v in m.items():
            L.append(f"| {k} | {v['pnl']:+.0f} | {v['seasons_up']}/{len(tests)} | {v['worst']:+.0f} | {v['weeks_24']} | {v['weeks_singles']} | {v['legs_landed']:.1%} |")
        L.append("")
    L += ["## Fitted parameters per test season (a, b*gap_home, c*gap_away)", ""]
    for s, f in fits.items():
        L.append(f"- {s}: gap {f['gap']} · recal+gap {f['recal+gap']}")
    REPORT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main())
