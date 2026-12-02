"""Tests voor RO-ingest (TDD).

Tests zijn opzettelijk in dit volgorde geschreven:
1. Structuur (verwachte recordtypes aanwezig)
2. Inhoud (kolomtelling, waarden)
3. Robuustheid (separator-varianten, omgekeerde volgorde)
"""

from pathlib import Path

import pytest

from mbo_bekostiging_bestanden.ingest import read_ro

DEMO_H15 = Path("data/01-raw/demo/h15")
RO_27DV = DEMO_H15 / "RO_27DV_20240731_20260324.csv"  # separator |
RO_25LX = DEMO_H15 / "RO_25LX_20250101_20251231.csv"  # separator ;
RO_21CY = DEMO_H15 / "RO_21CY_20250730_20250731.csv"  # separator ;, VLP als laatste


# ---------------------------------------------------------------------------
# Structuur
# ---------------------------------------------------------------------------


def test_read_ro_file_not_found():
    with pytest.raises(FileNotFoundError):
        read_ro("bestaat_niet.csv")


def test_read_ro_contains_required_recordtypes():
    # ISE en AMO zijn optioneel; demo-bestanden zijn subsets.
    result = read_ro(RO_27DV)
    required = {"VLP", "PER", "ISG", "ISP", "BPV", "DIP", "GEO", "KZD", "SLR"}
    missing = required - result.keys()
    assert not missing, f"Ontbrekende recordtypes: {missing}"


def test_read_ro_vlp_has_one_row():
    for path in [RO_27DV, RO_25LX, RO_21CY]:
        result = read_ro(path)
        assert result["VLP"].height == 1, f"VLP moet 1 rij hebben in {path.name}"


def test_read_ro_slr_has_one_row():
    for path in [RO_27DV, RO_25LX, RO_21CY]:
        result = read_ro(path)
        assert result["SLR"].height == 1, f"SLR moet 1 rij hebben in {path.name}"


# ---------------------------------------------------------------------------
# Inhoud
# ---------------------------------------------------------------------------


def test_read_ro_vlp_brin_pipe():
    assert read_ro(RO_27DV)["VLP"]["BRIN"][0] == "27DV"


def test_read_ro_vlp_brin_semicolon():
    assert read_ro(RO_25LX)["VLP"]["BRIN"][0] == "25LX"


def test_read_ro_slr_counts_zijn_geldige_integers():
    """SLR-telwaarden zijn strings bij ingest; decode cast ze naar Int64.
    Hier controleren we dat de ruwe strings parseerbaar zijn als integer.
    """
    result = read_ro(RO_27DV)
    slr = result["SLR"].row(0, named=True)
    for col in ["AantalPER", "AantalISG", "AantalISP", "AantalBPV", "AantalDIP"]:
        assert slr[col].strip().isdigit(), (
            f"{col} is geen geldige integer-string: {slr[col]!r}"
        )


# ---------------------------------------------------------------------------
# Robuustheid
# ---------------------------------------------------------------------------


def test_read_ro_inverted_file_structure():
    """21CY heeft VLP als laatste en SLR als eerste — volgorde mag niet uitmaken."""
    result = read_ro(RO_21CY)
    assert result["VLP"]["BRIN"][0] == "21CY"
    assert result["SLR"].height == 1


def test_read_ro_all_demo_files_parse():
    for path in [RO_27DV, RO_25LX, RO_21CY]:
        result = read_ro(path)
        assert len(result) > 0, f"Geen records ingelezen uit {path.name}"


def test_read_ro_no_extra_columns_from_padding():
    """Paddingrijen (lege trailing velden) mogen de kolomtelling niet opblazen."""
    result = read_ro(RO_25LX)
    assert result["VLP"].width == 5
    assert result["ISG"].width == 8


# ---------------------------------------------------------------------------
# SLR-teller AantalPVG (PvE 4.9, #462)
# ---------------------------------------------------------------------------


def _met_slr(path: Path, doel: Path, extra: list[str]) -> Path:
    """Kopie van ``path`` met ``extra`` velden achter het slotrecord."""
    sep = "|" if "|" in path.read_text(encoding="utf-8").splitlines()[0] else ";"
    regels = [
        sep.join([regel.rstrip(sep), *extra]) if regel.startswith("SLR") else regel
        for regel in path.read_text(encoding="utf-8").splitlines()
    ]
    doel.write_text("\n".join(regels) + "\n", encoding="utf-8")
    return doel


def test_read_ro_slr_zonder_aantal_pvg_pve_4_8_3():
    assert read_ro(RO_25LX)["SLR"]["AantalPVG"].to_list() == [""]


def test_read_ro_slr_met_aantal_pvg_pve_4_9(tmp_path):
    bron = _met_slr(RO_25LX, tmp_path / RO_25LX.name, ["0"])
    assert read_ro(bron)["SLR"]["AantalPVG"].to_list() == ["0"]


def test_read_ro_slr_veld_na_aantal_pvg_blijft_een_fout(tmp_path):
    bron = _met_slr(RO_25LX, tmp_path / RO_25LX.name, ["0", "7"])
    with pytest.raises(ValueError, match="voorbij de schemabreedte"):
        read_ro(bron)
