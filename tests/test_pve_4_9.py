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
