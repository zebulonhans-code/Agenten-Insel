"""Kommandozeile:

    python -m agenten_insel start  [--config config.toml] [--name lauf1] [--tage 5]
    python -m agenten_insel weiter --lauf runs/lauf1 [--config config.toml] [--tage 3]
    python -m agenten_insel viewer [--port 8000]
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import time
import tomllib
import webbrowser
from pathlib import Path

from .simulation import raeume_abgebrochene_tage_auf, schreibe_index, starte

WURZEL = Path(__file__).resolve().parent.parent


def lade_config(pfad: str) -> dict:
    with open(pfad, "rb") as f:
        return tomllib.load(f)


def main() -> None:
    p = argparse.ArgumentParser(prog="agenten_insel", description="Vier Sprachmodelle, vier Inseln, ein Notizbuch.")
    sub = p.add_subparsers(dest="befehl", required=True)

    s = sub.add_parser("start", help="Neuen Lauf starten")
    s.add_argument("--config", default="config.toml")
    s.add_argument("--name", default=None, help="Name des Laufs (Ordner unter runs/)")
    s.add_argument("--tage", type=int, default=None)
    s.add_argument("--nur-mit-schluessel", action="store_true", help="Inseln ohne gesetzten API-Schlüssel überspringen")

    w = sub.add_parser("weiter", help="Bestehenden Lauf um weitere Tage fortsetzen")
    w.add_argument("--lauf", required=True, help="z. B. runs/lauf1")
    w.add_argument("--config", default="config.toml")
    w.add_argument("--tage", type=int, default=1)
    w.add_argument("--nur-mit-schluessel", action="store_true")

    sub.add_parser("index", help="runs/index.json neu schreiben")

    v = sub.add_parser("viewer", help="Viewer im Browser öffnen")
    v.add_argument("--port", type=int, default=8000)
    v.add_argument("--kein-browser", action="store_true")

    a = p.parse_args()
    if a.befehl == "start":
        cfg = lade_config(a.config)
        name = a.name or time.strftime("lauf-%Y%m%d-%H%M%S")
        ordner = WURZEL / "runs" / name
        if ordner.exists() and any(ordner.iterdir()):
            raise SystemExit(f"{ordner} existiert schon. Anderen --name wählen oder 'weiter' benutzen.")
        starte(cfg, ordner, a.tage, nur_mit_schluessel=a.nur_mit_schluessel)
        print(f"Fertig. Ansehen mit: python -m agenten_insel viewer  (Lauf: {name})")
    elif a.befehl == "weiter":
        cfg = lade_config(a.config)
        ordner = Path(a.lauf).resolve()
        meta = json.loads((ordner / "meta.json").read_text(encoding="utf-8"))
        # Die Länge eines Tages bleibt so, wie der Lauf begonnen hat
        cfg.setdefault("simulation", {})["momente_pro_tag"] = meta["momente_pro_tag"]
        # Halbe Tage eines abgebrochenen Laufs verwerfen und dort weitermachen, wo der letzte Tag endete
        letzter_tag = raeume_abgebrochene_tage_auf(ordner)
        starte(cfg, ordner, a.tage, ab_tag=letzter_tag + 1, nur_mit_schluessel=a.nur_mit_schluessel)
    elif a.befehl == "index":
        schreibe_index(WURZEL / "runs")
    elif a.befehl == "viewer":
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(WURZEL))
        server = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), handler)
        url = f"http://127.0.0.1:{a.port}/viewer/"
        print(f"Viewer läuft auf {url}  (Strg+C zum Beenden)")
        if not a.kein_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
