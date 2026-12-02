#!/usr/bin/env python3
"""
Hent værkbilleder som lokale miniaturer -> mockup/img/works/<Reg-id>.jpg
og data/curated/work_images.csv (kreditering + licens pr. billede).

Hvorfor lokale kopier: sitets Content-Security-Policy (docs/security.md)
tillader kun billeder fra sitet selv (`img-src 'self'`). Et hotlinket
Commons-billede (Special:FilePath) bliver derfor blokeret på GitHub Pages —
det virkede kun under file://. Miniaturer i repoet virker begge steder,
uden tredjepart, på samme måde som det vendorede basiskort.

Kilder, i prioriteret rækkefølge (første træffer vinder pr. Reg-id):

  1. data/curated/works_wikidata.csv     — hånd-verificerede Commons-filer
  2. data/curated/work_image_sources.csv — status=ok; foreslået af
     scripts/parsers/billedkunst_image_lookup.py ud fra Søren Dall Hansens
     links (Commons-fil, Wikidata P18, SMK, Thorvaldsens Museum)

Kun frit genbrugelige billeder: alt på Wikimedia Commons er frit licenseret
(licens + ophav hentes fra filens extmetadata og vises ved billedet); SMK
kun med public_domain=true; Thorvaldsens Museum kun fotos sidens egen
copyright-markering kalder Public Domain.

Idempotent: et billede hentes kun igen, når dets kilde-URL har ændret sig,
eller med --force. Outputtet committes (CI har intet netværk til dette).

    python scripts/build_mockup/fetch_work_images.py
    python scripts/build_mockup/fetch_work_images.py --only Reg003004 --force

Kræver Pillow.
"""
import argparse
import csv
import html
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WD_CSV = os.path.join(ROOT, "data", "curated", "works_wikidata.csv")
SOURCES_CSV = os.path.join(ROOT, "data", "curated", "work_image_sources.csv")
OUT_CSV = os.path.join(ROOT, "data", "curated", "work_images.csv")
IMG_DIR = os.path.join(ROOT, "mockup", "img", "works")
UA = "hca-register-build/1.0 (research project; static site build)"
MAX_W, MAX_H = 640, 720
FIELDS = ["rid", "file", "width", "height", "source", "wd", "page_url", "origin_url",
          "license", "license_url", "credit"]


def http_get(url, tries=6):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for k in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503, 504) and k < tries - 1:
                retry = e.headers.get("Retry-After", "")
                time.sleep(int(retry) if retry.isdigit() else 5 * (k + 1))
                continue
            raise
        except urllib.error.URLError:
            if k < tries - 1:
                time.sleep(5 * (k + 1))
                continue
            raise


def strip_tags(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def commons_info(filenames):
    """{filename: {thumb, page, license, license_url, credit}} via the Commons
    API, 40 titles per request. Missing/renamed files are simply absent."""
    out = {}
    names = sorted(set(filenames))
    for k in range(0, len(names), 40):
        chunk = names[k:k + 40]
        params = {"action": "query", "format": "json", "prop": "imageinfo",
                  "iiprop": "url|extmetadata|mime", "iiurlwidth": str(MAX_W),
                  "titles": "|".join("File:" + n for n in chunk)}
        data = json.loads(http_get("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)))
        q = data.get("query", {})
        # The API normalises titles (underscores -> spaces, first letter
        # upper-cased); map back to the name we asked for.
        back = {("File:" + n): n for n in chunk}
        for norm in q.get("normalized", []):
            if norm["from"] in back:
                back[norm["to"]] = back[norm["from"]]
        for page in q.get("pages", {}).values():
            ii = (page.get("imageinfo") or [None])[0]
            name = back.get(page.get("title"))
            if not ii or not name:
                continue
            meta = ii.get("extmetadata", {})
            val = lambda key: (meta.get(key) or {}).get("value", "")
            artist = strip_tags(val("Artist"))
            out[name] = {
                "thumb": ii.get("thumburl") or ii.get("url"),
                "page": ii.get("descriptionurl"),
                "license": strip_tags(val("LicenseShortName")) or "Wikimedia Commons",
                "license_url": val("LicenseUrl"),
                "credit": artist[:200],
            }
        time.sleep(0.5)
    return out


def save_thumb(raw, path):
    im = Image.open(io.BytesIO(raw))
    im.load()
    if im.mode not in ("RGB", "L"):
        bg = Image.new("RGB", im.size, (255, 255, 255))
        im = im.convert("RGBA")
        bg.paste(im, mask=im.split()[-1])
        im = bg
    elif im.mode == "L":
        im = im.convert("RGB")
    im.thumbnail((MAX_W, MAX_H), Image.LANCZOS)
    im.save(path, "JPEG", quality=82, optimize=True, progressive=True)
    return im.size


def norm_commons(name):
    name = urllib.parse.unquote(name or "").strip()
    return name.replace("_", " ")


def load_wanted():
    """[(rid, spec)] in priority order; spec = dict(source, wd, commons_file | image_url, page_url, license…)."""
    wanted, seen = [], set()
    if os.path.exists(WD_CSV):
        with open(WD_CSV, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                fn = norm_commons(r.get("image_filename"))
                if r["rid"] in seen or not fn:
                    continue
                seen.add(r["rid"])
                wanted.append((r["rid"], {"source": "commons", "wd": r.get("wd", "").strip(), "commons_file": fn}))
    if os.path.exists(SOURCES_CSV):
        with open(SOURCES_CSV, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                if r["rid"] in seen or r.get("status") != "ok":
                    continue
                seen.add(r["rid"])
                spec = {"source": r["source"], "wd": r.get("wd", ""), "page_url": r.get("page_url", "")}
                if r.get("commons_file"):
                    spec["commons_file"] = norm_commons(r["commons_file"])
                    spec["source"] = "commons"
                elif r.get("image_url"):
                    spec["image_url"] = r["image_url"]
                    if r["source"] == "smk":
                        spec.update(license="Public Domain", license_url="https://creativecommons.org/publicdomain/mark/1.0/",
                                    credit=r.get("credit") or "Statens Museum for Kunst")
                    elif r["source"] == "thorvaldsens":
                        spec.update(license="Public Domain", license_url="https://kataloget.thorvaldsensmuseum.dk/kolofon/copyright",
                                    credit=r.get("credit") or "Thorvaldsens Museum")
                    else:
                        continue
                else:
                    continue
                wanted.append((r["rid"], spec))
    return wanted


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="hent alle billeder igen")
    ap.add_argument("--only", nargs="*", help="kun disse Reg-id'er")
    args = ap.parse_args()

    os.makedirs(IMG_DIR, exist_ok=True)
    previous = {}
    if os.path.exists(OUT_CSV):
        with open(OUT_CSV, encoding="utf-8", newline="") as f:
            previous = {r["rid"]: r for r in csv.DictReader(f)}

    wanted = load_wanted()
    info = commons_info([s["commons_file"] for _, s in wanted if "commons_file" in s])

    rows, failed = [], []
    for rid, spec in wanted:
        rel = f"img/works/{rid}.jpg"
        path = os.path.join(IMG_DIR, rid + ".jpg")
        if "commons_file" in spec:
            ci = info.get(spec["commons_file"])
            if not ci:
                failed.append((rid, f"Commons-fil findes ikke: {spec['commons_file']}"))
                continue
            origin, page = ci["thumb"], ci["page"]
            lic, lic_url, credit = ci["license"], ci["license_url"], ci["credit"]
        else:
            origin, page = spec["image_url"], spec.get("page_url", "")
            lic, lic_url, credit = spec["license"], spec["license_url"], spec["credit"]

        prev = previous.get(rid)
        skip = args.only and rid not in args.only
        reuse = (prev and prev.get("origin_url") == origin and os.path.exists(path)
                 and not (args.force and not skip))
        if skip and not (prev and os.path.exists(path)):
            continue
        if reuse or skip:
            w, h = prev["width"], prev["height"]
        else:
            try:
                w, h = save_thumb(http_get(origin), path)
            except Exception as e:  # noqa: BLE001 — report and continue
                failed.append((rid, f"{type(e).__name__}: {e}"))
                continue
            time.sleep(0.3)
        rows.append({"rid": rid, "file": rel, "width": w, "height": h, "source": spec["source"],
                     "wd": spec.get("wd", ""), "page_url": page, "origin_url": origin,
                     "license": lic, "license_url": lic_url, "credit": credit})

    # Thumbnails no longer backed by any source are removed, so the folder
    # never carries an image the CSVs can't account for.
    keep = {r["rid"] + ".jpg" for r in rows}
    for fn in os.listdir(IMG_DIR):
        if fn.endswith(".jpg") and fn not in keep:
            os.remove(os.path.join(IMG_DIR, fn))

    rows.sort(key=lambda r: r["rid"])
    with open(OUT_CSV, "w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=FIELDS)
        wr.writeheader()
        wr.writerows(rows)

    size = sum(os.path.getsize(os.path.join(IMG_DIR, r["rid"] + ".jpg")) for r in rows)
    print(f"{len(rows)} billeder i {os.path.relpath(IMG_DIR, ROOT)} ({size / 1e6:.1f} MB) "
          f"-> {os.path.relpath(OUT_CSV, ROOT)}")
    for rid, why in failed:
        print(f"  ikke hentet {rid}: {why}")


if __name__ == "__main__":
    sys.exit(main())
