---
icon: lucide/table-2
---

# Recordtypes

Alle CSV-bestanden (RO en GRONDSLAG IP MBO) zijn opgebouwd uit records zonder kolomkoppen. Het eerste veld van elke regel is altijd de **recordtype-code**.

Een PvE-versie kan een recordtype hernoemen. Vanaf PvE 4.9 heet `AMO` `BGO`; de indeling is gelijk.
Het schema noemt zo'n code als alias (`aliassen`) bij het recordtype, en de ingest leest beide codes in
hetzelfde frame ([AMO](amo.md)).

## Overzicht

| Code | Naam | RO | GRONDSLAG | Beschrijving |
|---|---|---|---|---|
| `VLP` | Voorlooprecord | ✓ | ✓ | Eerste record; bestandskop |
| `PER` | Persoonsgegevens | ✓ | ✓ | BSN/ONR (RO) of PGN + leeftijden (GRONDSLAG) |
| `ISG` | Inschrijving | ✓ | ✓ | Inschrijvingsdatum, uitschrijvingsdatum, reden |
| `ISP` | Inschrijvingsperiode | ✓ | ✓ | Opleiding, leertraject, niveau per periode |
| `ISE` | Extra ondersteuning | ✓ | ✓ | Periodes extra ondersteuning |
| `BPV` | BPV | ✓ | ✓ | Beroepspraktijkvormingsovereenkomst |
| `BII` | Bekostigingsinformatie inschrijving | | ✓ | Teldatum, factoren, deelnemerswaarde |
| `DIP` | Diploma | ✓ | ✓ | Opleiding, behaaldatum, bekostigbaarheidsindicatie |
| `BID` | Bekostigingsinformatie diploma | | ✓ | Niveau, factoren, diplomawaarde |
| `AMO` | AMvB-onderdeel; vanaf PvE 4.9 `BGO`, Beroepsgericht-onderdeel | ✓ | ✓ | Examenonderdeel bij diploma of los |
| `GEO` | Generiek examenonderdeel | ✓ | ✓ | Taal- en rekenresultaten |
| `KZD` | Keuzedeel | ✓ | ✓ | Keuzedeelresultaten |
| `PVG` | Praktijkverklaring (vanaf PvE 4.9) | ✓ | ✓ | Praktijkverklaring per persoon; alleen in de brondata |
| `SLR` | Sluitrecord | ✓ | ✓ | Laatste record; tellingen per recordtype |

## Veldnotatie

In de spec worden veldformaten aangegeven als:

| Notatie | Betekenis |
|---|---|
| `AN5..5` | Alfanumeriek, exact 5 tekens |
| `AN1..20` | Alfanumeriek, 1 t/m 20 tekens |
| `N12` | Numeriek, maximaal 12 cijfers |
| `D` (ccyy-mm-dd) | Datum, ISO-formaat |
| `Boolean` | `true` / `false` (XML) of `J`/`N` of `1`/`0` (CSV) |

## Veldvolgorde

In de CSV-bestanden bepaalt de **positie** de betekenis — er zijn geen kolomnamen. Lege optionele velden worden als lege string geleverd (`;;`).

De kolom *Veld* in de tabellen noemt de naam uit het PvE. Heet de kolom in het schema
(`ro_schema.toml`, `grondslag_schema.toml`) anders, dan staat die naam erachter tussen
backticks, bijvoorbeeld Datum einde gepland (`DatumEindGepland`). `PGN` en
`Inschrijvingsvolgnummer` (GRONDSLAG) zijn de vaste uitzonderingen. De test
`tests/test_docs_recordtypes.py` toetst de namen en posities tegen de schema's.

Vanaf PvE 4.9 heet BRIN in het PvE *Instellingscode*, Opleidingcode *Erkende opleidingscode* en Vestiging/BrinVolgnummer *Vestigingscode*; posities, lengtes en V/O zijn gelijk. Deze repo behoudt de namen `BRIN` en `Opleidingcode` (zie [PvE-versies](../pve-wijzigingen.md)).

## Consistente velden

De volgende velden komen in bijna elk recordtype voor en hebben altijd dezelfde betekenis:

| Veld | Betekenis |
|---|---|
| Recordsoort | Altijd het eerste veld; geeft het recordtype aan |
| Burgerservicenummer (BSN) | 9-cijferig, voldoet aan de elfproef; leeg als ONR gebruikt wordt |
| Onderwijsnummer (ONR) | 9-cijferig alternatief voor BSN; leeg als BSN gebruikt wordt |
| PGN | Pseudonummer in GRONDSLAG; vervangt BSN voor privacy |
| BRIN | 2 cijfers + 2 hoofdletters; unieke instelling-identificatie |
| Inschrijvingvolgnummer | Door instelling toegekend volgnummer voor de inschrijving |
| Resultaatvolgnummer | Door instelling toegekend volgnummer voor het resultaat |
| Opleidingcode | 5-cijferige CREBO-code |
