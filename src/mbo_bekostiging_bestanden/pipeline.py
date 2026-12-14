"""Orkestratie van de ingestion-pipeline: ingest > decode > validate > export."""

import json
from collections.abc import Callable, Sequence
from pathlib import Path

import polars as pl

from mbo_bekostiging_bestanden.decode import decode_grondslag, decode_ro, decode_tbgi
from mbo_bekostiging_bestanden.export import OutputFormat, export_frames
from mbo_bekostiging_bestanden.foutmelding import (
    markeer,
    meldingen_aan,
    registreer_bestand,
    stap,
    zet_context,
)
from mbo_bekostiging_bestanden.identiteit import Persoonsverwerking
from mbo_bekostiging_bestanden.ingest import (
    inventariseer_regels,
    inventariseer_xml_elementen,
    layoutvarianten,
    read_grondslag,
    read_ro,
    read_tbgi,
)
from mbo_bekostiging_bestanden.metadata import pve_bron
from mbo_bekostiging_bestanden.provenance import bronbestand, met_bronbestanden
from mbo_bekostiging_bestanden.publicatie import (
    DATAMODEL,
    KWALITEITSRAPPORT,
    bewaar_diagnose,
    controleer_brondatamap,
    publiceer,
    publiceer_brondata,
    staging,
)
from mbo_bekostiging_bestanden.quality import (
    PROFIEL_IDENTIFIERS_BEHOUDEN,
    PROFIEL_PER_VERWERKING,
    SCENARIO_ONBEKEND,
    KwaliteitsFout,
    QualityReport,
    check_slr_reconciliation,
    compile_quality_report,
    lees_leveringsrapport,
    tel_onbekende_datums,
    tel_parseverlies,
    write_quality_json,
)
from mbo_bekostiging_bestanden.stack import leveringslabels, stack_prepared
from mbo_bekostiging_bestanden.star import build_star
from mbo_bekostiging_bestanden.validate import (
    validate_grondslag,
    validate_ro,
    validate_tbgi,
)
from mbo_bekostiging_bestanden.waardenlijsten import (
    controleer_waardedomeinen,
    dekkingsoverzicht,
)

# Bestandsnaam-prefix (hoofdletters) → bestandstype-sleutel.
# Langere prefixen eerst: "GRONDSLAG_IP_MBO_" vóór een eventuele "GRONDSLAG_".
_PREFIXES: dict[str, str] = {
    "GRONDSLAG_IP_MBO_": "grondslag",
    "TBGI_": "tbgi",
    "RO_": "ro",
}


def detect_bestandstype(path: str | Path) -> str | None:
    """Detecteer het bestandstype op basis van de bestandsnaam.

    Returns:
        ``"ro"``, ``"grondslag"``, ``"tbgi"``, of ``None`` als het type onbekend is.
    """
    name = Path(path).name.upper()
    for prefix, bestandstype in _PREFIXES.items():
        if name.startswith(prefix):
            return bestandstype
    return None


def run_auto_pipeline(
    source: str | Path,
    target: str | Path,
    fmt: OutputFormat = "parquet",
    fail_on_errors: bool = True,
    persoonsverwerking: Persoonsverwerking = Persoonsverwerking.PSEUDONIMISEREN,
) -> dict[str, pl.DataFrame]:
    """Detecteer het bestandstype en draai de juiste pipeline automatisch.

    Args:
        source: Pad naar een ruw bekostigingsbestand.
        target: Doelmap voor de uitvoerbestanden.
        fmt:    Uitvoerformaat: ``"parquet"`` (standaard) of ``"csv"``.
        fail_on_errors: Werp KwaliteitsFout als de status fail is (#361).
        persoonsverwerking: Pseudonimiseren (standaard; vereist een salt) of
                identifiers behouden (#435); de keuze staat als
                ``privacyprofiel`` in ``quality.json``.

    Returns:
        Dict van tabelnaam naar getypeerde DataFrame.

    Raises:
        ValueError: Als het bestandstype niet herkend wordt.
        KwaliteitsFout: Als fail_on_errors en de status fail is.
    """
    with stap("detecteer_bestandstype"):
        bestandstype = detect_bestandstype(source)
        if bestandstype is None:
            raise markeer(
                ValueError(
                    f"Onbekend bestandstype: {Path(source).name!r}. "
                    f"Ondersteund: {sorted(_PIPELINES)}"
                ),
                foutcode="onbekend_bestandstype",
            )
    zet_context("bestandstype", bestandstype)
    registreer_bestand(source)
    return _PIPELINES[bestandstype](
        source,
        target,
        fmt=fmt,
        fail_on_errors=fail_on_errors,
        persoonsverwerking=persoonsverwerking,
    )


def _run(
    reader: Callable,
    decoder: Callable,
    validator: Callable,
    source: str | Path,
    target: str | Path,
    fmt: OutputFormat,
    schema_naam: str,
    inventaris: Callable[[Path, str], dict] = inventariseer_regels,
    layouts: Callable[[Path, str], dict] | None = layoutvarianten,
    fail_on_errors: bool = True,
    persoonsverwerking: Persoonsverwerking = Persoonsverwerking.PSEUDONIMISEREN,
) -> dict[str, pl.DataFrame]:
    source_path = Path(source)
    target_path = Path(target)
    if meldingen_aan():
        zet_context("pve_versie", pve_bron()["versie"])
    with stap("controleer_doel"):
        controleer_brondatamap(target_path)

    with stap("ingest"):
        ruw = reader(source_path)
    with stap("decode"):
        frames = decoder(ruw, persoonsverwerking)
    with stap("validate"):
        validator(frames)

    with stap("kwaliteitsrapport"):
        # SLR-reconciliatie, parseverlies
        levering = source_path.stem  # bijv. "RO_27DV_20240731_20260324"
        quality_report = check_slr_reconciliation(
            frames, levering, schema_naam=schema_naam
        )
        quality_report.meld_parseverlies(tel_parseverlies(ruw, frames))
        quality_report.meld_onbekende_datums(tel_onbekende_datums(frames))
        quality_report.meld_domeinafwijkingen(
            controleer_waardedomeinen(ruw, schema_naam, getypeerd=frames)
        )
        quality_report.domeindekking = dekkingsoverzicht(schema_naam)
        quality_report.bronbestand = bronbestand(source_path)
        quality_report.kwaliteitsfouten_toegestaan = not fail_on_errors
        quality_report.privacyprofiel = PROFIEL_PER_VERWERKING[persoonsverwerking]
        quality_report.meld_regelinventaris(inventaris(source_path, schema_naam))
        if layouts is not None:
            quality_report.layoutvarianten = layouts(source_path, schema_naam)

    # Naast de doelmap bouwen: die wordt in zijn geheel vervangen (#414), en
    # pas na de kwaliteitspoort (#415).
    with staging(target_path.parent) as map_:
        with stap("export"):
            uitvoer = map_ / target_path.name
            uitvoer.mkdir()
            with open(uitvoer / KWALITEITSRAPPORT, "w", encoding="utf-8") as f:
                json.dump(quality_report.as_dict(), f, indent=2, ensure_ascii=False)
            export_frames(frames, uitvoer, fmt=fmt)

        # Controleer kwaliteitsstatus (#361)
        with stap("kwaliteitspoort"):
            if fail_on_errors and quality_report.errors:
                rapport_pad = bewaar_diagnose(uitvoer, target_path)
                raise KwaliteitsFout(
                    f"Kwaliteitsstatus fail ({len(quality_report.errors)} "
                    f"error(s)); niet gepubliceerd, zie {rapport_pad}"
                )
        with stap("publiceer"):
            publiceer_brondata(map_, uitvoer, target_path)

    return frames


def run_pipeline(
    source: str | Path,
    target: str | Path,
    fmt: OutputFormat = "parquet",
    fail_on_errors: bool = True,
    persoonsverwerking: Persoonsverwerking = Persoonsverwerking.PSEUDONIMISEREN,
) -> dict[str, pl.DataFrame]:
    """Draai de volledige RO-pipeline van ruw bestand naar schone output.

    Args:
        source: Pad naar een ruw RO-bestand in ``data/01-raw/``.
        target: Doelmap voor de uitvoerbestanden in ``data/02-prepared/``.
        fmt:    Uitvoerformaat: ``"parquet"`` (standaard) of ``"csv"``.
        fail_on_errors: Werp KwaliteitsFout als de status fail is (#361).
        persoonsverwerking: Pseudonimiseren (standaard; vereist een salt) of
                identifiers behouden (#435); de keuze staat als
                ``privacyprofiel`` in ``quality.json``.

    Returns:
        Dict van recordtype-code naar getypeerde DataFrame.
    """
    return _run(
        read_ro,
        decode_ro,
        validate_ro,
        source,
        target,
        fmt,
        schema_naam="ro",
        fail_on_errors=fail_on_errors,
        persoonsverwerking=persoonsverwerking,
    )


def run_grondslag_pipeline(
    source: str | Path,
    target: str | Path,
    fmt: OutputFormat = "parquet",
    fail_on_errors: bool = True,
    persoonsverwerking: Persoonsverwerking = Persoonsverwerking.PSEUDONIMISEREN,
) -> dict[str, pl.DataFrame]:
    """Draai de volledige GRONDSLAG IP MBO-pipeline van ruw bestand naar schone output.

    Args:
        source: Pad naar een ruw GRONDSLAG-bestand in ``data/01-raw/``.
        target: Doelmap voor de uitvoerbestanden in ``data/02-prepared/``.
        fmt:    Uitvoerformaat: ``"parquet"`` (standaard) of ``"csv"``.
        fail_on_errors: Werp KwaliteitsFout als de status fail is (#361).
        persoonsverwerking: Pseudonimiseren (standaard; vereist een salt) of
                identifiers behouden (#435); de keuze staat als
                ``privacyprofiel`` in ``quality.json``.

    Returns:
        Dict van recordtype-code naar getypeerde DataFrame.
    """
    return _run(
        read_grondslag,
        decode_grondslag,
        validate_grondslag,
        source,
        target,
        fmt,
        schema_naam="grondslag",
        fail_on_errors=fail_on_errors,
        persoonsverwerking=persoonsverwerking,
    )


def run_tbgi_pipeline(
    source: str | Path,
    target: str | Path,
    fmt: OutputFormat = "parquet",
    fail_on_errors: bool = True,
    persoonsverwerking: Persoonsverwerking = Persoonsverwerking.PSEUDONIMISEREN,
) -> dict[str, pl.DataFrame]:
    """Draai de volledige TBGI-pipeline van ruw XML-bestand naar schone output.

    Args:
        source: Pad naar een ruw TBGI XML-bestand in ``data/01-raw/``.
        target: Doelmap voor de uitvoerbestanden in ``data/02-prepared/``.
        fmt:    Uitvoerformaat: ``"parquet"`` (standaard) of ``"csv"``.
        fail_on_errors: Werp KwaliteitsFout als de status fail is (#361).
        persoonsverwerking: Pseudonimiseren (standaard; vereist een salt) of
                identifiers behouden (#435); de keuze staat als
                ``privacyprofiel`` in ``quality.json``.

    Returns:
        Dict van tabelnaam naar getypeerde DataFrame.
    """
    return _run(
        read_tbgi,
        decode_tbgi,
        validate_tbgi,
        source,
        target,
        fmt,
        schema_naam="tbgi",
        inventaris=inventariseer_xml_elementen,
        layouts=None,
        fail_on_errors=fail_on_errors,
        persoonsverwerking=persoonsverwerking,
    )


def _identifiers_behouden(deliveries: dict[str, QualityReport]) -> bool:
    """Of de leveringen identifiers bewaren; een mengsel met pseudoniemen mag niet.

    ``_persoon_id`` is bij de twee modi op een andere manier afgeleid: in één
    ster koppelen ze dezelfde persoon niet.
    """
    profielen = {d.privacyprofiel for d in deliveries.values()}
    if PROFIEL_IDENTIFIERS_BEHOUDEN not in profielen:
        return False
    if len(profielen) > 1:
        raise ValueError(
            "Leveringen met verschillende persoonsverwerking (privacyprofielen "
            f"{sorted(profielen)}) horen niet in één analysemodel; verwerk ze "
            "allemaal opnieuw met dezelfde persoonsverwerking"
        )
    return True


def run_star(
    sources: Sequence[Path | str],
    target: str | Path,
    relative_to: Path | str | None = None,
    scenario: str = SCENARIO_ONBEKEND,
    fail_on_errors: bool = True,
) -> dict[str, pl.DataFrame]:
    """Stapel prepared-mappen, bouw het star schema en exporteer het.

    Args:
        sources:     Lijst van mappen met prepared Parquet-bestanden.
        target:      Doelmap; star schema komt in ``<target>/datamodel/``.
        relative_to: Basispad voor automatische leveringslabels (optioneel).
        scenario:    Label voor ``quality.json`` (bijv. ``"demo"``, ``"prod"``).
        fail_on_errors: Werp :class:`KwaliteitsFout` als de status ``fail`` is
                     (#289). ``False`` is de override voor exploratief werk en de
                     app, die de status zelf toont; de override staat in de
                     provenance van ``quality.json``.

    Returns:
        Dict met de star-schema-tabellen; tevens atomair gepubliceerd naar
        ``<target>/datamodel/`` met ``<target>/quality.json`` (``publicatie.py``).

    Raises:
        ValueError: Bij leveringen met verschillende persoonsverwerking
            (:func:`_identifiers_behouden`), of brondata met identifiers zonder
            het profiel ``identifiers_behouden``.
        KwaliteitsFout: Bij status ``fail`` en ``fail_on_errors``. De ster en
            ``quality.json`` staan dan in ``<target>/diagnose/``; een eerdere
            publicatie blijft ongewijzigd (#363).
    """
    target = Path(target)
    zet_context("bronmappen", len(sources))
    with stap("lees_rapporten"):
        labels = leveringslabels(sources, relative_to)
        # Per-levering SLR, parseverlies en bronbestand, onder het label uit de ster.
        deliveries = {
            label: lees_leveringsrapport(Path(source) / "quality.json", label)
            for source, label in zip(sources, labels, strict=True)
        }
        identifiers_behouden = _identifiers_behouden(deliveries)
    with stap("stapel"):
        invoer = stack_prepared(
            sources, labels=labels, identifiers_toegestaan=identifiers_behouden
        )
    with stap("star"):
        star_tables = build_star(invoer)
        star_tables["meta_leveringen"] = met_bronbestanden(
            star_tables["meta_leveringen"], deliveries
        )
    with stap("kwaliteitsrapport"):
        quality_report = compile_quality_report(
            star_tables,
            deliveries=deliveries,
            scenario=scenario,
            invoer=invoer,
            fouten_toegestaan=not fail_on_errors,
        )
    gepubliceerd = quality_report["provenance"]["gepubliceerd"]
    with staging(target) as map_:
        with stap("export"):
            export_frames(star_tables, map_ / DATAMODEL)
            write_quality_json(quality_report, map_ / KWALITEITSRAPPORT)
        with stap("kwaliteitspoort"):
            if not gepubliceerd:
                rapport_pad = bewaar_diagnose(map_, target)
                raise KwaliteitsFout(
                    "Kwaliteitsstatus fail "
                    f"({quality_report['summary']['total_errors']} error(s)); niet "
                    f"gepubliceerd, zie {rapport_pad}"
                )
        with stap("publiceer"):
            publiceer(map_, target)

    return star_tables


# Registry van bestandstype-sleutel → pipeline-functie.
# Staat ná de functies zodat directe referenties werken zonder lambdas.
_PIPELINES = {
    "ro": run_pipeline,
    "grondslag": run_grondslag_pipeline,
    "tbgi": run_tbgi_pipeline,
}
