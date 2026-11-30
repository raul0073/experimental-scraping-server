"""Does FORM, read on top of the ticket, pick better draws? A filter test on
the walk-forward harness, eight seasons, four leagues.

THE QUESTION (user, 2026-11-30): "also take FORM into consideration." The
2026-11-20 window experiment asked whether form should REPLACE the
classifier's window and said no. This asks the other thing: with the ticket
already cut at the 30% floor and the home-only 8-point gap cap, does a form
reading on the legs that remain separate the draws that land from the ones
that don't - and if so, what rule, and what is it worth in money?

FEATURES, every one computed strictly before the fixture's date from the
Understat results the project holds (names are canonical, no mapping):
    d8_home, d8_away      draws in the side's last eight (cross-season)
    d8_sum                both together, 0..16
    gpg8_home, gpg8_away  goals a game (for + against) in the last eight
    tempo                 mean of the two
    drawpct_home/away     this season's draw share (needs 5 games)
    ppg_home, ppg_away    this season, points a game
    ppg_diff              |ppg_home - ppg_away|
    pos_diff              |table position gap| this season (needs 5 games)
    streak_home/away      unbeaten run (+n) or winless run (-n), last 8

THREE READINGS:
    1. Among the ticket's own legs (floor + cap, top four), landed against
       stated by tercile of each feature. The shape question.
    2. A logistic regression of landed on logit(stated) plus the features,
       fit on 1819..2223, scored on 2324..2526: does any feature move the
       out-of-sample log loss? The information question.
    3. Rules, scored like the strategy grid (advisor's rule, 60 a week,
       bootstrapped seasons, closing and Winner-like prices): skip legs by
       a threshold, or rank by stated draw plus a form nudge. Thresholds are
       picked on 1819..2223 and reported on 2324..2526 as well as on all
       eight. The money question.

Usage (from repo root):
    .venv\\Scripts\\python.exe scripts\\experiment_form_filter.py
Writes data/reports/experiment_form_filter.{json,md}. Changes nothing.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
from scipy.optimize import minimize

from experiment_accumulators import load_rows                         # noqa: E402
from experiment_draw_gap import advisor_week, season_paths, FLOOR, N  # noqa: E402
from services.understat.understat_service import UnderstatService     # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "data" / "reports" / "experiment_form_filter.json"
REPORT_MD = ROOT / "data" / "reports" / "experiment_form_filter.md"
CAP = 0.08
LAST = 8
TRAIN_TO = "2223"
FEATS = ["d8_home", "d8_away", "d8_sum", "gpg8_home", "gpg8_away", "tempo",
         "drawpct_home", "drawpct_away", "ppg_home", "ppg_away", "ppg_diff",
         "pos_diff", "streak_home", "streak_away"]


# ------------------------------------------------------------- features

def team_games(league, seasons):
    """Per team: chronological list of (date, season, gf, ga, home)."""
    by_team = defaultdict(list)
    for s in seasons:
        data = UnderstatService.load(league, s) or {}
        for m in data.get("matches", []):
            if m.get("home_goals") is None:
                continue
            d = str(m["date"])[:10]
            hg, ag = int(m["home_goals"]), int(m["away_goals"])
            by_team[m["home_team"]].append((d, s, hg, ag, True))
            by_team[m["away_team"]].append((d, s, ag, hg, False))
    for t in by_team:
        by_team[t].sort()
    return by_team


def side_feats(games, date, season):
    before = [g for g in games if g[0] < date]
    last = before[-LAST:]
    this = [g for g in before if g[1] == season]
    r = lambda g: "W" if g[2] > g[3] else "D" if g[2] == g[3] else "L"
    streak = 0
    for g in reversed(last):
        res = r(g)
        if streak >= 0 and res != "L":
            streak += 1
        elif streak <= 0 and res != "W":
            streak -= 1
        else:
            break
    pts = sum(3 if r(g) == "W" else 1 if r(g) == "D" else 0 for g in this)
    return {
        "d8": sum(1 for g in last if r(g) == "D") if len(last) >= 4 else np.nan,
        "gpg8": np.mean([g[2] + g[3] for g in last]) if len(last) >= 4 else np.nan,
        "drawpct": sum(1 for g in this if r(g) == "D") / len(this) if len(this) >= 5 else np.nan,
        "ppg": pts / len(this) if len(this) >= 5 else np.nan,
        "pts": pts, "gp": len(this),
        "streak": streak if len(last) >= 4 else np.nan,
    }


def table_pos(by_team, date, season):
    pts = {}
    for t, games in by_team.items():
        this = [g for g in games if g[0] < date and g[1] == season]
        if not this:
            continue
        p = sum(3 if g[2] > g[3] else 1 if g[2] == g[3] else 0 for g in this)
        gd = sum(g[2] - g[3] for g in this)
        pts[t] = (p, gd, len(this))
    order = sorted(pts, key=lambda t: (-pts[t][0], -pts[t][1], t))
    return {t: i + 1 for i, t in enumerate(order)}, pts


def attach_features(rows):
    leagues = sorted({r["league"] for r in rows})
    seasons = sorted({r["season"] for r in rows})
    prior = [f"{int(seasons[0][:2]) - 1:02d}{int(seasons[0][2:]) - 1:02d}"]
    for lg in leagues:
        by_team = team_games(lg, prior + seasons)
        pos_cache = {}
        for r in rows:
            if r["league"] != lg:
                continue
            d, s = r["date"], r["season"]
            h = side_feats(by_team.get(r["home"], []), d, s)
            a = side_feats(by_team.get(r["away"], []), d, s)
            key = (d, s)
            if key not in pos_cache:
                pos_cache[key] = table_pos(by_team, d, s)
            pos, pts = pos_cache[key]
            enough = h["gp"] >= 5 and a["gp"] >= 5
            r["f"] = {
                "d8_home": h["d8"], "d8_away": a["d8"],
                "d8_sum": h["d8"] + a["d8"],
                "gpg8_home": h["gpg8"], "gpg8_away": a["gpg8"],
                "tempo": (h["gpg8"] + a["gpg8"]) / 2,
                "drawpct_home": h["drawpct"], "drawpct_away": a["drawpct"],
                "ppg_home": h["ppg"], "ppg_away": a["ppg"],
                "ppg_diff": abs(h["ppg"] - a["ppg"]) if enough else np.nan,
                "pos_diff": abs(pos.get(r["home"], 0) - pos.get(r["away"], 0)) if enough else np.nan,
                "streak_home": h["streak"], "streak_away": a["streak"],
            }
        print(f"  features {lg}", flush=True)


# ---------------------------------------------------------------- pools

def gap_ok(r):
    p = r["p"]
    return not (p["home"] >= p["away"] and p["home"] - p["draw"] >= CAP)


def pool(week_rows, keep=None, score=None):
    """Top-4 by stated draw at the floor with the home-only cap; `keep`
    drops legs that fail a form rule; `score` re-ranks the qualified."""
    cands = [r for r in week_rows if r["p"]["draw"] >= FLOOR and gap_ok(r)]
    if keep is not None:
        cands = [r for r in cands if keep(r)]
    cands.sort(key=(score if score else (lambda r: -r["p"]["draw"])))
    out, used = [], set()
    for r in cands:
        if r["home"] in used or r["away"] in used:
            continue
        used.update((r["home"], r["away"]))
        out.append(r)
        if len(out) == N:
            break
    return out


# -------------------------------------------------------------- scoring

def legs_table(by_week, weeks, feat):
    legs = [(r["f"][feat], r["p"]["draw"], r["y"] == "draw")
            for k in weeks for r in pool(by_week[k])]
    legs = [l for l in legs if not np.isnan(l[0])]
    if len(legs) < 60:
        return None
    vals = np.array([l[0] for l in legs])
    q1, q2 = np.quantile(vals, [1 / 3, 2 / 3])
    out = []
    for name, m in (("low", vals <= q1), ("mid", (vals > q1) & (vals <= q2)), ("high", vals > q2)):
        sub = [l for l, keep in zip(legs, m) if keep]
        if sub:
            out.append({"tercile": name, "range": f"{min(l[0] for l in sub):.2f}..{max(l[0] for l in sub):.2f}",
                        "n": len(sub), "landed": round(float(np.mean([l[2] for l in sub])), 4),
                        "stated": round(float(np.mean([l[1] for l in sub])), 4)})
    return out


def logistic_test(by_week, weeks):
    """landed ~ logit(stated) [+ feature], fit on train weeks, scored on
    test weeks, over the top-8 draw pool (floor only) so the sample is
    bigger than the ticket's."""
    def wide_pool(wr):
        c = sorted([r for r in wr if r["p"]["draw"] >= FLOOR], key=lambda r: -r["p"]["draw"])
        return c[:8]
    legs = [r for k in weeks for r in wide_pool(by_week[k])]
    tr = [r for r in legs if r["season"] <= TRAIN_TO]
    te = [r for r in legs if r["season"] > TRAIN_TO]

    def fit_score(feats):
        def design(rs):
            X = [np.log(np.array([r["p"]["draw"] for r in rs]) / (1 - np.array([r["p"]["draw"] for r in rs])))]
            for f in feats:
                X.append(np.array([r["f"][f] for r in rs]))
            X = np.column_stack(X + [np.ones(len(rs))])
            y = np.array([r["y"] == "draw" for r in rs], dtype=float)
            ok = ~np.isnan(X).any(axis=1)
            return X[ok], y[ok]
        Xtr, ytr = design(tr)
        Xte, yte = design(te)
        mu, sd = Xtr[:, :-1].mean(axis=0), Xtr[:, :-1].std(axis=0) + 1e-9
        Xtr = np.column_stack([(Xtr[:, :-1] - mu) / sd, Xtr[:, -1]])
        Xte = np.column_stack([(Xte[:, :-1] - mu) / sd, Xte[:, -1]])

        def nll(w, X, y):
            z = X @ w
            return np.mean(np.log1p(np.exp(-np.abs(z))) + np.maximum(z, 0) - y * z) + 1e-3 * (w[:-1] ** 2).sum()
        w = minimize(nll, np.zeros(Xtr.shape[1]), args=(Xtr, ytr), method="BFGS").x
        return {"train_n": len(ytr), "test_n": len(yte),
                "test_logloss": round(float(nll(w, Xte, yte) - 1e-3 * (w[:-1] ** 2).sum()), 5),
                "coef_std": [round(float(x), 3) for x in w[:-1]]}
    out = {"stated only": fit_score([])}
    for f in FEATS:
        out[f] = fit_score([f])
    out["all"] = fit_score(FEATS)
    return out


def money(by_week, weeks, keep=None, score=None, rng=None):
    legs = [(r["y"] == "draw") for k in weeks for r in pool(by_week[k], keep, score)]
    n4 = sum(1 for k in weeks if len(pool(by_week[k], keep, score)) == 4)
    n3 = sum(1 for k in weeks if len(pool(by_week[k], keep, score)) == 3)
    out = {"legs": len(legs), "landed": round(float(np.mean(legs)), 4) if legs else None,
           "weeks_24": n4, "weeks_singles": n3}
    for regime in ("closing", "winner-like"):
        res = [advisor_week(pool(by_week[k], keep, score), regime) for k in weeks]
        out[regime] = season_paths(res, rng)
    return out


def main() -> int:
    rows = load_rows()
    print(f"{len(rows)} fixtures; building features ...", flush=True)
    attach_features(rows)
    by_week = defaultdict(list)
    for r in rows:
        by_week[(r["season"], r["week"])].append(r)
    weeks = [k for k in sorted(by_week) if len(by_week[k]) >= 10]
    train = [k for k in weeks if k[0] <= TRAIN_TO]
    test = [k for k in weeks if k[0] > TRAIN_TO]
    rng = np.random.default_rng(0)

    # 1. shape
    shape = {f: legs_table(by_week, weeks, f) for f in FEATS}
    # 2. information
    info = logistic_test(by_week, weeks)
    # 3. rules
    nz = lambda v: (not np.isnan(v))
    rules = {
        "today (floor + home cap)": (None, None),
        "skip tempo >= 3.0": (lambda r: not (nz(r["f"]["tempo"]) and r["f"]["tempo"] >= 3.0), None),
        "skip tempo >= 3.25": (lambda r: not (nz(r["f"]["tempo"]) and r["f"]["tempo"] >= 3.25), None),
        "need d8_sum >= 3": (lambda r: nz(r["f"]["d8_sum"]) and r["f"]["d8_sum"] >= 3, None),
        "need d8_sum >= 4": (lambda r: nz(r["f"]["d8_sum"]) and r["f"]["d8_sum"] >= 4, None),
        "need a draw in each last 8": (lambda r: nz(r["f"]["d8_sum"]) and r["f"]["d8_home"] >= 1 and r["f"]["d8_away"] >= 1, None),
        "skip ppg_diff >= 1.0": (lambda r: not (nz(r["f"]["ppg_diff"]) and r["f"]["ppg_diff"] >= 1.0), None),
        "skip pos_diff >= 10": (lambda r: not (nz(r["f"]["pos_diff"]) and r["f"]["pos_diff"] >= 10), None),
        "skip |streak| >= 5 either side": (lambda r: not (nz(r["f"]["streak_home"]) and (abs(r["f"]["streak_home"]) >= 5 or abs(r["f"]["streak_away"]) >= 5)), None),
        "rank: stated + 0.5pt per d8_sum": (None, lambda r: -(r["p"]["draw"] + 0.005 * (0 if np.isnan(r["f"]["d8_sum"]) else r["f"]["d8_sum"]))),
        "rank: stated - 1pt per tempo goal": (None, lambda r: -(r["p"]["draw"] - 0.01 * (0 if np.isnan(r["f"]["tempo"]) else r["f"]["tempo"]))),
        "rank: stated + 1pt per drawpct 10%": (None, lambda r: -(r["p"]["draw"] + 0.1 * (0 if np.isnan(r["f"]["drawpct_home"]) else (r["f"]["drawpct_home"] + r["f"]["drawpct_away"]) / 2))),
    }
    res = {}
    for name, (keep, score) in rules.items():
        res[name] = {"all": money(by_week, weeks, keep, score, rng),
                     "train": money(by_week, train, keep, score, rng),
                     "test": money(by_week, test, keep, score, rng)}
        a, t = res[name]["all"], res[name]["test"]
        print(f"  {name:36s} all: legs {a['legs']:4d} landed {a['landed']:.1%} closing {a['closing']['roi']:+.1%} "
              f"med {a['closing']['median_end']:.0f} p10 {a['closing']['p10_end']:.0f} | test: landed {t['landed']:.1%} "
              f"closing {t['closing']['roi']:+.1%} winner {t['winner-like']['roi']:+.1%} wk {t['weeks_24']}/{t['weeks_singles']}", flush=True)

    REPORT.write_text(json.dumps({"floor": FLOOR, "cap": CAP, "train_to": TRAIN_TO, "shape": shape, "information": info,
                                  "rules": res}, indent=1, default=float), encoding="utf-8")
    L = ["# Form on top of the ticket", "",
         f"{len(rows)} fixtures, {len(weeks)} weeks, 1819..2526, four leagues. Ticket = top-4 draws at the {FLOOR:.0%} floor "
         f"with the home-only {CAP:.0%} gap cap; form features computed before each fixture from the results on disk.", "",
         "## 1. Shape: the ticket's legs by tercile of each feature", "",
         "| feature | tercile | range | legs | landed | stated |", "|---|---|---|---|---|---|"]
    for f, t in shape.items():
        for b in (t or []):
            L.append(f"| {f} | {b['tercile']} | {b['range']} | {b['n']} | {b['landed']:.1%} | {b['stated']:.1%} |")
    L += ["", f"## 2. Information: landed ~ logit(stated) + feature, fit <= {TRAIN_TO}, scored after (top-8 draw pool)", "",
          "| model | test log loss | standardised coefficients |", "|---|---|---|"]
    for k, v in info.items():
        L.append(f"| {k} | {v['test_logloss']:.5f} | {v['coef_std']} |")
    L += ["", "## 3. Rules: the advisor's money", "",
          "| rule | legs (all) | landed (all) | closing ROI all | median | 10th | test landed | test closing ROI | test winner ROI | test weeks 2/4 / singles |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for name, v in res.items():
        a, t = v["all"], v["test"]
        L.append(f"| {name} | {a['legs']} | {a['landed']:.1%} | {a['closing']['roi']:+.1%} | {a['closing']['median_end']:.0f} | "
                 f"{a['closing']['p10_end']:.0f} | {t['landed']:.1%} | {t['closing']['roi']:+.1%} | {t['winner-like']['roi']:+.1%} | "
                 f"{t['weeks_24']} / {t['weeks_singles']} |")
    REPORT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main())
