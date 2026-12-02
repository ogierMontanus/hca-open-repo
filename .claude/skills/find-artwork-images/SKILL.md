---
name: find-artwork-images
description: Find freely reusable images for BILLEDKUNST works that still have none on the site (data/curated/work_images_missing.csv) — searching Wikimedia Commons, Wikidata, SMK, Europeana and other open repositories, verifying each match against collection and title before it is added. Use when asked to find, add or improve artwork images, or to work through the "mangler billede"-listen.
---

# Find værkbilleder (BILLEDKUNST)

Mål: flere digitale illustrationer på `billedkunst.html`/`work.html`. Et billede
må kun med, hvis (1) det **frit kan genbruges**, og (2) det er **det rigtige
værk** — samme maleri/skulptur, samme samling, ikke en kopi, en anden version
eller et andet værk af samme kunstner. Intet gættes fra hukommelsen
(CLAUDE.md: Faktakontrol).

Baggrund og pipeline: `docs/data-model/billedkunst-kunstnerregister.md`.
Wikidata-fælder (rigtigt emne, forkert maleri): `docs/data-model/wikidata-hero-images.md`.

## 0. Arbejdsliste

```powershell
python scripts/build_mockup/build_works_extra.py
python scripts/build_mockup/report_missing_work_images.py   # -> data/curated/work_images_missing.csv
```

Listen er sorteret efter `refs` (omtaler i dagbøgerne) — tag de mest omtalte
først. `reason` siger, hvorfor værket mangler billede:

| reason | hvad der er sket | næste skridt |
|---|---|---|
| `no-link` | Søren har intet link (heraf 39 er museums-poster uden værk) | søg på titel + kunstner + samling (trin 2) |
| `no-match` | linkets museums-id findes ikke på Wikidata | søg på inventarnummer/titel (trin 2b) |
| `no-image` | emnet/siden findes, men uden frit billede | tjek Commons for samme værk (trin 2a) |
| `not-free` | Vatikanmuseerne, Galleria Borghese, Zeri, Catalogo generale: ingen frie billeder | søg på Commons/Wikidata via titel (trin 2) — aldrig scrap museets billede |
| `description` | linket er en beskrivelse, ikke et foto | læs beskrivelsen for inv.nr./samling, søg derefter (trin 2) |
| `no-lookup` | værten er ikke dækket af `billedkunst_image_lookup.py` | udvid scriptet, hvis værten har mange værker (se trin 4) |
| `rejected` | tidligere manuelt afvist | læs `detail`, forsøg kun hvis der er nyt at gå efter |

## 1. Hvad tæller som "frit"

- **Commons**: licensen står i filens `extmetadata` (`LicenseShortName`) — brug den, ikke hukommelsen. CC0, Public domain, PD-old, CC BY og CC BY-SA kan bruges med kreditering. Afvis "Fair use", "All rights reserved", ukendt licens.
- **Museets egen API/side**: kun når museet selv mærker billedet frit (SMK `public_domain=true`, Thorvaldsens Museum "Public Domain", AIC `is_public_domain`, Europeana `reusability=open`). Gengiv museets egen markering i `license`.
- 2D-værker af kunstnere døde før 1900 er i public domain, men reproduktionsfotoet kan ikke desto mindre være beskyttet (især i Tyskland/Italien). Kræv derfor en **eksplicit licens på filen**, ikke blot kunstnerens dødsår.
- Skulptur/arkitektur af nyere kunstnere (Jerichau-Baumann, Bissen, Thorvaldsen m.fl. er døde >70 år) er fine; tjek fotografens licens.
- **Ikke**: Google Arts & Culture (ingen åben licens), Web Gallery of Art direkte (kun til privat/undervisningsbrug — men samme fil kan ligge på Commons med PD-licens), Vatikanmuseerne, Galleria Borghese, Fondazione Zeri, Catalogo generale, Alinari. Links dertil beholdes som kildehenvisning, billedet hentes ikke.

## 2. Kilder — i prioriteret rækkefølge

Status: **verificeret** = kaldt live 2026-12-02; **kandidat** = kendt, men ikke afprøvet her — afprøv med ét kald og læs licensfeltet, før noget importeres.

### 2a. Wikimedia Commons — `commons.wikimedia.org/w/api.php` (verificeret)
Standardkilden; alle billeder har licens + ophav i `extmetadata`.
- Fulltekst i filnavnerum: `action=query&list=search&srnamespace=6&srsearch=<titel> <kunstner> <samling>`.
- Kategorier: `Category:<Kunstner>` → underkategorier pr. samling; antikke skulpturer har kategorier pr. værk ("Venus de' Medici", "Barberini Faun").
- Metadata: `prop=imageinfo&iiprop=url|extmetadata&iiurlwidth=640`. `scripts/build_mockup/fetch_work_images.py` gør det automatisk, når filnavnet står i `works_wikidata.csv`.

### 2b. Wikidata — `www.wikidata.org/w/api.php` (verificeret)
Brug **MediaWiki-API'et**, ikke `query.wikidata.org` (SPARQL rate-limiter til 1 kald/min og gav 429).
- Eksakt id-match: `list=search&srsearch=haswbstatement:"P8335=<id>"` — tilsvarende P3272 (Zeri), P9394 (Louvre), P8948 (Pinakothek), P8917 (SKD Dresden), P8905 (Prado), P5783 (Cranach), P13325 (National Gallery), P11807 (WGA), P4701 (Google A&C), P9051 (Catalogo), P217 (inventarnr. — **kun sammen med samling P195**, inventarnumre er ikke globalt entydige).
- Emne for kunstner + samling: `haswbstatement:P170=<Q>` + `P195=<Q>`; læs `P18` (billede), `P195` (samling), `P217`, `P571` (datering).
- Verifikation: samlingen (`P195`) skal svare til titlens/Sørens sted; flere emner med samme id = afvis.

### 2c. Danske åbne kilder
- **SMK** — `api.smk.dk/api/v1/art/?object_number=KMS…` og `/art/search/?keys=…` (verificeret). Kun `public_domain=true && has_image`; `image_thumbnail` er direkte JPEG.
- **Thorvaldsens Museum** — `kataloget.thorvaldsensmuseum.dk/<inv.nr.>` (A…/B…/AX…) (verificeret). Hovedbilledet er `img[data-i="0"]`; copyright-blokken efter billedet siger "Public Domain" eller ej. Håndterer 17 af 22 forsøg.
- **Det Kgl. Bibliotek** — `kb.dk` (digitale samlinger, Illustreret Tidende m.fl.) (kandidat; `epub3.kb.dk` er kun dagbogs-EPUB'en, ikke billeder).
- **Frederiksberg Museerne, Hirschsprung, Ny Carlsberg Glyptotek, Det Kongelige Teater** — kandidat; hold øje med "frit billede"-markering pr. værk.

### 2d. Internationale åbne API'er
- **Europeana** — `api.europeana.eu/record/v2/search.json?wskey=api2demo&query=…&reusability=open&media=true` (verificeret med demo-nøglen; en egen nøgle kan bestilles gratis). `edmIsShownBy` = billede, `rights` = licens. Kvaliteten varierer: bøger og småbilleder dominerer — tjek altid titel + udbyder.
- **Art Institute of Chicago** — `api.artic.edu/api/v1/artworks/search?q=…&fields=id,title,is_public_domain,image_id` (verificeret); IIIF-billede fra `image_id`. Kun hvis værket faktisk hænger i AIC.
- **Rijksmuseum** — `data.rijksmuseum.nl/search/collection?creator=…` (200; det gamle `/api/nl/collection?key=` er nedlagt, 410). CC0/PD; kun relevant for hollandske værker (Ostade, Everdingen, Teniers …).
- **Kandidater (ikke afprøvet)**: Nationalmuseum Stockholm, National Gallery of Art (data på GitHub, `opendata`), Städel, SKD Dresden Online Collection, Kunsthistorisches Museum Wien, Belvedere Wien, Museo del Prado (billeder via Wikidata P8905 → Commons), Louvre `collections.louvre.fr` (429 ved automatisk opslag — gå via Wikidata P9394 i stedet). Met Museum-API'et (`collectionapi.metmuseum.org`) svarede 410 den 2026-12-02: antag nedlagt/ændret, indtil det er afprøvet.
- Blokeret for automatiske opslag (403/429) — brug ikke: `digitaltmuseum.org`, `nga.gov` (HTML-sider).

## 3. Verificér, derefter importér

For hvert fund, før noget skrives til en fil:

1. **Samme værk?** Titel + kunstner + **samling/sted** (Sørens `venue_identified`, `city`) skal stemme med kildens. Specielle fælder (alle set i denne pipeline): *kopi* i registret ↔ original på billedet (Reg000738), samme motiv i flere versioner (Murillos Immaculata, Veroneses Justina: alterbillede i Padova ≠ Uffizi-versionen), ukendt/omtilskrevet maler (`attributionNote`), skulpturer med både original og afstøbning.
2. **Licens læst fra kilden**, ikke gættet.
3. Noter *hvordan* det blev bekræftet (kort) — se `notes`-kolonnen i `works_wikidata.csv`.

Importvej:
- **Commons-fil fundet manuelt** → ny række i `data/curated/works_wikidata.csv` (`rid, wd, image_filename, attribution_note, verified_via, notes`; filnavnet uden `File:`, mellemrum eller `_`). Har registrets attribution ændret sig (kopi, "tilskrevet"), skriv det i `attribution_note` — det vises for læseren.
- **Fund via Sørens link** → kør `python scripts/parsers/billedkunst_image_lookup.py`; gennemgå `work_image_sources.csv` (titel ↔ `match_label` ↔ `collection`); sæt `status=reject` og en note, der starter med `manuel`, hvis det er forkert (overlever en ny kørsel).
- Så: `python scripts/build_mockup/fetch_work_images.py` → `python scripts/build_mockup/build_works_extra.py` → `python -m pytest tests/test_billedkunst_kunstnerregister.py`.
- Mål i commit-beskeden: hvor mange billeder, hvilke kilder, hvilke afvist.

## 4. Udvid automatikken, når en vært gentager sig

`billedkunst_image_lookup.py` kender værterne i `WD_ID_RULES` (id-regex → Wikidata-egenskab). Når `report_missing_work_images.py` viser mange `no-lookup` fra samme vært, tjek om Wikidata har en ekstern-id-egenskab for den (P1630 formatter-URL; hent én gang og cache) og tilføj en regel. Hyppigste uløste værter pr. 2026-12-02: `khm.at`, `sammlung.pinakothek.de`, `catalogo.beniculturali.it`, `museivaticani.va` (ikke frit), `collezionegalleriaborghese.it` (ikke frit).

## 5. Etikette

- Brug en beskrivende `User-Agent` uden personoplysninger (`hca-register-build/1.0 (research project)`).
- Respektér `Retry-After`; lad ≥1,5 s gå mellem Wikidata-kald, ≥0,3 s mellem billeddownloads. Kør i baggrunden — 100+ opslag tager minutter.
- Omgå ikke blokeringer (403/429) med andre klienter eller proxies; vælg en anden kilde.
- Hent miniaturer (maks. 640×720); gem aldrig originaler i repoet.
