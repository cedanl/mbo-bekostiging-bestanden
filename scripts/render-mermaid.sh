#!/usr/bin/env bash
# Rendert elke Mermaid-bron in docs/diagrammen/*.mmd naar een SVG ernaast (#451).
#
# De docs-site laadt geen Mermaid-JavaScript (geen CDN, werkt offline); de
# pagina's tonen de vooraf gerenderde SVG. Commit de SVG samen met de .mmd.
#
# Gebruik:  scripts/render-mermaid.sh
# Vereist:  Node (npx) en Chromium/Chrome voor puppeteer. Staat Chrome al
#           ergens, wijs er dan naar met PUPPETEER_EXECUTABLE_PATH.
#
# Elke SVG krijgt een commentaar met de SHA-256 van zijn bron;
# tests/test_docs_diagrammen.py faalt als die niet meer bij de .mmd past.
set -euo pipefail

# Gepind: de SVG-uitvoer verschilt per versie. Ophogen = alles opnieuw renderen.
MERMAID_CLI_VERSIE="12.2.0"

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIAGRAMMEN="$REPO/docs/diagrammen"
MERMAID_CONFIG="$DIAGRAMMEN/mermaid-config.json"
PUPPETEER_CONFIG="$REPO/scripts/puppeteer-config.json"

sha256() {
  if command -v sha256sum >/dev/null; then
    sha256sum "$1" | cut -d' ' -f1
  else
    shasum -a 256 "$1" | cut -d' ' -f1
  fi
}

shopt -s nullglob
bronnen=("$DIAGRAMMEN"/*.mmd)
if [ ${#bronnen[@]} -eq 0 ]; then
  echo "Geen .mmd-bestanden in $DIAGRAMMEN" >&2
  exit 1
fi

for bron in "${bronnen[@]}"; do
  svg="${bron%.mmd}.svg"
  npx --yes "@mermaid-js/mermaid-cli@$MERMAID_CLI_VERSIE" \
    --quiet \
    --input "$bron" \
    --output "$svg" \
    --configFile "$MERMAID_CONFIG" \
    --puppeteerConfigFile "$PUPPETEER_CONFIG" \
    --backgroundColor transparent
  printf '\n<!-- bron-sha256: %s -->\n' "$(sha256 "$bron")" >>"$svg"
  echo "Gerenderd: ${svg#"$REPO"/}"
done
