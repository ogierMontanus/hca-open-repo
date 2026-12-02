"""Søren Dall-Hansen's kunstnerregister -> Kunstner facet, and the local
artwork thumbnails (docs/data-model/billedkunst-kunstnerregister.md)."""
import csv
import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts", "build_mockup"))

from build_works_extra import kunstner_authors  # noqa: E402


@pytest.mark.parametrize("raw, authors, note", [
    ("Rafael", ["Rafael"], None),
    ("Rafael (kopi)", ["Rafael"], "Rafael (kopi)"),
    ("Rafael, Giulio Romano", ["Rafael", "Giulio Romano"], "Rafael, Giulio Romano"),
    ("F. Bassano og L. Bassano", ["F. Bassano", "L. Bassano"], None),
    ("Anton Wortmann, efter Bernt Notke", ["Anton Wortmann"], "Anton Wortmann, efter Bernt Notke"),
    ("Ukendt romersk billedhugger", [], "Ukendt romersk billedhugger"),
    ("Ukendte græske billedhuggere; Bertel Thorvaldsen (restaurering)", [],
     "Ukendte græske billedhuggere; Bertel Thorvaldsen (restaurering)"),
    ("Pietro Tacca (bronze); ukendt billedhugger (marmor)", ["Pietro Tacca"],
     "Pietro Tacca (bronze); ukendt billedhugger (marmor)"),
    ("Rudolf (Ridolfo) Schadow", ["Rudolf (Ridolfo) Schadow"], None),
    ("Peter Vischer og Sønner", ["Peter Vischer"], "Peter Vischer og Sønner"),
    ("Giarmbologna", ["Giambologna"], "Giarmbologna"),
    ("Capitol", None, None),
    ("", None, None),
])
def test_kunstner_authors(raw, authors, note):
    assert kunstner_authors(raw) == (authors, note)


def test_every_listed_image_exists_and_is_credited():
    path = os.path.join(ROOT, "data", "curated", "work_images.csv")
    if not os.path.exists(path):
        pytest.skip("no work_images.csv")
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        assert r["file"] == f"img/works/{r['rid']}.jpg"
        assert os.path.exists(os.path.join(ROOT, "mockup", "img", "works", r["rid"] + ".jpg")), r["rid"]
        assert r["license"], f"{r['rid']} has no licence"
    listed = {r["rid"] + ".jpg" for r in rows}
    on_disk = {f for f in os.listdir(os.path.join(ROOT, "mockup", "img", "works")) if f.endswith(".jpg")}
    assert on_disk == listed
