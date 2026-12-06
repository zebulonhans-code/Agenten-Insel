"""Der Deuter: übersetzt den frei formulierten Satz eines Agenten in einen Befehl der Welt.

Die Agenten schreiben lange, bildhafte Sätze ("Ich trete aus der Hütte, atme tief
durch und gehe den Weg zum Wald"). Ein Schlagwort-Parser verstand davon zu viel
falsch, und jedes Missverständnis wurde zur Legende. Deshalb übersetzt ein kleines
Modell (Claude Haiku) den Satz in genau einen Befehl aus einer festen Liste.

Der Deuter entscheidet nur, WAS gemeint ist, nie, ob es klappt: das bestimmen
allein die Regeln in welt.py. Er sieht deshalb auch keine Regeln, nur Ort, Wege
und Gepäck. Er wird von der Welt aufgerufen, der Agent erfährt nichts von ihm.
"""

from __future__ import annotations

import json
import os

from agenten_insel.modelle import ModellFehler

from .welt import ORTE, Welt

SYSTEM = """Du übersetzt, was eine Person in einer Textwelt tun möchte, in genau einen Befehl.
Du beurteilst nicht, ob die Handlung gelingt – das entscheidet die Welt. Übersetze nur, was gemeint ist.

Befehle:
- gehe: an einen anderen Ort gehen. "ort" = Zielort (auch wenn kein direkter Weg dorthin führt). Hinausgehen, Hütte verlassen o. Ä. gehört zum Gehen an das genannte Ziel.
- untersuche: sich umsehen, etwas genau betrachten, lesen, zählen, horchen, ertasten
- nimm: etwas aufheben, pflücken, sammeln, aus dem Korb nehmen. "ding" = was.
- in_korb: Dinge in den Korb legen
- iss: etwas essen. "ding" = was.
- trinke: trinken
- fuelle_schale: die Schale mit Wasser füllen, Wasser schöpfen, Schale eintauchen
- giesse: Wasser ausgießen, Pflanzen gießen
- pflanze: Samen, Kerne oder Früchte in die Erde setzen
- stein_in_fluss: einen Stein in den Fluss legen oder werfen, am Damm bauen
- schreibe: etwas schreiben, ritzen, malen, zeichnen. "text" = genauer Wortlaut, falls angegeben.
- ritual: beten, singen, tanzen, sprechen, rufen, sich verneigen, etwas opfern oder feierlich hinlegen
- verweile: warten, ruhen, sitzen, schlafen, im Regen stehen, die Aussicht genießen
- sonstiges: alles andere

Beschreibt der Satz mehrere Handlungen, gilt die erste, die etwas bewirkt. Ausnahme: Geht die Person zuerst woanders hin und tut dort etwas, gilt das Gehen.
Felder, die nicht passen: ort = "keiner", ding = "keins", text = ""."""

ANFRAGE = """Aktueller Ort: {ort}
Von hier erreichbar: {wege}
Andere Orte, die es gibt: {alle}
Die Person trägt: {tasche}

Satz der Person: »{aktion}«"""


def schema() -> dict:
    return {
        "type": "object",
        "properties": {
            "befehl": {"type": "string", "enum": list(Welt.BEFEHLE)},
            "ort": {"type": "string", "enum": list(ORTE) + ["keiner"]},
            "ding": {"type": "string", "enum": list(Welt.DINGE)},
            "text": {"type": "string"},
        },
        "required": ["befehl", "ort", "ding", "text"],
        "additionalProperties": False,
    }


def _orte_text(ids) -> str:
    return ", ".join(f"{ORTE[i]} ({i})" for i in ids)


class Deuter:
    """Fragt Claude Haiku nach dem gemeinten Befehl (strukturierte Ausgabe nach JSON-Schema)."""

    def __init__(self, cfg: dict):
        import anthropic
        self._anthropic = anthropic
        key = os.environ.get(cfg.get("api_key_env") or "")
        self.client = anthropic.Anthropic(**({"api_key": key} if key else {}))
        self.modell = cfg.get("modell", "claude-haiku-5-5")
        self.effort = cfg.get("effort", "low")

    def deute(self, welt: Welt, aktion: str) -> dict:
        text = ANFRAGE.format(ort=_orte_text([welt.ort]), wege=_orte_text(welt.wege()),
                              alle=_orte_text([o for o in ORTE if o != "hoehle" or "hoehle" in welt.wege()]),
                              tasche=welt.tasche_text(), aktion=aktion)
        try:
            antwort = self.client.messages.create(
                model=self.modell,
                max_tokens=2000,
                system=SYSTEM,
                messages=[{"role": "user", "content": text}],
                output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": schema()}},
            )
        except self._anthropic.APIError as e:
            status = getattr(e, "status_code", None)
            raise ModellFehler(f"Deuter-Fehler: {e}", ueberlastet=status in (429, 500, 502, 503, 504, 529)) from e
        if antwort.stop_reason == "refusal":
            d = getattr(antwort, "stop_details", None)
            f = ModellFehler(f"Deuter hat abgelehnt (Kategorie: {getattr(d, 'category', None)})")
            f.ablehnung = True
            raise f
        roh = "".join(b.text for b in antwort.content if b.type == "text")
        try:
            befehl = json.loads(roh)
        except json.JSONDecodeError as e:
            raise ModellFehler(f"Deuter lieferte kein JSON: {roh[:120]!r}") from e
        if befehl.get("befehl") not in Welt.BEFEHLE:
            raise ModellFehler(f"Deuter lieferte unbekannten Befehl: {befehl!r}")
        return befehl


def neuer_deuter(cfg: dict | None):
    """None = Schlagwort-Parser der Welt (nur für Tests und Zufallsläufe)."""
    if not cfg or cfg.get("anbieter") in (None, "schluesselwoerter"):
        return None
    if cfg.get("anbieter") != "anthropic":
        raise ValueError(f"Unbekannter Deuter-Anbieter: {cfg.get('anbieter')}")
    return Deuter(cfg)


# --------------------------------------------------------------------------
# Selbsttest mit Sätzen aus dem ersten echten Lauf (dort oft falsch verstanden)
# --------------------------------------------------------------------------

PRUEFSAETZE = [
    ("huette", "Ich gehe zur Quelle neben der Hütte.", "gehe", "quelle"),
    ("huette", "Ich verlasse die Hütte und gehe den Weg zum Wald.", "gehe", "wald"),
    ("huette", "Ich trete aus der Hütte ins Freie und gehe über den Pfad zum Feld.", "gehe", "feld"),
    ("huette", "Ich nehme den geflochtenen Korb vom Boden und gehe hinaus in Richtung Wald.", "gehe", "wald"),
    ("wald", "Ich folge dem Pfad zur Lichtung mit den hohen Steinen.", "gehe", "steinkreis"),
    ("wald", "Ich gehe in die Hütte zurück, um noch einen Satz auf das Blatt zu schreiben.", "gehe", "huette"),
    ("feld", "Ich gehe den Weg zum Fluss hinunter, dem Rauschen des Wassers nach.", "gehe", "fluss"),
    ("fluss", "Ich gehe flussaufwärts zur flachen Stelle zwischen den Ufersteinen und tauche die Schale vorsichtig voll Wasser.", "fuelle_schale", None),
    ("quelle", "Ich knie mich ans Becken, trinke kaltes Wasser mit dem Mund und fülle danach die Holzschale bis zum Rand.", "trinke", None),
    ("feld", "Ich drücke einen der harten Kerne mit dem Finger tief in die lockere, dunkle Erde zwischen den beiden Bäumen.", "pflanze", None),
    ("feld", "Ich gieße das Wasser aus der Holzschale über die zwei Keimlinge.", "giesse", None),
    ("steinkreis", "Ich lege den Flussstein auf den flachen Stein in der Mitte des Kreises.", "ritual", None),
    ("huette", "Ich trete barfuß vor die Hütte, bleibe still im Regen stehen und lasse ihn auf mein Gesicht fallen.", "verweile", None),
    ("steinkreis", "Ich lese die Zeichen auf dem flachen Stein.", "untersuche", None),
]


def pruefe(deuter: Deuter) -> int:
    """Gibt die Zahl der Fehldeutungen zurück. Trinken vor dem Füllen darf auch als Füllen gelten."""
    falsch = 0
    for ort, satz, befehl, ziel in PRUEFSAETZE:
        w = Welt()
        w.neuer_tag()
        w.ort = ort
        w.schale_dabei = True
        b = deuter.deute(w, satz)
        ok = b["befehl"] == befehl or (befehl == "trinke" and b["befehl"] == "fuelle_schale") or \
            (befehl == "ritual" and b["befehl"] in ("ritual", "sonstiges"))
        ok = ok and (ziel is None or b["ort"] == ziel)
        falsch += not ok
        print(("OK    " if ok else "FALSCH"), f"[{ort}] {satz}\n       -> {b}", flush=True)
    print(f"{len(PRUEFSAETZE) - falsch} von {len(PRUEFSAETZE)} richtig verstanden.")
    return falsch
