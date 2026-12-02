"""Vergelijk de PvE-versie op duo.nl met de versie in ``metadata/pve_bron.json`` (#299).

Gebruik (in ``.github/workflows/pve-upstream.yml``, apart van de PR-poort omdat
het netwerk nodig heeft)::

    uv run --with pypdf python scripts/controleer_pve_upstream.py [--json PAD]

Exitcodes:

- 0: geen afwijking.
- 3: DUO publiceert een andere versie dan waarop de schema's zijn gebaseerd, of
  de bestandsbeschrijvingen wijken inhoudelijk af van de extractie in de repo
  terwijl de versie gelijk is (#368). Dat is het signaal om de schema's te
  herzien (#298); de workflow maakt er een issue voor aan, geen rode run.
- 1: de check zelf faalde (netwerk, PDF, onverwachte exception).
- 2: het voorblad van het PvE noemt geen versie, dus de check kan niet oordelen.

Een andere sha256 van de volledige PDF bij gelijke inhoud is alleen een
melding: DUO kan de PDF opnieuw genereren. Met ``--json`` schrijft het script
ook de titel en de tekst van het issue naar PAD, voor de workflow.
"""

import argparse
import hashlib
import io
import json
import re
import sys
import tempfile
import urllib.request
from pathlib import Path

from pypdf import PdfReader

from mbo_bekostiging_bestanden.metadata import pve_bron

REPO = Path(__file__).parent.parent
EXIT_OK = 0
EXIT_FOUT = 1
EXIT_GEEN_VERSIE = 2
EXIT_AFWIJKING = 3
_VERSIE = re.compile(r"Versie:\s*(\d+(?:\.\d+)+)\s+Datum:\s*(\d{2}-\d{2}-\d{4})")


def pve_versie(voorblad: str) -> tuple[str, str] | None:
    """``(versie, datum)`` van het voorblad van het PvE, of None."""
    treffer = _VERSIE.search(voorblad)
    return (treffer[1], treffer[2]) if treffer else None


def beoordeel(
    gevonden: tuple[str, str] | None,
    afwijkende_paginas: list[int],
    sha256_volledig: str,
    bron: dict[str, str],
) -> tuple[list[str], list[str], list[str]]:
    """``(fouten, afwijkingen, meldingen)`` van de upstream-PDF tegenover het manifest.

    Een fout is dat de check niet kan oordelen (geen versie op het voorblad).
    Een afwijking is een andere versie, of een gelijke versie met afwijkende
    bestandsbeschrijvingen (DUO wijzigde de PDF zonder het versienummer te
    verhogen, #368); die vraagt om een besluit, niet om een rode run.
    """
    if gevonden is None:
        return ["Geen versie gevonden op het voorblad van het PvE."], [], []
    versie, datum = gevonden
    if versie != bron["versie"]:
        return (
            [],
            [
                f"DUO publiceert PvE {versie} ({datum}); de schema's zijn gebaseerd op "
                f"{bron['versie']} ({bron['datum']}). Zie #298."
            ],
            [],
        )
    afwijkingen = []
    if afwijkende_paginas:
        afwijkingen.append(
            f"PvE {versie} is inhoudelijk gewijzigd zonder nieuwe versie: "
            f"pagina's {afwijkende_paginas} wijken af van {bron['bestand']}."
        )
    meldingen = []
    if sha256_volledig != bron["sha256_volledig"]:
        meldingen.append(
            "De sha256 van de volledige PDF wijkt af van het manifest "
            f"({sha256_volledig}); "
            + (
                "zie de afwijkende pagina's."
                if afwijkende_paginas
                else "de inhoud is gelijk."
            )
        )
    return [], afwijkingen, meldingen


def issue_tekst(
    gevonden: tuple[str, str],
    afwijkingen: list[str],
    meldingen: list[str],
    bron: dict[str, str],
) -> dict[str, str]:
    """Titel en body van het issue om de afwijking door te nemen (voorbeeld: #458)."""
    versie, datum = gevonden
    uitvoer = "\n".join([*meldingen, *afwijkingen])
    titel = (
        f"tech: PvE {versie} (DUO, {datum}) verwerken of bewust overslaan; "
        f"de schema's zijn gebaseerd op {bron['versie']}"
    )
    body = f"""## Probleem
De wekelijkse controle `pve-upstream` vond een afwijking: DUO publiceert PvE **{versie}** ({datum}); de schema's, `waardenlijsten.toml` en de bron-PDF zijn gebaseerd op **{bron["versie"]}** ({bron["datum"]}). Niemand heeft de wijziging verwerkt of bewust overgeslagen.

## Bewijs
```
$ uv run --with pypdf python scripts/controleer_pve_upstream.py   (exit {EXIT_AFWIJKING})
{uitvoer}
```

## Wat moet gebeuren
1. Het wijzigingsoverzicht {bron["versie"]} → {versie} doornemen (velden, waardenlijsten, signaalvelden, nieuwe controleregels), met `scripts/vergelijk_pve.py`.
2. Per verschil een schemawijziging of een gedocumenteerde "geen gevolg", zoals in `docs/pve-wijzigingen.md`.
3. Bron-PDF en versieverwijzing (`metadata/pve_bron.json`) bijwerken, of vastleggen dat {versie} bewust niet wordt gevolgd, met reden en datum.

## Acceptatiecriteria
1. Het wijzigingsoverzicht {bron["versie"]} → {versie} staat in `docs/` met per verschil een besluit.
2. `metadata/pve_bron.json` noemt de versie waarop de schema's nu gebaseerd zijn, in één bron.
3. `uv run --with pypdf python scripts/controleer_pve_upstream.py` geeft exit 0 (of de afwijking is bewust vastgelegd en de check is daarop aangepast).
4. De tests voor schema's en waardenlijsten slagen.

## Opmerking
Dit issue is automatisch aangemaakt door de workflow `pve-upstream`. Zolang het open staat, maakt de workflow geen nieuw issue aan; sluit het zodra de afwijking is verwerkt of bewust overgeslagen.
"""  # noqa: E501 - lopende Nederlandse tekst, regels breken niet
    return {"titel": titel, "body": body}


def controleer() -> tuple[int, dict[str, str] | None]:
    """Draai de check; ``(exitcode, issuetekst of None)``."""
    # Staat naast dit script, dus op sys.path bij ``python scripts/...``.
    from vergelijk_pve import verschillen

    bron = pve_bron()
    with urllib.request.urlopen(bron["bron_url"], timeout=60) as antwoord:
        inhoud = antwoord.read()
    with tempfile.NamedTemporaryFile(suffix=".pdf") as upstream:
        upstream.write(inhoud)
        upstream.flush()
        afwijkend = sorted(verschillen(REPO / bron["bestand"], Path(upstream.name)))
    gevonden = pve_versie(PdfReader(io.BytesIO(inhoud)).pages[0].extract_text())
    fouten, afwijkingen, meldingen = beoordeel(
        gevonden, afwijkend, hashlib.sha256(inhoud).hexdigest(), bron
    )
    for melding in meldingen:
        print(melding)
    for fout in fouten:
        print(fout, file=sys.stderr)
    if fouten:
        return EXIT_GEEN_VERSIE, None
    if afwijkingen:
        for afwijking in afwijkingen:
            print(afwijking)
        assert gevonden
        return EXIT_AFWIJKING, issue_tekst(gevonden, afwijkingen, meldingen, bron)
    print(f"PvE {bron['versie']} ({bron['datum']}) komt overeen met pve_bron.json.")
    return EXIT_OK, None


def main(argv: list[str] | None = None) -> int:
    ouder = argparse.ArgumentParser(
        description="Vergelijk het PvE op duo.nl met pve_bron.json"
    )
    ouder.add_argument("--json", type=Path, help="schrijf titel en body van het issue")
    args = ouder.parse_args(argv)
    try:
        code, tekst = controleer()
    except Exception as fout:  # netwerk, PDF of parsing: de check zelf is stuk
        print(f"Controle mislukt: {type(fout).__name__}: {fout}", file=sys.stderr)
        return EXIT_FOUT
    if args.json and tekst:
        args.json.write_text(json.dumps(tekst, ensure_ascii=False), encoding="utf-8")
    return code


if __name__ == "__main__":
    sys.exit(main())
