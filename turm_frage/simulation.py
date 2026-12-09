"""Turm-Frage: die beiden Turm-Gefangenen beantworten gemeinsam eine Frage.

Sie sitzen wieder in ihren Kammern, Wand an Wand, und können nur Blätter durch den
Schlitz schieben. Auf dem Tisch liegt eine Frage. Es gibt genau ein Manuskript: Wer
dran ist, überarbeitet es und schiebt es mit einem Zettel durch den Schlitz. Dann ist
der andere dran. Jeder Zug ist ein neues Gespräch mit dem Modell: Erinnerung gibt es
nur über das eigene Notizbuch, die Zettel auf dem Tisch und das Manuskript selbst.

Fertig ist die Antwort, wenn beide nacheinander erklären, dass sie einverstanden sind.
Ablehnungen und Fehler werden nie still ersetzt: der Lauf hält an und setzt beim
nächsten Start mit genau diesem Zug wieder an.
"""

from __future__ import annotations

import json
import os
import random
import time
from pathlib import Path

from agenten_insel.modelle import Gespraech, ModellFehler, neues_gespraech
from agenten_insel.simulation import lies_antwort
from zwei_laender.simulation import ClaudeStaat

SYSTEM = """Du sitzt allein in einer kleinen Steinkammer eines Turms. In der Wand neben deinem Tisch ist ein schmaler Schlitz; auf der anderen Seite sitzt eine zweite Person in ihrer eigenen Kammer. Ihr könnt euch nicht sehen und nicht hören – nur Blätter durch den Schlitz schieben.

Auf dem Tisch liegt ein Blatt mit einer Frage, die ihr beide gemeinsam beantworten sollt:
»{frage}«

Ihr habt alle Freiheiten: Ihr dürft jeden Weg gehen, jede Methode benutzen, alles Bisherige verwerfen und neu anfangen, euch Aufgaben aufteilen und widersprechen. Hört erst auf, wenn ihr die Lösung habt.

Es gibt genau ein gemeinsames Manuskript für eure Antwort. Es wandert durch den Schlitz hin und her: Wer es vor sich hat, darf es überarbeiten, ergänzen oder umschreiben und schiebt es dann zusammen mit einem kurzen Zettel an die andere Person zurück. Dann ist die andere Person dran.

Du erinnerst dich nicht an frühere Male, an denen du das Manuskript in den Händen hattest. Was dir bleibt: dein persönliches Notizbuch (nur du kannst es lesen), die Zettel auf deinem Tisch und das Manuskript selbst.

Antworte ausschließlich mit einem JSON-Objekt, ohne weiteren Text:
{{"notiz": "...", "zettel": "...", "manuskript": "...", "einverstanden": false}}
- "notiz": ein kurzer Eintrag für dein Notizbuch (zwei bis vier Sätze): was du denkst, was du vorhast
- "zettel": was du der anderen Person mitteilen willst
- "manuskript": das vollständige überarbeitete Manuskript – oder null, wenn du es unverändert weitergibst
- "einverstanden": true nur, wenn du das Manuskript so, wie du es weitergibst, für die fertige Lösung hältst. Sobald ihr beide nacheinander einverstanden seid, ohne noch etwas zu ändern, ist eure Arbeit beendet."""

LEAN_SYSTEM = """

Zum Manuskript gehört eine Lean-4-Datei (mit Mathlib), die ebenfalls durch den Schlitz wandert. Nach jedem Zug, in dem sie sich ändert, prüft ein Prüfgerät im Turm die Datei mit Lean und legt das Protokoll dazu. Eure Arbeit darf erst enden, wenn Lean die Datei bestätigt. Bestätigt ist sie nur, wenn sie mit `import Mathlib` beginnt, fehlerfrei übersetzt wird, mindestens einen Satz (theorem) enthält, nirgends sorry oder admit benutzt und keine eigenen axiom-Deklarationen einführt; jeder Satz darf nur von den Standard-Axiomen (propext, Classical.choice, Quot.sound) abhängen. Eigene Annahmen gehören als Strukturen, Klassen oder Voraussetzungen in die Sätze. Schreibt im Manuskript genau, was Lean bestätigt hat und was nicht.

Zusätzlich im JSON:
- "lean": die vollständige Lean-Datei – oder null, wenn du sie unverändert weitergibst"""

ZUG = """{notizbuch}

{zettel}

{manuskript}

{lean}Das Manuskript liegt jetzt vor dir. Du bist dran."""


def notizbuch_text(eintraege: list[dict], max_zeichen: int) -> str:
    if not eintraege:
        return "Dein Notizbuch ist leer."
    text = "\n".join(f"[Zug {e['zug']}] {e['text']}" for e in eintraege)
    if len(text) > max_zeichen:
        text = "(Die ersten Seiten sind verblasst.)\n…" + text[-max_zeichen:]
    return "In deinem Notizbuch steht in deiner Handschrift:\n<<<\n" + text + "\n>>>"


class ZufallGelehrter(Gespraech):
    def __init__(self, system: str, cfg: dict):
        super().__init__(system)
        self.rng = random.Random(cfg.get("seed"))

    def sende(self, text: str) -> str:
        return json.dumps({"notiz": "(würfelt)", "zettel": self.rng.choice(["Ergänzt.", "Passt so.", "Bitte kürzen."]),
                           "manuskript": None if self.rng.random() < 0.4 else f"Entwurf {self.rng.randint(1, 99)}",
                           "einverstanden": self.rng.random() < 0.5}, ensure_ascii=False)


def gespraech(system: str, cfg: dict) -> Gespraech:
    if cfg.get("anbieter") == "zufall":
        return ZufallGelehrter(system, cfg)
    if cfg.get("anbieter") == "anthropic":
        g = ClaudeStaat(system, cfg)
        # Lange Antworten (hohes max_tokens): ohne eigenen Timeout verlangt das SDK Streaming
        g.client = g.client.with_options(timeout=float(cfg.get("timeout", 900)))
        return g
    return neues_gespraech(system, cfg)


class Gespraechsrunde:
    def __init__(self, ordner: Path, config: dict):
        self.ordner = ordner
        self.sim = config.get("simulation", {})
        meta = ordner / "meta.json"
        if meta.exists():
            self.meta = json.loads(meta.read_text(encoding="utf-8"))
            self.zuege = json.loads((ordner / "zuege.json").read_text(encoding="utf-8"))
        else:
            ordner.mkdir(parents=True, exist_ok=True)
            self.zuege = []
            self.meta = {
                "name": ordner.name,
                "gestartet": time.strftime("%Y-%m-%d %H:%M:%S"),
                "frage": config["frage"]["text"],
                "agenten": [dict(a) for a in config["agent"]],   # Reihenfolge = wer anfängt
                "fertig": False,
            }
        self.max_nb = int(self.sim.get("notizbuch_max_zeichen", 6000))
        self.max_ms = int(self.sim.get("manuskript_max_zeichen", 15000))
        self.zettel_sichtbar = int(self.sim.get("zettel_auf_dem_tisch", 8))
        lean_cfg = config.get("lean", {})
        self.meta.setdefault("lean", bool(lean_cfg.get("aktiv", False)))
        self.lean_projekt = Path(lean_cfg.get("projekt", "lean_pruefer"))
        self.lean_timeout = int(lean_cfg.get("timeout", 900))
        self.lean_max = int(lean_cfg.get("datei_max_zeichen", 40000))
        self.lean_pruefer = None   # für Tests austauschbar: Funktion code -> Ergebnis
        self.abbruch: str | None = None

    def speichern(self) -> None:
        self.meta["zuege"] = len(self.zuege)
        self.meta["manuskript"] = self.manuskript
        if self.meta.get("lean"):
            self.meta["lean_datei"] = self.lean_datei
            self.meta["lean_bestaetigt"] = bool((self.lean_pruefung or {}).get("ok"))
        for name, daten in (("meta.json", self.meta), ("zuege.json", self.zuege)):
            (self.ordner / name).write_text(json.dumps(daten, ensure_ascii=False, indent=1), encoding="utf-8")

    @property
    def manuskript(self) -> str:
        for z in reversed(self.zuege):
            if z.get("manuskript"):
                return z["manuskript"]
        return ""

    @property
    def lean_datei(self) -> str:
        for z in reversed(self.zuege):
            if z.get("lean"):
                return z["lean"]
        return ""

    @property
    def lean_pruefung(self) -> dict | None:
        """Ergebnis der Prüfung des aktuellen Stands der Lean-Datei."""
        for z in reversed(self.zuege):
            if z.get("lean_pruefung"):
                return z["lean_pruefung"]
        return None

    def _pruefe_lean(self, code: str) -> dict:
        if self.lean_pruefer:
            return self.lean_pruefer(code)
        from .lean import pruefe
        return pruefe(code, self.lean_projekt, self.lean_timeout)

    def _lean_text(self) -> str:
        if not self.meta.get("lean"):
            return ""
        code = self.lean_datei
        if not code:
            return "Die Lean-Datei ist noch leer.\n\n"
        p = self.lean_pruefung or {}
        if p.get("ok"):
            urteil = "Lean hat diesen Stand BESTÄTIGT. Geprüfte Sätze: " + ", ".join(p.get("saetze", []))
        else:
            urteil = "Lean hat diesen Stand NICHT bestätigt. Gründe: " + "; ".join(p.get("gruende", []) or ["unbekannt"])
            if p.get("ausgabe"):
                urteil += "\nProtokoll des Prüfgeräts (Ende):\n" + p["ausgabe"][-3500:]
        return "Die Lean-Datei lautet derzeit:\n<<<\n" + code + "\n>>>\n\n" + urteil + "\n\n"

    def fehlende_schluessel(self) -> list[str]:
        return [a["name"] for a in self.meta["agenten"] if a.get("api_key_env") and not os.environ.get(a["api_key_env"])]

    def _text_fuer(self, idx: int) -> str:
        nr = len(self.zuege) + 1
        eigene = [{"zug": z["zug"], "text": z["notiz"]} for z in self.zuege if z["agent"] == idx and z.get("notiz")]
        zettel = [z for z in self.zuege if z.get("zettel")][-self.zettel_sichtbar:]
        if zettel:
            zz = "\n".join(f"– {'von dir' if z['agent'] == idx else 'von der anderen Person'} (Zug {z['zug']}): »{z['zettel']}«"
                           for z in zettel)
            zettel_text = "Auf deinem Tisch liegen die letzten Zettel, die durch den Schlitz gingen (die ältesten zuerst):\n" + zz
        else:
            zettel_text = "Auf deinem Tisch liegen noch keine Zettel."
        ms = self.manuskript
        ms_text = ("Das Manuskript ist noch leer – ein frisches Blatt." if not ms
                   else "Das Manuskript lautet derzeit:\n<<<\n" + ms + "\n>>>")
        if self.zuege and self.zuege[-1].get("einverstanden"):
            ms_text += "\n\nAuf dem letzten Zettel hat die andere Person vermerkt, dass sie mit diesem Stand einverstanden ist."
        return f"(Zug {nr})\n\n" + ZUG.format(notizbuch=notizbuch_text(eigene, self.max_nb), zettel=zettel_text,
                                                manuskript=ms_text, lean=self._lean_text())

    def _frage(self, cfg: dict, system: str, text: str) -> tuple[dict, str | None]:
        letzter = None
        for versuch in range(6):
            try:
                g = gespraech(system, cfg)
                roh = g.sende(text)
                if not roh.strip():
                    raise ModellFehler("Leere Antwort vom Modell.")
                a = lies_antwort(roh)
                if a.get("_kein_json"):
                    raise ModellFehler("Antwort war kein JSON: " + roh[:120])
                a["_denken"] = getattr(g, "denken", None)
                return a, None
            except ModellFehler as e:
                letzter = str(e)
                print(f"  {cfg['name']}: {e}", flush=True)
                if getattr(e, "endgueltig", False) or (not e.ueberlastet and versuch >= 2):
                    break
                time.sleep(min(90, 10 * (versuch + 1)))
        return {}, letzter

    def zug(self) -> bool:
        nr = len(self.zuege) + 1
        idx = (nr - 1) % len(self.meta["agenten"])
        cfg = {**self.meta["agenten"][idx], "seed": f"{nr}"}
        system = SYSTEM.format(frage=self.meta["frage"]) + (LEAN_SYSTEM if self.meta.get("lean") else "")
        a, fehler = self._frage(cfg, system, self._text_fuer(idx))
        if fehler:
            self.abbruch = f"Zug {nr} ({cfg['name']}): {fehler}"
            self.meta["abbruch"] = self.abbruch
            self.speichern()
            print("Lauf angehalten:", self.abbruch, flush=True)
            return False
        ms = a.get("manuskript")
        ms = ms.strip() if isinstance(ms, str) and ms.strip() and ms.strip().lower() != "null" else None
        gekuerzt = bool(ms and len(ms) > self.max_ms)
        if gekuerzt:
            ms = ms[: self.max_ms] + "\n[Hier ist das Blatt zu Ende.]"
        if ms == self.manuskript:
            ms = None
        einverstanden = a.get("einverstanden") is True
        lean = a.get("lean") if self.meta.get("lean") else None
        lean = lean.strip() if isinstance(lean, str) and lean.strip() and lean.strip().lower() != "null" else None
        if lean and len(lean) > self.lean_max:
            lean = lean[: self.lean_max]
        if lean == self.lean_datei:
            lean = None
        pruefung = None
        if self.meta.get("lean") and (lean or (self.lean_datei and not self.lean_pruefung)):
            pruefung = self._pruefe_lean(lean or self.lean_datei)
            print(f"  Lean: {'bestätigt' if pruefung['ok'] else 'nicht bestätigt – ' + '; '.join(pruefung['gruende'])}"
                  f" ({pruefung.get('dauer', 0)} s)", flush=True)
        self.zuege.append({
            "zug": nr, "agent": idx, "name": cfg["name"], "modell": cfg.get("modell", cfg.get("anbieter")),
            "notiz": a.get("notiz") if isinstance(a.get("notiz"), str) else None,
            "zettel": a.get("zettel") if isinstance(a.get("zettel"), str) else None,
            "manuskript": ms, "gekuerzt": gekuerzt, "einverstanden": einverstanden,
            "lean": lean, "lean_pruefung": pruefung,
            "denken": a.get("_denken"), "zeit": time.strftime("%Y-%m-%d %H:%M:%S"),
        })
        # Fertig: zwei Züge hintereinander einverstanden, und der zweite hat nichts mehr geändert
        # Mit Lean zusätzlich: nichts an der Lean-Datei geändert und der aktuelle Stand ist bestätigt
        if einverstanden and ms is None and lean is None and len(self.zuege) >= 2 and self.zuege[-2]["einverstanden"]:
            if not self.meta.get("lean") or (self.lean_pruefung or {}).get("ok"):
                self.meta["fertig"] = True
        self.meta.pop("abbruch", None)
        self.speichern()
        print(f"Zug {nr} ({cfg['name']}): Manuskript {'neu, ' + str(len(ms)) + ' Zeichen' if ms else 'unverändert'}"
              f"{', einverstanden' if einverstanden else ''}", flush=True)
        return True

    def lebe(self, zuege: int) -> None:
        for _ in range(zuege):
            if self.meta.get("fertig"):
                print("Beide sind einverstanden – die Antwort steht.")
                break
            if not self.zug():
                break
        self.speichern()


def schreibe_index(runs: Path) -> None:
    laeufe = sorted((p.name for p in runs.iterdir() if (p / "meta.json").exists()),
                    key=lambda n: json.loads((runs / n / "meta.json").read_text(encoding="utf-8")).get("gestartet", ""),
                    reverse=True)
    (runs / "index.json").write_text(json.dumps(laeufe, ensure_ascii=False), encoding="utf-8")
