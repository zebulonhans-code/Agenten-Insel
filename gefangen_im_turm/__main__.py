"""Kommandozeile:

    python -m gefangen_im_turm lebe --lauf turm [--tage 5] [--config turm.toml]
    python -m gefangen_im_turm index
    python -m gefangen_im_turm pruefe-deuter

Gibt es den Lauf schon, geht es mit dem nächsten Tag weiter.
"""

from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path

from .simulation import Gefangenschaft, schreibe_index

WURZEL = Path(__file__).resolve().parent.parent
RUNS = WURZEL / "turm" / "runs"


def main() -> None:
    p = argparse.ArgumentParser(prog="gefangen_im_turm", description="Gefangen im Turm: zwei Kammern, ein Schlitz.")
    sub = p.add_subparsers(dest="befehl", required=True)
    s = sub.add_parser("lebe", help="Neuen Lauf beginnen oder weiterführen")
    s.add_argument("--lauf", default="turm")
    s.add_argument("--tage", type=int, default=None)
    s.add_argument("--config", default=str(WURZEL / "turm.toml"))
    sub.add_parser("index", help="turm/runs/index.json neu schreiben")
    t = sub.add_parser("pruefe-deuter", help="Deuter mit Beispielsätzen testen")
    t.add_argument("--config", default=str(WURZEL / "turm.toml"))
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
        sys.exit(1 if pruefe(d) > 2 else 0)
    lauf = Gefangenschaft(RUNS / a.lauf, config)
    fehlend = lauf.fehlende_schluessel()
    if fehlend:
        sys.exit(f"Kein API-Schlüssel für: {', '.join(fehlend)}.")
    tage = a.tage or int(config.get("simulation", {}).get("tage", 5))
    lauf.lebe(tage)
    schreibe_index(RUNS)
    if lauf.abbruch:
        sys.exit("Lauf angehalten: " + lauf.abbruch)


if __name__ == "__main__":
    main()
