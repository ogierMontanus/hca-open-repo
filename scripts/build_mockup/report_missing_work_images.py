#!/usr/bin/env python3
"""
Liste over BILLEDKUNST-værker uden billede på sitet -> data/curated/work_images_missing.csv

Læser works-extra.js (kør build_works_extra.py først), og for hvert værk uden
`image` angives hvorfor og hvad næste skridt er:

  no-link        intet link fra Søren -> søg efter værket (se skill find-artwork-images)
  no-match       linket har et museums-id, men Wikidata kender det ikke -> søg på titel/inv.nr.
  no-image       Wikidata-emnet / museumssiden findes, men har intet frit billede
  not-free       museet (Vatikanet, Borghese, Zeri …) udleverer ikke frie billeder -> Commons/Wikidata via titel
  description    linket er en beskrivelse, ikke et foto
  rejected       manuelt afvist forslag
  no-lookup      linket peger på en vært, scriptet ikke kan slå op endnu

Sorteret efter antal omtaler i dagbøgerne (refs), så de mest omtalte kommer først.

    python scripts/build_mockup/report_missing_work_images.py
"""
import csv
import json
import os
import re
import urllib.parse
from collections import Counter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WORKS_JS = os.path.join(ROOT, "mockup", "data", "works-extra.js")
SOURCES = os.path.join(ROOT, "data", "curated", "work_image_sources.csv")
KR = os.path.join(ROOT, "data", "curated", "billedkunst_kunstnerregister.csv")
OUT = os.path.join(ROOT, "data", "curated", "work_images_missing.csv")
FIELDS = ["rid", "refs", "title", "artist", "h3", "city", "venue", "link_host", "link_url", "reason", "detail"]

NOT_FREE_HOSTS = ("museivaticani.va", "collezionegalleriaborghese.it", "catalogo.fondazionezeri.unibo.it",
                  "catalogo.beniculturali.it", "lombardiabeniculturali.it", "uffizifirenze.it")


def host_of(url):
    h = urllib.parse.urlsplit(url).netloc.lower()
    return h[4:] if h.startswith("www.") else h


def main():
    src = open(WORKS_JS, encoding="utf-8").read()
    works = json.loads(src[src.index("const WORKS_EXTRA = ") + len("const WORKS_EXTRA = "):].rstrip().rstrip(";"))
    with open(KR, encoding="utf-8", newline="") as f:
        kr = {r["rid"]: r for r in csv.DictReader(f)}
    with open(SOURCES, encoding="utf-8", newline="") as f:
        sources = {r["rid"]: r for r in csv.DictReader(f)}

    rows = []
    for rid, w in works.items():
        if w["h2"].upper() != "BILLEDKUNST" or w.get("image"):
            continue
        k = kr.get(rid, {})
        url = k.get("link_url", "")
        host = host_of(url) if url else ""
        s = sources.get(rid)
        if not url:
            reason, detail = "no-link", ""
        elif k.get("link_kind") == "beskrivelse" and not s:
            reason, detail = "description", ""
        elif s and s["status"] == "reject":
            reason, detail = "rejected", s["note"]
        elif s and s["status"] in ("no-image", "no-match"):
            reason, detail = s["status"], s["note"] or s["match"]
        elif host in NOT_FREE_HOSTS or any(host.endswith(h) for h in NOT_FREE_HOSTS):
            reason, detail = "not-free", ""
        else:
            reason, detail = "no-lookup", ""
        rows.append({"rid": rid, "refs": w.get("refs", 0), "title": w["title"].replace("\n", " "),
                     "artist": w.get("author") or "", "h3": w["h3"], "city": k.get("city", ""),
                     "venue": k.get("venue_identified") or k.get("venue", ""), "link_host": host,
                     "link_url": url, "reason": reason, "detail": detail})
    rows.sort(key=lambda r: (-int(r["refs"]), r["rid"]))
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=FIELDS)
        wr.writeheader()
        wr.writerows(rows)
    print(f"{len(rows)} værker uden billede -> {os.path.relpath(OUT, ROOT)}")
    for (h3, reason), n in sorted(Counter((r["h3"], r["reason"]) for r in rows).items()):
        print(f"  {h3:24} {reason:12} {n}")
    hosts = Counter(r["link_host"] for r in rows if r["link_host"])
    print("  hyppigste værter:", ", ".join(f"{h} {n}" for h, n in hosts.most_common(8)))


if __name__ == "__main__":
    main()
