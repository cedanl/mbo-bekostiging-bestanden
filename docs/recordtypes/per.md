# PER – Persoonsgegevens

Het PER-record bevat de persoonsgegevens van de student. Per persoon is er precies één PER-record, waaronder alle overige records voor die persoon volgen.

## RO-variant

In het RO staan de werkelijke BSN/ONR en geboortedatum.

| Pos | Veld | Verplicht | Formaat | Definitie | Voorbeeldwaarde |
|---|---|---|---|---|---|
| 1 | Recordsoort | Ja | AN3 | Waarde `PER` | `PER` |
| 2 | Burgerservicenummer | Nee* | AN9 | 9-cijferig BSN, voldoet aan elfproef; voorloopnullen altijd aanwezig | — |
| 3 | Onderwijsnummer | Nee* | AN9 | Alternatief voor BSN; 9 cijfers, elfproef | — |
| 4 | Geboortedatum | Ja | D `ccyy-mm-dd` | Dag of dag+maand kan onbekend zijn (gevuld met `00`). In de output wordt dat de 1e van de maand/het jaar, met `Geboortedatum_precisie` = `dag`/`maand`/`jaar`. Jaar `0000` wordt null met precisie `onbekend` | `1987-11-23` |
| 5 | Geslacht | Ja | AN1 | Zie waardenlijst | `V` |

*Ofwel BSN ofwel ONR is gevuld, nooit beide.

**Geslacht waardenlijst:**

| Waarde | Betekenis |
|---|---|
| `M` | Man |
| `V` | Vrouw |
| `O` | Vastgesteld onbekend |

**Voorbeeld:**
```
PER|BSN1||1987-11-23|V
```
*(BSN is gemaskeerd als `BSN1` in demo-data; ONR-veld is leeg.)*

## GRONDSLAG IP-variant

In de GRONDSLAG is de BSN vervangen door een **PGN** (pseudonummer) en de geboortedatum door **vier leeftijden** op vaste momenten in het studiejaar. Aanvullende persoonskenmerken zijn wel aanwezig.

| Pos | Veld | Verplicht | Formaat | Definitie | Voorbeeldwaarde |
|---|---|---|---|---|---|
| 1 | Recordsoort | Ja | AN3 | Waarde `PER` | `PER` |
| 2 | PGN | Ja | N9 | Pseudonummer; vervangt BSN voor privacy | — |
| 3 | Leeftijd 1 | Ja | N2 | Leeftijd op 1-8 van het studiejaar | `37` |
| 4 | Leeftijd 2 | Ja | N2 | Leeftijd op 1-10 van het studiejaar | `37` |
| 5 | Leeftijd 3 | Ja | N2 | Leeftijd op 1-2 van het studiejaar | `38` |
| 6 | Leeftijd 4 | Ja | N2 | Leeftijd op 1-8 van het volgend studiejaar | `37` |
| 7 | Geslacht | Ja | AN1 | `M`, `V`, of `O` | `V` |
| 8 | Postcodecijfers | Ja | N4 | Postcode (4 cijfers); speciale waarden zie tabel | `7425` |
| 9 | Datum overlijden | Nee | D `ccyymmdd` | Overlijdensdatum | — |
| 10 | Datum vestiging in Nederland (`DatumVestigingNederland`) | Nee | D `ccyymmdd` | | — |
| 11 | Datum vertrek uit Nederland (`DatumVertrekNederland`) | Nee | D `ccyymmdd` | | — |
| 12 | Code geboorteland | Nee | AN4 | GBA-landcode | `6030` |
| 13 | Code geboorteland ouder 1 | Nee | AN4 | GBA-landcode | `6030` |
| 14 | Code geboorteland ouder 2 | Nee | AN4 | GBA-landcode | `6030` |
| 15 | Code land waarnaar vertrokken | Nee | AN4 | GBA-landcode | — |
| 16 | Verblijfstitel | Nee | AN2 | GBA-verblijfstitelcode | — |
| 17 | Nationaliteit 1 | Nee | AN4 | GBA-nationaliteitscode (tabel 32) | `0001` |
| 18 | Nationaliteit 2 | Nee | AN4 | GBA-nationaliteitscode (tabel 32) | — |
| 19 | *(niet in spec)* `Postcodecijfers_positie19` | — | AN4 | Meestal gelijk aan Postcodecijfers (pos 8); in de demo wijkt 1 van 10 rijen af | `7425` |
| 20 | *(niet in spec)* `Verblijfstitel_positie20` | — | AN2 | In demo-data zelfde waarde als Verblijfstitel (pos 16) | — |
| 21 | *(niet in spec)* `Nationaliteit1_positie21` | — | AN4 | In demo-data zelfde waarde als Nationaliteit 1 (pos 17) | `0001` |

!!! warning "Extra velden in leveringsdata"
    Het PvE (4.8.2 en 4.8.3) beschrijft 18 velden (incl. recordsoort). In de werkelijke leveringen bevatten PER-records echter **21 velden** — drie extra velden op posities 19–21 die niet in de spec zijn gedocumenteerd. Ze herhalen meestal postcode, verblijfstitel en nationaliteit 1, maar **niet altijd**: in de demo heeft 1 van de 10 rijen op positie 19 een andere postcode dan op positie 8.

    Hun betekenis staat niet in het PvE. Een afwijkende waarde kan een verschoven veld zijn, maar net zo goed een eerdere waarde (zoals het PvE bij andere gegevens vorige en huidige waarden onderscheidt). Zolang dat niet vaststaat, bewaart de ingest ze onder hun positie — `Postcodecijfers_positie19`, `Verblijfstitel_positie20`, `Nationaliteit1_positie21` (`spiegelvelden` in `grondslag_schema.toml`) — in de brondata, zonder interpretatie. Het analysemodel neemt ze niet over (#260).

    Per levering telt `quality.json` → `regelinventaris.spiegel_afwijkingen` per kolom de regels waarin de positie verschilt van het veld dat ze meestal herhaalt, met een waarschuwing (#120).

**Speciale postcode-waarden:**

| Waarde | Betekenis |
|---|---|
| `0010` | België |
| `0020` | Duitsland |
| `0030` | Ander land (niet NL, BE, DE) |
| `0040` | Geen vaste woon- of verblijfplaats |

**Voorbeeld:**
```
PER;BSN1;37;37;38;37;V;7425;;;;6030;6030;6030;;;0001;;7425;;0001;
```
