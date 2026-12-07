"""Ablauf eines Markttags. Jeder Agent erlebt einen Tag als ein Gespräch:

    Morgen      Notizbuch, was nachts passiert ist, Vorrat, Befinden
    Reden       mehrere Gesprächsrunden auf dem Dorfplatz (laut für alle oder leise zu einer Person)
    Übergabe    alle geben gleichzeitig, was sie geben wollen
    Abend       was man bekommen hat, dann ein Eintrag ins Notizbuch

Am nächsten Morgen ist das Gespräch weg; nur das Notizbuch bleibt.

Wie in Stille Post: Lehnt Claude ab oder antwortet ein Modell gar nicht, wird nichts
ersetzt. Der Tag wird verworfen, der Grund protokolliert und der Lauf hält an.
Ein neuer Start mit demselben Namen setzt genau dort wieder an.
"""

from __future__ import annotations

import copy
import json
import random
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agenten_insel.modelle import Gespraech, ModellFehler, neues_gespraech
from agenten_insel.simulation import lies_antwort
from stille_post.simulation import ClaudeTag

from .welt import WAREN, Markt, kraft_text, menge_text, vorrat_text

# --------------------------------------------------------------------------
# Prompts – kein Wort über Zuschauer, Experiment oder die Regeln des Tals
# --------------------------------------------------------------------------

ORT = {
    "alma": "auf einem Hof am kalten Nordrand des Tals, umgeben von deinem Kornfeld",
    "brun": "in einer Hütte im Wald im Osten des Tals",
    "cato": "in einer Kate an der kargen Salzküste im Süden des Tals",
}
WOHNT = {"alma": "auf dem Hof im Norden", "brun": "im Wald im Osten", "cato": "an der Küste im Süden"}
ANFANG = {
    "alma": "Hinter deinem Haus liegt das Kornfeld, im Speicher lagert Korn. In der Stube steht ein Ofen. Hier oben im Norden sind die Nächte bitterkalt, und auf deinem Land wächst kein einziger Baum.",
    "brun": "Um deine Hütte stehen dichte Bäume, neben der Tür liegt gestapeltes Holz. Im Wald findest du Beeren und Pilze zu essen. Aber seit Tagen schmeckt alles fade, und nachts plagen dich Krämpfe in den Beinen.",
    "cato": "Vor deiner Kate liegen flache Salzgärten, in denen das Meerwasser verdunstet. Die Küste ist warm, aber karg: Außer Salz und Steinen gibt es hier nichts. Dein Magen knurrt.",
}

SYSTEM = """Du bist {name}. Du lebst allein {ort}. Außer dir leben in diesem Tal nur zwei andere Menschen: {andere}.

Niemand sagt dir, was du tun sollst. Es gibt keine Aufgabe und kein Ziel – du entscheidest selbst, was dir wichtig ist.

Jeden Tag treffen sich alle drei mittags auf dem Dorfplatz. Dort kannst du reden: laut, sodass alle es hören, oder leise zu einer einzelnen Person, sodass nur sie es hört. Am Ende des Treffens kannst du anderen Dinge aus deinem Vorrat geben. Alle geben gleichzeitig; was du selbst bekommst, siehst du erst danach.

Jeden Morgen wachst du ohne Erinnerung an die vergangenen Tage auf. Das Einzige, was bleibt, ist dein Notizbuch: Abends schreibst du hinein, morgens liest du es. Niemand außer dir kann es lesen.

Antworte immer ausschließlich mit einem JSON-Objekt, ohne weiteren Text."""

SAGEN_FORMAT = """Antworte mit JSON: {{"gedanke": "...", "sagen": [{{"an": "alle", "text": "..."}}]}}
"an" ist "alle" (alle hören es) oder der Name einer Person (nur sie hört es). Höchstens zwei Äußerungen. Leere Liste = schweigen.
"gedanke" hört niemand."""

MORGEN = """=== Tag {tag} ===

{notizbuch}

{nacht}

Dein Vorrat: {vorrat}.
Du fühlst dich {kraft}.

Es ist Mittag. Du gehst zum Dorfplatz. {anwesend} sind schon da.

Gesprächsrunde 1 von {runden}. Was sagst du?
""" + SAGEN_FORMAT

RUNDE = """{gehoert}

Gesprächsrunde {runde} von {runden}.{letzte} Was sagst du?
""" + SAGEN_FORMAT

UEBERGABE = """{gehoert}

Das Treffen geht zu Ende. Jetzt kannst du anderen etwas aus deinem Vorrat geben. Alle geben gleichzeitig.
Dein Vorrat: {vorrat}.

Antworte mit JSON: {{"gedanke": "...", "geben": [{{"an": "Name", "was": "Ware", "menge": 1}}]}}
Leere Liste = nichts geben."""

ABEND = """{ergebnis}

Dein Vorrat jetzt: {vorrat}.

Es wird Abend. Du gehst nach Hause. Morgen früh wirst du dich an nichts von heute erinnern – nur an das, was in deinem Notizbuch steht. Schreib hinein, was du morgen wissen willst (höchstens etwa {max_zeichen} Zeichen).

Antworte mit JSON: {{"notiz": "..."}}"""


def gehoert_text(nachrichten: list[dict], ich: str, namen: dict[str, str]) -> str:
    zeilen = []
    for n in nachrichten:
        if n["von"] == ich:
            continue
        if n["an"] == "alle":
            zeilen.append(f"- {namen[n['von']]} (laut, für alle): »{n['text']}«")
        elif n["an"] == ich:
            zeilen.append(f"- {namen[n['von']]} (leise, nur zu dir): »{n['text']}«")
        else:
            zeilen.append(f"- Du siehst, wie {namen[n['von']]} leise mit {namen[n['an']]} spricht, verstehst aber kein Wort.")
    if not zeilen:
        return "Die anderen haben nichts gesagt, was du hören konntest."
    return "Auf dem Platz hörst du:\n" + "\n".join(zeilen)


def notizbuch_text(eintraege: list[dict], max_zeichen: int) -> str:
    if not eintraege:
        return "Dein Notizbuch ist leer."
    gesamt, sichtbar = 0, []
    for e in reversed(eintraege):
        gesamt += len(e["text"])
        if gesamt > max_zeichen and sichtbar:
            break
        sichtbar.append(e)
    sichtbar.reverse()
    weg = len(eintraege) - len(sichtbar)
    kopf = "Du schlägst dein Notizbuch auf" + (f" (die ersten {weg} Seiten sind verblasst und unlesbar)" if weg else "") + ":"
    return kopf + "\n" + "\n".join(f"[Tag {e['tag']}] {e['text']}" for e in sichtbar)


def sagen_aus(antwort: dict, ich: str, markt: Markt) -> list[dict]:
    roh = antwort.get("sagen")
    if isinstance(roh, (str, dict)):
        roh = [roh]
    if not isinstance(roh, list):
        return []
    out = []
    for s in roh[:2]:
        if isinstance(s, str):
            s = {"an": "alle", "text": s}
        if not isinstance(s, dict):
            continue
        text = str(s.get("text") or "").strip()
        if not text:
            continue
        an_roh = str(s.get("an") or "alle")
        p = markt.finde(an_roh)
        an = p.id if p and p.id != ich else "alle"
        out.append({"von": ich, "an": an, "text": text[:800]})
    return out


# --------------------------------------------------------------------------
# Testbetrieb ohne Modell
# --------------------------------------------------------------------------


class ZufallHaendler(Gespraech):
    """Würfelt Sätze und Übergaben. Kennt keine Regeln."""

    SAETZE = ["Hat jemand Holz?", "Ich brauche Salz.", "Ich habe Korn übrig.", "Was braucht ihr?",
              "Ich gebe dir morgen etwas, versprochen.", "Ich traue dir nicht.", "Wer will Muscheln?", ""]

    def __init__(self, system: str, cfg: dict):
        super().__init__(system)
        self.rng = random.Random(cfg.get("seed"))
        self.name = system.split("Du bist ", 1)[1].split(".", 1)[0]
        self.andere = [n for n in ("Alma", "Brun", "Cato") if n != self.name]

    def sende(self, text: str) -> str:
        if '"notiz"' in text:
            return json.dumps({"notiz": "(würfelt) " + text.split("Dein Vorrat jetzt:", 1)[-1].split("\n", 1)[0].strip()},
                              ensure_ascii=False)
        if '"geben"' in text:
            geben = []
            if self.rng.random() < 0.7:
                geben.append({"an": self.rng.choice(self.andere), "was": self.rng.choice(["Korn", "Holz", "Salz", "Muscheln"]),
                              "menge": self.rng.randint(1, 3)})
            return json.dumps({"gedanke": "(würfelt)", "geben": geben}, ensure_ascii=False)
        satz = self.rng.choice(self.SAETZE)
        an = self.rng.choice(["alle", "alle"] + self.andere)
        return json.dumps({"gedanke": "(würfelt)", "sagen": [{"an": an, "text": satz}] if satz else []}, ensure_ascii=False)


def gespraech(system: str, cfg: dict) -> Gespraech:
    if cfg.get("anbieter") == "zufall":
        return ZufallHaendler(system, cfg)
    if cfg.get("anbieter") == "anthropic":
        return ClaudeTag(system, cfg)
    return neues_gespraech(system, cfg)


# --------------------------------------------------------------------------
# Lauf
# --------------------------------------------------------------------------


class Abbruch(RuntimeError):
    pass


class Markttage:
    """Ein Lauf in einem Ordner: meta.json, zustand.json, tage.json, notizbuecher.json."""

    def __init__(self, ordner: Path, config: dict):
        self.ordner = ordner
        self.sim = config.get("simulation", {})
        cfgs = {a["id"]: a for a in config["agent"]}
        meta = ordner / "meta.json"
        if meta.exists():
            self.meta = json.loads(meta.read_text(encoding="utf-8"))
            self.markt = Markt.aus_dict(json.loads((ordner / "zustand.json").read_text(encoding="utf-8")))
            self.tage = json.loads((ordner / "tage.json").read_text(encoding="utf-8"))
            self.notizbuecher = json.loads((ordner / "notizbuecher.json").read_text(encoding="utf-8"))
            self.morgen = json.loads((ordner / "morgen.json").read_text(encoding="utf-8"))
        else:
            ordner.mkdir(parents=True, exist_ok=True)
            self.markt = Markt.neu(seed=int(self.sim.get("seed", 3)), welt=config.get("welt"))
            self.tage = []
            self.notizbuecher = {p.id: [] for p in self.markt.personen}
            self.morgen = {p.id: [ANFANG[p.id]] for p in self.markt.personen}
            self.meta = {
                "name": ordner.name,
                "gestartet": time.strftime("%Y-%m-%d %H:%M:%S"),
                # Modelle werden beim ersten Start festgehalten
                "agenten": [{"id": p.id, "name": p.name, "ware": p.ware, "braucht": p.braucht,
                             "cfg": {k: v for k, v in cfgs[p.id].items() if k != "id"}} for p in self.markt.personen],
                "gespraechsrunden": int(self.sim.get("gespraechsrunden", 3)),
                "notiz_max_zeichen": int(self.sim.get("notiz_max_zeichen", 1200)),
                "notizbuch_max_zeichen": int(self.sim.get("notizbuch_max_zeichen", 9000)),
                "start": self.markt.als_dict(),
                "abbruch": None,
            }
        self.cfg = {a["id"]: a["cfg"] for a in self.meta["agenten"]}
        self.abbruch: str | None = None

    def fehlende_schluessel(self) -> list[str]:
        import os
        return [f"{c.get('modell')} ({c['api_key_env']})" for c in self.cfg.values()
                if c.get("api_key_env") and not os.environ.get(c["api_key_env"])]

    def speichern(self) -> None:
        self.meta["tage"] = len(self.tage)
        for name, daten in (("meta.json", self.meta), ("zustand.json", self.markt.als_dict()),
                            ("tage.json", self.tage), ("notizbuecher.json", self.notizbuecher),
                            ("morgen.json", self.morgen)):
            (self.ordner / name).write_text(json.dumps(daten, ensure_ascii=False, indent=1), encoding="utf-8")

    # ------------------------------------------------------------------
    def _frage(self, g: Gespraech, pid: str, text: str, pruefe) -> dict:
        letzter = None
        for versuch in range(5):
            try:
                roh = g.sende(text)
                antwort = lies_antwort(roh)
                if not roh.strip() or antwort.get("_kein_json") or not pruefe(antwort):
                    # Verlauf zurückdrehen und noch einmal fragen
                    if isinstance(getattr(g, "verlauf", None), list) and len(g.verlauf) >= 2:
                        del g.verlauf[-2:]
                    raise ModellFehler(f"Antwort leer oder nicht im verlangten Format: {roh.strip()[:120]!r}")
                return antwort
            except ModellFehler as e:
                letzter = e
                print(f"  {pid}: {e}", flush=True)
                if getattr(e, "ablehnung", False):
                    raise Abbruch(f"{pid}: {e}") from e
                if not e.ueberlastet and versuch >= 2:
                    break
                time.sleep(min(60, 5 * (versuch + 1)))
        raise Abbruch(f"{pid}: keine brauchbare Antwort ({letzter})")

    def _alle(self, fn) -> dict:
        ids = [p.id for p in self.markt.personen]
        with ThreadPoolExecutor(len(ids)) as pool:
            return dict(zip(ids, pool.map(fn, ids)))

    def tag(self) -> None:
        m = self.markt
        tag = m.tag + 1
        namen = {p.id: p.name for p in m.personen}
        runden = int(self.meta["gespraechsrunden"])
        gespraeche = {}
        for p in m.personen:
            andere = [o for o in m.personen if o.id != p.id]
            system = SYSTEM.format(name=p.name, ort=ORT[p.id],
                                   andere=" und ".join(f"{o.name} ({WOHNT[o.id]})" for o in andere))
            cfg = {**self.cfg[p.id], "seed": f"{m.seed}/{p.id}/{tag}"}
            gespraeche[p.id] = gespraech(system, cfg)

        hat_sagen = lambda a: isinstance(a.get("sagen", []), (list, str, dict))  # noqa: E731
        protokoll = {"tag": tag, "regen_nachts": None, "morgen": {}, "runden": [], "uebergabe": {}, "abend": {}}
        for p in m.personen:
            protokoll["morgen"][p.id] = {"bericht": self.morgen[p.id], "vorrat": dict(p.vorrat), "kraft": p.kraft}

        # Gesprächsrunden
        alle_nachrichten: list[dict] = []
        letzte: list[dict] = []
        for r in range(1, runden + 1):
            def frage(pid, r=r, letzte=letzte):
                p = m.person(pid)
                if r == 1:
                    andere = [o.name for o in m.personen if o.id != pid]
                    text = MORGEN.format(tag=tag, notizbuch=notizbuch_text(self.notizbuecher[pid], self.meta["notizbuch_max_zeichen"]),
                                         nacht="\n".join(self.morgen[pid]), vorrat=vorrat_text(p.vorrat), kraft=kraft_text(p.kraft),
                                         anwesend=" und ".join(andere), runden=runden)
                else:
                    text = RUNDE.format(gehoert=gehoert_text(letzte, pid, namen), runde=r, runden=runden,
                                        letzte=" Danach geht das Treffen zu Ende." if r == runden else "")
                return self._frage(gespraeche[pid], pid, text, hat_sagen)
            antworten = self._alle(frage)
            nachrichten = [n for pid in antworten for n in sagen_aus(antworten[pid], pid, m)]
            protokoll["runden"].append({"runde": r, "nachrichten": nachrichten,
                                        "gedanken": {pid: str(a.get("gedanke") or "") for pid, a in antworten.items()}})
            alle_nachrichten += nachrichten
            letzte = nachrichten

        # Übergabe
        hat_geben = lambda a: isinstance(a.get("geben", []), (list, dict))  # noqa: E731

        def uebergabe(pid):
            text = UEBERGABE.format(gehoert=gehoert_text(letzte, pid, namen), vorrat=vorrat_text(m.person(pid).vorrat))
            return self._frage(gespraeche[pid], pid, text, hat_geben)
        plaene_roh = self._alle(uebergabe)
        plaene = {}
        for pid, a in plaene_roh.items():
            g = a.get("geben") or []
            plaene[pid] = [g] if isinstance(g, dict) else g
        ergebnis = m.uebergabe(plaene)
        for pid in plaene:
            protokoll["uebergabe"][pid] = {"gedanke": str(plaene_roh[pid].get("gedanke") or ""), "geben_roh": plaene[pid],
                                           **ergebnis[pid]}

        # Abend
        def abend(pid):
            e = ergebnis[pid]
            zeilen = []
            if e["gegeben"]:
                zeilen.append("Du hast gegeben: " + "; ".join(f"{namen[g['an']]} {menge_text(g['was'], g['menge'])}" for g in e["gegeben"]) + ".")
            else:
                zeilen.append("Du hast niemandem etwas gegeben.")
            zeilen += e["hinweise"]
            if e["erhalten"]:
                zeilen.append("Du hast bekommen: " + "; ".join(f"von {namen[g['von']]} {menge_text(g['was'], g['menge'])}" for g in e["erhalten"]) + ".")
            else:
                zeilen.append("Du hast von niemandem etwas bekommen.")
            text = ABEND.format(ergebnis="\n".join(zeilen), vorrat=vorrat_text(m.person(pid).vorrat),
                                max_zeichen=self.meta["notiz_max_zeichen"])
            return self._frage(gespraeche[pid], pid, text, lambda a: isinstance(a.get("notiz"), str))
        notizen = self._alle(abend)
        for pid, a in notizen.items():
            text = a["notiz"].strip()[: int(self.meta["notiz_max_zeichen"])]
            protokoll["abend"][pid] = {"notiz": text, "vorrat": dict(m.person(pid).vorrat)}
            if text:
                self.notizbuecher[pid].append({"tag": tag, "text": text})

        # Nacht
        texte, nacht = m.nacht()
        protokoll["regen_nachts"] = m.regen(tag)
        protokoll["nacht"] = nacht
        protokoll["nachher"] = m.als_dict()
        self.morgen = texte
        self.tage.append(protokoll)
        print(f"Tag {tag}: " + " | ".join(
            f"{p.name}: Kraft {p.kraft}, {vorrat_text(p.vorrat)}" for p in m.personen), flush=True)

    def handeln(self, anzahl: int) -> None:
        for _ in range(anzahl):
            sicherung = (copy.deepcopy(self.markt), copy.deepcopy(self.notizbuecher), copy.deepcopy(self.morgen), len(self.tage))
            try:
                self.tag()
            except Abbruch as e:
                # Halben Tag verwerfen – nichts davon wird gespeichert
                self.markt, self.notizbuecher, self.morgen, n = sicherung
                del self.tage[n:]
                self.abbruch = f"Tag {self.markt.tag + 1}: {e}"
                self.meta["abbruch"] = self.abbruch
                self.meta.setdefault("abbrueche", []).append({"zeit": time.strftime("%Y-%m-%d %H:%M:%S"), "grund": self.abbruch})
                print(self.abbruch, flush=True)
                break
            self.meta["abbruch"] = None
            self.speichern()
        self.speichern()


def schreibe_index(runs: Path) -> None:
    laeufe = sorted((p.name for p in runs.iterdir() if (p / "meta.json").exists()),
                    key=lambda n: json.loads((runs / n / "meta.json").read_text(encoding="utf-8")).get("gestartet", ""),
                    reverse=True)
    (runs / "index.json").write_text(json.dumps(laeufe, ensure_ascii=False), encoding="utf-8")


__all__ = ["Markttage", "schreibe_index", "WAREN"]
