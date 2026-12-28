#!/usr/bin/env python3
"""Build the static site into public/ from templates/, data/ and static/."""
import datetime as dt
import collections
import glob
import json
from urllib.parse import quote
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
    {"id": "latest", "label": "Latest News", "href": "latest/"},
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
        # Competitions with a page of their own (e.g. /xmas-hamper-2026/) link to it from their results board
        for page_json in glob.glob(os.path.join(ROOT, "data", "xmas-hamper-[0-9][0-9][0-9][0-9].json")):
            if json.load(open(page_json, encoding="utf-8")).get("date") == c["date"]:
                c["more"] = {"href": os.path.basename(page_json)[:-5] + "/", "text": "Full leaderboard, scorecards and photos"}
        for s in c["sections"]:
            s["title_display"] = nice_title(s["title"])
        names = [n for s in c["sections"] for p in s["placings"] for n in p["names"]]
        names += [pz for s in c["sections"] for pz in s.get("prizes", [])]
        c["search"] = " ".join(names + [c.get("twos", "")]).upper()
    return comps


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def initials_name(n):
    import re as _re
    w = n.split()
    out = " ".join([w[0] if len(w[0]) == 1 else w[0].capitalize()] + [x.capitalize() if "'" not in x else x[0] + x[1:2] + x[2:].capitalize() for x in w[1:]]) if len(w) > 1 else n.title()
    return _re.sub(r"\bMc([a-z])", lambda m: "Mc" + m.group(1).upper(), out)


def _unused_initials_name(n):
    w = n.split()
    return " ".join([w[0]] + [x.capitalize() if "'" not in x else x[0] + x[1:2] + x[2:].capitalize() for x in w[1:]]) if len(w) > 1 else n.title()


def player_profile(pc, played, honours, club):
    import re as _re
    key = pc["key"]
    rows, twos, prizes = [], 0, []
    partners = collections.Counter()
    by_year = collections.defaultdict(lambda: {"placed": 0, "wins": 0, "twos": 0})
    for c in played:
        y = c["year"]
        for s in c["sections"]:
            for pl in s["placings"]:
                names = [n.upper() for n in pl["names"]]
                if key not in names:
                    continue
                others = [initials_name(n) for n in pl["names"] if n.upper() != key and "COMMITTEE" not in n.upper()]
                partners.update(others)
                rows.append({"date": c["date"], "date_short": dt.date.fromisoformat(c["date"]).strftime("%-d %b %Y"),
                             "comp": nice_title(c["name"]), "section": s["title_display"], "pos": pl["pos"],
                             "pos_text": ordinal(pl["pos"]), "with": ", ".join(others), "score": (pl.get("score") or "").replace(" PTS", " pts").replace(" NETT", " nett"),
                             "single": len(pl["names"]) == 1, "raw_score": pl.get("score") or "", "comp_raw": c["name"],
                             "section_raw": s["title"] or ""})
                by_year[y]["placed"] += 1
                by_year[y]["wins"] += pl["pos"] == 1
            for z in s.get("prizes", []):
                if key in z.upper():
                    prizes.append({"year": y, "text": z})
        for m in _re.finditer(_re.escape(key) + r"(?: X(\d))?", (c.get("twos") or "").upper()):
            n = int(m.group(1) or 1)
            twos += n
            by_year[y]["twos"] += n
    # Best rounds from individual results
    stab = [r for r in rows if r["single"] and "PTS" in r["raw_score"] and int(r["raw_score"].split()[0]) <= 50]
    medal = [r for r in rows if r["single"] and "MEDAL" in r["comp_raw"] and _re.match(r"^\d+( NETT)?$", r["raw_score"])]
    best = []
    if stab:
        b = max(stab, key=lambda r: int(r["raw_score"].split()[0]))
        best.append({"label": "Best Stableford", "value": b["raw_score"].split()[0], "unit": "pts", "where": f"{b['comp']}, {b['date_short']}"})
    if medal:
        b = min(medal, key=lambda r: int(r["raw_score"].split()[0]))
        best.append({"label": "Best medal round", "value": b["raw_score"].split()[0], "unit": "nett", "where": f"{b['comp']}, {b['date_short']}"})
    # Honours board entries
    hon = []
    for t in honours:
        for e in t["entries"]:
            for col, val in e.items():
                if col == "year" or not isinstance(val, str):
                    continue
                if any(h in val for h in pc["honours"]):
                    names = [initials_name(x.strip().replace(".", "")) for x in _re.split(r",|&", val)]
                    mine = [n for n in names if n.upper().replace(".", "") not in {h.upper().replace(".", "") for h in pc["honours"]}]
                    label = {"CLUB CAPTAINS": "Club Captain", "CAPTAINS DAY": "Captain's Day"}.get(t["trophy"], nice_title(t["trophy"]))
                    if col not in ("Winners", "Name"):
                        label += {"Mens": " (men)", "Ladies": " (ladies)"}.get(col, f" ({col.lower()})")
                    hon.append({"year": e["year"], "trophy": label, "with": ", ".join(mine)})
    for pz in prizes:
        txt = pz["text"].upper()
        if "CHAMPION" in txt and "RUNNER" not in txt:
            hon.append({"year": str(pz["year"]), "trophy": "Ladies Club Champion" if "LADIES" in txt else "Club Champion", "with": ""})
    hon.sort(key=lambda h: h["year"], reverse=True)
    role = next((m["role"] for m in club["committee"] if m["name"] in (pc["name"], pc.get("committee_name"))), None)
    leagues = []
    for k, label in (("race_to_budens", "Race to Budens"), ("top_of_the_twos", "Top of the Twos")):
        lg = club.get(k, {})
        r = next((r for r in lg.get("rows", []) if r["name"] == pc.get("league_name")), None)
        if r:
            leagues.append({"label": label, "pos": ordinal(r["pos"]), "value": r["value"], "as_of": lg.get("as_of"),
                            "unit": "points" if k == "top_of_the_twos" else "points behind the leader"})
    years = sorted(by_year, reverse=True)
    maxp = max([by_year[y]["placed"] for y in years] or [1])
    first = min(r["date"] for r in rows) if rows else None
    return {"name": pc["name"], "role": role, "rows": rows, "recent": rows[:12], "twos": twos,
            "placed": len(rows), "wins": sum(r["pos"] == 1 for r in rows), "top3": sum(r["pos"] <= 3 for r in rows),
            "best": best, "honours": hon, "leagues": leagues,
            "partners": partners.most_common(4),
            "years": [{"year": y, **by_year[y], "pct": round(100 * by_year[y]["placed"] / maxp)} for y in years],
            "since": dt.date.fromisoformat(first).strftime("%B %Y") if first else None}


HOLES_IN_ONE = [
    {"year": 2026, "date": "2026", "name": "Oliver Klatt", "hole": "?", "source": "captains-chat-the-5th-instalment"},
    {"year": 2025, "date": "2025", "name": "Malcolm Gower", "hole": "7th", "source": "results"},
    {"year": 2024, "date": "2024", "name": "N Hudson", "hole": "11th", "source": "results"},
    {"year": 2024, "date": "2024", "name": "I Pyeer", "hole": "11th", "source": "results"},
    {"year": 2024, "date": "2024", "name": "Roy Dinsmore", "hole": "5th", "source": "results"},
    {"year": 2024, "date": "2024", "name": "Janice Galloway", "hole": "5th", "source": "captains-chat-march-april-edition-2024"},
]


def full_name_map(club):
    """Map 'D WESSELS' to 'Duane Wessels' where the league and committee lists make it unambiguous."""
    seen = collections.defaultdict(set)
    rows = club["race_to_budens"]["rows"] + club["top_of_the_twos"]["rows"] + club["committee"]
    for r in rows:
        w = r["name"].split()
        if len(w) >= 2:
            seen[(w[0][0] + " " + " ".join(w[1:])).upper()].add(r["name"])
    return {k: next(iter(v)) for k, v in seen.items() if len(v) == 1}


def pretty(n, namemap):
    return namemap.get(n.upper(), initials_name(n))


def _individuals(played, year=None):
    import re as _re
    wins, top3, twos, rounds, comps, people = (collections.Counter(), collections.Counter(), collections.Counter(), [], 0, set())
    for c in played:
        if year and c["year"] != year:
            continue
        comps += 1
        for s in c["sections"]:
            for pl in s["placings"]:
                for n in pl["names"]:
                    n = n.upper()
                    if "COMMITTEE" in n or len(n) < 3:
                        continue
                    people.add(n)
                    if pl["pos"] == 1:
                        wins[n] += 1
                    if pl["pos"] <= 3:
                        top3[n] += 1
                if len(pl["names"]) == 1:
                    rounds.append({"name": pl["names"][0].upper(), "score": pl.get("score") or "", "comp": c["name"],
                                   "date": c["date"], "year": c["year"]})
        for m in _re.finditer(r"([A-Z]+(?: [A-Z']+)+?)(?: X(\d))?(?=,|\.|$)", (c.get("twos") or "").upper()):
            n = m.group(1).strip()
            n = _re.sub(r"^DAY \d+ - ", "", n)
            twos[n] += int(m.group(2) or 1)
            people.add(n)
    return wins, top3, twos, rounds, comps, people


def _stab(rounds):
    import re as _re
    return [r for r in rounds if _re.match(r"^\d+ PTS$", r["score"]) and int(r["score"].split()[0]) <= 50]


def _medal(rounds):
    import re as _re
    return [r for r in rounds if "MEDAL" in r["comp"] and _re.match(r"^\d+( NETT)?$", r["score"]) and 55 <= int(r["score"].split()[0]) <= 80]


def _fmt_round(r, namemap):
    d = dt.date.fromisoformat(r["date"])
    return {"name": pretty(r["name"], namemap), "value": r["score"].split()[0], "comp": nice_title(r["comp"]), "date": d.strftime("%-d %b")}


def _board(counter, namemap, n=8):
    top = counter.most_common(n)
    mx = top[0][1] if top else 1
    out, prev, rank = [], None, 0
    for i, (k, v) in enumerate(top, 1):
        if v != prev:
            rank, prev = i, v
        out.append({"name": pretty(k, namemap), "value": v, "pct": round(100 * v / mx), "rank": rank})
    return out


def season_stats(played, year, namemap):
    wins, top3, twos, rounds, comps, people = _individuals(played, year)
    stab = sorted(_stab(rounds), key=lambda r: -int(r["score"].split()[0]))[:5]
    medal = sorted(_medal(rounds), key=lambda r: int(r["score"].split()[0]))[:5]
    months = collections.Counter(dt.date.fromisoformat(c["date"]).strftime("%b") for c in played if c["year"] == year)
    return {"comps": comps, "players": len(people), "twos_total": sum(twos.values()),
            "wins": _board(wins, namemap), "top3": _board(top3, namemap), "twos": _board(twos, namemap),
            "stab": [_fmt_round(r, namemap) for r in stab], "medal": [_fmt_round(r, namemap) for r in medal]}


def all_time_records(played, namemap):
    years = sorted({c["year"] for c in played})
    recs = []
    best_w = max(((y, *(_individuals(played, y)[0].most_common(1) or [("", 0)])[0]) for y in years), key=lambda t: t[2])
    recs.append({"label": "Most wins in a season", "value": best_w[2], "who": pretty(best_w[1], namemap), "when": str(best_w[0])})
    best_t = max(((y, *(_individuals(played, y)[2].most_common(1) or [("", 0)])[0]) for y in years), key=lambda t: t[2])
    recs.append({"label": "Most twos in a season", "value": best_t[2], "who": pretty(best_t[1], namemap), "when": str(best_t[0])})
    _, _, _, rounds, _, _ = _individuals(played)
    st = max(_stab(rounds), key=lambda r: int(r["score"].split()[0]))
    recs.append({"label": "Best Stableford round", "value": st["score"].split()[0] + " pts", "who": pretty(st["name"], namemap),
                 "when": f"{nice_title(st['comp'])}, {dt.date.fromisoformat(st['date']).strftime('%-d %b %Y')}"})
    md = min(_medal(rounds), key=lambda r: int(r["score"].split()[0]))
    ties = [r for r in _medal(rounds) if r["score"].split()[0] == md["score"].split()[0]]
    if len(ties) > 1:
        recs.append({"label": "Lowest medal round", "value": md["score"].split()[0] + " nett",
                     "who": " and ".join(pretty(r["name"], namemap) for r in ties), "when": "Shared, both in 2026" if all(r["year"] == 2026 for r in ties) else "Shared"})
        md = None
    if md: recs.append({"label": "Lowest medal round", "value": md["score"].split()[0] + " nett", "who": pretty(md["name"], namemap),
                 "when": f"{nice_title(md['comp'])}, {dt.date.fromisoformat(md['date']).strftime('%-d %b %Y')}"}) if md else None
    w, _, tw, _, _, _ = _individuals(played)
    k, v = w.most_common(1)[0]
    recs.append({"label": "Most wins overall", "value": v, "who": pretty(k, namemap), "when": "Since November 2023"})
    k, v = tw.most_common(1)[0]
    recs.append({"label": "Most twos overall", "value": v, "who": pretty(k, namemap), "when": "Since November 2023"})
    return recs


def build_prototypes(render, played, club):
    # Season stats and records (prototype, not linked from the menu yet)
    stats_years = sorted({c["year"] for c in played}, reverse=True)
    namemap = full_name_map(club)
    records = all_time_records(played, namemap)
    for y in stats_years:
        path = "stats/" if y == stats_years[0] else f"stats/{y}/"
        render("stats.html", path, "results", title=f"Season stats {y}",
               description=f"Season stats and club records for {y} at Floresta Parque Golf Club.",
               year=y, years=stats_years, s=season_stats(played, y, namemap), records=records,
               holes=[h for h in HOLES_IN_ONE if h["year"] == y] if y != stats_years[0] else HOLES_IN_ONE)

    # Player profiles (prototype: only players listed in data/players.json)
    players_cfg = json.load(open(os.path.join(ROOT, "data", "players.json"), encoding="utf-8"))["players"]
    honours_all = json.load(open(os.path.join(ROOT, "data", "honours.json"), encoding="utf-8"))["trophies"]
    for pc in players_cfg:
        render("player.html", f"players/{pc['slug']}/", "results", title=pc["name"],
               description=f"Club results, honours and season standings for {pc['name']} at Floresta Parque Golf Club.",
               p=player_profile(pc, played, honours_all, club))


def write_calendar(path, fixtures, fx_data, events):
    """Write an iCalendar feed of club fixtures and next year's events (all-day entries)."""
    import re as _re
    def esc(t):
        return t.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
    def fold(line):
        out, b = [], line.encode("utf-8")
        while len(b) > 74:
            cut = 74
            while (b[cut] & 0xC0) == 0x80:
                cut -= 1
            out.append(b[:cut].decode("utf-8")); b = b" " + b[cut:]
        out.append(b.decode("utf-8"))
        return "\r\n".join(out)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    where = "Golfe Santo Ant\u00f3nio, Parque da Floresta, Budens, Vila do Bispo, Portugal"
    items = []
    # Some days are in both lists: the fixture wins (it has the format and tees), except GSA events
    on_fixtures = {f["date"] for f in fixtures if not f.get("gsa")}
    for f in fixtures:
        if f.get("gsa"):
            continue
        end = dt.date.fromisoformat(f.get("end", f["date"]))
        desc = ". ".join(x for x in [f.get("tees_text"), f.get("detail"), fx_data.get("note")] if x)
        items.append((f["d"], end, "Club competition: " + f["name"], desc, "trip" not in f["name"].lower()))
    for m in events["months"]:
        for e in m["items"]:
            if e["date"] in on_fixtures:
                continue
            a, b = dt.date.fromisoformat(e["date"]), dt.date.fromisoformat(e.get("end", e["date"]))
            name = e["name"] + (" (GSA)" if e.get("gsa") else "")
            desc = ". ".join(x for x in [e.get("detail"), "Run by Golfe Santo Ant\u00f3nio" if e.get("gsa") else None] if x)
            items.append((a, b, name, desc, not e.get("maintenance") and not (e.get("gsa") and b > a)))
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Floresta Parque Golf Club//Fixtures//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", "X-WR-CALNAME:Floresta Parque Golf Club", "X-WR-TIMEZONE:Europe/Lisbon",
             "X-WR-CALDESC:Club competitions and golf events at Parque da Floresta", "REFRESH-INTERVAL;VALUE=DURATION:PT12H",
             "X-PUBLISHED-TTL:PT12H",
             "BEGIN:VTIMEZONE", "TZID:Europe/Lisbon",
             "BEGIN:DAYLIGHT", "TZOFFSETFROM:+0000", "TZOFFSETTO:+0100", "TZNAME:WEST", "DTSTART:19700329T010000",
             "RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU", "END:DAYLIGHT",
             "BEGIN:STANDARD", "TZOFFSETFROM:+0100", "TZOFFSETTO:+0000", "TZNAME:WET", "DTSTART:19701025T020000",
             "RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU", "END:STANDARD", "END:VTIMEZONE"]
    seen = set()
    for a, b, name, desc, timed in sorted(items):
        uid = f"{a:%Y%m%d}-{_re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')}@pdfgolf.com"
        if uid in seen:
            continue
        seen.add(uid)
        lines += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{stamp}", "SUMMARY:" + esc(name), "LOCATION:" + esc(where)]
        if timed:
            # Competitions show 10:00 to 13:00 local time, repeated each day for multi-day events
            lines += [f"DTSTART;TZID=Europe/Lisbon:{a:%Y%m%d}T100000", f"DTEND;TZID=Europe/Lisbon:{a:%Y%m%d}T130000"]
            if b > a:
                lines.append(f"RRULE:FREQ=DAILY;COUNT={(b - a).days + 1}")
        else:
            lines += [f"DTSTART;VALUE=DATE:{a:%Y%m%d}", f"DTEND;VALUE=DATE:{b + dt.timedelta(days=1):%Y%m%d}", "TRANSP:TRANSPARENT"]
        if desc:
            lines.append("DESCRIPTION:" + esc(desc))
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write("\r\n".join(fold(l) for l in lines) + "\r\n")


SERVICE_WORKER = """// Floresta Parque Golf Club: lets the site open from the home screen and work offline.
// Pages always come fresh from the network when there is signal; the saved copy is only used offline.
const CACHE = 'fpgc-__BUILD__';
const CORE = ['./', 'results/', 'fixtures/', 'latest/', 'news/', 'contact/', 'static/css/site.css',
  'static/img/crest.png', 'static/img/crest-white.png', 'static/img/app/icon-192.png'];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(CORE)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k.startsWith('fpgc-') && k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== location.origin) return;
  // Reactions and comments are always live, never from the offline copy
  if (new URL(req.url).pathname.indexOf('/api/') !== -1) return;
  if (req.mode === 'navigate') {
    e.respondWith(fetch(req).then((res) => {
      const copy = res.clone();
      caches.open(CACHE).then((c) => c.put(req, copy));
      return res;
    }).catch(() => caches.match(req).then((hit) => hit || caches.match('./'))));
    return;
  }
  // Stylesheets and scripts: always the latest from the network, the saved copy only when offline
  const path = new URL(req.url).pathname;
  if (path.endsWith('.css') || path.endsWith('.js') || path.endsWith('.webmanifest')) {
    e.respondWith(fetch(req).then((res) => {
      if (res.ok) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(req, copy)); }
      return res;
    }).catch(() => caches.match(req, { ignoreSearch: true })));
    return;
  }
  // Images: the saved copy if we have exactly this one, otherwise fetch and save it
  e.respondWith(caches.match(req).then((hit) => hit || fetch(req).then((res) => {
    if (res.ok) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(req, copy)); }
    return res;
  })));
});
"""


def write_service_worker(path, build_id):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(SERVICE_WORKER.replace("__BUILD__", build_id))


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


# GSA competitions (not booked through the club board), left out of the tee time test
BOOKING_SKIP = {"2026-12-06", "2026-12-07", "2026-12-08", "2026-12-09"}


def write_booking_demo(today):
    """Test of online tee time booking at /tee-times-test/: not in the navigation, sitemap or search engines.
    Dave shares the address with the few people testing it. Bookings are stored by api/booking-demo.php."""
    src = os.path.join(ROOT, "demo", "booking", "index.html")
    if not os.path.exists(src):
        return
    shutil.copy(os.path.join(ROOT, "demo", "booking", "api.php"), os.path.join(OUT, "api", "booking-demo.php"))
    shutil.copy(os.path.join(ROOT, "demo", "booking", "seed.php"), os.path.join(OUT, "api", "booking-demo-seed.php"))
    fx = json.load(open(os.path.join(ROOT, "data", "fixtures.json"), encoding="utf-8"))
    key = fx.get("tees_key", {})
    comps = []
    for f in fx["fixtures"]:
        if f["date"] < today.isoformat() or "end" in f or f["date"] in BOOKING_SKIP:
            continue
        detail = f.get("detail", "")
        comps.append({"id": f["date"], "name": f["name"], "tees": key.get(f.get("tees", ""), ""),
                      "detail": detail, "shotgun": "shotgun" in detail.lower()})
        if len(comps) == 8:
            break
    html = open(src, encoding="utf-8").read().replace("__COMPS__", json.dumps(comps, ensure_ascii=False))
    os.makedirs(os.path.join(OUT, "tee-times-test"), exist_ok=True)
    with open(os.path.join(OUT, "tee-times-test", "index.html"), "w", encoding="utf-8") as fh:
        fh.write(html)


# Team formats left out of the score entry test, which only scores one player's own ball
SCORES_TEAM = ("pairs", "am am", "4 ball", "four ball", "better ball", "greensomes", "foursomes", "20/20",
               "scramble", "yellow ball", "multiplier", "cha cha", "tri colour", "texas", "odds & evens")


def write_scores_test(today):
    """Test of online score entry at /scores-test/: not in the navigation, sitemap or search engines.
    Dave shares the address with the few people testing it. Cards are stored by api/scores-test.php."""
    src = os.path.join(ROOT, "demo", "scores", "index.html")
    if not os.path.exists(src):
        return
    shutil.copy(os.path.join(ROOT, "demo", "scores", "api.php"), os.path.join(OUT, "api", "scores-test.php"))
    fx = json.load(open(os.path.join(ROOT, "data", "fixtures.json"), encoding="utf-8"))
    lo, hi = (today - dt.timedelta(days=7)).isoformat(), (today + dt.timedelta(days=14)).isoformat()
    comps = []
    for f in fx["fixtures"]:
        name = f["name"]
        if not lo <= f["date"] <= hi or any(t in name.lower() for t in SCORES_TEAM):
            continue
        d = dt.date.fromisoformat(f["date"])
        comps.append({"id": f["date"], "date": f["date"], "label": f"{d:%a} {d.day} {d:%b}", "name": name,
                      "format": "medal" if "medal" in name.lower() else "stableford"})
    comps += [{"id": "practice", "name": "Practice round (Stableford)", "format": "stableford"},
              {"id": "practice-medal", "name": "Practice round (Medal)", "format": "medal"}]
    html = open(src, encoding="utf-8").read().replace("__COMPS__", json.dumps(comps, ensure_ascii=False))
    os.makedirs(os.path.join(OUT, "scores-test"), exist_ok=True)
    with open(os.path.join(OUT, "scores-test", "index.html"), "w", encoding="utf-8") as fh:
        fh.write(html)


def write_xmas_hamper(masthead="", build_id=""):
    """Xmas Hamper Singles leaderboard, one page per year at /xmas-hamper-YYYY/: not in the navigation; linked from the
    homepage news banner (data/spotlight.json) once the prizes are given. Roz adds each checked card to data/xmas-hamper-YYYY.json; the page also re-reads
    api/xmas-hamper-YYYY.json every two minutes so phones already on the page pick up new scores after each deploy."""
    import glob
    src = os.path.join(ROOT, "demo", "xmas-hamper", "index.html")
    files = sorted(glob.glob(os.path.join(ROOT, "data", "xmas-hamper-[0-9][0-9][0-9][0-9].json")))
    if not (os.path.exists(src) and files):
        return
    for path in files:
        year = os.path.basename(path)[len("xmas-hamper-"):-len(".json")]
        data = json.load(open(path, encoding="utf-8"))
        names = set()
        for c in data["cards"]:
            sc = c.get("scores")
            assert isinstance(c.get("name"), str) and c["name"].strip(), f"Xmas Hamper {year}: a card has no name: {c}"
            assert c["name"].lower() not in names, f"Xmas Hamper {year}: {c['name']} is in twice"
            names.add(c["name"].lower())
            assert isinstance(c.get("hcp"), int) and -10 <= c["hcp"] <= 54, f"Xmas Hamper {year}: {c['name']} needs strokes received"
            assert c.get("division", "members") in ("members", "visitors"), f"Xmas Hamper {year}: {c['name']} has an unknown division"
            assert isinstance(sc, list) and len(sc) == 18 and all(isinstance(s, int) and 0 <= s <= 15 for s in sc), \
                f"Xmas Hamper {year}: {c['name']} needs 18 scores (0 for a pick up)"
        data.pop("note", None)
        blob = json.dumps(data, ensure_ascii=False)
        with open(os.path.join(OUT, "api", f"xmas-hamper-{year}.json"), "w", encoding="utf-8") as fh:
            fh.write(blob)
        html = (open(src, encoding="utf-8").read().replace("__DATA__", blob.replace("</", "<\\/"))
                .replace("__DATA_URL__", f"../api/xmas-hamper-{year}.json")
                .replace("__MASTHEAD__", masthead).replace("__BUILD__", build_id))
        os.makedirs(os.path.join(OUT, f"xmas-hamper-{year}"), exist_ok=True)
        with open(os.path.join(OUT, f"xmas-hamper-{year}", "index.html"), "w", encoding="utf-8") as fh:
            fh.write(html)


def main():
    today =dt.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else dt.date.today()
    env = Environment(loader=FileSystemLoader(os.path.join(ROOT, "templates")), autoescape=select_autoescape(["html"]),
                      trim_blocks=True, lstrip_blocks=True)
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(os.path.join(ROOT, "static"), os.path.join(OUT, "static"))
    # Reactions and comments service (PHP on the HostPapa server); its data/ folder only ever gets the .htaccess
    shutil.copytree(os.path.join(ROOT, "api"), os.path.join(OUT, "api"))
    write_booking_demo(today)
    write_scores_test(today)
    build_id = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M")
    # Xmas Hamper page carries the site's own masthead and menu (Results highlighted)
    write_xmas_hamper(env.get_template("_masthead.html").render(root="../", nav=NAV, page_id="results"), build_id)
    if not os.environ.get("PREVIEW"):
        write_service_worker(os.path.join(OUT, "sw.js"), build_id)

    # Current captain: the latest entry on the Club Captains honours list
    _hon = json.load(open(os.path.join(ROOT, "data", "honours.json"), encoding="utf-8"))
    _caps = next(t for t in _hon["trophies"] if t["trophy"] == "CLUB CAPTAINS")["entries"]
    captain_surname = _caps[-1]["Name"].split()[-1].title()

    # Site-wide notice banner (data/notice.json)
    _notice = json.load(open(os.path.join(ROOT, "data", "notice.json"), encoding="utf-8"))
    notice = _notice if _notice.get("active") else None

    env.globals["ordinal"] = ordinal
    env.globals["goatcounter"] = os.environ.get("GOATCOUNTER_CODE", "").strip()

    def render(template, path, page_id, **ctx):
        ctx.setdefault("captain_surname", captain_surname)
        ctx.setdefault("notice", notice)
        depth = path.count("/")
        root = "../" * depth
        site_url = os.environ.get("SITE_URL", "https://davidmeers.github.io/pdfgolf-website/").rstrip("/") + "/"
        html = env.get_template(template).render(root=root, nav=NAV, page_id=page_id, build_id=build_id,
                                                 site_url=site_url, page_path=path, preview=bool(os.environ.get("PREVIEW")), **ctx)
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

    # Competition days for the weather panel: every fixture and event day from today on
    comp_days = {}
    _ev = json.load(open(os.path.join(ROOT, "data", "events.json"), encoding="utf-8"))
    for f in fixtures + [dict(e, d=dt.date.fromisoformat(e["date"])) for m in _ev.get("months", []) for e in m.get("items", [])]:
        start = f["d"]; end = dt.date.fromisoformat(f.get("end", f["date"]))
        while start <= end:
            if start >= today:
                comp_days.setdefault(start.isoformat(), nice_title(f["name"]) if f["name"].isupper() else f["name"])
            start += dt.timedelta(days=1)
    spotlight = json.load(open(os.path.join(ROOT, "data", "spotlight.json"), encoding="utf-8"))
    render("index.html", "", "home", latest=played[0], upcoming=upcoming, comp_days=comp_days,
           spotlight=spotlight if spotlight.get("active") else None)
    for y in years:
        path = "results" if y == years[0] else f"results/{y}"
        render("results.html", path + "/", "results", title=f"Results {y}", year=y, years=years,
               comps=[c for c in comps if c["year"] == y])
    # Fixtures: grouped by month. A fixture comes off the page once its result is posted,
    # along with anything earlier (so nothing older than the latest result lingers).
    latest_result = max(c["date"] for c in comps)
    months = []
    for f in fixtures:
        if f.get("end", f["date"]) <= latest_result:
            continue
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
    site_url = os.environ.get("SITE_URL", "https://davidmeers.github.io/pdfgolf-website/").rstrip("/") + "/"
    write_calendar(os.path.join(OUT, "fixtures.ics"), fixtures, fx_data, events)
    ics_url = site_url + "fixtures.ics"
    cal = {"ics": ics_url if os.environ.get("PREVIEW") else None, "webcal": "webcal://" + ics_url.split("://", 1)[1],
           "google": "https://calendar.google.com/calendar/render?cid=" + quote("webcal://" + ics_url.split("://", 1)[1], safe=""),
           "outlook": "https://outlook.live.com/calendar/0/addfromweb?url=" + quote(ics_url, safe="") + "&name=" + quote("Floresta Parque Golf Club")}
    render("fixtures.html", "fixtures/", "fixtures", title="Fixtures", months=months, events=events, cal=cal)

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
    # Interclub Algarve league tables (refreshed by scripts/fetch_interclub.py)
    league = None
    _lt = os.path.join(ROOT, "data", "interclub_table.json")
    if os.path.exists(_lt):
        league = json.load(open(_lt, encoding="utf-8"))
        for d in league["divisions"]:
            n = len(d["teams"])
            d["ours"] = any(t["slug"] == "parque-da-floresta" for t in d["teams"])
            d["final"] = all(t["overall"]["played"] == 2 * (n - 1) for t in d["teams"])
            for t in d["teams"]:
                t["ours"] = t["slug"] == "parque-da-floresta"
                if t["ours"]:
                    league["us"] = dict(t, division=d["division"], final=d["final"])
        league["divisions"].sort(key=lambda d: not d["ours"])
        _c = dt.date.fromisoformat(league["checked"])
        league["checked_long"] = f"{_c.day} {_c.strftime('%B %Y')}"
    render("competitions.html", "competitions/", "competitions", title="Leagues and knockouts", club=club, league=league)
    render("membership.html", "membership/", "membership", title="Membership")
    render("app.html", "app/", "app", title="The club on your phone",
           description="Add Floresta Parque Golf Club to your phone's home screen and open it like an app.")
    if os.environ.get("PROTOTYPES"):
        build_prototypes(render, played, club)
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
            out += rep(m) if m else _re2.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", str(_esc(part)))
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
            elif t == "h3":
                groups.append({"type": "h3", "text": b["text"]})
            elif t == "note":
                # Reminders such as "photo to go here": only ever shown while the post is a draft
                if p.get("draft"):
                    groups.append({"type": "note", "text": b["text"]})
            else:
                groups.append({"type": "p", "html": b["html"]})
        p["groups_raw"] = groups
        srcs = {b.get("src") for b in p["blocks"] if b["type"] == "img"}
        p["show_cover"] = bool(p.get("cover")) and p["cover"] not in srcs

    # A post with "draft": true is built at its own address but left out of every list and of search engines.
    # Take the draft line out of its JSON to publish it.
    drafts = [p for p in posts if p.get("draft")]
    posts = [p for p in posts if not p.get("draft")]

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
    for p in drafts:
        p["captain_year"] = captain_year(p["author"])
    for i, p in enumerate(posts + drafts):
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
               noindex=bool(p.get("draft")),
               newer=posts[i - 1] if 0 < i < len(posts) else None, older=posts[i + 1] if i + 1 < len(posts) else None)

    # Latest News: committee notices from data/club-news/, newest first, beside the latest Captain's Chats
    items = [json.load(open(f, encoding="utf-8")) for f in _glob.glob(os.path.join(ROOT, "data", "club-news", "*.json"))]
    items.sort(key=lambda n: n["date"], reverse=True)
    for n in items:
        n["date_long"] = date_long(dt.date.fromisoformat(n["date"]))
        n["photos"] = [ph for ph in n.get("photos", []) if os.path.exists(os.path.join(ROOT, ph["src"]))]
    render("latest.html", "latest/", "latest", title="Latest News",
           description="Notices and announcements from Floresta Parque Golf Club.", items=items, chats=posts[:4])

    blurbs = {}
    for item in NAV:
        if item["id"] in blurbs:
            render("placeholder.html", item["href"], item["id"], title=item["label"], blurb=blurbs[item["id"]])
    print(f"Built {OUT}: home, results for {years}, placeholders")


if __name__ == "__main__":
    main()
