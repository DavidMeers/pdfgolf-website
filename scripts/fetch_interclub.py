"""Refresh the Interclub Algarve league tables from interclubalgarve.com.

Reads https://interclubalgarve.com/leaderboard/ and writes data/interclub_table.json,
which build_site.py shows on the Leagues and knockouts page.

If the site can't be reached, or the page doesn't look the way we expect, the
existing data file is left alone so the build carries on with the last good copy.

Run:  python scripts/fetch_interclub.py            (download and refresh)
      python scripts/fetch_interclub.py page.html  (parse a saved copy, for testing)
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.request
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "interclub_table.json")
URL = "https://interclubalgarve.com/leaderboard/"
NUM = re.compile(r"^-?\d+$")


class Tokens(HTMLParser):
    """Flattens the page into a list of text pieces, noting which link each sits in."""

    def __init__(self):
        super().__init__()
        self.out, self.href, self.skip = [], None, 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.skip += 1
        if tag == "a":
            self.href = dict(attrs).get("href") or ""

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self.skip = max(0, self.skip - 1)
        if tag == "a":
            self.href = None

    def handle_data(self, data):
        if self.skip:
            return
        for piece in data.split("\n"):
            t = " ".join(piece.split())
            if t:
                self.out.append((t, self.href))


def parse(html):
    p = Tokens()
    p.feed(html)
    toks = p.out
    divisions, div = {}, None
    i = 0
    while i < len(toks):
        text, href = toks[i]
        m = re.fullmatch(r"Division (\d)", text)
        if m and not href:
            div = int(m.group(1))
            divisions.setdefault(div, [])
        elif href and "/teams/" in href and div:
            slug = href.rstrip("/").rsplit("/", 1)[-1]
            nums, j = [], i + 1
            while j < len(toks) and len(nums) < 19:
                if NUM.match(toks[j][0]):
                    nums.append(int(toks[j][0]))
                elif toks[j][1] and "/teams/" in toks[j][1]:
                    break
                j += 1
            if len(nums) == 19:
                h, a, o = nums[0:5], nums[5:12], nums[12:19]
                divisions[div].append({
                    "team": text, "slug": slug,
                    "home": dict(zip(["played", "won", "lost", "drawn", "points"], h)),
                    "away": dict(zip(["played", "won", "lost", "drawn", "points", "bonus", "total"], a)),
                    "overall": dict(zip(["played", "won", "lost", "drawn", "points", "bonus", "total"], o)),
                })
            i = j
            continue
        i += 1
    # Each team appears once per division; drop any accidental repeats
    clean = []
    for n in sorted(divisions):
        seen, teams = set(), []
        for t in divisions[n]:
            if t["slug"] not in seen:
                seen.add(t["slug"])
                teams.append(dict(t, pos=len(teams) + 1))
        if teams:
            clean.append({"division": n, "teams": teams})
    return clean


def looks_right(divs):
    if len(divs) < 2 or any(len(d["teams"]) < 4 for d in divs):
        return False
    for d in divs:
        for t in d["teams"]:
            o = t["overall"]
            if o["total"] != o["points"] + o["bonus"]:
                return False
    return any(t["slug"] == "parque-da-floresta" for d in divs for t in d["teams"])


def main():
    if len(sys.argv) > 1:
        html = open(sys.argv[1], encoding="utf-8").read()
    else:
        try:
            req = urllib.request.Request(URL, headers={"User-Agent": "pdfgolf.com league table refresh"})
            html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
        except Exception as e:
            print(f"Interclub: couldn't reach the league site ({e}); keeping the last saved tables.")
            return
    divs = parse(html)
    if not looks_right(divs):
        print("Interclub: the league page didn't look as expected; keeping the last saved tables.")
        return
    old = {}
    if os.path.exists(OUT):
        old = json.load(open(OUT, encoding="utf-8"))
    data = {"source": URL, "checked": dt.date.today().isoformat(), "divisions": divs}
    if old.get("divisions") == divs:
        data["changed"] = old.get("changed", data["checked"])
    else:
        data["changed"] = data["checked"]
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    print(f"Interclub: saved {sum(len(d['teams']) for d in divs)} teams across {len(divs)} divisions.")


if __name__ == "__main__":
    main()
