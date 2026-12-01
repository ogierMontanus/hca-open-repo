#!/usr/bin/env python3
"""
person_register_pipeline.py — almanakkens personregister fra ny OCR til flettet register med Dagbøger XI.

Trin (hvert trin er et selvstændigt script; denne fil kører dem i rækkefølge):
  a) register_glyphs.py   »÷« aflæses i den nye scannings billede   -> data/register/register_divsign_persreg2.csv
  b) parse_register.py    personopslag fra den nye OCR (ALMP-nøgler bevaret, gammel OCR som vidne)
                          -> data/register/almanak_register_{persons,works,refs}.csv, ocr2_alignment.tsv
  c) match_register_xi.py ÷-opslag bliver nye personer (ALMP…); resten kobles til XI (Reg…)
                          -> data/build/almanak_person_xi_crosswalk.csv, almanak_persons_merged.csv,
                             almanak_person_refs.csv, almanak_person_xi_review.tsv

Kræver for a): PyMuPDF og opencv-python, den nye scanning (--person-pdf / HCA_ALMANAK_PERSREG_PDF) og udgaven
(--pdf / HCA_ALMANAK_PDF), som ÷-skabelonen klippes fra. Spring a) over med --skip-glyphs, når scanningen ikke er
skiftet (register_divsign_persreg2.csv er committet). b) kræver udgavens tekstlag (PDF eller
data/cache/register_lines.json) til værkregistret og til kontrollen af rækkefølgen.

Brug (PowerShell, fra repo-roden):
  $env:HCA_ALMANAK_PDF = "C:\\Users\\nh\\Syddansk Universitet\\HCA-MS - Documents\\forskning_HCA\\1990 HCAs almanak\\andersen-hc_almanakker.pdf"
  $env:HCA_ALMANAK_PERSREG_PDF = "raw\\H.C._Andersens_almanakker_personregister_OCR.pdf"
  python almanak/scripts/person_register_pipeline.py
  python almanak/scripts/person_register_pipeline.py --skip-glyphs          # kun b) og c)
  python almanak/scripts/person_register_pipeline.py --only-match           # kun c), fx efter nye afgørelser
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _run(script, *args):
    cmd = [sys.executable, str(HERE / script), *[str(a) for a in args]]
    print(f"\n== {script} {' '.join(str(a) for a in args)}", flush=True)
    r = subprocess.run(cmd)
    if r.returncode:
        sys.exit(f"{script} fejlede (exit {r.returncode})")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--pdf", type=Path, default=os.environ.get("HCA_ALMANAK_PDF"), help="hele 1990-udgaven")
    ap.add_argument("--person-pdf", type=Path, default=os.environ.get("HCA_ALMANAK_PERSREG_PDF"),
                    help="ny OCR af personregistret (PDF s. 351–400)")
    ap.add_argument("--skip-glyphs", action="store_true", help="genbrug register_divsign_persreg2.csv")
    ap.add_argument("--only-match", action="store_true", help="kør kun samkøringen (trin c)")
    args = ap.parse_args()

    if not args.only_match:
        if not (args.person_pdf and Path(args.person_pdf).exists()):
            sys.exit("Angiv --person-pdf eller sæt HCA_ALMANAK_PERSREG_PDF (den nye OCR af personregistret)")
        if not args.skip_glyphs:
            tpl = ["--template-pdf", args.pdf] if args.pdf and Path(args.pdf).exists() else []
            if not tpl:
                print("Advarsel: udgaven (--pdf) mangler; ÷-skabelonen klippes fra den nye scanning (s. 369)")
            _run("register_glyphs.py", "--pdf", args.person_pdf, "--page-base", 351, *tpl)
        parse_args = ["--person-pdf", args.person_pdf]
        if args.pdf and Path(args.pdf).exists():
            parse_args += ["--pdf", args.pdf]
        _run("parse_register.py", *parse_args)
    _run("match_register_xi.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
