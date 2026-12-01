"""Samkøring af almanakkens personregister med Dagbøger XI (almanak/scripts/match_register_xi.py) og den nye OCR
af personregistret (parse_register.py --person-pdf). Syntetiske enhedstests + kontrol af de committede byggefiler."""
import csv
import datetime as dt
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "almanak" / "scripts"))
import match_register_xi as mx  # noqa: E402
import parse_register as pr  # noqa: E402

BUILD = ROOT / "almanak" / "data" / "build"
REG = ROOT / "almanak" / "data" / "register"


# ---------------------------------------------------------------- parse_register: ny OCR

def test_year_with_italic_one_read_as_seven():
    _, _, r = pr.split_refs("Augustenborg, Waldemar, prins. 7845 12.11.")
    assert [(x["year"], x["month"], x["day"], x["fix"]) for x in r] == [(1845, 11, 12, "7-for-1")]


def test_literal_divsign_is_read_and_stripped():
    head, sign, _ = pr.split_refs("Aagesen, Nicolai (1783-1861), nationalbankdirektør, etatsråd. ÷ 1844 24.1.")
    assert sign and "÷" not in head


def test_alignment_guard_rejects_shifted_entries():
    old = [(351, "", "Aagesen, Nicolai. 1844 24.1.", []), (351, "", "Abrahams, N.C.L. 1838 26.10.", [])]
    new = [(351, "", "Abrahams, N.C.L. 1838 26.10.", []), (351, "", "Aagesen, Nicolai. 1844 24.1.", [])]
    assert min(a[5] for a in pr.check_alignment(old, new)) < pr.ALIGN_MIN
    assert min(a[5] for a in pr.check_alignment(old, old)) == 1.0


# ---------------------------------------------------------------- navne

@pytest.mark.parametrize("a, x, want", [
    (["j.", "g."], ["johan", "gunder"], "initials"),
    (["n.", "c.", "l."], ["n.", "c.", "l."], "full"),
    (["chr."], ["christian"], "initials"),
    (["gottlob"], ["carl", "frederik", "gottlob"], "full"),       # kaldenavnet alene
    (["cai"], ["gai"], "full"),                                    # XI-OCR: C læst som G
    (["finnur"], ["finn"], "initials"),
    (["rochus"], ["roehus"], "full"),                              # én tegnforskel
    (["n.", "s."], ["selma"], ""),                                 # initialer, men første fornavn passer ikke
    (["bjørnstjerne"], ["bjørn"], ""),                             # forstavelse er ikke forkortelse
    (["anna"], ["maria"], ""),
    ([], ["anna"], "weak"),
])
def test_given_compat(a, x, want):
    assert mx.given_compat(a, x) == want


def test_split_name_handles_maiden_name_and_titles():
    assert mx.split_name("Adler, Anna Marie, f. Høyer (1786–1857)") == ("Adler", ["anna", "marie"], "hoeyer")
    sur, given, _ = mx.split_name("Østrig, Ferdinand I, Kejser af – (1793–1875)")
    assert sur == "Østrig" and given == ["ferdinand", "i"]
    assert mx.split_name("Eckardt, fru")[1] == []


def test_surname_key_follows_register_folding():
    assert mx.name_key("Oehlenschläger") == mx.name_key("Oehlenschlæger")
    assert mx.name_key("Zöllner") == mx.name_key("Zøllner")
    assert mx.label_key("Eckardt, fru") == mx.label_key("Eckardt, Frue")


def test_life_years():
    assert mx.life_years("Andresen, Michella Ottilia (1801-56), datter af …") == (1801, 1856)
    assert mx.life_years("Balling, Jonathan, fra Norge, (død 1846).") == (None, 1846)
    assert mx.years_relation((1801, 1856), (1801, 1857)) == "agree"
    assert mx.years_relation((1801, 1856), (1822, 1900)) == "conflict"


# ---------------------------------------------------------------- datosammenfald

def _xi(persons, refs, diary):
    ents = [dict(entity_id=i, entity_type="person", label=l, description="") for i, l in persons]
    return mx.XIIndex(ents, [dict(entity_id=e, vol=v, page=p) for e, v, p in refs],
                      [dict(vol=v, page=p, date=d) for v, p, d in diary])


def test_date_hits_window():
    xi = _xi([("Reg1", "Wulff, Henriette (1804–1858)")], [("Reg1", "II", "10")],
             [("II", "9", "1838-05-01"), ("II", "10", "1838-05-03"), ("II", "10", "1838-05-04")])
    o = lambda s: dt.date.fromisoformat(s).toordinal()  # noqa: E731
    # siden dækker 1.5. (sidste dato på siden før) til 4.5., ±1 dag
    assert xi.date_hits("Reg1", [o("1838-05-01"), o("1838-05-05"), o("1838-05-06"), o("1838-04-29")]) == 2


def test_dates_decide_between_namesakes_and_divsign_is_never_linked():
    xi = _xi([("Reg1", "Wulff, Henriette (1804–1858)"), ("Reg2", "Wulff, Henriette, f. Weinholdt (1784–1836)")],
             [("Reg1", "II", "10")], [("II", "10", "1838-05-03")])
    persons = [
        dict(reg_id="ALMP1", label="Wulff, Henriette", description="Wulff, Henriette", see="", not_in_xi="0",
             divsign_ocr="0", xi_status="i_xi", n_refs="1"),
        dict(reg_id="ALMP2", label="Wulff, Henriette", description="Wulff, Henriette", see="", not_in_xi="1",
             divsign_ocr="1", xi_status="uidentificeret", n_refs="1"),
        dict(reg_id="ALMP3", label="Wulffs", description="Wulffs", see="Wulff, Henriette", not_in_xi="0",
             divsign_ocr="0", xi_status="i_xi", n_refs="0"),
    ]
    refs = [dict(reg_id=a, register="person", valid="1", year="1838", month="5", day="3") for a in ("ALMP1", "ALMP2")]
    cw = {r["alm_id"]: r for r in mx.run(persons, refs, xi, {})}
    assert (cw["ALMP1"]["tier"], cw["ALMP1"]["reg_id"]) == ("dates", "Reg1")
    assert cw["ALMP2"]["tier"] == "divsign" and cw["ALMP2"]["reg_id"] == ""
    assert cw["ALMP2"]["suggested_reg_id"] == "Reg1"                  # konflikt til gennemsyn, ikke kobling
    assert mx.merged_id(cw["ALMP2"]) == "ALMP2"
    assert cw["ALMP3"]["tier"] == "see" and cw["ALMP3"]["see_target"] == "ALMP1;ALMP2"
    # afgørelser går forud
    cw = {r["alm_id"]: r for r in mx.run(persons, refs, xi, {"ALMP2": ("Reg2", "set i billedet")})}
    assert (cw["ALMP2"]["tier"], mx.merged_id(cw["ALMP2"])) == ("decision", "Reg2")


def test_resolve_see_given_name_first():
    persons = [dict(reg_id="ALMP2", label="Aagesen, Nicolai", see=""), dict(reg_id="ALMP3", label="Aagesens", see="x")]
    assert mx.resolve_see("Nicolai Aagesen", persons) == ["ALMP2"]


# ---------------------------------------------------------------- de committede byggefiler

def _read(name, delim=","):
    path = BUILD / name
    if not path.exists():
        pytest.skip(f"{name} er ikke bygget")
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter=delim))


def test_build_divsign_entries_are_new_rows_never_linked():
    cw = _read("almanak_person_xi_crosswalk.csv")
    for r in cw:
        if r["not_in_xi"] == "1" and r["tier"] not in ("decision", "see", "see_unresolved"):
            assert r["tier"] == "divsign" and not r["reg_id"], r["alm_id"]
    merged = {r["entity_id"]: r for r in _read("almanak_persons_merged.csv")}
    div = [r for r in cw if r["tier"] == "divsign"]
    assert div and all(merged[r["alm_id"]]["source"] == "almanak" for r in div)
    assert {merged[r["alm_id"]]["xi_status"] for r in div} == {"ikke_i_xi", "uidentificeret"}


def test_build_every_unlinked_entry_is_in_review():
    cw = _read("almanak_person_xi_crosswalk.csv")
    review = {r["alm_id"] for r in _read("almanak_person_xi_review.tsv", "\t")}
    for r in cw:
        if r["not_in_xi"] != "1" and r["tier"] not in ("see", "decision") and not mx.merged_id(r):
            assert r["alm_id"] in review, r["alm_id"]


def test_build_merged_keeps_every_xi_person_once():
    merged = _read("almanak_persons_merged.csv")
    ids = [r["entity_id"] for r in merged]
    assert len(ids) == len(set(ids))
    with open(ROOT / "data" / "normalized" / "entities.csv", encoding="utf-8", newline="") as f:
        xi = {r["entity_id"] for r in csv.DictReader(f) if r["entity_type"] == "person"}
    assert xi <= set(ids)


def test_register_divsign_matches_between_scans():
    """÷ aflæst i den nye scanning skal give de samme tegn pr. side som i udgaven (369 i personregistret)."""
    new, old = REG / "register_divsign_persreg2.csv", REG / "register_divsign.csv"
    if not new.exists():
        pytest.skip("register_divsign_persreg2.csv er ikke bygget")
    from collections import Counter
    cnt = lambda p: Counter(r["pdf_page"] for r in csv.DictReader(open(p, encoding="utf-8")) if int(r["pdf_page"]) >= 351)  # noqa: E731
    assert cnt(new) == cnt(old)
