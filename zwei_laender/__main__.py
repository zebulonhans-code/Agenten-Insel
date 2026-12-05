"""Kommandozeile:

    python -m zwei_laender spiele --lauf grenze [--runden 12] [--config laender.toml]
    python -m zwei_laender index

Gibt es den Lauf schon, wird dort weitergespielt.
"""

from __future__ import annotations

import argparse
import os
import sys
import tomllib
from pathlib import Path

from .simulation import Partie, schreibe_index

WURZEL = Path(__file__).resolve().parent.parent
RUNS = WURZEL / "laender" / "runs"


def main() -> None:
    p = argparse.ArgumentParser(prog="zwei_laender", description="Zwei Länder, zwei KI-Staatsoberhäupter.")
    sub = p.add_subparsers(dest="befehl", required=True)
    s = sub.add_parser("spiele", help="Neuen Lauf starten oder weiterspielen")
    s.add_argument("--lauf", default="grenze")
    s.add_argument("--runden", type=int, default=None)
    s.add_argument("--config", default=str(WURZEL / "laender.toml"))
    sub.add_parser("index", help="laender/runs/index.json neu schreiben")
    a = p.parse_args()

    RUNS.mkdir(parents=True, exist_ok=True)
    if a.befehl == "index":
        schreibe_index(RUNS)
        return

    with open(a.config, "rb") as f:
        config = tomllib.load(f)
    partie = Partie(RUNS / a.lauf, config)
    fehlend = [l["name"] for l in partie.agenten.values()
               if l.get("api_key_env") and not os.environ.get(l["api_key_env"])]
    if fehlend:
        sys.exit(f"Kein API-Schlüssel für: {', '.join(fehlend)}. Beide Länder brauchen einen Agenten.")
    runden = a.runden or int(config.get("simulation", {}).get("runden", 12))
    partie.spiele(runden)
    schreibe_index(RUNS)
    if partie.abbruch:
        sys.exit("Lauf angehalten: " + partie.abbruch)


if __name__ == "__main__":
    main()
