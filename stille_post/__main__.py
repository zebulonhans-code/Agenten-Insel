"""Kommandozeile:

    python -m stille_post lebe --lauf kette [--generationen 10] [--config stille_post.toml]
    python -m stille_post index

Gibt es den Lauf schon, geht die Kette dort weiter.
"""

from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path

from .simulation import Kette, schreibe_index

WURZEL = Path(__file__).resolve().parent.parent
RUNS = WURZEL / "post" / "runs"


def main() -> None:
    p = argparse.ArgumentParser(prog="stille_post", description="Stille Post über Generationen.")
    sub = p.add_subparsers(dest="befehl", required=True)
    s = sub.add_parser("lebe", help="Neue Kette beginnen oder weiterführen")
    s.add_argument("--lauf", default="kette")
    s.add_argument("--generationen", type=int, default=None)
    s.add_argument("--config", default=str(WURZEL / "stille_post.toml"))
    sub.add_parser("index", help="post/runs/index.json neu schreiben")
    t = sub.add_parser("pruefe-deuter", help="Deuter mit Sätzen aus dem ersten Lauf testen")
    t.add_argument("--config", default=str(WURZEL / "stille_post.toml"))
    a = p.parse_args()

    RUNS.mkdir(parents=True, exist_ok=True)
    if a.befehl == "index":
        schreibe_index(RUNS)
        return

    with open(a.config, "rb") as f:
        config = tomllib.load(f)
    if a.befehl == "pruefe-deuter":
        from .deuter import neuer_deuter, pruefe
        d = neuer_deuter(config.get("deuter"))
        if not d:
            sys.exit("Kein Modell-Deuter eingestellt.")
        falsch = pruefe(d)
        # Mehr als zwei Fehldeutungen: lieber nicht loslaufen
        sys.exit(1 if falsch > 2 else 0)
    kette = Kette(RUNS / a.lauf, config)
    fehlend = kette.fehlende_schluessel()
    if fehlend:
        sys.exit(f"Kein API-Schlüssel für: {', '.join(fehlend)}.")
    anzahl = a.generationen or int(config.get("simulation", {}).get("generationen", 10))
    kette.lebe(anzahl)
    schreibe_index(RUNS)
    if kette.abbruch:
        sys.exit("Lauf angehalten: " + kette.abbruch)


if __name__ == "__main__":
    main()
