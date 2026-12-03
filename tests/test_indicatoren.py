"""Tests voor indicatoren.py (normen, oordeel, populatie, entree)."""

from datetime import date

import polars as pl

from mbo_bekostiging_bestanden.indicatoren import (
    _MIN_NOEMER,
    _bepaal_oordeel,
    _laad_normen,
    bereken_oordeel,
    entree_indicatoren,
    entree_totaal,
    indicator_voldoet,
    ingeschreven_na_peildatum,
    norm_voor,
    populatie_regele_filter,
    rendement,
)

# ---------------------------------------------------------------------------
# Normen
# ---------------------------------------------------------------------------


def test_normen_tabel_1_voldoende_jr():
    """Normen voor voldoende: JR 67/68/68 op niveau 2/3/4."""
    assert norm_voor("jr", 2, "voldoende") == 67
    assert norm_voor("jr", 3, "voldoende") == 68
    assert norm_voor("jr", 4, "voldoende") == 68


def test_normen_tabel_1_voldoende_dr_sr():
    assert norm_voor("dr", 2, "voldoende") == 61
    assert norm_voor("dr", 3, "voldoende") == 70
    assert norm_voor("dr", 4, "voldoende") == 70
    assert norm_voor("sr", 2, "voldoende") == 79
    assert norm_voor("sr", 3, "voldoende") == 82
    assert norm_voor("sr", 4, "voldoende") == 82


def test_normen_tabel_2_hoog_jr_dr():
    """Normen voor hoog: JR 82/85/85, DR 79/89/89. SR heeft geen hoge norm."""
    assert norm_voor("jr", 2, "hoog") == 82
    assert norm_voor("jr", 3, "hoog") == 85
    assert norm_voor("jr", 4, "hoog") == 85
    assert norm_voor("dr", 2, "hoog") == 79
    assert norm_voor("dr", 3, "hoog") == 89
    assert norm_voor("dr", 4, "hoog") == 89
    assert norm_voor("sr", 2, "hoog") is None


def test_norm_voor_onbekend_geeft_none():
    assert norm_voor("jr", 1, "voldoende") is None
    assert norm_voor("zz", 2, "voldoende") is None
    assert norm_voor("jr", 2, "onzin") is None


def test_laad_normen_bevat_drie_indicatoren():
    normen = _laad_normen()
    assert set(normen.keys()) == {
        "jaarresultaat",
        "diplomaresultaat",
        "startersresultaat",
    }


# ---------------------------------------------------------------------------
# indicator_voldoet
# ---------------------------------------------------------------------------


def test_indicator_voldoet_true():
    assert indicator_voldoet(70.0, 15, 68) is True


def test_indicator_voldoet_false():
    assert indicator_voldoet(50.0, 15, 68) is False


def test_indicator_voldoet_grens():
    assert indicator_voldoet(68.0, 15, 68) is True


def test_indicator_voldoet_geen_noemer():
    assert indicator_voldoet(70.0, None, 68) is None


def test_indicator_voldoet_te_kleine_noemer():
    assert indicator_voldoet(90.0, _MIN_NOEMER - 1, 68) is None


def test_indicator_voldoet_geen_norm():
    assert indicator_voldoet(70.0, 15, None) is None


def test_indicator_voldoet_uiterste_waarde_excluded():
    assert indicator_voldoet(100.0, 15, 68, mag_niet_uiterste=True) is None
    assert indicator_voldoet(0.0, 15, 68, mag_niet_uiterste=True) is None
    assert indicator_voldoet(100.0, 15, 68, mag_niet_uiterste=False) is True


# ---------------------------------------------------------------------------
# bereken_oordeel – tabel 3
# ---------------------------------------------------------------------------

_IND = dict[str, float | int | None]
_JR_VOLD: _IND = {"waarde": 75.0, "noemer": 15}
_DR_VOLD: _IND = {"waarde": 80.0, "noemer": 15}
_SR_VOLD: _IND = {"waarde": 85.0, "noemer": 15}
_JR_LAAG: _IND = {"waarde": 40.0, "noemer": 15}
_DR_LAAG: _IND = {"waarde": 40.0, "noemer": 15}
_SR_LAAG: _IND = {"waarde": 40.0, "noemer": 15}
_JR_HOOG: _IND = {"waarde": 90.0, "noemer": 15}
_DR_HOOG: _IND = {"waarde": 95.0, "noemer": 15}


def test_oordeel_hoog():
    """Alle drie voldoende én JR ≥ hoge norm → hoog."""
    oordeel, _, _ = bereken_oordeel(_JR_HOOG, _DR_HOOG, _SR_VOLD, niveau=3)
    assert oordeel == "hoog"


def test_oordeel_hoog_via_dr_alleen():
    """JR voldoet niet aan hoge norm, DR wel → nog steeds hoog."""
    oordeel, _, _ = bereken_oordeel(_JR_VOLD, _DR_HOOG, _SR_VOLD, niveau=3)
    assert oordeel == "hoog"


def test_oordeel_voldoende_alle_drie_maar_geen_hoog():
    """Alle drie voldoende maar JR en DR beide onder hoge norm → voldoende."""
    oordeel, _, _ = bereken_oordeel(_JR_VOLD, _DR_VOLD, _SR_VOLD, niveau=3)
    assert oordeel == "voldoende"


def test_oordeel_voldoende_twee_van_drie():
    oordeel, _, _ = bereken_oordeel(_JR_VOLD, _DR_LAAG, _SR_VOLD, niveau=3)
    assert oordeel == "voldoende"


def test_oordeel_onvoldoende_een_van_drie():
    oordeel, _, _ = bereken_oordeel(_JR_VOLD, _DR_LAAG, _SR_LAAG, niveau=3)
    assert oordeel == "onvoldoende"


def test_oordeel_onvoldoende_geen_van_drie():
    oordeel, _, _ = bereken_oordeel(_JR_LAAG, _DR_LAAG, _SR_LAAG, niveau=3)
    assert oordeel == "onvoldoende"


def test_oordeel_norm_is_niveau_afhankelijk():
    """Niveau 2: JR 67 voldoet aan de norm; op niveau 4 niet."""
    jr: _IND = {"waarde": 67.0, "noemer": 15}
    dr: _IND = {"waarde": 70.0, "noemer": 15}
    sr: _IND = {"waarde": 80.0, "noemer": 15}
    oordeel_2, _, _ = bereken_oordeel(jr, dr, sr, niveau=2)
    oordeel_4, _, _ = bereken_oordeel(jr, dr, sr, niveau=4)
    assert oordeel_2 == "voldoende"
    assert oordeel_4 == "onvoldoende"


# ---------------------------------------------------------------------------
# bereken_oordeel – ontbrekende indicatoren (§3.5)
# ---------------------------------------------------------------------------


def test_oordeel_een_indicator_ontbreekt_zelfde_richting():
    """SR ontbreekt, JR en DR beide voldoende → voldoende."""
    oordeel, statuses, _ = bereken_oordeel(_JR_VOLD, _DR_VOLD, None, niveau=3)
    assert oordeel == "voldoende"
    assert statuses[2] is None


def test_oordeel_een_indicator_ontbreekt_verschillende_richting():
    """SR ontbreekt, JR voldoende en DR onvoldoende → niet te bepalen."""
    oordeel, _, _ = bereken_oordeel(_JR_VOLD, _DR_LAAG, None, niveau=3)
    assert oordeel == "niet_te_bepalen"


def test_oordeel_een_indicator_ontbreekt_beide_onvoldoende():
    oordeel, _, _ = bereken_oordeel(_JR_LAAG, _DR_LAAG, None, niveau=3)
    assert oordeel == "onvoldoende"


def test_oordeel_twee_indicatoren_ontbreken():
    """SR en DR ontbreken → geen berekend oordeel mogelijk."""
    oordeel, _, _ = bereken_oordeel(_JR_VOLD, None, None, niveau=3)
    assert oordeel == "niet_te_bepalen"


def test_oordeel_alle_indicatoren_ontbreken():
    oordeel, statuses, _ = bereken_oordeel(None, None, None, niveau=3)
    assert oordeel == "niet_te_bepalen"
    assert statuses == [None, None, None]


def test_oordeel_te_kleine_noemer_niet_te_bepalen():
    """Kleine noemer per indicator → status None → geen oordeel.

    DR heeft een te kleine noemer (onbeoordeelbaar); JR en SR wijzen
    dezelfde richting uit → voldoende.  Wijzen ze tegenovergesteld, dan
    is er geen oordeel.
    """
    klein: _IND = {"waarde": 80.0, "noemer": _MIN_NOEMER - 1}
    oordeel, statuses, _ = bereken_oordeel(_JR_VOLD, klein, _SR_VOLD, niveau=3)
    assert statuses[1] is None
    assert oordeel == "voldoende"

    oordeel_tegen, _, _ = bereken_oordeel(_JR_VOLD, klein, _SR_LAAG, niveau=3)
    assert oordeel_tegen == "niet_te_bepalen"


def test_oordeel_alle_indicatoren_te_kleine_noemer():
    """Alle noemers te klein → volledig onbeoordeelbaar."""
    klein: _IND = {"waarde": 80.0, "noemer": _MIN_NOEMER - 1}
    oordeel, statuses, _ = bereken_oordeel(klein, klein, klein, niveau=3)
    assert oordeel == "niet_te_bepalen"
    assert statuses == [None, None, None]


# ---------------------------------------------------------------------------
# _bepaal_oordeel – directe status-input
# ---------------------------------------------------------------------------


def test_bepaal_oordeel_geen_ontbrekend_twee_voldoen():
    assert _bepaal_oordeel([True, False, True]) == "voldoende"


def test_bepaal_oordeel_geen_ontbrekend_een_voldoet():
    assert _bepaal_oordeel([True, False, False]) == "onvoldoende"


def test_bepaal_oordeel_geen_ontbrekend_geen_voldoet():
    assert _bepaal_oordeel([False, False, False]) == "onvoldoende"


def test_bepaal_oordeel_een_ontbreekt_gelijk():
    assert _bepaal_oordeel([True, None, True]) == "voldoende"
    assert _bepaal_oordeel([False, None, False]) == "onvoldoende"


def test_bepaal_oordeel_een_ontbreekt_ongelijk():
    assert _bepaal_oordeel([True, None, False]) == "niet_te_bepalen"


def test_bepaal_oordeel_twee_ontbreken():
    assert _bepaal_oordeel([True, None, None]) == "niet_te_bepalen"


# ---------------------------------------------------------------------------
# populatie_regele_filter
# ---------------------------------------------------------------------------


def _inschrijvingen_met_leerweg_niveau():
    """Alleen codes uit ``domein.leertraject`` (#286: eerder verzonnen OV/OD)."""
    return pl.DataFrame(
        {
            "Leertraject": ["OVO", "ODT", "EX", "BOL", "BBL", "BOL_DT", "LBD", "LBV"],
            "Niveau": [
                "MBO-2",
                "MBO-4",
                "MBO-3",
                "MBO-2",
                "MBO-3",
                "MBO-4",
                "MBO-2",
                "MBO-3",
            ],
        }
    )


def test_populatie_filter_verwijdert_ovo_en_odt():
    """Bijlage 3: OVO en ODT vallen buiten de indicatorpopulatie; EX niet.
    LBD en LBV (PvE 4.9.1) tellen mee tot het besluit in #464 anders bepaalt."""
    result = populatie_regele_filter(_inschrijvingen_met_leerweg_niveau())
    assert result["Leertraject"].to_list() == [
        "EX",
        "BOL",
        "BBL",
        "BOL_DT",
        "LBD",
        "LBV",
    ]


def test_uitgesloten_leertrajecten_bestaan_in_het_waardedomein():
    from mbo_bekostiging_bestanden.waardenlijsten import (
        leertrajecten_buiten_indicatorpopulatie,
        waardedomein,
    )

    uitgesloten = leertrajecten_buiten_indicatorpopulatie()
    assert uitgesloten
    assert set(uitgesloten) <= set(waardedomein("leertraject")["waarden"])


def test_populatie_filter_verwijdert_niveau_1():
    df = pl.DataFrame(
        {
            "Leertraject": ["BOL", "BOL", "BOL"],
            "Niveau": ["MBO-1", "MBO-2", "MBO-4"],
        }
    )
    result = populatie_regele_filter(df)
    assert result["Niveau"].to_list() == ["MBO-2", "MBO-4"]


def test_populatie_filter_min_niveau():
    df = pl.DataFrame(
        {
            "Leertraject": ["BOL", "BOL", "BOL"],
            "Niveau": ["MBO-3", "MBO-4", "MBO-2"],
        }
    )
    result = populatie_regele_filter(df, min_niveau=3)
    assert result["Niveau"].to_list() == ["MBO-3", "MBO-4"]


def test_populatie_filter_ontbrekende_kolommen_geen_crash():
    df = pl.DataFrame({"_persoon_id": ["P1"]})
    result = populatie_regele_filter(df)
    assert result.height == 1


def test_populatie_filter_leerweg_case_insensitief():
    df = pl.DataFrame(
        {
            "Leertraject": ["bol", "ovo"],
            "Niveau": ["MBO-2", "MBO-2"],
        }
    )
    result = populatie_regele_filter(df)
    assert result["Leertraject"].to_list() == ["bol"]


# ---------------------------------------------------------------------------
# entree_indicatoren
# ---------------------------------------------------------------------------


def _entree_inschrijvingen():
    """Vier entree-uitstromers in de vier categorieën, één die in Entree
    blijft (buiten de populatie) en één niveau-2-rij (schooljaar-grain, #306)."""
    return pl.DataFrame(
        {
            "Niveau": ["MBO-1"] * 5 + ["MBO-2"],
            "_entree_noemer": [True, True, True, True, False, False],
            "_entree_doorstroom": [True, True, False, False, False, False],
            "_entree_uitstroom": [False, False, True, True, False, False],
            "_gediplomeerd_in_jaar": [True, False, True, False, True, False],
        }
    )


def test_entree_indicatoren_vier_categorieen():
    result = entree_indicatoren(_entree_inschrijvingen())
    assert result.height == 4
    cats = dict(
        zip(
            result["Categorie"].to_list(),
            result["Aantal"].to_list(),
            strict=True,
        )
    )
    assert cats == {
        "Doorstroom met diploma": 1,
        "Doorstroom zonder diploma": 1,
        "Uitstroom met diploma": 1,
        "Uitstroom zonder diploma": 1,
    }


def test_entree_indicatoren_aandelen_tellen_op_100():
    result = entree_indicatoren(_entree_inschrijvingen())
    assert result["Aandeel (%)"].round().sum() == 100


def test_entree_totaal():
    assert entree_totaal(_entree_inschrijvingen()) == 4


def test_entree_indicatoren_zonder_populatie_is_leeg():
    df = pl.DataFrame(
        {
            "Niveau": ["MBO-1", "MBO-3"],
            "_entree_noemer": [False, False],
            "_entree_doorstroom": [False, False],
            "_entree_uitstroom": [False, False],
            "_gediplomeerd_in_jaar": [False, False],
        }
    )
    assert entree_indicatoren(df).is_empty()


def test_entree_indicatoren_ontbrekende_kolommen():
    df = pl.DataFrame({"Niveau": ["MBO-1"]})
    result = entree_indicatoren(df)
    assert set(result.columns) == {"Categorie", "Aantal", "Aandeel (%)"}
    assert result.is_empty()


def test_entree_die_in_entree_blijft_telt_niet_mee():
    """Buiten de populatie (``_entree_noemer`` = False), ook met diploma."""
    result = entree_indicatoren(_entree_inschrijvingen())
    assert result["Aantal"].sum() == 4


def test_normen_en_populatie_in_demo_tabellen(demo_tabellen):
    df = demo_tabellen["inschrijvingen"]
    populatie = populatie_regele_filter(df)
    assert "OVO" not in populatie["Leertraject"].to_list()
    assert "MBO-1" not in populatie["Niveau"].to_list()

    entree = entree_indicatoren(df)
    if not entree.is_empty():
        assert set(entree["Categorie"].to_list()) <= {
            "Doorstroom met diploma",
            "Doorstroom zonder diploma",
            "Uitstroom met diploma",
            "Uitstroom zonder diploma",
        }


# ---------------------------------------------------------------------------
# Rendement op schooljaar-grain (#136)
# ---------------------------------------------------------------------------


def _jaren(*rijen: tuple[int, str, str, bool, bool, bool, bool]) -> pl.DataFrame:
    """(Schooljaar, Niveau, Leertraject, jr_noemer, jr_teller, dr_noemer, dr_teller)."""
    kolommen = ["Schooljaar", "Niveau", "Leertraject"]
    vlaggen = ["_jr_noemer", "_jr_teller", "_dr_noemer", "_dr_teller"]
    return pl.DataFrame([dict(zip(kolommen + vlaggen, r, strict=True)) for r in rijen])


def test_rendement_jr_per_schooljaar_en_niveau():
    jaren = _jaren(
        (2024, "MBO-2", "BOL", True, True, False, False),
        (2024, "MBO-2", "BBL", True, False, False, False),
        (2024, "MBO-2", "OVO", True, True, False, False),  # buiten populatie
        (2024, "MBO-1", "BOL", True, True, False, False),  # niveau 1
        (2024, "MBO-3", "BOL", False, False, True, True),  # geen JR-noemer
    )
    uit = rendement(jaren, "jr")
    assert uit.select("Schooljaar", "Niveau", "Noemer", "Teller").rows() == [
        (2024, "MBO-2", 2, 1)
    ]
    rij = uit.row(0, named=True)
    assert rij["Percentage"] == 50.0
    assert rij["Norm voldoende"] == norm_voor("jr", 2, "voldoende")
    assert rij["Norm hoog"] == norm_voor("jr", 2, "hoog")
    assert rij["Voldoet"] is False


def test_rendement_dr_gebruikt_dr_vlaggen():
    jaren = _jaren(
        (2023, "MBO-3", "BOL", False, False, True, True),
        (2023, "MBO-3", "BOL", False, False, True, False),
    )
    assert rendement(jaren, "dr").select("Noemer", "Teller", "Percentage").rows() == [
        (2, 1, 50.0)
    ]


def test_rendement_zonder_noemer_is_leeg():
    jaren = _jaren((2024, "MBO-2", "BOL", False, False, False, False))
    assert rendement(jaren, "jr").is_empty()


def test_demo_schooljaar_fact_draagt_niveau(demo_star):
    """Het niveau waarmee de vlaggen zijn berekend, staat op de fact zelf."""
    jaren = demo_star["fact_inschrijving_schooljaar"]
    assert "Niveau" in jaren.columns
    assert jaren.filter(pl.col("_hoofdinschrijving"))["Niveau"].null_count() == 0


# ---------------------------------------------------------------------------
# ingeschreven_na_peildatum (#201: vervangt legacy _ingeschreven_jaar_later)
# ---------------------------------------------------------------------------


def test_ingeschreven_na_peildatum_telt_elke_inschrijving_eenmaal():
    """Na 1 oktober gestart telt dat schooljaar niet mee in de telling."""
    perioden = pl.DataFrame(
        {
            "BRIN": ["A", "A", "A", "A"],
            "_persoon_id": ["p", "p", "q", "r"],
            "Inschrijvingvolgnummer": ["1", "1", "1", "1"],
            # p: twee perioden van één inschrijving; q: vóór 1-10; r: vorig jaar
            "DatumInschrijving": [
                date(2024, 11, 1),
                date(2024, 11, 1),
                date(2024, 9, 1),
                date(2024, 3, 1),
            ],
        }
    )
    assert ingeschreven_na_peildatum(perioden, [2024]) == 1
    assert ingeschreven_na_peildatum(perioden, [2023]) == 1
    assert ingeschreven_na_peildatum(perioden, []) == 0
