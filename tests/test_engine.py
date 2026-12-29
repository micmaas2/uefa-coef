"""The calculation against the numbers UEFA published, and the bonus points of the knockout rounds."""
import json
import unittest
from datetime import date
from pathlib import Path

from uefa_coef import engine

HERE = Path(__file__).resolve().parent
STATE = json.loads((HERE / "state-2026-12-17.json").read_text())
CLUBS = {k: v for k, v in engine.load_json("clubs.json").items() if not k.startswith("_")}
# season 2026/27 on 17 December 2026 (uefa.com, through Wikipedia)
UEFA = {"ENG": 11.416, "ITA": 11.5, "ESP": 11.031, "GER": 11.75, "FRA": 10.714, "POR": 11.575,
        "BEL": 12.025, "NED": 10.458, "TUR": 10.9, "GRE": 8.1, "CZE": 6.625, "POL": 4.6}


def stand(now, matches=None, standings=None):
    return engine.compute(STATE["baseline"], CLUBS, STATE["matches"] if matches is None else matches,
                          standings=STATE["standings"] if standings is None else standings, now=now)


def match(day, comp, stage, home, away, goals="2-0", status="final"):
    h, a = map(int, goals.split("-"))
    return {"date": day, "competition": comp, "stage": stage, "home": home, "away": away, "home_goals": h,
            "away_goals": a, "status": status, "decided_on_penalties": False}


class Uefa(unittest.TestCase):
    def test_every_country_equals_uefa(self):
        s = stand(date(2026, 12, 17))
        self.assertEqual({r["assoc"]: r["season"] for r in s["ranking"]}, UEFA)
        self.assertEqual((s["focus"]["total"], s["focus"]["rank"]), (59.187, 8))

    def test_the_week_ends_on_monday(self):
        self.assertEqual(stand(date(2026, 12, 20))["focus"]["week_delta"], 0.958)   # 2 points and 3.75 bonus, 6 clubs
        later = stand(date(2026, 12, 21))
        self.assertEqual((later["week"], later["week_matches"], later["focus"]["week_delta"]), ("21 dec – 27 dec", [], 0.0))


class Knockout(unittest.TestCase):
    def points(self, matches, ranks):
        out = {}
        for b in engine.bonuses(matches, {"UECL": {"date": "2026-12-17", "ranks": ranks}}):
            out[b["club"]] = out.get(b["club"], 0) + b["points"]
        return out

    def test_top_eight_gets_the_round_of_16_once(self):
        r16 = [match("2027-03-11", "UECL", "R16", "FC Twente", "Ajax Amsterdam", status="pre")]
        kpo = [match("2027-02-25", "UECL", "KPO", "Ajax Amsterdam", "KuPS Kuopio")]
        ranks = {"FC Twente": 8, "Ajax Amsterdam": 17, "KuPS Kuopio": 30}
        self.assertEqual(self.points([], ranks), {"FC Twente": 2.75, "Ajax Amsterdam": 1.0})
        self.assertEqual(self.points(kpo + r16, ranks), {"FC Twente": 2.75, "Ajax Amsterdam": 1.5})

    def test_each_next_round_counts_for_both_clubs(self):
        ms = [match("2027-03-18", "UECL", "R16", "FC Twente", "KuPS Kuopio"), match("2027-04-08", "UECL", "QF", "FC Twente", "Getafe", status="pre")]
        got = [b for b in engine.bonuses(ms, {}) if b["why"] == "QF"]
        self.assertEqual([(b["club"], b["points"], b["date"]) for b in got], [("FC Twente", 0.5, "2027-03-18")])


if __name__ == "__main__":
    unittest.main()
