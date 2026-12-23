#!/usr/bin/env python3
"""Fetch last night's NBA facts for The Morning Box Score.

Runs in GitHub Actions (stdlib only). Writes data/facts.json.
Times are Pacific. The issue date is today in Pacific time; games are
the ones played on the Pacific date before it.

Usage: python3 scripts/fetch_facts.py [--date YYYY-MM-DD] [--raw]
  --date  issue date to build (default: today, Pacific)
  --raw   also save the raw API responses in data/raw/ for debugging
"""
import json, os, sys, time, urllib.request, urllib.error
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Los_Angeles")
BASE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
STANDINGS = "https://site.api.espn.com/apis/v2/sports/basketball/nba/standings"
FAVS = {"POR": "22", "GSW": "9"}  # ESPN team ids
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = "--raw" in sys.argv

# ESPN abbreviations that differ from the ones we show
ABBR = {"GS": "GSW", "NO": "NOP", "NY": "NYK", "SA": "SAS", "UTAH": "UTA", "WSH": "WAS"}
NAMES = {
    "ATL": "Hawks", "BOS": "Celtics", "BKN": "Nets", "CHA": "Hornets", "CHI": "Bulls",
    "CLE": "Cavaliers", "DAL": "Mavericks", "DEN": "Nuggets", "DET": "Pistons",
    "GSW": "Warriors", "HOU": "Rockets", "IND": "Pacers", "LAC": "Clippers",
    "LAL": "Lakers", "MEM": "Grizzlies", "MIA": "Heat", "MIL": "Bucks",
    "MIN": "Timberwolves", "NOP": "Pelicans", "NYK": "Knicks", "OKC": "Thunder",
    "ORL": "Magic", "PHI": "76ers", "PHX": "Suns", "POR": "Blazers", "SAC": "Kings",
    "SAS": "Spurs", "TOR": "Raptors", "UTA": "Jazz", "WAS": "Wizards",
}
errors = []


def get(url, tag):
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "morning-box-score/1.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.loads(r.read().decode("utf-8"))
            if RAW:
                os.makedirs(os.path.join(ROOT, "data", "raw"), exist_ok=True)
                with open(os.path.join(ROOT, "data", "raw", tag + ".json"), "w") as f:
                    json.dump(data, f, indent=1)
            return data
        except Exception as e:  # noqa
            last = e
            time.sleep(2 + attempt * 3)
    errors.append("%s: %s" % (tag, last))
    return {}


def ab(team):
    a = (team or {}).get("abbreviation", "")
    return ABBR.get(a, a)


def to_pt(iso):
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(PT)
    except Exception:
        return None


def clock(dt):
    if not dt:
        return ""
    h = dt.hour % 12 or 12
    return "%d:%02d PT" % (h, dt.minute)


def num(x):
    try:
        return int(float(x))
    except Exception:
        return None


def parse_event(ev):
    comp = (ev.get("competitions") or [{}])[0]
    st = (ev.get("status") or comp.get("status") or {}).get("type", {})
    out = {"id": ev.get("id"), "state": st.get("state"), "completed": bool(st.get("completed")),
           "detail": st.get("shortDetail") or st.get("detail") or ""}
    dt = to_pt(ev.get("date", ""))
    out["date"] = dt.strftime("%Y-%m-%d") if dt else None
    out["time"] = clock(dt)
    for c in comp.get("competitors", []):
        t = c.get("team", {})
        a = ab(t)
        rec = ""
        for r in c.get("records", []) or c.get("record", []) or []:
            if r.get("type") in (None, "total") or r.get("name") == "overall":
                rec = r.get("summary", "")
                break
        sc = c.get("score")
        if isinstance(sc, dict):
            sc = sc.get("value", sc.get("displayValue"))
        out[c.get("homeAway", "home")] = {"abbr": a, "name": NAMES.get(a, t.get("shortDisplayName", a)),
                                          "score": num(sc), "winner": bool(c.get("winner")), "record": rec}
    return out


def scoreboard(day):
    d = get("%s/scoreboard?dates=%s" % (BASE, day.strftime("%Y%m%d")), "scoreboard-" + day.isoformat())
    return [parse_event(e) for e in d.get("events", [])]


def stat_map(stats):
    m = {}
    for s in stats or []:
        for k in (s.get("name"), s.get("abbreviation"), s.get("label")):
            if k:
                m[k] = s.get("displayValue")
    return m


def box(game_id, fav):
    d = get("%s/summary?event=%s" % (BASE, game_id), "summary-" + str(game_id))
    if not d:
        return None
    out = {"id": game_id, "teams": {}, "players": {}}
    hdr = ((d.get("header") or {}).get("competitions") or [{}])[0]
    for c in hdr.get("competitors", []):
        a = ab(c.get("team"))
        out["teams"].setdefault(a, {})
        out["teams"][a].update({"abbr": a, "name": NAMES.get(a, a), "home": c.get("homeAway") == "home",
                                "score": num(c.get("score")), "winner": bool(c.get("winner")),
                                "quarters": [num(q.get("displayValue", q.get("value"))) for q in c.get("linescores", [])]})
    for t in (d.get("boxscore") or {}).get("teams", []):
        a = ab(t.get("team"))
        m = stat_map(t.get("statistics"))
        def pair(*keys):
            for k in keys:
                if m.get(k):
                    return m[k]
            return ""
        out["teams"].setdefault(a, {"abbr": a, "name": NAMES.get(a, a)})
        out["teams"][a]["stats"] = {
            "fg": pair("fieldGoalsMade-fieldGoalsAttempted", "FG"),
            "three": pair("threePointFieldGoalsMade-threePointFieldGoalsAttempted", "3PT"),
            "ft": pair("freeThrowsMade-freeThrowsAttempted", "FT"),
            "reb": pair("totalRebounds", "REB"), "ast": pair("assists", "AST"),
            "stl": pair("steals", "STL"), "blk": pair("blocks", "BLK"),
            "to": pair("turnovers", "totalTurnovers", "TO"),
            "paint": pair("pointsInPaint", "PIP"), "fastbreak": pair("fastBreakPoints", "FBPS"),
            "lead": pair("largestLead", "LL"),
        }
    for grp in (d.get("boxscore") or {}).get("players", []):
        a = ab(grp.get("team"))
        rows = []
        for blk in grp.get("statistics", []):
            keys = [k.lower() for k in (blk.get("labels") or blk.get("names") or [])]
            for ath in blk.get("athletes", []):
                if ath.get("didNotPlay") or not ath.get("stats"):
                    continue
                s = dict(zip(keys, ath.get("stats")))
                mins = num(s.get("min"))
                if not mins:
                    continue
                rows.append({"name": (ath.get("athlete") or {}).get("displayName", ""),
                             "starter": bool(ath.get("starter")), "min": mins,
                             "pts": num(s.get("pts")) or 0, "reb": num(s.get("reb")) or 0,
                             "ast": num(s.get("ast")) or 0, "stl": num(s.get("stl")) or 0,
                             "blk": num(s.get("blk")) or 0, "fg": s.get("fg", ""),
                             "three": s.get("3pt", ""), "ft": s.get("ft", ""),
                             "pm": num(str(s.get("+/-", "0")).replace("+", "")) or 0})
        rows.sort(key=lambda r: (-r["pts"], -r["min"]))
        out["players"][a] = rows
    return out


def team_schedule(abbr, tid, now):
    d = get("%s/teams/%s/schedule" % (BASE, tid), "schedule-" + abbr)
    past, nxt = None, None
    for ev in d.get("events", []):
        e = parse_event(ev)
        dt = to_pt(ev.get("date", ""))
        if not dt:
            continue
        me = "home" if (e.get("home") or {}).get("abbr") == abbr else "away"
        opp = e.get("away" if me == "home" else "home") or {}
        item = {"date": e["date"], "time": e["time"], "home": me == "home", "opp": opp.get("abbr"),
                "opp_name": opp.get("name")}
        if e["completed"]:
            mine = e.get(me) or {}
            item.update({"won": mine.get("winner"), "score": mine.get("score"), "opp_score": opp.get("score")})
            past = item
        elif dt > now - timedelta(hours=3) and nxt is None:
            nxt = item
    return past, nxt


def standings():
    d = get(STANDINGS, "standings")
    out = {}
    for conf in d.get("children", []):
        nm = "West" if "West" in conf.get("name", "") else "East"
        rows = []
        for e in (conf.get("standings") or {}).get("entries", []):
            s = {x.get("name"): x.get("value") for x in e.get("stats", [])}
            w, l = num(s.get("wins")) or 0, num(s.get("losses")) or 0
            a = ab(e.get("team"))
            rows.append({"abbr": a, "name": NAMES.get(a, a), "w": w, "l": l,
                         "seed": num(s.get("playoffSeed")) or 99})
        rows.sort(key=lambda r: (r["seed"], -(r["w"] / max(1, r["w"] + r["l"]))))
        if rows:
            lw, ll = rows[0]["w"], rows[0]["l"]
            for i, r in enumerate(rows):
                r["rank"] = i + 1
                r["gb"] = ((lw - r["w"]) + (r["l"] - ll)) / 2.0
        out[nm] = rows
    return out


def news(team_id=None):
    url = "%s/news?limit=25" % BASE + ("&team=%s" % team_id if team_id else "")
    d = get(url, "news-" + (team_id or "nba"))
    out = []
    for a in d.get("articles", []):
        link = ((a.get("links") or {}).get("web") or {}).get("href", "")
        out.append({"headline": a.get("headline", ""), "description": a.get("description", ""),
                    "published": a.get("published", ""), "link": link})
    return out


def main():
    now = datetime.now(PT)
    issue = now.date()
    if "--date" in sys.argv:
        issue = datetime.strptime(sys.argv[sys.argv.index("--date") + 1], "%Y-%m-%d").date()
    games_day = issue - timedelta(days=1)

    # ESPN's scoreboard date is US Eastern; a late Pacific game still falls on the same date.
    games = [g for g in scoreboard(games_day) if g.get("date") == games_day.isoformat()]
    today = scoreboard(issue)
    tomorrow = scoreboard(issue + timedelta(days=1))

    facts = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "issue_date": issue.isoformat(), "games_date": games_day.isoformat(),
             "games": games, "favs": {}, "standings": standings(),
             "schedule": [{"date": issue.isoformat(), "games": today},
                          {"date": (issue + timedelta(days=1)).isoformat(), "games": tomorrow}],
             "news": {"nba": news()}, "errors": errors}

    sched_now = datetime.combine(issue, datetime.min.time(), PT)
    for a, tid in FAVS.items():
        g = next((x for x in games if a in ((x.get("home") or {}).get("abbr"), (x.get("away") or {}).get("abbr"))), None)
        past, nxt = team_schedule(a, tid, sched_now)
        conf = "West"
        row = next((r for c in facts["standings"].values() for r in c if r["abbr"] == a), None)
        fav = {"played": bool(g and g.get("completed")), "game": None, "last": past, "next": nxt,
               "record": "%d-%d" % (row["w"], row["l"]) if row else "", "rank": row["rank"] if row else None,
               "conf": conf}
        if g and g.get("completed"):
            fav["game"] = box(g["id"], a)
        facts["favs"][a] = fav
        facts["news"][a] = news(tid)

    facts["errors"] = errors
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "facts.json"), "w") as f:
        json.dump(facts, f, indent=1, ensure_ascii=False)
    print("issue %s: %d games, %d errors" % (facts["issue_date"], len(games), len(errors)))
    for e in errors:
        print("  ERROR", e)
    if not games and not facts["standings"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
