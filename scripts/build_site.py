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
    {"id": "competitions", "label": "Leagues & Knockouts", "href": "competitions/"},
    {"id": "honours", "label": "Honours", "href": "honours/"},
    {"id": "handicaps", "label": "Handicaps", "href": "handicaps/"},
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

    # Current captain: the latest entry on the Club Captains honours list
    _hon = json.load(open(os.path.join(ROOT, "data", "honours.json"), encoding="utf-8"))
    _caps = next(t for t in _hon["trophies"] if t["trophy"] == "CLUB CAPTAINS")["entries"]
    captain_surname = _caps[-1]["Name"].split()[-1].title()

    def render(template, path, page_id, **ctx):
        ctx.setdefault("captain_surname", captain_surname)
        depth = path.count("/")
        root = "../" * depth
        site_url = os.environ.get("SITE_URL", "https://davidmeers.github.io/pdfgolf-website/").rstrip("/") + "/"
        html = env.get_template(template).render(root=root, nav=NAV, page_id=page_id, build_id=build_id,
                                                 site_url=site_url, page_path=path, **ctx)
        # Links to other websites open in a new tab
        own = ("pdfgolf.com", "davidmeers.github.io")
        def _ext(m):
            tag, href = m.group(0), m.group(1)
            if any(o in href for o in own) or "target=" in tag:
                return tag
            return tag[:-1] + ' target="_blank" rel="noopener">'
        import re as _rx
        html = _rx.sub(r'<a\s[^>]*?href="(https?://[^"]+)"[^>]*>', _ext, html)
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
    # Fixtures: grouped by month, with links to results already posted
    by_date = {c["date"]: c for c in comps}
    months = []
    for f in fixtures:
        r = by_date.get(f["date"])
        if r and f["past"]:
            f["result_url"] = "results/" if r["year"] == years[0] else f"results/{r['year']}/"
        m = f["d"].strftime("%B %Y")
        if not months or months[-1][0] != m:
            months.append((m, []))
        months[-1][1].append(f)
    events = json.load(open(os.path.join(ROOT, "data", "events.json"), encoding="utf-8"))
    for m in events["months"]:
        for e in m["items"]:
            a = dt.date.fromisoformat(e["date"])
            b = dt.date.fromisoformat(e.get("end", e["date"]))
            e["when"] = f"{a.strftime('%a')} {a.day}" if a == b else f"{a.strftime('%a')} {a.day} to {b.strftime('%a')} {b.day}"
    render("fixtures.html", "fixtures/", "fixtures", title="Fixtures", months=months, events=events)

    # Honours
    import re as _re
    honours = json.load(open(os.path.join(ROOT, "data", "honours.json"), encoding="utf-8"))
    boards = {os.path.basename(p)[:-4] for p in os.listdir(os.path.join(ROOT, "static", "img", "honours")) if not p.endswith("-sm.jpg")}
    trophies = []
    for t in honours["trophies"]:
        name = nice_title(t["trophy"].replace("70'S", "70s"))
        slug = _re.sub(r"[^a-z0-9]+", "-", t["trophy"].lower()).strip("-")
        board = next((b for b in boards if b.rstrip("-i") == slug.rstrip("-i") or b == slug), None)
        entries = t["entries"]
        latest = entries[-1] if entries else None
        trophies.append({"name": name, "slug": slug, "board": board, "columns": t["columns"], "entries": entries,
                         "entries_desc": list(reversed(entries)), "first": entries[0]["year"] if entries else "",
                         "latest": (latest["year"] + ", " + " / ".join(latest[c] for c in t["columns"] if latest.get(c))) if latest else ""})
    trophies.sort(key=lambda t: t["name"])
    render("honours.html", "honours/", "honours", title="Honours boards", trophies=trophies)

    # Course
    gallery = ["hole-01", "hole-03", "hole-10", "hole-18"] + [f"course-{i:02d}" for i in range(1, 18)]
    videos = [{"title": "Holes 1 to 9", "id": "r4n-mDnz4p4", "poster": "hole-01-sm.jpg"},
              {"title": "Holes 10 to 18", "id": "wOyNGwxd460", "poster": "hole-10-sm.jpg"}]
    render("course.html", "course/", "course", title="The course", gallery=gallery, videos=videos)

    # Club data pages
    club = json.load(open(os.path.join(ROOT, "data", "club.json"), encoding="utf-8"))
    for m in club["interclub"]["league"]:
        d = dt.date.fromisoformat(m["date"])
        m["date_short"] = f"{d.strftime('%a')} {d.day} {d.strftime('%b')}"
    render("competitions.html", "competitions/", "competitions", title="Leagues and knockouts", club=club)
    render("membership.html", "membership/", "membership", title="Membership")
    render("contact.html", "contact/", "contact", title="Contact", club=club)
    secretary = next(c for c in club["committee"] if c["role"] == "Handicaps")
    render("handicaps.html", "handicaps/", "handicaps", title="Handicaps", secretary=secretary)

    # Captain's Chat
    import glob as _glob
    import re as _re2
    from markupsafe import escape as _esc
    posts = []
    for f in _glob.glob(os.path.join(ROOT, "data", "news", "*.json")):
        posts.append(json.load(open(f, encoding="utf-8")))
    posts.sort(key=lambda p: p["date"], reverse=True)

    def link_html(text, root):
        def rep(m):
            href, label = m.group(1), m.group(2)
            href = href.replace("@@ROOT@@", root)
            ext = href.startswith("http")
            return f'<a href="{_esc(href)}"{" rel=\"noopener\"" if ext else ""}>{_esc(label)}</a>'
        parts = _re2.split(r"(\[\[[^|\]]+\|[^\]]*\]\])", text)
        out = ""
        for part in parts:
            m = _re2.match(r"\[\[([^|\]]+)\|([^\]]*)\]\]", part)
            out += rep(m) if m else str(_esc(part))
        return out

    for p in posts:
        d = dt.date.fromisoformat(p["date"])
        p["date_long"] = date_long(d)
        thumb = f"static/img/news/{p['slug']}/thumb.jpg"
        p["thumb"] = thumb if os.path.exists(os.path.join(ROOT, thumb)) else None
        first_p = next((b["html"] for b in p["blocks"] if b["type"] == "p" and len(b["html"]) > 80), "")
        plain = _re2.sub(r"\[\[[^|\]]+\|([^\]]*)\]\]", r"\1", first_p)
        p["excerpt"] = (plain[:200].rsplit(" ", 1)[0] + "...") if len(plain) > 200 else plain
        groups = []
        for b in p["blocks"]:
            t = b["type"]
            if t == "img":
                if groups and groups[-1]["type"] == "gallery":
                    groups[-1]["items"].append(b)
                else:
                    groups.append({"type": "gallery", "items": [b]})
            elif t == "li":
                if groups and groups[-1]["type"] == "ul":
                    groups[-1]["items"].append(b["html"])
                else:
                    groups.append({"type": "ul", "items": [b["html"]]})
            elif t == "h":
                groups.append({"type": "h", "text": b["text"]})
            else:
                groups.append({"type": "p", "html": b["html"]})
        p["groups_raw"] = groups
        srcs = {b.get("src") for b in p["blocks"] if b["type"] == "img"}
        p["show_cover"] = bool(p.get("cover")) and p["cover"] not in srcs

    # Match each post's author to their captaincy year from the honours board list
    cap_entries = next(t for t in honours["trophies"] if t["trophy"] == "CLUB CAPTAINS")["entries"]

    def captain_year(author):
        surname = author.split()[-1].upper()
        first = author.split()[0][0].upper()
        hits = [e for e in cap_entries if e.get("Name", "").upper().split()[-1] == surname
                and e["Name"].upper().lstrip()[0] == first]
        return hits[-1]["year"] if hits else None

    sections = []
    for p in posts:
        p["captain_year"] = captain_year(p["author"])
        key = (p["captain_year"], p["author"])
        if not sections or sections[-1]["key"] != key:
            sections.append({"key": key, "year": p["captain_year"], "author": p["author"], "posts": []})
        sections[-1]["posts"].append(p)
    for sec in sections:
        sec["id"] = f"captain-{sec['year'] or sec['author'].lower().replace(' ', '-')}"
        dates = [q["date"][:4] for q in sec["posts"]]
        sec["range"] = dates[-1] if dates[-1] == dates[0] else f"{dates[-1]} to {dates[0]}"
    render("news.html", "news/", "news", title="Captain's Chat",
           description="News, results and goings-on from the Floresta Parque Golf Club Captain.", posts=posts, sections=sections)
    for i, p in enumerate(posts):
        root2 = "../../"
        post = dict(p)
        post["groups"] = []
        for g in p["groups_raw"]:
            g = dict(g)
            if g["type"] == "p":
                g["html"] = link_html(g["html"], root2)
            elif g["type"] == "ul":
                g["items"] = [link_html(x, root2) for x in g["items"]]
            post["groups"].append(g)
        render("post.html", f"news/{p['slug']}/", "news", title=p["title"], description=p["excerpt"], post=post,
               newer=posts[i - 1] if i > 0 else None, older=posts[i + 1] if i + 1 < len(posts) else None)

    blurbs = {}
    for item in NAV:
        if item["id"] in blurbs:
            render("placeholder.html", item["href"], item["id"], title=item["label"], blurb=blurbs[item["id"]])
    print(f"Built {OUT}: home, results for {years}, placeholders")


if __name__ == "__main__":
    main()
