# Bijdragen

## Werkwijze
- Eén branch en één PR per issue (`fix/<nr>-<slug>`), vanaf `main`.
- Test-first: eerst een falende test, dan de fix.
- Vóór de PR: `MBO_PSEUDONIMISERING_SALT="ci-test-key-do-not-use-in-production" uv run pytest`,
  `uv run ruff check .`, `uv run ty check` en `uv run --group docs zensical build --strict`.
- Pas de demodata in `data/*/demo/` nooit aan; gebruik synthetische fixtures in `tests/`.

## Diagrammen
De docs-site laadt geen Mermaid-JavaScript (geen CDN, werkt offline). Diagrammen
staan als Mermaid-bron in `docs/diagrammen/*.mmd`; de pagina's tonen de SVG ernaast.

- Na een wijziging in een `.mmd`: `scripts/render-mermaid.sh`. Het script gebruikt
  `npx` met de gepinde `@mermaid-js/mermaid-cli@12.2.0` en heeft dus Node en
  Chromium/Chrome nodig (`PUPPETEER_EXECUTABLE_PATH` wijst naar een eigen Chrome).
- Kleuren en lettertype (Npuls) staan in `docs/diagrammen/mermaid-config.json`.
- Commit de SVG samen met de `.mmd`. Elke SVG bevat de SHA-256 van zijn bron;
  `tests/test_docs_diagrammen.py` faalt als SVG en bron niet bij elkaar passen.
- Een pagina neemt het diagram op als afbeelding met een Nederlandse alt-tekst:
  `![Beschrijving van het diagram](../diagrammen/<naam>.svg)`.

## Releases
Een release ontstaat alleen door een `v*`-tag op `main` te pushen:

1. PR die `version` in `pyproject.toml` ophoogt → merge naar `main`.
2. Wacht tot CI en Docs op `main` groen zijn.
3. `git fetch && git tag vX.Y.Z origin/main && git push origin vX.Y.Z`.

`.github/workflows/release.yml` weigert de release als de tag niet op `main` staat,
niet gelijk is aan de pyproject-versie, of als CI of Docs voor die commit niet groen
is. De release-notes worden gegenereerd uit de gemergde PR's sinds de vorige tag.
Maak releases dus nooit handmatig met `gh release create`.
