#!/usr/bin/env python3
"""Parse data/source/results-*.txt into data/results.json.

Source format (one block per competition, blank line between blocks):

    # YYYY-MM-DD | DAY AS WRITTEN | COMPETITION NAME
    ## SECTION NAME            (optional: division, tees, prize category)
    1. NAMES - SCORE           (placing)
    - LABEL - WINNER           (prize line, e.g. nearest the pin)
    > NOTE                     (free text: cancellations, holes in one)
    2s: NAMES                  (twos)
"""
import datetime as dt
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAYS = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]


def parse_placing(text):
    m = re.match(r"^(\d+)\.\s+(.*)$", text)
    pos, rest = int(m.group(1)), m.group(2).strip()
    team = None
    tm = re.match(r"^(TEAM [^:]+):\s*(.*)$", rest)
    if tm:
        team, rest = tm.group(1).title(), tm.group(2)
    score, countback = None, False
    sm = re.match(r"^(.*?)\s+-\s+(.+)$", rest)
    if sm:
        rest, score = sm.group(1), sm.group(2).strip()
        if re.search(r"\bC/B\b", score):
            countback = True
            score = re.sub(r"\s*C/B\b", "", score).strip()
        score = re.sub(r"\s+", " ", score)
    names = [n.strip() for n in rest.split(",") if n.strip()]
    item = {"pos": pos, "names": names}
    if team:
        item["team"] = team
    if score:
        item["score"] = score
    if countback:
        item["countback"] = True
    return item


def parse_file(path, warnings):
    comps = []
    cur = None
    sec = None
    for lineno, raw in enumerate(open(path, encoding="utf-8"), 1):
        line = raw.strip()
        if not line:
            continue
        where = f"{os.path.basename(path)}:{lineno}"
        if line.startswith("# "):
            date_s, day_s, name = [p.strip() for p in line[2:].split("|", 2)]
            date = dt.date.fromisoformat(date_s)
            cur = {"date": date_s, "name": name, "sections": [], "twos": None, "notes": []}
            sec = None
            comps.append(cur)
            first = day_s.split()[0].split("/")[0]
            if first in DAYS and DAYS[date.weekday()] != first:
                warnings.append(f"{where} {date_s} is a {DAYS[date.weekday()]}, source says {day_s}")
            if len(day_s.split()) > 1 and first in DAYS:
                warnings.append(f"{where} {date_s}: date adjusted from source heading '{day_s}'")
        elif cur is None:
            raise SystemExit(f"{where}: content before first heading")
        elif line.startswith("## "):
            sec = {"title": line[3:].strip(), "placings": [], "prizes": []}
            cur["sections"].append(sec)
        elif line.startswith("> "):
            cur["notes"].append(line[2:].strip())
        elif line.lower().startswith("2s:"):
            cur["twos"] = line[3:].strip()
        else:
            if sec is None:
                sec = {"title": None, "placings": [], "prizes": []}
                cur["sections"].append(sec)
            if re.match(r"^\d+\.\s", line):
                sec["placings"].append(parse_placing(line))
            elif line.startswith("- "):
                sec["prizes"].append(line[2:].strip())
            else:
                raise SystemExit(f"{where}: cannot parse line: {line}")
    return comps


def main():
    warnings = []
    comps = []
    for path in sorted(glob.glob(os.path.join(ROOT, "data", "source", "results-*.txt"))):
        comps.extend(parse_file(path, warnings))
    comps.sort(key=lambda c: c["date"], reverse=True)
    seen = {}
    for c in comps:
        key = (c["date"], c["name"])
        if key in seen:
            raise SystemExit(f"duplicate competition {key}")
        seen[key] = True
        c["year"] = int(c["date"][:4])
        c["cancelled"] = any("CANCEL" in n for n in c["notes"]) and not any(s["placings"] for s in c["sections"])
        for s in c["sections"]:
            if not s["prizes"]:
                del s["prizes"]
        if not c["notes"]:
            del c["notes"]
        if not c["twos"]:
            del c["twos"]
    out = os.path.join(ROOT, "data", "results.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"competitions": comps}, f, ensure_ascii=False, indent=1)
    years = sorted({c["year"] for c in comps}, reverse=True)
    print(f"{len(comps)} competitions, years {years}")
    for y in years:
        print(f"  {y}: {sum(1 for c in comps if c['year'] == y)}")
    for w in warnings:
        print("WARN", w)


if __name__ == "__main__":
    main()
