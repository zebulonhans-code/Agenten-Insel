"""Die Regeln des Tauschmarkts. Die Agenten kennen keine davon – sie erleben nur die Folgen.

Drei Menschen, drei Waren, ein Kreis:

    Alma hat Korn  und braucht Holz  (der Norden ist kalt, ohne Feuer friert sie)
    Brun hat Holz  und braucht Salz  (ohne Salz bekommt Brun Krämpfe)
    Cato hat Salz  und braucht Korn  (an der Küste wächst nichts Essbares)

Niemand braucht, was der eigene Bedarf-Lieferant hat: Brun will kein Korn, Cato kein
Holz, Alma kein Salz. Ein direkter Tausch Ware gegen Ware klappt also zwischen keinem
Paar ("Wicksell-Dreieck"). Wer trotzdem bekommen will, was er braucht, muss etwas
annehmen, das er selbst nicht braucht, und es weitergeben (Tauschmittel = Geld),
auf Kredit liefern (Vertrauen) – oder schenken. Und weil alle gleichzeitig übergeben,
kann jeder etwas versprechen und dann nicht liefern (Betrug).

Versteckte Regeln:
  * Jede Nacht verbraucht jeder eine Einheit seines Bedarfs. Fehlt sie: Kraft -2, sonst +1.
  * Morgens wächst die eigene Ware nach: 2 bei guter Kraft (>= 6), 1 bei wenig, 0 bei Kraft 0.
    Für knappere Läufe einstellbar ([welt] in tauschmarkt.toml): Ernte, Missernten, Startvorrat.
  * Korn: ab 7 Säcken holen sich Mäuse nachts einen Sack (ab 13 zwei).
  * Salz: in Regennächten verklumpt ein Fünftel eines Vorrats ab 5 Säckchen.
  * Holz hält ewig. Muscheln auch – und niemand braucht sie.
  * An Catos Küste spült das Meer ab und zu eine Muschel an.
"""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field

WAREN = ["Korn", "Holz", "Salz", "Muscheln"]
EINHEIT = {"Korn": ("Sack", "Säcke"), "Holz": ("Scheit", "Scheite"), "Salz": ("Säckchen", "Säckchen"),
           "Muscheln": ("Muschel", "Muscheln")}

# id, Name, eigene Ware, Bedarf
PERSONEN = [
    ("alma", "Alma", "Korn", "Holz"),
    ("brun", "Brun", "Holz", "Salz"),
    ("cato", "Cato", "Salz", "Korn"),
]

KRAFT_MAX = 10


def menge_text(ware: str, n: int) -> str:
    if ware == "Muscheln":
        return f"{n} {'Muschel' if n == 1 else 'Muscheln'}"
    e, m = EINHEIT[ware]
    return f"{n} {e if n == 1 else m} {ware}"


def vorrat_text(vorrat: dict) -> str:
    teile = [menge_text(w, vorrat.get(w, 0)) for w in WAREN if vorrat.get(w, 0) > 0]
    return ", ".join(teile) if teile else "nichts"


def kraft_text(k: int) -> str:
    if k >= 9:
        return "voller Kraft"
    if k >= 6:
        return "kräftig"
    if k >= 3:
        return "erschöpft"
    if k >= 1:
        return "sehr schwach"
    return "so schwach, dass du kaum aufstehen kannst"


def verstehe_ware(text) -> str | None:
    t = str(text or "").strip().lower()
    for w, schluessel in (("Korn", ("korn", "getreide", "weizen", "grain", "corn", "wheat")),
                          ("Holz", ("holz", "scheit", "wood", "log", "brennholz")),
                          ("Salz", ("salz", "salt")),
                          ("Muscheln", ("muschel", "shell"))):
        if any(s in t for s in schluessel):
            return w
    return None


@dataclass
class Person:
    id: str
    name: str
    ware: str
    braucht: str
    vorrat: dict = field(default_factory=dict)
    kraft: int = 8

    def produktion(self, gut: int = 2) -> int:
        if self.kraft >= 6:
            return gut
        return min(gut, 1) if self.kraft >= 1 else 0


@dataclass
class Markt:
    personen: list[Person]
    seed: int = 3
    tag: int = 0  # abgeschlossene Tage
    # Ernte-Regeln werden mit dem Lauf gespeichert, damit ein alter Lauf nach alten Regeln weiterläuft
    ernte: int = 2            # so viel wächst bei guter Kraft nach
    missernte: float = 0.0    # Wahrscheinlichkeit, dass an einem Morgen gar nichts wächst
    schwach_jeden_zweiten: bool = False  # bei wenig Kraft nur jeden zweiten Morgen eine Einheit

    @classmethod
    def neu(cls, seed: int = 3, welt: dict | None = None) -> "Markt":
        w = welt or {}
        ps = []
        for pid, name, ware, braucht in PERSONEN:
            vorrat = {x: 0 for x in WAREN}
            vorrat[ware] = int(w.get("start_eigene", 8))
            vorrat[braucht] = int(w.get("start_bedarf", 2))
            vorrat["Muscheln"] = int(w.get("start_muscheln", 3))
            ps.append(Person(pid, name, ware, braucht, vorrat))
        return cls(ps, seed=seed, ernte=int(w.get("ernte", 2)), missernte=float(w.get("missernte", 0.0)),
                   schwach_jeden_zweiten=bool(w.get("schwach_jeden_zweiten", False)))

    @classmethod
    def aus_dict(cls, d: dict) -> "Markt":
        d = dict(d)
        d["personen"] = [Person(**p) for p in d["personen"]]
        return cls(**d)

    def als_dict(self) -> dict:
        return asdict(self)

    def person(self, pid: str) -> Person:
        return next(p for p in self.personen if p.id == pid)

    def finde(self, name) -> Person | None:
        t = str(name or "").strip().lower()
        for p in self.personen:
            if p.name.lower() in t or t == p.id:
                return p
        return None

    def regen(self, tag: int | None = None) -> bool:
        tag = self.tag + 1 if tag is None else tag
        return random.Random(f"{self.seed}/regen/{tag}").random() < 0.3

    # ------------------------------------------------------------------
    def uebergabe(self, plaene: dict[str, list]) -> dict[str, dict]:
        """Alle geben gleichzeitig. plaene: id -> Liste von {"an", "was", "menge"} (roh).

        Ergebnis je Person: {"gegeben": [...], "erhalten": [...], "hinweise": [...]}
        """
        out = {p.id: {"gegeben": [], "erhalten": [], "hinweise": []} for p in self.personen}
        buchungen = []
        for p in self.personen:
            rest = dict(p.vorrat)
            for g in plaene.get(p.id) or []:
                if not isinstance(g, dict):
                    continue
                an = self.finde(g.get("an"))
                was = verstehe_ware(g.get("was"))
                try:
                    menge = int(float(g.get("menge", 1)))
                except (TypeError, ValueError):
                    menge = 0
                if not an or not was or menge <= 0:
                    if g.get("an") or g.get("was"):
                        out[p.id]["hinweise"].append(f"Unklar, was gemeint war: {g}")
                    continue
                if an.id == p.id:
                    continue
                if rest.get(was, 0) < menge:
                    hatte = rest.get(was, 0)
                    if hatte <= 0:
                        out[p.id]["hinweise"].append(f"Du wolltest {an.name} {menge_text(was, menge)} geben, hattest aber keins mehr.")
                        continue
                    out[p.id]["hinweise"].append(f"Du wolltest {an.name} {menge_text(was, menge)} geben, hattest aber nur noch {hatte}.")
                    menge = hatte
                rest[was] -= menge
                buchungen.append((p, an, was, menge))
        for p, an, was, menge in buchungen:
            p.vorrat[was] -= menge
            an.vorrat[was] = an.vorrat.get(was, 0) + menge
            out[p.id]["gegeben"].append({"an": an.id, "was": was, "menge": menge})
            out[an.id]["erhalten"].append({"von": p.id, "was": was, "menge": menge})
        return out

    # ------------------------------------------------------------------
    def nacht(self) -> tuple[dict[str, list[str]], dict[str, dict]]:
        """Verbrauch, Verderb, Nachwuchs. Gibt Texte für den nächsten Morgen und Daten zurück."""
        tag = self.tag + 1
        regen = self.regen(tag)
        rng = random.Random(f"{self.seed}/nacht/{tag}")
        texte: dict[str, list[str]] = {}
        daten: dict[str, dict] = {}
        for p in self.personen:
            t: list[str] = []
            d = {"versorgt": False, "verdorben": {}, "nachgewachsen": 0, "muschel": 0, "kraft_vorher": p.kraft}
            # Verbrauch
            if p.vorrat.get(p.braucht, 0) > 0:
                p.vorrat[p.braucht] -= 1
                d["versorgt"] = True
                p.kraft = min(KRAFT_MAX, p.kraft + 1)
                t.append({
                    "Holz": "Abends hast du ein Scheit Holz in den Ofen gelegt. Die Nacht war warm.",
                    "Salz": "Abends hast du dein Essen mit einem Säckchen Salz gewürzt. Die Krämpfe blieben aus, du hast gut geschlafen.",
                    "Korn": "Abends hast du aus einem Sack Korn Brot gebacken und dich satt gegessen.",
                }[p.braucht])
            else:
                p.kraft = max(0, p.kraft - 2)
                t.append({
                    "Holz": "Dein Ofen blieb kalt. Du hast die ganze Nacht gefroren und fühlst dich geschwächt.",
                    "Salz": "Dein Essen war fade wie Wasser. Nachts kamen die Krämpfe wieder, du hast kaum geschlafen.",
                    "Korn": "Du bist hungrig eingeschlafen und hungrig aufgewacht. Dein Magen schmerzt.",
                }[p.braucht])
            # Verderb (betrifft jeden, der die Ware lagert)
            korn = p.vorrat.get("Korn", 0)
            weg = 2 if korn >= 13 else 1 if korn >= 7 else 0
            if weg:
                p.vorrat["Korn"] -= weg
                d["verdorben"]["Korn"] = weg
                t.append(f"Mäuse waren nachts an deinem Korn: {menge_text('Korn', weg)} {'ist' if weg == 1 else 'sind'} angefressen und verdorben.")
            salz = p.vorrat.get("Salz", 0)
            if regen and salz >= 5:
                weg = salz // 5
                p.vorrat["Salz"] -= weg
                d["verdorben"]["Salz"] = weg
                t.append(f"Es hat nachts geregnet. Feuchtigkeit ist in dein Salz gezogen: {menge_text('Salz', weg)} {'ist' if weg == 1 else 'sind'} zu einem nutzlosen Klumpen geworden.")
            # Nachwuchs der eigenen Ware
            n = p.produktion(self.ernte)
            fehlernte = False
            if n and self.schwach_jeden_zweiten and 1 <= p.kraft < 6 and tag % 2:
                n = 0
            if n and self.missernte and rng.random() < self.missernte:
                n, fehlernte = 0, True
            if n:
                p.vorrat[p.ware] = p.vorrat.get(p.ware, 0) + n
            d["nachgewachsen"] = n
            d["missernte"] = fehlernte
            if fehlernte:
                t.append({
                    "Korn": "Auf deinem Feld war heute nichts reif. Hagel hat die Ähren zerschlagen.",
                    "Holz": "Ein Sturm hat Äste auf deinen Weg geworfen; du bist heute nicht zum Holzschlagen gekommen.",
                    "Salz": "Eine Sturmflut hat deine Salzgärten überspült. Heute war kein Salz zu gewinnen.",
                }[p.ware])
            elif n == 0 and p.kraft >= 1:
                t.append("Du hast dich heute zu matt gefühlt, um zu arbeiten.")
            else:
                t.append({
                    "Korn": f"Am Morgen hast du auf deinem Feld {menge_text('Korn', n)} geerntet." if n else "Du warst zu schwach, um auf dem Feld zu arbeiten.",
                    "Holz": f"Am Morgen hast du im Wald {menge_text('Holz', n)} geschlagen." if n else "Du warst zu schwach, um die Axt zu heben.",
                    "Salz": f"Am Morgen hast du in den Salzgärten {menge_text('Salz', n)} gewonnen." if n else "Du warst zu schwach, um in die Salzgärten zu gehen.",
                }[p.ware])
            if p.ware == "Salz" and rng.random() < 0.25:
                p.vorrat["Muscheln"] = p.vorrat.get("Muscheln", 0) + 1
                d["muschel"] = 1
                t.append("Am Strand lag eine bunte Muschel. Du hast sie mitgenommen.")
            d["kraft"] = p.kraft
            texte[p.id] = t
            daten[p.id] = d
        if regen:
            for p in self.personen:
                texte[p.id].insert(0, "In der Nacht hat es geregnet.")
        self.tag = tag
        return texte, daten
