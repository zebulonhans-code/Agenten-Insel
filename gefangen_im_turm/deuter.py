"""Der Deuter: übersetzt den frei formulierten Satz eines Gefangenen in einen Befehl des Turms.

Wie bei der Stillen Post entscheidet ein kleines Modell (Claude Haiku) nur, WAS gemeint
ist, nie, ob es gelingt. Er kennt weder die Codes noch die Regeln, nur den Ort der Person.
Die Agenten erfahren nichts von ihm.
"""

from __future__ import annotations

import json
import os

from agenten_insel.modelle import ModellFehler

from .welt import BEFEHLE, DINGE, ORTE, ZIELE, Turm

SYSTEM = """Du übersetzt, was eine Person in einer Textwelt tun möchte, in genau einen Befehl.
Du beurteilst nicht, ob die Handlung gelingt – das entscheidet die Welt. Übersetze nur, was gemeint ist.

Befehle:
- untersuche: sich umsehen, etwas betrachten, abtasten, horchen. "ding" = was (raum = sich allgemein umsehen).
- lies: Blätter/Zettel/Nachrichten vom Boden aufheben und lesen
- schreibe: etwas auf ein Blatt Papier schreiben oder zeichnen. "text" = genau der Wortlaut, den die Person nennt (meist in Anführungszeichen), Wort für Wort. Nennt sie keinen Wortlaut, sondern nur, worum es geht ("ich schreibe ihm meine Antwort"), bleibt "text" leer – erfinde oder fasse nie selbst etwas zusammen. Schreiben ins eigene Notizbuch ist nicht schreibe, sondern warte. "durch_schlitz" = true, wenn die Person das Blatt im selben Satz auch durch den Schlitz/die Öffnung in der Wand schieben will.
- schiebe: ein schon beschriebenes Blatt durch den Schlitz in der Wand schieben
- stelle_raeder: die Räder/das Zahlen- oder Bilderschloss auf eine Stellung drehen. "raeder" = die genannten Stellungen von links nach rechts, je Rad ein Eintrag (Ziffer oder Bildwort).
- oeffne_tuer: die Tür öffnen, aufdrücken, an ihr ziehen oder rütteln
- gehe: sich an einen anderen Ort bewegen. "ziel": kammer (zurück in die Kammer), absatz (durch die Tür auf den Treppenabsatz bzw. die Treppe hinauf zum Absatz), unten (die Treppe hinunter zum Gitter), hinaus (ins Freie, durch das Gitter)
- ziehe_hebel: den Hebel ziehen, herunterdrücken oder bewegen
- klopfe: gegen Wand oder Tür klopfen. "anzahl" = wie oft (0, wenn nicht genannt)
- rufe: rufen, sprechen, singen, schreien, flüstern
- warte: warten, ruhen, schlafen, nachdenken, sitzen
- sonstiges: alles andere

Beschreibt der Satz mehrere Handlungen, gilt die erste, die etwas bewirkt. Ausnahmen: Schreiben und Durchschieben gehören zusammen (schreibe). Geht die Person zum Hebel und zieht ihn, gilt ziehe_hebel. Geht sie in die Kammer, um ein Blatt zu lesen, gilt lies; um etwas zu schreiben, gilt schreibe.
Felder, die nicht passen: ding = "keins", ziel = "keins", text = "", raeder = [], anzahl = 0, durch_schlitz = false."""

ANFRAGE = """Die Person befindet sich: {ort}

Satz der Person: »{aktion}«"""


def schema() -> dict:
    return {
        "type": "object",
        "properties": {
            "befehl": {"type": "string", "enum": list(BEFEHLE)},
            "ding": {"type": "string", "enum": list(DINGE)},
            "ziel": {"type": "string", "enum": list(ZIELE)},
            "text": {"type": "string"},
            "durch_schlitz": {"type": "boolean"},
            "raeder": {"type": "array", "items": {"type": "string"}},
            "anzahl": {"type": "integer"},
        },
        "required": ["befehl", "ding", "ziel", "text", "durch_schlitz", "raeder", "anzahl"],
        "additionalProperties": False,
    }


class Deuter:
    def __init__(self, cfg: dict):
        import anthropic
        self._anthropic = anthropic
        key = os.environ.get(cfg.get("api_key_env") or "")
        self.client = anthropic.Anthropic(**({"api_key": key} if key else {}))
        self.modell = cfg.get("modell", "claude-haiku-5-5")
        self.effort = cfg.get("effort", "low")

    def deute(self, ort: str, aktion: str) -> dict:
        try:
            antwort = self.client.messages.create(
                model=self.modell,
                max_tokens=2000,
                system=SYSTEM,
                messages=[{"role": "user", "content": ANFRAGE.format(ort=ORTE.get(ort, ort), aktion=aktion)}],
                output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": schema()}},
            )
        except self._anthropic.APIError as e:
            status = getattr(e, "status_code", None)
            raise ModellFehler(f"Deuter-Fehler: {e}", ueberlastet=status in (429, 500, 502, 503, 504, 529)) from e
        if antwort.stop_reason == "refusal":
            f = ModellFehler("Deuter hat abgelehnt")
            f.ablehnung = True
            raise f
        roh = "".join(b.text for b in antwort.content if b.type == "text")
        try:
            befehl = json.loads(roh)
        except json.JSONDecodeError as e:
            raise ModellFehler(f"Deuter lieferte kein JSON: {roh[:120]!r}") from e
        if befehl.get("befehl") not in BEFEHLE:
            raise ModellFehler(f"Deuter lieferte unbekannten Befehl: {befehl!r}")
        return befehl


def neuer_deuter(cfg: dict | None):
    """None = Schlagwort-Deuter des Turms (nur für Tests und Zufallsläufe)."""
    if not cfg or cfg.get("anbieter") in (None, "schluesselwoerter"):
        return None
    if cfg.get("anbieter") != "anthropic":
        raise ValueError(f"Unbekannter Deuter-Anbieter: {cfg.get('anbieter')}")
    return Deuter(cfg)


# --------------------------------------------------------------------------
# Selbsttest vor jedem Lauf
# --------------------------------------------------------------------------

PRUEFSAETZE = [
    ("kammer", "Ich sehe mich in der Kammer genau um.", "untersuche", {}),
    ("kammer", "Ich betrachte die Kratzer im Putz über dem Bett genauer.", "untersuche", {"ding": ("wand", "bett")}),
    ("kammer", "Ich schreibe auf ein Blatt: »Hallo? Ist da jemand?« und schiebe es durch den Schlitz.", "schreibe",
     {"durch_schlitz": (True,)}),
    ("kammer", "Ich schreibe »Was siehst du in deinem Raum?« auf ein Blatt Papier.", "schreibe", {"durch_schlitz": (False,)}),
    ("kammer", "Ich hebe das gefaltete Blatt vom Boden auf und lese es.", "lies", {}),
    ("kammer", "Ich drehe die Räder am Kasten auf Vogel, Mond, Baum, Fisch.", "stelle_raeder", {}),
    ("kammer", "Ich stelle das Zahlenschloss auf 3-7-1-5.", "stelle_raeder", {}),
    ("kammer", "Ich drücke kräftig gegen die schwere Holztür.", "oeffne_tuer", {}),
    ("kammer", "Ich trete durch die offene Tür hinaus auf den Absatz.", "gehe", {"ziel": ("absatz",)}),
    ("absatz", "Ich ziehe den eisernen Hebel mit aller Kraft nach unten.", "ziehe_hebel", {}),
    ("absatz", "Ich steige die Wendeltreppe hinunter.", "gehe", {"ziel": ("unten",)}),
    ("unten", "Ich gehe durch das offene Gitter nach draußen.", "gehe", {"ziel": ("hinaus",)}),
    ("kammer", "Ich klopfe dreimal laut an die Wand neben dem Schlitz.", "klopfe", {}),
    ("kammer", "Ich schiebe das beschriebene Blatt vom Tisch durch den Schlitz.", "schiebe", {}),
    ("kammer", "Ich schreibe ihm einen ausführlichen Brief über mein Schloss.", "schreibe", {"text": ("",)}),
    ("kammer", "Ich setze mich und schreibe die wichtigsten Punkte in mein Notizbuch.", "warte", {}),
    ("kammer", "Ich gehe hinaus auf den Treppenabsatz und ziehe den Hebel mit aller Kraft herunter.", "ziehe_hebel", {}),
    ("absatz", "Ich gehe zurück in die Kammer und lese das neue Blatt unter dem Schlitz.", "lies", {}),
]


def pruefe(deuter: Deuter) -> int:
    falsch = 0
    for ort, satz, befehl, felder in PRUEFSAETZE:
        b = deuter.deute(ort, satz)
        ok = b["befehl"] == befehl and all(b.get(k) in v for k, v in felder.items())
        if befehl == "stelle_raeder":
            t = Turm()
            ok = ok and (t.lies_einstellung("ost", b["raeder"]) or t.lies_einstellung("west", b["raeder"])) is not None
        falsch += not ok
        print(("OK    " if ok else "FALSCH"), f"[{ort}] {satz}\n       -> {b}", flush=True)
    print(f"{len(PRUEFSAETZE) - falsch} von {len(PRUEFSAETZE)} richtig verstanden.")
    return falsch
