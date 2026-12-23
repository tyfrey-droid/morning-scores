#!/usr/bin/env python3
"""Fetch NBA "buzz" for the daily writer: recent podcast episodes and social posts.

Writes data/buzz.json. Never fails the workflow: problems go in "errors".
Sources:
  - Podcasts: feed URL found through Apple's public podcast search, then the
    show's RSS feed. Keeps episodes from the last 3 days (title + show notes).
  - Bluesky: public search for top posts about the league and the two teams.
Reddit and X are not used (not accessible to this project).
"""
import html, json, os, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOW = datetime.now(timezone.utc)
SINCE = NOW - timedelta(days=3)
UA = {"User-Agent": "morning-box-score/1.0 (+https://github.com/tyfrey-droid/morning-scores)"}
errors = []

# (group, search term, words that must appear in the show title)
PODCASTS = [
    ("nba", "The Lowe Post", ["lowe post"]),
    ("nba", "The Hoop Collective", ["hoop collective"]),
    ("nba", "The Bill Simmons Podcast", ["bill simmons"]),
    ("nba", "The Ringer NBA Show", ["ringer nba"]),
    ("nba", "Dunc'd On Basketball", ["dunc"]),
    ("nba", "Locked On NBA", ["locked on nba"]),
    ("POR", "Locked On Blazers", ["locked on blazers"]),
    ("POR", "Blazer's Edge podcast", ["blazer"]),
    ("POR", "Rip City Report", ["rip city"]),
    ("GSW", "Locked On Warriors", ["locked on warriors"]),
    ("GSW", "Dubs Talk", ["dubs talk"]),
    ("GSW", "Warriors Plus Minus", ["warriors plus minus"]),
    ("GSW", "The TK Show", ["tk show"]),
]
BSKY = [("nba", "NBA"), ("POR", "Blazers"), ("GSW", "Warriors")]


def get(url, raw=False):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        b = r.read()
    return b if raw else json.loads(b.decode("utf-8"))


def clean(s, n=700):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    s = re.sub(r"https?://\S+", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:n]


def podcasts():
    out = []
    for group, term, must in PODCASTS:
        try:
            q = urllib.parse.urlencode({"media": "podcast", "entity": "podcast", "limit": 8, "term": term})
            res = get("https://itunes.apple.com/search?" + q).get("results", [])
            show = next((r for r in res if all(m in (r.get("collectionName") or "").lower() for m in must)), None)
            if not show or not show.get("feedUrl"):
                errors.append("podcast not found: " + term)
                continue
            root = ET.fromstring(get(show["feedUrl"], raw=True))
            eps = []
            for it in root.iter("item"):
                pd = it.findtext("pubDate")
                try:
                    dt = parsedate_to_datetime(pd)
                except Exception:
                    continue
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                if dt < SINCE:
                    continue
                desc = it.findtext("{http://www.itunes.com/dtds/podcast-1.0.dtd}summary") or it.findtext("description") or ""
                eps.append({"title": clean(it.findtext("title"), 200), "published": dt.isoformat(),
                            "notes": clean(desc)})
                if len(eps) >= 4:
                    break
            out.append({"group": group, "show": show.get("collectionName"), "episodes": eps})
            time.sleep(0.5)
        except Exception as e:
            errors.append("podcast %s: %s" % (term, e))
    return out


def bluesky():
    out = []
    for group, q in BSKY:
        try:
            p = urllib.parse.urlencode({"q": q, "sort": "top", "limit": 40, "lang": "en",
                                        "since": SINCE.strftime("%Y-%m-%dT%H:%M:%SZ")})
            d = get("https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts?" + p)
            posts = []
            for it in d.get("posts", []):
                rec = it.get("record") or {}
                likes = it.get("likeCount", 0) or 0
                if likes < 15:
                    continue
                a = it.get("author") or {}
                posts.append({"author": a.get("displayName") or a.get("handle"), "handle": a.get("handle"),
                              "text": clean(rec.get("text"), 400), "likes": likes,
                              "reposts": it.get("repostCount", 0), "created": rec.get("createdAt")})
            posts.sort(key=lambda x: -x["likes"])
            out.append({"group": group, "query": q, "posts": posts[:15]})
        except Exception as e:
            errors.append("bluesky %s: %s" % (q, e))
    return out


def main():
    buzz = {"generated": NOW.isoformat(timespec="seconds"), "window_days": 3,
            "podcasts": podcasts(), "bluesky": bluesky(), "errors": errors}
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "buzz.json"), "w") as f:
        json.dump(buzz, f, indent=1, ensure_ascii=False)
    n = sum(len(p["episodes"]) for p in buzz["podcasts"])
    m = sum(len(b["posts"]) for b in buzz["bluesky"])
    print("buzz: %d shows, %d episodes, %d social posts, %d errors" % (len(buzz["podcasts"]), n, m, len(errors)))
    for e in errors:
        print("  ERROR", e)


if __name__ == "__main__":
    main()
