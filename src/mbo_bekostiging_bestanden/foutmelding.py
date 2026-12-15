"""Fouten centraal melden aan GlitchTip (Sentry-compatibel), alleen met opt-in.

Standaard uit (#484): zonder ``GLITCHTIP_DSN`` wordt ``sentry_sdk`` niet eens
geïmporteerd en doet de contextverzameling (stappen, klok, geheugen,
bestandsstatistiek) niets. Staat het aan, dan gaat bij een fout alleen
structuur mee (#486): fouttype en -keten, functienamen, regelnummers en paden
binnen het pakket, de stappen van de run, de vorm van de invoer in klassen,
versies en de omgeving. ``scrub`` bouwt elk event opnieuw op uit die
allowlist, omdat foutberichten, paden en lokale variabelen persoonsgegevens
kunnen bevatten (BSN in een regel, gebruikersmap in een pad). Elke waarde
wordt getoetst (enum, patroon of klasse); wat niet past, valt weg.

De module importeert niets uit dit pakket, zodat ze later zonder aanpassing
naar een gedeeld CEDA-pakket kan; de namen van opdrachten, stappen en
foutcodes staan daarom hier als allowlist.
"""

import json
import os
import platform
import re
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

ENV_DSN = "GLITCHTIP_DSN"
ENV_UIT = "GLITCHTIP_UIT"
ENV_OMGEVING = "GLITCHTIP_OMGEVING"
OMGEVINGEN = ("lokaal", "test", "productie")
STANDAARD_OMGEVING = "lokaal"
# Waarden van GLITCHTIP_UIT die meldingen aan laten; elke andere niet-lege
# waarde zet ze uit (bij twijfel uit).
UIT_ONWAAR = ("", "0", "false", "nee", "no", "off")
PAKKET = "mbo-bekostiging-bestanden"
# Bovengrens (s) voor het wachten op een melding bij afsluiten (#484, crit. 5).
AFSLUITTIJD = 2

# Allowlists (#486). Een naam die hier niet staat, gaat niet mee: een nieuwe
# stap of pagina zonder vermelding valt stil weg in plaats van te lekken.
OPDRACHTEN = ("mbo", "app")
SUBOPDRACHTEN = (
    "verwerk",
    "stapel",
    "star",
    "home",
    "werkbare_data",
    "analysemodel",
    "dashboard",
)
STAPPEN = (
    "detecteer_bestandstype",
    "controleer_doel",
    "ingest",
    "decode",
    "validate",
    "kwaliteitsrapport",
    "lees_rapporten",
    "stapel",
    "star",
    "export",
    "kwaliteitspoort",
    "publiceer",
)
FOUTCODES = (
    "bestand_niet_gevonden",
    "leeg_bestand",
    "onbekend_bestandstype",
    "onbekend_recordtype",
    "regel_past_niet",
    "layouts_gemengd",
    "bestandsnaam_patroon",
    "xml_onleesbaar",
    "invoer_ongeldig",
    "kwaliteitsstatus_fail",
    "crash",
)
CATEGORIEEN = ("invoer", "kwaliteit", "crash")
CODERINGEN = ("utf-8-sig", "cp1252", "latin-1")
BESTANDSTYPEN = ("ro", "grondslag", "tbgi")
LAYOUTS = ("standaard", "praktijk", "officieel")
UITVOERFORMATEN = ("parquet", "csv")
PERSOONSVERWERKINGEN = ("pseudonimiseren", "identifiers_behouden")
# Bibliotheken waarvan de versie meegaat (uit de metadata, zonder import).
BIBLIOTHEKEN = ("polars", "streamlit", "sentry-sdk")
# Zoveel stapnamen (breadcrumbs) en uitzonderingen in de keten houden we vast.
MAX_STAPPEN = 50
MAX_KETEN = 10

# ASCII-only: de CLI schrijft dit naar stderr, ook op een cp1252-console (#353).
OPSTARTMELDING = (
    "Foutmeldingen staan aan: bij een fout gaan technische gegevens (fouttype, "
    "stappen, regelnummers, invoervorm in klassen, versies, besturingssysteem) "
    "zonder data, foutberichten, paden of namen naar GlitchTip. Uitzetten: "
    f"{ENV_UIT}=1 of {ENV_DSN} leeg laten."
)

_FRAME_VELDEN = ("function", "lineno", "in_app")
_MECHANISME_VELDEN = (
    "type",
    "handled",
    "exception_id",
    "parent_id",
    "source",
    "is_exception_group",
)
_SCALAIR = (str, int, float, bool)
_TYPENAAM = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,99}")
_MODULENAAM = re.compile(r"[A-Za-z_][A-Za-z0-9_.]{0,199}")
_FUNCTIENAAM = re.compile(r"[A-Za-z_<][A-Za-z0-9_.<>]{0,99}")
_VERSIE = re.compile(r"[0-9][0-9A-Za-z.+\-]{0,39}")
_KLASSE = re.compile(r"0|10*-9+")
_RECORDTYPE = re.compile(r"[A-Z]{3}")
_ARCHITECTUUR = re.compile(r"[A-Za-z0-9_\-]{1,20}")
_INSTALLER = re.compile(r"[a-z0-9_.\-]{1,20}")
_COMMIT = re.compile(r"[0-9a-f]{7,40}")
_TAAL = re.compile(r"([a-z]{2,3})(?:[_\-][A-Za-z]{2})?(?:\..*)?")
_MARKERING = "_foutmelding_context"
_BYTES_PER_MB = 10**6
_BYTES_PER_GB = 2**30
# Vaste klassen (bovengrens, label) voor waarden die geen macht van tien zijn.
_CPU_KLASSEN = ((2, "1"), (4, "2-3"), (8, "4-7"), (16, "8-15"), (32, "16-31"))
_CPU_HOOGST = ">=32"
_GEHEUGEN_KLASSEN = (
    (2, "<2GB"),
    (4, "2-4GB"),
    (8, "4-8GB"),
    (16, "8-16GB"),
    (32, "16-32GB"),
    (64, "32-64GB"),
)
_GEHEUGEN_HOOGST = ">=64GB"
_DUUR_KLASSEN = (
    (0.1, "<0.1s"),
    (1, "0.1-1s"),
    (10, "1-10s"),
    (60, "10-60s"),
    (600, "1-10min"),
)
_DUUR_HOOGST = ">=10min"

# Instelling en client van de laatste geslaagde init: Streamlit draait
# app/main.py bij elke interactie opnieuw, dat mag geen nieuwe client geven.
_actieve_instelling: tuple[str, str, str] | None = None
_client: Any = None

# Context van de lopende opdracht; ``begin_opdracht`` wist hem. Alleen
# getoetste waarden komen erin (zie ``zet_context``).
_context: dict[str, Any] = {}
_stappen: list[str] = []
_duur: dict[str, str] = {}
# Per (opdracht, subopdracht) het aantal starts in dit proces: een fout na de
# vijfde herhaling in de app is een ander spoor dan een fout bij de eerste.
_pogingen: dict[tuple[str, str], int] = {}


# ---------------------------------------------------------------------------
# Klassen: groottes en aantallen gaan nooit exact mee
# ---------------------------------------------------------------------------


def klasse(aantal: int) -> str | None:
    """Macht-van-tien-klasse van een aantal: ``0``, ``1-9``, ``10-99``, ….

    ``None`` voor alles wat geen niet-negatief geheel getal is.
    """
    if isinstance(aantal, bool) or not isinstance(aantal, int) or aantal < 0:
        return None
    if aantal == 0:
        return "0"
    ondergrens = 10 ** (len(str(aantal)) - 1)
    return f"{ondergrens}-{ondergrens * 10 - 1}"


def _vaste_klasse(
    waarde: float, klassen: tuple[tuple[float, str], ...], hoogst: str
) -> str:
    return next((label for grens, label in klassen if waarde < grens), hoogst)


def _duurklasse(seconden: float) -> str:
    return _vaste_klasse(seconden, _DUUR_KLASSEN, _DUUR_HOOGST)


# ---------------------------------------------------------------------------
# Toetsing per veld
# ---------------------------------------------------------------------------


def _enum(*toegestaan: str) -> Callable[[Any], str | None]:
    return lambda w: w if isinstance(w, str) and w in toegestaan else None


def _patroon(regex: re.Pattern[str]) -> Callable[[Any], str | None]:
    return lambda w: w if isinstance(w, str) and regex.fullmatch(w) else None


def _vlag(waarde: Any) -> bool | None:
    return waarde if isinstance(waarde, bool) else None


def _aantal(waarde: Any) -> str | None:
    """Een geheel getal wordt een klasse; een tekst moet al een klasse zijn."""
    if isinstance(waarde, str):
        return waarde if _KLASSE.fullmatch(waarde) else None
    return klasse(waarde)


def _volgnummer(waarde: Any) -> int | None:
    if isinstance(waarde, bool) or not isinstance(waarde, int):
        return None
    return waarde if 1 <= waarde < 10**9 else None


# Veld: (toetsing, context, tagnaam of None). Run-velden beschrijven de lopende
# opdracht (``zet_context``), fout-velden één uitzondering (``markeer``).
_Veld = tuple[Callable[[Any], Any], str, str | None]
_RUNVELDEN: dict[str, _Veld] = {
    "opdracht": (_enum(*OPDRACHTEN), "verloop", "opdracht"),
    "subopdracht": (_enum(*SUBOPDRACHTEN), "verloop", "subopdracht"),
    "pogingen": (_volgnummer, "verloop", None),
    "bestandstype": (_enum(*BESTANDSTYPEN), "invoer", "bestandstype"),
    "bestanden_ro": (_aantal, "invoer", None),
    "bestanden_grondslag": (_aantal, "invoer", None),
    "bestanden_tbgi": (_aantal, "invoer", None),
    "bronmappen": (_aantal, "invoer", None),
    "grootte_bytes": (_aantal, "invoer", None),
    "regels": (_aantal, "invoer", None),
    "kolommen": (_aantal, "invoer", None),
    "codering": (_enum(*CODERINGEN), "invoer", "codering"),
    "layout": (_enum(*LAYOUTS), "invoer", None),
    "pve_versie": (_patroon(_VERSIE), "invoer", None),
    "fmt": (_enum(*UITVOERFORMATEN), "invoer", None),
    "persoonsverwerking": (_enum(*PERSOONSVERWERKINGEN), "invoer", None),
    "kwaliteitsfouten_toegestaan": (_vlag, "invoer", None),
    "relative_to_gezet": (_vlag, "invoer", None),
    "scenario_gezet": (_vlag, "invoer", None),
    "label_col_aangepast": (_vlag, "invoer", None),
}
_FOUTVELDEN: dict[str, _Veld] = {
    "foutcode": (_enum(*FOUTCODES), "verloop", "foutcode"),
    "categorie": (_enum(*CATEGORIEEN), "verloop", "categorie"),
    "handled": (_vlag, "verloop", "handled"),
    "stap": (_enum(*STAPPEN), "verloop", "stap"),
    "regelnummer": (_volgnummer, "invoer", None),
    "recordtype": (_patroon(_RECORDTYPE), "invoer", None),
}


def _getoetst(waarden: dict[str, Any], velden: dict[str, _Veld]) -> dict[str, Any]:
    getoetst = {}
    for naam, waarde in waarden.items():
        veld = velden.get(naam)
        schoon = veld[0](waarde) if veld else None
        if schoon is not None:
            getoetst[naam] = schoon
    return getoetst


# ---------------------------------------------------------------------------
# Aan of uit
# ---------------------------------------------------------------------------


def _staat_uit() -> bool:
    return os.environ.get(ENV_UIT, "").strip().lower() not in UIT_ONWAAR


def _omgeving() -> str:
    waarde = os.environ.get(ENV_OMGEVING, "").strip().lower()
    return waarde if waarde in OMGEVINGEN else STANDAARD_OMGEVING


def _versie(pakket: str) -> str | None:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version(pakket)
    except PackageNotFoundError:
        return None


def _modulenaam(pakket: str) -> str:
    return pakket.replace("-", "_")


def _release(pakket: str) -> str | None:
    """``<pakket>@<versie>``, zodat de Releases-pagina van GlitchTip leesbaar is."""
    versie = _versie(pakket)
    return f"{pakket}@{versie}" if versie else None


def _init_argumenten(dsn: str, omgeving: str, pakket: str) -> dict[str, Any]:
    from sentry_sdk.integrations.atexit import AtexitIntegration
    from sentry_sdk.integrations.dedupe import DedupeIntegration
    from sentry_sdk.integrations.excepthook import ExcepthookIntegration

    return {
        "dsn": dsn,
        "release": _release(pakket),
        "environment": omgeving,
        "send_default_pii": False,
        "include_local_variables": False,
        "include_source_context": False,
        # Breadcrumbs van de SDK (logregels, HTTP) nooit; ``scrub`` bouwt ze
        # opnieuw op uit alleen de stapnamen.
        "max_breadcrumbs": 0,
        "max_request_body_size": "never",
        "traces_sample_rate": 0,
        "auto_session_tracking": False,
        "send_client_reports": False,
        "shutdown_timeout": AFSLUITTIJD,
        # Ook bij een installatie in site-packages: de fingerprint zoekt het
        # diepste frame van het pakket zelf.
        "in_app_include": [_modulenaam(pakket)],
        # Geen logging-, stdlib- of threading-integratie: die voegen logregels,
        # subprocess-argumenten en HTTP-adressen toe.
        "default_integrations": False,
        "auto_enabling_integrations": False,
        "integrations": [
            # Stil afsluiten: de standaardcallback zet Engelse tekst op stderr.
            AtexitIntegration(callback=lambda *_: None),
            DedupeIntegration(),
            ExcepthookIntegration(),
        ],
        "before_send": scrub,
        "before_breadcrumb": lambda *_: None,
    }


def init_foutmelding(pakket: str = PAKKET) -> bool:
    """Zet foutmeldingen aan als ``GLITCHTIP_DSN`` gezet is en ``GLITCHTIP_UIT`` niet.

    Geeft terug of meldingen aan staan. Faalt nooit: zonder ``sentry_sdk``
    of met een ongeldige DSN blijven meldingen uit en draait de tool gewoon.
    Een tweede aanroep met dezelfde instelling doet niets.
    """
    global _actieve_instelling, _client

    dsn = os.environ.get(ENV_DSN, "").strip()
    if not dsn or _staat_uit():
        return False
    instelling = (dsn, _omgeving(), pakket)
    try:
        import sentry_sdk

        if instelling == _actieve_instelling and sentry_sdk.get_client() is _client:
            return True
        sentry_sdk.init(**_init_argumenten(dsn, instelling[1], pakket))
        _client = sentry_sdk.get_client()
    except Exception:
        return False
    _actieve_instelling = instelling
    return True


def meldingen_aan() -> bool:
    """Of meldingen aan staan; haken doen alleen dan werk (tellen, meten)."""
    return _actieve_instelling is not None


# ---------------------------------------------------------------------------
# Context verzamelen (alles een no-op zolang meldingen uit staan)
# ---------------------------------------------------------------------------


def _nu() -> float:
    return time.perf_counter()


def _bestandsgrootte(pad: str | os.PathLike[str]) -> int:
    return os.stat(pad).st_size


def _piekgeheugen() -> int | None:
    """Piekgeheugen van dit proces in bytes; ``None`` waar ``resource`` ontbreekt."""
    try:
        import resource
    except ImportError:
        return None
    piek = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # macOS meldt bytes, Linux kilobytes.
    return piek if sys.platform == "darwin" else piek * 1024


def begin_opdracht(opdracht: str, subopdracht: str) -> None:
    """Start de context van een nieuwe opdracht (CLI-aanroep of app-run)."""
    if not meldingen_aan():
        return
    _context.clear()
    _stappen.clear()
    _duur.clear()
    sleutel = (opdracht, subopdracht)
    _pogingen[sleutel] = _pogingen.get(sleutel, 0) + 1
    zet_context("opdracht", opdracht)
    zet_context("subopdracht", subopdracht)
    zet_context("pogingen", _pogingen[sleutel])


def zet_context(naam: str, waarde: Any) -> None:
    """Leg een run-veld vast; een onbekende naam of ongeldige waarde valt weg."""
    if not meldingen_aan():
        return
    _context.update(_getoetst({naam: waarde}, _RUNVELDEN))


def registreer_bestand(pad: str | os.PathLike[str]) -> None:
    """Leg de grootteklasse van een invoerbestand vast; leest de inhoud niet."""
    if not meldingen_aan():
        return
    try:
        zet_context("grootte_bytes", _bestandsgrootte(pad))
    except OSError:
        return


def markeer[F: BaseException](fout: F, **velden: Any) -> F:
    """Hang fout-velden (foutcode, regelnummer, …) aan de uitzondering zelf.

    Zo hoort de context bij precies deze fout en blijft er niets hangen voor
    een volgende. Een veld dat er al staat, blijft: de plek die het dichtst
    bij de oorzaak zit, markeert eerst. Geeft ``fout`` terug, voor
    ``raise markeer(ValueError(...), foutcode=...)``.
    """
    if not meldingen_aan():
        return fout
    try:
        bestaand = getattr(fout, _MARKERING, None)
        markering = bestaand if isinstance(bestaand, dict) else {}
        for naam, waarde in _getoetst(velden, _FOUTVELDEN).items():
            markering.setdefault(naam, waarde)
        setattr(fout, _MARKERING, markering)
    except Exception:
        pass
    return fout


@contextmanager
def stap(naam: str) -> Iterator[None]:
    """Registreer een pijplijnstap: naam als breadcrumb, duur in klassen.

    Een fout in de stap krijgt de stapnaam als falende stap; de fout zelf gaat
    ongewijzigd door.
    """
    if not meldingen_aan() or naam not in STAPPEN:
        yield
        return
    del _stappen[: max(0, len(_stappen) - MAX_STAPPEN + 1)]
    _stappen.append(naam)
    begin = _nu()
    try:
        yield
    except BaseException as fout:
        markeer(fout, stap=naam)
        raise
    finally:
        _duur[naam] = _duurklasse(_nu() - begin)


def meld_fout(
    fout: BaseException,
    *,
    categorie: str = "crash",
    foutcode: str = "crash",
    afgehandeld: bool = False,
) -> None:
    """Meldt een fout; doet niets als meldingen uit staan.

    ``afgehandeld``: de tool vangt de fout zelf af en meldt hem netjes (een
    verkeerd pad, een afgekeurd bestand); dat wordt de tag ``handled``.
    ``foutcode`` geldt alleen als een haak dichter bij de oorzaak er geen zette.
    """
    if not meldingen_aan():
        return
    try:
        markeer(fout, foutcode=foutcode, categorie=categorie, handled=afgehandeld)
        import sentry_sdk

        sentry_sdk.capture_exception(fout)
    except Exception:
        return


# ---------------------------------------------------------------------------
# Het event opnieuw opbouwen
# ---------------------------------------------------------------------------


def _relatief_pad(pad: str, module: str | None) -> str:
    """Pad vanaf de top-level package van ``module``, anders alleen de bestandsnaam.

    Splitst op ``/`` en ``\\`` zodat ook een Windows-pad geen gebruikersmap lekt.
    """
    delen = [d for d in re.split(r"[\\/]", pad) if d]
    if not delen:
        return ""
    top = module.split(".")[0] if module else ""
    if top in delen[:-1]:
        start = len(delen) - 1 - delen[::-1].index(top)
        return "/".join(delen[start:])
    return delen[-1]


def _schoon_frame(frame: dict[str, Any]) -> dict[str, Any]:
    module = frame.get("module")
    module = module if isinstance(module, str) else None
    pad = frame.get("abs_path") or frame.get("filename") or ""
    schoon: dict[str, Any] = {"filename": _relatief_pad(str(pad), module)}
    if module:
        schoon["module"] = module
    for veld in _FRAME_VELDEN:
        if isinstance(frame.get(veld), _SCALAIR):
            schoon[veld] = frame[veld]
    return schoon


def _typenaam(waarde: Any) -> str:
    return waarde if isinstance(waarde, str) and _TYPENAAM.fullmatch(waarde) else "Fout"


def _schone_uitzondering(uitzondering: dict[str, Any]) -> dict[str, Any]:
    fouttype = _typenaam(uitzondering.get("type"))
    # Het bericht zelf (str(fout)) noemt paden en waarden: alleen het type.
    schoon: dict[str, Any] = {"type": fouttype, "value": fouttype}
    module = uitzondering.get("module")
    if isinstance(module, str) and _MODULENAAM.fullmatch(module):
        schoon["module"] = module
    mechanisme = uitzondering.get("mechanism") or {}
    schoon["mechanism"] = {
        k: mechanisme[k]
        for k in _MECHANISME_VELDEN
        if isinstance(mechanisme.get(k), _SCALAIR)
    }
    frames = (uitzondering.get("stacktrace") or {}).get("frames") or []
    schoon["stacktrace"] = {"frames": [_schoon_frame(f) for f in frames]}
    return schoon


def _keten(fout: BaseException | None) -> list[BaseException]:
    """De fout en haar oorzaken (``__cause__``/``__context__``), oudste eerst."""
    keten: list[BaseException] = []
    while isinstance(fout, BaseException) and len(keten) < MAX_KETEN:
        if any(f is fout for f in keten):
            break
        keten.append(fout)
        oorzaak = fout.__cause__
        if oorzaak is None and not fout.__suppress_context__:
            oorzaak = fout.__context__
        fout = oorzaak
    return keten[::-1]


def _foutvelden(keten: list[BaseException]) -> dict[str, Any]:
    """Markeringen uit de keten; de oudste oorzaak gaat voor."""
    velden: dict[str, Any] = {}
    for fout in keten:
        markering = getattr(fout, _MARKERING, None)
        if isinstance(markering, dict):
            for naam, waarde in _getoetst(markering, _FOUTVELDEN).items():
                velden.setdefault(naam, waarde)
    return velden


def _in_app(frame: dict[str, Any], pakketmodule: str) -> bool:
    module = frame.get("module") or ""
    return frame.get("in_app") is True or module.split(".")[0] == pakketmodule


def _fingerprint(
    uitzondering: dict[str, Any], foutcode: str | None, pakketmodule: str
) -> list[str]:
    """``[type, module, functie]`` van het diepste in-app frame, niet de tekst.

    Zo vallen dezelfde fout op dezelfde plek met een ander bericht (ander pad,
    andere waarde) samen, en blijven fouten op verschillende plekken apart.
    """
    for frame in reversed(uitzondering["stacktrace"]["frames"]):
        module, functie = frame.get("module"), frame.get("function")
        if (
            _in_app(frame, pakketmodule)
            and isinstance(module, str)
            and _MODULENAAM.fullmatch(module)
            and isinstance(functie, str)
            and _FUNCTIENAAM.fullmatch(functie)
        ):
            return [uitzondering["type"], module, functie]
    return [uitzondering["type"], foutcode or "onbekend"]


def _installatie(pakket: str) -> dict[str, str]:
    """Installatiewijze en, bij een installatie uit git, de commit.

    ``direct_url.json`` noemt ook het pad of de URL van de bron; daarvan gaat
    niets mee, alleen de soort en de commit-hash.
    """
    from importlib.metadata import PackageNotFoundError, distribution

    try:
        dist = distribution(pakket)
    except PackageNotFoundError:
        return {}
    info: dict[str, str] = {}
    installer = (dist.read_text("INSTALLER") or "").strip()
    if _INSTALLER.fullmatch(installer):
        info["installer"] = installer
    try:
        bron = json.loads(dist.read_text("direct_url.json") or "null")
    except ValueError:
        bron = None
    if not isinstance(bron, dict):
        info["installatie"] = "index"
    elif isinstance(bron.get("vcs_info"), dict):
        info["installatie"] = "vcs"
        commit = bron["vcs_info"].get("commit_id")
        if isinstance(commit, str) and _COMMIT.fullmatch(commit):
            info["commit"] = commit
    elif isinstance(bron.get("dir_info"), dict):
        editable = bron["dir_info"].get("editable") is True
        info["installatie"] = "editable" if editable else "map"
    elif isinstance(bron.get("archive_info"), dict):
        info["installatie"] = "archief"
    return info


def _bibliotheken() -> dict[str, str]:
    versies = {naam: _versie(naam) for naam in BIBLIOTHEKEN}
    return {
        naam: versie
        for naam, versie in versies.items()
        if versie and _VERSIE.fullmatch(versie)
    }


def _interfacetaal() -> str | None:
    """Taal van de systeeminstelling (``nl``, ``en``), zonder regio of naam."""
    import locale

    naam = locale.getlocale()[0] or ""
    match = _TAAL.fullmatch(naam)
    return match.group(1) if match else None


def _totaal_geheugen() -> int | None:
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (AttributeError, ValueError, OSError):
        return None


def _zonder_leeg(waarden: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in waarden.items() if v is not None}


def _omgevingscontexten(versie: str | None, pakket: str) -> dict[str, Any]:
    """``app``, ``runtime``, ``os`` en ``device``: versies en klassen."""
    machine = platform.machine()
    cpu = os.cpu_count()
    geheugen = _totaal_geheugen()
    return {
        "app": _zonder_leeg(
            {"app_name": pakket, "app_version": versie, **_installatie(pakket)}
        ),
        "runtime": {
            "name": platform.python_implementation(),
            "version": platform.python_version(),
            "bibliotheken": _bibliotheken(),
        },
        "os": _zonder_leeg(
            {
                "name": platform.system(),
                "version": platform.release(),
                "interfacetaal": _interfacetaal(),
            }
        ),
        "device": _zonder_leeg(
            {
                "arch": machine if _ARCHITECTUUR.fullmatch(machine) else None,
                "cpu_aantal": _vaste_klasse(cpu, _CPU_KLASSEN, _CPU_HOOGST)
                if cpu
                else None,
                "geheugen": _vaste_klasse(
                    geheugen / _BYTES_PER_GB, _GEHEUGEN_KLASSEN, _GEHEUGEN_HOOGST
                )
                if geheugen
                else None,
            }
        ),
    }


def _breadcrumbs() -> dict[str, list[dict[str, str]]]:
    return {
        "values": [
            {"type": "default", "category": "stap", "level": "info", "message": s}
            for s in _stappen
            if s in STAPPEN
        ]
    }


def _verloop_extra(keten: list[BaseException], waarden: list[dict]) -> dict:
    piek = _piekgeheugen()
    duur = {s: d for s, d in _duur.items() if s in STAPPEN}
    typen = [_typenaam(type(f).__name__) for f in keten] or [u["type"] for u in waarden]
    return _zonder_leeg(
        {
            "keten": typen,
            "duur": duur,
            "piekgeheugen_mb": klasse(piek // _BYTES_PER_MB) if piek else None,
        }
    )


def scrub(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any] | None:
    """``before_send``: bouw een nieuw event uit een allowlist, of laat het vallen.

    Alleen events met een uitzondering gaan mee; bij elke fout hier gaat er
    niets mee (fail-closed). Tags, contexten, breadcrumbs en fingerprint komen
    uit de getoetste context, niet uit het event: wat de SDK of een andere
    bibliotheek daar zet, valt weg.
    """
    try:
        uitzonderingen = event["exception"]["values"]
        if not isinstance(uitzonderingen, list) or not uitzonderingen:
            return None
        pakket = _actieve_instelling[2] if _actieve_instelling else PAKKET
        schoon: dict[str, Any] = {
            k: event[k]
            for k in ("event_id", "timestamp", "level", "platform")
            if isinstance(event.get(k), _SCALAIR)
        }
        release = event.get("release")
        voorvoegsel = f"{pakket}@"
        versie = (
            release.removeprefix(voorvoegsel)
            if isinstance(release, str) and release.startswith(voorvoegsel)
            else None
        )
        if versie is not None and not _VERSIE.fullmatch(versie):
            versie = None
        if versie:
            schoon["release"] = voorvoegsel + versie
        if event.get("environment") in OMGEVINGEN:
            schoon["environment"] = event["environment"]
        sdk = event.get("sdk") or {}
        schoon["sdk"] = {
            k: sdk[k] for k in ("name", "version") if isinstance(sdk.get(k), str)
        }
        waarden = [_schone_uitzondering(u) for u in uitzonderingen]

        exc_info = (hint or {}).get("exc_info")
        laatste = (
            exc_info[1] if isinstance(exc_info, tuple) and len(exc_info) == 3 else None
        )
        keten = _keten(laatste)
        velden = {**_getoetst(_context, _RUNVELDEN), **_foutvelden(keten)}
        mechanisme = waarden[-1]["mechanism"]
        if "handled" in velden:
            mechanisme["handled"] = velden["handled"]
        elif isinstance(mechanisme.get("handled"), bool):
            velden["handled"] = mechanisme["handled"]

        alle_velden = _RUNVELDEN | _FOUTVELDEN
        tags: dict[str, str] = {}
        eigen: dict[str, dict[str, Any]] = {"invoer": {}, "verloop": {}}
        for naam, waarde in velden.items():
            _, groep, tag = alle_velden[naam]
            eigen[groep]["falende_stap" if naam == "stap" else naam] = waarde
            if tag:
                tags[tag] = str(waarde).lower() if isinstance(waarde, bool) else waarde
        eigen["verloop"].update(_verloop_extra(keten, waarden))

        schoon["exception"] = {"values": waarden}
        schoon["tags"] = tags
        schoon["contexts"] = {**_omgevingscontexten(versie, pakket), **eigen}
        schoon["breadcrumbs"] = _breadcrumbs()
        schoon["fingerprint"] = _fingerprint(
            waarden[-1], velden.get("foutcode"), _modulenaam(pakket)
        )
        return schoon
    except Exception:
        return None
