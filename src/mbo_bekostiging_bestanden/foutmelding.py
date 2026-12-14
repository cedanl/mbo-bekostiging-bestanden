"""Crashes centraal melden aan GlitchTip (Sentry-compatibel), alleen met opt-in (#484).

Standaard uit: zonder ``GLITCHTIP_DSN`` wordt ``sentry_sdk`` niet eens
geïmporteerd. Staat het aan, dan gaat bij een crash alleen technische
informatie mee: fouttype, functienamen, regelnummers en paden binnen het
pakket, pakketversie, omgeving en besturingssysteem. ``scrub`` bouwt elk
event opnieuw op uit die allowlist, omdat foutberichten, paden en lokale
variabelen persoonsgegevens kunnen bevatten (BSN in een regel, gebruikersmap
in een pad).

De module importeert niets uit dit pakket, zodat ze later zonder aanpassing
naar een gedeeld CEDA-pakket kan.
"""

import os
import platform
import re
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

# ASCII-only: de CLI schrijft dit naar stderr, ook op een cp1252-console (#353).
OPSTARTMELDING = (
    "Foutmeldingen staan aan: bij een crash gaan technische foutgegevens "
    "(fouttype, regelnummers, versie, besturingssysteem) zonder data, paden of "
    f"namen naar GlitchTip. Uitzetten: {ENV_UIT}=1 of {ENV_DSN} leeg laten."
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

# Instelling en client van de laatste geslaagde init: Streamlit draait
# app/main.py bij elke interactie opnieuw, dat mag geen nieuwe client geven.
_actieve_instelling: tuple[str, str, str] | None = None
_client: Any = None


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


def _init_argumenten(dsn: str, omgeving: str, pakket: str) -> dict[str, Any]:
    from sentry_sdk.integrations.atexit import AtexitIntegration
    from sentry_sdk.integrations.dedupe import DedupeIntegration
    from sentry_sdk.integrations.excepthook import ExcepthookIntegration

    return {
        "dsn": dsn,
        "release": _versie(pakket),
        "environment": omgeving,
        "send_default_pii": False,
        "include_local_variables": False,
        "include_source_context": False,
        "max_breadcrumbs": 0,
        "max_request_body_size": "never",
        "traces_sample_rate": 0,
        "auto_session_tracking": False,
        "send_client_reports": False,
        "shutdown_timeout": AFSLUITTIJD,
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


def meld_fout(fout: BaseException) -> None:
    """Meldt een onverwachte fout; doet niets als meldingen uit staan."""
    if _actieve_instelling is None:
        return
    try:
        import sentry_sdk

        sentry_sdk.capture_exception(fout)
    except Exception:
        return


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


def _schone_uitzondering(uitzondering: dict[str, Any]) -> dict[str, Any]:
    fouttype = str(uitzondering["type"])
    # Het bericht zelf (str(fout)) noemt paden en waarden: alleen het type.
    schoon: dict[str, Any] = {"type": fouttype, "value": fouttype}
    if isinstance(uitzondering.get("module"), str):
        schoon["module"] = uitzondering["module"]
    mechanisme = uitzondering.get("mechanism") or {}
    schoon["mechanism"] = {
        k: mechanisme[k]
        for k in _MECHANISME_VELDEN
        if isinstance(mechanisme.get(k), _SCALAIR)
    }
    frames = (uitzondering.get("stacktrace") or {}).get("frames") or []
    schoon["stacktrace"] = {"frames": [_schoon_frame(f) for f in frames]}
    return schoon


def scrub(event: dict[str, Any], _hint: dict[str, Any]) -> dict[str, Any] | None:
    """``before_send``: bouw een nieuw event uit een allowlist, of laat het vallen.

    Alleen events met een uitzondering gaan mee; bij elke fout hier gaat er
    niets mee (fail-closed).
    """
    try:
        uitzonderingen = event["exception"]["values"]
        if not isinstance(uitzonderingen, list) or not uitzonderingen:
            return None
        schoon: dict[str, Any] = {
            k: event[k]
            for k in ("event_id", "timestamp", "level", "platform")
            if isinstance(event.get(k), _SCALAIR)
        }
        if isinstance(event.get("release"), str):
            schoon["release"] = event["release"]
        if event.get("environment") in OMGEVINGEN:
            schoon["environment"] = event["environment"]
        sdk = event.get("sdk") or {}
        schoon["sdk"] = {
            k: sdk[k] for k in ("name", "version") if isinstance(sdk.get(k), str)
        }
        schoon["contexts"] = {
            "os": {"name": platform.system(), "version": platform.release()},
            "runtime": {
                "name": platform.python_implementation(),
                "version": platform.python_version(),
            },
        }
        schoon["exception"] = {
            "values": [_schone_uitzondering(u) for u in uitzonderingen]
        }
        return schoon
    except Exception:
        return None
