"""Foutmeldingen aan GlitchTip: opt-in, zonder data (#484), met structuur (#486).

Alle DSN's hier zijn nep; het transport vangt de enveloppen op, er gaat niets
over het netwerk behalve bij de onbereikbare host van criterium 5 (#484).
"""

import getpass
import importlib.metadata
import json
import os
import platform
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import sentry_sdk
from sentry_sdk.integrations.dedupe import DedupeIntegration
from sentry_sdk.transport import Transport
from streamlit.testing.v1 import AppTest

import mbo_bekostiging_bestanden.cli as cli
from mbo_bekostiging_bestanden import foutmelding
from mbo_bekostiging_bestanden.foutmelding import (
    ENV_DSN,
    ENV_OMGEVING,
    ENV_UIT,
    OPSTARTMELDING,
    STAPPEN,
    begin_opdracht,
    init_foutmelding,
    klasse,
    markeer,
    meld_fout,
    scrub,
    stap,
    zet_context,
)

NEP_DSN = "https://nepsleutel@glitchtip.invalid/1"
# Herkenbaar in elke serialisatie: komt in pad, inhoud, hostnaam en gebruiker.
TEKST = "VERKLIKKER7319"
_MAIN = str(Path(__file__).parents[1] / "app" / "main.py")
_DEMO_RO = (
    Path(__file__).parents[1] / "data/01-raw/demo/h15/RO_21CY_20250730_20250731.csv"
)
_DEMO_TBGI = (
    Path(__file__).parents[1] / "data/01-raw/demo/h16/TBGI_25LX_2027_20251124.XML"
)
_SALT = "ci-test-key-do-not-use-in-production"
_KLASSE = re.compile(r"0|10*-9+")


class VangTransport(Transport):
    """Houdt de enveloppen vast in plaats van ze te versturen."""

    def __init__(self, options=None):
        super().__init__(options)
        self.enveloppen = []

    def capture_envelope(self, envelope):
        self.enveloppen.append(envelope)

    @property
    def events(self):
        return [e.get_event() for e in self.enveloppen if e.get_event()]

    def json(self) -> str:
        return b"".join(e.serialize() for e in self.enveloppen).decode("utf-8")


@pytest.fixture(autouse=True)
def schone_sentry(monkeypatch):
    """Elke test begint zonder GlitchTip-env en zonder actieve client."""
    for naam in (ENV_DSN, ENV_UIT, ENV_OMGEVING):
        monkeypatch.delenv(naam, raising=False)
    monkeypatch.setattr(foutmelding, "_actieve_instelling", None)
    monkeypatch.setattr(foutmelding, "_client", None)
    monkeypatch.setattr(foutmelding, "_context", {})
    monkeypatch.setattr(foutmelding, "_stappen", [])
    monkeypatch.setattr(foutmelding, "_duur", {})
    monkeypatch.setattr(foutmelding, "_pogingen", {})
    yield
    sentry_sdk.get_client().close(timeout=0)
    sentry_sdk.get_global_scope().set_client(None)
    DedupeIntegration.reset_last_seen()


@pytest.fixture
def init_args(monkeypatch):
    """Vervangt ``sentry_sdk.init`` door een opnemer van de argumenten."""
    aanroepen = []
    monkeypatch.setattr(sentry_sdk, "init", lambda *a, **kw: aanroepen.append(kw))
    return aanroepen


@pytest.fixture
def vang(monkeypatch):
    """Echte init, maar met het vangtransport in plaats van HTTP."""
    transport = VangTransport()
    echte_init = sentry_sdk.init

    def init(*args, **kwargs):
        kwargs["transport"] = transport
        return echte_init(*args, **kwargs)

    monkeypatch.setattr(sentry_sdk, "init", init)
    monkeypatch.setenv(ENV_DSN, NEP_DSN)
    return transport


def _draai_cli(monkeypatch, *argv: str) -> None:
    monkeypatch.setattr(sys, "argv", ["mbo", *argv])
    cli.main()


def _exitcode(monkeypatch, *argv: str) -> int | str | None:
    """Draai de CLI tot de ``SystemExit`` van een netjes gemelde fout."""
    with pytest.raises(SystemExit) as exit_info:
        _draai_cli(monkeypatch, *argv)
    return exit_info.value.code


def _crash_op_bestand(pad: Path) -> None:
    inhoud = pad.read_text(encoding="utf-8")
    raise RuntimeError(f"kapot bij {pad}: {inhoud}")


# ---------------------------------------------------------------------------
# 1. Standaard uit
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("waarde", [None, "", "   "])
def test_zonder_dsn_geen_init_en_geen_melding(monkeypatch, init_args, capsys, waarde):
    if waarde is not None:
        monkeypatch.setenv(ENV_DSN, waarde)
    assert init_foutmelding() is False
    assert init_args == []
    assert capsys.readouterr() == ("", "")


def test_cli_zonder_dsn_ongewijzigde_melding_en_exitcode(
    monkeypatch, init_args, capsys, tmp_path
):
    with pytest.raises(SystemExit) as exit_info:
        _draai_cli(monkeypatch, "verwerk", str(tmp_path / "bestaat-niet.csv"), "uit")
    assert exit_info.value.code == 1
    uit, fout = capsys.readouterr()
    assert uit == ""
    assert fout.startswith("mbo verwerk: ")
    assert "GlitchTip" not in fout
    assert init_args == []


# ---------------------------------------------------------------------------
# 2. Precies één event met release, omgeving en besturingssysteem
# ---------------------------------------------------------------------------


def test_crash_in_cli_geeft_precies_een_event(monkeypatch, vang, tmp_path):
    bron = tmp_path / "bron.csv"
    bron.write_text("x", encoding="utf-8")
    monkeypatch.setattr(cli, "_verwerk", lambda args: _crash_op_bestand(args.source))

    with pytest.raises(RuntimeError):
        _draai_cli(monkeypatch, "verwerk", str(bron), str(tmp_path / "uit"))

    [event] = vang.events
    [uitzondering] = event["exception"]["values"]
    assert uitzondering["type"] == "RuntimeError"
    versie = importlib.metadata.version("mbo-bekostiging-bestanden")
    assert event["release"] == f"mbo-bekostiging-bestanden@{versie}"
    assert event["contexts"]["app"]["app_version"] == versie
    assert event["environment"] == "lokaal"
    assert event["contexts"]["os"]["name"] == platform.system()


@pytest.mark.parametrize(
    ("waarde", "verwacht"),
    [("test", "test"), (" Productie ", "productie"), ("staging", "lokaal")],
)
def test_omgeving_uit_env_met_terugval_op_lokaal(monkeypatch, vang, waarde, verwacht):
    monkeypatch.setenv(ENV_OMGEVING, waarde)
    assert init_foutmelding() is True
    try:
        raise KeyError("x")
    except KeyError as fout:
        meld_fout(fout)
    [event] = vang.events
    assert event["environment"] == verwacht


def test_een_ingevangen_fout_gaat_mee_als_handled(monkeypatch, vang, capsys, tmp_path):
    """Gebruikersfouten gaan sinds #486 mee, met foutcode en zonder bericht.

    Exitcode en stderr blijven zoals ze waren.
    """
    ontbreekt = tmp_path / f"RO_{TEKST}.csv"
    assert _exitcode(monkeypatch, "verwerk", str(ontbreekt), "uit") == 1
    assert capsys.readouterr().err.splitlines()[-1].startswith("mbo verwerk: ")
    [event] = vang.events
    assert event["tags"]["handled"] == "true"
    assert event["tags"]["categorie"] == "invoer"
    assert event["tags"]["foutcode"] == "bestand_niet_gevonden"
    assert event["exception"]["values"][-1]["mechanism"]["handled"] is True
    assert TEKST not in vang.json()


# ---------------------------------------------------------------------------
# 3. Init-argumenten
# ---------------------------------------------------------------------------


def test_init_argumenten_sturen_geen_persoonsgegevens(monkeypatch, init_args):
    monkeypatch.setenv(ENV_DSN, NEP_DSN)
    assert init_foutmelding() is True
    [kw] = init_args
    assert kw["dsn"] == NEP_DSN
    assert kw["send_default_pii"] is False
    assert kw["include_local_variables"] is False
    assert kw["include_source_context"] is False
    assert kw["max_breadcrumbs"] == 0
    assert kw["in_app_include"] == ["mbo_bekostiging_bestanden"]
    assert kw["max_request_body_size"] == "never"
    assert kw["traces_sample_rate"] == 0
    assert kw["shutdown_timeout"] <= 2
    assert kw["default_integrations"] is False
    assert kw["before_send"] is scrub
    assert kw["before_breadcrumb"]({"message": "x"}, {}) is None
    namen = {type(i).__name__ for i in kw["integrations"]}
    assert namen == {"AtexitIntegration", "DedupeIntegration", "ExcepthookIntegration"}


# ---------------------------------------------------------------------------
# 4. Geen data, paden, gebruikersnamen of lokale variabelen in het event
# ---------------------------------------------------------------------------


def test_event_bevat_geen_data_paden_of_namen(monkeypatch, vang, tmp_path):
    echte_home, echte_gebruiker = str(Path.home()), getpass.getuser()
    home = tmp_path / f"home-{TEKST}"
    bron = home / f"map-{TEKST}" / f"levering-{TEKST}.csv"
    bron.parent.mkdir(parents=True)
    bron.write_text(f"PER;{TEKST};123456789\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USER", f"gebruiker-{TEKST}")
    monkeypatch.setattr(socket, "gethostname", lambda: f"host-{TEKST}")
    monkeypatch.setattr(cli, "_verwerk", lambda args: _crash_op_bestand(args.source))

    with pytest.raises(RuntimeError):
        _draai_cli(monkeypatch, "verwerk", str(bron), str(home / "uit"))

    tekst = vang.json()
    assert TEKST not in tekst
    assert str(tmp_path) not in tekst
    assert echte_home not in tekst
    assert echte_gebruiker not in json.dumps(vang.events)
    assert "123456789" not in tekst
    assert '"vars"' not in tekst
    assert "server_name" not in tekst

    [event] = vang.events
    [uitzondering] = event["exception"]["values"]
    assert uitzondering["value"] == "RuntimeError"
    frames = uitzondering["stacktrace"]["frames"]
    assert frames
    for frame in frames:
        assert set(frame) <= {"filename", "module", "function", "lineno", "in_app"}
        assert not Path(frame["filename"]).is_absolute()
        assert ":\\" not in frame["filename"]
    assert any(
        f["filename"] == "mbo_bekostiging_bestanden/cli.py"
        and f["function"] == "main"
        and isinstance(f["lineno"], int)
        for f in frames
    )


def test_scrub_laat_een_event_zonder_uitzondering_vallen():
    assert scrub({"message": f"bericht {TEKST}", "level": "info"}, {}) is None


def test_scrub_laat_een_onleesbaar_event_vallen():
    assert scrub({"exception": {"values": "geen lijst"}}, {}) is None


def test_scrub_korte_pad_van_windows_en_onbekende_module():
    event = {
        "event_id": "a" * 32,
        "exception": {
            "values": [
                {
                    "type": "OSError",
                    "value": rf"C:\Users\{TEKST}\bestand.csv",
                    "stacktrace": {
                        "frames": [
                            {
                                "abs_path": rf"C:\Users\{TEKST}\pkg\sub\mod.py",
                                "filename": rf"C:\Users\{TEKST}\pkg\sub\mod.py",
                                "module": "pkg.sub.mod",
                                "function": "f",
                                "lineno": 3,
                                "vars": {"x": TEKST},
                                "context_line": TEKST,
                            },
                            {
                                "abs_path": f"/home/{TEKST}/los.py",
                                "module": "__main__",
                                "function": "<module>",
                                "lineno": 1,
                            },
                        ]
                    },
                }
            ]
        },
    }
    schoon = scrub(event, {})
    assert schoon is not None
    assert TEKST not in json.dumps(schoon)
    frames = schoon["exception"]["values"][0]["stacktrace"]["frames"]
    assert [f["filename"] for f in frames] == ["pkg/sub/mod.py", "los.py"]


# ---------------------------------------------------------------------------
# 5. Onbereikbare host: geen vertraging boven 2 s, geen eigen fout
# ---------------------------------------------------------------------------


def test_onbereikbare_host_vertraagt_afsluiten_hooguit_2_s(monkeypatch, tmp_path):
    # Niet-routeerbaar adres: de verbinding hangt tot de transport-timeout.
    monkeypatch.setenv(ENV_DSN, "http://nepsleutel@10.255.255.1/1")
    bron = tmp_path / "bron.csv"
    bron.write_text("x", encoding="utf-8")
    monkeypatch.setattr(cli, "_verwerk", lambda args: _crash_op_bestand(args.source))

    # De crash blijft de enige uitzondering; de melding voegt er geen toe.
    with pytest.raises(RuntimeError, match="kapot bij"):
        _draai_cli(monkeypatch, "verwerk", str(bron), str(tmp_path / "uit"))

    begin = time.monotonic()
    sentry_sdk.get_client().close()
    # 2 s is de afsluittijd uit de init; de marge vangt een drukke testmachine.
    assert time.monotonic() - begin < 3


def test_init_die_faalt_schakelt_meldingen_stil_uit(monkeypatch, capsys):
    monkeypatch.setenv(ENV_DSN, "geen-geldige-dsn")
    assert init_foutmelding() is False
    assert capsys.readouterr() == ("", "")


# ---------------------------------------------------------------------------
# 6. Opstartmelding en uitzetten
# ---------------------------------------------------------------------------


def test_opstartmelding_is_ascii_en_noemt_uitzetten():
    assert OPSTARTMELDING.isascii()
    assert ENV_UIT in OPSTARTMELDING
    assert ENV_DSN in OPSTARTMELDING


def test_cli_meldt_aan_op_stderr_niet_op_stdout(
    monkeypatch, init_args, capsys, tmp_path
):
    monkeypatch.setenv(ENV_DSN, NEP_DSN)
    with pytest.raises(SystemExit) as exit_info:
        _draai_cli(monkeypatch, "verwerk", str(tmp_path / "bestaat-niet.csv"), "uit")
    assert exit_info.value.code == 1
    uit, fout = capsys.readouterr()
    assert uit == ""
    regels = fout.splitlines()
    assert regels[0] == OPSTARTMELDING
    assert regels[-1].startswith("mbo verwerk: ")
    assert len(init_args) == 1


@pytest.mark.parametrize("waarde", ["1", "ja", "true", "Yes"])
def test_uit_schakelt_meldingen_uit_ook_met_dsn(
    monkeypatch, init_args, capsys, tmp_path, waarde
):
    monkeypatch.setenv(ENV_DSN, NEP_DSN)
    monkeypatch.setenv(ENV_UIT, waarde)
    assert init_foutmelding() is False
    with pytest.raises(SystemExit):
        _draai_cli(monkeypatch, "verwerk", str(tmp_path / "bestaat-niet.csv"), "uit")
    assert OPSTARTMELDING not in capsys.readouterr().err
    assert init_args == []


@pytest.mark.parametrize("waarde", ["", "0", "nee", "false"])
def test_uit_met_onwaar_laat_meldingen_aan(monkeypatch, init_args, waarde):
    monkeypatch.setenv(ENV_DSN, NEP_DSN)
    monkeypatch.setenv(ENV_UIT, waarde)
    assert init_foutmelding() is True


def test_app_toont_opstartmelding_alleen_als_meldingen_aan_staan(
    monkeypatch, init_args
):
    uit = AppTest.from_file(_MAIN, default_timeout=120)
    uit.run()
    assert OPSTARTMELDING not in [c.value for c in uit.caption]

    monkeypatch.setenv(ENV_DSN, NEP_DSN)
    aan = AppTest.from_file(_MAIN, default_timeout=120)
    aan.run()
    assert OPSTARTMELDING in [c.value for c in aan.sidebar.caption]


def test_app_meldt_een_crash_in_een_pagina(monkeypatch, vang):
    import _utils

    def crash():
        raise RuntimeError(f"pad {TEKST}")

    monkeypatch.setattr(_utils, "prepared_dir", crash)
    app = AppTest.from_file(_MAIN, default_timeout=120)
    app.run()
    assert app.exception
    [event] = vang.events
    assert event["exception"]["values"][0]["type"] == "RuntimeError"
    assert event["tags"]["opdracht"] == "app"
    assert event["tags"]["subopdracht"] == "home"
    assert event["tags"]["handled"] == "false"
    assert TEKST not in vang.json()


# ---------------------------------------------------------------------------
# 7. Eén plek, idempotent
# ---------------------------------------------------------------------------


def test_init_is_idempotent(vang):
    """Streamlit draait main.py bij elke interactie: geen nieuwe client per run."""
    assert init_foutmelding() is True
    client = sentry_sdk.get_client()
    assert init_foutmelding() is True
    assert sentry_sdk.get_client() is client


def test_init_opnieuw_als_de_client_is_vervangen(vang):
    assert init_foutmelding() is True
    sentry_sdk.get_global_scope().set_client(None)
    assert init_foutmelding() is True
    assert sentry_sdk.get_client().is_active()


def test_tweede_init_met_echte_client_meldt_nog_steeds_een_keer(vang):
    assert init_foutmelding() is True
    assert init_foutmelding() is True
    try:
        raise LookupError("x")
    except LookupError as fout:
        meld_fout(fout)
    assert len(vang.events) == 1


# ---------------------------------------------------------------------------
# 8. Zonder sentry-sdk geen crash
# ---------------------------------------------------------------------------


def test_zonder_sentry_sdk_draait_de_tool_gewoon(monkeypatch, capsys, tmp_path):
    monkeypatch.setitem(sys.modules, "sentry_sdk", None)
    monkeypatch.setenv(ENV_DSN, NEP_DSN)
    assert init_foutmelding() is False
    meld_fout(RuntimeError("x"))
    with pytest.raises(SystemExit) as exit_info:
        _draai_cli(monkeypatch, "verwerk", str(tmp_path / "bestaat-niet.csv"), "uit")
    assert exit_info.value.code == 1
    assert OPSTARTMELDING not in capsys.readouterr().err


def test_cli_importeert_sentry_sdk_pas_bij_een_dsn():
    code = (
        "import sys, mbo_bekostiging_bestanden.cli; print('sentry_sdk' in sys.modules)"
    )
    uit = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert uit.stdout.strip() == "False"


@pytest.mark.parametrize("env", [{}, {ENV_DSN: NEP_DSN, ENV_UIT: "1"}])
def test_een_hele_run_importeert_geen_sentry_sdk_als_meldingen_uit_staan(tmp_path, env):
    """Ook na een volledige ``mbo verwerk`` (met haken in pipeline en ingest)."""
    code = (
        "import sys, mbo_bekostiging_bestanden.cli as cli\n"
        f"sys.argv = ['mbo', 'verwerk', {str(_DEMO_RO)!r}, {str(tmp_path / 'uit')!r}]\n"
        "cli.main()\n"
        "print('sentry_sdk' in sys.modules)"
    )
    uit = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=True,
        env={
            **{k: v for k, v in os.environ.items() if not k.startswith("GLITCHTIP_")},
            "MBO_PSEUDONIMISERING_SALT": _SALT,
            **env,
        },
    )
    assert uit.stdout.splitlines()[-1] == "False"


# ---------------------------------------------------------------------------
# #486: structurele context, zonder gegevens
# ---------------------------------------------------------------------------

_TAGS = {
    "opdracht",
    "subopdracht",
    "bestandstype",
    "codering",
    "foutcode",
    "categorie",
    "stap",
    "handled",
}
_EVENTVELDEN = {
    "event_id",
    "timestamp",
    "level",
    "platform",
    "release",
    "environment",
    "sdk",
    "exception",
    "tags",
    "contexts",
    "breadcrumbs",
    "fingerprint",
}


def _ro_regels() -> list[str]:
    return _DEMO_RO.read_text(encoding="utf-8").splitlines()


# Velden van een ISP-regel tot en met Niveau; IndicatieBekostigbaar (verplicht)
# en verder ontbreken dan (ro_schema.toml).
_ISP_ZONDER_INDICATIE = 8


def _zonder_indicatie(regel: str) -> str:
    return ";".join(regel.split(";")[:_ISP_ZONDER_INDICATIE])


def _afgekapt() -> bytes:
    """Afgebroken midden in regel 5 (een ISP-regel), zoals bij een halve kopie."""
    regels = _ro_regels()
    return ("\n".join(regels[:4]) + "\n" + regels[4][:5]).encode("utf-8")


def _verkeerde_codering() -> bytes:
    return _DEMO_RO.read_text(encoding="utf-8").encode("utf-16")


def _ontbrekende_kolom() -> bytes:
    """Elke ISP-regel mist de verplichte kolom IndicatieBekostigbaar en wat volgt;
    de eerste ISP-regel is regel 4."""
    regels = [_zonder_indicatie(r) if r.startswith("ISP;") else r for r in _ro_regels()]
    return ("\n".join(regels) + "\n").encode("utf-8")


def _cli_event(monkeypatch, vang, tmp_path, inhoud: bytes, naam: str) -> dict:
    """Draai ``mbo verwerk`` op een synthetisch bestand en geef het ene event."""
    bron = tmp_path / naam
    bron.write_bytes(inhoud)
    monkeypatch.setenv("MBO_PSEUDONIMISERING_SALT", _SALT)
    assert _exitcode(monkeypatch, "verwerk", str(bron), str(tmp_path / "uit")) == 1
    [event] = vang.events
    return event


# Criterium 1: tags en contexten -------------------------------------------


def test_event_bevat_de_toegestane_tags_en_contexten(monkeypatch, vang, tmp_path):
    event = _cli_event(monkeypatch, vang, tmp_path, _ontbrekende_kolom(), _DEMO_RO.name)

    assert set(event) <= _EVENTVELDEN
    assert set(event["tags"]) == _TAGS
    assert event["tags"] == {
        "opdracht": "mbo",
        "subopdracht": "verwerk",
        "bestandstype": "ro",
        "codering": "utf-8-sig",
        "foutcode": "regel_past_niet",
        "categorie": "invoer",
        "stap": "ingest",
        "handled": "true",
    }
    contexten = event["contexts"]
    assert set(contexten) == {"app", "runtime", "os", "device", "invoer", "verloop"}
    assert {"app_name", "app_version", "installatie"} <= set(contexten["app"])
    assert {"name", "version", "bibliotheken"} <= set(contexten["runtime"])
    assert "polars" in contexten["runtime"]["bibliotheken"]
    assert {"name", "version"} <= set(contexten["os"])
    assert {"arch", "cpu_aantal"} <= set(contexten["device"])
    assert set(contexten["invoer"]) == {
        "fmt",
        "persoonsverwerking",
        "kwaliteitsfouten_toegestaan",
        "bestandstype",
        "grootte_bytes",
        "pve_versie",
        "codering",
        "regels",
        "kolommen",
        "regelnummer",
        "recordtype",
    }
    assert {
        "opdracht",
        "subopdracht",
        "pogingen",
        "foutcode",
        "categorie",
        "handled",
        "falende_stap",
        "keten",
        "duur",
    } <= set(contexten["verloop"])
    stappen = [b["message"] for b in event["breadcrumbs"]["values"]]
    assert stappen == ["detecteer_bestandstype", "controleer_doel", "ingest"]
    assert set(stappen) <= set(STAPPEN)
    assert event["fingerprint"] == [
        "ValueError",
        "mbo_bekostiging_bestanden.ingest",
        "_passende_layout",
    ]


# Criterium 2: lektest -------------------------------------------------------


def test_lektest_kanaries_in_invoer_argumenten_env_en_bericht(
    monkeypatch, vang, tmp_path
):
    email = f"{TEKST.lower()}@voorbeeld.nl"
    vraag = f"hoeveel studenten {TEKST.lower()} zijn er"
    home = tmp_path / f"home-{TEKST}"
    bron = home / f"map-{TEKST}" / f"RO_{TEKST}_20250101_20251231.csv"
    bron.parent.mkdir(parents=True)
    regels = _ro_regels()
    # Onbekend recordtype: de cel staat letterlijk in het foutbericht.
    regels[3] = f"{TEKST};{email};{vraag};123456789"
    bron.write_text("\n".join(regels) + "\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USER", f"gebruiker-{TEKST}")
    monkeypatch.setenv("LOGNAME", f"gebruiker-{TEKST}")
    monkeypatch.setenv("EMAIL", email)
    monkeypatch.setenv("MBO_VRAAG", vraag)
    monkeypatch.setenv("MBO_PSEUDONIMISERING_SALT", _SALT)
    monkeypatch.setattr(socket, "gethostname", lambda: f"host-{TEKST}")

    uitmap = home / f"uit-{TEKST}"
    assert _exitcode(monkeypatch, "verwerk", str(bron), str(uitmap)) == 1
    tekst = vang.json()
    for kanarie in (TEKST, TEKST.lower(), email, "voorbeeld.nl", str(tmp_path)):
        assert kanarie not in tekst
    assert "123456789" not in tekst
    [event] = vang.events
    assert event["tags"]["foutcode"] == "onbekend_recordtype"
    assert event["contexts"]["invoer"]["regelnummer"] == 4
    assert event["exception"]["values"][-1]["value"] == "ValueError"


def test_niet_toegestane_velden_komen_er_niet_door(vang):
    assert init_foutmelding() is True
    begin_opdracht("mbo", "verwerk")
    sentry_sdk.set_tag("geheim", TEKST)
    sentry_sdk.set_context("geheim", {"waarde": TEKST})
    sentry_sdk.set_extra("geheim", TEKST)
    sentry_sdk.set_user({"email": f"{TEKST}@voorbeeld.nl", "username": TEKST})
    sentry_sdk.add_breadcrumb(message=TEKST, category=TEKST)
    zet_context(f"geheim_{TEKST}", TEKST)
    zet_context("codering", TEKST)
    zet_context("regels", TEKST)
    zet_context("bestandstype", TEKST)
    # Wat buiten zet_context in de context belandt, toetst scrub opnieuw.
    foutmelding._context["geheim"] = TEKST
    foutmelding._context["opdracht"] = TEKST
    foutmelding._stappen.append(TEKST)
    foutmelding._duur[TEKST] = TEKST

    try:
        with stap("ingest"):
            raise ValueError(f"bericht {TEKST}")
    except ValueError as fout:
        markeer(fout, foutcode=TEKST, regelnummer=TEKST, geheim=TEKST)
        markering = getattr(fout, foutmelding._MARKERING)
        markering["recordtype"] = TEKST
        markering["geheim"] = TEKST
        meld_fout(fout)

    assert TEKST not in vang.json()
    [event] = vang.events
    assert set(event) <= _EVENTVELDEN
    assert set(event["tags"]) <= _TAGS
    assert "opdracht" not in event["tags"]
    assert set(event["contexts"]) == {
        "app",
        "runtime",
        "os",
        "device",
        "invoer",
        "verloop",
    }
    assert [b["message"] for b in event["breadcrumbs"]["values"]] == ["ingest"]
    assert event["exception"]["values"][-1]["value"] == "ValueError"


@pytest.mark.parametrize(
    "release",
    [
        f"mbo-bekostiging-bestanden@1.0-{TEKST}/x",
        f"mbo-bekostiging-bestanden@{TEKST}",
        "mbo-bekostiging-bestanden@",
        "andere-app@1.0.0",
        "1.0.0",
    ],
)
def test_scrub_weigert_release_met_onverwachte_tekens(release):
    event = {
        "event_id": "c" * 32,
        "release": release,
        "exception": {"values": [{"type": "ValueError", "value": TEKST}]},
    }

    schoon = scrub(event, {})

    assert schoon is not None
    assert "release" not in schoon
    assert TEKST not in json.dumps(schoon)


def test_scrub_laat_release_met_voorvoegsel_door():
    event = {
        "event_id": "c" * 32,
        "release": "mbo-bekostiging-bestanden@4.1.0+dev.a35dd86f",
        "exception": {"values": [{"type": "ValueError", "value": "x"}]},
    }

    schoon = scrub(event, {})

    assert schoon is not None
    assert schoon["release"] == "mbo-bekostiging-bestanden@4.1.0+dev.a35dd86f"


def test_scrub_negeert_velden_buiten_de_allowlist_in_het_event():
    event = {
        "event_id": "b" * 32,
        "release": TEKST,
        "server_name": TEKST,
        "tags": {"geheim": TEKST},
        "extra": {"geheim": TEKST},
        "user": {"email": f"{TEKST}@voorbeeld.nl"},
        "request": {"url": f"https://{TEKST}.nl"},
        "modules": {TEKST: "1.0"},
        "contexts": {"geheim": {"x": TEKST}, "os": {"name": TEKST}},
        "breadcrumbs": {"values": [{"message": TEKST}]},
        "fingerprint": [TEKST],
        "exception": {
            "values": [
                {
                    "type": f"/home/{TEKST}",
                    "value": TEKST,
                    "module": f"/home/{TEKST}",
                    "mechanism": {"type": "generic", "data": {"x": TEKST}},
                    "stacktrace": {"frames": []},
                }
            ]
        },
    }
    schoon = scrub(event, {})
    assert schoon is not None
    assert TEKST not in json.dumps(schoon)
    assert schoon["fingerprint"] == ["Fout", "onbekend"]


# Criterium 3: klassen -------------------------------------------------------


@pytest.mark.parametrize(
    ("aantal", "verwacht"),
    [
        (0, "0"),
        (1, "1-9"),
        (9, "1-9"),
        (10, "10-99"),
        (99, "10-99"),
        (100, "100-999"),
        (999, "100-999"),
        (1000, "1000-9999"),
        (10**9, "1000000000-9999999999"),
    ],
)
def test_klasse_is_een_macht_van_tien(aantal, verwacht):
    assert klasse(aantal) == verwacht


@pytest.mark.parametrize("waarde", [-1, True, 1.5, "10", None])
def test_klasse_weigert_wat_geen_aantal_is(waarde):
    assert klasse(waarde) is None


@pytest.mark.parametrize(
    ("seconden", "verwacht"),
    [(0, "<0.1s"), (0.1, "0.1-1s"), (0.99, "0.1-1s"), (1, "1-10s"), (600, ">=10min")],
)
def test_duur_in_vaste_klassen(seconden, verwacht):
    assert foutmelding._duurklasse(seconden) == verwacht


@pytest.mark.parametrize(
    ("cpu", "verwacht"), [(1, "1"), (2, "2-3"), (7, "4-7"), (8, "8-15"), (64, ">=32")]
)
def test_cpu_aantal_in_vaste_klassen(cpu, verwacht):
    klassen, hoogst = foutmelding._CPU_KLASSEN, foutmelding._CPU_HOOGST
    assert foutmelding._vaste_klasse(cpu, klassen, hoogst) == verwacht


# Criterium 4: fingerprint ---------------------------------------------------


def _fout_hier(bericht: str) -> None:
    raise ValueError(bericht)


def _fout_daar(bericht: str) -> None:
    raise ValueError(bericht)


def _fingerprint_van(vang, functie, bericht: str) -> list[str]:
    try:
        functie(bericht)
    except ValueError as fout:
        meld_fout(fout)
    return vang.events[-1]["fingerprint"]


def test_fingerprint_volgt_de_plek_niet_het_bericht(vang):
    assert init_foutmelding() is True
    hier = _fingerprint_van(vang, _fout_hier, f"pad /home/{TEKST}/a.csv")
    hier_ander_bericht = _fingerprint_van(vang, _fout_hier, "heel ander bericht")
    daar = _fingerprint_van(vang, _fout_daar, "heel ander bericht")

    assert hier == hier_ander_bericht
    assert hier != daar
    assert hier[0] == "ValueError"
    assert hier[-1] == "_fout_hier"
    assert TEKST not in json.dumps(hier)


def test_fingerprint_zonder_in_app_frame_valt_terug_op_de_foutcode(monkeypatch):
    monkeypatch.setattr(
        foutmelding, "_actieve_instelling", (NEP_DSN, "lokaal", foutmelding.PAKKET)
    )
    fout = markeer(KeyError("x"), foutcode="leeg_bestand")
    frame = {"module": "polars.io", "function": "lees", "in_app": False}
    event = {
        "exception": {
            "values": [{"type": "KeyError", "stacktrace": {"frames": [frame]}}]
        }
    }
    schoon = scrub(event, {"exc_info": (KeyError, fout, None)})
    assert schoon is not None
    assert schoon["fingerprint"] == ["KeyError", "leeg_bestand"]


# Criterium 5: uit is uit ----------------------------------------------------


def _tel(monkeypatch) -> dict[str, int]:
    """Vervang klok, bestandsstatistiek en geheugenmeting door tellers."""
    tellers = {"klok": 0, "bestandsgrootte": 0, "geheugen": 0}

    def teller(naam, uitkomst):
        def tel(*_args, **_kwargs):
            tellers[naam] += 1
            return uitkomst

        return tel

    monkeypatch.setattr(foutmelding, "_nu", teller("klok", 0.0))
    monkeypatch.setattr(foutmelding, "_bestandsgrootte", teller("bestandsgrootte", 0))
    monkeypatch.setattr(foutmelding, "_piekgeheugen", teller("geheugen", None))
    return tellers


@pytest.mark.parametrize("env", [{}, {ENV_DSN: NEP_DSN, ENV_UIT: "1"}])
def test_zonder_meldingen_doet_de_contextverzameling_geen_werk(
    monkeypatch, init_args, tmp_path, env
):
    for naam, waarde in env.items():
        monkeypatch.setenv(naam, waarde)
    monkeypatch.setenv("MBO_PSEUDONIMISERING_SALT", _SALT)
    tellers = _tel(monkeypatch)
    bron = tmp_path / _DEMO_RO.name
    bron.write_bytes(_ontbrekende_kolom())

    _draai_cli(monkeypatch, "verwerk", str(_DEMO_RO), str(tmp_path / "goed"))
    assert _exitcode(monkeypatch, "verwerk", str(bron), str(tmp_path / "fout")) == 1

    assert tellers == {"klok": 0, "bestandsgrootte": 0, "geheugen": 0}
    assert init_args == []
    assert foutmelding._context == {}
    assert foutmelding._stappen == []
    assert foutmelding._duur == {}
    assert foutmelding._pogingen == {}


def test_met_meldingen_meten_de_haken_wel(monkeypatch, vang, tmp_path):
    """Tegenproef van de vorige test: dezelfde run, nu met DSN."""
    tellers = _tel(monkeypatch)
    _cli_event(monkeypatch, vang, tmp_path, _ontbrekende_kolom(), _DEMO_RO.name)
    assert all(tellers.values()), tellers


# Criterium 6: echte CLI-runs met synthetische bestanden ---------------------


@pytest.mark.parametrize(
    ("maak", "foutcode", "regelnummer", "codering"),
    [
        (_afgekapt, "regel_past_niet", 5, "utf-8-sig"),
        (_verkeerde_codering, "onbekend_recordtype", 1, "cp1252"),
        (_ontbrekende_kolom, "regel_past_niet", 4, "utf-8-sig"),
    ],
    ids=["afgekapt", "verkeerde-codering", "ontbrekende-kolom"],
)
def test_cli_meldt_een_kapot_bestand_met_zijn_vorm(
    monkeypatch, vang, tmp_path, maak, foutcode, regelnummer, codering
):
    inhoud = maak()
    event = _cli_event(monkeypatch, vang, tmp_path, inhoud, _DEMO_RO.name)

    assert event["tags"]["foutcode"] == foutcode
    assert event["tags"]["stap"] == "ingest"
    assert event["tags"]["codering"] == codering
    invoer = event["contexts"]["invoer"]
    assert invoer["regelnummer"] == regelnummer
    assert invoer["grootte_bytes"] == klasse(len(inhoud))
    for veld in ("grootte_bytes", "regels", "kolommen"):
        assert _KLASSE.fullmatch(invoer[veld]), (veld, invoer[veld])
    assert str(len(inhoud)) not in json.dumps(invoer)
    assert event["contexts"]["verloop"]["falende_stap"] == "ingest"
    assert event["breadcrumbs"]["values"][-1]["message"] == "ingest"


def test_cli_meldt_een_afgekapt_xml_bestand_als_crash(monkeypatch, vang, tmp_path):
    from xml.etree.ElementTree import ParseError

    bron = tmp_path / _DEMO_TBGI.name
    bron.write_bytes(_DEMO_TBGI.read_bytes()[:2000])
    monkeypatch.setenv("MBO_PSEUDONIMISERING_SALT", _SALT)

    with pytest.raises(ParseError):
        _draai_cli(monkeypatch, "verwerk", str(bron), str(tmp_path / "uit"))

    [event] = vang.events
    assert event["tags"]["foutcode"] == "xml_onleesbaar"
    assert event["tags"]["handled"] == "false"
    assert event["tags"]["bestandstype"] == "tbgi"
    assert isinstance(event["contexts"]["invoer"]["regelnummer"], int)
    assert event["fingerprint"][0] == "ParseError"


def test_cli_fingerprint_gelijk_bij_gelijke_plek(monkeypatch, vang, tmp_path):
    """Twee bestanden die op dezelfde regelcontrole stuklopen, groeperen samen."""
    monkeypatch.setenv("MBO_PSEUDONIMISERING_SALT", _SALT)
    vingerafdrukken = []
    for i, inhoud in enumerate(
        (_afgekapt(), _ontbrekende_kolom(), _verkeerde_codering())
    ):
        bron = tmp_path / f"{i}" / _DEMO_RO.name
        bron.parent.mkdir()
        bron.write_bytes(inhoud)
        assert (
            _exitcode(monkeypatch, "verwerk", str(bron), str(tmp_path / f"u{i}")) == 1
        )
        vingerafdrukken.append(vang.events[-1]["fingerprint"])
    afgekapt, kolom, codering = vingerafdrukken
    assert afgekapt == kolom
    assert afgekapt != codering


# Stappen, keten en pogingen -------------------------------------------------


def test_stap_markeert_de_binnenste_falende_stap(vang):
    assert init_foutmelding() is True
    begin_opdracht("mbo", "star")
    with stap("geen_bekende_stap"):
        pass
    try:
        with stap("star"), stap("kwaliteitsrapport"):
            raise KeyError("x")
    except KeyError as fout:
        meld_fout(fout)

    [event] = vang.events
    verloop = event["contexts"]["verloop"]
    assert verloop["falende_stap"] == "kwaliteitsrapport"
    assert set(verloop["duur"]) == {"star", "kwaliteitsrapport"}
    assert [b["message"] for b in event["breadcrumbs"]["values"]] == [
        "star",
        "kwaliteitsrapport",
    ]


def test_keten_bevat_alleen_de_typen(vang):
    assert init_foutmelding() is True
    try:
        try:
            raise KeyError(TEKST)
        except KeyError as oorzaak:
            raise RuntimeError(TEKST) from oorzaak
    except RuntimeError as fout:
        meld_fout(fout)

    [event] = vang.events
    assert event["contexts"]["verloop"]["keten"] == ["KeyError", "RuntimeError"]
    assert TEKST not in vang.json()


def test_pogingen_tellen_per_opdracht(vang):
    assert init_foutmelding() is True
    begin_opdracht("app", "dashboard")
    begin_opdracht("app", "home")
    begin_opdracht("app", "dashboard")
    meld_fout(RuntimeError("x"))

    [event] = vang.events
    assert event["contexts"]["verloop"]["pogingen"] == 2
    assert event["tags"]["subopdracht"] == "dashboard"
