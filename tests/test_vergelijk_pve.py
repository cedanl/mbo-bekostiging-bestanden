"""Script dat twee PvE-versies op de bestandsbeschrijvingen vergelijkt (#298, #467).

Hoofdstuk 13–17 (bestandsbeschrijvingen) zijn de bron van de schema's. Het
script koppelt de pagina's op kop, zonder versiestrings, kopdatum, paginanummer
en witruimte, zodat een nieuwe PvE-versie een reproduceerbare diff krijgt in
plaats van een handmatige doorloop. 4.8.3 → 4.9.1 verschoof de nummering (+4,
later +5); met koppeling op het footernummer verschilden alle 57 pagina's.
"""

import importlib.util
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).parent.parent / "scripts" / "vergelijk_pve.py"
_PDF = Path("bestandsbeschrijving_beknopt.pdf")

_KOP_OUD = "PvE MBO-instelling - DUO versie 4.8.3      12-05-2026"
_KOP_NIEUW = "PvE MBO-instelling - DUO versie 4.9      01-10-2026"
_OUD = [
    ["13 Bijlage 5: Bestandsbeschrijving", "13.1 Definitie", "Tekst A"],
    ["Vervolg van de definitie"],
    ["13.5.1 Recordsoort AMO: AMvB-onderdeel", "Veld Omvang N1..4"],
    ["14.1 Definitie", "Tekst B"],
]
# Volledig PvE: vier pagina's ervoor (de eerste met een inhoudsopgave), en een
# nieuwe paragraaf vóór §14, zodat §13 +4 en §14 +5 verschuift.
_VOORWERK = [["13.1 Definitie ........................ 158"], ["x"], ["y"], ["z"]]
_NIEUWE_PARAGRAAF = ["13.5.2 Recordsoort PVG: Praktijkverklaring", "Veld PVG"]


@pytest.fixture(scope="module")
def script():
    pytest.importorskip("pypdf")
    spec = importlib.util.spec_from_file_location("vergelijk_pve", _SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _pdf(
    pad: Path, paginas: list[list[str]], kop: str, eerste: int, totaal: int
) -> Path:
    """Minimale PDF met per pagina een kopregel, ``Pagina N van M`` en de regels."""
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    schrijver = PdfWriter()
    for nummer, regels in enumerate(paginas, start=eerste):
        pagina = schrijver.add_blank_page(612, 792)
        pagina[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        tekst = [kop, f"Pagina {nummer} van {totaal}", *regels]
        operatoren = " T* ".join(f"({regel}) Tj" for regel in tekst)
        inhoud = DecodedStreamObject()
        inhoud.set_data(f"BT /F1 10 Tf 14 TL 50 750 Td {operatoren} ET".encode())
        pagina.replace_contents(inhoud)
    schrijver.write(pad)
    return pad


@pytest.fixture
def oud(script, tmp_path):
    return _pdf(tmp_path / "oud.pdf", _OUD, _KOP_OUD, 154, 224)


def _nieuw(tmp_path: Path, oud: list[list[str]] = _OUD) -> Path:
    paginas = [*_VOORWERK, *oud[:3], _NIEUWE_PARAGRAAF, *oud[3:]]
    return _pdf(tmp_path / "nieuw.pdf", paginas, _KOP_NIEUW, 154, 229)


def test_versie_en_witruimte_tellen_niet(script):
    oud = "PvE MBO-instelling - DUO versie 4.8.2  12-05-2026\nVeld  A \n"
    nieuw = "PvE MBO-instelling - DUO versie 4.8.3 12-05-2026\nVeld A\n"
    assert script.normaliseer(oud) == script.normaliseer(nieuw)


def test_tweedelige_versie_en_kopdatum_tellen_niet(script):
    """4.9.1 noemt in de kopregel "versie 4.9", met een andere datum."""
    oud = f"{_KOP_OUD}\nPagina 154 van 224\nVeld A"
    nieuw = f"{_KOP_NIEUW}\nPagina 158 van 229\nVeld A"
    assert script.normaliseer(oud) == script.normaliseer(nieuw)


def test_inhoudelijk_verschil_telt_wel(script):
    assert script.normaliseer("Omvang N1..4") != script.normaliseer("Omvang N1..5")


def test_paginanummer_uit_de_footer(script):
    assert script.paginanummer("x\nPagina 188 van 224\ny") == 188
    assert script.paginanummer("geen footer") is None


def test_inhoudsopgave_en_tabelregel_zijn_geen_kop(script):
    tekst = (
        "13.1 DEFINITIE ........ 158\n13.5.8 Recordsoort BGO: Beroepsgericht\n15 DT V"
    )
    assert script.koppen(tekst) == [("13", "Recordsoort BGO: Beroepsgericht")]


def test_verschoven_nummering_en_kopruis_geven_geen_verschil(script, oud, tmp_path):
    nieuw = _nieuw(tmp_path)
    assert script.verschillen(oud, nieuw) == {}
    assert script.main([str(oud), str(nieuw)]) == 0


def test_extractie_neemt_bijgekomen_paginas_mee(script, oud, tmp_path):
    from pypdf import PdfReader

    doel = tmp_path / "extractie.pdf"
    assert script.main([str(oud), str(_nieuw(tmp_path)), "--extractie", str(doel)]) == 0
    nummers = [script.paginanummer(p.extract_text()) for p in PdfReader(doel).pages]
    assert nummers == [158, 159, 160, 161, 162]


def test_echte_tekstwijziging_geeft_exit_1(script, oud, tmp_path, capsys):
    gewijzigd = [*_OUD[:2], [_OUD[2][0], "Veld Omvang N1..5"], *_OUD[3:]]
    nieuw = _nieuw(tmp_path, gewijzigd)
    assert set(script.verschillen(oud, nieuw)) == {156}
    assert script.main([str(oud), str(nieuw)]) == 1
    uitvoer = capsys.readouterr().out
    assert "Pagina 156:" in uitvoer
    assert "+Veld Omvang N1..5" in uitvoer


def test_beknopte_extractie_verschilt_niet_van_zichzelf(script):
    assert script.verschillen(_PDF, _PDF) == {}
