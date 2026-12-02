# SLR / CTR – Sluit- en controletotalen

## SLR – Sluitrecord

Het SLR-record is altijd het **laatste record** in het bestand. Het bevat tellingen van alle recordtypen in het bestand.

!!! note "PvE 4.9: AantalPVG"
    Vanaf PvE 4.9 heeft het sluitrecord een extra laatste veld met het aantal PVG-records
    ([praktijkverklaringen](pvg.md)): veld 11 in RO, veld 13 in GRONDSLAG. Het PvE stelt het verplicht, maar een
    levering volgens PvE 4.8.3 heeft het niet; het schema noemt het daarom een optioneel achterveld
    (`optionele_achtervelden`). Is het gevuld, dan reconcilieert `quality.json` het met het aantal
    ingelezen PVG-regels, zoals de andere tellers; ontbreekt het, dan is er niets te reconciliëren en
    volgt geen melding. Een gevuld veld ná `AantalPVG` blijft een fout. PvE 4.9 noemt de AMO-teller
    "Totaal aantal Beroepsgerichte-onderdelen" (was: AMvB-onderdelen); de kolom blijft `AantalAMO` en
    telt AMO- en BGO-regels samen ([AMO](amo.md)).

### RO-variant

| Pos | Veld | Verplicht | Formaat | Definitie | Voorbeeldwaarde |
|---|---|---|---|---|---|
| 1 | Recordsoort | Ja | AN3 | Waarde `SLR` | `SLR` |
| 2 | Totaal aantal personen (`AantalPER`) | Ja | N12 | Aantal PER-records | `16616` |
| 3 | Totaal aantal deelnames (`AantalISG`) | Ja | N12 | Aantal ISG-records | `19859` |
| 4 | Totaal aantal deelnameperiodes (`AantalISP`) | Ja | N12 | Aantal ISP-records | `31053` |
| 5 | Totaal aantal periodes extra ondersteuning (`AantalISE`) | Ja | N12 | Aantal ISE-records | `2` |
| 6 | Totaal aantal BPV's (`AantalBPV`) | Ja | N12 | Aantal BPV-records | `28260` |
| 7 | Totaal aantal diploma's (`AantalDIP`) | Ja | N12 | Aantal DIP-records | `4696` |
| 8 | Totaal aantal AMvB-onderdelen; vanaf PvE 4.9 Beroepsgerichte-onderdelen (`AantalAMO`) | Ja | N12 | Aantal AMO-/BGO-records | `133` |
| 9 | Totaal aantal generieke examenonderdelen (`AantalGEO`) | Ja | N12 | Aantal GEO-records | `11758` |
| 10 | Totaal aantal keuzedelen (`AantalKZD`) | Ja | N12 | Aantal KZD-records | `11511` |
| 11 | Totaal aantal praktijkverklaringen (`AantalPVG`) | Ja, vanaf PvE 4.9 | N12 | Aantal PVG-records; ontbreekt vóór PvE 4.9 | `0` |

**Voorbeeld:**
```
SLR|16616|19859|31053|2|28260|4696|133|11758|11511
```
*(16.616 personen, 19.859 inschrijvingen, 31.053 inschrijvingsperiodes, 2 ISE, 28.260 BPV's, 4.696 diploma's, 133 AMO, 11.758 GEO, 11.511 KZD)*

### GRONDSLAG IP-variant

| Pos | Veld | Verplicht | Formaat | Definitie | Voorbeeldwaarde |
|---|---|---|---|---|---|
| 1 | Recordsoort | Ja | AN3 | Waarde `SLR` | `SLR` |
| 2 | Aantal PER-records (`AantalPER`) | Ja | N10 | | `14027` |
| 3 | Aantal ISG-records (`AantalISG`) | Ja | N10 | | `15415` |
| 4 | Aantal ISP-records (`AantalISP`) | Ja | N10 | | `23093` |
| 5 | Aantal ISE-records (`AantalISE`) | Ja | N10 | | `1` |
| 6 | Aantal BPV-records (`AantalBPV`) | Ja | N10 | | `21410` |
| 7 | Aantal BII-records (`AantalBII`) | Ja | N10 | | `0` |
| 8 | Aantal DIP-records (`AantalDIP`) | Ja | N10 | | `3238` |
| 9 | Aantal BID-records (`AantalBID`) | Ja | N10 | | `0` |
| 10 | Aantal AMO-records; vanaf PvE 4.9 Beroepsgerichte-onderdelen (`AantalAMO`) | Ja | N10 | Aantal AMO-/BGO-records | `86` |
| 11 | Aantal GEO-records (`AantalGEO`) | Ja | N10 | | `7302` |
| 12 | Aantal KZD-records (`AantalKZD`) | Ja | N10 | | `7622` |
| 13 | Aantal PVG-records (`AantalPVG`) | Ja, vanaf PvE 4.9 | N10 | Ontbreekt vóór PvE 4.9 | `0` |

**Voorbeeld:**
```
SLR;14027;15415;23093;1;21410;0;3238;0;86;7302;7622
```
*(14.027 PER, 15.415 ISG, 23.093 ISP, 1 ISE, 21.410 BPV, 0 BII, 3.238 DIP, 0 BID, 86 AMO, 7.302 GEO, 7.622 KZD)*

---

## CTR – Controletotalen (OBO)

Het CTR-record wordt gebruikt in de **OBO** (Overzicht Basis- en diplomagegevens Onderzoek) en heeft een andere structuur dan het SLR.

| Pos | Veld | Verplicht | Formaat | Definitie | Voorbeeldwaarde |
|---|---|---|---|---|---|
| 1 | Recordsoort | Ja | AN3 | Waarde `CTR` | — |
| 2 | Totaal aantal deelnames | Ja | N12 | Aantal ISG-records | — |
| 3 | Totaal aantal diploma's | Ja | N12 | Aantal DIP-records | — |
| 4 | Totaal opleidingcodes | Ja | N12 | Totaal opleidingcodes uit ISP-, BPV- en DIP-records | — |
| 5 | Totaal generaal | Ja | N12 | Som van opleidingcodes + inschrijvingen + bekostigbare ISP+DIP + diploma's | — |
| 6 | Totaal aantal records ISP en DIP bekostigbaar | Ja | N12 | ISP+DIP-records met indicatie bekostigbaar = J | — |

!!! note
    CTR wordt alleen in OBO-bestanden gebruikt. RO en GRONDSLAG IP gebruiken SLR.
