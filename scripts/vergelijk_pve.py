"""Vergelijk de bestandsbeschrijvingen van twee PvE-versies per pagina (#298, #467).

Gebruik bij een nieuwe PvE-versie (zie ``scripts/controleer_pve_upstream.py``)::

    uv run --with pypdf python scripts/vergelijk_pve.py \\
        bestandsbeschrijving_beknopt.pdf pve-mbo-instellingen.pdf \\
        --extractie bestandsbeschrijving_beknopt.pdf

``oud`` mag de beknopte extractie zijn en ``nieuw`` het volledige PvE. Pagina's
worden gekoppeld op kop, niet op het footernummer: elke pagina krijgt als
sleutel de laatste paragraafkop op of vóór die pagina (zonder het nummer,
binnen het hoofdstuk) en het aantal pagina's sinds die kop. Zo blijft de
koppeling staan als de nummering verschuift (4.8.3 → 4.9.1: §13–§15 +4,
§16–§17 +5) of als een paragraaf vernummerd wordt (een nieuw recordtype ervóór).
Kop en voet (versie, kopdatum, "Pagina N van M") en witruimte tellen niet mee.

Met ``--extractie`` wordt in ``nieuw`` het aaneengesloten bereik weggeschreven
van de pagina die bij de eerste pagina van ``oud`` hoort tot die bij de
laatste, ook pagina's die in ``nieuw`` zijn bijgekomen. Exit 1 als een pagina
inhoudelijk verschilt of ontbreekt: dan moeten de schema's herzien.
"""

import argparse
import difflib
import re
import sys
from pathlib import Path

from pypdf import PdfReader, PdfWriter

_PAGINA = re.compile(r"Pagina (\d+) van \d+")
# Kopregel: "DUO versie 4.8.3      12-05-2026" of "DUO versie 4.9      01-10-2026".
_VERSIE = re.compile(r"(?i)\bversie:?\s*\d+(?:\.\d+){1,2}(?:\s+\d{2}-\d{2}-\d{4})?")
# Paragraafkop aan het begin van een regel, zoals "15.5.8 Recordsoort BGO: ...".
# Een inhoudsopgave-regel (puntjes tot het paginanummer) is geen kop.
_KOP = re.compile(r"^\s*(\d{1,2})((?:\.\d+)+)\s+(\S.*?)\s*$")
_INHOUDSOPGAVE = re.compile(r"\.{4,}")

type Sleutel = tuple[str, str, int]


def normaliseer(tekst: str) -> str:
    """Tekst zonder versie, kopdatum en paginanummer, met enkele spaties."""
    return " ".join(_PAGINA.sub("", _VERSIE.sub("versie", tekst)).split())


def paginanummer(tekst: str) -> int | None:
    treffer = _PAGINA.search(tekst)
    return int(treffer[1]) if treffer else None


def koppen(tekst: str) -> list[tuple[str, str]]:
    """``(hoofdstuk, titel)`` van de paragraafkoppen op een pagina, in volgorde."""
    uit = []
    for regel in tekst.splitlines():
        treffer = _KOP.match(regel)
        if treffer and not _INHOUDSOPGAVE.search(regel):
            uit.append((treffer[1], " ".join(treffer[3].split())))
    return uit


def _paginas(pdf: Path) -> dict[Sleutel, tuple[int, int, str]]:
    """Koppelsleutel → (index in het bestand, footernummer, tekst).

    Alleen pagina's met een footernummer tellen. Bij een dubbele sleutel wint
    de laatste pagina, zodat de inhoud het wint van eerdere vermeldingen.
    """
    uit: dict[Sleutel, tuple[int, int, str]] = {}
    hoofdstuk, titel, sinds = "", "", 0
    for index, pagina in enumerate(PdfReader(pdf).pages):
        tekst = pagina.extract_text() or ""
        nummer = paginanummer(tekst)
        if nummer is None:
            continue
        gevonden = koppen(tekst)
        if gevonden:
            (hoofdstuk, titel), sinds = gevonden[-1], 0
        else:
            sinds += 1
        uit[(hoofdstuk, titel, sinds)] = (index, nummer, tekst)
    return uit


def koppeling(oud: Path, nieuw: Path) -> dict[int, tuple[int, int, str] | None]:
    """Footernummer in ``oud`` → (index, footernummer, tekst) in ``nieuw``, of None."""
    nieuwe = _paginas(nieuw)
    return {
        nummer: nieuwe.get(sleutel)
        for sleutel, (_, nummer, _) in sorted(
            _paginas(oud).items(), key=lambda item: item[1][1]
        )
    }


def verschillen(oud: Path, nieuw: Path) -> dict[int, list[str]]:
    """Per pagina van ``oud``: de afwijkende regels in ``nieuw`` (leeg = gelijk)."""
    oude = {nummer: tekst for _, nummer, tekst in _paginas(oud).values()}
    uit: dict[int, list[str]] = {}
    for nummer, gekoppeld in koppeling(oud, nieuw).items():
        if gekoppeld is None:
            uit[nummer] = ["pagina ontbreekt in de nieuwe versie"]
            continue
        tekst, nieuwe_tekst = oude[nummer], gekoppeld[2]
        if normaliseer(tekst) == normaliseer(nieuwe_tekst):
            continue
        uit[nummer] = [
            f"(nieuw: pagina {gekoppeld[1]})",
            *(
                regel
                for regel in difflib.unified_diff(
                    [normaliseer(r) for r in tekst.splitlines()],
                    [normaliseer(r) for r in nieuwe_tekst.splitlines()],
                    lineterm="",
                    n=0,
                )
                if not regel.startswith(("---", "+++", "@@"))
            ),
        ]
    return uit


def schrijf_extractie(oud: Path, nieuw: Path, doel: Path) -> int:
    """Schrijf het bereik in ``nieuw`` dat bij de pagina's van ``oud`` hoort."""
    indexen = [g[0] for g in koppeling(oud, nieuw).values() if g is not None]
    if not indexen:
        raise ValueError(f"geen enkele pagina van {oud} gevonden in {nieuw}")
    lezer = PdfReader(nieuw)
    schrijver = PdfWriter()
    for index in range(min(indexen), max(indexen) + 1):
        schrijver.add_page(lezer.pages[index])
    with doel.open("wb") as f:
        schrijver.write(f)
    return len(schrijver.pages)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Vergelijk de bestandsbeschrijvingen van twee PvE-versies."
    )
    parser.add_argument("oud", type=Path)
    parser.add_argument("nieuw", type=Path)
    parser.add_argument("--extractie", type=Path)
    args = parser.parse_args(argv)

    gevonden = verschillen(args.oud, args.nieuw)
    for nummer, regels in gevonden.items():
        print(f"Pagina {nummer}:")
        for regel in regels:
            print(f"  {regel}")
    if args.extractie:
        n = schrijf_extractie(args.oud, args.nieuw, args.extractie)
        print(f"{n} pagina's geschreven naar {args.extractie}")
    if gevonden:
        print(f"{len(gevonden)} pagina('s) verschillen inhoudelijk.", file=sys.stderr)
        return 1
    print("Geen inhoudelijke verschillen in de bestandsbeschrijvingen.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
