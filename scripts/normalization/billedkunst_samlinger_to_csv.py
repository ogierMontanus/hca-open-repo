#!/usr/bin/env python3
"""
Museer og kunstsamlinger med koordinater -> data/curated/billedkunst_samlinger.csv

Kilde: raw/5-WORK-V0.99-opdateret-med-Kunstnerregister-30112026.xlsx (værkregistret),
rækker med GenreH2 = BILLEDKUNST og FormH3 = "Museer og Samlinger" (40 poster)
og Latitude/Longitude (WGS84). Søren Dall-Hansens kunstnerregister dækker kun
selve værkerne, så samlingerne kommer fra dette ark. Poster uden koordinater
springes over.

Arkets WorkID (WOR…) findes ikke i entities.csv; koblingen til Reg-id sker på
titlen (normaliseret). 19 poster har fået nyt navn i arket
("Rom. Galleria Borghese" mod registrets "Rom. Capitol-Museet- Galleria
Borghese"); de er koblet manuelt i RID_BY_WORK nedenfor, kontrolleret mod
entities.csv. Begge Sevilla-poster hører til samme registerpost (Reg002984).

    python scripts/normalization/billedkunst_samlinger_to_csv.py
"""
import argparse
import csv
import os
import re
import sys
import unicodedata

import openpyxl

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_IN = os.path.join(ROOT, "raw", "5-WORK-V0.99-opdateret-med-Kunstnerregister-30112026.xlsx")
ENTITIES = os.path.join(ROOT, "data", "normalized", "entities.csv")
OUT = os.path.join(ROOT, "data", "curated", "billedkunst_samlinger.csv")
FIELDS = ["rid", "work_id", "title", "museum", "city", "lat", "lon"]

# Arkets titel ≠ registrets label -> manuel kobling (verificeret mod entities.csv).
RID_BY_WORK = {
    "WOR111800": "Reg000335", "WOR112000": "Reg001293", "WOR112050": "Reg001294",
    "WOR112350": "Reg002280", "WOR112500": "Reg002454", "WOR112550": "Reg002453",
    "WOR112600": "Reg002455", "WOR112800": "Reg002825", "WOR112850": "Reg002826",
    "WOR112900": "Reg002827", "WOR112950": "Reg002828", "WOR113000": "Reg002829",
    "WOR113050": "Reg002830", "WOR113100": "Reg002831", "WOR113150": "Reg002832",
    "WOR113200": "Reg002833", "WOR113250": "Reg002834",
    "WOR113300": "Reg002984", "WOR113305": "Reg002984",
}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").casefold()
    return re.sub(r"[^a-z0-9æøå]+", " ", s).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=DEFAULT_IN)
    args = ap.parse_args()

    museums = {}
    with open(ENTITIES, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["entity_type"] == "work" and r["genre_h2"] == "BILLEDKUNST" and r["form_h3"] == "Museer og Samlinger":
                museums[r["entity_id"]] = r["label"]
    by_label = {norm(v): k for k, v in museums.items()}

    ws = openpyxl.load_workbook(args.input, read_only=True, data_only=True).active
    rows, missing = [], []
    for r in ws.iter_rows(min_row=5, values_only=True):
        if not r[0] or r[4] != "BILLEDKUNST" or r[5] != "Museer og Samlinger":
            continue
        if r[10] in (None, "") or r[11] in (None, ""):
            continue
        title = re.sub(r"\s+", " ", str(r[6]).replace("\xa0", " ")).strip()
        rid = RID_BY_WORK.get(r[0]) or by_label.get(norm(title))
        if not rid or rid not in museums:
            missing.append((r[0], title))
            continue
        city = title.split(". ", 1)[0] if ". " in title else ""
        rows.append({"rid": rid, "work_id": r[0], "title": title,
                     "museum": re.sub(r"\s+", " ", str(r[9] or "")).strip(),
                     "city": city, "lat": round(float(r[10]), 6), "lon": round(float(r[11]), 6)})
    if missing:
        print("UNMATCHED:", missing, file=sys.stderr)
        sys.exit(1)
    rows.sort(key=lambda x: (x["rid"], x["work_id"]))
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} museer/samlinger ({len({r['rid'] for r in rows})} registerposter) -> {os.path.relpath(OUT, ROOT)}")


if __name__ == "__main__":
    main()
