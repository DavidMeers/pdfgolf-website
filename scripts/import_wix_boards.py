"""One-off: copy the six honours board images that weren't in Dropbox from the Wix site.

Saves each as static/img/honours/<slug>.jpg (1024 wide) and <slug>-sm.jpg (560 wide),
the same sizes as the other boards. Skips any board that already has an image.
"""
import io
import os

import requests
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "static", "img", "honours")

BOARDS = {
    "club-captains": "abcc8a_13892163d93a4bdb99264396a659860d~mv2.png",
    "captains-day": "abcc8a_7e561607604f49a89502d745917c5891~mv2.png",
    "golfe-santo-antonio-cup": "abcc8a_f9432b0025a349eeadda2945038973f5~mv2.png",
    "newland-trophy": "abcc8a_c03d5f73834a4b6183470ddb94239a6d~mv2.png",
    "parque-da-floresta-challenge-cup": "abcc8a_48cf2541e5e14c38b9504651e40ff287~mv2.png",
    "the-owners-trophy": "abcc8a_bb17072a57ff417098eca1545bf4100e~mv2.png",
}


def save(im, path, width):
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    im.save(path, quality=80, optimize=True, progressive=True)
    return im.size


for slug, media in BOARDS.items():
    big = os.path.join(OUT, f"{slug}.jpg")
    if os.path.exists(big):
        print(f"{slug}: already there")
        continue
    r = requests.get(f"https://static.wixstatic.com/media/{media}", timeout=60)
    r.raise_for_status()
    im = Image.open(io.BytesIO(r.content))
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, (0, 0, 0))
        bg.paste(im, mask=im.split()[-1])
        im = bg
    else:
        im = im.convert("RGB")
    print(slug, im.size, "->", save(im, big, 1024), save(im, os.path.join(OUT, f"{slug}-sm.jpg"), 560))
