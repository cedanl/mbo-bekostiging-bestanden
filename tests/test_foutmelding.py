"""Foutmeldingen aan GlitchTip: opt-in, zonder data (#484).

Alle DSN's hier zijn nep; het transport vangt de enveloppen op, er gaat niets
over het netwerk behalve bij de onbereikbare host van criterium 5.
"""

import getpass
import importlib.metadata
import json
import platform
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
    init_foutmelding,
    meld_fout,
    scrub,
)

NEP_DSN = "https://nepsleutel@glitchtip.invalid/1"
# Herkenbaar in elke serialisatie: komt in pad, inhoud, hostnaam en gebruiker.
TEKST = "VERKLIKKER7319"
_MAIN = str(Path(__file__).parents[1] / "app" / "main.py")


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
    assert event["release"] == importlib.metadata.version("mbo-bekostiging-bestanden")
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


def test_een_ingevangen_fout_wordt_niet_gemeld(monkeypatch, vang, capsys, tmp_path):
    """ValueError/FileNotFoundError zijn gebruikersfouten, geen crash."""
    with pytest.raises(SystemExit) as exit_info:
        _draai_cli(monkeypatch, "verwerk", str(tmp_path / "bestaat-niet.csv"), "uit")
    assert exit_info.value.code == 1
    assert capsys.readouterr().err.splitlines()[-1].startswith("mbo verwerk: ")
    assert vang.events == []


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
