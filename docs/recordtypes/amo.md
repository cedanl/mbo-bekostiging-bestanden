# AMO / BGO – AMvB-onderdeel, Beroepsgericht onderdeel

Het AMO-record bevat een **AMvB-onderdeel** (Algemene Maatregel van Bestuur examenonderdeel). Dit kan horen bij een diploma (`DIP`) of als **los onderdeel** (bijv. een certificaat) aanwezig zijn.

!!! note "Vanaf PvE 4.9: BGO"
    PvE 4.9 noemt dit recordtype **BGO** (Beroepsgericht-onderdeel); posities, lengtes en verplichtheid zijn
    gelijk. GRONDSLAG (§17.5) noemt de waarde `BGO`; in RO (§15.5.8) staat de kop op BGO maar de toelichting
    nog op `AMO`. De ingest accepteert beide codes, ook door elkaar in één levering, en zet ze in hetzelfde
    frame `AMO` met `Recordsoort` = `AMO`. De uitvoernamen blijven AMO: `AMO.parquet` in de brondata,
    `fact_amo`, `AMO_Aantal` en `detail_kzd_amo` (zie [Ontwerpkeuzes](../ontwerpkeuzes.md#bgo-als-alias-van-amo)).
    Het sluitrecord telt ze in `AantalAMO`.

## RO-variant

| Pos | Veld | Verplicht | Formaat | Definitie | Voorbeeldwaarde |
|---|---|---|---|---|---|
| 1 | Recordsoort | Ja | AN3 | Waarde `AMO`; vanaf PvE 4.9 `BGO` | `AMO` |
| 2 | Burgerservicenummer | Nee* | AN9 | BSN van de student | — |
| 3 | Onderwijsnummer | Nee* | AN9 | Alternatief voor BSN | — |
| 4 | Resultaatvolgnummer diploma | Nee | AN1..20 | Koppeling naar DIP; alleen gevuld als AMO bij diploma hoort | `1405571` |
| 5 | Opleidingcode diploma | Nee | AN5 | Opleiding van het diploma; alleen gevuld als AMO bij diploma hoort | `25988` |
| 6 | Resultaatvolgnummer | Ja | AN1..20 | Eigen volgnummer van dit AMO-record | `1415418` |
| 7 | Code AMvB onderdeel | Ja | AN5 | Unieke identificatie van het AMvB-onderdeel | `C0004` |
| 8 | Datum resultaat | Nee | D `ccyy-mm-dd` | Alleen gevuld bij los AMvB-onderdeel | `15-12-2025` |
| 9 | Certificaat | Nee | AN1 | `J` = certificaat uitgereikt; alleen bij los onderdeel | `J` |
| 10 | Inschrijvingvolgnummer | Nee | AN1..20 | Koppeling naar ISG; alleen bij los onderdeel | `C1` |
| 11 | Onderwijsaanbieder | Nee | AN7 | RIO-code `nnnAnnn` | `101A742` |

*Ofwel BSN ofwel ONR is gevuld.

## GRONDSLAG IP-variant

| Pos | Veld | Verplicht | Formaat | Definitie | Voorbeeldwaarde |
|---|---|---|---|---|---|
| 1 | Recordsoort | Ja | AN3 | Waarde `AMO`; vanaf PvE 4.9 `BGO` | `AMO` |
| 2 | PGN | Ja | N9 | Pseudonummer van de student | — |
| 3 | BRIN | Ja | AN4 | Instelling | `27DV` |
| 4 | Resultaatvolgnummer diploma | Nee | AN1..20 | Koppeling naar DIP; leeg bij los AMO | — |
| 5 | Resultaatvolgnummer | Ja | AN1..20 | Eigen volgnummer | — |
| 6 | Code AMvB onderdeel | Ja | AN5 | Unieke identificatie | `C0004` |
| 7 | Certificaat | Nee | N1 | `1` = certificaat; `0` = geen certificaat; alleen bij los onderdeel | `1` |
| 8 | Datum resultaat | Nee | D `ccyymmdd` | Alleen bij los onderdeel | `20251215` |
| 9 | Inschrijvingvolgnummer | Nee | AN1..20 | Alleen bij los onderdeel | — |
| 10 | Onderwijsaanbieder | Nee | AN7 | RIO-code `nnnAnnn` | `101A742` |

## Verschil los vs. bij diploma

| Veld | Bij diploma | Los onderdeel |
|---|---|---|
| Resultaatvolgnummer diploma | Gevuld | Leeg |
| Opleidingcode diploma (RO) | Gevuld | Leeg |
| Datum resultaat | Leeg | Gevuld |
| Certificaat | Leeg | Altijd `J` (RO) / `1` (GRONDSLAG) |
| Inschrijvingvolgnummer | Leeg | Optioneel gevuld |
