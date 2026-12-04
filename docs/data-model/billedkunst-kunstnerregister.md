# Billedkunst: Søren Dall-Hansens kunstnerregister og værkbilleder

Status: indarbejdet 2026-12-02 (kilde: regneark af 30.11.2026)

Søren Dall-Hansen har kurateret alle 902 BILLEDKUNST-værker i
*Malerier og Tegninger* og *Skulptur* (ikke *Museer og Samlinger*): kunstner,
udstillingssted, by/land, WGS84-koordinater med en usikkerhedsstatus og et
link til et foto eller en beskrivelse af værket. Samme data ligger bag hans
webkort over udstillingssteder:
<https://hca-billedkunstens-steder-vaerker.soren-dall-hansen.chatgpt.site/>

Søren anbefaler `HCA_Kunstnerregister_WGS84_30112026.xlsx`. Det andet
regneark fra samme dag (`5-WORK-V0.99-opdateret-med-Kunstnerregister-30112026.xlsx`)
er hele værkregistret med samme kunstnerdata flettet ind; det bruges ikke.

## Pipeline

| Trin | Script | Output (committes) | Netværk |
|---|---|---|---|
| 1. Indlæs regnearket | `scripts/normalization/kunstnerregister_to_csv.py` | `data/curated/billedkunst_kunstnerregister.csv` | nej |
| 2. Find billeder ud fra linkene | `scripts/parsers/billedkunst_image_lookup.py` | `data/curated/work_image_sources.csv` | ja |
| 3. Hent miniaturer | `scripts/build_mockup/fetch_work_images.py` | `mockup/img/works/<Reg-id>.jpg`, `data/curated/work_images.csv` | ja |
| 4. Byg sitet | `scripts/build_mockup/build_works_extra.py` (stage 4a) | `mockup/data/works-extra.js` (gitignored) | nej |

Trin 1–3 køres lokalt, når Søren leverer en ny udgave; CI kører kun trin 4.

```powershell
python scripts/normalization/kunstnerregister_to_csv.py --input raw/<ny fil>.xlsx
python scripts/parsers/billedkunst_image_lookup.py
python scripts/build_mockup/fetch_work_images.py
python scripts/build_mockup/build_works_extra.py
```

## Kunstner

Sørens `artist` erstatter titel-heuristikken (`artist_from_billedkunst_title`,
se `billedkunst-artist-extraction.md`), hvor han angiver en værdi. Det retter
heuristikkens kendte fejllæsninger ("S. Maria", "Jupiters Ørn", "S. Croce"
som "kunstnere") og dækker værker, hvis titel slet ikke nævner kunstneren.

Hans værdier er skrevet til at blive læst, så `kunstner_authors()` i
`build_works_extra.py` udleder facet-navne og bevarer den fulde ordlyd som
`artistNote` på værksiden:

| Kunstnerregistret | Kunstner-facet | Værksiden viser også |
|---|---|---|
| `Rafael (kopi)` | Rafael | Rafael (kopi) |
| `Rafael, Giulio Romano` | Rafael · Giulio Romano | — |
| `Anton Wortmann, efter Bernt Notke` | Anton Wortmann | hele teksten |
| `Ukendt romersk billedhugger` | — (ingen person) | hele teksten |
| `Ukendt …; Bertel Thorvaldsen (restaurering)` | — (restauratoren er ikke ophavsmand) | hele teksten |

Ignoreret som ikke-kunstnere (kolonneforskydninger, meldt tilbage til Søren):
`Capitol` (Reg001569), `Hera Farnese` (Reg001847), `Arco Clementino`
(Reg000529). Rettet: `Giarmbologna` → Giambologna (Reg001272),
`W. Marstrand, Roskilde Domkirke` → W. Marstrand (Reg000493).

## Udstillingssted (stedfæstning)

Vises på værksiden i en "tilføjet"-boks (beriget data, jf.
`docs/external-links.md` §2a): identificeret sted, by, land, status
("Identificeret", "Ca. placering", "På Andersens tid", …) og Sørens
bemærkning, og et link "Vis på kortet →" til `kort.html#work=<Reg-id>`.
Koordinaterne ligger i `WORKS_EXTRA[rid].exhibit.lat/lon(/lat2/lon2)` og i den
lille `mockup/data/works-geo.js` (886 værker, gitignored, bygges af
`build_works_extra.py`), som `mockup/js/kort-works.js` bruger til kortets
*Billedkunst*-lag: slået fra som standard, til ved `#work=…`; ét firkantet
markør pr. koordinat (fyldt = "Identificeret", stiplet = omtrentlig), popup med
alle værker på stedet; værker med to positioner ("To steder") får begge.
Status "Ikke et sted" og værker uden koordinater vises ikke.

**Museer og kunstsamlinger** (type på kortet, egen afkrydsning og rudeformet pin):
de 40 poster med koordinater i *Museer og Samlinger* i værkregisteret
(`raw/5-WORK-V0.99-…xlsx`; kunstnerregistret dækker dem ikke), indlæst af
`scripts/normalization/billedkunst_samlinger_to_csv.py` til
`data/curated/billedkunst_samlinger.csv`. Arkets titler er omdøbt i forhold til
registret, så 19 er koblet manuelt til Reg-id (`RID_BY_WORK`); begge Sevilla-poster
hører til Reg002984 (anden position = `lat2/lon2`). Værksiden får et
"Placering"-felt med "Vis på kortet →". Sted-facetten på
`billedkunst.html` er uændret (byer/gallerier fra titlerne, 1800-tallets
navne).

## Links og billeder

**Linket** (785 værker; 578 "Foto", 207 "Beskrivelse") vises diskret under
titlen på værksiden som "Foto af værket · <vært> ↗" og kan filtreres med
facetten *Illustration* på `billedkunst.html`.

**Billeder vist på sitet.** Sitets CSP tillader kun billeder fra sitet selv
(`img-src 'self'`, `docs/security.md`), så hotlinkede Commons-billeder blev
blokeret på GitHub Pages. Billeder hentes derfor som lokale miniaturer
(maks. 640×720 px, JPEG) til `mockup/img/works/`. Kun frit genbrugelige
kilder bruges, og licens og ophav vises under billedet:

- **Wikimedia Commons** — Sørens link er selv en Commons-fil, eller linket er
  en museumsside med et id, som Wikidata har en ekstern-id-egenskab for
  (Uffizi P8335, Fondazione Zeri P3272, Louvre P9394, Pinakothek P8948,
  SKD P8917, Prado P8905, Cranach P5783, Web Gallery of Art P11807,
  Google Arts & Culture P4701, National Gallery P13325, Catalogo generale
  P9051). Wikidata-emnet med netop det id slås op, og dets P18 bruges. Det
  er et eksakt id-match fra en kurateret kilde, ikke en titelsøgning.
- **Statens Museum for Kunst** — SMK's åbne API, kun `public_domain`.
- **Thorvaldsens Museum** — katalogets hovedbillede, kun når siden selv
  mærker fotoet Public Domain.
- **`data/curated/works_wikidata.csv`** — de eksisterende hånd-verificerede
  Commons-billeder; de har forrang.

Manuel gennemgang af forslagene (titel ↔ Wikidata-etiket ↔ samling) afviste
tre, markeret `reject` med en `manuel …`-note, som overlever en ny kørsel:
Reg000300 (Bartolinis "Dirce" ≠ registrets "Bakkantinde"?), Reg000738
(kopien i München; billedet viser originalen i Uffizi) og Reg002890
(alterbilledet i Padova; Wikidata-emnet er Uffizi-versionen).

Ikke brugt: museer uden fri licens eller uden et id, Wikidata kender
(Vatikanmuseerne, Galleria Borghese, Fondazione Zeri-fotografier m.fl.). De
er stadig tilgængelige via linket.

## Værker uden billede

`python scripts/build_mockup/report_missing_work_images.py` skriver
`data/curated/work_images_missing.csv` (værk, omtaler, kunstner, sted, linkvært,
årsag), sorteret efter antal omtaler i dagbøgerne. Fremgangsmåden til at finde
flere frie billeder, kildeliste og regler for verifikation: skill
`.claude/skills/find-artwork-images/SKILL.md`.
