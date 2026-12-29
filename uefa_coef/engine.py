"""Snapshot + delta engine with live (provisional) scores.

baseline.json : UEFA snapshot (4 previous seasons + current season to date, #clubs)
clubs.json    : club name (as the feed spells it) → association
matches.json  : matches since the snapshot, each with status pre | live | final
standings.json: final league-phase ranking per competition, once it is complete
stand.json    : confirmed total (finals only), projected total (finals + live at
                current score), a ±2 window around the focus association, live list.
"""
import json
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .rules import KO_ROUND_BONUS, Match, league_phase_rank_bonus, match_points, truncate3

DATA = Path(__file__).resolve().parent.parent / "data"
WINDOW = 2
TZ = ZoneInfo("Europe/Amsterdam")
MAAND = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"]
MATCH_FIELDS = {"date", "competition", "stage", "home", "away", "home_goals", "away_goals", "decided_on_penalties"}


def load_json(name):
    return json.loads((DATA / name).read_text())


def bonuses(matches: list[dict], standings: dict) -> list[dict]:
    """Bonus points as UEFA adds them: for the final league-phase rank, and for every knockout round reached.
    The top 8 are in the round of 16 at once, so that bonus comes together with the ranking."""
    out = []
    for comp, st in standings.items():
        for club, rank in st["ranks"].items():
            p = league_phase_rank_bonus(comp, rank) + (KO_ROUND_BONUS[comp] if rank <= 8 else 0.0)
            if p:
                out.append({"date": st["date"], "competition": comp, "club": club, "why": f"plek {rank}", "points": p})
    for comp in KO_ROUND_BONUS:
        top8 = {c for c, rank in standings.get(comp, {}).get("ranks", {}).items() if rank <= 8}
        for before, stage in (("KPO", "R16"), ("R16", "QF"), ("QF", "SF"), ("SF", "F")):
            clubs = {c for m in matches if (m["competition"], m["stage"]) == (comp, stage) for c in (m["home"], m["away"])}
            if stage == "R16":
                clubs -= top8
            for club in sorted(clubs):       # counted from the match that won the tie
                won = max((m["date"] for m in matches if (m["competition"], m["stage"], m["status"]) == (comp, before, "final")
                           and club in (m["home"], m["away"])), default=None)
                if won:
                    out.append({"date": won, "competition": comp, "club": club, "why": stage, "points": KO_ROUND_BONUS[comp]})
    return out


def compute(baseline: dict, clubs: dict, matches: list[dict], focus: str = "NED", standings: dict | None = None,
            now: date | None = None) -> dict:
    assoc = baseline["associations"]
    confirmed = defaultdict(float)   # raw points from finished matches
    live_raw = defaultdict(float)    # raw points from matches in play (current score)
    week_raw = defaultdict(float)    # raw points (final+live) this ISO week (Mon–Sun, Europe/Amsterdam)
    log, live_list = [], []
    latest_date = max((m["date"] for m in matches if m["status"] != "pre"), default=None)
    now = now or datetime.now(TZ).date()
    week = now.isocalendar()[:2]
    def in_week(d): return date.fromisoformat(d).isocalendar()[:2] == week
    monday = now - timedelta(days=now.weekday())
    week_label = f"{monday.day} {MAAND[monday.month-1]} – {(monday+timedelta(6)).day} {MAAND[(monday+timedelta(6)).month-1]}"
    played_week = set()              # associations with a match this week (live or final)

    for m in matches:
        if m["status"] == "pre":
            continue
        pts = match_points(Match(**{k: m[k] for k in MATCH_FIELDS}))
        for club, p in pts.items():
            a = clubs.get(club)
            if a is None or a not in assoc:
                continue
            (live_raw if m["status"] == "live" else confirmed)[a] += p
            if in_week(m["date"]):
                week_raw[a] += p
                played_week.add(a)
            if a == focus:
                log.append({"date": m["date"], "competition": m["competition"], "status": m["status"],
                            "match": f"{m['home']} {m['home_goals']}-{m['away_goals']} {m['away']}",
                            "club": club, "delta": truncate3(p / assoc[a]["clubs"])})
        if m["status"] == "live" and any(clubs.get(c) in assoc for c in (m["home"], m["away"])):
            live_list.append({"competition": m["competition"], "clock": m.get("clock", ""),
                              "match": f"{m['home']} {m['home_goals']}-{m['away_goals']} {m['away']}",
                              "assocs": sorted({clubs.get(c) for c in (m["home"], m["away"]) if clubs.get(c) in assoc})})

    bonus_log = []
    for b in bonuses(matches, standings or {}):
        a = clubs.get(b["club"])
        if a not in assoc:
            continue
        confirmed[a] += b["points"]
        if in_week(b["date"]):
            week_raw[a] += b["points"]
        if a == focus:
            bonus_log.append({**b, "delta": truncate3(b["points"] / assoc[a]["clubs"])})

    rows = []
    for code, a in assoc.items():
        n, prev = a["clubs"], sum(a["previous"])
        start = round(a["season_snapshot"] * n * 8) / 8   # the snapshot is cut off at 3 decimals; points come in steps of 1/8
        season_conf = truncate3((start + confirmed[code]) / n)
        season_proj = truncate3((start + confirmed[code] + live_raw[code]) / n)
        rows.append({"assoc": code, "name": a["name"], "clubs": n,
                     "season": season_conf, "total": truncate3(prev + season_conf),
                     "projected": truncate3(prev + season_proj),
                     "live_delta": truncate3(live_raw[code] / n),
                     "week_delta": truncate3(week_raw[code] / n),
                     "played_week": code in played_week})
    rows.sort(key=lambda r: r["projected"], reverse=True)
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    by_conf = sorted(rows, key=lambda r: r["total"], reverse=True)
    for i, r in enumerate(by_conf, 1):
        r["rank_confirmed"] = i
    # stand aan het begin van de week = projected minus alles van deze week
    for r in rows:
        r["week_start_total"] = truncate3(r["projected"] - r["week_delta"])
    by_start = sorted(rows, key=lambda r: r["week_start_total"], reverse=True)
    for i, r in enumerate(by_start, 1):
        r["rank_week_start"] = i
        r["rank_change"] = r["rank_week_start"] - r["rank"]   # +1 = één plek gestegen

    def involves(m):
        return any(clubs.get(c) == focus for c in (m["home"], m["away"]))
    def brief(m):
        club = next(c for c in (m["home"], m["away"]) if clubs.get(c) == focus)
        raw = match_points(Match(**{k: m[k] for k in MATCH_FIELDS})).get(club, 0.0) if m["status"] != "pre" else 0.0
        return {"date": m["date"], "time": m.get("time", ""), "competition": m["competition"], "status": m["status"],
                "clock": m.get("clock", ""),
                "match": f"{m['home']} – {m['away']}" if m["status"] == "pre" else f"{m['home']} {m['home_goals']}-{m['away_goals']} {m['away']}",
                "club": club, "delta": truncate3(raw / assoc[focus]["clubs"])}
    week_matches = sorted((brief(m) for m in matches if involves(m) and in_week(m["date"]) and m["status"] != "pre"),
                          key=lambda b: (b["date"], b["time"]))
    upcoming = sorted((m for m in matches if involves(m) and m["status"] == "pre"), key=lambda m: (m["date"], m.get("time", "")))
    next_matches = [brief(m) for m in upcoming if m["date"] == upcoming[0]["date"]] if upcoming else []

    idx = next(i for i, r in enumerate(rows) if r["assoc"] == focus)
    window = rows[max(0, idx - WINDOW): idx + WINDOW + 1]
    f = rows[idx]
    above = rows[idx - 1] if idx else None
    below = rows[idx + 1] if idx + 1 < len(rows) else None

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "snapshot_date": baseline["snapshot_date"], "cycle": baseline["cycle"],
        "last_match_date": latest_date or baseline["snapshot_date"],
        "week": week_label,
        "live": bool(live_list),
        "focus": {"assoc": focus, "rank": f["rank"], "rank_confirmed": f["rank_confirmed"],
                  "rank_week_start": f["rank_week_start"], "rank_change": f["rank_change"],
                  "total": f["total"], "projected": f["projected"], "season": f["season"], "clubs": f["clubs"],
                  "week_start_total": f["week_start_total"],
                  "live_delta": f["live_delta"], "week_delta": f["week_delta"],
                  "gap_up": truncate3(above["projected"] - f["projected"]) if above else None,
                  "gap_up_to": above["name"] if above else None,
                  "gap_down": truncate3(f["projected"] - below["projected"]) if below else None,
                  "gap_down_to": below["name"] if below else None,
                  "log": log, "bonus": bonus_log},
        "window": window,
        "week_matches": week_matches,
        "next_matches": next_matches,
        "live_matches": live_list,
        "ranking": rows,
    }


def main(out=DATA.parent / "stand.json"):
    clubs = {k: v for k, v in load_json("clubs.json").items() if not k.startswith("_")}
    result = compute(load_json("baseline.json"), clubs, load_json("matches.json"),
                     standings=load_json("standings.json"))
    old = json.loads(Path(out).read_text()) if Path(out).exists() else {}
    if {**old, "generated_at": 0} != {**result, "generated_at": 0}:   # only a real change is written (and committed)
        Path(out).write_text(json.dumps(result, indent=1, ensure_ascii=False))
    print(f"{'LIVE ' if result['live'] else ''}week {result['week']}, t/m {result['last_match_date']}")
    for r in result["window"]:
        mark = "→" if r["assoc"] == result["focus"]["assoc"] else " "
        print(f"{mark}{r['rank']:>2} {r['name']:<12} {r['projected']:8.3f}  week {r['week_delta']:+.3f}  rang {r['rank_change']:+d}")
    for lm in result["live_matches"]:
        print(f"   LIVE {lm['match']} ({lm['clock']})")
    return result


if __name__ == "__main__":
    main()
