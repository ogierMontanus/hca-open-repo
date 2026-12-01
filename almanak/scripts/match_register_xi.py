#!/usr/bin/env python3
"""
match_register_xi.py — samkør almanakkens personregister (ALMP…) med Dagbøgernes personregister (bd. XI, Reg…).

Plan og begrundelse: almanak/docs/registertegn.md §5. Kort:
  * Registertegnet »÷« (`not_in_xi`) er en hård regel: et ÷-opslag kobles ALDRIG automatisk til en Reg. Det bliver
    en ny personrække med sit ALMP-id (begge grupper, `ikke_i_xi` og `uidentificeret`; `xi_status` følger med).
  * Et opslag uden ÷ *skal* have netop én Reg. Kandidater findes på efternavn; fornavne/initialer og levetid skiller
    dem, og **datosammenfald** — personen står i XI på en dagbogsside, hvis datoer dækker almanakdatoen — afgør.
  * Krydshenvisninger (»Aagesens, se: Nicolai Aagesen«) bliver ikke personer; de peger på målets id.
  * Menneskelige afgørelser i almanak/data/review/almanak_person_xi_decisions.tsv går forud for alt.
  * Intet skrives i entities.csv eller andre filer uden for almanak/ — resultatet er et lag (crosswalk + flettet tabel).

Input:
  almanak/data/register/almanak_register_persons.csv, almanak_register_refs.csv   (parse_register.py)
  data/normalized/entities.csv (person), references.csv (Reg -> bind/side), diary.csv (bind/side -> datoer)
  almanak/data/review/almanak_person_xi_decisions.tsv                              (autoritativt, håndskrevet)

Output (almanak/data/build/, deterministisk):
  almanak_person_xi_crosswalk.csv   ét opslag pr. række: tier, reg_id, evidens, kandidater
  almanak_persons_merged.csv        foreningsmængden: alle XI-personer (+ almanakkolonner) og ÷-personerne (ALMP…)
  almanak_person_refs.csv           almanakhenvisningerne nøglet på det flettede id
  almanak_person_xi_review.tsv      til gennemsyn: ÷-konflikter, manglende koblinger, tvetydige, svage, ÷-uenigheder

Tiers:
  decision      afgjort i decisions-filen
  see           krydshenvisning; arver målets id
  exact         netop én forenelig kandidat, bekræftet af levetid eller datosammenfald
  dates         flere forenelige kandidater; netop én har klart flest datosammenfald
  years         flere forenelige kandidater; netop én har samme levetid
  name          én kandidat skilles ud alene på navnet: den eneste forenelige, den eneste med nøjagtigt samme fornavne,
                eller den eneste med fuldt fornavn (de andre passer kun på initial). Almanakken har her fornavne, der
                passer fuldt. Datosammenfald mangler ofte, fordi almanakken netop noterer dage, dagbogen ikke har.
  name_weak     som name, men kun på initialer eller uden fornavne (»Moltke«, »Paschwitz, oberst«); står til gennemsyn
  ambiguous     flere forenelige kandidater, intet skiller dem
  none          ingen forenelig kandidat
  divsign       ÷-opslag: ny person, ikke koblet (forslaget står i suggested_reg_id, hvis matcheren fandt et)
Tier-suffikset `_fuzzy` betyder, at efternavnet kun passede med én tegnforskel (OCR).

Brug (PowerShell, fra repo-roden):
  python almanak/scripts/match_register_xi.py
"""
from __future__ import annotations

import argparse
import bisect
import csv
import datetime as dt
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "parsers"))
from name_matching import edit1, fold  # noqa: E402

REG_DIR = REPO / "almanak" / "data" / "register"
BUILD = REPO / "almanak" / "data" / "build"
DECISIONS = REPO / "almanak" / "data" / "review" / "almanak_person_xi_decisions.tsv"
NORM = REPO / "data" / "normalized"

LINKED = ("decision", "see", "exact", "dates", "years", "name", "name_weak")
DATE_SLACK = 1          # dage: en almanakdato tæller som sammenfald, hvis den ligger højst 1 dag uden for sidens datoer

# ord i fornavnsfeltet, der ikke er navne (titler, roller, partikler)
NON_NAMES = {
    "fru", "frue", "frøken", "frk", "frøknerne", "jomfru", "mad", "madame", "mme", "mlle", "demoiselle", "hr", "herr", "dr",
    "prof", "professor", "baron", "baronesse", "greve", "grevinde", "general", "kaptajn", "pastor", "mr", "mrs", "miss",
    "monsieur", "signor", "signora", "fräulein", "frau", "en", "familien", "brødrene", "søstrene", "sen", "jun", "d", "æ", "y",
    "de", "von", "van", "af", "la", "le", "du", "der", "den", "og", "eller", "prins", "prinsesse", "hertug", "hertuginde",
    "kejser", "kejserinde", "konge", "dronning", "storfyrste", "storfyrstinde", "fyrste", "fyrstinde", "kronprins",
    "kronprinsesse", "arveprins", "arveprinsesse", "sultan", "pave", "erkehertug", "erkehertuginde", "landgreve",
    "landgrevinde", "komtesse", "lensgreve", "lensgrevinde", "stiftamtmand", "amtmand", "biskop", "provst",
}
ROMAN = re.compile(r"^(?=[ivxl]+$)x{0,3}(ix|iv|v?i{0,3})$|^x?l?$")


# ---------------------------------------------------------------- navnenormalisering

def name_key(s: str) -> str:
    """Bogstaver alene, foldet efter registrets egen regel (»ü, ä og ö behandles som y, æ og ø«), med de
    almindeligste stavevarianter (aa/å, w/v, ph/f, th/t, c/k) lagt sammen."""
    t = fold(s or "")                       # små bogstaver, accenter væk, ä→æ, ö→ø
    t = t.replace("å", "aa").replace("æ", "ae").replace("ø", "oe")
    t = re.sub(r"[^a-z]", "", t)
    for a, b in (("ph", "f"), ("th", "t"), ("ck", "k"), ("ch", "k"), ("c", "k"), ("w", "v"), ("z", "s")):
        t = t.replace(a, b)
    return t


def raw_key(s: str) -> str:
    t = fold(s or "").replace("å", "aa").replace("æ", "ae").replace("ø", "oe")
    return re.sub(r"[^a-z]", "", t)


TITLE_SYN = ((r"\bfrue\b", "fru"), (r"\bfrk\b\.?", "frøken"), (r"\bmad\b\.?", "madame"), (r"\bjfr\b\.?", "jomfru"))


def label_key(label: str) -> str:
    """Hele etiketten uden årstal og krydshenvisning, med titler skrevet ens: »Eckardt, fru« ~ »Eckardt, Frue«."""
    t = re.split(r",?\s*se(?: også)?:", label)[0]
    t = re.sub(r"\([^)]*\d[^)]*\)", " ", t).lower()
    for a, b in TITLE_SYN:
        t = re.sub(a, b, t)
    return name_key(t)


def _parens_out(s: str) -> str:
    return re.sub(r"\([^)]*\)?", " ", s)


def split_name(label: str) -> tuple[str, list[str], str]:
    """»Adler, Anna Marie, f. Høyer« -> ('Adler', ['anna', 'marie'], 'hoeyer'). XI-etiketter har titler efter
    fornavnene (»Østrig, Ferdinand I, Kejser af – (1793–1875)«); de falder bort som NON_NAMES."""
    core = re.split(r",?\s*se(?: også)?:", label)[0]
    parts = [p.strip() for p in core.split(",")]
    surname = _parens_out(parts[0]).strip(" .")
    given, maiden = [], ""
    for p in parts[1:]:
        m = re.match(r"(?:f\.|født)\s*(.+)", p)
        if m:
            maiden = name_key(_parens_out(m.group(1)).split()[-1]) if _parens_out(m.group(1)).split() else ""
            continue
        if given:                 # kun den første del efter efternavnet er fornavne; resten er titel/rolle
            continue
        toks = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ]+\.?", _parens_out(p))
        given = [t for t in toks if t.rstrip(".").lower() not in NON_NAMES and t[:1].isupper()]
    return surname, [g.lower() for g in given], maiden


def _is_initial(tok: str) -> bool:
    return tok.endswith(".") or len(tok) == 1


def _tok_match(a: str, b: str) -> str:
    """'full' | 'initial' | ''. Et forkortet navn (»Chr.«, »J.«) passer med et fuldt, der begynder ens."""
    if ROMAN.match(a.rstrip(".")) or ROMAN.match(b.rstrip(".")):
        return "full" if a.rstrip(".") == b.rstrip(".") else ""
    # c/g lægges sammen i fornavne: XI-tekstlaget læser C som G (»Gai« for Cai, »P. G.« for P.C.)
    ka, kb = name_key(a).replace("g", "k"), name_key(b).replace("g", "k")
    if not ka or not kb:
        return ""
    if ka == kb:
        return "full"
    if _is_initial(a) and kb.startswith(ka):
        return "initial"
    if _is_initial(b) and ka.startswith(kb):
        return "initial"
    if min(len(ka), len(kb)) >= 4 and abs(len(ka) - len(kb)) <= 2 and (ka.startswith(kb) or kb.startswith(ka)):
        return "initial"                   # »Finn« ~ »Finnur« (men ikke »Bjørn« ~ »Bjørnstjerne«)
    fa, fb = (re.sub(r"[^a-zæøå]", "", fold(t)).replace("rn", "m") for t in (a, b))
    if min(len(ka), len(kb)) >= 4 and (edit1(ka, kb) or edit1(fa, fb)):    # OCR: »Roehus« ~ »Rochus«, »Bjørnstjeme«
        return "full"
    return ""


def _expand(toks: list[str]) -> list[str]:
    """»n.c.l.« -> ['n.', 'c.', 'l.'];  »j.g.« -> ['j.', 'g.']."""
    out = []
    for t in toks:
        if re.fullmatch(r"(?:[a-zæøåäöü]\.){2,}", t):
            out += [c + "." for c in t.split(".") if c]
        else:
            out.append(t)
    return out


def given_compat(a: list[str], x: list[str]) -> str:
    """Er almanakkens fornavne (a) forenelige med XI's (x)? -> 'full' | 'initials' | 'weak' | ''.
    'weak': den ene side har ingen fornavne (»Adler«). Den korteste liste skal passe ind i den længste."""
    a, x = _expand(a), _expand(x)
    if not a or not x:
        return "weak"
    short, long_ = (a, x) if len(a) <= len(x) else (x, a)
    used, kinds = set(), []
    for t in short:
        hit = next(((j, k) for j, u in enumerate(long_) if j not in used for k in [_tok_match(t, u)] if k), None)
        if not hit:
            return ""
        used.add(hit[0])
        kinds.append(hit[1])
    if all(k == "full" for k in kinds):
        return "full"                      # fulde navne må være et udvalg (»Gottlob« ~ »Carl Frederik Gottlob«)
    # hviler det på initialer, skal første fornavn svare til første (»N.S.« ~ »Selma« og »J.C.« ~ »Carl« afvises)
    return "initials" if _tok_match(a[0], x[0]) else ""


YEARS = re.compile(r"\((?:ca\.\s*)?(\d{4})(?:/\d+)?\s*[-–—]\s*(?:ca\.\s*)?(\d{2,4})\)?")
DIED = re.compile(r"\((?:[^()]*?\s)?død\s+(?:ca\.\s*)?(\d{4})")


def life_years(text: str) -> tuple[int | None, int | None]:
    m = YEARS.search(text or "")
    if m:
        b, d = m.group(1), m.group(2)
        if len(d) == 2:
            d = b[:2] + d
        return int(b), int(d)
    m = DIED.search(text or "")
    return (None, int(m.group(1))) if m else (None, None)


def years_relation(a: tuple, x: tuple) -> str:
    """'agree' | 'conflict' | ''. Afvigelse på 1 år tåles (registrene runder forskelligt)."""
    pairs = [(p, q) for p, q in zip(a, x) if p and q]
    if not pairs:
        return ""
    return "agree" if all(abs(p - q) <= 1 for p, q in pairs) else "conflict"


# ---------------------------------------------------------------- data

def _read(path, delim=","):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter=delim))


def _iso(s: str) -> int | None:
    try:
        return dt.date.fromisoformat(s).toordinal()
    except ValueError:
        return None


def diary_coverage(diary_rows):
    """{(bind, side): (første, sidste) dato som ordinal}. En side dækker også den sidste dato på siden før
    (en dagbogspost kan fortsætte over sideskiftet)."""
    by_page = defaultdict(list)
    order = []
    for r in diary_rows:
        key = (r["vol"], r["page"])
        if key not in by_page:
            order.append(key)
        o = _iso(r["date"])
        by_page[key] += [o] if o else []
    cov, prev_last = {}, None
    for key in order:
        ds = by_page[key]
        if ds:
            lo, hi = min(ds), max(ds)
            if prev_last and prev_last < lo and lo - prev_last <= 31:
                lo = prev_last
            cov[key] = (lo, hi)
            prev_last = hi
    return cov


class XIIndex:
    def __init__(self, entities, references, diary):
        self.persons = {}
        self.by_surname = defaultdict(list)
        self.by_len = defaultdict(set)
        self.by_raw = defaultdict(list)       # efternavn kun foldet (uden c/k-, ph/f-sammenlægning) til tegnforskel
        self.raw_by_len = defaultdict(set)
        for r in entities:
            if r["entity_type"] != "person":
                continue
            label = r["label"]
            if re.search(r",?\s*se(?: også)?:", label) and not r.get("description"):
                continue            # XI's egne krydshenvisninger
            sur, given, maiden = split_name(label)
            p = dict(id=r["entity_id"], label=label, description=r.get("description", ""), surname=sur,
                     given=given, maiden=maiden, years=life_years(label), label_key=label_key(label))
            self.persons[p["id"]] = p
            k, rk = name_key(sur), raw_key(sur)
            if k:
                self.by_surname[k].append(p)
                self.by_len[len(k)].add(k)
            if rk:
                self.by_raw[rk].append(p)
                self.raw_by_len[len(rk)].add(rk)
        cov = diary_coverage(diary)
        spans = defaultdict(list)
        self.n_pages = Counter()
        for r in references:
            if r["entity_id"] in self.persons:
                self.n_pages[r["entity_id"]] += 1
                c = cov.get((r["vol"], r["page"]))
                if c:
                    spans[r["entity_id"]].append(c)
        self.spans = {}
        for pid, ss in spans.items():      # sammenflet overlappende intervaller; sorteret til bisect
            ss.sort()
            merged = []
            for lo, hi in ss:
                if merged and lo <= merged[-1][1] + 1:
                    merged[-1][1] = max(merged[-1][1], hi)
                else:
                    merged.append([lo, hi])
            self.spans[pid] = ([m[0] for m in merged], [m[1] for m in merged])

    def candidates(self, surname):
        """-> (kandidater, fuzzy?). Først nøglelighed; ellers én tegnforskel (efternavne på mindst 4 bogstaver;
        under 6 kræver kaldet, at fornavnene passer fuldt — se run())."""
        k = name_key(surname)
        if not k:
            return [], False
        if k in self.by_surname:
            return list(self.by_surname[k]), False
        if len(k) < 4:
            return [], False
        out = {}
        for n in (len(k) - 1, len(k), len(k) + 1):
            for k2 in self.by_len.get(n, ()):
                if edit1(k, k2):
                    out.update((p["id"], p) for p in self.by_surname[k2])
        rk = raw_key(surname)                  # »Ochlenschlæger« ~ »Oehlenschlæger«: kun synlig før ch→k
        for n in (len(rk) - 1, len(rk), len(rk) + 1):
            for k2 in self.raw_by_len.get(n, ()):
                if edit1(rk, k2):
                    out.update((p["id"], p) for p in self.by_raw[k2])
        return list(out.values()), bool(out)

    def date_hits(self, pid, dates):
        if pid not in self.spans:
            return 0
        los, his = self.spans[pid]
        n = 0
        for d in dates:
            i = bisect.bisect_right(los, d + DATE_SLACK) - 1
            if i >= 0 and his[i] >= d - DATE_SLACK:
                n += 1
        return n


# ---------------------------------------------------------------- matching

def score_candidates(entry, cands, xi, dates):
    """-> [dict(p, compat, years, hits)] for forenelige kandidater (fornavne passer, levetid modsiger ikke)."""
    out = []
    for p in cands:
        compat = given_compat(entry["given"], p["given"])
        if not compat:
            continue
        if entry["maiden"] and p["maiden"] and not (entry["maiden"] == p["maiden"] or edit1(entry["maiden"], p["maiden"])):
            continue
        yr = years_relation(entry["years"], p["years"])
        if yr == "conflict":
            continue
        if p["years"][0] and dates and p["years"][0] > dt.date.fromordinal(min(dates)).year:
            continue                       # født efter almanakkens første omtale

        out.append(dict(p=p, compat=compat, years=yr, hits=xi.date_hits(p["id"], dates),
                        label_eq=bool(entry["label_key"]) and entry["label_key"] == p["label_key"],
                        given_eq=bool(entry["given"]) and [name_key(g) for g in entry["given"]] == [name_key(g) for g in p["given"]]))
    # navnefuld kandidat går forud for en kandidat uden fornavne (»Adler«), når almanakken har fornavne
    if entry["given"] and any(c["compat"] != "weak" for c in out):
        out = [c for c in out if c["compat"] != "weak"]
    out.sort(key=lambda c: (-c["hits"], c["years"] != "agree", c["compat"] != "full", c["p"]["id"]))
    return out


def _name_tier(entry, c):
    return "name" if entry["given"] and c["compat"] == "full" else "name_weak"


def decide(entry, viable):
    """-> (tier, valgt kandidat | None). Rækkefølge: datosammenfald > levetid > navnets præcision."""
    if not viable:
        return "none", None
    if len(viable) == 1:
        c = viable[0]
        if c["years"] == "agree" or c["hits"]:
            return "exact", c
        if c["compat"] == "weak" and not c["label_eq"]:
            # kun den ene side har fornavne (»Bull, Ole« ~ XI »Bull«; »Knox, frøken« ~ »Knox, John«): målt mod
            # ÷-opslagene giver det for mange falske koblinger (51 af 369), så det kobles ikke uden afgørelse
            return "none", None
        return _name_tier(entry, c), c
    top, second = viable[0], viable[1]
    if top["hits"] and top["hits"] >= 2 * second["hits"] and top["hits"] > second["hits"]:
        return "dates", top
    if second["hits"]:                     # to eller flere med lige mange sammenfald: navnet må ikke afgøre det alene
        return "ambiguous", None
    agree = [c for c in viable if c["years"] == "agree"]
    if len(agree) == 1:
        return "years", agree[0]
    for key in ("given_eq", "label_eq"):   # nøjagtigt samme fornavne / samme etiket (»Paschwitz, oberst«)
        same = [c for c in viable if c[key]]
        if len(same) == 1:
            return _name_tier(entry, same[0]), same[0]
    viable = [c for c in viable if c["compat"] != "weak"]
    if len(viable) == 1 and entry["given"]:
        return _name_tier(entry, viable[0]), viable[0]
    full = [c for c in viable if c["compat"] == "full"]
    if len(full) == 1 and entry["given"]:  # »Hornemann, Wilken«: kun ét fuldt fornavn; de andre passer på initial
        return "name", full[0]
    return "ambiguous", None


def evidence(c, n_dates):
    if not c:
        return ""
    return f"name={c['compat']}|years={c['years'] or '-'}|dates={c['hits']}/{n_dates}"


def _cand_str(viable, k=3):
    return " | ".join(f"{c['p']['id']} {c['p']['label']} [{c['compat']},{c['years'] or '-'},{c['hits']}]" for c in viable[:k])


def resolve_see(see, persons):
    """Krydshenvisningens mål -> ALMP-id'er. »Nicolai Aagesen« (fornavn først) og »Adler, J.G.« forstås begge."""
    see = re.split(r";|\bog\b", see)[0].strip(" .")
    keyfull = name_key(see)
    exact = [p for p in persons if not p["see"] and name_key(p["label"]) == keyfull]
    if exact:
        return [p["reg_id"] for p in exact]
    toks = see.split()
    if len(toks) >= 2 and "," not in see:               # »Nicolai Aagesen« -> »Aagesen, Nicolai«
        alt = name_key(toks[-1] + " " + " ".join(toks[:-1]))
        hit = [p for p in persons if not p["see"] and name_key(p["label"]) == alt]
        if hit:
            return [p["reg_id"] for p in hit]
    sur = name_key(see.split(",")[0]) if "," in see else name_key(toks[-1] if toks else "")
    same = [p for p in persons if not p["see"] and name_key(p["label"].split(",")[0]) == sur]
    if len(same) == 1:
        return [same[0]["reg_id"]]
    pref = [p for p in persons if not p["see"] and name_key(p["label"]).startswith(keyfull)] if keyfull else []
    return [p["reg_id"] for p in pref]


def load_decisions(path=DECISIONS):
    if not Path(path).exists():
        return {}
    out = {}
    for r in _read(path, "\t"):
        a, d = (r.get("alm_id") or "").strip(), (r.get("decision") or "").strip()
        if a and d:
            out[a] = (d, (r.get("note") or "").strip())
    return out


def run(persons, refs, xi, decisions):
    by_id = {p["reg_id"]: p for p in persons}
    dates_of = defaultdict(list)
    for r in refs:
        if r["register"] == "person" and r["valid"] == "1" and r["day"] and r["month"] and r["year"]:
            try:
                dates_of[r["reg_id"]].append(dt.date(int(r["year"]), int(r["month"]), int(r["day"])).toordinal())
            except ValueError:
                pass
    rows = {}
    for p in persons:
        aid = p["reg_id"]
        sur, given, maiden = split_name(p["label"])
        if "," not in p["label"] and len(p["label"].split()) == 2 and not xi.candidates(sur)[0]:
            sur, given, maiden = split_name(p["label"].replace(" ", ", ", 1))     # »Brun Alexander« (komma tabt i OCR)
        m = re.search(r",\s*(?:f\.|født)\s*([^,(.]+)", p["description"])
        if m and not maiden:
            maiden = name_key(m.group(1).split()[-1]) if m.group(1).split() else ""
        entry = dict(surname=sur, given=given, maiden=maiden, years=life_years(p["description"]), label_key=label_key(p["label"]))
        dates = dates_of.get(aid, [])
        row = dict(alm_id=aid, label=p["label"], xi_status=p["xi_status"], not_in_xi=p["not_in_xi"],
                   divsign_ocr=p["divsign_ocr"], see_target="", tier="", reg_id="", reg_label="",
                   suggested_reg_id="", auto_tier="", evidence="", n_alm_dates=len(dates), candidates="")
        cands, fuzzy = xi.candidates(sur)
        viable = score_candidates(entry, cands, xi, dates)
        if fuzzy and len(name_key(sur)) < 6:   # kort efternavn med tegnforskel (»Boyc« ~ »Boye«): kun ved fuldt fornavn
            viable = [c for c in viable if c["compat"] == "full"]
        tier, best = decide(entry, viable)
        if fuzzy and tier != "none":
            tier += "_fuzzy"
        row["candidates"] = _cand_str(viable)
        row["auto_tier"] = tier            # matcherens egen dom, før ÷-reglen, krydshenvisninger og afgørelser
        if aid in decisions:
            d, note = decisions[aid]
            row["tier"], row["evidence"] = "decision", f"decision: {note}" if note else "decision"
            if d.startswith("Reg"):
                row["reg_id"] = d
                row["reg_label"] = xi.persons.get(d, {}).get("label", "")
            else:
                row["reg_id"] = d                    # NEW | SKIP
        elif p["see"]:
            row["tier"] = "see"
            row["see_target"] = ";".join(resolve_see(p["see"], persons))
        elif p["not_in_xi"] == "1":
            row["tier"] = "divsign"
            if best and tier.split("_")[0] in ("exact", "dates", "years", "name"):
                row["suggested_reg_id"] = best["p"]["id"]
                row["evidence"] = f"{tier}: {evidence(best, len(dates))}"
        else:
            row["tier"] = tier
            if best:
                row["reg_id"], row["reg_label"] = best["p"]["id"], best["p"]["label"]
                row["evidence"] = evidence(best, len(dates))
        rows[aid] = row
    # krydshenvisninger arver målets kobling (et led; mål, der selv er krydshenvisninger, følges ikke videre)
    for row in rows.values():
        if row["tier"] != "see":
            continue
        targets = [t for t in row["see_target"].split(";") if t]
        regs = {rows[t]["reg_id"] or (t if rows[t]["tier"] in ("divsign",) or rows[t]["reg_id"] == "NEW" else "")
                for t in targets if t in rows}
        regs.discard("")
        if len(regs) == 1:
            row["reg_id"] = regs.pop()
            row["reg_label"] = xi.persons.get(row["reg_id"], {}).get("label", "") or by_id.get(row["reg_id"], {}).get("label", "")
        elif not targets:
            row["tier"] = "see_unresolved"
    return [rows[p["reg_id"]] for p in persons]


def merged_id(row):
    """Det id, opslaget har i det flettede register (Reg…, ALMP… eller '')."""
    if row["reg_id"] in ("SKIP",):
        return ""
    if row["reg_id"] == "NEW" or row["tier"] == "divsign":
        return row["alm_id"]
    tier = row["tier"].replace("_fuzzy", "")
    if tier in LINKED and row["reg_id"]:
        return row["reg_id"]
    return ""


def build_outputs(persons, refs, xi, cw, entities):
    pmap = {p["reg_id"]: p for p in persons}
    cw_by_id = {r["alm_id"]: r for r in cw}
    ref_rows, per_entity = [], defaultdict(list)
    for row in cw:
        mid = merged_id(row)
        if mid:
            per_entity[mid].append(row["alm_id"])
    for r in refs:
        if r["register"] != "person":
            continue
        row = cw_by_id[r["reg_id"]]
        mid = merged_id(row)
        date = ""
        if r["valid"] == "1" and r["day"] and r["month"] and r["year"]:
            try:
                date = dt.date(int(r["year"]), int(r["month"]), int(r["day"])).isoformat()
            except ValueError:
                date = ""
        ref_rows.append(dict(entity_id=mid, alm_id=r["reg_id"], tier=row["tier"], date=date, year=r["year"],
                             month=r["month"], day=r["day"], kind=r["kind"], raw=r["raw"], valid=r["valid"], fix=r["fix"]))
    dates_by_entity = defaultdict(list)
    for rr in ref_rows:
        if rr["entity_id"] and rr["date"]:
            dates_by_entity[rr["entity_id"]].append(rr["date"])

    merged = []
    tier_of = {row["alm_id"]: row["tier"] for row in cw}
    for r in entities:
        if r["entity_type"] != "person":
            continue
        eid = r["entity_id"]
        alm = per_entity.get(eid, [])
        own = [a for a in alm if tier_of[a] != "see"]
        ds = sorted(dates_by_entity.get(eid, []))
        merged.append(dict(
            entity_id=eid, source="xi+almanak" if alm else "xi", label=r["label"], description=r["description"],
            birth="", death="", xi_status="i_xi", xi_basis="",
            alm_ids=";".join(alm), alm_labels=" | ".join(pmap[a]["label"] for a in own),
            alm_description=" | ".join(pmap[a]["description"] for a in own if pmap[a]["description"] != pmap[a]["label"]),
            alm_tiers=";".join(tier_of[a] for a in alm), n_alm_refs=len(ds), alm_first=ds[0] if ds else "",
            alm_last=ds[-1] if ds else "", n_diary_pages=xi.n_pages.get(eid, 0)))
    for row in cw:
        if merged_id(row) != row["alm_id"]:
            continue
        p = pmap[row["alm_id"]]
        ds = sorted(dates_by_entity.get(row["alm_id"], []))
        b, d = life_years(p["description"])
        merged.append(dict(
            entity_id=row["alm_id"], source="almanak", label=p["label"], description=p["description"],
            birth=b or "", death=d or "", xi_status=p["xi_status"], xi_basis=p["xi_basis"],
            alm_ids=";".join(per_entity.get(row["alm_id"], [])), alm_labels=p["label"], alm_description="",
            alm_tiers=";".join(tier_of[a] for a in per_entity.get(row["alm_id"], [])), n_alm_refs=len(ds),
            alm_first=ds[0] if ds else "", alm_last=ds[-1] if ds else "", n_diary_pages=0))
    return merged, ref_rows


REVIEW_ORDER = ("divsign_conflict", "missing_link", "ambiguous", "name_weak", "fuzzy", "see_unresolved",
                "divsign_text_disagrees")


def review_rows(cw, pmap):
    out = []
    for row in cw:
        p = pmap[row["alm_id"]]
        base = dict(alm_id=row["alm_id"], label=row["label"], xi_status=row["xi_status"], tier=row["tier"],
                    reg_id=row["reg_id"] or row["suggested_reg_id"], evidence=row["evidence"],
                    candidates=row["candidates"], pdf_page=p["pdf_page"], raw=p["raw"])
        issues = []
        t = row["tier"]
        if t == "decision":
            continue
        if t == "divsign" and row["suggested_reg_id"]:
            issues.append("divsign_conflict")
        if t in ("none", "none_fuzzy") or t.startswith("ambiguous"):
            issues.append("missing_link" if t.startswith("none") else "ambiguous")
        if t.startswith("name_weak"):
            issues.append("name_weak")
        elif t.endswith("_fuzzy") and not t.startswith(("none", "ambiguous")):
            issues.append("fuzzy")
        if t == "see_unresolved":            # krydshenvisning, hvis mål ikke findes (flere mål er normalt: »Bruun«)
            issues.append("see_unresolved")
        if row["not_in_xi"] != row["divsign_ocr"]:
            issues.append("divsign_text_disagrees")
        for i in issues:
            out.append(dict(issue=i, **base))
    out.sort(key=lambda r: (REVIEW_ORDER.index(r["issue"]), r["alm_id"]))
    return out


def _write(path, rows, delim=","):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), delimiter=delim)
        w.writeheader()
        w.writerows(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--out", type=Path, default=BUILD)
    args = ap.parse_args(argv)
    persons = _read(REG_DIR / "almanak_register_persons.csv")
    refs = _read(REG_DIR / "almanak_register_refs.csv")
    entities = _read(NORM / "entities.csv")
    xi = XIIndex(entities, _read(NORM / "references.csv"), _read(NORM / "diary.csv"))
    decisions = load_decisions()
    cw = run(persons, refs, xi, decisions)
    merged, ref_rows = build_outputs(persons, refs, xi, cw, entities)
    pmap = {p["reg_id"]: p for p in persons}
    review = review_rows(cw, pmap)

    _write(args.out / "almanak_person_xi_crosswalk.csv", cw)
    _write(args.out / "almanak_persons_merged.csv", merged)
    _write(args.out / "almanak_person_refs.csv", ref_rows)
    _write(args.out / "almanak_person_xi_review.tsv", review, "\t")

    tiers = Counter(r["tier"] for r in cw)
    own = [r for r in cw if r["tier"] not in ("see", "see_unresolved")]
    no_sign = [r for r in own if r["not_in_xi"] != "1"]
    linked = [r for r in no_sign if merged_id(r).startswith("Reg")]
    print(f"XI-personer: {len(xi.persons)}; almanakopslag: {len(cw)} ({len(cw) - len(own)} krydshenvisninger)")
    print("tiers:", dict(sorted(tiers.items(), key=lambda kv: -kv[1])))
    print(f"uden ÷: {len(linked)} af {len(no_sign)} koblet til en Reg "
          f"({sum(r['tier'].startswith('name') for r in linked)} kun på navn, heraf "
          f"{sum(r['tier'].startswith('name_weak') for r in linked)} svage)")
    div = [r for r in own if r["tier"] == "divsign"]
    fp = Counter(r["auto_tier"] for r in div if r["auto_tier"].replace("_fuzzy", "") in LINKED)
    print(f"÷: {len(div)} nye personer (ALMP); matcheren ville have koblet {sum(fp.values())} af dem "
          f"(÷ som facit: falske koblinger pr. tier {dict(fp)}) -> divsign_conflict i gennemsynet")
    print(f"flettet register: {len(merged)} rækker; henvisninger: {len(ref_rows)} "
          f"({sum(1 for r in ref_rows if r['entity_id'])} med id); gennemsyn: {len(review)} ({dict(Counter(r['issue'] for r in review))})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
