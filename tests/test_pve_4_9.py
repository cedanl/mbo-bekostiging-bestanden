"""Leveringen in de PvE 4.9-indeling (#460, #461, #462; onderdeel van #458).

PvE 4.9 noemt het recordtype AMO voortaan BGO (posities gelijk), voegt het
recordtype PVG (praktijkverklaring) toe en geeft het slotrecord een teller
``AantalPVG``. Een 4.8.3-levering moet blijven werken, en de uitvoernamen
(``AMO``-frame, ``fact_amo``) blijven gelijk.

De fixtures in ``tests/fixtures/pve_4_9/`` zijn synthetisch.
"""

import json
from pathlib import Path

import polars as pl
import pytest
from polars.testing import assert_frame_equal

from mbo_bekostiging_bestanden import identiteit, metadata
from mbo_bekostiging_bestanden.identiteit import (
    PERSOON_COLS,
    PERSOON_ID,
    Persoonsverwerking,
)
from mbo_bekostiging_bestanden.ingest import read_multi_record_csv
from mbo_bekostiging_bestanden.metadata import load_schema, recordtype_per_code
from mbo_bekostiging_bestanden.pipeline import run_auto_pipeline, run_star

MAP = Path("tests/fixtures/pve_4_9")
RO = MAP / "RO_97XX_20240801_20250731.csv"
GRONDSLAG = MAP / "GRONDSLAG_IP_MBO_97XX_20260301_2026.csv"
BRONNEN = {"ro": RO, "grondslag": GRONDSLAG}
# Recordsoort zoals PvE 4.8.3 hem noemt en zoals PvE 4.9 hem noemt.
AMO, BGO = "AMO", "BGO"


def _herschreven(bron: Path, doel: Path, oud: str, nieuw: str) -> Path:
    """Kopie van ``bron`` waarin elke regel met recordsoort ``oud`` ``nieuw`` heet."""
    regels = bron.read_text(encoding="utf-8").splitlines()
    doel.write_text(
        "\n".join(
            nieuw + r.removeprefix(oud) if r.startswith(f"{oud};") else r
            for r in regels
        )
        + "\n",
        encoding="utf-8",
    )
    return doel


@pytest.mark.parametrize("schema", sorted(BRONNEN))
def test_bgo_is_een_alias_van_amo(schema):
    assert recordtype_per_code(schema)[BGO] == AMO
    assert BGO not in load_schema(schema)


@pytest.mark.parametrize("schema", sorted(BRONNEN))
def test_bgo_en_amo_geven_hetzelfde_amo_frame(schema, tmp_path):
    bron = BRONNEN[schema]
    als_amo = _herschreven(bron, tmp_path / bron.name, BGO, AMO)

    met_bgo = read_multi_record_csv(bron, schema)
    met_amo = read_multi_record_csv(als_amo, schema)

    assert BGO not in met_bgo
    assert met_bgo[AMO]["Recordsoort"].to_list() == [AMO]
    assert_frame_equal(met_bgo[AMO], met_amo[AMO])


@pytest.mark.parametrize("schema", sorted(BRONNEN))
def test_gemengde_amo_en_bgo_regels_komen_in_een_frame(schema, tmp_path):
    bron = BRONNEN[schema]
    regels = bron.read_text(encoding="utf-8").splitlines()
    bgo = next(r for r in regels if r.startswith(f"{BGO};"))
    amo = AMO + bgo.removeprefix(BGO).replace("RVN-BGO", "RVN-AMO")
    regels.insert(regels.index(bgo) + 1, amo)
    gemengd = tmp_path / bron.name
    gemengd.write_text("\n".join(regels) + "\n", encoding="utf-8")

    frame = read_multi_record_csv(gemengd, schema)[AMO]

    assert frame["Resultaatvolgnummer"].to_list() == ["RVN-BGO", "RVN-AMO"]
    assert frame["Recordsoort"].unique().to_list() == [AMO]


def test_alias_die_botst_met_een_recordtype_is_een_fout(tmp_path, monkeypatch):
    """Eén code mag maar naar één recordtype wijzen."""
    schema = tmp_path / "botsing_schema.toml"
    schema.write_text(
        '[AMO]\nfields = ["Recordsoort"]\naliassen = ["KZD"]\n'
        '[KZD]\nfields = ["Recordsoort"]\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(metadata, "SCHEMA_DIR", tmp_path)
    with pytest.raises(ValueError, match="KZD"):
        metadata.recordtype_per_code.__wrapped__("botsing")


@pytest.mark.parametrize("schema", sorted(BRONNEN))
def test_slr_telt_de_pvg_regels(schema):
    frames = read_multi_record_csv(BRONNEN[schema], schema)
    assert frames["PVG"].height == 1
    assert frames["SLR"]["AantalPVG"].to_list() == ["1"]


# ---------------------------------------------------------------------------
# PVG naar 02-prepared, gepseudonimiseerd
# ---------------------------------------------------------------------------


@pytest.fixture
def zonder_salt(monkeypatch, tmp_path):
    monkeypatch.delenv("MBO_PSEUDONIMISERING_SALT", raising=False)
    monkeypatch.setattr(identiteit, "_DEMO_CONFIG", tmp_path / "bestaat_niet.toml")
    identiteit.laad_pseudonimisering_salt.cache_clear()
    yield
    identiteit.laad_pseudonimisering_salt.cache_clear()


@pytest.mark.parametrize("schema", sorted(BRONNEN))
def test_pvg_staat_gepseudonimiseerd_in_de_brondata(schema, tmp_path):
    doel = tmp_path / "prepared"
    run_auto_pipeline(BRONNEN[schema], doel)

    pvg = pl.read_parquet(doel / "PVG.parquet")
    assert pvg.height == 1
    assert PERSOON_ID in pvg.columns
    assert not set(PERSOON_COLS) & set(pvg.columns)
    ruwe_waarden = {"BSN1", "ONR1", "900000001"}
    assert not ruwe_waarden & {str(w) for kolom in pvg.iter_columns() for w in kolom}


@pytest.mark.parametrize("schema", sorted(BRONNEN))
def test_pvg_in_behoudmodus_houdt_de_identifiers(schema, tmp_path, zonder_salt):
    doel = tmp_path / "prepared"
    run_auto_pipeline(
        BRONNEN[schema],
        doel,
        persoonsverwerking=Persoonsverwerking.IDENTIFIERS_BEHOUDEN,
    )
    pvg = pl.read_parquet(doel / "PVG.parquet")
    assert set(PERSOON_COLS) & set(pvg.columns)


@pytest.mark.parametrize("schema", sorted(BRONNEN))
def test_pvg_zonder_salt_faalt_fail_closed(schema, tmp_path, zonder_salt):
    with pytest.raises(ValueError, match="MBO_PSEUDONIMISERING_SALT"):
        run_auto_pipeline(BRONNEN[schema], tmp_path / "prepared")


def test_grondslag_4_9_haalt_brondata_en_ster_zonder_kwaliteitsfout(tmp_path):
    """PVG heeft (nog) geen feit (#465): bewust, dus geen gat in de dekking."""
    prepared = tmp_path / "prepared"
    run_auto_pipeline(GRONDSLAG, prepared)
    brondata = json.loads((prepared / "quality.json").read_text(encoding="utf-8"))
    assert brondata["slr_status"] == "match"
    assert brondata["slr_details"]["PVG"] == {"verwacht": 1, "gelezen": 1}

    ster = run_star([prepared], tmp_path / "star")
    assert not any("PVG" in naam for naam in ster)
    rapport = json.loads((tmp_path / "star" / "quality.json").read_text("utf-8"))
    pvg = next(r for r in rapport["star"]["dekking"] if r["recordtype"] == "PVG")
    assert pvg["ernst"] is None
    assert pvg["verklaring"]
    amo = next(r for r in rapport["star"]["dekking"] if r["recordtype"] == AMO)
    assert amo["feit"] == "fact_amo"
    assert amo["bereikt"] == amo["ingelezen"] == 1


# ---------------------------------------------------------------------------
# Oude (AMO) en nieuwe (BGO) leveringen door elkaar (#475)
# ---------------------------------------------------------------------------


def _oude_levering(doel: Path) -> Path:
    """4.8.3-variant van de GRONDSLAG-fixture: AMO, geen PVG, SLR zonder ``AantalPVG``.

    Een ander studiejaar en andere sleutels, zodat hij naast de 4.9-levering
    een eigen levering is en geen dubbel van die levering.
    """
    regels = []
    for regel in GRONDSLAG.read_text(encoding="utf-8").splitlines():
        if regel.startswith("PVG;"):
            continue
        if regel.startswith("SLR;"):
            regel = regel.rsplit(";", 1)[0]
        regel = regel.replace("BGO;", "AMO;", 1) if regel.startswith("BGO;") else regel
        regels.append(regel.replace("INS1", "INS0").replace("RVN-", "OLD-"))
    doel.write_text("\n".join(regels) + "\n", encoding="utf-8")
    return doel


def test_gemengd_bestand_heeft_kloppende_sluitrecordtellers(tmp_path):
    """AMO- en BGO-regels tellen samen mee in ``AantalAMO`` (geen handwerk aan het SLR)."""
    regels = GRONDSLAG.read_text(encoding="utf-8").splitlines()
    bgo = next(r for r in regels if r.startswith(f"{BGO};"))
    regels.insert(regels.index(bgo) + 1, AMO + bgo.removeprefix(BGO))
    regels = [
        r.replace(";1;1;1;1;1;1;1;1;1;1;1;1", ";1;1;1;1;1;1;1;1;2;1;1;1")
        if r.startswith("SLR;")
        else r
        for r in regels
    ]
    gemengd = tmp_path / GRONDSLAG.name
    gemengd.write_text("\n".join(regels) + "\n", encoding="utf-8")
    slr = read_multi_record_csv(gemengd, "grondslag")["SLR"]
    assert slr["AantalAMO"].to_list() == ["2"]

    prepared = tmp_path / "prepared"
    run_auto_pipeline(gemengd, prepared)
    kwaliteit = json.loads((prepared / "quality.json").read_text(encoding="utf-8"))
    assert kwaliteit["slr_status"] == "match"
    assert kwaliteit["slr_details"][AMO] == {"verwacht": 2, "gelezen": 2}
    assert pl.read_parquet(prepared / "AMO.parquet").height == 2


def test_oude_en_nieuwe_levering_staan_samen_in_een_ster(tmp_path):
    (tmp_path / "bron_oud").mkdir()
    oud = _oude_levering(
        tmp_path / "bron_oud" / GRONDSLAG.name.replace("20260301_2026", "20250301_2025")
    )
    prepared_oud, prepared_nieuw = tmp_path / "oud", tmp_path / "nieuw"
    run_auto_pipeline(oud, prepared_oud)
    run_auto_pipeline(GRONDSLAG, prepared_nieuw)

    oud_kwaliteit = json.loads((prepared_oud / "quality.json").read_text("utf-8"))
    assert oud_kwaliteit["slr_status"] == "match"
    assert AMO in oud_kwaliteit["slr_details"]
    assert "PVG" not in oud_kwaliteit["slr_details"]

    ster = run_star([prepared_oud, prepared_nieuw], tmp_path / "star")
    fact_amo = ster["fact_amo"]
    assert fact_amo.height == 2
    # Ontwerpkeuze (docs/ontwerpkeuzes.md): de ingest normaliseert BGO naar AMO;
    # de oorspronkelijke recordsoort is na het stapelen niet meer te herkennen.
    assert "Recordsoort" not in fact_amo.columns or (
        fact_amo["Recordsoort"].unique().to_list() == [AMO]
    )


def test_onbekende_recordsoort_blijft_fail_closed(tmp_path):
    regels = GRONDSLAG.read_text(encoding="utf-8").splitlines()
    regels.insert(-1, "XYZ;900000001;97XX;RVN-XYZ")
    bestand = tmp_path / GRONDSLAG.name
    bestand.write_text("\n".join(regels) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="XYZ"):
        read_multi_record_csv(bestand, "grondslag")
