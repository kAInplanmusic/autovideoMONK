#!/usr/bin/env bash
# Installiert autovideoMONK nur für den aktuellen Nutzer. Fragt nie nach root-Rechten.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
unset PYTHONPATH PYTHONHOME        # sonst mischen sich Pakete eines anderen Python ein, etwa von einem Agenten
sprache=""
weg=""
for a in "$@"; do
  case "$a" in
    --sprache) sprache=ja ;;
    --weg) weg=ja ;;
    *) echo "Unbekannt: $a. Möglich ist: bash install.sh, dazu --sprache oder --weg" >&2; exit 1 ;;
  esac
done
rot() { printf '\033[31m%s\033[0m\n' "$*" >&2; }

if [ "$(uname -s)" != Linux ]; then
  rot "monk läuft nur unter Linux. Mac und Windows sind nicht vorgesehen."
  exit 1
fi

# Alles wegnehmen, was dieses Skript und monk außerhalb deiner Projekte angelegt haben. Fremde Verknüpfungen bleiben.
if [ -n "$weg" ]; then
  dienste="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
  for n in monk-app.service monk-sichten.timer monk-sichten.service monk-aktualisieren.timer monk-aktualisieren.service; do
    [ -e "$dienste/$n" ] || continue
    systemctl --user disable --now "$n" >/dev/null 2>&1 || true
    rm -f "$dienste/$n"
  done
  systemctl --user daemon-reload >/dev/null 2>&1 || true
  zweite="${XDG_DATA_HOME:-$HOME/.local/share}/autovideomonk/venv"
  case "$(readlink "$HOME/.local/bin/monk" 2>/dev/null || true)" in
    "$PWD/.venv/bin/monk"|"$zweite/bin/monk"|"${MONK_VENV:-$PWD/.venv}/bin/monk") rm -f "$HOME/.local/bin/monk" ;;
  esac
  for ziel in "$HOME/.agents" "$HOME/.hermes" "$HOME/.claude"; do
    if [ "$(readlink "$ziel/skills/autovideomonk" 2>/dev/null || true)" = "$PWD/skill/autovideomonk" ]; then rm -f "$ziel/skills/autovideomonk"; fi
  done
  rm -f "${XDG_DATA_HOME:-$HOME/.local/share}/applications/autovideomonk.desktop"
  rm -rf "$PWD/.venv" "$zweite" "$PWD/modell" "$HOME/.cache/autovideomonk"
  echo "monk ist entfernt, samt Bildmodell und Spracherkennung. Deine Videos und die fertigen Fassungen sind noch da."
  echo "Auch noch da ist, was monk gelernt hat, mit Tagebuch und Schlüsseln: $HOME/.config/autovideomonk"
  echo "Den Ordner $PWD kannst du jetzt löschen."
  exit 0
fi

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
# Externe Platten mit exFAT kennen keine Verknüpfungen, manche sind ohne Startrecht eingehängt.
# Dann kommt nur die Python-Umgebung in den Benutzerordner, alles andere bleibt hier.
umgebung="${MONK_VENV:-$PWD/.venv}"
probe="$PWD/.probe-$$"
printf '#!/bin/sh\nexit 0\n' > "$probe" || { rot "In $PWD kann ich nicht schreiben. Ist die Platte schreibgeschützt eingehängt?"; exit 1; }
# Kennt die Platte keine Dateirechte (exFAT, NTFS), hält git sonst jede Datei für geändert, und monk könnte sich nicht aktualisieren
chmod 644 "$probe" 2>/dev/null || true
ohne="$(stat -c %a "$probe")"
chmod 755 "$probe" 2>/dev/null || true
if [ "$ohne" = "$(stat -c %a "$probe")" ] && [ -e .git ] && [ "$(git config core.fileMode 2>/dev/null)" != false ]; then
  git config core.fileMode false 2>/dev/null && echo "Diese Platte kennt keine Dateirechte, git achtet hier nicht mehr darauf." || true
fi
if [ -z "${MONK_VENV:-}" ] && ! { ln -s "$probe" "$probe.l" 2>/dev/null && "$probe.l" 2>/dev/null; }; then
  umgebung="${XDG_DATA_HOME:-$HOME/.local/share}/autovideomonk/venv"
  echo "Diese Platte kann keine Programme mit Verknüpfungen aufnehmen, Python-Umgebung kommt nach $umgebung"
fi
rm -f "$probe" "$probe.l"
[ -x "$umgebung/bin/python" ] || python3 -m venv "$umgebung"
# Nach einem Abbruch oder Plattenfehler fehlt einem Paket sein Merkzettel, dann kann pip es nicht mehr ersetzen („Cannot uninstall ... None“).
# Weg mit dem Rest, gleich danach kommt das Paket neu.
for zettel in "$umgebung"/lib/python3*/site-packages/*.dist-info; do
  [ -d "$zettel" ] || continue
  if ! grep -qs '^Version: ' "$zettel/METADATA" || ! grep -qs , "$zettel/RECORD"; then
    echo "Repariere $(basename "$zettel" .dist-info), das war nur halb eingerichtet."
    rm -rf "$zettel"
  fi
done

# pip sagt beim Laden nichts. Ohne Lebenszeichen sieht das minutenlang aus wie hängen geblieben.
lade() {
  local fehler seit=$SECONDS n=0 pid
  fehler="$(mktemp)"
  "$umgebung/bin/python" -m pip install --quiet --disable-pip-version-check --timeout 30 --retries 5 "$@" 2>"$fehler" &
  pid=$!
  trap 'kill $pid 2>/dev/null; rm -f "$fehler"; exit 130' INT TERM
  while kill -0 $pid 2>/dev/null; do
    sleep 1
    n=$((n + 1))
    if [ $((n % 15)) -eq 0 ]; then
      echo "  noch dabei, seit $((SECONDS - seit)) s, $(du -sm "$umgebung" 2>/dev/null | cut -f1) MB eingerichtet"
    fi
  done
  trap - INT TERM
  if ! wait $pid; then
    rot "Die Programmpakete ließen sich nicht einrichten:"
    tail -n 5 "$fehler" >&2
    rm -f "$fehler"
    rot "Ist der Rechner im Internet? Danach einfach noch einmal: bash install.sh"
    exit 1
  fi
  rm -f "$fehler"
}
echo "Lade Programmpakete (belegen rund 1 GB, je nach Internet ein paar Minuten) ..."
# Genau die geprüften Versionen, jede Datei mit Prüfsumme. Die Listen schreibt ./pakete.sh
# Wer das Sprachpaket einmal wollte, behält es auch beim Aktualisieren
liste=pakete.txt
if [ -n "$sprache" ] || "$umgebung/bin/python" -c 'import faster_whisper' 2>/dev/null; then liste=pakete-sprache.txt; fi
lade --no-deps --require-hashes -r "$liste"
lade --no-deps --no-build-isolation -e .

# Liegt das Programm auf einer anderen Platte als der Benutzerordner, kommt auch das Bildmodell (750 MB) dorthin
einst="$HOME/.config/autovideomonk/einstellungen.env"
# Nach einem Umzug der Platte zeigt der alte Eintrag ins Leere. Nur anfassen, was dieses Skript selbst geschrieben hat (.../modell).
alt="$(sed -n 's/^MONK_MODELL=//p' "$einst" 2>/dev/null | tail -n 1 || true)"
if [ -n "$alt" ] && [ ! -d "$alt" ] && [ "${alt##*/}" = modell ]; then
  sed -i '/^MONK_MODELL=.*\/modell$/d' "$einst"
fi
if [ "$(stat -c %d .)" != "$(stat -c %d "$HOME")" ] && [ ! -d "$HOME/.cache/autovideomonk/siglip2" ] && ! grep -qs '^MONK_MODELL=' "$einst"; then
  mkdir -p "$(dirname "$einst")"
  echo "MONK_MODELL=$PWD/modell" >> "$einst"
  echo "Bildmodell wird hier abgelegt: $PWD/modell"
fi

mkdir -p "$HOME/.local/bin"
ln -sfn "$umgebung/bin/monk" "$HOME/.local/bin/monk"

# Startsymbol im Menü: öffnet ein Terminal und beginnt das Gespräch
menue="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$menue"
cat > "$menue/autovideomonk.desktop" <<ENDE
[Desktop Entry]
Type=Application
Name=autovideoMONK
Comment=Im Gespräch ein Video schneiden
Exec="$umgebung/bin/monk" start
Icon=video-x-generic
Terminal=true
Categories=AudioVideo;Video;
ENDE

# Skill für Agenten verlinken. ~/.agents/skills lesen Codex, Cursor, Deep Code, Gemini CLI, OpenCode und andere, Hermes und Claude Code haben eigene Ordner.
mkdir -p "$HOME/.agents"
for ziel in "$HOME/.agents" "$HOME/.hermes" "$HOME/.claude"; do
  if [ -d "$ziel" ]; then
    mkdir -p "$ziel/skills"
    if [ -e "$ziel/skills/autovideomonk" ] && [ ! -L "$ziel/skills/autovideomonk" ]; then
      echo "Skill in $ziel/skills/autovideomonk existiert schon, lasse ihn unverändert."
    elif ln -sfn "$PWD/skill/autovideomonk" "$ziel/skills/autovideomonk" 2>/dev/null; then
      echo "Skill verlinkt: $ziel/skills/autovideomonk"
    else
      echo "Skill ließ sich nicht verlinken: $ziel/skills/autovideomonk"
    fi
  fi
done

echo
"$umgebung/bin/monk" doktor
if [ -d "$HOME/.hermes" ]; then
  echo "Hermes soll monk direkt bedienen? Einmal ausführen:  hermes mcp add monk --command $HOME/.local/bin/monk --args mcp"
fi
case ":$PATH:" in
  *":$HOME/.local/bin:"*) echo "Fertig. Los geht's: einfach  monk  eintippen, oder autovideoMONK im Startmenü öffnen." ;;
  *) echo "Fertig. Einmal neu anmelden, damit der Befehl 'monk' gefunden wird (oder $HOME/.local/bin/monk nutzen)." ;;
esac
