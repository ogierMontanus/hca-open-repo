#!/usr/bin/env python3
"""
Søren Dall Hansens kunstnerregister (BILLEDKUNST) -> data/curated/billedkunst_kunstnerregister.csv

Kilde: raw/HCA_Kunstnerregister_WGS84_30112026.xlsx (ark "Ark1"), én række pr.
BILLEDKUNST-værk (PKRegistryTitelID = Reg-id). Søren har kurateret kunstner,
udstillingssted, by/land, WGS84-koordinater med usikkerhedsstatus og — nyt i
30.11.2026-udgaven — et link til foto eller beskrivelse af værket (kolonnen
"Link til foto eller beskrivelse", gemt som Excel-formlen
=HYPERLINK("url","Foto"|"Beskrivelse")).

Samme datasæt vises i Sørens webkort over udstillingssteder:
https://hca-billedkunstens-steder-vaerker.soren-dall-hansen.chatgpt.site/

CSV'en er en tro afskrift (kun trimmet whitespace / NBSP -> mellemrum og
HYPERLINK-formlen pakket ud i url + art). Fortolkning — fx hvilke
kunstnerværdier der bruges i Kunstner-facetten — sker i
scripts/build_mockup/build_works_extra.py, så kilden kan genindlæses uden at
miste noget.

    python scripts/normalization/kunstnerregister_to_csv.py
    python scripts/normalization/kunstnerregister_to_csv.py --input raw/<nyere fil>.xlsx

Kræver openpyxl (findes i scripts/ci/requirements.txt). Outputtet committes;
CI læser kun CSV'en.
"""
import argparse
import csv
import os
import re
import sys

import openpyxl

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_IN = os.path.join(ROOT, "raw", "HCA_Kunstnerregister_WGS84_30112026.xlsx")
OUT = os.path.join(ROOT, "data", "curated", "billedkunst_kunstnerregister.csv")

OUT_FIELDS = [
    "rid", "work_id", "title", "artist", "venue", "city", "country", "lat", "lon",
    "venue_identified", "status", "place_note", "coord_source", "extra_source",
    "lat2", "lon2", "new_coord_place", "link_url", "link_kind",
]

HYPERLINK_RE = re.compile(r'^=HYPERLINK\(\s*"(.*?)"\s*[,;]\s*"(.*?)"\s*\)$', re.S | re.I)


def _norm_header(h):
    h = (h or "").strip().lower().replace("*", "")
    return re.sub(r"\s+", " ", h)


def header_map(header):
    """{csv_field: column index}. The Længdegrad headers lose their æ in some
    encodings, so they are located positionally: the column right after the
    matching Breddegrad column."""
    norm = [_norm_header(h) for h in header]
    out = {}
    for i, h in enumerate(norm):
        if h == "workid":
            out["work_id"] = i
        elif h == "pkregistrytitelid":
            out["rid"] = i
        elif h == "registrytitel":
            out["title"] = i
        elif h == "kunstner":
            out["artist"] = i
        elif h == "udstillingssted":
            out["venue"] = i
        elif h == "by":
            out["city"] = i
        elif h == "land":
            out["country"] = i
        elif h.startswith("breddegrad 2"):
            out["lat2"] = i
            out["lon2"] = i + 1
        elif h.startswith("breddegrad"):
            out["lat"] = i
            out["lon"] = i + 1
        elif h.startswith("identificeret udstillingssted"):
            out["venue_identified"] = i
        elif h == "status":
            out["status"] = i
        elif h.startswith("bem"):
            out["place_note"] = i
        elif h == "koordinatkilde":
            out["coord_source"] = i
        elif h == "supplerende kilde":
            out["extra_source"] = i
        elif h.startswith("link til foto"):
            out["link"] = i
        elif h.startswith("stednavn for nye koordinater"):
            out["new_coord_place"] = i
    missing = {"rid", "artist", "link", "lat", "lon"} - set(out)
    if missing:
        sys.exit(f"Regnearket mangler forventede kolonner: {sorted(missing)}")
    return out


def clean(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return repr(v)
    return re.sub(r"[ \t]+", " ", str(v).replace("\xa0", " ")).strip()


def parse_link(v):
    """(url, kind) from =HYPERLINK("url","Foto"), or a bare URL. kind is
    'foto' / 'beskrivelse' / ''. A cell holding only the label text (no URL)
    yields ('', '') — reported, not guessed."""
    s = (v or "").strip() if isinstance(v, str) else ""
    if not s:
        return "", ""
    m = HYPERLINK_RE.match(s)
    if m:
        url, label = m.group(1).strip(), m.group(2).strip().lower()
    elif re.match(r"https?://", s):
        url, label = s, ""
    else:
        return "", ""
    kind = "foto" if label.startswith("foto") else "beskrivelse" if label.startswith("beskriv") else ""
    return url, kind


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", default=DEFAULT_IN)
    args = ap.parse_args()

    wb = openpyxl.load_workbook(args.input, read_only=True)
    ws = wb.worksheets[0]
    rows = ws.iter_rows(values_only=True)
    cols = header_map(next(rows))

    out, label_only, seen = [], [], set()
    for r in rows:
        rec = {f: clean(r[i]) if i < len(r) else "" for f, i in cols.items() if f != "link"}
        if not rec.get("rid"):
            continue
        if rec["rid"] in seen:
            sys.exit(f"Dublet-Reg-id i regnearket: {rec['rid']}")
        seen.add(rec["rid"])
        raw_link = r[cols["link"]] if cols["link"] < len(r) else None
        rec["link_url"], rec["link_kind"] = parse_link(raw_link)
        if raw_link and not rec["link_url"]:
            label_only.append(rec["rid"])
        out.append({f: rec.get(f, "") for f in OUT_FIELDS})

    out.sort(key=lambda x: x["rid"])
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=OUT_FIELDS)
        w.writeheader()
        w.writerows(out)

    n_link = sum(1 for x in out if x["link_url"])
    n_foto = sum(1 for x in out if x["link_kind"] == "foto")
    print(f"{len(out)} værker -> {os.path.relpath(OUT, ROOT)}")
    print(f"  kunstner: {sum(1 for x in out if x['artist'])}, "
          f"koordinater: {sum(1 for x in out if x['lat'])}, "
          f"links: {n_link} ({n_foto} foto)")
    if label_only:
        print(f"  {len(label_only)} linkcelle(r) uden URL (kun etiket): {', '.join(label_only)}")


if __name__ == "__main__":
    main()
