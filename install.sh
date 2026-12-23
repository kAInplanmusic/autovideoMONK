#!/usr/bin/env bash
# Installiert autovideoMONK nur für den aktuellen Nutzer. Fragt nie nach root-Rechten.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
rot() { printf '\033[31m%s\033[0m\n' "$*" >&2; }

fehlt=()
command -v ffmpeg  >/dev/null || fehlt+=(ffmpeg)
command -v python3 >/dev/null || fehlt+=(python3)
if command -v python3 >/dev/null; then
  python3 -c 'import sys; sys.exit(sys.version_info < (3,10))' || { rot "Python 3.10 oder neuer nötig, gefunden: $(python3 -V)"; exit 1; }
  python3 -c 'import ensurepip, venv' 2>/dev/null || fehlt+=(python3-venv)
fi
if [ ${#fehlt[@]} -gt 0 ]; then
  rot "Es fehlt noch etwas. Bitte zuerst ausführen:"
  echo "  sudo apt install ${fehlt[*]}"
  exit 1
fi

echo "Richte Python-Umgebung ein ..."
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -e .

mkdir -p "$HOME/.local/bin"
ln -sfn "$PWD/.venv/bin/monk" "$HOME/.local/bin/monk"

# Skill für Terminal-Agenten verlinken, aber nur, wenn der Agent schon da ist
for ziel in "$HOME/.hermes" "$HOME/.claude"; do
  if [ -d "$ziel" ]; then
    mkdir -p "$ziel/skills"
    if [ -e "$ziel/skills/autovideomonk" ] && [ ! -L "$ziel/skills/autovideomonk" ]; then
      echo "Skill in $ziel/skills/autovideomonk existiert schon, lasse ihn unverändert."
    else
      ln -sfn "$PWD/skill/autovideomonk" "$ziel/skills/autovideomonk"
      echo "Skill verlinkt: $ziel/skills/autovideomonk"
    fi
  fi
done

echo
.venv/bin/monk doktor
echo
case ":$PATH:" in
  *":$HOME/.local/bin:"*) echo "Fertig. Los geht's mit:  monk mach ~/meinvideo \"60 Sekunden, am Ende das fertige Teil\"" ;;
  *) echo "Fertig. Einmal neu anmelden, damit der Befehl 'monk' gefunden wird (oder $HOME/.local/bin/monk nutzen)." ;;
esac
