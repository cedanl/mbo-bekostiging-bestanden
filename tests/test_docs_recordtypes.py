"""De veldtabellen in ``docs/recordtypes/`` volgen de schema's (#450).

De tabellen blijven handgeschreven: ze voegen formaat, definitie en voorbeeld
toe die niet in de TOML staan. Veldnamen en posities komen wel uit
``ro_schema.toml`` en ``grondslag_schema.toml`` en mogen bij een PvE-wijziging
niet stil achterblijven. De betekenisteksten blijven handwerk.

Conventie op de pagina's: de Veld-cel noemt de PvE-naam. Wijkt de kolomnaam
daarvan af, dan staat de kolomnaam tussen backticks in dezelfde cel; die telt
dan (zoals bij de spiegelvelden van PER).
"""

import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from mbo_bekostiging_bestanden.metadata import SCHEMA_DIR, extra_kolommen, load_schema

PAGINA_MAP = Path("docs/recordtypes")

# Schema -> patroon dat in een kop of tablabel die bron aanwijst.
VARIANTKOPPEN = {
    "ro": re.compile(r"\bRO\b"),
    "grondslag": re.compile(r"\bGRONDSLAG\b"),
}
BRONNAAM = {"ro": "RO", "grondslag": "GRONDSLAG IP"}

# Schema's zonder recordtypepagina, met reden.
SCHEMA_ZONDER_PAGINA = {
    # TBG-i is XML zonder recordsoorten; een eigen pagina is een vervolgstap.
    "tbgi": "XML-levering, beschreven in docs/databestanden",
}
# Pagina's die geen recordtype beschrijven, met reden.
PAGINA_ZONDER_RECORDTYPE = {
    "index": "overzicht van alle recordtypes",
}
# Layouts uit `varianten` die bewust geen eigen tabel hebben, met reden.
LAYOUT_ZONDER_TABEL = {
    (
        "ro",
        "DIP",
        "officieel",
    ): "in proza onder de praktijktabel: alleen positie 7 vervalt",
}
# Bewuste naamverschillen die op elke pagina terugkomen: kolomnaam -> PvE-naam
# die de tabel ook mag gebruiken.
PVE_NAMEN = {
    "grondslag": {
        # Het PvE noemt het PGN; het schema PseudoNummer (#128).
        "PseudoNummer": "PGN",
        # PvE §17.5 schrijft het per recordsoort met én zonder tussen-s.
        "Inschrijvingvolgnummer": "Inschrijvingsvolgnummer",
    },
}

_KOP = re.compile(r"^#+\s+(.*)$")
_TAB = re.compile(r'^===\s+"(.*)"')
_LABEL = re.compile(r"^\*\*(\w+)\*\*")
_RIJ = re.compile(r"^\|\s*(\d+)\s*\|([^|]*)\|")
_KOLOMNAAM = re.compile(r"`([^`]+)`")


@dataclass
class Tabel:
    """Een veldtabel met de bron (kop of tab) en het layoutlabel erboven."""

    bron: str
    layout: str | None
    rijen: list[tuple[int, str]]


def _bron(tekst: str | None) -> str | None:
    """Alleen een kop of tab die precies één bron noemt, wijst die bron aan."""
    if not tekst:
        return None
    gevonden = [b for b, patroon in VARIANTKOPPEN.items() if patroon.search(tekst)]
    return gevonden[0] if len(gevonden) == 1 else None


def _veldnaam(cel: str) -> str:
    m = _KOLOMNAAM.search(cel)
    return m[1] if m else cel.strip()


def _norm(naam: str) -> str:
    return re.sub(r"[\s_]", "", naam).lower()


def tabellen(pagina: str) -> list[Tabel]:
    """De veldtabellen (eerste cel een positie) onder een kop of tab met een bron.

    De diepste kop of tab die een bron noemt telt: ISE zet RO en GRONDSLAG
    onder één kop in twee tabs, SLR zet ze onder een ``###``. Tabellen
    elders (CTR, waardenlijsten) vallen weg.
    """
    koppen: dict[int, str] = {}
    tab = label = None
    in_code = False
    gevonden: list[Tabel] = []
    huidige: Tabel | None = None
    vorige_was_rij = False
    for regel in (r.strip() for r in pagina.splitlines()):
        if regel.startswith("```"):
            in_code = not in_code
        if in_code:
            continue
        if m := _KOP.match(regel):
            niveau = len(regel) - len(regel.lstrip("#"))
            koppen = {n: k for n, k in koppen.items() if n < niveau} | {niveau: m[1]}
            tab = label = None
        elif m := _TAB.match(regel):
            tab, label = m[1], None
        elif m := _LABEL.match(regel):
            label = m[1].lower()
        rij = _RIJ.match(regel)
        if rij and not vorige_was_rij:
            context = [tab, *(koppen[n] for n in sorted(koppen, reverse=True))]
            bron = next((b for c in context if (b := _bron(c))), None)
            huidige = Tabel(bron, label, []) if bron else None
            if huidige:
                gevonden.append(huidige)
        if rij and huidige:
            huidige.rijen.append((int(rij[1]), _veldnaam(rij[2])))
        vorige_was_rij = bool(rij)
    return gevonden


def _layouts(recordschema: dict) -> dict[str | None, list[str]]:
    """Layoutnaam -> verwachte kolommen; de spiegelvelden horen bij `fields`."""
    standaard = recordschema["fields"] + list(extra_kolommen(recordschema))
    varianten = recordschema.get("varianten", {})
    if not varianten:
        return {None: standaard}
    return {
        recordschema["layout"]: standaard,
        **{naam: variant["fields"] for naam, variant in varianten.items()},
    }


def _vergelijk(
    waar: str, bron: str, velden: list[str], rijen: list[tuple[int, str]]
) -> list[str]:
    aliassen = PVE_NAMEN.get(bron, {})
    verwacht: dict[str, tuple[int, str]] = {}
    for pos, veld in enumerate(velden, start=1):
        for naam in {veld, aliassen.get(veld, veld)}:
            verwacht[_norm(naam)] = (pos, veld)
    meldingen = []
    gezien: set[str] = set()
    for pos, naam in rijen:
        if _norm(naam) not in verwacht:
            meldingen.append(
                f"{waar}: veld '{naam}' (positie {pos}) staat niet in het schema"
            )
            continue
        doel, veld = verwacht[_norm(naam)]
        gezien.add(veld)
        if pos != doel:
            meldingen.append(
                f"{waar}: veld '{veld}' staat op positie {pos}, verwacht {doel}"
            )
    meldingen += [
        f"{waar}: veld '{veld}' (positie {pos}) ontbreekt in de tabel"
        for pos, veld in enumerate(velden, start=1)
        if veld not in gezien
    ]
    return meldingen


def afwijkingen(
    recordtype: str, bron: str, recordschema: dict | None, pagina: str
) -> list[str]:
    """Verschillen tussen de tabellen van één bron op een pagina en het schema."""
    eigen = [t for t in tabellen(pagina) if t.bron == bron]
    naam = f"{recordtype} {BRONNAAM[bron]}"
    if recordschema is None:
        return (
            [f"{naam}: pagina heeft een veldtabel, schema kent het recordtype niet"]
            if eigen
            else []
        )
    layouts = _layouts(recordschema)
    per_layout: dict[str | None, list[Tabel]] = defaultdict(list)
    for tabel in eigen:
        per_layout[tabel.layout if len(layouts) > 1 else None].append(tabel)
    meldingen = []
    for layout, velden in layouts.items():
        waar = f"{naam} ({layout})" if layout else naam
        gevonden = per_layout.pop(layout, [])
        if len(gevonden) == 1:
            meldingen += _vergelijk(waar, bron, velden, gevonden[0].rijen)
        elif gevonden:
            meldingen.append(f"{waar}: {len(gevonden)} veldtabellen, verwacht één")
        elif (bron, recordtype, layout) not in LAYOUT_ZONDER_TABEL:
            meldingen.append(f"{waar}: geen veldtabel op de pagina")
    meldingen += [
        f"{naam}: tabel met layoutlabel '{layout}' past op geen layout"
        for layout in per_layout
    ]
    return meldingen


def _schemas() -> dict[str, dict[str, dict]]:
    namen = {
        p.name.removesuffix("_schema.toml") for p in SCHEMA_DIR.glob("*_schema.toml")
    }
    return {
        naam: load_schema(naam) for naam in sorted(namen - SCHEMA_ZONDER_PAGINA.keys())
    }


def _paginas() -> dict[str, str]:
    return {
        p.stem.upper(): p.read_text(encoding="utf-8")
        for p in sorted(PAGINA_MAP.glob("*.md"))
        if p.stem not in PAGINA_ZONDER_RECORDTYPE
    }


def test_elk_schema_heeft_een_variantkop():
    assert set(_schemas()) == set(VARIANTKOPPEN), (
        "nieuw schema: kop in VARIANTKOPPEN of SCHEMA_ZONDER_PAGINA"
    )


def test_elk_recordtype_heeft_een_pagina_en_omgekeerd():
    recordtypes = {rt for schema in _schemas().values() for rt in schema}
    paginas = set(_paginas())
    assert not recordtypes - paginas, (
        f"recordtype zonder pagina: {sorted(recordtypes - paginas)}"
    )
    assert not paginas - recordtypes, (
        f"pagina zonder recordtype: {sorted(paginas - recordtypes)}"
    )


def test_veldtabellen_volgen_de_schemas():
    meldingen = [
        melding
        for recordtype, pagina in _paginas().items()
        for bron, schema in _schemas().items()
        for melding in afwijkingen(recordtype, bron, schema.get(recordtype), pagina)
    ]
    assert not meldingen, "\n".join(meldingen)


_PROEF = """\
# XYZ

## RO-variant

| Pos | Veld | Verplicht |
|---|---|---|
| 1 | Recordsoort | Ja |
| 2 | Datum begin | Ja |
| 3 | Code oud | Nee |

## Waardenlijst

| 1 | Niet relevant | — |
"""


def test_afwijking_noemt_recordtype_variant_veld_en_positie():
    schema = {"fields": ["Recordsoort", "CodeNieuw", "DatumBegin"]}
    meldingen = afwijkingen("XYZ", "ro", schema, _PROEF)
    assert meldingen == [
        "XYZ RO: veld 'DatumBegin' staat op positie 2, verwacht 3",
        "XYZ RO: veld 'Code oud' (positie 3) staat niet in het schema",
        "XYZ RO: veld 'CodeNieuw' (positie 2) ontbreekt in de tabel",
    ]


def test_tabs_en_layoutlabels_bepalen_bron_en_layout():
    pagina = """\
## RO-variant en GRONDSLAG IP-variant

=== "RO"

    **Praktijk** (demo):

    | 1 | Recordsoort | Ja |

=== "GRONDSLAG IP"

    | 1 | Recordsoort | Ja |
    | 2 | PGN | Ja |
"""
    assert [(t.bron, t.layout, t.rijen) for t in tabellen(pagina)] == [
        ("ro", "praktijk", [(1, "Recordsoort")]),
        ("grondslag", None, [(1, "Recordsoort"), (2, "PGN")]),
    ]
    assert (
        afwijkingen(
            "XYZ", "grondslag", {"fields": ["Recordsoort", "PseudoNummer"]}, pagina
        )
        == []
    )
