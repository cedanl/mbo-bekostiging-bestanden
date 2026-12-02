"""Diagrammen in de docs zijn vooraf gerenderde SVG's bij een Mermaid-bron (#451).

De site laadt geen Mermaid-JavaScript (geen CDN, werkt offline). Daarom moet
elke `.mmd` in `docs/diagrammen/` een SVG hebben die bij die bron hoort.
`scripts/render-mermaid.sh` schrijft de SHA-256 van de bron als commentaar in
de SVG; git zet mtimes bij een checkout opnieuw, dus de test vergelijkt die
hash in plaats van bestandsdatums. Node is voor deze test niet nodig.
"""

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
DOCS = ROOT / "docs"
DIAGRAMMEN = DOCS / "diagrammen"

BRON_HASH = re.compile(r"<!-- bron-sha256: ([0-9a-f]{64}) -->")
SVG_VERWIJZING = re.compile(r"\]\(([^)\s]*diagrammen/[^)\s]+\.svg)\)")


def _diagramproblemen(map_: Path) -> list[str]:
    bronnen = {p.stem: p for p in map_.glob("*.mmd")}
    svgs = {p.stem: p for p in map_.glob("*.svg")}
    problemen = [
        f"{naam}.mmd heeft geen {naam}.svg"
        for naam in sorted(bronnen.keys() - svgs.keys())
    ]
    problemen += [
        f"{naam}.svg heeft geen {naam}.mmd"
        for naam in sorted(svgs.keys() - bronnen.keys())
    ]
    for naam in sorted(bronnen.keys() & svgs.keys()):
        gevonden = BRON_HASH.search(svgs[naam].read_text(encoding="utf-8"))
        verwacht = hashlib.sha256(bronnen[naam].read_bytes()).hexdigest()
        if gevonden is None:
            problemen.append(f"{naam}.svg mist het bron-sha256-commentaar")
        elif gevonden.group(1) != verwacht:
            problemen.append(f"{naam}.svg is ouder dan {naam}.mmd (hash wijkt af)")
    return problemen


def _dode_svg_verwijzingen(docs: Path) -> list[str]:
    dood = []
    for pagina in sorted(docs.rglob("*.md")):
        for doel in SVG_VERWIJZING.findall(pagina.read_text(encoding="utf-8")):
            if not (pagina.parent / doel).resolve().is_file():
                dood.append(f"{pagina.relative_to(docs).as_posix()} -> {doel}")
    return dood


def _maak_paar(map_: Path, naam: str, bron: str = "graph TD\n    A --> B\n") -> None:
    (map_ / f"{naam}.mmd").write_text(bron, encoding="utf-8")
    sha = hashlib.sha256(bron.encode("utf-8")).hexdigest()
    (map_ / f"{naam}.svg").write_text(
        f"<svg></svg>\n<!-- bron-sha256: {sha} -->\n", encoding="utf-8"
    )


def test_elke_bron_heeft_een_actuele_svg():
    assert sorted(DIAGRAMMEN.glob("*.mmd")), f"Geen diagrambronnen in {DIAGRAMMEN}"
    assert _diagramproblemen(DIAGRAMMEN) == []


def test_svg_verwijzingen_in_docs_bestaan():
    assert _dode_svg_verwijzingen(DOCS) == []


def test_geen_mermaid_blokken_meer_in_docs():
    met_blok = [
        p.relative_to(DOCS).as_posix()
        for p in DOCS.rglob("*.md")
        if "```mermaid" in p.read_text(encoding="utf-8")
    ]
    assert met_blok == []


def test_ontbrekende_svg_wordt_gemeld(tmp_path):
    (tmp_path / "a.mmd").write_text("graph TD\n", encoding="utf-8")
    assert _diagramproblemen(tmp_path) == ["a.mmd heeft geen a.svg"]


def test_svg_zonder_bron_wordt_gemeld(tmp_path):
    (tmp_path / "a.svg").write_text("<svg></svg>", encoding="utf-8")
    assert _diagramproblemen(tmp_path) == ["a.svg heeft geen a.mmd"]


def test_gewijzigde_bron_maakt_svg_verouderd(tmp_path):
    _maak_paar(tmp_path, "a")
    assert _diagramproblemen(tmp_path) == []
    (tmp_path / "a.mmd").write_text("graph TD\n    A --> C\n", encoding="utf-8")
    assert _diagramproblemen(tmp_path) == ["a.svg is ouder dan a.mmd (hash wijkt af)"]


def test_svg_zonder_hashcommentaar_wordt_gemeld(tmp_path):
    (tmp_path / "a.mmd").write_text("graph TD\n", encoding="utf-8")
    (tmp_path / "a.svg").write_text("<svg></svg>", encoding="utf-8")
    assert _diagramproblemen(tmp_path) == ["a.svg mist het bron-sha256-commentaar"]


def test_dode_svg_verwijzing_wordt_gemeld(tmp_path):
    (tmp_path / "diagrammen").mkdir()
    _maak_paar(tmp_path / "diagrammen", "bestaat")
    (tmp_path / "pagina").mkdir()
    (tmp_path / "pagina" / "p.md").write_text(
        "![goed](../diagrammen/bestaat.svg)\n![fout](../diagrammen/weg.svg)\n",
        encoding="utf-8",
    )
    assert _dode_svg_verwijzingen(tmp_path) == ["pagina/p.md -> ../diagrammen/weg.svg"]
