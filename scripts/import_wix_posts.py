#!/usr/bin/env python3
"""One-off import of the Captain's Chat blog posts from the old Wix site.

Runs in GitHub Actions (which can reach pdfgolf.com and Wix's image server).
Writes data/news/<slug>.json and static/img/news/<slug>/NN.jpg.
"""
import io
import json
import os
import re
import sys
import time

import requests
from bs4 import BeautifulSoup, NavigableString, Tag
from PIL import Image, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://www.pdfgolf.com"
UA = {"User-Agent": "Mozilla/5.0 (FPGC site migration)"}
MEDIA_RE = re.compile(r"[0-9a-f]{6}_[0-9a-f]{32}~mv2\.(?:jpe?g|png|webp|gif)", re.I)
SKIP_MEDIA = {"abcc8a_4b29f9dbff8a44688e6a0cf295466270~mv2.png"}  # site logo
OLD_LINKS = {
    "/competitions": "fixtures/", "/copy-of-competitions": "fixtures/#events", "/results": "results/",
    "/membership": "membership/", "/contactus": "contact/", "/coursegalleryandvideo": "course/",
    "/thecourseandlocalrules": "course/#local-rules", "/events": "fixtures/",
}


def get(url):
    for attempt in range(4):
        try:
            r = requests.get(url, headers=UA, timeout=30)
            r.raise_for_status()
            return r
        except Exception as e:  # noqa: BLE001
            print(f"  retry {attempt + 1} for {url}: {e}")
            time.sleep(3)
    raise SystemExit(f"failed: {url}")


def is_bold(p):
    text = p.get_text("", strip=True).replace("\xa0", " ").strip()
    if not text or len(text) > 80:
        return False
    bold = ""
    for el in p.find_all(True):
        style = (el.get("style") or "").replace(" ", "").lower()
        if el.name in ("strong", "b") or "font-weight:700" in style or "font-weight:bold" in style or "font-weight:600" in style:
            bold += el.get_text("", strip=True)
    return len(bold.replace("\xa0", "").strip()) >= len(text.replace(" ", "")) - 1


def inline_html(p):
    """Paragraph text with links kept as [[href|label]]; old site links rewritten to the new site."""
    out = ""
    for node in p.descendants:
        if isinstance(node, NavigableString):
            a = node.find_parent("a")
            if a is not None and p in a.parents:
                continue
            out += str(node)
        elif isinstance(node, Tag) and node.name == "a" and node.get("href"):
            href, label = node["href"], node.get_text("")
            m = re.match(r"https?://(?:www\.)?pdfgolf\.com(/[^?#]*)?", href)
            if m:
                path = (m.group(1) or "/").rstrip("/") or "/"
                target = OLD_LINKS.get(path, "")
                href = "@@ROOT@@" + target
                if label.strip().startswith("http"):
                    label = "the " + (target.split("/")[0] or "home") + " page"
            out += f"[[{href}|{label}]]"
    return re.sub(r"\s+", " ", out.replace("\xa0", " ")).strip()


def parse_post(url):
    html = get(url).text
    soup = BeautifulSoup(html, "html.parser")
    meta = {}
    for s in soup.find_all("script", type="application/ld+json"):
        try:
            d = json.loads(s.string or "")
        except Exception:  # noqa: BLE001
            continue
        if isinstance(d, dict) and d.get("@type") == "BlogPosting":
            meta = d
    og = soup.find("meta", property="og:image")
    cover = MEDIA_RE.search(og["content"]).group(0) if og and MEDIA_RE.search(og.get("content", "")) else None
    desc = soup.find(attrs={"data-hook": "post-description"})
    if desc is None:
        raise SystemExit(f"no post body found: {url}")
    blocks, seen = [], set()
    for el in desc.find_all(True):
        name = el.name
        if name in ("h1", "h2", "h3", "h4", "h5", "h6"):
            t = el.get_text(" ", strip=True)
            if t:
                blocks.append({"type": "h", "text": t})
        elif name == "p":
            if el.find_parent("li") and el.find_parent("li").get("data-hook") != "gallery-media-cell":
                continue
            t = el.get_text("", strip=True).replace("\xa0", " ").strip()
            if not t:
                continue
            if is_bold(el):
                blocks.append({"type": "h", "text": t.rstrip(":")})
            else:
                blocks.append({"type": "p", "html": inline_html(el)})
        elif name == "li" and el.get("data-hook") != "gallery-media-cell" and not el.find_parent(attrs={"data-hook": "gallery-media-cell"}):
            t = inline_html(el)
            if t:
                blocks.append({"type": "li", "html": t})
        elif name == "img":
            m = MEDIA_RE.search(el.get("src", "") or el.get("data-src", ""))
            if m and m.group(0) not in seen and m.group(0) not in SKIP_MEDIA:
                seen.add(m.group(0))
                blocks.append({"type": "img", "media": m.group(0)})
    return {
        "url": url,
        "title": meta.get("headline") or soup.title.get_text(strip=True),
        "date": (meta.get("datePublished") or "")[:10],
        "author": (meta.get("author") or {}).get("name", ""),
        "cover": cover,
        "blocks": blocks,
    }


def save_image(media, dest):
    r = get(f"https://static.wixstatic.com/media/{media}")
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(r.content)))
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.split()[-1])
        im = bg
    im = im.convert("RGB")
    if im.width > 1400:
        im = im.resize((1400, round(im.height * 1400 / im.width)), Image.LANCZOS)
    im.save(dest, quality=82, optimize=True, progressive=True)
    return im.size


def main():
    sitemap = get(f"{SITE}/blog-posts-sitemap.xml").text
    urls = re.findall(r"<loc>(https://www\.pdfgolf\.com/post/[^<]+)</loc>", sitemap)
    print(f"{len(urls)} posts in sitemap")
    os.makedirs(os.path.join(ROOT, "data", "news"), exist_ok=True)
    for url in urls:
        slug = url.rstrip("/").split("/")[-1]
        post = parse_post(url)
        img_dir = os.path.join(ROOT, "static", "img", "news", slug)
        os.makedirs(img_dir, exist_ok=True)
        n = 0
        media_map = {}
        medias = [b["media"] for b in post["blocks"] if b["type"] == "img"]
        if post["cover"] and post["cover"] not in medias and post["cover"] not in SKIP_MEDIA:
            medias.insert(0, post["cover"])
        for media in medias:
            n += 1
            name = f"{n:02d}.jpg"
            try:
                w, h = save_image(media, os.path.join(img_dir, name))
                media_map[media] = {"src": f"static/img/news/{slug}/{name}", "w": w, "h": h}
            except SystemExit as e:
                print(f"  image failed {media}: {e}")
        for b in post["blocks"]:
            if b["type"] == "img":
                b.update(media_map.get(b["media"], {}))
        post["blocks"] = [b for b in post["blocks"] if b["type"] != "img" or "src" in b]
        post["cover"] = media_map.get(post["cover"], {}).get("src") if post["cover"] else None
        post["slug"] = slug
        with open(os.path.join(ROOT, "data", "news", f"{slug}.json"), "w", encoding="utf-8") as f:
            json.dump(post, f, ensure_ascii=False, indent=1)
        counts = {t: sum(1 for b in post["blocks"] if b["type"] == t) for t in ("h", "p", "li", "img")}
        print(f"{post['date']} {slug}: {post['title']} by {post['author']} {counts}")


if __name__ == "__main__":
    sys.exit(main())
