"""Tests voor SLR-reconciliatie tri-state status."""

import polars as pl
import pytest

from mbo_bekostiging_bestanden.quality import (
    QualityReport,
    check_slr_reconciliation,
    slr_status_icoon,
)


def test_slr_status_is_tri_state():
    """SLR status moet tri-state zijn: match/mismatch/unknown."""
    report = QualityReport(levering="test", schema_type="ro")
    assert hasattr(report, "slr_status"), "QualityReport must have slr_status attribute"
    assert report.slr_status in ["match", "mismatch", "unknown"]


def test_missing_slr_returns_unknown_status():
    """Ontbrekende SLR record → status 'unknown'."""
    frames = {
        "VLP": pl.DataFrame({"Recordsoort": ["RO"]}),
        "PER": pl.DataFrame({"dummy": [1]}),
    }

    report = check_slr_reconciliation(frames, "test_levering")
    assert report.slr_status == "unknown"


def test_tbgi_levering_krijgt_not_applicable_geen_warning():
    """TBGI-i kent geen sluitrecord (PvE §16); de SLR-check hoort dus niet als
    warn te melden dat er geen SLR gevonden is (#261)."""
    frames = {"Inschrijving": pl.DataFrame({"dummy": [1]})}

    report = check_slr_reconciliation(frames, "tbgi_test", schema_naam="tbgi")

    assert report.slr_status == "not_applicable"
    assert report.warnings == []


def test_slr_mapping_includes_ise_bii_bid():
    """SLR mapping moet ISE, BII, BID bevatten."""
    frames = {
        "VLP": pl.DataFrame({"Recordsoort": ["VLP"]}),
        "SLR": pl.DataFrame(
            {
                "AantalBII": [100],
                "AantalBID": [50],
                "AantalISE": [20],
            }
        ),
        "BII": pl.DataFrame({"dummy": [1] * 100}),
        "BID": pl.DataFrame({"dummy": [1] * 50}),
        "ISE": pl.DataFrame({"dummy": [1] * 20}),
    }

    report = check_slr_reconciliation(frames, "grondslag_test")
    expected_types = {"BII", "BID", "ISE"}
    found_types = set(report.slr_checks.keys()) & expected_types
    assert len(found_types) >= 1, (
        f"SLR reconciliation should check BII/BID/ISE. Found: {found_types}"
    )


def test_slr_match_status_when_numbers_agree():
    """SLR match: expected == actual → status 'match'."""
    frames = {
        "VLP": pl.DataFrame({"Recordsoort": ["RO"]}),
        "SLR": pl.DataFrame(
            {
                "AantalPER": [10],
                "AantalISP": [20],
            }
        ),
        "PER": pl.DataFrame({"dummy": [1] * 10}),
        "ISP": pl.DataFrame({"dummy": [1] * 20}),
    }

    report = check_slr_reconciliation(frames, "ro_match")
    assert report.slr_status == "match", f"Expected 'match', got {report.slr_status}"


def test_slr_match_levert_geen_ok_waarschuwing():
    """Een geslaagde check zet 'SLR-reconciliatie: OK' niet in warnings.

    Regressie #81: de OK-melding verscheen óók in `warnings`, waardoor de UI
    naast de groene ✅-status een ⚠️-regel toonde. Warnings zijn gereserveerd
    voor problemen; `slr_status == "match"` is zelf al het signaal.
    """
    frames = {
        "VLP": pl.DataFrame({"Recordsoort": ["RO"]}),
        "SLR": pl.DataFrame(
            {
                "AantalPER": [10],
                "AantalISP": [20],
            }
        ),
        "PER": pl.DataFrame({"dummy": [1] * 10}),
        "ISP": pl.DataFrame({"dummy": [1] * 20}),
    }

    report = check_slr_reconciliation(frames, "ro_match")
    assert report.slr_status == "match"
    assert "SLR-reconciliatie: OK" not in report.warnings


def test_slr_mismatch_status():
    """SLR mismatch: expected != actual → status 'mismatch'."""
    frames = {
        "VLP": pl.DataFrame({"Recordsoort": ["RO"]}),
        "SLR": pl.DataFrame(
            {
                "AantalPER": [100],
                "AantalISP": [50],
            }
        ),
        "PER": pl.DataFrame({"dummy": [1] * 10}),
        "ISP": pl.DataFrame({"dummy": [1] * 50}),
    }

    report = check_slr_reconciliation(frames, "ro_mismatch")
    assert report.slr_status == "mismatch", (
        f"Expected 'mismatch', got {report.slr_status}"
    )
    # Een onvolledige levering mag niet als waarschuwing door de poort (#413).
    assert any("SLR-mismatch" in e and "PER" in e for e in report.errors)
    assert not any("SLR-mismatch" in w for w in report.warnings)


def test_slr_status_icoon_dekt_tri_state():
    """slr_status → icoon; onbekende/ontbrekende status valt veilig terug op ⚠️."""
    assert slr_status_icoon("match") == "✅"
    assert slr_status_icoon("mismatch") == "❌"
    assert slr_status_icoon("unknown") == "⚠️"
    assert slr_status_icoon("not_applicable") == "ℹ️"


def test_slr_status_icoon_valt_veilig_terug():
    """None of onbekende waarde mag nooit crashen en toont ⚠️."""
    assert slr_status_icoon(None) == "⚠️"
    assert slr_status_icoon("niet-bestaand") == "⚠️"


def test_grondslag_bestand_krijgt_schema_type_grondslag():
    """GRONDSLAG-files mogen niet als 'ro' gelabeld worden.

    Regressie: de oude check zocht "GRONDSLAG" in ``VLP.Recordsoort``, maar die
    kolom bevat altijd "VLP".  Het onderscheid zit in de aanwezigheid van
    GRONDSLAG-only recordtypes (BII/BID).
    """
    frames = {
        "VLP": pl.DataFrame({"Recordsoort": ["VLP"], "Bekostiging": ["V"]}),
        "SLR": pl.DataFrame({"AantalBII": [1]}),
        "BII": pl.DataFrame({"dummy": [1]}),
    }

    report = check_slr_reconciliation(frames, "grondslag_test")

    assert report.schema_type == "grondslag", (
        f"Expected 'grondslag', got {report.schema_type!r}"
    )


def test_ro_bestand_krijgt_schema_type_ro():
    """RO-files zonder GRONDSLAG-only records worden 'ro'."""
    frames = {
        "VLP": pl.DataFrame({"Recordsoort": ["VLP"]}),
        "SLR": pl.DataFrame({"AantalPER": [1]}),
        "PER": pl.DataFrame({"dummy": [1]}),
    }

    report = check_slr_reconciliation(frames, "ro_test")

    assert report.schema_type == "ro"


def _met_pvg(aantal_pvg: int | None, pvg_regels: int) -> dict[str, pl.DataFrame]:
    """Een 4.9-levering (met ``AantalPVG``) of, bij ``None``, een 4.8.3-levering."""
    return {
        "SLR": pl.DataFrame(
            {"AantalPER": [1], "AantalPVG": [aantal_pvg]},
            schema={"AantalPER": pl.Int64, "AantalPVG": pl.Int64},
        ),
        "PER": pl.DataFrame({"dummy": [1]}),
        **({"PVG": pl.DataFrame({"dummy": [1] * pvg_regels})} if pvg_regels else {}),
    }


@pytest.mark.parametrize("schema", ["ro", "grondslag"])
def test_afwijkend_aantal_pvg_is_een_mismatch(schema):
    """PvE 4.9 (#462): AantalPVG is een controletotaal zoals de andere tellers."""
    report = check_slr_reconciliation(_met_pvg(2, 1), "pvg", schema_naam=schema)
    assert report.slr_status == "mismatch"
    assert report.slr_checks["PVG"] == {"verwacht": 2, "gelezen": 1}
    assert any("PVG: verwacht 2, gelezen 1" in e for e in report.errors)


@pytest.mark.parametrize("schema", ["ro", "grondslag"])
def test_kloppend_aantal_pvg_is_een_match(schema):
    report = check_slr_reconciliation(_met_pvg(1, 1), "pvg", schema_naam=schema)
    assert report.slr_status == "match"
    assert report.slr_checks["PVG"] == {"verwacht": 1, "gelezen": 1}


@pytest.mark.parametrize("schema", ["ro", "grondslag"])
def test_ontbrekend_aantal_pvg_geeft_geen_melding(schema):
    """Een 4.8.3-levering heeft het veld niet: niets te reconciliëren."""
    report = check_slr_reconciliation(_met_pvg(None, 0), "pvg", schema_naam=schema)
    assert report.slr_status == "match"
    assert "PVG" not in report.slr_checks
    assert report.errors == []
