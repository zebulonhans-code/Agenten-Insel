"""Übersetzt frei formulierte Handlungen der Agenten in Befehle für die Welt.

Die Agenten bekommen keine Liste möglicher Verben. Sie schreiben in eigenen
Worten, was sie tun wollen ("Ich hebe den Stein #2 auf", "jump north", ...).
Dieser Parser erkennt viele deutsche und englische Formulierungen. Was er nicht
versteht, führt in der Welt zu "Nichts passiert" – genau wie im echten Leben,
wenn man etwas versucht, das nicht geht.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Verb -> Wortanfänge (Kleinschreibung, nach Umlaut-Normalisierung, siehe _norm)
VERBEN: dict[str, list[str]] = {
    "springen": ["spring", "sprang", "hupf", "hops", "jump", "hop", "leap", "satz"],
    "klettern": ["kletter", "klett", "klimm", "erklimm", "climb", "steig", "hochsteig", "hinaufsteig", "scale"],
    "werfen": ["wirf", "werf", "warf", "schleuder", "schmeiss", "throw", "toss", "hurl", "fling", "katapult", "lob"],
    "ablegen": [
        "ableg", "leg", "absetz", "setz", "abstell", "stell", "platzier", "hinleg", "hinstell", "hinsetz",
        "drauf", "stapel", "lass", "fallenlass", "place", "put", "drop", "stack", "set", "deponier", "bau",
    ],
    "aufheben": [
        "aufheb", "hochheb", "anheb", "heb", "nimm", "nehm", "aufnehm", "pack", "greif", "ergreif", "trag",
        "schnapp", "sammel", "lift", "pick", "take", "grab", "carry", "raise", "hold", "halt",
    ],
    "schuetteln": ["schuttel", "ruttel", "shake", "ruttl", "schuttl"],
    "essen": ["iss", "ess", "trink", "beiss", "kost", "probier", "eat", "drink", "bite", "taste", "schluerf", "schlurf"],
    "laeuten": ["laut", "lauten", "ring", "klingel", "anschlag", "schlag", "klopf", "hau", "strike", "hit", "bang", "knock"],
    "untersuchen": [
        "untersuch", "betracht", "anseh", "ansieh", "sieh", "seh", "schau", "umschau", "umseh", "guck", "beobacht",
        "pruf", "inspect", "examine", "look", "observe", "check", "studier", "tast", "fuhl", "beruhr", "touch",
        "erkund", "explore", "lausch", "horch", "hor", "listen", "riech", "smell",
    ],
    "warten": ["wart", "ruh", "ausruh", "schlaf", "sitz", "verweil", "wait", "rest", "sleep", "idle", "nichts", "pause", "medit"],
    "gehen": [
        "geh", "ging", "lauf", "lief", "wander", "schreit", "beweg", "marschier", "renn", "spazier", "schleich", "kriech",
        "walk", "go", "move", "step", "run", "head", "travel", "wade", "schwimm", "swim", "folg", "betret", "naher",
    ],
}

# Reihenfolge, in der Verben in einem Wort gesucht werden (spezifische zuerst)
_VERB_REIHENFOLGE = ["springen", "klettern", "werfen", "schuetteln", "laeuten", "essen", "aufheben", "ablegen", "untersuchen", "warten", "gehen"]

RICHTUNGSWOERTER = {
    "Norden": ["nord", "norden", "nordlich", "nordwarts", "north", "northward", "n"],
    "Osten": ["ost", "osten", "ostlich", "ostwarts", "east", "eastward", "o", "e"],
    "Süden": ["sud", "suden", "sudlich", "sudwarts", "south", "southward", "s"],
    "Westen": ["west", "westen", "westlich", "westwarts", "w", "westward"],
}

ZIELWOERTER = {
    "stein": ["stein", "steine", "steinblock", "block", "blocke", "brocken", "felsbrocken", "kiesel", "rock", "stone", "boulder", "brick", "steinchen", "klotz", "quader"],
    "kokosnuss": ["kokosnuss", "kokos", "nuss", "kokosnusse", "coconut", "nut", "frucht", "fruit"],
    "palme": ["palme", "palmen", "baum", "stamm", "palm", "tree", "trunk"],
    "glocke": ["glocke", "bell", "glocken", "gong"],
    "hand": ["hand", "handen", "hands"],
}


@dataclass
class Befehl:
    text: str
    verb: str | None = None
    roh_verb: str | None = None
    richtung: str | None = None
    ziel_id: int | None = None
    ziel_art: str | None = None


def _norm(s: str) -> str:
    s = s.lower()
    for a, b in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss"), ("ae", "a"), ("oe", "o"), ("ue", "u")):
        s = s.replace(a, b)
    return s


def _woerter(text: str) -> list[str]:
    return re.findall(r"[a-z]+|\d+", _norm(text))


def verstehe(text: str) -> Befehl:
    b = Befehl(text=text or "")
    woerter = _woerter(b.text)

    # Ziel-ID: "#3", "Stein 3", "Nr. 3", "s3"
    m = re.search(r"#\s*(\d+)", b.text) or re.search(r"(?:nr\.?|nummer|number|no\.?)\s*(\d+)", b.text, re.I)
    if not m:
        m = re.search(r"(?:stein|block|kokosnuss|nuss|stone|rock|coconut)\s*(\d+)", b.text, re.I)
    if not m:
        zahlen = [w for w in woerter if w.isdigit()]
        if len(zahlen) == 1:
            m = re.search(r"(\d+)", zahlen[0])
    if m:
        b.ziel_id = int(m.group(1))

    # Richtung
    for w in woerter:
        for r, formen in RICHTUNGSWOERTER.items():
            if w in formen or (len(w) > 3 and any(w.startswith(f) for f in formen if len(f) > 2)):
                b.richtung = r
                break
        if b.richtung:
            break

    # Zielart
    for w in woerter:
        for art, formen in ZIELWOERTER.items():
            if w in formen or any(w.startswith(f) for f in formen if len(f) > 4):
                b.ziel_art = art
                break
        if b.ziel_art:
            break

    # Verb: erstes Wort, das mit einem bekannten Wortanfang beginnt.
    # Ganz kurze Stämme ("go", "ess", "set", ...) müssen exakt oder mit typischer Endung passen.
    kurz_ok = re.compile(r"^(?:e|en|e?st|t|et|ing|s|ed)?$")
    for w in woerter:
        if w.isdigit() or any(w in f for f in RICHTUNGSWOERTER.values()):
            continue
        for verb in _VERB_REIHENFOLGE:
            for stamm in VERBEN[verb]:
                if w.startswith(stamm):
                    rest = w[len(stamm):]
                    if len(stamm) <= 3 and not kurz_ok.match(rest):
                        continue
                    b.verb = verb
                    b.roh_verb = w
                    break
            if b.verb:
                break
        if b.verb:
            break

    if b.verb is None and woerter:
        b.roh_verb = woerter[0]
        # Nur eine Richtung genannt ("nach Norden") -> gehen
        if b.richtung and all(w in ("nach", "richtung", "to", "the", "towards") or w in sum(RICHTUNGSWOERTER.values(), []) for w in woerter):
            b.verb = "gehen"

    # "Ich hebe ... auf" wird als aufheben erkannt, "lege ... ab" als ablegen.
    # "läuten" ohne Glocke ist meistens ein Schlag mit etwas -> bleibt läuten.
    # "untersuchen"/"tasten" mit Richtung beschreibt das Nachbarfeld.
    return b
