from __future__ import annotations
import json
import logging
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from services.fbref.fixtures.fixtures_service import FixturesService
from services.predictions.draw_model import DrawModel
from services.predictions.form_model import FormModel
from services.predictions.probability_service import (
    call_outcome,
    in_draw_zone,
    modal_scores_by_outcome,
    outcome_probs,
    top_scorelines,
    unified_probs,
)
from services.zones.match_prediction_service import MatchPredictionService
from services.zones.zones_engine import ZonesEngine

log = logging.getLogger(__name__)

PARAMS_PATH = Path("data/config/model_params.json")

# ---- THE PUBLISHED TRIPLET IS THE BLEND OF TWO ARMS ----------------------
#
# Two models price every fixture: the shipped chance-quality model (form
# xG -> scoreline grid -> Poisson triplet, draw from the classifier) and the
# process-Elo arm (thirteen seasons of Understat xG, same classifier for its
# draw). The published triplet is their plain average.
#
# HISTORY, because the record carries both versions. From 2026-09-20 to
# 2026-11-09 the code shipped a LAYER: the average for the home:away ratio,
# then P(draw) handed to the Elo arm's classifier, on a 1,714-fixture
# single-season test that said the Elo arm ranked draws best. The
# 2026-09-23 walk-forward over eight seasons (11,311 fixtures, every fold
# fitted only on earlier seasons) reversed that:
#
#   arm      triplet log-loss   draws found at top 10%
#   ship         0.9842              30.9%
#   blend        0.9843              31.6%
#   layer        0.9850              30.1%     <- what shipped
#
# The layer imports the classifier's draw ORDER, which is worse than the
# blend's, and it loses on the triplet too. Ship and blend are a coin flip
# on log loss; blend ranks draws best at the cutoff the product uses, so it
# ships. The verdict was written on 2026-09-23 (progress.md, "WALK-FORWARD
# VERDICT") and the code switched on 2026-11-09. Rows recorded in between
# stand as recorded — the ledger is never rewritten.
#
# DRAW LEVEL, measured so nobody hand-tunes it. On the same 11,311 frozen
# rows blend says 25.0% draw against 25.4% actual, and a multiplicative
# draw correction fitted leave-one-season-out comes out at 1.00-1.02 and
# never improves the held-out season. No correction is applied. The live
# 26/27 record shows draws stated above their frequency; that gap is being
# measured on the record page, not patched here.
ELO_PARAMS_PATH = Path("data/config/elo_params.json")
ELO_TABLE_DIR = Path("data/web/team")


def _elo_slug(league: str) -> str:
    return league.lower().replace(" ", "-")


SEASON = "2627"
HISTORY_SEASONS = ["2526", "2627"]
# zones blend both seasons' shot data through the rolling decayed window —
# current form flows in from day one, last season ages out naturally
ZONES_SOURCE_SEASON = ["2526", "2627"]

# draws pool ALL leagues (user decision 2026-08-08: backtest showed 12 vs 10
# money-back weeks and the only 4/4 came from the wide pool — p^4 economics)
DRAW_LEAGUES = ["ENG-Premier League", "ITA-Serie A", "ESP-La Liga",
                "GER-Bundesliga", "FRA-Ligue 1"]
HOME_LEAGUES = ["ENG-Premier League", "FRA-Ligue 1"]
AWAY_LEAGUES = DRAW_LEAGUES  # away favorites pool wide; GOLD tier is side-agnostic
N_DRAWS, N_HOME, N_AWAY = 4, 3, 3

# ticket window: leagues' rounds don't align and calendar weeks lie (rounds
# drift Fri-Mon / Fri-Sat / midweek). A window is the next CLUSTER of match
# days — consecutive dates with no gap of 2+ empty days — capped defensively.
WINDOW_GAP_DAYS = 2   # a gap this big ends the cluster
WINDOW_MAX_DAYS = 6   # safety cap on cluster length


class PredictionService:
    """Generates the weekly product: outcome probabilities for upcoming
    fixtures, plus the top-4 draw picks (EPL+Serie A) and top-3 home-win
    picks (EPL+Ligue 1)."""

    def __init__(self):
        self.params = json.loads(PARAMS_PATH.read_text(encoding="utf-8"))
        self.draw_model = DrawModel.load()
        self._zone_cache: Dict[str, Optional[Dict]] = {}
        self._matchup = MatchPredictionService()
        blend_path = Path("data/config/zone_blend.json")
        self.zone_blend = (json.loads(blend_path.read_text(encoding="utf-8"))
                           if blend_path.exists() else None)

    # ------------------------------------------------ fixtures

    def unplayed_fixtures(self, league: str) -> List[Dict]:
        fx = FixturesService.load(league, SEASON)
        if not fx:
            return []
        return [m for m in fx["matches"]
                if not m["played"] and isinstance(m["week"], int) and m["date"]]

    def fixtures_in(self, league: str, lo: str, hi: str) -> List[Dict]:
        """Every fixture in a date span, PLAYED ONES TOO.

        unplayed_fixtures is right for choosing a round and wrong for showing
        one: a round half-finished is still that round, and silently dropping
        its results is what let the dashboard re-pick mid-gameweek."""
        fx = FixturesService.load(league, SEASON)
        if not fx:
            return []
        return [m for m in fx["matches"]
                if isinstance(m.get("week"), int) and m.get("date")
                and lo <= m["date"] <= hi]

    # ------------------------------------------------ zones (the "why")

    def _elo_for(self, league: str):
        """(params, {team: {attack, defence}}) for the Elo arm, or None.

        A league with no fitted Elo simply falls back to the shipped
        triplet — the layer is an improvement, not a dependency, and a
        missing artifact must never stop the round being priced."""
        if not hasattr(self, "_elo_cache"):
            self._elo_cache: Dict[str, Any] = {}
        if league in self._elo_cache:
            return self._elo_cache[league]
        got = None
        try:
            params = json.loads(
                ELO_PARAMS_PATH.read_text(encoding="utf-8"))[league]
            table = json.loads(
                (ELO_TABLE_DIR / _elo_slug(league) / "elo.json")
                .read_text(encoding="utf-8"))["table"]
            ratings = {r["team"]: r for r in table if r.get("current")}
            got = (params, ratings) if ratings else None
        except Exception as e:                       # noqa: BLE001
            log.warning("Elo arm unavailable for %s: %s", league, e)
        self._elo_cache[league] = got
        return got

    def _zones_for(self, league: str) -> Optional[Dict]:
        if league not in self._zone_cache:
            try:
                self._zone_cache[league] = ZonesEngine(
                    league, ZONES_SOURCE_SEASON).build(persist=False)["teams"]
            except Exception as e:
                log.warning("zones unavailable for %s: %s", league, e)
                self._zone_cache[league] = None
        return self._zone_cache[league]

    def _why(self, league: str, home: str, away: str) -> Optional[Dict[str, str]]:
        zones = self._zones_for(league)
        if not zones or home not in zones or away not in zones:
            return None
        result = self._matchup.predict(home, zones[home], away, zones[away])
        return result["matchups"]

    # ------------------------------------------------ prediction

    def predict_fixtures(self, league: str, fixtures: List[Dict]) -> List[Dict[str, Any]]:
        if not fixtures:
            return []
        boosts = self.params["leagues"][league]
        rho = self.params["rho"]
        fm = FormModel(league, HISTORY_SEASONS)

        out = []
        for m in fixtures:
            date = m["date"] or "9999-12-31"
            ratings = fm.ratings_before(date)
            lam_h, lam_a, low_conf = fm.lambdas(
                ratings, m["home_team"], m["away_team"],
                boosts["home_boost"], boosts["away_boost"])

            # calibrated zone-matchup blend. channels mode (Experiment A,
            # 2026-09-15) keeps the 9-zone STRUCTURE as four fitted channel
            # gammas — gated on frozen 25/26 full-stack (beats the scalar on
            # log-loss/acc/GOLD, draws top-4 equal); legacy scalar kept as
            # fallback for old configs.
            if self.zone_blend:
                zones = self._zones_for(league)
                if zones and self.zone_blend.get("mode") == "channels":
                    from services.zones.zones_engine import channel_boosts
                    b = channel_boosts(zones, m["home_team"], m["away_team"],
                                       self.zone_blend)
                    if b:
                        lam_h *= b[0]
                        lam_a *= b[1]
                elif zones and self.zone_blend.get("gamma"):
                    # (math is imported at module level — a local `import
                    # math` here made the name function-local and shadowed
                    # it for every other branch)
                    from services.zones.zones_engine import zone_advantage
                    adv = zone_advantage(zones, m["home_team"], m["away_team"])
                    if adv:
                        g = self.zone_blend["gamma"]
                        mu, sd = self.zone_blend["adv_mean"], self.zone_blend["adv_std"] or 1.0
                        lam_h *= math.exp(g * (adv[0] - mu) / sd)
                        lam_a *= math.exp(g * (adv[1] - mu) / sd)

            probs = outcome_probs(lam_h, lam_a, rho)

            p_draw_clf = None
            draw_drivers = None
            roll = ctx = None
            if self.draw_model:
                roll = DrawModel.rolling_stats(fm.matches, date)
                if m["home_team"] in roll and m["away_team"] in roll:
                    from services.understat.understat_service import UnderstatService
                    season_matches = (UnderstatService.load(league, SEASON) or {}).get("matches", [])
                    ctx = DrawModel.season_context(season_matches, date,
                                                  m["home_team"], m["away_team"])
                    feats = DrawModel.fixture_features(
                        lam_h, lam_a, rho,
                        roll[m["home_team"]], roll[m["away_team"]], ctx)
                    p_draw_clf = round(self.draw_model.predict(feats), 4)
                    draw_drivers = self.draw_model.explain(feats)
                else:
                    roll = None

            probs_ship = unified_probs(probs, p_draw_clf)

            # ---- the Elo arm, and the layer it makes (see the note by
            # ELO_PARAMS_PATH for what was measured and on how many rows)
            probs_elo = None
            elo = self._elo_for(league)
            if elo and roll is not None and ctx is not None and not low_conf:
                ep, ratings = elo
                rh = ratings.get(m["home_team"])
                ra = ratings.get(m["away_team"])
                if rh and ra:
                    elh = math.exp(rh["attack"] - ra["defence"]
                                   + ep["home_adv"]) * ep["conv"]
                    ela = math.exp(ra["attack"] - rh["defence"]) * ep["conv"]
                    p_draw_elo = round(self.draw_model.predict(
                        DrawModel.fixture_features(
                            elh, ela, ep["rho"],
                            roll[m["home_team"]], roll[m["away_team"]], ctx)), 4)
                    probs_elo = unified_probs(
                        outcome_probs(elh, ela, ep["rho"]), p_draw_elo)

            if probs_elo:
                # THE BLEND: average the two triplets, nothing else. The
                # layer that used to follow — `unified_probs(mix,
                # probs_elo["draw"])`, handing P(draw) to the Elo arm's
                # classifier — was dropped on the 2026-09-23 walk-forward
                # verdict (11,311 fixtures: layer 0.9850 against blend
                # 0.9843 on the triplet, and 30.1% against 31.6% at ranking
                # draws). The code kept shipping it until 2026-11-09; rows
                # recorded before that date stand as recorded.
                mix = {k: (probs_ship[k] + probs_elo[k]) / 2
                       for k in ("home", "draw", "away")}
                tot = sum(mix.values()) or 1.0
                probs_unified = {k: round(v / tot, 4) for k, v in mix.items()}
            else:
                probs_unified = probs_ship
            p_max = max(probs_unified.values())
            tier = "gold" if p_max >= 0.55 else "silver" if p_max >= 0.45 else "flip"
            out.append({
                "tier": tier,
                "league": league,
                "season": SEASON,
                "week": m["week"],
                "kickoff": m["date"],
                "home": m["home_team"],
                "away": m["away_team"],
                "xg": {m["home_team"]: round(lam_h, 2), m["away_team"]: round(lam_a, 2)},
                # official triplet: the plain average of the two arms (since
                # 2026-11-09; the Elo-arm draw layer before that). The draw
                # ticket ranks on this field's draw.
                "probabilities": probs_unified,
                # both arms kept so a fixture can be audited after the fact —
                # "why did it say that" needs the inputs, not just the output
                "probabilities_ship": probs_ship,
                "probabilities_elo": probs_elo,
                # the model's stated call: the most likely outcome (user
                # decision 2026-11-25). in_draw_zone keeps the old ceiling
                # rule visible to the draw boards without steering the call.
                "call": call_outcome(probs_unified),
                "in_draw_zone": in_draw_zone(probs_unified),
                "probabilities_poisson": probs,
                "p_draw_classifier": p_draw_clf,
                "draw_drivers": draw_drivers,
                "top_scorelines": top_scorelines(lam_h, lam_a, rho),
                "modal_scores": modal_scores_by_outcome(lam_h, lam_a, rho),
                "confidence": "low" if low_conf else "normal",
                "why": self._why(league, m["home_team"], m["away_team"]),
            })
        return out

    # ------------------------------------------------ picks

    @staticmethod
    def _last_bet_end() -> Optional[str]:
        """Latest kickoff across every committed bet (picks, slip legs, gold
        singles). The next betting window may only contain fixtures AFTER
        this date — the user's rule: the next bet is the NEXT round, never a
        re-suggestion while the current round's games are still playing."""
        import json as _json
        latest = None
        for path, extract in (
                (Path("data/ledger/picks.jsonl"), lambda r: [r.get("kickoff")]),
                (Path("data/slips/slips.jsonl"),
                 lambda r: [l.get("kickoff") for l in r.get("legs", [])]),
                (Path("data/slips/gold.jsonl"),
                 lambda r: [b.get("kickoff") for b in (r.get("legs") or r.get("bets") or [])])):
            if not path.exists():
                continue
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                for k in extract(_json.loads(line)):
                    if k and (latest is None or k > latest):
                        latest = k
        return latest

    @staticmethod
    def _pending_window() -> Optional[Dict[str, Any]]:
        """The booked round still in play: its window key, and the span of
        EVERY kickoff committed under it — the ones already played included.

        WHY THIS IS NOT KICKOFF ARITHMETIC ANY MORE. _pending_bets_span
        derived the window from the earliest still-PENDING kickoff, so the
        floor walked forward every time a leg graded. Mid-gameweek on
        2026-10-11 it put the window at the 11th-12th: the Friday and
        Saturday halves of the round were outside it, and unplayed_fixtures
        had dropped them anyway, so the dashboard re-ranked the four games
        left and showed a different slip than the Winner form the user was
        holding. A booked round's identity is the window string written once
        into the ledger at commit time, not where its survivors kick off.

        A window is live while ANY pick or slip committed under it is still
        pending. Grading the last one is what releases the next round.

        …UNLESS THE ROUND IS A WEEK GONE. A pending row whose fixture can
        never grade — abandoned, renamed, a club that stopped matching any
        fixture file — held the surface forever: `weekly_picks` served a
        dead round and all three commits refused it. That is the 10-07 to
        10-23 freeze without the TypeError, and `scripts/selfcheck.py`
        ("a pending row that can never resolve…") reproduces it. So a
        window whose LAST kickoff is more than WINDOW_GRACE_DAYS behind
        today is no longer live, whatever is still pending under it. The
        row itself is not touched here — the graders void it, with a note,
        so the record says why rather than quietly moving on.
        """
        import json as _json
        from services.predictions.windows import stale_floor
        floor = stale_floor()
        windows: Dict[str, Dict[str, Any]] = {}
        for path, kicks in (
                (Path("data/ledger/picks.jsonl"),
                 lambda r: [r.get("kickoff")]),
                (Path("data/slips/slips.jsonl"),
                 lambda r: [l.get("kickoff") for l in r.get("legs", [])]),
                (Path("data/slips/gold.jsonl"),
                 lambda r: [b.get("kickoff") for b in (r.get("legs") or r.get("bets") or [])])):
            if not path.exists():
                continue
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                r = _json.loads(line)
                w = r.get("window")
                if not w:
                    continue
                slot = windows.setdefault(w, {"pending": False, "kicks": []})
                slot["pending"] |= r.get("status") == "pending"
                slot["kicks"].extend(k for k in kicks(r) if k)

        live = [w for w, s in windows.items()
                if s["pending"] and s["kicks"] and max(s["kicks"]) >= floor]
        if not live:
            return None
        w = max(live)
        ks = windows[w]["kicks"]
        return {"window": w, "start": min(ks), "end": max(ks)}

    def weekly_picks(self, start: Optional[str] = None) -> Dict[str, Any]:
        """Weekend-based selection: league round numbers drift (Serie A can be
        on round 2 while the EPL is on round 1, cup weeks shift things), so the
        unit of play is the DATE WINDOW — earliest upcoming kickoff + WINDOW_DAYS
        — never the gameweek."""
        from datetime import date as _date, timedelta

        unplayed = {lg: self.unplayed_fixtures(lg)
                    for lg in set(DRAW_LEAGUES + HOME_LEAGUES)}
        if start:
            unplayed = {lg: [m for m in ms if m["date"] >= start]
                        for lg, ms in unplayed.items()}
        pending = None if start else self._pending_window()
        if pending:
            # A BOOKED ROUND IS SERVED, NOT RECOMPUTED. The slate is the whole
            # span including played games, so the round the user bet on stays
            # whole as it resolves; the picks and the slip come from the
            # ledger further down.
            unplayed = {lg: self.fixtures_in(lg, pending["start"], pending["end"])
                        for lg in unplayed}
        elif not start:
            last_end = self._last_bet_end()
            if last_end:
                unplayed = {lg: [m for m in ms if m["date"] > last_end]
                            for lg, ms in unplayed.items()}

        def league_cluster(ms):
            """A league's NEXT round = the fbref ROUND NUMBER of its earliest
            upcoming fixture. Date-clustering merged two rounds whenever a
            league played daily (La Liga leftovers + midweek round put the
            same team on one slip twice, 2026-09-13); round numbers make
            round-purity structural. Span still capped defensively."""
            dated = [m for m in ms if m["date"]]
            if not dated:
                return None
            first = min(m["date"] for m in dated)
            wk = min(m["week"] for m in dated if m["date"] == first)
            dates = sorted({m["date"] for m in dated if m["week"] == wk
                            and (_date.fromisoformat(m["date"])
                                 - _date.fromisoformat(first)).days <= WINDOW_MAX_DAYS})
            return first, dates[-1], wk

        if pending:
            # the booked round IS the window — every league shows its games in
            # the span, played or not, round labels come from the data
            window_start, window_end = pending["start"], pending["end"]
            preds: Dict[str, List[Dict]] = {}
            for league, ms in unplayed.items():
                played = {(m["home_team"], m["away_team"]): m for m in ms
                          if m.get("played") and m.get("home_goals") is not None}
                rows = self.predict_fixtures(league, ms)
                for p in rows:
                    p["in_window"] = True
                    m = played.get((p["home"], p["away"]))
                    if m:
                        h, a = m["home_goals"], m["away_goals"]
                        p["score"] = f"{h}-{a}"
                        p["outcome"] = ("home" if h > a else
                                        "away" if h < a else "draw")
                preds[league] = rows
        else:
            clusters = {lg: league_cluster(ms) for lg, ms in unplayed.items()}
            starts = [c[0] for c in clusters.values() if c]
            if not starts:
                return {"season": SEASON, "window": None, "weeks": {},
                        "draw_picks": [], "draw_candidates": [], "home_win_picks": [],
                        "acca": {"legs": [], "n": 0, "cap": 4, "floor": 0.55, "booked": False,
                                 "p_all": None, "fair": None, "expected_legs": 0.0},
                        "trixy": None, "all_predictions": {}, "strategy": None}
            earliest = min(starts)
            # only leagues whose round STARTS with the pack join this window
            active = {lg: c for lg, c in clusters.items() if c and
                      (_date.fromisoformat(c[0]) - _date.fromisoformat(earliest)).days <= 2}
            window_start = earliest
            window_end = max(c[1] for c in active.values())

            preds = {}
            for league, ms in unplayed.items():
                c = active.get(league)
                in_scope = [m for m in ms
                            if c and m["week"] == c[2] and c[0] <= m["date"] <= c[1]]
                rows = self.predict_fixtures(league, in_scope)
                for p in rows:
                    p["in_window"] = True  # each league shows ONLY its own next round
                preds[league] = rows

        def pick(leagues, score_fn, n, pick_type, tiebreak=None):
            # p.get("score") means the fixture has been played. A booked round
            # keeps its finished games on the board so it stays whole while it
            # resolves, and a fresh ranking must never reach for one: picking
            # a result you already know is not a prediction.
            pool = [p for lg in leagues for p in preds[lg]
                    if p["confidence"] == "normal" and p["in_window"]
                    and not p.get("score") and score_fn(p) is not None]
            # A DEAD TIE IS NOT SETTLED BY LIST ORDER. Published probabilities
            # are rounded to 4 dp, so two fixtures can tie exactly (2026-11-20:
            # Alaves v Deportivo and Lorient v Rennes, both 0.3074), and a
            # stable sort would then hand the ticket place to whichever league
            # sits first in the pool. The caller names the second-best evidence
            # instead; without one the tie stands as the pool orders it.
            pool.sort(key=lambda p: (score_fn(p), tiebreak(p) if tiebreak else 0.0),
                      reverse=True)
            picks = []
            used_teams: set = set()
            for p in pool:
                if len(picks) == n:
                    break
                # no team twice on one board — system math assumes independent
                # legs, and a doubled team correlates them
                if p["home"] in used_teams or p["away"] in used_teams:
                    continue
                used_teams.update((p["home"], p["away"]))
                picks.append({**p, "rank": len(picks) + 1, "pick_type": pick_type,
                              "pick_prob": round(score_fn(p), 4)})
            return picks

        # top 8 candidates; the first 4 are the official ticket (ledger-graded),
        # 5-8 exist so the user can swap in better-priced alternatives.
        # RANKED BY THE PUBLISHED DRAW, the same number the site shows and
        # the fair price the ledgers freeze. Until 2026-11-20 this ranked on
        # p_draw_classifier - the form arm alone - which the 2026-09-23
        # walk-forward found ranks draws worse than the blend (30.9% against
        # 31.6% found at the top 10%), and which let the ticket skip a game
        # the site itself called a draw. One number, everywhere. Ties on that
        # number go to the form arm's classifier - the ticket's ranking until
        # today, so a tie is settled by the second-best evidence and the
        # ordering stays continuous with every slip booked before.
        draw_pool = pick(DRAW_LEAGUES, lambda p: p["probabilities"]["draw"],
                         N_DRAWS * 3, "draw",
                         tiebreak=lambda p: p.get("p_draw_classifier") or 0.0)
        # THE FLOOR (user decision 2026-11-27, scripts/experiment_strategies.py):
        # a draw leg below 30% stated is not on the ticket. Among the top-four
        # draw picks over eight seasons, legs stated 28-30% landed 24% while
        # legs at 32%+ landed 35%; betting only the weeks with enough draws at
        # 30%+ lifted the 2/4 from +6% to +25% at closing prices, six seasons
        # of eight up. The ticket is whatever qualifies, up to N_DRAWS; the
        # advisor plays 2/4 on four, singles on three, and sits out under
        # three. The eight candidates stay on the board regardless.
        # THE GAP CAP (user, 2026-11-29; scripts/experiment_draw_gap.py): a
        # draw whose HOME favourite stands DRAW_GAP_CAP or more above it is
        # skipped - those legs landed 25% against 31% stated over eight
        # seasons, the close games 34-40%. An away favourite's edge is not a
        # bar (2026-11-30: close away favourites are the best draws on the
        # board, 40% landed). The pool is ranked three deep so a skipped rank
        # can be filled from below; every candidate says whether it made the
        # ticket and, if not, why, so the board can show the cut.
        from services.predictions.strategy_advisor import DRAW_FLOOR, DRAW_GAP_CAP
        draw_picks = []
        for p in draw_pool:
            pr = p["probabilities"]
            p["gap"] = round(max(pr["home"], pr["away"]) - pr["draw"], 4)
            p["gap_side"] = "home" if pr["home"] >= pr["away"] else "away"
            if p["pick_prob"] < DRAW_FLOOR:
                p["why_not"] = f"below the {DRAW_FLOOR:.0%} floor"
            elif p["gap_side"] == "home" and p["gap"] >= DRAW_GAP_CAP:
                p["why_not"] = (f"home favourite {p['gap'] * 100:.1f} points above the draw "
                                f"(cap {DRAW_GAP_CAP * 100:.0f})")
            elif len(draw_picks) >= N_DRAWS:
                p["why_not"] = "ticket full"
            else:
                p["why_not"] = None
                draw_picks.append(p)
            p["ticket"] = p["why_not"] is None
        # the board shows eight, or deeper when the ticket reached deeper
        last = max((i for i, p in enumerate(draw_pool) if p["ticket"]), default=-1)
        draw_candidates = draw_pool[:max(N_DRAWS * 2, last + 1)]
        home_picks = pick(HOME_LEAGUES, lambda p: p["probabilities"]["home"],
                          N_HOME, "home")
        away_picks = pick(AWAY_LEAGUES, lambda p: p["probabilities"]["away"],
                          N_AWAY, "away")

        # uncertified watchlist: low-confidence fixtures whose draw number is
        # ticket-grade — shown to the user (their judgment), never picked or
        # ledger-committed (the probability rests on league-average priors)
        min_ticket_p = draw_picks[-1]["pick_prob"] if draw_picks else 0.30
        watchlist = sorted(
            (p for lg in DRAW_LEAGUES for p in preds[lg]
             if p["confidence"] == "low" and p["in_window"]
             and not p.get("score")
             and p["probabilities"]["draw"] >= min_ticket_p),
            key=lambda p: p["probabilities"]["draw"], reverse=True)[:3]
        draw_watchlist = [{**p, "pick_prob": p["probabilities"]["draw"]} for p in watchlist]

        # A LIVE ROUND SHOWS WHAT WAS COMMITTED, NOT A FRESH RANKING. Up to
        # here the board was re-ranked on today's model, which mid-gameweek
        # answers a question nobody asked: the best four draws among the games
        # that have not kicked off. The user is holding a form bought on the
        # original four. So while the window is booked, the picks ARE the
        # ledger rows — rank order, prices and results as committed — and the
        # recomputed ranking is dropped on the floor.
        if pending:
            from services.predictions.ledger_service import LedgerService
            booked = LedgerService.window_picks(pending["window"])
            if booked:
                priced = {(p["home"], p["away"]): p
                          for ps in preds.values() for p in ps}

                def restore(rows):
                    """Committed row + the fixture's current detail (xG,
                    scorelines, the zone 'why'), never its probabilities —
                    those are the frozen ones the pick was made at."""
                    out = []
                    for r in rows:
                        live = priced.get((r["home"], r["away"]), {})
                        out.append({**live, **r, "in_window": True})
                    return out

                draw_picks = restore(booked.get("draw", []))
                draw_candidates = draw_picks
                home_picks = restore(booked.get("home", []))
                away_picks = restore(booked.get("away", []))
                draw_watchlist = []

        # THE RESULTS-PAGE NUMBERS RIDE WITH EVERY DRAW CANDIDATE: home record
        # at home, away record away, draws this season, the last eight with
        # scores, goals a game. Shown, not ranked on - experiment_draw_window
        # (2026-11-20) measured that reading these over eight matches or by
        # venue predicts draws no better than the classifier's own window.
        # Attached AFTER the booked-round restore so a committed round carries
        # them too (restore() rebuilds rows from the ledger, which has none).
        from services.predictions.form_sheet import form_sheet
        _sheets: Dict[str, Any] = {}
        for p in (*draw_candidates, *draw_watchlist):
            p["sheet"] = form_sheet(p["league"], p["home"], p["away"], p.get("kickoff"),
                                    SEASON, HISTORY_SEASONS, cache=_sheets)

        # THE ACCUMULATOR (user decision 2026-11-27): the strongest calls of
        # the window at or above GOLD_P, any side, no team twice, hard cap
        # ACCA_N. Eight seasons walk-forward (experiment_accumulators.py):
        # a 4-fold of these lands 3.1 of 4 legs, the ticket one week in
        # three against 27% stated; five legs or more lose money at the
        # book. Legs are Pick-shaped (pick_type, pick_prob, rank) so the
        # page renders them like any board. While the round is booked the
        # ticket is the gold ledger's row, never a re-ranking.
        from services.predictions.gold_ledger import ACCA_N, GOLD_P, GoldLedger
        acca_legs = []
        if pending:
            for r in GoldLedger._read():
                if r.get("window") == pending["window"] and r.get("type") == "acca":
                    live_by = {(p["home"], p["away"]): p for ps in preds.values() for p in ps}
                    for i, l in enumerate(r["legs"]):
                        live = live_by.get((l["home"], l["away"])) \
                            or live_by.get((l["away"], l["home"])) or {}
                        # the live row's result and verdict are NOT the
                        # ledger's: between a kickoff and the grader's pass
                        # a leg carried the live score with no hit, and the
                        # card rendered it as missed. Only the ledger says.
                        base = {k: v for k, v in live.items() if k not in ("score", "outcome", "hit")}
                        # a leg whose fixture left the slate (postponed out of
                        # the span, renamed) still needs what the card reads
                        side = l["side"]
                        rest = (1 - l["prob"]) / 2
                        base.setdefault("probabilities", {s: (l["prob"] if s == side else rest)
                                                          for s in ("home", "draw", "away")})
                        base.setdefault("tier", "gold" if l["prob"] >= GOLD_P else "silver")
                        base.setdefault("xg", {})
                        base.setdefault("week", 0)
                        base.setdefault("confidence", "normal")
                        base.setdefault("season", r.get("season", SEASON))
                        base.setdefault("modal_scores", {})
                        base.setdefault("top_scorelines", [])
                        base.setdefault("why", {})
                        settled = {}
                        if "hit" in l:
                            settled = {"hit": l["hit"]}
                            if l.get("score"):          # a void leg has no score
                                settled["score"] = l["score"]
                        acca_legs.append({**base, "league": l["league_full"], "home": l["home"],
                                          "away": l["away"], "kickoff": l["kickoff"],
                                          "rank": i + 1, "pick_type": side,
                                          "pick_prob": l["prob"], "in_window": True, **settled})
                    break
        acca_booked = bool(acca_legs)
        if not acca_legs:
            pool = sorted((p for ps in preds.values() for p in ps
                           if p["in_window"] and p["confidence"] == "normal" and not p.get("score")),
                          key=lambda p: -max(p["probabilities"].values()))
            used: set = set()
            for p in pool:
                side = max(p["probabilities"], key=p["probabilities"].get)
                prob = p["probabilities"][side]
                if prob < GOLD_P:
                    break
                if p["home"] in used or p["away"] in used:
                    continue
                used.update((p["home"], p["away"]))
                acca_legs.append({**p, "rank": len(acca_legs) + 1, "pick_type": side,
                                  "pick_prob": round(prob, 4)})
                if len(acca_legs) == ACCA_N:
                    break
        p_all = 1.0
        for l in acca_legs:
            p_all *= l["pick_prob"]
        acca = {
            "legs": acca_legs, "n": len(acca_legs), "cap": ACCA_N, "floor": GOLD_P,
            "booked": acca_booked,
            "p_all": round(p_all, 4) if acca_legs else None,
            "fair": round(1 / p_all, 2) if acca_legs else None,
            "expected_legs": round(sum(l["pick_prob"] for l in acca_legs), 2),
        }

        result = {
            "season": SEASON,
            "acca": acca,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "window": {"start": window_start, "end": window_end},
            # the window this round was committed under, or None when nothing
            # is booked yet — the page needs to know it is reading a record
            "booked": pending["window"] if pending else None,
            "weeks": {lg: sorted({p["week"] for p in ps if p["in_window"]}) for lg, ps in preds.items()},
            "draw_picks": draw_picks,
            "draw_candidates": draw_candidates,
            "draw_watchlist": draw_watchlist,
            "home_win_picks": home_picks,
            "away_win_picks": away_picks,
            "trixy": _trixy_outlook([p["pick_prob"] for p in draw_picks]),
            "all_predictions": preds,
        }
        from services.predictions.strategy_advisor import advise, rebuild
        slip_row = None
        if pending:
            from services.predictions.slip_ledger import SlipLedger
            slip_row = SlipLedger.window_slip(pending["window"])
        if slip_row:
            results = {(p["home"], p["away"]):
                       {"score": p.get("score"), "outcome": p.get("outcome")}
                       for ps in preds.values() for p in ps if p.get("score")}
            result["strategy"] = rebuild(slip_row, results) or advise(result)
        else:
            result["strategy"] = advise(result)
        return result


def _trixy_outlook(probs):
    """P(exactly k of the 4 draw picks hit), assuming independence —
    the user's trixy market pays at 2/4 (money back), 3/4, 4/4."""
    if not probs:
        return None
    dist = [1.0]
    for p in probs:
        nxt = [0.0] * (len(dist) + 1)
        for k, q in enumerate(dist):
            nxt[k] += q * (1 - p)
            nxt[k + 1] += q * p
        dist = nxt
    return {
        "p_ge2": round(sum(dist[2:]), 4),
        "p_ge3": round(sum(dist[3:]), 4),
        "p_4of4": round(dist[4] if len(dist) > 4 else 0.0, 4),
    }
