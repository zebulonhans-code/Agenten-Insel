"""Kommandozeile:

    python -m turm_frage lebe --lauf physik [--zuege 20] [--config frage.toml]
    python -m turm_frage index
"""

from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path

from .simulation import Gespraechsrunde, schreibe_index

WURZEL = Path(__file__).resolve().parent.parent
RUNS = WURZEL / "frage" / "runs"


def main() -> None:
    p = argparse.ArgumentParser(prog="turm_frage", description="Zwei Turm-Gefangene beantworten gemeinsam eine Frage.")
    sub = p.add_subparsers(dest="befehl", required=True)
    s = sub.add_parser("lebe")
    s.add_argument("--lauf", default="physik")
    s.add_argument("--zuege", type=int, default=None)
    s.add_argument("--config", default=str(WURZEL / "frage.toml"))
    sub.add_parser("index")
    t = sub.add_parser("pruefe-lean", help="Prüfgerät mit einer guten und drei schlechten Dateien testen")
    t.add_argument("--projekt", default=str(WURZEL / "lean_pruefer"))
    a = p.parse_args()
    RUNS.mkdir(parents=True, exist_ok=True)
    if a.befehl == "index":
        schreibe_index(RUNS)
        return
    if a.befehl == "pruefe-lean":
        from .lean import selbsttest
        sys.exit(0 if selbsttest(Path(a.projekt)) else 1)
    with open(a.config, "rb") as f:
        config = tomllib.load(f)
    config.setdefault("lean", {}).setdefault("projekt", str(WURZEL / "lean_pruefer"))
    runde = Gespraechsrunde(RUNS / a.lauf, config)
    fehlend = runde.fehlende_schluessel()
    if fehlend:
        sys.exit(f"Kein API-Schlüssel für: {', '.join(fehlend)}.")
    runde.lebe(a.zuege or int(config.get("simulation", {}).get("zuege", 20)))
    schreibe_index(RUNS)
    if runde.abbruch:
        sys.exit("Lauf angehalten: " + runde.abbruch)


if __name__ == "__main__":
    main()
