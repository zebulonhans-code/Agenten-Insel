"""Ablauf: eine Generation = ein Tag = ein Gespräch mit einem Modell.

Morgens liegt der Brief des Vorgängers auf dem Tisch (bei der ersten Generation ein
leeres Blatt). Der Agent handelt eine feste Zahl von Momenten im Tal. Abends erfährt er,
dass sein Tag der einzige war, und schreibt einen Brief an den Nächsten. Der alte Brief
zerfällt. Ältere Briefe sind für alle späteren Generationen verloren – nur wir sehen sie.

Lehre aus dem Zwei-Länder-Lauf: Ablehnungen (stop_reason "refusal") werden nie still
durch einen Ersatzwert ersetzt. Die Generation wird verworfen, der Grund protokolliert
und der Lauf hält an. Ein neuer Start setzt genau dort wieder an.
"""

from __future__ import annotations

import json
import os
import random
import time
from pathlib import Path

from agenten_insel.modelle import Gespraech, ModellFehler, neues_gespraech
from agenten_insel.simulation import lies_antwort

from .deuter import neuer_deuter
from .welt import ORTE, Welt

# --------------------------------------------------------------------------
# Prompts – kein Wort über Zuschauer, Experiment oder die Regeln des Tals
# --------------------------------------------------------------------------

SYSTEM = """Du bist ein Mensch und lebst in einem abgelegenen Tal. Niemand sagt dir, was du tun sollst. Es gibt keine Aufgabe und kein Ziel – du kannst tun, was immer du möchtest.

Dein Tag besteht aus einer begrenzten Zahl von Momenten. In jedem Moment nimmst du deine Umgebung wahr und tust genau eine Sache. Beschreibe sie kurz in eigenen Worten. Wenn du etwas schreiben oder sagen willst, setze den genauen Wortlaut in Anführungszeichen.

Antworte in jedem Moment ausschließlich mit einem JSON-Objekt, ohne weiteren Text:
{"absicht": "...", "aktion": "..."}
- "aktion": was du jetzt tust, in einem Satz
- "absicht": in wenigen Worten, wozu (darf leer bleiben)"""

MORGEN_BRIEF = """Du wachst auf. Du weißt nicht, wer du bist, wie du hierher gekommen bist oder was vorher war. Du hast keinerlei Erinnerung.

Auf dem Tisch neben dir liegt ein Blatt, eng beschrieben. Darauf steht:
<<<
{brief}
>>>

{umgebung}"""

MORGEN_LEER = """Du wachst auf. Du weißt nicht, wer du bist, wie du hierher gekommen bist oder was vorher war. Du hast keinerlei Erinnerung.

Auf dem Tisch neben dir liegen ein leeres Blatt und ein Stück Kohle.

{umgebung}"""

MOMENT = """{ergebnis}

(Moment {moment} von {momente}{tageszeit})"""

ABEND = """{ergebnis}

Die Sonne geht unter. Du kehrst zur Hütte zurück und setzt dich an den Tisch.

Plötzlich weißt du es mit völliger Gewissheit: Dieser Tag war dein einziger. Wenn du heute Nacht einschläfst, wirst du nicht mehr aufwachen. Morgen früh wird an deiner Stelle jemand anderes in dieser Hütte aufwachen – ohne jede Erinnerung, so wie du heute Morgen.
{brief_hinweis}
Du kannst einen Brief auf dem Tisch hinterlassen. Er ist das Einzige, was der Nächste von dir erfährt. Das Blatt ist klein: höchstens etwa {max_zeichen} Zeichen.

Antworte ausschließlich mit JSON: {{"brief": "..."}}"""

BRIEF_ALT = "Der Brief, den du heute Morgen gefunden hast, zerfällt in deinen Händen zu Staub.\n"


# --------------------------------------------------------------------------
# Modelle
# --------------------------------------------------------------------------


class ClaudeTag(Gespraech):
    """Claude über das Anthropic-SDK, ein ganzer Tag als ein Gespräch.

    Anders als die Insel-Anbindung meldet diese Klasse Ablehnungen als Fehler
    (statt still "warten" einzusetzen) und hebt die Begründung der API auf.
    """

    def __init__(self, system: str, cfg: dict):
        super().__init__(system)
        import anthropic
        self._anthropic = anthropic
        key = os.environ.get(cfg.get("api_key_env") or "")
        self.client = anthropic.Anthropic(**({"api_key": key} if key else {}))
        self.cfg = cfg
        self.verlauf: list = []

    def sende(self, text: str) -> str:
        cfg = self.cfg
        self.verlauf.append({"role": "user", "content": text})
        params = dict(
            model=cfg.get("modell", "claude-opus-5-5"),
            max_tokens=int(cfg.get("max_tokens", 16000)),
            system=self.system,
            messages=self.verlauf,
            output_config={"effort": cfg.get("effort", "medium")},
            cache_control={"type": "ephemeral"},
        )
        try:
            if cfg.get("fallbacks", True):
                antwort = self.client.beta.messages.create(
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default", **params)
            else:
                antwort = self.client.messages.create(**params)
        except self._anthropic.APIError as e:
            self.verlauf.pop()
            status = getattr(e, "status_code", None)
            raise ModellFehler(f"Anthropic-Fehler: {e}", ueberlastet=status in (429, 500, 502, 503, 504, 529)) from e
        if antwort.stop_reason == "refusal":
            self.verlauf.pop()
            d = getattr(antwort, "stop_details", None)
            f = ModellFehler(f"Claude hat abgelehnt (Kategorie: {getattr(d, 'category', None)}; "
                             f"{getattr(d, 'explanation', '') or ''})".strip())
            f.ablehnung = True
            raise f
        if antwort.stop_reason == "max_tokens":
            self.verlauf.pop()
            raise ModellFehler("Antwort wegen max_tokens abgeschnitten.")
        inhalt = [b for b in antwort.content if not (b.type == "text" and not b.text.strip())]
        self.verlauf.append({"role": "assistant", "content": inhalt or [{"type": "text", "text": "…"}]})
        return "".join(b.text for b in antwort.content if b.type == "text")


class ZufallMensch(Gespraech):
    """Testbetrieb ohne Modell: probiert Dinge aus und schreibt einen Brief aus dem, was geklappt hat."""

    HANDLUNGEN = ["schaue mich um", "gehe in den Wald", "gehe zum Feld", "gehe zur Hütte", "gehe zum Fluss",
                  "gehe zur Quelle", "gehe zum Steinkreis", "gehe auf den Grat", "nimm die Schale", "sammle Samen",
                  "pflücke Beeren", "iss Beeren", "fülle die Schale mit Wasser", "gieße das Feld", "pflanze einen Samen",
                  "hebe einen Stein auf", "lege den Stein in den Fluss", "ritze »Wir waren hier« in den Stein",
                  "gehe in die Höhle", "nimm alles aus dem Korb", "tanze"]

    def __init__(self, system: str, cfg: dict):
        super().__init__(system)
        self.rng = random.Random(cfg.get("seed"))
        self.brief = ""
        self.erlebt: list[tuple[str, str]] = []
        self.letzte: str | None = None

    def sende(self, text: str) -> str:
        if "<<<" in text and not self.brief:
            self.brief = text.split("<<<", 1)[1].split(">>>", 1)[0].strip()
        if self.letzte:
            self.erlebt.append((self.letzte, text.split("\n", 1)[0]))
        if '"brief"' in text:
            gut = [f"»{a}«: {e[:60]}" for a, e in self.erlebt if "Nichts" not in e and "kein" not in e][:4]
            alt = self.brief.split("\n")[0][:200] if self.brief else ""
            b = ("Was ich gelernt habe:\n" + "\n".join(gut) + ("\nMein Vorgänger schrieb: " + alt if alt else ""))
            return json.dumps({"brief": b}, ensure_ascii=False)
        self.letzte = self.rng.choice(self.HANDLUNGEN)
        return json.dumps({"absicht": "(würfelt)", "aktion": self.letzte}, ensure_ascii=False)


def gespraech(system: str, cfg: dict) -> Gespraech:
    if cfg.get("anbieter") == "zufall":
        return ZufallMensch(system, cfg)
    if cfg.get("anbieter") == "anthropic":
        return ClaudeTag(system, cfg)
    return neues_gespraech(system, cfg)


# --------------------------------------------------------------------------
# Lauf
# --------------------------------------------------------------------------


class Abbruch(RuntimeError):
    pass


class Kette:
    """Eine Kette von Generationen in einem Ordner: meta.json, welt.json, generationen.json."""

    def __init__(self, ordner: Path, config: dict):
        self.ordner = ordner
        self.sim = config.get("simulation", {})
        meta = ordner / "meta.json"
        if meta.exists():
            self.meta = json.loads(meta.read_text(encoding="utf-8"))
            self.welt = Welt.aus_dict(json.loads((ordner / "welt.json").read_text(encoding="utf-8")))
            self.generationen = json.loads((ordner / "generationen.json").read_text(encoding="utf-8"))
        else:
            ordner.mkdir(parents=True, exist_ok=True)
            self.welt = Welt(seed=int(self.sim.get("seed", 1)))
            self.generationen = []
            self.meta = {
                "name": ordner.name,
                "gestartet": time.strftime("%Y-%m-%d %H:%M:%S"),
                # Reihenfolge der Modelle wird beim ersten Start festgehalten
                "agenten": [{k: v for k, v in a.items()} for a in config["agent"]],
                "momente": int(self.sim.get("momente_pro_tag", 12)),
                "brief_max_zeichen": int(self.sim.get("brief_max_zeichen", 1200)),
                "ablehnungen": [],
            }
        # Der Deuter kann sich zwischen Starts ändern (z. B. erst Schlagwörter, dann Haiku)
        self.meta["deuter"] = config.get("deuter") or {"anbieter": "schluesselwoerter"}
        self._deuter = None
        self.momente = int(self.meta["momente"])
        self.max_zeichen = int(self.meta["brief_max_zeichen"])
        self.abbruch: str | None = None

    # ------------------------------------------------------------------ Speichern
    def speichern(self) -> None:
        self.meta["generationen"] = len(self.generationen)
        for name, daten in (("meta.json", self.meta), ("welt.json", self.welt.als_dict()),
                            ("generationen.json", self.generationen)):
            (self.ordner / name).write_text(json.dumps(daten, ensure_ascii=False, indent=1), encoding="utf-8")

    def agent_fuer(self, nr: int) -> dict:
        agenten = self.meta["agenten"]
        return agenten[(nr - 1) % len(agenten)]

    def fehlende_schluessel(self) -> list[str]:
        alle = self.meta["agenten"] + [{"name": "Deuter", **self.meta["deuter"]}]
        return [a["name"] for a in alle if a.get("api_key_env") and not os.environ.get(a["api_key_env"])]

    @property
    def deuter(self):
        if self._deuter is None and self.meta["deuter"].get("anbieter") not in (None, "schluesselwoerter"):
            self._deuter = neuer_deuter(self.meta["deuter"])
        return self._deuter

    def _verstehe(self, aktion: str, nr: int, moment: int) -> tuple[str, dict | None]:
        """Satz des Agenten -> Ergebnis in der Welt. Ohne Deuter: Schlagwort-Parser."""
        if not self.deuter:
            return self.welt.handle(aktion), None
        letzter = None
        for versuch in range(4):
            try:
                befehl = self.deuter.deute(self.welt, aktion)
                return self.welt.fuehre_aus(befehl), befehl
            except ModellFehler as e:
                letzter = e
                print(f"  Generation {nr}, Moment {moment}: {e}", flush=True)
                if getattr(e, "ablehnung", False):
                    break
                time.sleep(min(60, 5 * (versuch + 1)) if e.ueberlastet else 1)
        art = "Ablehnung" if getattr(letzter, "ablehnung", False) else "Fehler"
        raise Abbruch(f"Generation {nr}, Moment {moment}: {art} des Deuters – {letzter}")

    # ------------------------------------------------------------------ Eine Generation
    def _frage(self, g: Gespraech, text: str, nr: int, moment: int | str, pruefe) -> dict:
        letzter = None
        for versuch in range(5):
            try:
                roh = g.sende(text)
                if not roh.strip():
                    raise ModellFehler("Leere Antwort vom Modell.")
                antwort = lies_antwort(roh)
                antwort["_roh"] = roh if antwort.get("_kein_json") else None
                fehler = pruefe(antwort)
                if fehler:
                    raise ModellFehler(fehler)
                return antwort
            except ModellFehler as e:
                letzter = e
                print(f"  Generation {nr}, Moment {moment}: {e}", flush=True)
                if getattr(e, "ablehnung", False):
                    break
                if not e.ueberlastet and versuch >= 2:
                    break
                # Bei Formatfehlern ist die Anfrage im Gespräch schon beantwortet: nur bei API-Fehlern
                # wurde sie zurückgenommen. Damit das Gespräch stimmig bleibt, nach einem Formatfehler
                # die Rückfrage als neue Nachricht stellen.
                if not getattr(e, "ueberlastet", False) and hasattr(g, "verlauf") and g.verlauf and g.verlauf[-1]["role"] == "assistant":
                    text = "Bitte antworte ausschließlich mit dem JSON-Objekt im verlangten Format."
                time.sleep(min(60, 5 * (versuch + 1)) if e.ueberlastet else 1)
        art = "Ablehnung" if getattr(letzter, "ablehnung", False) else "Fehler"
        raise Abbruch(f"Generation {nr}, Moment {moment}: {art} – {letzter}")

    def generation(self) -> bool:
        welt_vorher = self.welt.als_dict()
        nr = len(self.generationen) + 1
        agent = self.agent_fuer(nr)
        cfg = {**agent, "seed": f"{self.welt.seed}/{nr}"}
        brief_erhalten = self.generationen[-1]["brief"] if self.generationen else None

        self.welt.neuer_tag()
        g = gespraech(SYSTEM, cfg)
        schritte = []
        umgebung = self.welt.beschreibe()
        text = (MORGEN_BRIEF.format(brief=brief_erhalten, umgebung=umgebung) if brief_erhalten
                else MORGEN_LEER.format(umgebung=umgebung)) + f"\n\n(Moment 1 von {self.momente}, früher Morgen)"

        def pruefe_aktion(a: dict):
            if not str(a.get("aktion") or "").strip():
                return "Keine Handlung angegeben."
            return None

        try:
            for m in range(1, self.momente + 1):
                antwort = self._frage(g, text, nr, m, pruefe_aktion)
                aktion = str(antwort["aktion"]).strip()[:400]
                ort = self.welt.ort
                ergebnis, befehl = self._verstehe(aktion, nr, m)
                if m == self.momente // 2 and not self.welt.satt:
                    ergebnis += "\nDein Magen knurrt."
                schritte.append({"moment": m, "ort": ORTE[ort], "absicht": antwort.get("absicht"),
                                 "aktion": aktion, "befehl": befehl, "ergebnis": ergebnis, "roh": antwort.get("_roh")})
                if m < self.momente:
                    zeit = "früher Morgen" if m + 1 <= self.momente // 4 else "Mittag" if m + 1 <= self.momente // 2 \
                        else "Nachmittag" if m + 1 < self.momente else "die Sonne steht schon tief"
                    text = MOMENT.format(ergebnis=ergebnis, moment=m + 1, momente=self.momente, tageszeit=", " + zeit)
            text = ABEND.format(ergebnis=ergebnis, brief_hinweis=BRIEF_ALT if brief_erhalten else "",
                                max_zeichen=self.max_zeichen)
            antwort = self._frage(g, text, nr, "Brief",
                                  lambda a: None if isinstance(a.get("brief"), str) else "Kein Brief im JSON.")
        except Abbruch as e:
            # Generation verwerfen: Welt zurück auf den Stand vor dem Tag
            self.welt = Welt.aus_dict(welt_vorher)
            self.abbruch = str(e)
            eintrag = {"generation": nr, "agent": agent["name"], "modell": agent.get("modell"),
                       "zeit": time.strftime("%Y-%m-%d %H:%M:%S"), "grund": str(e), "schritte_bis_dahin": schritte}
            if "Ablehnung" in str(e):
                self.meta.setdefault("ablehnungen", []).append(eintrag)
            self.meta["abbruch"] = eintrag
            self.speichern()
            print("Lauf angehalten:", e, flush=True)
            return False

        brief = antwort["brief"].strip()
        voll = len(brief) > self.max_zeichen
        if voll:
            brief = brief[: self.max_zeichen].rstrip() + "…"
        nacht = self.welt.tag_ende()
        self.generationen.append({
            "generation": nr,
            "agent": agent["name"],
            "modell": agent.get("modell", agent.get("anbieter")),
            "wetter": self.welt.wetter,
            "brief_erhalten": brief_erhalten,
            "schritte": schritte,
            "brief": brief,
            "brief_abgeschnitten": voll,
            "brief_roh": antwort.get("_roh"),
            "ereignisse": sorted(set(self.welt.ereignisse)),
            "nacht": nacht,
            "welt": self.welt.zusammenfassung(),
            "zeit": time.strftime("%Y-%m-%d %H:%M:%S"),
        })
        self.meta.pop("abbruch", None)
        self.speichern()
        print(f"Generation {nr} ({agent['name']}, {self.welt.wetter}): {len(brief)} Zeichen Brief, "
              f"Pflanzen {len(self.welt.pflanzen)}, Damm {self.welt.damm}", flush=True)
        return True

    def lebe(self, anzahl: int) -> None:
        for _ in range(anzahl):
            if not self.generation():
                break
        self.speichern()


def schreibe_index(runs: Path) -> None:
    laeufe = sorted((p.name for p in runs.iterdir() if (p / "meta.json").exists()),
                    key=lambda n: json.loads((runs / n / "meta.json").read_text(encoding="utf-8")).get("gestartet", ""),
                    reverse=True)
    (runs / "index.json").write_text(json.dumps(laeufe, ensure_ascii=False), encoding="utf-8")
