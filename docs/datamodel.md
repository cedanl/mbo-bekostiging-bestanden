---
icon: lucide/database
---

# Datamodel

De ETL produceert een star schema: drie dimensietabellen, zeven feittabellen en
één metadata-tabel. Het star schema staat in `<output>/datamodel/` en is de
enige output van de pipeline. Interne analysetabellen worden niet naar schijf
geschreven.

---

## Star schema

```
                    ┌──────────────────┐
                    │  dim_deelnemer   │
                    ├──────────────────┤
                    │ _persoon_id (PK) │
                    │ Geboortedatum    │
                    │ Geslacht         │
                    │ Postcodecijfers  │
                    │ Gemeente         │
                    │ Nationaliteit1*  │
                    │ CodeGeboorteland*│
                    │ ...              │
                    └────────┬─────────┘
                             │
┌──────────────────┐         │         ┌──────────────────┐
│  dim_opleiding   │         │         │  dim_instelling  │
├──────────────────┤         │         ├──────────────────┤
│ Opleidingcode(PK)│    ┌────┴────┐    │ BRIN (PK)        │
│ Niveau           │    │  fact_  │    │ Instelling_naam  │
│ Opleiding_naam   ├────┤inschri- ├────┤ Instelling_plaats│
│ Opleiding_domein │    │ jving   │    └──────────────────┘
│ Opleiding_subgrp │    ├─────────┤
│ Opleiding_dossier│    │ levering│
│ Opleiding_leerweg│    │_pers_id │◄── FK naar dim_deelnemer
│ Opl_sectorkamer  │    │Oplcode  │◄── FK naar dim_opleiding
└──────────────────┘    │BRIN     │◄── FK naar dim_instelling
                        │Studiejr │
                        │ periode- │
                        │attributen│
                        │+aggregaat│
                        └─────────┘
```

## Tabellen

Vijftien tabellen: drie dimensies, acht feiten en vier metatabellen. Klik op een naam voor de details.

| Tabel | Grain |
|---|---|
| [`dim_deelnemer`](#dim_deelnemer) | Persoon |
| [`dim_opleiding`](#dim_opleiding) | Opleiding |
| [`dim_instelling`](#dim_instelling) | Instelling |
| [`fact_inschrijving`](#fact_inschrijving) | ISP-inschrijvingsperiode, of TBGI-inschrijving zonder ISP |
| [`fact_inschrijving_schooljaar`](#fact_inschrijving_schooljaar) | Persoon × instelling × inschrijving × schooljaar |
| [`fact_bpv`](#fact_bpv) | BPV-overeenkomst |
| [`fact_kzd`](#fact_kzd) | Keuzedeel-resultaat |
| [`fact_amo`](#fact_amo) | BGO-resultaat (voorheen AMO) |
| [`fact_geo`](#fact_geo) | GEO-examenonderdeel |
| [`fact_bekostiging`](#fact_bekostiging) | GRONDSLAG BII, TBGI Teldatum |
| [`fact_bekostiging_diploma`](#fact_bekostiging_diploma) | GRONDSLAG BID, TBGI Diploma |
| [`meta_leveringen`](#meta_leveringen) | Leveringsbestand |
| [`meta_koppelkeuzes`](#meta_koppelkeuzes) | Koppeling |
| [`meta_referentiedata`](#meta_referentiedata) | Referentiebestand |
| [`meta_canonicalisatie`](#meta_canonicalisatie) | Leveringspaar |

### `dim_deelnemer`

- **Grain:** Persoon
- **Sleutel:** `_persoon_id`

Persoonskenmerken (geslacht, geboorteland, gemeente …). `Geboortedatum_precisie` (`dag`/`maand`/`jaar`) geeft aan of dag of maand onbekend was (`00` in de bron); de datum is dan de 1e van de maand/het jaar. Bij jaar `0000` is de datum null en de precisie `onbekend`

### `dim_opleiding`

- **Grain:** Opleiding
- **Sleutel:** `Opleidingcode`

CREBO-attributen incl. S-BB koppeltabel

### `dim_instelling`

- **Grain:** Instelling
- **Sleutel:** `BRIN`

Naam en vestigingsplaats van elke BRIN in de feiten (ook als die alleen in de bekostiging voorkomt)

### `fact_inschrijving`

- **Grain:** ISP-inschrijvingsperiode, of TBGI-inschrijving zonder ISP
- **Sleutel:** `_inschrijving_periode_id`

Centrale feittabel op periode-grain (bronreconstructie); bevat periode-attributen en aggregaten. `Bron` = `ISP` (RO/GRONDSLAG-periode) of `TBGI` (inschrijving die alleen in TBG-i staat, #196). Geen jaargebonden vlaggen: die staan in `fact_inschrijving_schooljaar` (#201)

### `fact_inschrijving_schooljaar`

- **Grain:** Persoon × instelling × inschrijving × schooljaar
- **Sleutel:** `BRIN` + `_persoon_id` + `Inschrijvingvolgnummer` + `Schooljaar`

Eén rij per schooljaar waarin een inschrijving op de peildatum (1 oktober) actief is, met hoofdinschrijving, telling, bekostigd, JR, DR en Entree. FK `_inschrijving_periode_id` wijst de periode aan die de peildatum dekt

### `fact_bpv`

- **Grain:** BPV-overeenkomst
- **Sleutel:** `levering` + `_persoon_id` + `Inschrijvingvolgnummer` + `Volgnummer`

Alle BPV-periodes per inschrijving

### `fact_kzd`

- **Grain:** Keuzedeel-resultaat
- **Sleutel:** `levering` + `_persoon_id` + `Inschrijvingvolgnummer` + `Resultaatvolgnummer`

KZD-resultaten per inschrijving; `Behaald` (bool) is exact bepaald uit de waardenlijst (`Behaald`/`Niet behaald`), null bij een onbekende waarde

### `fact_amo`

- **Grain:** BGO-resultaat (voorheen AMO)
- **Sleutel:** `levering` + `_persoon_id` + `Inschrijvingvolgnummer` + `Resultaatvolgnummer`

BGO-onderdelen (voorheen AMO, AMvB-onderdelen) per inschrijving; per inschrijving telt `AMO_Aantal` in `fact_inschrijving` ze per periode. Vanaf PvE 4.9 heet het recordtype `BGO` (Beroepsgericht-onderdeel); AMO- en BGO-regels komen beide in deze tabel, de naam blijft `fact_amo` ([AMO](recordtypes/amo.md), #460)

### `fact_geo`

- **Grain:** GEO-examenonderdeel
- **Sleutel:** `levering` + `_persoon_id` + `Inschrijvingvolgnummer` + `CodeGeneriekExamenonderdeel`

Eindcijfers IE/CE per onderdeel in long format

### `fact_bekostiging`

- **Grain:** GRONDSLAG BII, TBGI Teldatum
- **Sleutel:** `levering` + `_persoon_id` + `Inschrijvingvolgnummer` + `Teldatum`

Bekostigingsgrondslagen per inschrijving per teldatum (1-10 / 1-2); `Bron` = `BII` of `TBGI`

### `fact_bekostiging_diploma`

- **Grain:** GRONDSLAG BID, TBGI Diploma
- **Sleutel:** `levering` + `_persoon_id` + `Inschrijvingvolgnummer` + `Resultaatvolgnummer`

Diplomawaarde-bijdragen (`BijdrageDiplomawaarde`) per behaald diploma; `Bron` = `BID` of `TBGI`. Een BID neemt `Inschrijvingvolgnummer`, `Opleidingcode` en `DatumBehaald` (= `DatumResultaat`) over van het DIP-record met hetzelfde `Resultaatvolgnummer` (#258)

### `meta_leveringen`

- **Grain:** Leveringsbestand
- **Sleutel:** `levering`

Elke verwerkte levering, met VLP + SLR metadata (leveringsdatum, aantallen zoals `AantalBII`/`AantalBID`, vanaf PvE 4.9 `AantalPVG`) waar het bestand die heeft; bij TBGI (XML) zijn die velden leeg. Observatievenster (#211): `Peilgrens` (laatste waarneembare datum), `Peilgrens_bron` (`DatumEindePeriode`, `DatumAanmaak` of bij TBGI `Teldatum`) en `Laatste_peildatum` (laatste 1 oktober die de levering kan waarnemen). Zelfde `levering`-labels als in de feiten en `quality.json`. Na `run_star` ook het ruwe bronbestand (#300): `Bronbestand` (naam, geen pad), `Bronbestand_sha256` en `PvE_versie` (de `schema_version` van het schema waarmee het is ingelezen); leeg voor prepared-mappen van vóór #300

### `meta_koppelkeuzes`

- **Grain:** Koppeling
- **Sleutel:** `koppeling`

Per links-join (PER, ISG, VLP, ISE, DIP, GEO, BID.DIP, meta_leveringen): hoeveel sleutels meer dan één kandidaat hadden en hoeveel rijen daardoor wegvielen. De keuze hangt nooit af van de rijvolgorde; bij DIP wint de meest recente `DatumResultaat` (#209)

### `meta_referentiedata`

- **Grain:** Referentiebestand
- **Sleutel:** `bestand`

Herkomst van de referentietabellen in `metadata/` uit `metadata/referentiedata.json` (#132): `bron`, `opgenomen` (datum van opname in de repo), `dekking_tot` (laatste datum waarvoor de lijst de opleidingen dekt; voor de opleidingsreferenties), `sha256`, `rijen`, en `afwijkend` als het bestand op schijf een andere inhoud heeft dan het manifest. In het manifest staan daarnaast `bron_url` of, voor de niet-openbare DUO-decodeerbestanden, `bron_bestand`, en `bewerking` (#316): de CSV's uit #19 zijn DUO-`Dec_*`-bestanden uit de 1cijferHO-levering, `crebo.csv` komt van S-BB

### `meta_canonicalisatie`

- **Grain:** Leveringspaar
- **Sleutel:** `levering`, `vervangen_door`, `reden`

Vervangen leveringen: aantal inschrijvingen en ISP-perioden dat door een recentere levering is vervangen; leeg zonder overlap

### Alleen in de brondata: `PVG`

Praktijkverklaringen (recordtype `PVG`, nieuw in PvE 4.9) staan in de brondata (`PVG.parquet` in
`02-prepared`, RO en GRONDSLAG), gepseudonimiseerd zoals de andere recordtypes. Het star schema heeft er nog
geen tabel voor; bewust (besluit A1, #465): pas bij echte leveringen vanaf 08-2027 en na #464. De dekking in `quality.json` noemt PVG met een verklaring en
zonder ernst ([PVG](recordtypes/pvg.md)).


## Attributen en koppelingen

### S-BB-attributen in `dim_opleiding`

`Opleiding_geldig_van`/`Opleiding_geldig_tot` zijn de
looptijd van de kwalificatie in de S-BB-crebolijst, niet van de prijsfactor: een verlopen
code is voor inschrijvingen uit die looptijd gewoon correct. `Opleiding_prijsfactor` is de
referentiewaarde uit die lijst. De prijsfactor waarmee DUO werkelijk bekostigt, staat per
teldatum als `PrijsfactorMBO` in `fact_bekostiging`; gebruik die voor bekostigingsanalyses.

### Detailfeiten koppelen aan de inschrijving

Alle detail-feiten zijn zonder fan-out joinbaar met `fact_inschrijving` via `_inschrijving_periode_id`.
Die sleutel wijst per detailrij de ISP-periode aan waarin de referentiedatum valt
(`DatumBegin` voor BPV, `DatumResultaat` voor KZD/AMO/GEO, `Teldatum` voor bekostiging,
`DatumBehaald` voor bekostiging_diploma); valt die datum vóór de eerste periode of ontbreekt
hij, dan geldt de eerste periode. Rijen zonder bijbehorende inschrijving hebben een lege sleutel.
Waarom een rij aan haar periode hangt, staat in `_periode_koppel_status` (#121): `binnen_periode`
(de datum valt in de periode), `datum_leeg`, `voor_eerste_periode` of `geen_datumkolom` (de eerste
periode, als terugval) en `geen_inschrijving` (lege sleutel). Filter op `binnen_periode` voor
analyses die op de juiste periode leunen; `quality.json` → `star.periode_koppelstatus` telt ze.
Bij TBGI-only input (geen ISP) is elke TBGI-inschrijving één periode vanaf `DatumInschrijving`;
de sleutel en de koppelregel zijn verder gelijk, zodat het schema in beide routes uniform is.

### Grain-contract detailfeiten (#327)

De business key van een detailfeit is de
inschrijving van één levering plus het eigen volgnummer; de technische lineage en de koppeling
naar de centrale laag staan apart:

| Feit | Business key | Parent-FK | Lineage |
|---|---|---|---|
| `fact_bpv` | `levering` + `_persoon_id` + `Inschrijvingvolgnummer` + `Volgnummer` | `_inschrijving_periode_id` | `levering`, `_periode_koppel_status` |
| `fact_kzd`, `fact_amo` | `levering` + `_persoon_id` + `Inschrijvingvolgnummer` + `Resultaatvolgnummer` | `_inschrijving_periode_id` | `levering`, `_periode_koppel_status` |
| `fact_geo` | `levering` + `_persoon_id` + `Inschrijvingvolgnummer` + `CodeGeneriekExamenonderdeel` | `_inschrijving_periode_id` | `levering`, `_periode_koppel_status` |
| `fact_bekostiging` | `levering` + `_persoon_id` + `Inschrijvingvolgnummer` + `Teldatum` | `_inschrijving_periode_id` | `levering`, `Bron` (`BII`/`TBGI`), `_periode_koppel_status` |
| `fact_bekostiging_diploma` | `levering` + `_persoon_id` + `Inschrijvingvolgnummer` + `Resultaatvolgnummer` | `_inschrijving_periode_id` | `levering`, `Bron` (`BID`/`TBGI`), `_periode_koppel_status` |

`levering` hoort erbij omdat `Inschrijvingvolgnummer` alleen uniek is per persoon binnen één
instelling (PvE §16.5.1): dezelfde persoon en hetzelfde volgnummer bij twee instellingen zijn
twee verschillende inschrijvingen. Zonder `levering` in de sleutel telt een test met twee
instellingen dubbelen (BPV, KZD en GEO). De keys staan in de code als `contracts.DETAIL_GRAIN`; een
test houdt deze tabel en de code gelijk, en `quality.json` → `star.key_duplicates` toetst per
detailfeit de uniciteit (een dubbele sleutel is een error, #328). Elk detailfeit heeft een
`BRIN`-kolom, afgeleid van de parent-inschrijving via `_inschrijving_periode_id`; alleen een rij
zonder parent houdt de BRIN uit haar eigen bron. Zo hangt het schema niet af van de bronmix
(RO-BPV heeft zelf geen BRIN, GRONDSLAG-BPV wel). Levert de bron een BRIN die afwijkt van de
parent, dan staat die bronwaarde in `_brin_bron` (anders leeg) en telt `quality.json` →
`star.brin_conflict` de rijen als warning (#357). De `Inschrijvingvolgnummer` van een
TBGI-diploma zonder inschrijving is leeg (zie hieronder).

### Bekostiging over leveringen heen

TBGI-bekostiging komt altijd uit een andere levering dan
de RO-inschrijvingen. `fact_bekostiging` en `fact_bekostiging_diploma` koppelen daarom eerst
binnen hun eigen levering (bijv. BII in GRONDSLAG) en daarna — alleen als er een passende
inschrijving is — via `(BRIN, _persoon_id, Inschrijvingvolgnummer)` aan de ISP-periode waarin de
`Teldatum` (resp. `DatumBehaald`) valt. Staat dezelfde periode in meerdere leveringen, dan wint de
levering die alfabetisch als laatste komt (leveringsnamen eindigen op hun datums). Zonder
passende inschrijving blijft de sleutel leeg en meldt Home de rij als niet-gekoppeld.
Joinen op alleen `(levering, _persoon_id, Inschrijvingvolgnummer)` dupliceert rijen zodra een
inschrijving meerdere ISP-perioden heeft.
`Inschrijvingvolgnummer` is alleen uniek per persoon binnen een instelling (PvE §16.5.1), dus
nooit zonder persoon joinen. Bij TBGI neemt het inlezen de BSN/ONr van de ouder-`<Inschrijving>`
(of `<Diploma>`) daarom al over op elke Teldatum- en Signaal-rij; decode maakt daar `_persoon_id`
van (#173).

### Persoon over bronfamilies heen

`_persoon_id` is een pseudoniem van *soort + nummer*
(PGN, BSN of ONr). GRONDSLAG levert een door DUO omgenummerd PGN in plaats van het BSN
(PvE 4.8.2 §17.1); een GRONDSLAG-student koppelt daarom nooit op persoon aan RO of TBGI.
RO en TBGI (beiden BSN/ONr) koppelen wel.

### Stabiliteit van het PGN (#128)

Of DUO dezelfde persoon in elk studiejaar hetzelfde
omgenummerde PGN geeft, is **onbekend**: DUO heeft het niet bevestigd en het PvE zegt er niets
over. De pipeline neemt aan dat het stabiel is en koppelt GRONDSLAG-leveringen van
verschillende studiejaren op het PGN. Klopt de aanname niet, dan wordt één persoon twee
`_persoon_id`'s (en valt een doorstroom weg), of, als DUO een nummer hergebruikt, worden twee
personen één. `quality.json` legt dit vast als `conformiteit.pgn_stabiliteit = "onbekend"`;
`star.grondslag_studiejaren` toont per instelling de studiejaren, en bij meer dan één volgt een
info-melding. Een terugval op kenmerken (BRIN, geslacht, leeftijd, postcode) is bewust niet
gebouwd: die geeft valse matches en is pas zinvol als DUO bevestigt dat het PGN niet stabiel
is.

### Centrale laag over bronnen heen (#196)

`fact_inschrijving` bevat de ISP-perioden (RO, GRONDSLAG) én
de TBGI-inschrijvingen die daar níet al in staan (zelfde `BRIN × _persoon_id × Inschrijvingvolgnummer`).
Een inschrijving met ISP-perioden is rijker en blijft de parent; TBGI vult alleen aan, bijv. een student die
niet in de meegeleverde RO-bestanden staat. In `fact_inschrijving_schooljaar` telt een TBGI-rij in de
schooljaren van haar 1-oktober-teldata (#197).

### Relatiecontract per detailfeit

Rijen zonder bijbehorende inschrijving worden gemeld
(`quality.controleer_koppelingen`, `quality.json` → `star.orphaned_facts`):

| Feit | Parent | Wees-rij is |
|---|---|---|
| `fact_bpv`, `fact_kzd`, `fact_amo`, `fact_geo` | ISP-periode via `_inschrijving_periode_id` | error |
| `fact_bekostiging` | inschrijving (ISP of TBGI) waarin de `Teldatum` valt | error |
| `fact_bekostiging_diploma` | inschrijving van het diploma, **optioneel bij `Bron` = `TBGI`** | `BID`: error (het DIP-record ontbreekt). `TBGI`: **verklaard** (geen error): TBG-i voor bekostigingsjaar T levert de diploma's van kalenderjaar T-2 los van de inschrijvingen van studiejaar T-2 (PvE §16.1); een diploma zonder inschrijving in de levering is normaal |
| `fact_inschrijving_schooljaar` | periode via `_inschrijving_periode_id` | error |

### Uniciteitscontracten

Elke schending is een error in `quality.json` → `star.key_duplicates`, en een melding
op de Home-pagina via `quality.controleer_sleuteluniciteit`):

| Contract | Uniek op |
|---|---|
| `fact_inschrijving` | `_inschrijving_periode_id` |
| `fact_inschrijving_schooljaar` | `BRIN × _persoon_id × Inschrijvingvolgnummer × Schooljaar` |
| `hoofdinschrijving_per_schooljaar` | `BRIN × _persoon_id × Schooljaar`, alleen rijen met `_hoofdinschrijving` |

Twee ISP-rijen van één inschrijving met dezelfde `DatumBegin` zijn een bronfout: beide dekken dezelfde
peildatum. De ster ontdubbelt dat niet stil; de geschonden contracten maken het zichtbaar (#200).

---

## Grain en deduplicatie

### Interne kolommen

Kolommen die met `_` beginnen zijn afgeleid door de pipeline (vlaggen, sleutels, herkomst),
geen DUO-velden. `_persoon_id` en `_inschrijving_periode_id` zijn sleutels; `_niveau_herkomst` en `Bron` leggen de
herkomst vast. Hulpkolommen die alleen tijdens de bouw bestaan (`_bron`, `_rij`) en de
persoons-identifiers (BSN, onderwijsnummer, PGN) komen niet in de ster.

### Tellingseenheid (grain)

Elke feitstabel hoort uniek te zijn per zijn eigen grain-kolommen (zie de overzichtstabel en de kop per tabel hierboven).
`fact_inschrijving` heeft de grain van een **ISP-periode**; een periode kan meerdere schooljaren dekken. Jaargebonden tellingen staan in `fact_inschrijving_schooljaar` (één rij per
`persoon × instelling × inschrijving × schooljaar`).

Een *levering* is een bronbestand van DUO (bijv. `RO_27DV_20240731.csv` of `GRONDSLAG_IP_MBO_27DV_20251119.csv`),
**geen** tellingseenheid. Dezelfde inschrijving kan in meerdere leveringen staan (herlevering, correctie, overlappende
periode).

### Canonicalisatie

Een inschrijving is `BRIN × _persoon_id × Inschrijvingvolgnummer`. Staat die in meerdere
leveringen, dan telt alleen de **meest recente levering**:

1. hoogste `DatumAanmaak` uit het VLP-record van de levering;
2. bij gelijke of ontbrekende aanmaakdatum: de alfabetisch laatste leveringsnaam.

Alle rijen van die inschrijving uit oudere leveringen vallen weg — in ISP (dus vóór alle indicatoren) én in de
detailfeiten (`fact_bpv`, `fact_kzd`, `fact_amo`, `fact_geo`, bekostiging), zodat detailrijen altijd bij de gekozen
levering horen. Dit gebeurt in `transform.bouw_analysetabellen()` via `canonicalisatie.py`.

- **Per inschrijving, niet per levering:** een inschrijving die alleen in de oudere levering staat, blijft staan.
- **BRIN hoort bij de sleutel:** een inschrijvingvolgnummer is niet instellingsoverstijgend uniek.
- **Bronfamilies blijven gescheiden:** `_persoon_id` bevat het identifierdomein (PGN/BSN/ONR, #128), dus RO- en
  GRONDSLAG-inschrijvingen worden nooit samengevoegd.
- **Zonder volledige sleutel geen canonicalisatie:** rijen zonder BRIN, persoon of inschrijvingvolgnummer (bijv. een
  KZD/GEO-rij die niet via DIP aan een inschrijving te koppelen is) worden niet als dubbel aangemerkt.

**Voorbeeld:** dezelfde inschrijving in `RO_27DV_20240731.csv` (aangemaakt 2024-08-01) en `RO_27DV_20250801.csv`
(aangemaakt 2025-08-02): alle ISP-perioden en detailrijen van die inschrijving komen uit `RO_27DV_20250801`.

### Lineage

Welke leveringen zijn vervangen, door welke en waarom (`recentere_aanmaakdatum` of `leveringsnaam`) staat
in de star-tabel `meta_canonicalisatie` en samengevat in `quality.json` onder `star.canonicalisatie`, met de toegepaste
regel en de aantallen vervangen inschrijvingen en ISP-perioden.

`check_overlapping_deliveries()` in `quality.py` controleert achteraf of `fact_inschrijving` nog een inschrijving
(`BRIN × _persoon_id × Inschrijvingvolgnummer`) uit meerdere leveringen bevat. Dat is dubbeltelling en maakt de
status `fail`.

`fact_bekostiging` en `fact_bekostiging_diploma` zijn ook joinbaar met `dim_instelling` via `BRIN`.
De bekostigingsrelevante BPV's (0..n per teldatum) en de TBGI-signalen (één rij per
parameter) staan als `BekostigingsrelevanteBPV` en `Signaal` in de prepared-output van een
TBGI-levering, niet in het star schema: ze zouden de teldatum-grain van `fact_bekostiging`
vermenigvuldigen.

## Indicatoren per schooljaar (`fact_inschrijving_schooljaar`)

Schooljaar `t` loopt van 1-8-t t/m 31-7-(t+1); de peildatum is **1-10-t**. Eén rij per inschrijving per schooljaar
waarvan een ISP-periode de peildatum dekt. Deze tabel is de bron voor tellingen, JR en DR.

| Kolom | Definitie |
|---|---|
| `Schooljaar`, `Peildatum` | Schooljaar `t` en peildatum 1-10-t |
| *Welke jaren* | Elk `t` met `DatumBegin ≤ 1-10-t ≤ einde`. Einde = `_periode_einde` (volgende periode − 1 dag, `DatumEind` of `DatumUitschrijvingWerkelijk`, de vroegste), **begrensd door de peildatum van de levering** (VLP `DatumEindePeriode`, anders `DatumAanmaak`). Een levering die geen enkele peildatum van haar perioden kan waarnemen (bijv. een GRONDSLAG-levering aangemaakt vóór 1 oktober) levert geen schooljaarrijen; `quality.json` → `star.leveringen_zonder_schooljaar` meldt dat als waarschuwing. Zonder einde en zonder peildatum: alleen het eerste schooljaar |
| *TBGI-inschrijvingen* | TBGI levert inschrijvingen, geen ISP-perioden. Een TBGI-inschrijving telt **alleen in de schooljaren van haar 1-oktober-`Teldatum`** (#197); `DatumInschrijving` bepaalt het schooljaar niet, een teldatum 1-2 is geen peildatum, en een inschrijving zonder teldatum telt niet (PvE §16: niet in aanmerking op 1-10 of 1-2) |
| `_hoofdinschrijving` | Precies één per deelnemer × instelling × schooljaar, **over leveringen heen**: eerst een inschrijving in de indicatorpopulatie (leertraject niet `OVO`/`ODT`/`LBD`/`LBV`, #482), dan hoogste niveau, dan laagste CREBO, dan meest recente `DatumBegin`, dan inschrijvingvolgnummer. Zonder bekend niveau nooit hoofdinschrijving |
| `_telling` | Gelijk aan `_hoofdinschrijving`: telt de deelnemer één keer per instelling per schooljaar |
| `_bekostigd` | `IndicatieBekostigbaar = J` van de periode die de peildatum dekt |
| `_gediplomeerd_in_jaar` | `DIP_DatumResultaat` valt in het schooljaar zelf (1-8-t t/m 31-7-(t+1)) |
| `_jr_noemer` / `_jr_teller` | Noemer = `_telling`; teller = noemer én gediplomeerd in het jaar |
| `_dr_noemer` / `_dr_teller` | Noemer = hoofdinschrijving, niveau ≥ 2, de persoon staat in `t+1` bij geen enkele instelling in de dataset ingeschreven (#118), **en** `t+1` is waarneembaar (1-10-(t+1) ligt vóór de laatste leveringspeildatum van de eigen instelling). Een overstap naar een instelling buiten de dataset telt als uitstroom (`quality.json` → `dr_scope`). Teller = noemer met een diploma op niveau ≥ 2 (via de opleidingscode van het diploma) bij de eigen instelling, behaald vanaf 1-8-(t-5) en vóór 1-10-(t+1); één uitkomst per rij, ook bij meerdere diploma's (#119) |

Invariant (getest op de star-output en bewaakt in `quality.json`): precies één `_hoofdinschrijving` per `BRIN × _persoon_id × Schooljaar`.

## Geen jaarvlaggen in `fact_inschrijving`

**Besluit (#201):** `fact_inschrijving_schooljaar` is de enige bron voor jaargebonden vlaggen en indicatoren;
`fact_inschrijving` is periode-grain zonder jaarvlaggen. Tot en met v3.4.0 stonden er negentien periode-varianten
(`_actief_1_oktober`, `_hoofdinschrijving`, `_telling`, `_jr_*`, `_dr_*`, `_entree_*`, de opbrengstjaar-kolommen
e.a.) met dezelfde namen maar andere getallen: één Boolean voor een periode die meerdere schooljaren kan dekken.
Ze waren in v3.2.0–v3.4.0 als verouderd gemarkeerd en zijn in v4.0.0 verwijderd. Wie ze las, gebruikt de
gelijknamige kolommen in `fact_inschrijving_schooljaar` (zie hierboven) en koppelt via `_persoon_id`, `BRIN` en
`Inschrijvingvolgnummer`.

| Kolom | Definitie |
|---|---|
| `_niveau_herkomst` | Waar `Niveau` vandaan komt: `bron`, `crebo` (`crebo.csv`), `sbb` (S-BB-koppeltabel), `sbb_nvt` (S-BB kent de code zonder niveau) of `onbekend`. Rijen zonder niveau vallen buiten JR/DR; Home meldt ze (`quality.controleer_niveau`). |

## Afleidingen en verrijking

### Niveau-aanvulling

Wanneer het veld `Niveau` leeg is (komt voor in RO-bestanden), wordt het automatisch afgeleid uit de CREBO-tabel (`metadata/crebo.csv`) op basis van `Opleidingcode`.

### Studiejaar-afleiding

GRONDSLAG levert `Studiejaar` expliciet; voor RO- en TBGI-leveringen wordt het afgeleid uit `DatumBegin` resp. `DatumInschrijving` (maand ≥ 8 → studiejaar = jaar, maand < 8 → studiejaar = jaar − 1). Hierdoor zijn alle bekostigingsvlaggen ook voor RO-data gevuld.

### Jaarbegrippen

DUO werkt met drie jaarbegrippen die in de data voorkomen:

| Concept | Definitie | In het star schema |
|---|---|---|
| **Studiejaar** | 1 aug jaar *S* – 31 jul jaar *S+1* | Kolom `Studiejaar` (int) in `fact_inschrijving`; expliciet uit GRONDSLAG, afgeleid voor RO/TBGI |
| **Bekostigingsjaar** | Kalenderjaar *T*; refereert aan studiejaar *T−2* voor inschrijvingen | Niet als aparte kolom; `Bekostigingsjaar = Studiejaar + 2` |
| **Kalenderjaar** | Gebruikt door DUO voor diplomaselectie (diploma's in jaar *T−2* voor bekostigingsjaar *T*) | Af te leiden uit `DIP_DatumResultaat` |

"Boekjaar" (fiscaal jaar) is geen DUO-concept en wordt niet gebruikt.

### Afgeleide kolommen in `fact_inschrijving`

`fact_inschrijving` staat op **periode-grain** en draagt geen jaargebonden vlaggen: tellingen op 1 oktober,
hoofdinschrijving en rendementen (JR/DR/Entree) staan per schooljaar in `fact_inschrijving_schooljaar` (zie
hierboven). Tot en met v3.4.0 stonden er ook periode-varianten van die vlaggen; v4.0.0 heeft ze
verwijderd (#201).

| Kolom | Type | Betekenis |
|---|---|---|
| `Studiejaar_periode` | `Int64` | Studiejaar waarin de periode begint |
| `_niveau_herkomst` | `Utf8` | Herkomst van `Niveau`: bron, CREBO, S-BB of onbekend |
| `Niveau_gecombineerd` | `Utf8` | Niveau + spatie + Leertraject (bijv. `MBO-4 BOL`) |

### Verrijking via decodeertabellen

In het analysemodel worden leesbare labels toegevoegd via LEFT JOINs op de
decodeertabellen in `metadata/`:

| Bronkolom | Toegevoegde kolommen | Decodeertabel |
|---|---|---|
| `Nationaliteit1` | `Nationaliteit1_naam`, `Nationaliteit1_migratieachtergrond` | `nationaliteitscode.csv` |
| `Nationaliteit2` | `Nationaliteit2_naam`, `Nationaliteit2_migratieachtergrond` | `nationaliteitscode.csv` |
| `CodeGeboorteland` | `CodeGeboorteland_naam`, `CodeGeboorteland_migratieachtergrond` | `landcode.csv` |
| `Postcodecijfers` | `Gemeente`, `Gemeentecode` | `postcodecijfers.csv` |
| `Opleidingcode` | `Opleiding_naam`, `Opleiding_leerweg`, `Opleiding_domein`, `Opleiding_subgroep`, `Opleiding_dossier`, `Opleiding_sectorkamer` | `crebo.csv` |
| `BRIN` | `Instelling_naam`, `Instelling_plaats` | `brinnummer.csv` |

## Relatie met QlikView-referentiemodel

| QlikView | Deze ETL | Status |
|---|---|---|
| `Facttabel` | `fact_inschrijving` | Geïmplementeerd |
| `Studiesucces` JR | `_jr_noemer` / `_jr_teller` in `fact_inschrijving_schooljaar` | Proxy (#296, #297): de noemer is de hoofdinschrijving, niet gediplomeerden plus ongediplomeerde instellingsverlaters; het dashboard noemt het `JR-proxy` |
| `Studiesucces` DR | `_dr_noemer` / `_dr_teller` in `fact_inschrijving_schooljaar` | Proxy (`DR-proxy` in het dashboard): zesjaarsvenster en diplomaniveau (#119), maar alleen diploma's en uitstroom binnen de leveringen in de dataset (#118) |
| `Studiesucces` SR | — | Vereist 6-jaar inschrijvingshistorie buiten eigen leveringen; buiten scope |
| `CREBOs` | `dim_opleiding` | Geïmplementeerd |
| `Deelnemers` | `dim_deelnemer` | Geïmplementeerd |
| `Organisatie` | — | Instellingsspecifiek (teams, kostenplaatsen); extensiepunt |
| `VSV startsets` | — | Vereist aparte DUO-levering; buiten scope |
