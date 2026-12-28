#!/usr/bin/env bash
# Schreibt pakete.txt und pakete-sprache.txt neu: die genauen Paketversionen samt Prüfsummen, für jedes Python ab 3.10.
# Nur für die Entwicklung, braucht uv (https://docs.astral.sh/uv). Danach ./testen.sh, denn neue Pakete sind neue Fehlerquellen.
# Pakete, die jünger als eine Woche sind, bleiben draußen: Fehlerhafte und untergeschobene fallen meist in den ersten Tagen auf.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
bis="$(date -u -d '-7 days' +%F)"
t="$(mktemp -d)"; trap 'rm -rf "$t"' EXIT
printf 'pip\nsetuptools>=69\n' > "$t/dazu.txt"        # damit richtet sich monk selbst ein
echo "onnxruntime<1.24 ; python_full_version < '3.11'" >> "$t/dazu.txt"        # ab 1.24 gibt es für Python 3.10 nichts Fertiges mehr
schreibe() {
  local ziel="$1"; shift
  uv pip compile -q --universal --python-version 3.10 --generate-hashes --allow-unsafe --no-annotate --no-header --exclude-newer "$bis" "$@" pyproject.toml "$t/dazu.txt" -o "$t/$ziel"
  { echo "# Geprüfte Pakete, geschrieben von ./pakete.sh am $(date -u +%F). Nicht von Hand ändern."; cat "$t/$ziel"; } > "$t/fertig"
  cat "$t/fertig" > "$ziel"
}
schreibe pakete-sprache.txt --extra sprache
grep -v -- '--hash=' "$t/pakete-sprache.txt" | sed 's/ \\$//' > "$t/gleich.txt"
schreibe pakete.txt -c "$t/gleich.txt"
