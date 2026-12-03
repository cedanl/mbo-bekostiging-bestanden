"""GRONDSLAG-veldindeling positioneel getoetst tegen PvE 4.9.1 §17.5 (#127, #467).

Plus de recordtypes die PvE 4.9 toevoegt of hernoemt, voor RO en GRONDSLAG:
BGO (alias van AMO, #460), PVG (#461) en de SLR-teller ``AantalPVG`` (#462).

De fixture bevat per recordtype één regel in PvE-volgorde met een herkenbare
waarde per positie. Parsing is positioneel: een verkeerde veldvolgorde in
``grondslag_schema.toml`` zet waarden stil in de verkeerde kolom. De demo kan
dat niet aantonen (geen AMO, lege KZD-velden na ``Resultaat``).

Afwijking van het PvE, gedreven door de praktijk: VLP heeft in echte leveringen
een ``BRIN`` op positie 2 (zie de demo-levering). Deze fixture volgt die
praktijkvariant; de officiële VLP zonder BRIN staat, met een oracle rechtstreeks
uit §17.5, in ``tests/test_layoutvarianten.py`` (#236).

PvE 4.9.1 vervangt AMO door BGO (Beroepsgericht-onderdeel, dezelfde posities)
en voegt PVG (Praktijkverklaring) toe. Het schema kent die twee nog niet: dat
hangt aan #460 (BGO) en #461 (PVG). Tot dan staan ze als ``xfail(strict)`` in
``test_49_recordtypes_staan_op_pve_positie``; de AMO-fixture blijft de layout
van leveringen van vóór 4.9.
"""

from datetime import date
from pathlib import Path

import polars as pl
import pytest

from mbo_bekostiging_bestanden.decode import decode_frames, decode_grondslag
from mbo_bekostiging_bestanden.ingest import read_grondslag, read_ro
from mbo_bekostiging_bestanden.quality import tel_parseverlies

FIXTURE = Path("tests/fixtures/grondslag_pve/GRONDSLAG_IP_MBO_97XX_20251119_2025.csv")
_PGN = ("PseudoNummer", "900000001")
_BRIN = ("BRIN", "97XX")

# Veld → ruwe waarde, in PvE-volgorde (Recordsoort weggelaten).
VERWACHT: dict[str, list[tuple[str, str]]] = {
    "VLP": [
        ("BRIN", "97XX"),
        ("Studiejaar", "2025"),
        ("DatumAanmaak", "20251119"),
        ("BekostigingsType", "V"),
    ],
    "PER": [
        _PGN,
        ("Leeftijd1", "17"),
        ("Leeftijd2", "18"),
        ("Leeftijd3", "19"),
        ("Leeftijd4", "20"),
        ("Geslacht", "V"),
        ("Postcodecijfers", "1234"),
        ("DatumOverlijden", "20300101"),
        ("DatumVestigingNederland", "20100202"),
        ("DatumVertrekNederland", "20290303"),
        ("CodeGeboorteland", "6030"),
        ("CodeGeboortelandOuder1", "6031"),
        ("CodeGeboortelandOuder2", "6032"),
        ("CodeLandWaarnaarVertrokken", "6033"),
        ("Verblijfstitel", "01"),
        ("Nationaliteit1", "0001"),
        ("Nationaliteit2", "0002"),
    ],
    "ISG": [
        _PGN,
        _BRIN,
        ("Inschrijvingvolgnummer", "INS1"),
        ("DatumInschrijving", "20240801"),
        ("DatumUitschrijvingGepland", "20270731"),
        ("DatumUitschrijvingWerkelijk", "20250615"),
        ("RedenUitschrijving", "08"),
    ],
    "ISP": [
        _PGN,
        _BRIN,
        ("Inschrijvingvolgnummer", "INS1"),
        ("DatumBegin", "20240801"),
        ("DatumEind", "20250615"),
        ("Opleidingcode", "25655"),
        ("Niveau", "MBO-4"),
        ("Leertraject", "BOL"),
        ("LocatiecodeVSV", "VSV001"),
        ("IndicatieBekostigbaar", "1"),
        ("Onderwijsaanbieder", "101A001"),
        ("Onderwijslocatie", "101L001"),
        ("Leerroute", "VM"),
        ("Leerroutefase", "F1"),
    ],
    "ISE": [
        _PGN,
        _BRIN,
        ("Inschrijvingvolgnummer", "INS1"),
        ("DatumBeginExtraOndersteuning", "20240901"),
        ("DatumEindExtraOndersteuning", "20241231"),
    ],
    "BPV": [
        _PGN,
        _BRIN,
        ("Inschrijvingvolgnummer", "INS1"),
        ("Volgnummer", "BPV7"),
        ("Afsluitdatum", "20240820"),
        ("DatumBegin", "20240901"),
        ("DatumEindGepland", "20250131"),
        ("DatumEindWerkelijk", "20250130"),
        ("Omvang", "400"),
        ("LeerbedrijfID", "1234567"),
        ("Opleidingcode", "25655"),
        ("CodeKeuzedeel", "K0067"),
    ],
    "BII": [
        _PGN,
        _BRIN,
        ("Inschrijvingvolgnummer", "INS1"),
        ("Teldatum", "20241001"),
        ("DatumTijdBepalingBekostigingsgrondslagen", "20241121104229"),
        ("StatusBepalingBekostigingsstatus", "V"),
        ("Bekostigingsstatus", "J"),
        ("InschrijvingVoorCorrectiefactor", "J"),
        ("BBLBOLFactor", "1.00"),
        ("PrijsfactorMBO", "1.25"),
        ("AantalBekostigdeVerblijfsjarenMBO", "0"),
        ("Verblijfsjaarfactor", "0.00"),
        ("BijdrageInschrijvingAanDeelnemerswaarde", "1234.567890"),
    ],
    "DIP": [
        _PGN,
        _BRIN,
        ("Resultaatvolgnummer", "RVN-DIP"),
        ("Opleidingcode", "25655"),
        ("DatumResultaat", "20250615"),
        ("IndicatieBekostigbaar", "1"),
        ("Inschrijvingvolgnummer", "INS1"),
        ("Onderwijsaanbieder", "101A001"),
    ],
    "BID": [
        _PGN,
        _BRIN,
        ("Resultaatvolgnummer", "RVN-DIP"),
        ("Niveau", "MBO-4"),
        ("IndicatieSpecialistendiploma", "N"),
        ("NiveauHoogstBekostigdeDiploma", "MBO-3"),
        ("IndicatieHoogstBekostigdeDiplomaIsSpecialist", "N"),
        ("DatumTijdBepalingBekostigingsgrondslagen", "20251121104229"),
        ("StatusBepalingBekostigingsstatus", "D"),
        ("Bekostigingsstatus", "J"),
        ("BijdrageDiplomawaarde", "1"),
    ],
    "AMO": [
        _PGN,
        _BRIN,
        ("ResultaatvolgnummerDiploma", "RVN-DIP"),
        ("Resultaatvolgnummer", "RVN-AMO"),
        ("CodeAMvBOnderdeel", "C0004"),
        ("Certificaat", "1"),
        ("DatumResultaat", "20250310"),
        ("Inschrijvingvolgnummer", "INS1"),
        ("Onderwijsaanbieder", "101A001"),
    ],
    "GEO": [
        _PGN,
        _BRIN,
        ("ResultaatvolgnummerDiploma", "RVN-DIP"),
        ("Resultaatvolgnummer", "RVN-GEO"),
        ("CodeGeneriekExamenonderdeel", "3005"),
        ("Eindcijfer", "7"),
        ("VrijstellingGeneriekExamenonderdeel", "MBO"),
        ("CijferIE", "74"),
        ("VrijstellingIE", "HBO"),
        ("CijferCE", "51"),
        ("VrijstellingCE", "VWO"),
        ("DatumResultaat", "20250311"),
        ("Inschrijvingvolgnummer", "INS1"),
        ("Onderwijsaanbieder", "101A001"),
    ],
    "KZD": [
        _PGN,
        _BRIN,
        ("ResultaatvolgnummerDiploma", "RVN-DIP"),
        ("Resultaatvolgnummer", "RVN-KZD"),
        ("CodeKeuzedeel", "K0067"),
        ("Resultaat", "BEHAALD"),
        ("Certificaat", "1"),
        ("DatumResultaat", "20250312"),
        ("Inschrijvingvolgnummer", "INS1"),
        ("Onderwijsaanbieder", "101A001"),
    ],
}


# PvE 4.9.1 §17.5, in PvE-volgorde (Recordsoort weggelaten). Het PvE noemt het
# eerste PVG-veld "PVG 9 N V"; gezien lengte en positie is dat het PGN.
VERWACHT_49: dict[str, list[tuple[str, str]]] = {
    "BGO": [
        _PGN,
        _BRIN,
        ("ResultaatvolgnummerDiploma", "RVN-DIP"),
        ("Resultaatvolgnummer", "RVN-BGO"),
        ("CodeBeroepsgerichtOnderdeel", "C0004"),
        ("Certificaat", "1"),
        ("DatumResultaat", "20250310"),
        ("Inschrijvingvolgnummer", "INS1"),
        ("Onderwijsaanbieder", "101A001"),
    ],
    "PVG": [
        _PGN,
        _BRIN,
        ("Resultaatvolgnummer", "RVN-PVG"),
        ("Opleidingcode", "25655"),
        ("DatumResultaat", "20250313"),
        ("Inschrijvingvolgnummer", "INS1"),
        ("Onderwijsaanbieder", "101A001"),
    ],
}
_SCHEMA_49 = {"BGO": "#460", "PVG": "#461"}


@pytest.fixture(scope="module")
def ruw():
    return read_grondslag(FIXTURE)


@pytest.mark.parametrize("recordtype", sorted(VERWACHT))
def test_velden_staan_op_pve_positie(ruw, recordtype):
    rij = ruw[recordtype].row(0, named=True)
    for veld, waarde in VERWACHT[recordtype]:
        assert rij[veld] == waarde, f"{recordtype}.{veld}"


def _levering_49(pad: Path) -> Path:
    """De fixture als 4.9.1-levering: BGO op de plek van AMO, PVG vóór het SLR
    en het SLR met de twaalfde teller AantalPVG (#462)."""
    nieuw = {
        recordtype: ";".join([recordtype, *(waarde for _, waarde in velden)])
        for recordtype, velden in VERWACHT_49.items()
    }
    regels = []
    for regel in FIXTURE.read_text(encoding="utf-8").splitlines():
        if regel.startswith("AMO;"):
            regels.append(nieuw["BGO"])
        elif regel.startswith("SLR;"):
            regels += [nieuw["PVG"], "SLR;" + ";".join(["1"] * 12)]
        else:
            regels.append(regel)
    pad.write_text("\n".join(regels) + "\n", encoding="utf-8")
    return pad


@pytest.mark.parametrize(
    "recordtype",
    [
        pytest.param(
            recordtype,
            marks=pytest.mark.xfail(
                strict=True,
                raises=ValueError,
                reason=f"grondslag_schema.toml kent {recordtype} nog niet ({issue})",
            ),
        )
        for recordtype, issue in _SCHEMA_49.items()
    ],
)
def test_49_recordtypes_staan_op_pve_positie(tmp_path, recordtype):
    """Positioneel, los van de veldnamen die #460/#461 kiezen."""
    ruw = read_grondslag(_levering_49(tmp_path / FIXTURE.name))
    rij = ruw[recordtype].row(0)
    assert rij[1:] == tuple(waarde for _, waarde in VERWACHT_49[recordtype])


@pytest.mark.parametrize("recordtype", ["AMO", "KZD"])
def test_geen_ro_veld_opleidingcode_diploma(ruw, recordtype):
    """``OpleidingcodeDiploma`` bestaat alleen in RO (§15), niet in de afslag (§17)."""
    assert "OpleidingcodeDiploma" not in ruw[recordtype].columns


def test_pve_conform_bestand_zonder_parseverlies(ruw):
    assert tel_parseverlies(ruw, decode_grondslag(ruw)) == {}


@pytest.mark.parametrize(
    ("recordtype", "datum"), [("AMO", date(2025, 3, 10)), ("KZD", date(2025, 3, 12))]
)
def test_datum_resultaat_landt_in_eigen_kolom(ruw, recordtype, datum):
    """Referentiedatum voor de periodekoppeling (``_PERIODE_REFERENTIEDATUM``)."""
    assert decode_grondslag(ruw)[recordtype]["DatumResultaat"][0] == datum


def test_geo_cijfers_met_komma_worden_niet_null():
    """Zelfde klasse als #208 (RO-equivalent: #259): Eindcijfer/CijferIE/CijferCE
    zijn N1..2/N2..3-decimaal in het PvE, geen integer."""
    frames = {
        "GEO": pl.DataFrame(
            {"Eindcijfer": ["6,5"], "CijferIE": ["7,0"], "CijferCE": ["6,0"]}
        )
    }
    geo = decode_frames(frames, "grondslag")["GEO"]
    assert geo["Eindcijfer"].to_list() == [6.5]
    assert geo["CijferIE"].to_list() == [7.0]
    assert geo["CijferCE"].to_list() == [6.0]


# PvE 4.9.1: RO §15.5.8 en §15.5.11-12 (p. 192-199), GRONDSLAG §17.5 (p. 213-215).
FIXTURE_4_9 = {
    "ro": Path("tests/fixtures/pve_4_9/RO_97XX_20240801_20250731.csv"),
    "grondslag": Path("tests/fixtures/pve_4_9/GRONDSLAG_IP_MBO_97XX_20260301_2026.csv"),
}
_RO_PERSOON = [("Burgerservicenummer", "BSN1"), ("Onderwijsnummer", "ONR1")]
VERWACHT_4_9: dict[tuple[str, str], list[tuple[str, str]]] = {
    # BGO landt in het AMO-frame; 11 velden in RO, 10 in GRONDSLAG.
    ("ro", "AMO"): [
        *_RO_PERSOON,
        ("ResultaatvolgnummerDiploma", "RVN-DIP"),
        ("OpleidingcodeDiploma", "25655"),
        ("Resultaatvolgnummer", "RVN-BGO"),
        ("CodeAMvBOnderdeel", "C0004"),
        ("DatumResultaat", "20250310"),
        ("Certificaat", "J"),
        ("Inschrijvingvolgnummer", "INS1"),
        ("Onderwijsaanbieder", "101A001"),
    ],
    ("grondslag", "AMO"): [
        _PGN,
        _BRIN,
        ("ResultaatvolgnummerDiploma", "RVN-DIP"),
        ("Resultaatvolgnummer", "RVN-BGO"),
        ("CodeAMvBOnderdeel", "C0004"),
        ("Certificaat", "1"),
        ("DatumResultaat", "20250310"),
        ("Inschrijvingvolgnummer", "INS1"),
        ("Onderwijsaanbieder", "101A001"),
    ],
    ("ro", "PVG"): [
        *_RO_PERSOON,
        ("Resultaatvolgnummer", "RVN-PVG"),
        ("Opleidingcode", "25655"),
        ("DatumResultaat", "20250620"),
        ("Inschrijvingvolgnummer", "INS1"),
        ("Onderwijsaanbieder", "101A001"),
    ],
    # Het PvE noemt veld 2 "PVG"; bedoeld is het PGN (N9), net als bij de
    # andere GRONDSLAG-records.
    ("grondslag", "PVG"): [
        _PGN,
        _BRIN,
        ("Resultaatvolgnummer", "RVN-PVG"),
        ("Opleidingcode", "25655"),
        ("DatumResultaat", "20250620"),
        ("Inschrijvingvolgnummer", "INS1"),
        ("Onderwijsaanbieder", "101A001"),
    ],
}
_LEZER = {"ro": read_ro, "grondslag": read_grondslag}


@pytest.mark.parametrize(("schema", "recordtype"), sorted(VERWACHT_4_9))
def test_pve_4_9_velden_staan_op_pve_positie(schema, recordtype):
    frame = _LEZER[schema](FIXTURE_4_9[schema])[recordtype]
    verwacht = VERWACHT_4_9[schema, recordtype]
    assert frame.columns == ["Recordsoort", *(veld for veld, _ in verwacht)]
    rij = frame.row(0, named=True)
    for veld, waarde in verwacht:
        assert rij[veld] == waarde, f"{schema} {recordtype}.{veld}"


@pytest.mark.parametrize(("schema", "breedte"), [("ro", 11), ("grondslag", 10)])
def test_bgo_heeft_de_breedte_van_amo(schema, breedte):
    assert len(_LEZER[schema](FIXTURE_4_9[schema])["AMO"].columns) == breedte


@pytest.mark.parametrize(("schema", "positie"), [("ro", 11), ("grondslag", 13)])
def test_aantal_pvg_is_het_laatste_slr_veld(schema, positie):
    slr = _LEZER[schema](FIXTURE_4_9[schema])["SLR"]
    assert slr.columns.index("AantalPVG") == positie - 1
    assert len(slr.columns) == positie


@pytest.mark.parametrize("schema", sorted(FIXTURE_4_9))
def test_pve_4_9_bestand_zonder_parseverlies(schema):
    ruw = _LEZER[schema](FIXTURE_4_9[schema])
    assert tel_parseverlies(ruw, decode_frames(ruw, schema)) == {}
