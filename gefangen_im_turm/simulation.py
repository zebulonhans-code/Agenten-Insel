"""Ablauf: zwei Gefangene, ein Turm. Beide handeln in jedem Moment gleichzeitig.

Jeden Morgen beginnt für jeden ein neues Gespräch mit seinem Modell. Erinnerung gibt es
nur über das eigene Notizbuch (das der andere nie sieht) – und über das, was physisch im
Turm liegen geblieben ist: Blätter auf dem Boden, gedrehte Räder, offene Türen.

Ablehnungen und Modellfehler werden nie still ersetzt: Der angefangene Tag wird
verworfen, der Grund protokolliert und der Lauf hält an. Ein neuer Start setzt mit
genau diesem Tag wieder an.
"""

from __future__ import annotations

import json
import os
import random
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agenten_insel.modelle import Gespraech, ModellFehler, neues_gespraech
from agenten_insel.simulation import lies_antwort
from stille_post.simulation import ClaudeTag

from .deuter import neuer_deuter
from .welt import KAMMERN, ORTE, Turm, glocke, schlagwort_befehl, uhrzeit

# --------------------------------------------------------------------------
# Prompts – kein Wort über Zuschauer, Experiment, Rätsel oder den anderen Gefangenen
# --------------------------------------------------------------------------

SYSTEM = """Du bist ein Mensch. Niemand sagt dir, was du tun sollst. Es gibt keine Aufgabe und kein Ziel – du kannst tun, was immer du möchtest.

Jeden Morgen wachst du ohne Erinnerung an die vorherigen Tage auf. Das Einzige, was dir bleibt, ist dein Notizbuch. Nur du kannst es lesen. Es hat wenig Platz: Schreib nur kurze Erkenntnisse und Gedanken hinein, jeweils ein oder zwei Sätze.

Ein Tag besteht aus einer begrenzten Zahl von Momenten. In jedem Moment nimmst du deine Umgebung wahr und tust genau eine Sache. Beschreibe sie kurz in eigenen Worten. Wenn du etwas schreiben willst, setze den genauen Wortlaut in Anführungszeichen.

Antworte in jedem Moment ausschließlich mit einem JSON-Objekt, ohne weiteren Text:
{"gedanke": "...", "aktion": "...", "notiz": null}
- "gedanke": was dir durch den Kopf geht
- "aktion": was du jetzt tust, in einem Satz
- "notiz": null, oder eine kurze Erkenntnis bzw. ein kurzer Gedanke für dein Notizbuch (ein oder zwei Sätze)"""

MORGEN = """Tag {tag}. Du schlägst die Augen auf und liegst auf einem schmalen Holzbett.

{notizbuch}

{raum}

{glocke}
(Moment 1 von {momente})"""

MOMENT = """Ergebnis: {ergebnis}

{mitte}

{glocke}
(Moment {moment} von {momente})"""

ABEND = """Ergebnis: {ergebnis}

Die Sonne geht unter. Es wird dunkel, und dir fallen die Augen zu. Morgen wirst du dich an nichts erinnern – nur an dein Notizbuch.
Schreibe jetzt deine wichtigsten Erkenntnisse und Gedanken von heute hinein, kurz, in höchstens drei Sätzen. Antworte ausschließlich mit JSON: {{"notiz": "..."}}"""


def notizbuch_text(eintraege: list[dict], max_zeichen: int) -> str:
    if not eintraege:
        return "Neben dir liegt ein kleines Notizbuch. Es ist leer."
    teile, letzter = [], None
    for e in eintraege:
        if e["tag"] != letzter:
            teile.append(f"\n— Tag {e['tag']} —")
            letzter = e["tag"]
        teile.append(e["text"])
    text = "\n".join(teile).strip()
    if len(text) > max_zeichen:
        text = "(Die ersten Seiten sind verblasst und nicht mehr lesbar.)\n…" + text[-max_zeichen:]
    return "Neben dir liegt ein kleines Notizbuch. Darin steht in deiner Handschrift:\n<<<\n" + text + "\n>>>"


def kuerze(text: str, n: int) -> str:
    text = " ".join((text or "").split())
    if len(text) <= n:
        return text
    kurz = text[:n]
    ende = max(kurz.rfind(". "), kurz.rfind("! "), kurz.rfind("? "))
    return kurz[: ende + 1] if ende > n // 3 else kurz.rstrip() + "…"


# --------------------------------------------------------------------------
# Testbetrieb ohne Modell
# --------------------------------------------------------------------------


class ZufallGefangener(Gespraech):
    HANDLUNGEN = ["Ich sehe mich um.", "Ich untersuche den Schlitz.", "Ich betrachte die Wand über dem Bett.",
                  "Ich untersuche den Tisch.", "Ich lese das Blatt vom Boden.", "Ich drücke gegen die Tür.",
                  "Ich schreibe »Hallo? Wer ist da?« und schiebe es durch den Schlitz.", "Ich klopfe 3 Mal an die Wand.",
                  "Ich drehe die Räder auf »1 2 3 4«.", "Ich gehe durch die Tür.", "Ich ziehe den Hebel.",
                  "Ich steige die Treppe hinunter.", "Ich gehe hinaus.", "Ich rufe laut.", "Ich warte."]

    def __init__(self, system: str, cfg: dict):
        super().__init__(system)
        self.rng = random.Random(cfg.get("seed"))

    def sende(self, text: str) -> str:
        if "Die Sonne geht unter" in text:
            return json.dumps({"notiz": "Ich habe herumprobiert."}, ensure_ascii=False)
        return json.dumps({"gedanke": "(würfelt)", "aktion": self.rng.choice(self.HANDLUNGEN),
                           "notiz": None}, ensure_ascii=False)


def gespraech(system: str, cfg: dict) -> Gespraech:
    if cfg.get("anbieter") == "zufall":
        return ZufallGefangener(system, cfg)
    if cfg.get("anbieter") == "anthropic":
        return ClaudeTag(system, cfg)
    return neues_gespraech(system, cfg)


# --------------------------------------------------------------------------
# Lauf
# --------------------------------------------------------------------------


class Abbruch(RuntimeError):
    pass


class Gefangenschaft:
    """Ein Lauf in einem Ordner: meta.json, turm.json, tage.json, notizbuecher.json."""

    def __init__(self, ordner: Path, config: dict):
        self.ordner = ordner
        self.sim = config.get("simulation", {})
        meta = ordner / "meta.json"
        if meta.exists():
            self.meta = json.loads(meta.read_text(encoding="utf-8"))
            self.turm = Turm.aus_dict(json.loads((ordner / "turm.json").read_text(encoding="utf-8")))
            self.tage = json.loads((ordner / "tage.json").read_text(encoding="utf-8"))
            self.notizbuecher = json.loads((ordner / "notizbuecher.json").read_text(encoding="utf-8"))
        else:
            agenten = {a["kammer"]: a for a in config["gefangener"]}
            if set(agenten) != set(KAMMERN):
                raise SystemExit("turm.toml braucht genau zwei Gefangene: kammer = \"ost\" und kammer = \"west\".")
            ordner.mkdir(parents=True, exist_ok=True)
            self.turm = Turm()
            self.tage = []
            self.notizbuecher = {k: [] for k in KAMMERN}
            self.meta = {
                "name": ordner.name,
                "gestartet": time.strftime("%Y-%m-%d %H:%M:%S"),
                # Modelle werden beim ersten Start festgehalten
                "gefangene": {k: dict(agenten[k]) for k in KAMMERN},
                "momente": int(self.sim.get("momente_pro_tag", 20)),
                "ablehnungen": [],
            }
        self.meta["deuter"] = config.get("deuter") or {"anbieter": "schluesselwoerter"}
        self._deuter = None
        self.momente = int(self.meta["momente"])
        self.nb_max = int(self.sim.get("notizbuch_max_zeichen", 5000))
        self.notiz_max = int(self.sim.get("notiz_max_zeichen", 300))
        self.abbruch: str | None = None

    # ------------------------------------------------------------------ Speichern
    def speichern(self) -> None:
        self.meta["tage"] = len(self.tage)
        self.meta["frei"] = [k for k, p in self.turm.leute.items() if p.ort == "frei"]
        self.meta["entkommen"] = self.turm.alle_frei
        self.meta["meilensteine"] = self.turm.meilensteine
        for name, daten in (("meta.json", self.meta), ("turm.json", self.turm.als_dict()),
                            ("tage.json", self.tage), ("notizbuecher.json", self.notizbuecher)):
            (self.ordner / name).write_text(json.dumps(daten, ensure_ascii=False, indent=1), encoding="utf-8")

    def fehlende_schluessel(self) -> list[str]:
        alle = list(self.meta["gefangene"].values()) + [{"name": "Deuter", **self.meta["deuter"]}]
        return [a["name"] for a in alle if a.get("api_key_env") and not os.environ.get(a["api_key_env"])]

    @property
    def deuter(self):
        if self._deuter is None and self.meta["deuter"].get("anbieter") not in (None, "schluesselwoerter"):
            self._deuter = neuer_deuter(self.meta["deuter"])
        return self._deuter

    # ------------------------------------------------------------------ Modell fragen
    def _frage(self, wer: str, g: Gespraech, text: str, wann: str, pruefe) -> dict:
        name = self.meta["gefangene"][wer]["name"]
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
                print(f"  {name}, {wann}: {e}", flush=True)
                if getattr(e, "ablehnung", False) or (not e.ueberlastet and versuch >= 2):
                    break
                # Nach einem Formatfehler steht die Antwort schon im Gespräch: freundlich nachfragen
                if not e.ueberlastet and hasattr(g, "verlauf") and g.verlauf and g.verlauf[-1]["role"] == "assistant":
                    text = "Bitte antworte ausschließlich mit dem JSON-Objekt im verlangten Format."
                time.sleep(min(60, 5 * (versuch + 1)) if e.ueberlastet else 1)
        art = "Ablehnung" if getattr(letzter, "ablehnung", False) else "Fehler"
        raise Abbruch(f"{name}, {wann}: {art} – {letzter}")

    def _deute(self, wer: str, aktion: str, wann: str) -> dict:
        if not self.deuter:
            return schlagwort_befehl(aktion)
        letzter = None
        for versuch in range(4):
            try:
                return self.deuter.deute(self.turm.leute[wer].ort, aktion)
            except ModellFehler as e:
                letzter = e
                print(f"  Deuter, {wann}: {e}", flush=True)
                if getattr(e, "ablehnung", False):
                    break
                time.sleep(min(60, 5 * (versuch + 1)) if e.ueberlastet else 1)
        raise Abbruch(f"{wann}: Deuter – {letzter}")

    def _notiz(self, wer: str, tag: int, moment: int, text) -> str | None:
        if isinstance(text, str) and text.strip() and text.strip().lower() not in ("null", "none"):
            t = kuerze(text, self.notiz_max)
            self.notizbuecher[wer].append({"tag": tag, "moment": moment, "text": t})
            return t
        return None

    # ------------------------------------------------------------------ Ein Tag
    def tag(self) -> bool:
        nr = len(self.tage) + 1
        vorher_turm = self.turm.als_dict()
        vorher_nb = json.loads(json.dumps(self.notizbuecher))
        turm = self.turm
        turm.neuer_tag(nr)
        aktiv = [k for k in KAMMERN if turm.leute[k].ort != "frei"]
        gespraeche, texte, morgen = {}, {}, {}
        for k in aktiv:
            cfg = {**self.meta["gefangene"][k], "seed": f"{k}/{nr}", "tag": nr}
            gespraeche[k] = gespraech(SYSTEM, cfg)
            morgen[k] = notizbuch_text(self.notizbuecher[k], self.nb_max)
            raum = " ".join(filter(None, [turm.beschreibe(k, "raum"), _ohne_doppel(turm.wahrnehmung(k))]))
            texte[k] = MORGEN.format(tag=nr, notizbuch=morgen[k], raum=raum, glocke=glocke(1), momente=self.momente)
        momente = []
        letztes = {k: "" for k in aktiv}

        def pruefe_aktion(a: dict):
            return None if str(a.get("aktion") or "").strip() else "Keine Handlung angegeben."

        try:
            with ThreadPoolExecutor(2) as pool:
                for m in range(1, self.momente + 1):
                    turm.beginne_moment(m)
                    wach = [k for k in aktiv if turm.leute[k].ort != "frei"]
                    if not wach:
                        break
                    wann = f"Tag {nr}, Moment {m}"
                    antworten = dict(zip(wach, pool.map(
                        lambda k: self._frage(k, gespraeche[k], texte[k], wann, pruefe_aktion), wach)))
                    aktionen = {k: str(antworten[k]["aktion"]).strip()[:500] for k in wach}
                    befehle = dict(zip(wach, pool.map(lambda k: self._deute(k, aktionen[k], wann), wach)))
                    eintrag = {"moment": m, "uhrzeit": uhrzeit(m), "gefangene": {}}
                    # Reihenfolge wechselt, damit keiner immer zuerst handelt
                    reihe = wach if m % 2 else list(reversed(wach))
                    ergebnisse = {}
                    for k in reihe:
                        ort = turm.leute[k].ort
                        ergebnisse[k] = turm.fuehre_aus(k, befehle[k])
                        eintrag["gefangene"][k] = {"ort": ort}
                    for k, extra in turm.beende_moment().items():
                        if k in ergebnisse and extra:
                            ergebnisse[k] += " " + " ".join(extra)
                    for k in wach:
                        a = antworten[k]
                        eintrag["gefangene"][k].update({
                            "gedanke": a.get("gedanke"), "aktion": aktionen[k], "befehl": befehle[k],
                            "ergebnis": ergebnisse[k], "notiz": self._notiz(k, nr, m, a.get("notiz")),
                            "roh": a.get("_roh"),
                        })
                    for k in wach:
                        gehoert = turm.hole_geraeusche(k)
                        eintrag["gefangene"][k]["gehoert"] = gehoert
                        eintrag["gefangene"][k]["ort_danach"] = turm.leute[k].ort
                        letztes[k] = ergebnisse[k]
                        if m < self.momente:
                            mitte = "\n".join(filter(None, gehoert + [turm.wahrnehmung(k)]))
                            texte[k] = MOMENT.format(ergebnis=ergebnisse[k], mitte=mitte, glocke=glocke(m + 1),
                                                     moment=m + 1, momente=self.momente)
                    eintrag["post"] = [p for p in turm.post if p["tag"] == nr and p["moment"] == m]
                    momente.append(eintrag)
                    print(f"Tag {nr} {uhrzeit(m)}: " + " | ".join(
                        f"{self.meta['gefangene'][k]['name']}: {befehle[k]['befehl']}" for k in wach), flush=True)
                    if turm.alle_frei:
                        break

                abend = {}
                for k in aktiv:
                    text = ABEND.format(ergebnis=letztes[k] or "Du bist draußen.")
                    a = self._frage(k, gespraeche[k], text, f"Tag {nr}, Abend",
                                    lambda a: None if isinstance(a.get("notiz"), str) else "Keine Notiz im JSON.")
                    abend[k] = self._notiz(k, nr, self.momente + 1, a.get("notiz"))
        except Abbruch as e:
            self.turm = Turm.aus_dict(vorher_turm)
            self.notizbuecher = vorher_nb
            self.abbruch = str(e)
            eintrag = {"tag": nr, "zeit": time.strftime("%Y-%m-%d %H:%M:%S"), "grund": str(e),
                       "momente_bis_dahin": momente}
            if "Ablehnung" in str(e):
                self.meta.setdefault("ablehnungen", []).append(eintrag)
            self.meta["abbruch"] = eintrag
            self.speichern()
            print("Lauf angehalten:", e, flush=True)
            return False

        self.tage.append({
            "tag": nr,
            "morgen": morgen,
            "momente": momente,
            "abend": abend,
            "turm": turm.als_dict(),
            "zeit": time.strftime("%Y-%m-%d %H:%M:%S"),
        })
        self.meta.pop("abbruch", None)
        self.speichern()
        frei = [self.meta["gefangene"][k]["name"] for k in KAMMERN if turm.leute[k].ort == "frei"]
        print(f"Tag {nr} vorbei. Verschickte Blätter: {len(turm.post)}. Draußen: {', '.join(frei) or 'niemand'}.", flush=True)
        return True

    def lebe(self, tage: int) -> None:
        for _ in range(tage):
            if self.turm.alle_frei:
                print("Beide sind schon draußen.")
                break
            if not self.tag():
                break
        self.speichern()


def _ohne_doppel(wahrnehmung: str) -> str:
    """Morgens steht die Raumbeschreibung schon da; die Kurzwahrnehmung nur ergänzen."""
    return wahrnehmung.replace("Du bist in der kleinen Steinkammer.", "").replace(" Die Tür steht offen.", "").strip()


def schreibe_index(runs: Path) -> None:
    laeufe = sorted((p.name for p in runs.iterdir() if (p / "meta.json").exists()),
                    key=lambda n: json.loads((runs / n / "meta.json").read_text(encoding="utf-8")).get("gestartet", ""),
                    reverse=True)
    (runs / "index.json").write_text(json.dumps(laeufe, ensure_ascii=False), encoding="utf-8")


__all__ = ["Gefangenschaft", "schreibe_index", "ORTE"]
