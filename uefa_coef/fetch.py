"""Fetch UCL/UEL/UECL results (incl. live scores) from ESPN's public scoreboard and merge them
into data/matches.json, and the final league-phase ranking into data/standings.json.

Usage: python3 -m uefa_coef.fetch [YYYYMM ...]   (default: the months that can still change, up to 5 weeks ahead)
No API key needed. Unofficial feed. One request per competition per month.
"""
import json
import sys
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

DATA = Path(__file__).resolve().parent.parent / "data"
TZ = ZoneInfo("Europe/Amsterdam")
ESPN = "https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/scoreboard?dates={month}&limit=400"
STANDINGS = "https://site.api.espn.com/apis/v2/sports/soccer/{league}/standings?season={season}"
LEAGUES = {"uefa.champions": "UCL", "uefa.europa": "UEL", "uefa.europa.conf": "UECL"}
STAGES = {"league-phase": "LP", "knockout-round-playoffs": "KPO", "round-of-16": "R16",
          "quarterfinals": "QF", "semifinals": "SF", "final": "F"}
LP_MATCHES = {"UCL": 8, "UEL": 8, "UECL": 6}   # matches per club in the league phase
AHEAD = 35                                     # days of fixtures to look ahead


def infer_stage(d: str) -> str:
    m = int(d[5:7])
    if m in (7, 8):
        return "Q3"            # summer = qualifying (halved); adjust manually if PO/Q1/Q2
    if m >= 9 or m == 1:
        return "LP"
    if m == 2:
        return "KPO"
    return {3: "R16", 4: "QF", 5: "SF", 6: "F"}.get(m, "LP")


def get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "uefa-coef-poc/0.1"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def parse(ev: dict, comp: str) -> dict:
    c = ev["competitions"][0]
    home = next(t for t in c["competitors"] if t["homeAway"] == "home")
    away = next(t for t in c["competitors"] if t["homeAway"] == "away")
    st = c["status"]["type"]
    local = datetime.fromisoformat(ev["date"].replace("Z", "+00:00")).astimezone(TZ)
    d = local.date().isoformat()
    return {"id": ev["id"], "date": d, "time": local.strftime("%H:%M"), "competition": comp,
            "stage": STAGES.get((ev.get("season") or {}).get("slug")) or infer_stage(d),
            "home": home["team"]["displayName"], "away": away["team"]["displayName"],
            "home_goals": int(home.get("score") or 0), "away_goals": int(away.get("score") or 0),
            "status": "final" if st.get("completed") else ("live" if st["state"] == "in" else "pre"),
            "clock": st.get("shortDetail", ""), "decided_on_penalties": False}


def months(existing: list[dict], since: str, today: date) -> list[str]:
    """The months that can still change: from the oldest match without a result (or a week back) to AHEAD days on."""
    start = date.fromisoformat(since)
    if existing:
        open_ = [m["date"] for m in existing if m["status"] != "final"]
        start = max(start, min([date.fromisoformat(d) for d in open_] + [today - timedelta(7)]))
    out, d, end = [], start.replace(day=1), today + timedelta(AHEAD)
    while d <= end:
        out.append(d.strftime("%Y%m"))
        d = (d + timedelta(32)).replace(day=1)
    return out


def final_ranking(data: dict, comp: str) -> dict[str, int] | None:
    """Club -> rank when every club played all its league-phase matches, else None."""
    ranks = {}
    for group in data.get("children") or [data]:
        for e in group.get("standings", {}).get("entries", []):
            stats = {s["name"]: s.get("value") for s in e["stats"]}
            if stats.get("gamesPlayed") != LP_MATCHES[comp] or not stats.get("rank"):
                return None
            ranks[e["team"]["displayName"]] = int(stats["rank"])
    return ranks if len(ranks) == 36 and len(set(ranks.values())) == 36 else None


def read_json(name, default):
    path = DATA / name
    return json.loads(path.read_text()) if path.exists() else default


def main(month_list: list[str] | None = None):
    clubs = {k: v for k, v in read_json("clubs.json", {}).items() if not k.startswith("_")}
    baseline = read_json("baseline.json", {})
    existing = {m["id"]: m for m in read_json("matches.json", [])}
    standings = read_json("standings.json", {})
    today = datetime.now(TZ).date()

    for month in month_list or months(list(existing.values()), baseline["since"], today):
        for league, comp in LEAGUES.items():
            try:
                events = get(ESPN.format(league=league, month=month)).get("events", [])
            except Exception as e:  # feed hiccup: skip this one, the next run tries again
                print(f"  warn {comp} {month}: {e}", file=sys.stderr)
                continue
            for m in (parse(ev, comp) for ev in events):
                if m["date"] < baseline["since"]:
                    continue                  # already in the snapshot
                old = existing.get(m["id"])
                if old and old.get("stage_override"):
                    m["stage"] = old["stage"]
                    m["stage_override"] = True
                if old and old.get("decided_on_penalties"):
                    m["decided_on_penalties"] = True
                existing[m["id"]] = m

    rows = sorted(existing.values(), key=lambda m: (m["date"], m["id"]))
    season = int(baseline["since"][:4])
    for league, comp in LEAGUES.items():
        lp = [m for m in rows if m["competition"] == comp and m["stage"] == "LP"]
        if comp in standings or not lp or any(m["status"] != "final" for m in lp):
            continue                          # known already, or still being played
        try:
            ranks = final_ranking(get(STANDINGS.format(league=league, season=season)), comp)
        except Exception as e:
            print(f"  warn standings {comp}: {e}", file=sys.stderr)
            continue
        if ranks:
            standings[comp] = {"date": max(m["date"] for m in lp), "ranks": ranks}

    unmapped = sorted({n for m in rows for n in (m["home"], m["away"]) if n not in clubs})
    for name, value in (("matches.json", rows), ("unmapped.json", unmapped), ("standings.json", standings)):
        (DATA / name).write_text(json.dumps(value, indent=1, ensure_ascii=False))
    live = [m for m in rows if m["status"] == "live"]
    print(f"{len(rows)} matches stored, {len(live)} live, final ranking of: {', '.join(standings) or 'none'}")
    for m in live:
        print(f"  LIVE {m['home']} {m['home_goals']}-{m['away_goals']} {m['away']} ({m['clock']})")


if __name__ == "__main__":
    main(sys.argv[1:] or None)
