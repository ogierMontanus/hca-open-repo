"""works-geo.js: BILLEDKUNST works with coordinates for kort.html's Billedkunst layer
(docs/data-model/billedkunst-kunstnerregister.md)."""
import csv
import json
import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts", "build_mockup"))

from build_works_extra import works_geo  # noqa: E402

KR = os.path.join(ROOT, "data", "curated", "billedkunst_kunstnerregister.csv")


def _ex(lat, lon, status="Identificeret", **kw):
    return {"title": "T", "author": "A", "exhibit": {"lat": lat, "lon": lon, "status": status, **kw}}


def test_works_geo_filters_and_shapes():
    generated = {
        "Reg2": _ex(55.7, 12.6, status="Ca. placering", lat2=55.8, lon2=12.5, venue="V", city="By"),
        "Reg1": _ex(1.0, 2.0),
        "Reg3": _ex(3.0, 4.0, status="Ikke et sted"),
        "Reg4": {"title": "no exhibit"},
        "Reg5": {"title": "no coords", "exhibit": {"status": "Identificeret"}},
    }
    geo = works_geo(generated)
    assert [g["rid"] for g in geo] == ["Reg1", "Reg2"]  # sorted, filtered
    assert geo[1]["lat2"] == 55.8 and geo[1]["city"] == "By"
    assert "image" not in geo[0]


@pytest.mark.skipif(not os.path.exists(os.path.join(ROOT, "mockup", "data", "works-geo.js")), reason="not built")
def test_built_file_matches_register():
    src = open(os.path.join(ROOT, "mockup", "data", "works-geo.js"), encoding="utf-8").read()
    geo = json.loads(src[src.index("const WORKS_GEO = ") + len("const WORKS_GEO = "):].rstrip().rstrip(";"))
    by = {g["rid"]: g for g in geo}
    with open(KR, encoding="utf-8", newline="") as f:
        kr = {r["rid"]: r for r in csv.DictReader(f)}
    for g in geo:
        assert -90 <= g["lat"] <= 90 and -180 <= g["lon"] <= 180, g["rid"]
        if g.get("kind") != "museum":
            assert kr[g["rid"]]["status"] != "Ikke et sted"
    assert not [r for r, k in kr.items() if k["status"] == "Ikke et sted" and r in by]
    b = by["Reg002595"]  # Bissen, Oehlenschläger — Sankt Annæ Plads (første placering)
    assert (b["lat"], b["lon"]) == (55.68181, 12.5905)
    assert b["status"] == "Ca. placering"
    assert "lat2" in by["Reg000380"]  # "To steder"
    museums = [g for g in geo if g.get("kind") == "museum"]
    assert len(museums) == 39  # Museer og Samlinger (billedkunst_samlinger.csv)
    assert "venue" not in by["Reg002825"] and by["Reg002825"]["city"] == "Rom"
    assert "lat2" in by["Reg002984"]  # Sevilla: Academia + Hospital de la Caridad


def test_samlinger_csv_rids_are_museum_entities():
    path = os.path.join(ROOT, "data", "curated", "billedkunst_samlinger.csv")
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 40 and len({r["rid"] for r in rows}) == 39
    with open(os.path.join(ROOT, "data", "normalized", "entities.csv"), encoding="utf-8", newline="") as f:
        museums = {r["entity_id"] for r in csv.DictReader(f) if r["form_h3"] == "Museer og Samlinger"}
    for r in rows:
        assert r["rid"] in museums, r
        assert -90 <= float(r["lat"]) <= 90 and -180 <= float(r["lon"]) <= 180
