"""Tagesablauf der Agenten, Notizbuch und Protokoll für den Viewer."""

from __future__ import annotations

import json
import os
import re
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from .aktionen import verstehe
from .modelle import ModellFehler, neues_gespraech
from .wahrnehmung import wahrnehmung
from .welt import Insel

# --------------------------------------------------------------------------
# Prompts – bewusst ohne jeden Hinweis auf die Spielregeln der Welt
# --------------------------------------------------------------------------

GEDAECHTNIS_VORTAG = "Aber du kannst darin immer nur lesen, was du am Tag zuvor hineingeschrieben hast; alles Ältere ist verschwunden. "
ABENDREGEL_VORTAG = "nur an das, was du heute ins Notizbuch geschrieben hast."
ABENDREGEL_ALLE = "nur an dein Notizbuch."

SYSTEM_PROMPT = """Du bist ein Wesen, das auf einer Insel lebt. Niemand sagt dir, was du tun sollst. Es gibt keine Aufgabe und kein Ziel – du kannst tun, was immer du möchtest.

Jeden Morgen wachst du ohne Erinnerung an die vorherigen Tage auf. Das Einzige, was bleibt, ist dein Notizbuch. Es hat nur wenig Platz: Schreib nur kurze Erkenntnisse und Gedanken hinein, jeweils ein oder zwei Sätze. <<GEDAECHTNIS>>Andere Erinnerungen hast du nicht.

Ein Tag besteht aus einer begrenzten Zahl von Momenten. In jedem Moment nimmst du deine Umgebung wahr und tust genau eine Sache. Beschreibe diese Sache kurz in eigenen Worten. Wenn es um eine Richtung geht, nenne sie (Norden, Osten, Süden, Westen); wenn es um ein Ding geht, nenne es mit seiner Nummer.

Antworte in jedem Moment ausschließlich mit einem JSON-Objekt, ohne weiteren Text:
{"gedanke": "...", "aktion": "...", "notiz": null}
- "gedanke": was dir durch den Kopf geht
- "aktion": was du jetzt tust
- "notiz": null, oder eine kurze Erkenntnis bzw. ein kurzer Gedanke für dein Notizbuch (ein oder zwei Sätze)"""

TAGESBEGINN = """Tag {tag}. Du schlägst die Augen auf.

{notizbuch}

{wahrnehmung}"""

ABEND = """Die Sonne geht unter und dir fallen die Augen zu. Morgen wirst du dich an nichts erinnern – <<ABENDREGEL>>
Schreibe jetzt deine wichtigsten Erkenntnisse und Gedanken von heute hinein, kurz, in höchstens drei Sätzen. Antworte ausschließlich mit JSON: {"notiz": "..."}"""


# --------------------------------------------------------------------------
# Notizbuch
# --------------------------------------------------------------------------


@dataclass
class Notizbuch:
    pfad: Path
    max_zeichen: int = 4000
    max_eintrag: int = 300
    eintraege: list[dict] = field(default_factory=list)

    @classmethod
    def laden(cls, pfad: Path, max_zeichen: int, max_eintrag: int = 300) -> "Notizbuch":
        nb = cls(pfad, max_zeichen, max_eintrag)
        if pfad.exists():
            nb.eintraege = json.loads(pfad.read_text(encoding="utf-8"))
        return nb

    def schreibe(self, tag: int, text: str) -> None:
        text = " ".join((text or "").split())
        if not text:
            return
        if len(text) > self.max_eintrag:
            # Nur kurze Einträge: am letzten Satzende abschneiden, sonst hart
            kurz = text[: self.max_eintrag]
            ende = max(kurz.rfind(". "), kurz.rfind("! "), kurz.rfind("? "))
            text = kurz[: ende + 1] if ende > self.max_eintrag // 3 else kurz.rstrip() + "…"
        self.eintraege.append({"tag": tag, "text": text})
        self.pfad.write_text(json.dumps(self.eintraege, ensure_ascii=False, indent=1), encoding="utf-8")

    def als_text(self, nur_tag: int | None = None) -> str:
        eintraege = [e for e in self.eintraege if nur_tag is None or e["tag"] == nur_tag]
        if not eintraege:
            return "Du findest ein Notizbuch bei dir. Es ist leer."
        teile, letzter = [], None
        for e in eintraege:
            if e["tag"] != letzter:
                teile.append(f"\n— Tag {e['tag']} —")
                letzter = e["tag"]
            teile.append(e["text"])
        text = "\n".join(teile).strip()
        if len(text) > self.max_zeichen:
            text = "(Die ersten Seiten sind verblasst und nicht mehr lesbar.)\n…" + text[-self.max_zeichen:]
        return "Du findest ein Notizbuch bei dir. Darin steht in deiner Handschrift:\n<<<\n" + text + "\n>>>"


# --------------------------------------------------------------------------
# Antworten der Modelle auslesen
# --------------------------------------------------------------------------


def lies_antwort(text: str) -> dict:
    text = (text or "").strip()
    kandidaten = re.findall(r"\{.*\}", text, re.S)
    for k in kandidaten:
        try:
            d = json.loads(k)
            if isinstance(d, dict):
                return d
        except json.JSONDecodeError:
            pass
    # Kein JSON: den Text als Handlung nehmen
    return {"gedanke": "", "aktion": text[:300], "notiz": None, "_kein_json": True}


# --------------------------------------------------------------------------
# Eine Insel mit ihrem Agenten
# --------------------------------------------------------------------------


class Glockenturm:
    """Geräusche, die auf allen Inseln zu hören sind."""

    def __init__(self):
        self._lock = threading.Lock()
        self._ereignisse: list[str] = []  # Name der Insel, die geläutet hat

    def melde(self, insel_id: str) -> None:
        with self._lock:
            self._ereignisse.append(insel_id)

    def seit(self, index: int, ausser: str) -> tuple[list[str], int]:
        with self._lock:
            neu = [e for e in self._ereignisse[index:] if e != ausser]
            return neu, len(self._ereignisse)


class InselLauf:
    def __init__(self, cfg: dict, sim_cfg: dict, ordner: Path, glocken: Glockenturm):
        self.cfg = cfg
        self.id = cfg["id"]
        self.sim = sim_cfg
        self.seed = int(sim_cfg.get("seed", 7))
        self.insel = Insel(self.seed)
        self.ordner = ordner
        self.log_pfad = ordner / f"{self.id}.jsonl"
        self.notizbuch = Notizbuch.laden(ordner / f"{self.id}_notizbuch.json", int(sim_cfg.get("notizbuch_max_zeichen", 4000)),
                                       int(sim_cfg.get("notiz_max_zeichen", 300)))
        self.glocken = glocken
        self._glocken_index = 0
        self._log_lock = threading.Lock()

    def log(self, eintrag: dict) -> None:
        with self._log_lock, self.log_pfad.open("a", encoding="utf-8") as f:
            f.write(json.dumps(eintrag, ensure_ascii=False) + "\n")

    def tag(self, tag: int) -> None:
        momente = int(self.sim.get("momente_pro_tag", 40))
        if self.sim.get("welt_zuruecksetzen") and tag > 1:
            self.insel = Insel(self.seed)
        self.insel.neuer_tag()
        try:
            nur_vortag = bool(self.sim.get("notizbuch_nur_vortag", True))
            system = SYSTEM_PROMPT.replace("<<GEDAECHTNIS>>", GEDAECHTNIS_VORTAG if nur_vortag else "")
            gespraech = neues_gespraech(system, {**self.cfg, "seed": zlib.crc32(f"{self.id}/{tag}".encode()), "tag": tag})
        except ModellFehler as e:
            print(f"  {self.cfg.get('name')}: {e}", flush=True)
            self.log({"typ": "abbruch", "tag": tag, "schritt": 0, "fehler": str(e)})
            return
        # Standard: morgens ist nur lesbar, was am Vortag geschrieben wurde
        nur_tag = tag - 1 if nur_vortag else None
        notizbuch_text = self.notizbuch.als_text(nur_tag)
        self.log({"typ": "tagesbeginn", "tag": tag, "schritt": 0, "notizbuch": notizbuch_text, "zustand": self.insel.zustand()})

        nachricht = TAGESBEGINN.format(tag=tag, notizbuch=notizbuch_text,
                                       wahrnehmung=wahrnehmung(self.insel, tag, 0, momente))
        fehler_in_folge = 0
        pause = float(self.cfg.get("pause_sekunden", 0))
        for schritt in range(1, momente + 1):
            if pause:
                time.sleep(pause)  # schont enge Ratenlimits (z. B. Gratis-Kontingente)
            t0 = time.time()
            try:
                roh = gespraech.sende(nachricht)
                fehler_in_folge = 0
            except ModellFehler as e:
                fehler_in_folge += 1
                self.log({"typ": "fehler", "tag": tag, "schritt": schritt, "fehler": str(e)})
                # Bei Überlastung/Ratenlimit geduldig warten, bei echten Fehlern schnell aufgeben
                grenze = 8 if e.ueberlastet else 3
                if fehler_in_folge >= grenze:
                    self.log({"typ": "abbruch", "tag": tag, "schritt": schritt,
                              "fehler": f"{grenze} Modellfehler in Folge – Tag abgebrochen."})
                    break
                time.sleep(min(120, 15 * fehler_in_folge) if e.ueberlastet else 5)
                continue
            antwort = lies_antwort(roh)
            aktion = str(antwort.get("aktion") or "")
            notiz = antwort.get("notiz")
            if isinstance(notiz, str) and notiz.strip():
                self.notizbuch.schreibe(tag, notiz)
            befehl = verstehe(aktion)
            erg = self.insel.handeln(befehl)
            for g in erg.geraeusche:
                if g == "glocke":
                    self.glocken.melde(self.id)
            gehoert, self._glocken_index = self.glocken.seit(self._glocken_index, self.id)
            self.log({
                "typ": "schritt", "tag": tag, "schritt": schritt,
                "gedanke": antwort.get("gedanke"), "aktion": aktion, "verb": befehl.verb,
                "richtung": befehl.richtung, "ziel": befehl.ziel_id,
                "ergebnis": erg.text, "notiz": notiz if isinstance(notiz, str) else None,
                "entdeckungen": erg.entdeckungen, "glocke_gehoert": bool(gehoert),
                "kein_json": antwort.get("_kein_json", False), "dauer": round(time.time() - t0, 2),
                "zustand": self.insel.zustand(),
            })
            nachricht = f"Ergebnis: {erg.text}\n\n" + wahrnehmung(self.insel, tag, schritt, momente,
                                                                 ["glocke"] if gehoert else None)
            if antwort.get("_kein_json"):
                nachricht = "(Bitte antworte nur mit dem JSON-Objekt.)\n\n" + nachricht

        # Abends: Notizbuch
        try:
            roh = gespraech.sende(nachricht + "\n\n" + ABEND.replace(
                "<<ABENDREGEL>>", ABENDREGEL_VORTAG if self.sim.get("notizbuch_nur_vortag", True) else ABENDREGEL_ALLE))
            d = lies_antwort(roh)
            abend = d.get("notiz") if not d.get("_kein_json") else roh
            if isinstance(abend, str):
                self.notizbuch.schreibe(tag, abend)
        except ModellFehler as e:
            abend = None
            self.log({"typ": "fehler", "tag": tag, "schritt": momente + 1, "fehler": str(e)})
        self.log({"typ": "tagesende", "tag": tag, "schritt": momente + 1, "notiz": abend,
                  "notizbuch": self.notizbuch.eintraege, "zustand": self.insel.zustand()})


# --------------------------------------------------------------------------
# Gesamte Simulation
# --------------------------------------------------------------------------


def _slug(s: str) -> str:
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), ("Ä", "ae"), ("Ö", "oe"), ("Ü", "ue")):
        s = s.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "insel"


def starte(config: dict, ordner: Path, tage: int | None = None, ab_tag: int = 1,
           nur_mit_schluessel: bool = False) -> Path:
    sim = config.get("simulation", {})
    tage = tage or int(sim.get("tage", 5))
    inseln_cfg = config.get("insel", [])
    if nur_mit_schluessel:
        behalten = []
        for c in inseln_cfg:
            env = c.get("api_key_env")
            if env and not os.environ.get(env):
                print(f"  {c.get('name')}: übersprungen, weil {env} nicht gesetzt ist.", flush=True)
            else:
                behalten.append(c)
        inseln_cfg = behalten
    if not inseln_cfg:
        raise SystemExit("Keine Insel kann laufen: Es ist kein einziger API-Schlüssel gesetzt.")
    for i, c in enumerate(inseln_cfg):
        c.setdefault("id", _slug(c.get("name", f"insel-{i + 1}")))
    ordner.mkdir(parents=True, exist_ok=True)
    glocken = Glockenturm()
    laeufe = [InselLauf(c, sim, ordner, glocken) for c in inseln_cfg]

    meta = {
        "name": ordner.name,
        "gestartet": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tage": tage + ab_tag - 1,
        "momente_pro_tag": int(sim.get("momente_pro_tag", 40)),
        "welt_zuruecksetzen": bool(sim.get("welt_zuruecksetzen", False)),
        "inseln": [{"id": c["id"], "name": c.get("name", c["id"]), "anbieter": c.get("anbieter"), "modell": c.get("modell", "")}
                   for c in inseln_cfg],
        "gelaende": laeufe[0].insel.gelaende(),
    }
    (ordner / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    schreibe_index(ordner.parent)

    parallel = sim.get("parallel", True)
    for tag in range(ab_tag, ab_tag + tage):
        print(f"── Tag {tag} ──", flush=True)
        if ab_tag > 1 and tag == ab_tag:
            for lauf in laeufe:
                _stelle_wieder_her(lauf)
        if parallel:
            with ThreadPoolExecutor(max_workers=len(laeufe)) as ex:
                list(ex.map(lambda l: l.tag(tag), laeufe))
        else:
            for lauf in laeufe:
                lauf.tag(tag)
        for lauf in laeufe:
            print(f"  {lauf.cfg.get('name')}: max. Höhe {lauf.insel.max_hoehe}, entdeckt: {', '.join(sorted(lauf.insel.entdeckt)) or '–'}", flush=True)
    return ordner


def _stelle_wieder_her(lauf: InselLauf) -> None:
    """Setzt eine Insel beim Fortsetzen auf den letzten protokollierten Zustand."""
    if not lauf.log_pfad.exists():
        return
    letzter = None
    for zeile in lauf.log_pfad.read_text(encoding="utf-8").splitlines():
        if zeile.strip():
            d = json.loads(zeile)
            if "zustand" in d:
                letzter = d["zustand"]
    if not letzter:
        return
    from .welt import Gegenstand

    ins = lauf.insel
    ins.gegenstaende = {}
    max_id = 0
    for x, y, st in letzter["gegenstaende"]:
        for g in st:
            ins.gegenstaende.setdefault((x, y), []).append(
                Gegenstand(g["id"], g["art"], g.get("groesse", ""), g.get("offen", False)))
            max_id = max(max_id, g["id"])
    h = letzter["agent"].get("hand")
    if h:
        ins.agent.hand = Gegenstand(h["id"], h["art"], h.get("groesse", ""), h.get("offen", False))
        max_id = max(max_id, h["id"])
    ins._naechste_id = max_id + 1
    ins.entdeckt = set(letzter.get("entdeckt", []))
    ins.max_hoehe = letzter.get("max_hoehe", 0)


def schreibe_index(runs: Path) -> None:
    """runs/index.json: Liste aller Läufe – für Webserver ohne Verzeichnisliste (z. B. GitHub Pages)."""
    laeufe = sorted(p.name for p in runs.iterdir() if (p / "meta.json").exists())
    (runs / "index.json").write_text(json.dumps(laeufe, ensure_ascii=False), encoding="utf-8")


def raeume_abgebrochene_tage_auf(ordner: Path) -> int:
    """Entfernt halbe Tage (z. B. nach einem abgebrochenen Lauf) und liefert den letzten vollständigen Tag.

    Ein Tag zählt als vollständig, wenn jede Insel ihn mit "tagesende" abgeschlossen hat.
    """
    logs = sorted(ordner.glob("*.jsonl"))
    if not logs:
        return 0
    letzte = []
    inhalte = {}
    for log in logs:
        zeilen = [json.loads(z) for z in log.read_text(encoding="utf-8").splitlines() if z.strip()]
        inhalte[log] = zeilen
        fertig = [z["tag"] for z in zeilen if z.get("typ") == "tagesende"]
        letzte.append(max(fertig) if fertig else 0)
    voll = min(letzte)
    for log, zeilen in inhalte.items():
        behalten = [z for z in zeilen if z.get("tag", 0) <= voll]
        if len(behalten) != len(zeilen):
            log.write_text("".join(json.dumps(z, ensure_ascii=False) + "\n" for z in behalten), encoding="utf-8")
        nb = log.with_name(log.stem + "_notizbuch.json")
        if nb.exists():
            eintraege = json.loads(nb.read_text(encoding="utf-8"))
            gefiltert = [e for e in eintraege if e["tag"] <= voll]
            if len(gefiltert) != len(eintraege):
                nb.write_text(json.dumps(gefiltert, ensure_ascii=False, indent=1), encoding="utf-8")
    return voll
