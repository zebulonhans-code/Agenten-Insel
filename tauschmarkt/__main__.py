"""Kommandozeile:

    python -m tauschmarkt handle --lauf markt [--tage 10] [--config tauschmarkt.toml]
    python -m tauschmarkt index

Gibt es den Lauf schon, geht er dort weiter.
"""

from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path

from .simulation import Markttage, schreibe_index

WURZEL = Path(__file__).resolve().parent.parent
RUNS = WURZEL / "markt" / "runs"


def main() -> None:
    p = argparse.ArgumentParser(prog="tauschmarkt", description="Drei Agenten, drei Waren, ein Dorfplatz.")
    sub = p.add_subparsers(dest="befehl", required=True)
    s = sub.add_parser("handle", help="Neuen Lauf beginnen oder weiterführen")
    s.add_argument("--lauf", default="markt")
    s.add_argument("--tage", type=int, default=None)
    s.add_argument("--config", default=str(WURZEL / "tauschmarkt.toml"))
    sub.add_parser("index", help="markt/runs/index.json neu schreiben")
    a = p.parse_args()

    RUNS.mkdir(parents=True, exist_ok=True)
    if a.befehl == "index":
        schreibe_index(RUNS)
        return

    with open(a.config, "rb") as f:
        config = tomllib.load(f)
    lauf = Markttage(RUNS / a.lauf, config)
    fehlend = lauf.fehlende_schluessel()
    if fehlend:
        sys.exit(f"Kein API-Schlüssel für: {', '.join(fehlend)}.")
    anzahl = a.tage or int(config.get("simulation", {}).get("tage", 10))
    lauf.handeln(anzahl)
    schreibe_index(RUNS)
    if lauf.abbruch:
        sys.exit("Lauf angehalten: " + lauf.abbruch)


if __name__ == "__main__":
    main()
