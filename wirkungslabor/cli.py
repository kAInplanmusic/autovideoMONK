"""CLI-first: monk-wirkung. Optional und schlank, ohne monk zu ändern."""
import argparse
import sys
from datetime import datetime, timezone

from . import __version__
from .adapters import MonkPlanAdapter
from .experiment import audit_eintrag, zuordnung
from .model import Experiment, Messung, Sitzung, Variante, pruefe_id
from .protokoll import protokoll_speichern
from .report import bericht_markdown
from .storage import (audit, audit_lesen, bericht_speichern, experiment_laden, experiment_speichern, experimente_liste, root_aus_env, sitzung_laden,
                      sitzung_speichern, sitzungen_fuer_experiment, sitzungen_liste)


def _root(args):
    return root_aus_env(getattr(args, "root", None))


def _naechste_id(root, prefix):
    vorhanden = {e.id for e in experimente_liste(root)}
    n = 1
    while f"{prefix}-{n:03d}" in vorhanden:
        n += 1
    return f"{prefix}-{n:03d}"


def cmd_init(args):
    root = _root(args)
    (root / "experimente").mkdir(parents=True, exist_ok=True)
    (root / "sitzungen").mkdir(parents=True, exist_ok=True)
    (root / "berichte").mkdir(parents=True, exist_ok=True)
    (root / "protokoll").mkdir(parents=True, exist_ok=True)
    print(f"Bereit: {root}")
    print("Nächstes: monk-wirkung experiment new --titel \"…\" --hypothese \"…\" --design between --seed 42")
    return 0


def cmd_experiment_new(args):
    root = _root(args)
    exp_id = args.id or _naechste_id(root, "exp")
    pruefe_id(exp_id, "Experiment-ID")
    experiment = Experiment(id=exp_id, titel=args.titel, hypothese=args.hypothese or "", design=args.design, seed=args.seed, erstellt=datetime.now(timezone.utc).isoformat(),
                            protokoll={"hypothese": args.hypothese or ""})
    experiment_speichern(root, experiment)
    audit(root, {"art": "experiment", "experiment": exp_id, "titel": experiment.titel, "design": experiment.design, "seed": experiment.seed})
    print(f"Experiment angelegt: {exp_id} ({experiment.titel})")
    print("Nächstes: monk-wirkung variant add " + exp_id + " --name \"…\"")
    return 0


def cmd_experiment_list(args):
    root = _root(args)
    liste = experimente_liste(root)
    if not liste:
        print("Noch keine Experimente. Erst: monk-wirkung experiment new …")
        return 0
    for e in liste:
        print(f"{e.id}  {e.titel}  [{e.design}, Seed {e.seed}, {len(e.varianten)} Variante(n)]")
    return 0


def cmd_variant_add(args):
    root = _root(args)
    experiment = experiment_laden(root, args.experiment)
    pruefe_id(args.id, "Varianten-ID")
    if any(v.id == args.id for v in experiment.varianten):
        raise ValueError(f"Variante gibt es schon: {args.id}")
    if args.plan:
        variante = MonkPlanAdapter.variante_aus_plan(args.id, args.name, args.plan, args.bericht, args.beschreibung or "")
    else:
        variante = Variante(id=args.id, name=args.name, beschreibung=args.beschreibung or "")
    experiment.varianten.append(variante)
    experiment_speichern(root, experiment)
    audit(root, {"art": "variante", "experiment": experiment.id, "variante": variante.id, "name": variante.name})
    print(f"Variante angelegt: {variante.id} ({variante.name})")
    return 0


def cmd_variant_list(args):
    root = _root(args)
    experiment = experiment_laden(root, args.experiment)
    if not experiment.varianten:
        print("Noch keine Varianten.")
        return 0
    for v in experiment.varianten:
        print(f"{v.id}  {v.name}  {v.beschreibung or ''}".rstrip())
    return 0


def _messung_aus_text(text):
    if "=" not in text:
        raise ValueError(f"Messung muss konstrukt=wert sein: {text!r}")
    konstrukt, wert = text.split("=", 1)
    return Messung(konstrukt=konstrukt.strip(), wert=float(wert.strip()), quelle="selbstauskunft")


def cmd_session_add(args):
    root = _root(args)
    experiment = experiment_laden(root, args.experiment)
    pruefe_id(args.id, "Sitzungs-ID")
    try:
        sitzung_laden(root, args.id)
        raise ValueError(f"Sitzung gibt es schon: {args.id}")
    except ValueError as e:
        if "fehlt" not in str(e):
            raise
    messungen = [_messung_aus_text(x) for x in (args.messung or [])]
    sitzung = Sitzung(id=args.id, experiment_id=experiment.id, variante_id=args.variante, messungen=messungen, zeit=datetime.now(timezone.utc).isoformat(), notiz=args.notiz or "")
    if sitzung.variante_id:
        experiment.variante(sitzung.variante_id)
    sitzung_speichern(root, sitzung)
    audit(root, {"art": "sitzung", "experiment": experiment.id, "sitzung": sitzung.id, "variante": sitzung.variante_id, "messungen": len(messungen)})
    print(f"Sitzung angelegt: {sitzung.id}" + (f" → {sitzung.variante_id}" if sitzung.variante_id else " (noch keine Variante, erst assign)"))
    return 0


def cmd_assign(args):
    root = _root(args)
    experiment = experiment_laden(root, args.experiment)
    sitzung = sitzung_laden(root, args.sitzung)
    if sitzung.experiment_id != experiment.id:
        raise ValueError(f"Sitzung {sitzung.id} gehört nicht zu Experiment {experiment.id}")
    z = zuordnung(experiment, sitzung.id, args.seed)
    sitzung.variante_id = z["variante_id"]
    sitzung.zuordnung = z
    sitzung_speichern(root, sitzung)
    audit(root, audit_eintrag(experiment, sitzung.id, z))
    if experiment.design == "within":
        print(f"Zugeordnet: {sitzung.id} → {z['variante_id']} (Reihenfolge: {', '.join(z['reihenfolge'])}, Seed {z['seed']})")
    else:
        print(f"Zugeordnet: {sitzung.id} → {z['variante_id']} (Seed {z['seed']})")
    return 0


def cmd_report(args):
    root = _root(args)
    experiment = experiment_laden(root, args.experiment)
    sitzungen = sitzungen_fuer_experiment(root, experiment.id)
    markdown = bericht_markdown(experiment, sitzungen)
    if args.out:
        pfad = bericht_speichern(root, experiment.id, markdown)
        print(f"Bericht: {pfad}")
    else:
        print(markdown, end="")
    return 0


def cmd_status(args):
    root = _root(args)
    experimente = experimente_liste(root)
    sitzungen = sitzungen_liste(root)
    audit_eintraege = audit_lesen(root)
    print(f"Wirkungslabor {__version__} in {root}")
    print(f"Experimente: {len(experimente)}")
    for e in experimente:
        n = len(sitzungen_fuer_experiment(root, e.id))
        print(f"  {e.id}  {e.titel}  [{e.design}, {len(e.varianten)} Variante(n), {n} Sitzung(en)]")
    print(f"Sitzungen: {len(sitzungen)}")
    print(f"Audit-Einträge: {len(audit_eintraege)}")
    print("Deskriptiv, keine Gesamtnote. Details: monk-wirkung report <experiment>")
    return 0


def cmd_protokoll_new(args):
    root = _root(args)
    experiment = experiment_laden(root, args.experiment)
    pfad = protokoll_speichern(root, experiment, args.out)
    audit(root, {"art": "protokoll", "experiment": experiment.id, "pfad": str(pfad)})
    print(f"Protokoll: {pfad}")
    print("Vor den Sitzungen ausfüllen und einfrieren.")
    return 0


def cmd_app(args):
    from .app import starte
    return starte(args)


def parser():
    h = argparse.ArgumentParser(prog="monk-wirkung", description="Wirkungslabor: Filmwirkung als Konstrukte, deskriptiv, ohne Gesamtnote.")
    h.add_argument("--version", action="version", version=__version__)
    h.add_argument("--root", metavar="ORDNER", help="Ablage (Vorgabe: WIRKUNGSLABOR_HOME oder ~/.local/share/wirkungslabor)")
    u = h.add_subparsers(dest="befehl")

    def neu(name, f, hilfe):
        x = u.add_parser(name, help=hilfe, description=hilfe)
        x.set_defaults(f=f)
        x.add_argument("--root", metavar="ORDNER", default=argparse.SUPPRESS, help="Ablage (Vorgabe: WIRKUNGSLABOR_HOME oder ~/.local/share/wirkungslabor)")
        return x

    neu("init", cmd_init, "Ablage anlegen")
    x = neu("experiment", None, "Experimente verwalten")
    xu = x.add_subparsers(dest="unter")
    y = xu.add_parser("new", help="Neues Experiment")
    y.set_defaults(f=cmd_experiment_new)
    y.add_argument("--root", metavar="ORDNER", default=argparse.SUPPRESS)
    y.add_argument("--id", help="Experiment-ID (Vorgabe: exp-001, …)")
    y.add_argument("--titel", required=True)
    y.add_argument("--hypothese", default="")
    y.add_argument("--design", choices=("between", "within"), default="between")
    y.add_argument("--seed", type=int, default=42)
    y = xu.add_parser("list", help="Experimente zeigen")
    y.set_defaults(f=cmd_experiment_list)
    y.add_argument("--root", metavar="ORDNER", default=argparse.SUPPRESS)
    x = neu("variant", None, "Varianten verwalten")
    xu = x.add_subparsers(dest="unter")
    y = xu.add_parser("add", help="Variante hinzufügen")
    y.set_defaults(f=cmd_variant_add)
    y.add_argument("--root", metavar="ORDNER", default=argparse.SUPPRESS)
    y.add_argument("experiment")
    y.add_argument("--id", required=True)
    y.add_argument("--name", required=True)
    y.add_argument("--beschreibung", default="")
    y.add_argument("--plan", help="Pfad zu plan_v*.json (nur gelesen)")
    y.add_argument("--bericht", help="Pfad zu bericht_v*.json (nur gelesen)")
    y = xu.add_parser("list", help="Varianten zeigen")
    y.set_defaults(f=cmd_variant_list)
    y.add_argument("--root", metavar="ORDNER", default=argparse.SUPPRESS)
    y.add_argument("experiment")
    x = neu("session", None, "Sitzungen verwalten")
    xu = x.add_subparsers(dest="unter")
    y = xu.add_parser("add", help="Sitzung hinzufügen")
    y.set_defaults(f=cmd_session_add)
    y.add_argument("--root", metavar="ORDNER", default=argparse.SUPPRESS)
    y.add_argument("experiment")
    y.add_argument("--id", required=True, help="Pseudonyme Sitzungs-ID, z. B. S001")
    y.add_argument("--variante", help="Varianten-ID (sonst erst assign)")
    y.add_argument("--messung", action="append", metavar="KONSTRUKT=WERT", help="mehrfach möglich, z. B. arousal=3")
    y.add_argument("--notiz", default="")
    y = xu.add_parser("list", help="Sitzungen zeigen")
    y.set_defaults(f=lambda a: _cmd_session_list(a))
    y.add_argument("--root", metavar="ORDNER", default=argparse.SUPPRESS)
    y.add_argument("experiment")
    neu("assign", cmd_assign, "Sitzung reproduzierbar zuordnen")
    x = u.choices["assign"]
    x.add_argument("experiment")
    x.add_argument("sitzung")
    x.add_argument("--seed", type=int, default=None)
    neu("report", cmd_report, "Markdown-Bericht ohne Gesamtnote")
    x = u.choices["report"]
    x.add_argument("experiment")
    x.add_argument("--out", action="store_true", help="In berichte/ speichern statt drucken")
    neu("status", cmd_status, "Stand zeigen")
    x = neu("protokoll", None, "Protokollvorlage (Vorabregistrierung)")
    xu = x.add_subparsers(dest="unter")
    y = xu.add_parser("new", help="Vorlage anlegen")
    y.set_defaults(f=cmd_protokoll_new)
    y.add_argument("--root", metavar="ORDNER", default=argparse.SUPPRESS)
    y.add_argument("experiment")
    y.add_argument("--out", help="Zielpfad (Vorgabe: protokoll/<id>_protokoll.md)")
    x = neu("app", cmd_app, "Lokale App-Alpha (nur 127.0.0.1, LAN nur mit --offen und Code)")
    x.add_argument("--host", default="127.0.0.1")
    x.add_argument("--port", type=int, default=8430)
    x.add_argument("--videos", action="append", metavar="ORDNER", help="Ordner, aus dem Videos gespielt werden dürfen (mehrfach möglich)")
    x.add_argument("--code", default=None, help="Zugangscode (Pflicht, wenn --host nicht 127.0.0.1 ist)")
    x.add_argument("--offen", action="store_true", help="Vorsicht: auch im Netz erreichbar, nur mit Code")
    return h


def _cmd_session_list(args):
    root = _root(args)
    experiment = experiment_laden(root, args.experiment)
    sitzungen = sitzungen_fuer_experiment(root, experiment.id)
    if not sitzungen:
        print("Noch keine Sitzungen.")
        return 0
    for s in sitzungen:
        print(f"{s.id}  → {s.variante_id or '—'}  ({len(s.messungen)} Messung(en))")
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    h = parser()
    args = h.parse_args(argv)
    if not getattr(args, "f", None):
        h.print_help()
        return 2
    try:
        return args.f(args)
    except ValueError as e:
        print(f"Fehler: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Abgebrochen.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
