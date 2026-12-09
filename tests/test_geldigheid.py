"""Tijdsgebonden geldigheid van waardedomeinen (#325).

PvE §16.6 geeft per waarde een geldigheidsperiode, bijv. ``BOL_DT`` t/m
31-07-2023. Een tijdloos domein accepteerde ``BOL_DT`` op elke datum. De
toets gebruikt de ``peildatum`` van het recordtype uit het schema, getypeerd
door decode (zelfde rijvolgorde als de ruwe frames).
"""

import json
from datetime import date

import polars as pl
import pytest

from mbo_bekostiging_bestanden.metadata import load_schema
from mbo_bekostiging_bestanden.pipeline import run_auto_pipeline
from mbo_bekostiging_bestanden.waardenlijsten import (
    controleer_waardedomeinen,
    waardedomein,
)


def _toets(veld: str, waarden: list[str], data: list[date | None]) -> dict:
    ruw = {"ISP": pl.DataFrame({veld: waarden})}
    getypeerd = {
        "ISP": pl.DataFrame({"DatumBegin": data}, schema={"DatumBegin": pl.Date})
    }
    return controleer_waardedomeinen(ruw, "ro", getypeerd).get("ISP", {})


@pytest.mark.parametrize(
    ("datum", "buiten"),
    [(date(2023, 7, 31), False), (date(2023, 8, 1), True), (date(2024, 8, 1), True)],
)
def test_bol_dt_is_geldig_tot_en_met_31_juli_2023(datum, buiten):
    afwijking = _toets("Leertraject", ["BOL_DT"], [datum])
    assert ("Leertraject" in afwijking) is buiten
    if buiten:
        assert afwijking["Leertraject"]["buiten_geldigheid"] == 1


def _toets_tbgi(veld: str, waarden: list[str], data: list[date | None]) -> dict:
    """Als ``_toets``, maar voor TBG-i: recordtype en peildatum ``Teldatum``."""
    ruw = {"Teldatum": pl.DataFrame({veld: waarden})}
    getypeerd = {
        "Teldatum": pl.DataFrame({"Teldatum": data}, schema={"Teldatum": pl.Date})
    }
    return controleer_waardedomeinen(ruw, "tbgi", getypeerd).get("Teldatum", {})


@pytest.mark.parametrize("waarde", ["LBD", "LBV"])
@pytest.mark.parametrize("toets", [_toets, _toets_tbgi], ids=["isp", "tbgi"])
@pytest.mark.parametrize(
    ("datum", "buiten"),
    [(date(2027, 7, 31), True), (date(2027, 8, 1), False), (date(2030, 8, 1), False)],
)
def test_lbd_en_lbv_zijn_geldig_vanaf_1_augustus_2027(toets, waarde, datum, buiten):
    """PvE 4.9.1 §10.1.5.2 (p. 85, #463): geldig bij inschrijvingen vanaf
    01-08-2027, zonder einddatum. Ervoor is het een geldigheidsmelding, geen
    domeinschending (#360)."""
    afwijking = toets("Leertraject", [waarde], [datum])
    assert ("Leertraject" in afwijking) is buiten
    if buiten:
        assert afwijking["Leertraject"] == {
            "aantal": 0,
            "ernst": "warning",
            "buiten_geldigheid": 1,
        }


def test_alleen_buiten_geldigheid_is_geen_domeinschending():
    """#360: de waarde zit in het domein; alleen het venster klopt niet. Dat is
    ook bij een error-domein hooguit een warning (historisch geldige waarde)."""
    afwijking = _toets("Leertraject", ["BOL_DT"], [date(2024, 8, 1)])
    assert afwijking["Leertraject"] == {
        "aantal": 0,
        "ernst": "warning",
        "buiten_geldigheid": 1,
    }


def test_echte_schending_naast_buiten_geldigheid_houdt_de_domeinernst():
    afwijking = _toets(
        "Leertraject", ["BOL_DT", "ONBEKEND"], [date(2024, 8, 1), date(2024, 8, 1)]
    )
    assert afwijking["Leertraject"] == {
        "aantal": 1,
        "ernst": "error",
        "buiten_geldigheid": 1,
    }


def test_leerroutefase_is_pas_geldig_vanaf_1_augustus_2020():
    afwijking = _toets(
        "Leerroutefase", ["VO", "MBO"], [date(2020, 7, 31), date(2020, 8, 1)]
    )
    assert afwijking["Leerroutefase"]["buiten_geldigheid"] == 1


def test_rij_zonder_peildatum_krijgt_geen_tijdstoets_maar_telt_wel():
    """Alle leertrajecten hebben in §16.6 een begindatum, dus beide tellen.
    Leertraject is verplicht (#354), dus lege waarde is een error."""
    afwijking = _toets("Leertraject", ["BOL_DT", "BOL", ""], [None, None, None])
    assert afwijking["Leertraject"] == {
        "aantal": 1,
        "ernst": "error",
        "leeg": 1,
        "zonder_peildatum": 2,
    }


def test_zonder_getypeerde_frames_geen_tijdstoets():
    ruw = {"ISP": pl.DataFrame({"Leertraject": ["BOL_DT"]})}
    assert controleer_waardedomeinen(ruw, "ro") == {}


def test_audit_bewijs_via_de_pipeline(tmp_path):
    """Audit F-04: ``BOL_DT`` met ``DatumBegin = 2024-08-01`` gaf ``{}``."""
    bron = tmp_path / "RO_99XX_20240801_20250731.csv"
    bron.write_text(
        "VLP|99XX|2024-08-01|2025-07-31|2025-08-01\n"
        "PER|BSN1||2001-05-17|V\n"
        "ISG|BSN1||1|2024-08-01|2026-07-31||\n"
        "ISP|BSN1||1|2024-08-01|25618|BOL_DT||J||101A741|100X974|||\n"
        "SLR|1|1|1|0|0|0|0|0|0\n",
        encoding="utf-8",
    )
    run_auto_pipeline(bron, tmp_path / "uit", fail_on_errors=False)
    rapport = json.loads((tmp_path / "uit" / "quality.json").read_text("utf-8"))
    assert rapport["domeinafwijkingen"]["ISP"]["Leertraject"]["buiten_geldigheid"] == 1
    # Geldigheid is geen domeinschending (#360): warning, geen error, en de
    # melding noemt geen "0 (...)".
    assert not any("buiten hun domein" in e for e in rapport["errors"])
    melding = next(w for w in rapport["warnings"] if "buiten hun domein" in w)
    assert "buiten hun geldigheid: 1" in melding
    assert "waarvan buiten" not in melding


@pytest.mark.parametrize("schema", ["ro", "grondslag", "tbgi"])
def test_tijdgebonden_domein_heeft_een_peildatum_in_het_schema(schema):
    for rt, spec in load_schema(schema).items():
        for veld, naam in spec.get("domeinen", {}).items():
            if waardedomein(naam).get("geldigheid"):
                assert spec.get("peildatum") in spec.get("date_fields", []), (rt, veld)


def test_alleen_waarden_uit_het_domein_hebben_een_periode():
    for naam in ("leertraject", "leerroutefase"):
        domein = waardedomein(naam)
        assert set(domein["geldigheid"]) <= set(domein["waarden"])


def test_leertraject_kent_lbd_en_lbv_vanaf_2027_zonder_einddatum():
    """PvE 4.9.1 §10.1.5.2 (#463). OVO en ODT krijgen géén einddatum: "alleen
    bij inschrijfdatum vóór 01-08-2027" is in het PvE een berichtcontrole
    (p. 82), geen datum in de waardenlijst."""
    domein = waardedomein("leertraject")
    for waarde in ("LBD", "LBV"):
        assert waarde in domein["waarden"]
        assert domein["geldigheid"][waarde] == {"vanaf": date(2027, 8, 1)}
    for waarde in ("OVO", "ODT"):
        assert "tot" not in domein["geldigheid"][waarde]
    assert domein["buiten_indicatorpopulatie"] == ["OVO", "ODT", "LBD", "LBV"]
