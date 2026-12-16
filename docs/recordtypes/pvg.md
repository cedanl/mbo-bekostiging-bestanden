# PVG – Praktijkverklaring

Het PVG-record bevat een **praktijkverklaring**: een resultaat bij een erkende opleiding en een
inschrijving. Het recordtype is nieuw in **PvE 4.9** (RO §15.5.11, GRONDSLAG §17.5). Het staat op
persoonsniveau, niet onder een diploma (`DIP`). Een levering volgens PvE 4.8.3 heeft geen PVG-records.

!!! note "Alleen in de brondata"
    PVG-records staan in de brondata (`PVG.parquet` in `02-prepared`), met de persoons-identifiers
    gepseudonimiseerd tot `_persoon_id` zoals bij de andere recordtypes. Het analysemodel heeft nog geen
    tabel voor praktijkverklaringen; dat is bewust (besluit A1, #465): pas bij echte leveringen vanaf 08-2027 en na #464. `quality.json` van de ster noemt
    PVG daarom in de dekking met een verklaring en zonder ernst. Het sluitrecord telt de records in
    `AantalPVG` ([SLR](slr.md)).

## RO-variant

| Pos | Veld | Verplicht | Formaat | Definitie | Voorbeeldwaarde |
|---|---|---|---|---|---|
| 1 | Recordsoort | Ja | AN3 | Waarde `PVG` | `PVG` |
| 2 | Burgerservicenummer | Nee* | AN9 | BSN van de student | — |
| 3 | Onderwijsnummer | Nee* | AN9 | Alternatief voor BSN | — |
| 4 | Resultaatvolgnummer | Ja | AN1..20 | Door instelling toegekend volgnummer voor de praktijkverklaring | `RVN-PVG` |
| 5 | Erkende opleidingscode (`Opleidingcode`) | Ja | AN5..5 | CREBO-code van de opleiding | `25655` |
| 6 | Datum resultaat | Ja | D `ccyy-mm-dd` | Datum van de praktijkverklaring | `2025-06-20` |
| 7 | Inschrijvingvolgnummer | Ja | AN1..20 | Koppeling naar de inschrijving (ISG) | `INS1` |
| 8 | Onderwijsaanbieder | Nee | AN7..7 | RIO-code `nnnAnnn` | `101A001` |

*Ofwel BSN ofwel ONR is gevuld.

**Voorbeeld** (synthetisch):
```
PVG;BSN1;ONR1;RVN-PVG;25655;20250620;INS1;101A001
```

## GRONDSLAG IP-variant

Het PvE noemt veld 2 hier `PVG`; bedoeld is het PGN (N9), zoals bij de andere recordtypes. In het
schema heet het `PseudoNummer`.

| Pos | Veld | Verplicht | Formaat | Definitie | Voorbeeldwaarde |
|---|---|---|---|---|---|
| 1 | Recordsoort | Ja | AN3 | Waarde `PVG` | `PVG` |
| 2 | PGN | Ja | N9 | Pseudonummer van de student | — |
| 3 | Instellingscode (`BRIN`) | Ja | AN4 | Instelling | `97XX` |
| 4 | Resultaatvolgnummer | Ja | AN1..20 | Eigen volgnummer | `RVN-PVG` |
| 5 | Erkende opleidingscode (`Opleidingcode`) | Ja | AN5 | CREBO-code van de opleiding | `25655` |
| 6 | Datum resultaat | Ja | D `ccyymmdd` | Datum van de praktijkverklaring | `20250620` |
| 7 | Inschrijvingsvolgnummer | Ja | AN1..20 | Koppeling naar de inschrijving (ISG) | `INS1` |
| 8 | Onderwijsaanbieder | Nee | AN7 | RIO-code `nnnAnnn` | `101A001` |

**Voorbeeld** (synthetisch):
```
PVG;900000001;97XX;RVN-PVG;25655;20250620;INS1;101A001
```
