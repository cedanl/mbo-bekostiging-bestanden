---
icon: lucide/history
---

# PvE-versies

De veldindelingen komen uit de bestandsbeschrijvingen (hoofdstuk 13–17) van het
DUO Programma van Eisen MBO-instelling. De repo bevat daarvan een beknopte
extractie, `bestandsbeschrijving_beknopt.pdf`. Versie, datum en sha256 staan op
één plek: `metadata/pve_bron.json`. De schema's herhalen de versie niet.

Het manifest heeft twee hashes: `sha256` dekt de beknopte extractie in de repo
(`bestandsbeschrijving_beknopt.pdf`, door een test bewaakt) en `sha256_volledig`
de volledige PDF op duo.nl op het moment van de laatste verwerking. Een
afwijkende `sha256_volledig` bij gelijke inhoud is alleen een melding in de
workflow; DUO kan de PDF opnieuw genereren.

## Een nieuwe versie verwerken

1. De wekelijkse workflow `pve-upstream` (`scripts/controleer_pve_upstream.py`)
   maakt een issue met label `pve-upstream` aan als duo.nl een andere versie
   publiceert, of als de bestandsbeschrijvingen inhoudelijk afwijken van de
   extractie terwijl de versie gelijk is (#368). Zolang dat issue open staat komt
   er geen tweede (hooguit een controle-comment per week); sluit het na stap 5.
   De run zelf wordt alleen rood als de check kapot is (netwerk, PDF).
2. Vergelijk de bestandsbeschrijvingen per pagina en schrijf een nieuwe extractie:

    ```bash
    uv run --with pypdf python scripts/vergelijk_pve.py \
        bestandsbeschrijving_beknopt.pdf pve-mbo-instellingen.pdf \
        --extractie bestandsbeschrijving_beknopt.pdf
    ```

    Versie, kopdatum, paginanummer en witruimte tellen niet mee. Het script
    koppelt pagina's op kop, niet op het footernummer: elke pagina hoort bij de
    laatste paragraafkop op of vóór die pagina (de titel zonder nummer, binnen
    het hoofdstuk) en het aantal pagina's sinds die kop. Verschoven paginering
    of een vernummerde paragraaf geeft dus geen verschil (#467). Een pagina
    waarvan de kop verdwenen of hernoemd is, meldt het als ontbrekend. De nieuwe
    extractie is het aaneengesloten bereik in het volledige PvE van de eerste
    tot de laatste gekoppelde pagina, dus inclusief bijgekomen pagina's.
3. Werk per inhoudelijk verschil het schema of de waardenlijst bij, of leg vast
   waarom er geen gevolg is (hieronder).
4. Zet `versie`, `sha256` en `sha256_volledig` in `pve_bron.json`; de tests in `test_pve_bron.py` en
   `test_pve_versie.py` controleren dat PDF, manifest en schema's kloppen.
5. Werk `docs/waardenlijsten.md` en de pagina's onder `docs/recordtypes/` bij waar het schema of de
   waardenlijst veranderde. `test_docs_waardenlijsten.py` toetst de waarden en geldigheidsdata van de
   waardenlijsten tegen `waardenlijsten.toml`; `test_docs_recordtypes.py` toetst de veldnamen en
   posities in de tabellen van de recordtypepagina's tegen `ro_schema.toml` en
   `grondslag_schema.toml`. De beschrijvingen (definitie, voorbeeldwaarde) blijven handwerk.

## 4.9.1 → 4.9.2 (08-12-2026)

De revisietabel (p. 4) noemt twee correcties; `scripts/vergelijk_pve.py` op
hoofdstuk 13–17 meldt "Geen inhoudelijke verschillen in de bestandsbeschrijvingen"
(229 pagina's, gelijk aan 4.9.1). De schema's blijven dus
ongewijzigd; het manifest (`pve_bron.json`) volgt 4.9.2 en de extractie is opnieuw
geschreven (alleen de kopregel verschilt).

| Wijziging | PvE-§ | Besluit |
|---|---|---|
| Reden uitstroom `10 Verwijderd` geldt vanaf 01-01-2026 in plaats van 2006 | 10.1.5.2 (p. 84) | Alleen docs: `waardenlijsten.md` had dezelfde fout. De code toetst het veld op patroon |
| Controle op de datum resultaat praktijkverklaring vanaf 01-08-2027 in plaats van 2037 | p. 106 | Geen. Berichtcontrole van DUO, geen regel voor de bestanden |

## 4.8.3 → 4.9.1 (01-10-2026)

De bron is de extractie van PvE 4.9.1, pagina's 158–215 (hoofdstuk 13–17, 58
pagina's; in 4.8.3 waren dat 154–210). De nummering verschoof met 4 (§13–§15)
en 5 (§16–§17). `scripts/vergelijk_pve.py` tegen 4.8.3 meldt 39 van de 57
pagina's, alle met een inhoudelijk verschil, onder meer "BRIN" →
"Instellingscode", "Opleidingcode vorig" → "ErkendeOpleidingscode vorig",
recordtype AMO → BGO en het nieuwe recordtype PVG. De schemawijzigingen staan
in #460–#465. De kopregel noemt sinds 4.9.1 alleen "versie 4.9"; het voorblad
noemt 4.9.1.

## 4.8.2 → 4.8.3 (12-05-2026)

Volgens het versiebeheer van het PvE:

| Wijziging | PvE-§ | Gevolg voor deze repo |
|---|---|---|
| Nieuwe kwaliteitscontroles op een verschil in leerroutefase en leerroute tussen mbo en v(s)o | 7.3.1 | Geen. Het zijn signalen in de berichtenuitwisseling (ROD), geen velden of waarden in RO, GRONDSLAG of TBG-i |
| Controles op geldige examenlicenties voor niet-bekostigde instellingen | 10.1.14 | Geen. Het betreft berichten, niet de bestandsbeschrijvingen |

`scripts/vergelijk_pve.py` op de pagina's 154–210 (hoofdstuk 13–17): **geen
inhoudelijke verschillen**. Het enige tekstverschil is een extra spatie op
pagina 174 (§14, verschillenbestand BPV). Paragraafnummers zijn gelijk
gebleven, dus verwijzingen als "PvE 4.8.2 §17.1" in code en tests gelden ook
voor 4.8.3.

De afwijkingen van het PvE die echte leveringen hebben (GRONDSLAG-VLP met BRIN,
RO-DIP met positie 7) bestaan in beide versies; de ingest herkent beide layouts
(#236, #321).

## 4.8.3 → 4.9 → 4.9.1

4.9 is gedateerd 30-01-2026, ouder dan de basis 4.8.3 (12-05-2026); de repo
heeft 4.9 nooit verwerkt. Bestanden zijn positioneel, dus de hernoemingen
raken het inlezen niet.

| Wijziging | PvE-§ | Besluit |
|---|---|---|
| Hernoemingen: BRIN → Instellingscode, Opleidingcode → ErkendeOpleidingscode, Vestiging/BrinVolgnummer → Vestigingscode, "Opleidingcode diploma" → "Erkende opleidingscode diploma" (posities, lengtes en V/O gelijk) | revisietabel, RO, GRONDSLAG | Alleen documenteren (#466). De interne namen `BRIN` en `Opleidingcode` blijven; hernoemen breekt downstream (#465, wacht op besluit). Inlezen en schema's: #460-#462; waardenlijsten: #463, #468; tooling: #467 |
| Recordtype AMO heet BGO (Beroepsgericht-onderdeel), nieuw recordtype PVG (Praktijkverklaring) en de SLR-teller `AantalPVG` | 15.5.8, 15.5.11, 15.5.12, 17.5 | Inlezen: BGO landt als alias in het AMO-frame; de uitvoernamen blijven AMO (#460). PVG gaat gepseudonimiseerd naar de brondata, nog zonder sterfeit (#461). `AantalPVG` is optioneel, zodat oudere leveringen blijven werken (#462). Zie [ontwerpkeuzes](ontwerpkeuzes.md) |
| Nieuwe controle op dubbele resultaten onder Diploma | 10.1.13 | Geen. Berichtcontrole |
| Controle op geldigheid resultaatcode op datum behalen | 10.1.13, 10.1.15 | Geen. Berichtcontrole |
| Aangepaste leeftijdscontrole (geen maximum van 70 jaar, minimum 13 jaar bij doorlopende/geïntegreerde leerroute) | 7.4.1 | Geen. Berichtcontrole; de repo heeft geen leeftijdscontrole |

4.9.1 (01-10-2026) bevat alleen berichtcontroles van DUO's uitwisseling: er
komen geen velden of waarden in de bestanden bij.

## Lege elementen in TBG-i-leveringen

Het PvE (§16) beschrijft per inschrijving een `<Teldatum>` met gevulde
velden. In de praktijk levert DUO per niet-bekostigde inschrijving een
`<Teldatum>` waarvan alle velden `xsi:nil` zijn, inclusief de geneste
`<BekostigingsrelevanteBPV>` en `<Signaal>`. `read_tbgi` slaat zo'n lege
Teldatum over, net als lege BPV- en Signaal-elementen (#445); de inschrijving
blijft bestaan. Alleen de eigen Teldatum-velden tellen: BRIN, persoon en
inschrijvingvolgnummer erft de rij van de inschrijving. Een Teldatum met
minstens één gevuld eigen veld blijft een rij.

Een TBG-i die aansluit op een definitieve TBG levert `DatumUitschrijvingGepland`
(Inschrijving) en `DatumEindGepland` (BekostigingsrelevanteBPV) in alle records
als `xsi:nil`. Het PvE (§16.5) noemt beide velden verplicht. In TBG-i zijn ze
daarom niet verplicht: een lege waarde is geen error (#454). In GRONDSLAG en RO
blijven ze verplicht.
