"""Reading the feed, without the network."""
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from uefa_coef import engine, fetch


def event(i="1", when="2027-01-19T20:00Z", slug="league-phase", state="pre", done=False, goals=("0", "0")):
    return {"id": i, "date": when, "season": {"slug": slug}, "competitions": [{
        "status": {"type": {"state": state, "completed": done, "shortDetail": "x"}},
        "competitors": [{"homeAway": "home", "score": goals[0], "team": {"displayName": "PSV Eindhoven"}},
                        {"homeAway": "away", "score": goals[1], "team": {"displayName": "Onbekend FC"}}]}]}


def table(played):
    return {"children": [{"standings": {"entries": [
        {"team": {"displayName": "Club %d" % i}, "stats": [{"name": "rank", "value": float(i)}, {"name": "gamesPlayed", "value": played}]}
        for i in range(1, 37)]}}]}


class Fetch(unittest.TestCase):
    def test_match(self):
        m = fetch.parse(event(slug="round-of-16", state="post", done=True, goals=("2", "1")), "UCL")
        self.assertEqual((m["date"], m["time"], m["stage"], m["status"], m["home_goals"]), ("2027-01-19", "21:00", "R16", "final", 2))
        self.assertEqual(fetch.parse(event(slug="something-new"), "UCL")["stage"], "LP")

    def test_months(self):
        done = [{"date": "2026-12-17", "status": "final"}]
        self.assertEqual(fetch.months([], "2026-10-16", date(2026, 12, 29)), ["202610", "202611", "202612", "202701", "202702"])
        self.assertEqual(fetch.months(done, "2026-10-16", date(2026, 12, 29)), ["202612", "202701", "202702"])
        self.assertEqual(fetch.months(done + [{"date": "2026-11-05", "status": "pre"}], "2026-10-16", date(2026, 12, 29))[0], "202611")

    def test_ranking_only_when_complete(self):
        self.assertEqual(fetch.final_ranking(table(8.0), "UCL")["Club 36"], 36)
        self.assertIsNone(fetch.final_ranking(table(7.0), "UCL"))

    def test_run_keeps_the_snapshot_and_survives_a_broken_feed(self):
        def get(url):
            if "europa" in url:
                raise OSError("down")
            if "standings" in url:
                return table(8.0)
            return {"events": [event("0", "2026-10-01T19:00Z", state="post", done=True), event("1", "2026-10-20T19:00Z", state="post", done=True)]}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(fetch, "DATA", Path(d)), mock.patch.object(fetch, "get", get):
            Path(d, "baseline.json").write_text('{"since": "2026-10-16"}')
            Path(d, "clubs.json").write_text('{"PSV Eindhoven": "NED"}')
            fetch.main()
            self.assertEqual([m["id"] for m in json.loads(Path(d, "matches.json").read_text())], ["1"])
            self.assertEqual(json.loads(Path(d, "unmapped.json").read_text()), ["Onbekend FC"])
            self.assertEqual(json.loads(Path(d, "standings.json").read_text())["UCL"]["date"], "2026-10-20")

    def test_stand_is_only_written_after_a_change(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d, "stand.json")
            engine.main(out)
            stand = {**json.loads(out.read_text()), "generated_at": "earlier"}
            out.write_text(json.dumps(stand))
            engine.main(out)
            self.assertEqual(json.loads(out.read_text())["generated_at"], "earlier")
            out.write_text(json.dumps({**stand, "week": "last week"}))
            engine.main(out)
            self.assertNotEqual(json.loads(out.read_text())["generated_at"], "earlier")


if __name__ == "__main__":
    unittest.main()
