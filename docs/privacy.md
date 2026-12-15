---
icon: lucide/shield-check
---

# Privacy en pseudonimisering

De tool werkt met persoonsgegevens uit DUO-bestanden. Deze pagina zegt wat de tool daarmee doet, wat je zelf moet regelen en waar je op moet letten. Alles hieronder staat ook in de rest van deze documentatie en in de code; deze pagina brengt het bij elkaar.

## In het kort

- BSN, onderwijsnummer en PGN worden bij het verwerken vervangen door een pseudoniem, `_persoon_id`.
- De uitvoer blijft persoonsgegevens: pseudoniemen plus kenmerken als geboortedatum en postcodecijfers.
- Zonder salt stopt de verwerking. Gebruik voor alle leveringen in één analysemodel dezelfde salt.
- De ruwe bestanden in `data/01-raw/` zijn de auditbron met de echte identifiers.
- De app is een lokale, single-user analysetool en wordt bewust niet gehost (#82).
- Foutmeldingen aan GlitchTip staan standaard uit; zet je ze aan, dan gaan alleen technische gegevens en de vorm van de invoer in klassen mee, geen data ([details](#foutmeldingen-aan-glitchtip)).

## Wat is pseudonimisering in deze tool?

Persoons-identifiers (BSN, Onderwijsnummer, PGN) worden met HMAC-SHA256
gehasht, samen met hun soort: een PGN, BSN en ONr met dezelfde cijfers krijgen
een verschillend `_persoon_id`. Dat vereist een salt, ingesteld via de env-var:

```bash
export MBO_PSEUDONIMISERING_SALT="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
```

Zonder geldige salt faalt de stap die brondata schrijft (`mbo verwerk`, "Verwerk
bestanden" in de app; fail-closed): decode vervangt BSN, onderwijsnummer en PGN
door het pseudoniem `_persoon_id`, zodat ze `02-prepared/` niet bereiken (#173).
Gebruik voor alle leveringen die samen in één analysemodel komen dezelfde salt.

- **Productie:** de salt komt uitsluitend uit de environment (secret manager,
  bijv. via het deploymentplatform). Geen salt in de repo of in
  applicatieconfig opslaan.
- **Lokale demo:** het `export`-commando hierboven genereert een willekeurige
  salt per shell. Bewaar die zelf als je pseudoniemen tussen sessies wilt
  kunnen koppelen.
- **Tests/CI:** gebruiken de vaste, publieke waarde
  `ci-test-key-do-not-use-in-production`. Die is herleidbaar en hoort dus
  nooit bij echte data.
- `app/config.toml` heeft nog een `[security] pseudonimisering_salt`-fallback
  voor oude setups, maar de meegeleverde config bevat bewust géén salt meer.
  Gebruik die fallback niet voor echte data; een echte salt hoort er niet thuis.

## Wat zit er nog wel in de uitvoer?

De brondata (`data/02-prepared/`) bevat geen BSN, onderwijsnummer of PGN meer, alleen
het pseudoniem `_persoon_id` (#173); bij de opt-in modus identifiers behouden (#435) wel. Het blijft persoonsgegevens: pseudoniemen plus
kenmerken als geboortedatum en postcodecijfers. De ruwe bestanden in `data/01-raw/` zijn
de auditbron met de echte identifiers. Ga met beide zorgvuldig om:

- **Opslag:** alleen lokaal, op een schijf met toegangsbeperking van de gebruiker; nooit in git
  (echte data is gitignored), nooit op een gedeelde of gehoste omgeving. De app wordt niet
  gehost (#82).
- **Retentie:** bewaar de brondata niet langer dan nodig om het analysemodel te bouwen.
  Het analysemodel (`03-output/`) bevat geen bronidentifiers en kan zonder de brondata
  worden bewaard; de brondata is opnieuw te maken uit de ruwe bestanden.
- **Verwijderen:** verwijder `02-prepared/` zodra het analysemodel gebouwd en gecontroleerd is.
  Een pseudoniem is alleen te koppelen met dezelfde salt.

## Identifiers behouden

Pseudonimiseren is de standaard. Voor een BI-team dat de DUO-gegevens in een
beveiligde, interne omgeving aan een eigen administratie koppelt, is er een
tweede, expliciete modus:

| Modus | Wanneer | Salt | Uitvoer |
|---|---|---|---|
| **Pseudonimiseren** (standaard) | Je hebt geen persoonskoppeling nodig | Vereist; zonder salt stopt de verwerking | Alleen `_persoon_id`, geen BSN/ONR/PGN |
| **Identifiers behouden** | Je koppelt intern aan een eigen bronbestand, in een vertrouwde omgeving | Niet nodig | BSN, onderwijsnummer en PGN blijven staan; in het analysemodel alleen in `dim_deelnemer` |

Kies de modus op Home ("Hoe moeten persoonsidentifiers worden verwerkt?") of in
de CLI:

```bash
uv run mbo verwerk <bron> <doel> --persoonsverwerking identifiers_behouden
```

- Een ontbrekende salt schakelt de tweede modus **nooit** in: zonder de
  expliciete keuze faalt de verwerking nog steeds.
- Bij identifiers behouden bevat de uitvoer persoonsgegevens. De CLI en de app
  waarschuwen daarvoor; behandel `02-prepared/` en `03-output/` dan als
  persoonsgegevens en deel ze niet.
- `_persoon_id` is in deze modus een ongezouten SHA-256 per identifierdomein:
  een stabiele join-sleutel, geen privacybescherming.
- Het gekozen profiel staat als `privacyprofiel` in `quality.json`. Leveringen
  met verschillende profielen kunnen niet in één analysemodel; verwerk ze dan
  allemaal opnieuw met dezelfde keuze.
- In de app blijven persoonskolommen in preview en download standaard
  verborgen, ook de identifiers.
- De standaardkeuze op Home staat in `app/config.toml` (`[security]
  persoonsverwerking`); de gebruiker kiest altijd zelf.

## Brondata van vóór v4.0.0

Brondata van vóór v4.0.0 bevat nog BSN/onderwijsnummer; `mbo star` weigert die.
  Verwerk de leveringen opnieuw en verwijder de oude mappen.

## Persoonsgegevens in de app

In preview en download zijn persoonskolommen standaard verborgen. Welke kolommen dat zijn, staat bij [de interactieve app](aan-de-slag.md#interactieve-app).

## Foutmeldingen aan GlitchTip

De tool kan fouten melden aan de GlitchTip van CEDA, een Sentry-compatibele
foutenserver (#484). Dat staat standaard uit: zonder `GLITCHTIP_DSN` verstuurt
de tool niets en laadt ze de meldcode niet eens.

| Env-var | Betekenis |
|---|---|
| `GLITCHTIP_DSN` | Adres (DSN) van het GlitchTip-project. Leeg of niet gezet: meldingen uit |
| `GLITCHTIP_UIT` | `1` zet meldingen uit, ook als `GLITCHTIP_DSN` gezet is |
| `GLITCHTIP_OMGEVING` | `lokaal` (standaard), `test` of `productie`; een andere waarde telt als `lokaal` |

```bash
export GLITCHTIP_DSN="<DSN van het GlitchTip-project>"
```

**Wanneer:** bij een crash (een fout die de tool niet zelf afvangt) en, sinds
#486, ook bij een fout die de CLI zelf netjes meldt: een verkeerd pad, een
afgekeurd bestand of een kwaliteitsfout. Zo'n melding heeft de tag
`handled=true`; exitcode en de melding op stderr blijven gelijk. In de app gaan
alleen crashes in een pagina mee; de fouten die Home bij het verwerken zelf
toont niet.

**Wat wordt verstuurd** (#486). De tool bouwt elk bericht vóór verzending
opnieuw op uit alleen de velden hieronder; elke waarde wordt getoetst (vaste
lijst, patroon of klasse) en wat niet past valt weg. Lukt dat niet, dan gaat er
niets weg.

| Waar in de melding | Veld | Waarde |
|---|---|---|
| uitzondering | fouttype, keten van fouttypen (`__cause__`/`__context__`) | bijvoorbeeld `ValueError`, zonder foutbericht |
| stacktrace | per stap: pad binnen het pakket (of alleen de bestandsnaam), functienaam, regelnummer in de code | bijv. `mbo_bekostiging_bestanden/ingest.py` en `_parseer` |
| tags | `opdracht`, `subopdracht` | `mbo` of `app`; `verwerk`, `stapel`, `star` of de pagina |
| tags | `foutcode`, `categorie`, `handled` | vaste lijst, bijv. `regel_past_niet`, `invoer`, `true` |
| tags | `stap` (falende stap), `bestandstype`, `codering` | vaste lijst, bijv. `ingest`, `ro`, `cp1252` |
| breadcrumbs | de namen van de doorlopen pijplijnstappen | bijv. `detecteer_bestandstype`, `ingest` |
| context `invoer` | grootte van het bestand, aantal regels en kolommen | klasse: `0`, `1-9`, `10-99`, `100-999`, … |
| context `invoer` | aantal bestanden per type (app) en aantal bronmappen (`stapel`, `star`) | klasse |
| context `invoer` | regelnummer en recordtype van de regel die faalt | bijv. `4`, `ISP` |
| context `invoer` | PvE-versie van de veldindeling (layoutjaar), gekozen layoutvariant | bijv. `4.9.2`, `praktijk` |
| context `invoer` | keuzes: uitvoerformaat, persoonsverwerking, `--allow-quality-errors`, of `--relative-to`, `--scenario` of `--label-col` gezet is | vaste lijst of aan/uit; nooit het pad, label of de scenarionaam |
| context `verloop` | duur per stap, piekgeheugen, aantal pogingen (starts van dezelfde opdracht in dit proces) | duur in vaste klassen (`<0.1s` … `>=10min`), geheugen in MB-klassen |
| contexts `app`, `runtime` | versie van de tool (het `release`-veld heeft de naamconventie `<product>@<versie>`, bijv. `mbo-bekostiging-bestanden@4.1.0`), installatiewijze (`index`, `editable`, `map`, `vcs`, `archief`), installer, commit (alleen bij een installatie uit git), Python-versie, versies van polars, streamlit en sentry-sdk | |
| contexts `os`, `device` | besturingssysteem en versie, taal van de systeeminstelling (`nl`, `en`), processorarchitectuur, aantal CPU's en werkgeheugen | CPU en geheugen in vaste klassen (`4-7`, `8-16GB`) |
| groepering | fingerprint: fouttype, module en functie van de diepste plek in de tool (anders de foutcode) | geen tekst uit het foutbericht |

Groottes en aantallen gaan nooit exact mee: een klasse is grof genoeg om een
levering niet aan haar omvang te herkennen.

**Wat nooit:** de inhoud van bestanden of tabellen (celwaarden), bestandsnamen
en paden, foutberichten (die noemen paden en waarden), lokale variabelen,
broncoderegels, omgevingsvariabelen, argumenten van de opdracht, de
gebruikersnaam, e-mailadressen, de computernaam, het IP-adres, logregels en
breadcrumbs van andere bibliotheken. (De server ziet wel het adres van de
verbinding, zoals elke webserver; in de melding zelf staat het niet.)

- Staan meldingen aan, dan zegt de CLI dat bij elke start op stderr en toont
  de app het in de zijbalk.
- Een onbereikbare server vertraagt het afsluiten hooguit 2 seconden; een
  mislukte melding verandert niets aan de uitvoer of de exitcode.
- Staan meldingen uit, dan doet de tool ook geen meetwerk: geen stappen
  bijhouden, geen klok, geen geheugenmeting en geen bestandsstatistiek.
- In de app gaan crashes in een pagina mee; een fout in Streamlit zelf, buiten
  een pagina, niet.

**Uitzetten:** laat `GLITCHTIP_DSN` leeg, of zet `GLITCHTIP_UIT=1`.
