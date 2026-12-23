#!/usr/bin/env python3
"""Check data/stories.json before it is pushed. Prints problems; exits 1 if any."""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
probs = []


def need(cond, msg):
    if not cond:
        probs.append(msg)


try:
    facts = json.load(open(os.path.join(ROOT, "data", "facts.json")))
    s = json.load(open(os.path.join(ROOT, "data", "stories.json")))
except Exception as e:
    print("Cannot read JSON:", e)
    sys.exit(1)

need(s.get("issue_date") == facts.get("issue_date"),
     "issue_date %s does not match facts.json %s" % (s.get("issue_date"), facts.get("issue_date")))
nd = s.get("number_of_day") or {}
need(nd.get("value") and nd.get("text"), "number_of_day needs value and text")
need(len(str(nd.get("value", ""))) <= 9, "number_of_day.value must be short (9 characters max)")


def text_ok(where, t, limit):
    if not isinstance(t, str):
        probs.append("%s must be text" % where)
        return
    need(len(t) <= limit, "%s is too long (%d > %d characters)" % (where, len(t), limit))
    need("<" not in t and ">" not in t, "%s must not contain HTML or < >" % where)
    need(t.count("**") % 2 == 0, "%s has unbalanced ** bold markers" % where)


def article(key, a, kind=None):
    if not isinstance(a, dict):
        probs.append("%s is missing" % key)
        return
    if kind:
        need(a.get("kind") == kind, "%s.kind should be %s" % (key, kind))
    for f in ("headline", "kicker", "dek", "toc"):
        need(a.get(f), "%s.%s is missing" % (key, f))
    text_ok(key + ".headline", a.get("headline", ""), 90)
    text_ok(key + ".dek", a.get("dek", ""), 420)
    text_ok(key + ".toc", a.get("toc", ""), 45)
    secs = a.get("sections") or []
    need(1 <= len(secs) <= 5, "%s needs 1 to 5 sections" % key)
    words = len(a.get("dek", "").split())
    for i, sec in enumerate(secs):
        w = "%s.sections[%d]" % (key, i)
        for j, p in enumerate(sec.get("paragraphs") or []):
            text_ok("%s.paragraphs[%d]" % (w, j), p, 650)
            words += len(p.split())
        for st in sec.get("stats") or []:
            need(st.get("value") is not None and st.get("label"), w + " stats need value and label")
        bars = sec.get("bars")
        if bars:
            for r in bars.get("rows") or []:
                need(isinstance(r.get("value"), (int, float)), w + " bar values must be numbers")
        for m in sec.get("math") or []:
            need(m.get("label") and m.get("value") is not None, w + " math rows need label and value")
    need(words <= 450, "%s is too long overall (%d words, keep under 450)" % (key, words))


for team in ("POR", "GSW"):
    played = (facts.get("favs", {}).get(team) or {}).get("played")
    article(team, s.get(team), "recap" if played else "feature")
article("story", s.get("story"))
need((s.get("story") or {}).get("sources"), "story.sources should list where the facts came from")

lab = s.get("stat_lab") or []
need(2 <= len(lab) <= 3, "stat_lab needs 2 or 3 items")
for i, x in enumerate(lab):
    w = "stat_lab[%d]" % i
    need(x.get("title"), w + ".title is missing")
    math_text = " ".join([x.get("formula", "")] + list(x.get("work") or []) + list(x.get("steps") or []))
    need("(" not in math_text and ")" not in math_text,
         w + " uses parentheses; 4th-5th grade level means one operation at a time, no parentheses")
    need(not re.search(r"\d\s*[+\-−×÷*/]\s*\d+\s*[+\-−×÷*/]\s*\d", math_text.replace("× 100", "")),
         w + " chains two operations in one line; split it into steps")
    t = x.get("try_it")
    if t:
        need(t.get("question") and t.get("answer"), w + ".try_it needs question and answer")

if probs:
    print("PROBLEMS:")
    for p in probs:
        print(" -", p)
    sys.exit(1)
print("stories.json OK for", s.get("issue_date"))
