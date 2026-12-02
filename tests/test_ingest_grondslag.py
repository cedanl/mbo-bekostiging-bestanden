"""Tests voor GRONDSLAG IP MBO ingest (TDD)."""

from pathlib import Path

import pytest

from mbo_bekostiging_bestanden.ingest import read_grondslag

DEMO_H17 = Path("data/01-raw/demo/h17")
GRONDSLAG = DEMO_H17 / "GRONDSLAG_IP_MBO_27DV_20251119_2025.csv"


# ---------------------------------------------------------------------------
# Basis
# ---------------------------------------------------------------------------


def test_read_grondslag_file_not_found():
    with pytest.raises(FileNotFoundError):
        read_grondslag("bestaat_niet.csv")


# ---------------------------------------------------------------------------
# Verplichte recordtypes aanwezig
# ---------------------------------------------------------------------------


def test_read_grondslag_contains_required_recordtypes():
    result = read_grondslag(GRONDSLAG)
    required = {"VLP", "PER", "ISG", "ISP", "BPV", "DIP", "GEO", "KZD", "SLR"}
    missing = required - result.keys()
    assert not missing, f"Ontbrekende recordtypes: {missing}"


def test_read_grondslag_vlp_has_one_row():
    assert read_grondslag(GRONDSLAG)["VLP"].height == 1


def test_read_grondslag_slr_has_one_row():
    assert read_grondslag(GRONDSLAG)["SLR"].height == 1


# ---------------------------------------------------------------------------
# Kolomnamen
# ---------------------------------------------------------------------------


def test_read_grondslag_vlp_columns():
    result = read_grondslag(GRONDSLAG)
    assert result["VLP"].columns == [
        "Recordsoort",
        "BRIN",
        "Studiejaar",
        "DatumAanmaak",
        "BekostigingsType",
    ]


def test_read_grondslag_per_columns():
    result = read_grondslag(GRONDSLAG)
    assert result["PER"].columns[:8] == [
        "Recordsoort",
        "PseudoNummer",
        "Leeftijd1",
        "Leeftijd2",
        "Leeftijd3",
        "Leeftijd4",
        "Geslacht",
        "Postcodecijfers",
    ]


def test_read_grondslag_slr_has_grondslag_specific_fields():
    """GRONDSLAG SLR bevat AantalBII en AantalBID — anders dan RO SLR."""
    cols = read_grondslag(GRONDSLAG)["SLR"].columns
    assert "AantalBII" in cols
    assert "AantalBID" in cols


# ---------------------------------------------------------------------------
# Inhoud
# ---------------------------------------------------------------------------


def test_read_grondslag_vlp_brin():
    assert read_grondslag(GRONDSLAG)["VLP"]["BRIN"][0] == "27DV"


def test_read_grondslag_per_count():
    result = read_grondslag(GRONDSLAG)
    assert result["PER"].height == 10


def test_read_grondslag_per_geen_onbekend_kolommen():
    """Posities 19-21 (duplicaten) mogen niet als _onbekend in de output staan."""
    result = read_grondslag(GRONDSLAG)
    onbekend = [c for c in result["PER"].columns if "_onbekend" in c]
    assert not onbekend, f"Onbekende kolommen aanwezig: {onbekend}"


# ---------------------------------------------------------------------------
# SLR-teller AantalPVG (PvE 4.9, #462)
# ---------------------------------------------------------------------------


def _met_slr(doel: Path, extra: list[str]) -> Path:
    """Kopie van de demo met ``extra`` velden achter het slotrecord."""
    regels = [
        ";".join([regel.rstrip(";"), *extra]) if regel.startswith("SLR") else regel
        for regel in GRONDSLAG.read_text(encoding="utf-8").splitlines()
    ]
    pad = doel / GRONDSLAG.name
    pad.write_text("\n".join(regels) + "\n", encoding="utf-8")
    return pad


def test_read_grondslag_slr_zonder_aantal_pvg_pve_4_8_3():
    assert read_grondslag(GRONDSLAG)["SLR"]["AantalPVG"].to_list() == [""]


def test_read_grondslag_slr_met_aantal_pvg_pve_4_9(tmp_path):
    slr = read_grondslag(_met_slr(tmp_path, ["0"]))["SLR"]
    assert slr["AantalPVG"].to_list() == ["0"]


def test_read_grondslag_slr_veld_na_aantal_pvg_blijft_een_fout(tmp_path):
    with pytest.raises(ValueError, match="voorbij de schemabreedte"):
        read_grondslag(_met_slr(tmp_path, ["0", "7"]))
