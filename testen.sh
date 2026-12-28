#!/usr/bin/env bash
# Prüft alles auf dem eigenen Rechner, so wie GitHub: Ubuntu 22.04 (Linux Mint 21) und 24.04 (Linux Mint 22).
# Kostet kein GitHub-Guthaben. Braucht nur Docker und etwa eine Stunde.
#   ./testen.sh                       alles auf beiden Ständen
#   ./testen.sh 22.04                 nur ein Stand
#   ./testen.sh 22.04 test_monk.py    nur bestimmte Tests
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
staende=(22.04 24.04)
nummer=()
case "${1:-}" in 22.04|24.04) staende=("$1"); shift ;; esac
teil="${*:-.}"
docker info >/dev/null 2>&1 || { echo "Docker läuft nicht. Installieren: sudo apt install docker.io, danach: sudo ./testen.sh" >&2; exit 1; }

# Testvideos bestandener Tests werden gleich wieder gelöscht. Etwas Platz braucht es trotzdem.
frei="$(docker run --rm ubuntu:24.04 df --output=avail -BG / | tail -n 1 | tr -dc 0-9)"
[ "$frei" -ge 10 ] || { echo "Zu wenig Platz: $frei GB frei, nötig sind 10 GB." >&2; exit 1; }

# Nur nötig, wo das Internet über einen Umweg läuft
netz=()
for v in http_proxy https_proxy no_proxy HTTP_PROXY HTTPS_PROXY NO_PROXY; do [ -z "${!v:-}" ] || netz+=(-e "$v"); done
if [ -n "${SSL_CERT_FILE:-}" ]; then
  netz+=(-v "$SSL_CERT_FILE:/zertifikate.pem:ro" -e SSL_CERT_FILE=/zertifikate.pem -e PIP_CERT=/zertifikate.pem -e REQUESTS_CA_BUNDLE=/zertifikate.pem)
fi

# Beide Stände laufen gleichzeitig und teilen sich die Kerne
kerne=$(( $(nproc) / ${#staende[@]} )); [ "$kerne" -ge 1 ] || kerne=1
ablage="$(mktemp -d)"
geprueft="$(git rev-parse HEAD 2>/dev/null || true)"; [ -z "$(git status --porcelain 2>/dev/null)" ] || geprueft=""

pruefe() {
  local stand="$1"
  # Geprüft wird, was git kennt, samt noch nicht gespeicherter Änderungen. Der Projektordner selbst bleibt unberührt.
  git ls-files -z --cached --others --exclude-standard | while IFS= read -r -d '' f; do [ ! -e "$f" ] || printf '%s\0' "$f"; done \
    | tar --null -T - -c | docker run --rm -i --network host -v monk-pip:/pip "${netz[@]}" -e "TEIL=$teil" -e "KERNE=$kerne" "ubuntu:$stand" bash -euc '
      export DEBIAN_FRONTEND=noninteractive
      apt-get update -qq && apt-get install -yqq ffmpeg python3-venv git libatomic1 >/dev/null 2>&1
      useradd -m pruefer
      mkdir /home/pruefer/monk && tar -x -C /home/pruefer/monk --no-same-owner
      # Ein Browser für tests/test_browser.py, beim nächsten Mal liegt er schon da. Geht das nicht, werden nur diese Tests übersprungen.
      export PLAYWRIGHT_BROWSERS_PATH=/pip/browser BROWSER=""
      python3 -m venv /tmp/pw && PIP_CACHE_DIR=/pip /tmp/pw/bin/pip install -q "playwright>=1.45,<2" && /tmp/pw/bin/playwright install --with-deps chromium >/tmp/pw.log 2>&1 \
        && BROWSER="playwright==$(/tmp/pw/bin/pip show playwright | sed -n "s/^Version: //p")" || { echo "Ohne Browser, tests/test_browser.py wird übersprungen."; tail -n 3 /tmp/pw.log || true; }
      chown -R pruefer /home/pruefer /pip
      export HOME=/home/pruefer PIP_CACHE_DIR=/pip
      cd /home/pruefer/monk
      exec setpriv --reuid pruefer --regid pruefer --clear-groups bash -euc "
        ffmpeg -version | head -1; python3 -V
        ./install.sh
        .venv/bin/pip install -q pytest pytest-xdist \"ruff>=0.6,<1\" $BROWSER
        .venv/bin/ruff check .
        cd tests && ../.venv/bin/python -m pytest -q --tb=short -o tmp_path_retention_policy=failed -n \$KERNE --dist worksteal \$TEIL"'
}

for stand in "${staende[@]}"; do
  echo "Ubuntu $stand läuft. Mitlesen: tail -f $ablage/$stand.log"
  pruefe "$stand" > "$ablage/$stand.log" 2>&1 &
  nummer[${stand%.*}]=$!
done
schlecht=()
for stand in "${staende[@]}"; do
  if wait "${nummer[${stand%.*}]}"; then
    echo "Ubuntu $stand: alles grün. $(tail -n 1 "$ablage/$stand.log")"
  else
    schlecht+=("$stand"); echo "Ubuntu $stand: NICHT grün"; tail -n 60 "$ablage/$stand.log"
  fi
done
[ ${#schlecht[@]} -eq 0 ] || { echo "Fehler auf: ${schlecht[*]}. Alles steht in $ablage"; exit 1; }
# monk aktualisieren holt nur Stände mit so einer Marke
if [ "${#staende[@]}" = 2 ] && [ "$teil" = . ] && [ -n "$geprueft" ]; then
  n=1; while git rev-parse -q --verify "refs/tags/geprueft-$(date -u +%F)-$n" >/dev/null; do n=$((n + 1)); done
  echo "Ist das auf main, bekommt es eine Marke: git tag geprueft-$(date -u +%F)-$n ${geprueft:0:12} && git push origin geprueft-$(date -u +%F)-$n"
fi
