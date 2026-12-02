#!/usr/bin/env python3
"""
Foreslå frit genbrugelige billeder til BILLEDKUNST-værker ud fra Søren Dall
Hansens links (data/curated/billedkunst_kunstnerregister.csv, kolonne
link_url) -> data/curated/work_image_sources.csv.

Linket identificerer allerede ét bestemt værk i én bestemt samling (Søren har
fundet det). Scriptet følger det link til et billede ad fire veje — alle
*eksakte* identifikatorer, ingen titel-lighed:

  commons       linket ER en Wikimedia Commons-fil (File:-side eller
                upload.wikimedia.org) med billed-filendelse
  wikidata      linket er en museums-/katalogside med et id, som Wikidata
                har en ekstern-id-egenskab for (Uffizi P8335, Fondazione Zeri
                P3272, Louvre P9394, Pinakothek P8948, …). Wikidata-emnet med
                netop det id slås op (haswbstatement), og dets P18-billede
                bruges. Flere emner med samme id = afvist (tvetydigt).
  smk           open.smk.dk/artwork/image/<inv.nr.> -> SMK's åbne API; kun
                public_domain = true
  thorvaldsens  kataloget.thorvaldsensmuseum.dk/<inv.nr.> -> sidens
                hovedbillede, kun når siden selv mærker fotoet Public Domain

Fordi matchet er et eksakt id fra en kurateret kilde og ikke en titel-søgning,
er risikoen fra docs/data-model/wikidata-hero-images.md ("rigtigt
Wikidata-emne, forkert maleri") langt mindre — men outputtet er stadig et
forslag: kolonnen `status` sættes til `ok` af scriptet og kan overskrives
med `reject` + note ved manuel gennemgang; en ny kørsel bevarer manuelle
`reject`-markeringer. Etiket og samling (match_label / collection) står i
filen, så gennemgangen kan ske uden at åbne hvert link.

Netværk: www.wikidata.org (MediaWiki-API'et — ikke query.wikidata.org, som
rate-limiter hårdt), api.smk.dk, kataloget.thorvaldsensmuseum.dk.
Stdlib-only.

    python scripts/parsers/billedkunst_image_lookup.py

Næste trin: python scripts/build_mockup/fetch_work_images.py (henter selve
billederne som lokale miniaturer).
"""
import csv
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC = os.path.join(ROOT, "data", "curated", "billedkunst_kunstnerregister.csv")
OUT = os.path.join(ROOT, "data", "curated", "work_image_sources.csv")
UA = "hca-register-build/1.0 (research project; static site build)"
FIELDS = ["rid", "source", "status", "page_url", "wd", "commons_file", "image_url",
          "match", "match_label", "collection", "credit", "note"]
IMG_EXT = re.compile(r"\.(jpe?g|png|tiff?|gif|webp)$", re.I)

# host -> [(Wikidata external-id property, regex on the URL path+query)].
# Formatter URLs checked against Wikidata P1630 on 2026-12-02.
WD_ID_RULES = {
    "uffizi.it": [("P8335", r"^/(?:en/artworks|artworks|it/opere|opere)/([^/?#]+)")],
    "catalogo.fondazionezeri.unibo.it": [
        ("P3272", r"^/(?:entry/work|scheda/opera)/(\d+)"),
        ("P3272", r"^/scheda\.v2\.jsp\?(?=.*\btipo_scheda=OA\b).*?\bid=(\d+)"),
    ],
    "collections.louvre.fr": [("P9394", r"^/(?:en/)?ark:/53355/cl(\w+)")],
    "sammlung.pinakothek.de": [("P8948", r"^/(?:de|en)/artwork/([^/?#]+)")],
    "skd-online-collection.skd.museum": [("P8917", r"^/Details/Index/(\d+)")],
    "khm.at": [("P8960", r"^/(?:de|en)/object/([^/?#]+)")],
    "museodelprado.es": [("P8905", r"/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")],
    "catalogo.beniculturali.it": [("P9051", r"^/detail/(HistoricOrArtisticProperty/[^/?#]+)")],
    "lucascranach.org": [("P5783", r"^/(?:en/|de/)?([A-Z]{2,}_[^/?#]+)")],
    "wga.hu": [("P11807", r"/html/(.+?)\.html")],
    "metmuseum.org": [("P3634", r"^/art/collection/search/(\d+)")],
    "artsandculture.google.com": [("P4701", r"^/asset/(?:[^/]+/)?([\w-]+)")],
    "search.smb.museum": [("P8923", r"^/objekt/(\d+)")],
    "nationalgallery.org.uk": [("P13325", r"^/paintings/([^/?#]+)")],
}


def http_get(url, accept=None, tries=8):
    headers = {"User-Agent": UA}
    if accept:
        headers["Accept"] = accept
    req = urllib.request.Request(url, headers=headers)
    for k in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503, 504) and k < tries - 1:
                retry = e.headers.get("Retry-After", "")
                time.sleep(int(retry) if retry.isdigit() else 10 * (k + 1))
                continue
            raise
        except urllib.error.URLError:
            if k < tries - 1:
                time.sleep(5 * (k + 1))
                continue
            raise


def wd_api(params):
    url = "https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode(dict(params, format="json"))
    return json.loads(http_get(url))


def host_of(url):
    h = urllib.parse.urlsplit(url).netloc.lower()
    return h[4:] if h.startswith("www.") else h


def commons_file_from_url(url):
    u = urllib.parse.urlsplit(url)
    host = u.netloc.lower()
    path = urllib.parse.unquote(u.path)
    if host == "commons.wikimedia.org":
        m = re.match(r"^/wiki/(?:File|Fil|Datei):(.+)$", path)
        name = m.group(1) if m else None
    elif host == "upload.wikimedia.org":
        parts = path.split("/")
        # /wikipedia/commons/a/ab/Name.jpg  or  /wikipedia/commons/thumb/a/ab/Name.jpg/640px-Name.jpg
        name = parts[parts.index("thumb") + 3] if "thumb" in parts else parts[-1]
    else:
        return None
    if not name or not IMG_EXT.search(name):
        return None
    return name.replace("_", " ")


def external_id(url):
    host = host_of(url)
    rules = WD_ID_RULES.get(host)
    if not rules:
        return None
    u = urllib.parse.urlsplit(url)
    tail = urllib.parse.unquote(u.path) + (("?" + u.query) if u.query else "")
    for prop, rx in rules:
        m = re.search(rx, tail)
        if m:
            return prop, m.group(1)
    return None


def claim_values(entity, prop):
    out = []
    for c in entity.get("claims", {}).get(prop, []):
        dv = c.get("mainsnak", {}).get("datavalue")
        if not dv:
            continue
        v = dv["value"]
        out.append(v["id"] if isinstance(v, dict) and "id" in v else v)
    return out


def label_of(entity, langs=("da", "en", "it", "de", "fr")):
    labels = entity.get("labels", {})
    for lg in langs:
        if lg in labels:
            return labels[lg]["value"]
    return next(iter(labels.values()), {}).get("value", "")


def resolve_wikidata(pending):
    """pending: {rid: (prop, id)} -> {rid: dict}"""
    found = {}
    for n, (rid, (prop, ident)) in enumerate(sorted(pending.items()), 1):
        res = wd_api({"action": "query", "list": "search",
                      "srsearch": f'haswbstatement:"{prop}={ident}"', "srlimit": 5})
        hits = [x["title"] for x in res.get("query", {}).get("search", [])]
        if hits:
            found[rid] = {"prop": prop, "id": ident, "qs": hits}
        time.sleep(1.5)
        if n % 25 == 0:
            print(f"    … {n}/{len(pending)}")
    qs = sorted({q for v in found.values() for q in v["qs"]})
    ents = {}
    for k in range(0, len(qs), 50):
        res = wd_api({"action": "wbgetentities", "ids": "|".join(qs[k:k + 50]),
                      "props": "claims|labels", "languages": "da|en|it|de|fr"})
        ents.update(res.get("entities", {}))
    coll_ids = sorted({c for q in qs if q in ents for c in claim_values(ents[q], "P195")})
    coll_labels = {}
    for k in range(0, len(coll_ids), 50):
        res = wd_api({"action": "wbgetentities", "ids": "|".join(coll_ids[k:k + 50]),
                      "props": "labels", "languages": "da|en|it|de|fr"})
        for q, e in res.get("entities", {}).items():
            coll_labels[q] = label_of(e)
    out = {}
    for rid, v in found.items():
        match = f"{v['prop']}={v['id']}"
        if len(v["qs"]) > 1:
            out[rid] = {"status": "reject", "match": match, "wd": "|".join(v["qs"]),
                        "note": "flere Wikidata-emner med samme id"}
            continue
        q = v["qs"][0]
        e = ents.get(q, {})
        p18 = claim_values(e, "P18")
        rec = {"wd": q, "match": match, "match_label": label_of(e),
               "collection": "; ".join(coll_labels.get(c, c) for c in claim_values(e, "P195"))}
        if p18:
            rec.update(status="ok", commons_file=p18[0])
        else:
            rec.update(status="no-image", note="Wikidata-emnet har intet P18-billede")
        out[rid] = rec
    return out


def resolve_smk(url):
    m = re.search(r"/artwork/image/([A-Za-z]+[\w.-]*?)/?$", urllib.parse.urlsplit(url).path)
    if not m:
        return None
    inv = m.group(1).upper()
    data = json.loads(http_get("https://api.smk.dk/api/v1/art/?object_number=" + urllib.parse.quote(inv)))
    items = [i for i in data.get("items", []) if (i.get("object_number") or "").upper() == inv]
    if len(items) != 1:
        return {"status": "reject", "match": f"SMK {inv}", "note": f"{len(items)} SMK-poster med inv.nr."}
    it = items[0]
    title = next((t["title"] for t in it.get("titles", []) if t.get("title")), "")
    creator = "; ".join(p.get("creator", "") for p in it.get("production", []) if p.get("creator"))
    rec = {"match": f"SMK {inv}", "match_label": f"{title} ({creator})" if creator else title,
           "collection": "Statens Museum for Kunst", "credit": "Statens Museum for Kunst"}
    if not (it.get("public_domain") and it.get("has_image") and it.get("image_thumbnail")):
        rec.update(status="no-image", note="ikke public domain eller intet billede i SMK's API")
    else:
        rec.update(status="ok", image_url=it["image_thumbnail"], note=it.get("rights", ""))
    return rec


def resolve_thorvaldsens(url):
    path = urllib.parse.urlsplit(url).path
    m = re.match(r"^/(?:en/)?([A-Za-z]+\d+[\w-]*)/?$", path)
    if not m:
        return None
    inv = m.group(1)
    page = http_get(f"https://kataloget.thorvaldsensmuseum.dk/{inv}").decode("utf-8", "replace")
    img = re.search(r'<img\b[^>]*\bdata-i="0"[^>]*>', page)
    if not img:
        return {"status": "no-image", "match": f"Thorvaldsens {inv}", "note": "intet hovedbillede på siden"}
    src = re.search(r'\bsrc="([^"]+)"', img.group(0))
    alt = re.search(r'\balt="([^"]*)"', img.group(0))
    # The page's own per-photo copyright block sits right after the image:
    # photographer/owner parts, a download link and a rights tooltip.
    after = page[img.end(): img.end() + 6000]
    block = after[after.find('class="copyright"'):] if 'class="copyright"' in after else ""
    labels = [html.unescape(x) for x in re.findall(r'aria-label="([^"]*)"', block)]
    rights = next((x for x in labels if "domæne" in x.lower() or "domain" in x.lower()
                   or "licens" in x.lower() or "copyright" in x.lower()), "")
    parts = [html.unescape(x).strip() for x in
             re.findall(r'<div class="part"[^>]*>([^<]*)</div>', block)[:2] if x.strip()]
    rec = {"match": f"Thorvaldsens {inv}", "match_label": html.unescape(alt.group(1)) if alt else "",
           "collection": "Thorvaldsens Museum"}
    if "public domain" not in rights.lower():
        rec.update(status="no-image", note=f"foto ikke mærket Public Domain: {rights[:80]}")
    else:
        rec.update(status="ok", image_url=urllib.parse.urljoin("https://kataloget.thorvaldsensmuseum.dk/", html.unescape(src.group(1))),
                   credit=("Foto: " + ", ".join(parts)) if parts else "Thorvaldsens Museum",
                   note="Public Domain (Thorvaldsens Museum)")
    return rec


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sources", nargs="*", help="kun disse kilder slås op igen (commons wikidata smk "
                    "thorvaldsens); øvrige rækker bevares fra den eksisterende fil")
    args = ap.parse_args()
    with open(SRC, encoding="utf-8", newline="") as f:
        src = [r for r in csv.DictReader(f) if r["link_url"]]
    previous = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8", newline="") as f:
            previous = {r["rid"]: r for r in csv.DictReader(f)}

    out = {}
    pending_wd = {}
    for r in src:
        rid, url = r["rid"], r["link_url"]
        base = {"rid": rid, "page_url": url}
        prev = previous.get(rid)
        if args.sources and prev and prev["source"] not in args.sources and prev["page_url"] == url:
            out[rid] = dict(prev)
            continue
        cf = commons_file_from_url(url)
        if cf:
            out[rid] = dict(base, source="commons", status="ok", commons_file=cf, match="Commons-fil")
            continue
        ext = external_id(url)
        if ext:
            pending_wd[rid] = ext
            out[rid] = dict(base, source="wikidata")
            continue
        host = host_of(url)
        try:
            if host == "open.smk.dk":
                rec = resolve_smk(url)
                if rec:
                    out[rid] = dict(base, source="smk", **rec)
            elif host == "kataloget.thorvaldsensmuseum.dk":
                rec = resolve_thorvaldsens(url)
                if rec:
                    out[rid] = dict(base, source="thorvaldsens", **rec)
                time.sleep(0.5)
        except (urllib.error.URLError, ValueError) as e:
            print(f"  {rid}: {host} fejlede: {e}")

    print(f"  slår {len(pending_wd)} museums-id'er op på Wikidata …")
    wd = resolve_wikidata(pending_wd)
    for rid in pending_wd:
        if rid in wd:
            out[rid].update(wd[rid])
        else:
            out[rid].update(status="no-match", match="{}={}".format(*pending_wd[rid]),
                            note="id'et findes ikke på Wikidata")

    # A manual `reject` survives a re-run.
    for rid, rec in out.items():
        prev = previous.get(rid)
        if prev and prev.get("status") == "reject" and prev.get("note", "").startswith("manuel"):
            rec["status"], rec["note"] = "reject", prev["note"]

    rows = [dict({k: "" for k in FIELDS}, **{k: v for k, v in rec.items() if k in FIELDS})
            for _, rec in sorted(out.items())]
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)

    from collections import Counter
    print(f"{len(rows)} forslag -> {os.path.relpath(OUT, ROOT)}")
    for (source, status), n in sorted(Counter((r["source"], r["status"]) for r in rows).items()):
        print(f"  {source:13} {status:9} {n}")


if __name__ == "__main__":
    sys.exit(main())
