#!/usr/bin/env python3
"""Build the static site into public/ from templates/, data/ and static/."""
import datetime as dt
import json
import os
import shutil
import sys

from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "public")

NAV = [
    {"id": "results", "label": "Results", "href": "results/"},
    {"id": "fixtures", "label": "Fixtures", "href": "fixtures/"},
    {"id": "honours", "label": "Honours", "href": "honours/"},
    {"id": "course", "label": "The Course", "href": "course/"},
    {"id": "membership", "label": "Membership", "href": "membership/"},
    {"id": "news", "label": "Captain's Chat", "href": "news/"},
    {"id": "contact", "label": "Contact", "href": "contact/"},
]

SMALL_WORDS = {"and", "of", "the", "vs", "v", "da", "de", "in"}
KEEP_UPPER = {"W/Y/R", "Y/Y/R", "AM", "II", "III", "XI", "20/20", "4", "7"}


def nice_title(s):
    if s is None:
        return None
    words = []
    for i, w in enumerate(s.split()):
        if w in KEEP_UPPER:
            words.append(w if w not in {"AM"} else "Am")
        elif i and w.lower() in SMALL_WORDS:
            words.append(w.lower())
        else:
            words.append(w.capitalize() if "'" not in w else w[0] + w[1:].lower())
    return " ".join(words).replace("Taça", "Taça").replace("Am Am", "Am Am")


def date_long(d):
    return f"{d.strftime('%A')} {d.day} {d.strftime('%B %Y')}"


def prepare_results():
    data = json.load(open(os.path.join(ROOT, "data", "results.json"), encoding="utf-8"))
    comps = data["competitions"]
    for c in comps:
        d = dt.date.fromisoformat(c["date"])
        c["display_name"] = c["name"]
        c["date_long"] = date_long(d)
        c["month"] = d.strftime("%B %Y")
        for s in c["sections"]:
            s["title_display"] = nice_title(s["title"])
        names = [n for s in c["sections"] for p in s["placings"] for n in p["names"]]
        names += [pz for s in c["sections"] for pz in s.get("prizes", [])]
        c["search"] = " ".join(names + [c.get("twos", "")]).upper()
    return comps


def prepare_fixtures(today):
    data = json.load(open(os.path.join(ROOT, "data", "fixtures.json"), encoding="utf-8"))
    out = []
    for f in data["fixtures"]:
        d = dt.date.fromisoformat(f["date"])
        end = dt.date.fromisoformat(f.get("end", f["date"]))
        f = dict(f)
        f["d"] = d
        f["past"] = end < today
        f["dow"] = d.strftime("%a")
        f["day"] = d.day if end == d else f"{d.day}-{end.day}"
        f["mon"] = d.strftime("%b")
        f["tees_text"] = data["tees_key"].get(f.get("tees"), "")
        out.append(f)
    return data, out


def main():
    today = dt.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else dt.date.today()
    env = Environment(loader=FileSystemLoader(os.path.join(ROOT, "templates")), autoescape=select_autoescape(["html"]),
                      trim_blocks=True, lstrip_blocks=True)
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(os.path.join(ROOT, "static"), os.path.join(OUT, "static"))
    build_id = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M")

    def render(template, path, page_id, **ctx):
        depth = path.count("/")
        root = "../" * depth
        html = env.get_template(template).render(root=root, nav=NAV, page_id=page_id, build_id=build_id, **ctx)
        if os.environ.get("PREVIEW"):
            import re
            html = re.sub(r'href="((?:\.\./)*)([a-z0-9/-]*/)?"', lambda m: f'href="{m.group(1)}{m.group(2) or ""}index.html"', html)
        full = os.path.join(OUT, path, "index.html") if path else os.path.join(OUT, "index.html")
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as fh:
            fh.write(html)

    comps = prepare_results()
    played = [c for c in comps if not c["cancelled"]]
    years = sorted({c["year"] for c in comps}, reverse=True)
    fx_data, fixtures = prepare_fixtures(today)
    upcoming = [f for f in fixtures if not f["past"]][:4]

    render("index.html", "", "home", latest=played[0], upcoming=upcoming)
    for y in years:
        path = "results" if y == years[0] else f"results/{y}"
        render("results.html", path + "/", "results", title=f"Results {y}", year=y, years=years,
               comps=[c for c in comps if c["year"] == y])
    blurbs = {
        "fixtures": "The full fixture list for the season, with tees and start details for every competition.",
        "honours": "The club's honours boards, with trophy winners going back to 1987.",
        "course": "The course, front nine and back nine videos, the photo gallery and the local rules.",
        "membership": "Full and associate membership, what's included and how to join.",
        "news": "Captain's Chat, the club newsletter.",
        "contact": "Committee contacts, the club email address and how to find us.",
    }
    for item in NAV:
        if item["id"] in blurbs:
            render("placeholder.html", item["href"], item["id"], title=item["label"], blurb=blurbs[item["id"]])
    print(f"Built {OUT}: home, results for {years}, placeholders")


if __name__ == "__main__":
    main()
