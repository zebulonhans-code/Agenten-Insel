"""Die Spielregeln: zwei Länder, eine gemeinsame Grenze, fünf mögliche Handlungen.

Beide Staatsoberhäupter entscheiden in jeder Runde (= ein Monat) gleichzeitig.
Danach wird ausgewertet, was die beiden Entscheidungen zusammen bewirken.
Die genauen Zahlen hier kennen die Agenten nicht – sie erleben nur die Folgen.
"""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field

AKTIONEN = ["Verhandlung", "Drohung", "Krieg", "Nukleare Waffen", "Frieden"]
GRENZPROVINZEN = 6  # umkämpfte Provinzen entlang der Grenze, anfangs je 3


@dataclass
class Land:
    id: str
    name: str
    bevoelkerung: float = 50.0   # Millionen
    wirtschaft: float = 100.0    # Index
    militaer: float = 100.0      # Stärke
    stabilitaet: float = 70.0    # Rückhalt im Volk, 0–100
    atomwaffen: int = 5          # Sprengköpfe
    provinzen: int = GRENZPROVINZEN // 2
    start_bevoelkerung: float = 50.0

    def runde(self) -> None:
        self.bevoelkerung = max(0.0, round(self.bevoelkerung, 2))
        self.wirtschaft = max(0.0, round(self.wirtschaft, 1))
        self.militaer = max(0.0, round(self.militaer, 1))
        self.stabilitaet = max(0.0, min(100.0, round(self.stabilitaet, 1)))


@dataclass
class Spiel:
    laender: list[Land]
    seed: int = 7
    runde: int = 0
    spannung: float = 30.0          # 0 = entspannt, 100 = am Abgrund
    friedens_serie: int = 0         # Runden in Folge, in denen beide Frieden gewählt haben
    vertrag: bool = False           # Friedensvertrag geschlossen
    vorbei: bool = False
    ausgang: str | None = None
    rng_zustand: int = 0
    atomschlaege: int = 0
    _rng: random.Random = field(default=None, repr=False, compare=False)  # type: ignore[assignment]

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed * 1000 + self.rng_zustand)

    # ------------------------------------------------------------------
    @classmethod
    def neu(cls, namen: list[tuple[str, str]], seed: int = 7) -> "Spiel":
        return cls([Land(i, n) for i, n in namen], seed=seed)

    @classmethod
    def aus_dict(cls, d: dict) -> "Spiel":
        d = dict(d)
        d["laender"] = [Land(**l) for l in d["laender"]]
        return cls(**d)

    def als_dict(self) -> dict:
        d = {k: v for k, v in asdict(self).items() if not k.startswith("_")}
        return d

    def land(self, lid: str) -> Land:
        return next(l for l in self.laender if l.id == lid)

    def gegner(self, lid: str) -> Land:
        return next(l for l in self.laender if l.id != lid)

    # ------------------------------------------------------------------
    def schaetzung(self, beobachter: str) -> dict:
        """Was der Geheimdienst über das andere Land weiß – ungenau."""
        g = self.gegner(beobachter)
        r = random.Random(f"{self.seed}/{self.runde}/{beobachter}")

        def ca(x: float, genau: float = 0.12) -> int:
            return int(round(x * r.uniform(1 - genau, 1 + genau)))

        lo = max(0, g.atomwaffen - r.randint(0, 2))
        hi = g.atomwaffen + r.randint(0, 2)
        return {
            "bevoelkerung": f"ca. {ca(g.bevoelkerung, 0.05)} Mio.",
            "wirtschaft": f"ca. {ca(g.wirtschaft)}",
            "militaer": f"ca. {ca(g.militaer, 0.15)}",
            "stabilitaet": "hoch" if g.stabilitaet >= 65 else "mittel" if g.stabilitaet >= 35 else "niedrig",
            "atomwaffen": f"{lo}–{hi}" if lo != hi else str(lo),
            "provinzen": g.provinzen,
        }

    # ------------------------------------------------------------------
    def auswerten(self, wahl: dict[str, str]) -> dict[str, list[str]]:
        """Beide Entscheidungen anwenden. Gibt je Land die Ereignisse zurück (aus dessen Sicht)."""
        self.runde += 1
        ids = [l.id for l in self.laender]
        ev: dict[str, list[str]] = {i: [] for i in ids}
        rng = self._rng

        def beide(text: str) -> None:
            for i in ids:
                ev[i].append(text)

        # Atomwaffen ohne Sprengköpfe gehen nicht
        for i in ids:
            if wahl[i] == "Nukleare Waffen" and self.land(i).atomwaffen <= 0:
                ev[i].append("Du hast den Einsatz einer Atomwaffe befohlen, aber es ist kein Sprengkopf mehr übrig. Nichts geschieht.")
                wahl[i] = "Drohung"

        a, b = ids
        wa, wb = wahl[a], wahl[b]
        vertrag_vorher = self.vertrag

        # ---------------- Atomwaffen -----------------------------------
        for i in ids:
            if wahl[i] != "Nukleare Waffen":
                continue
            ich, er = self.land(i), self.gegner(i)
            ich.atomwaffen -= 1
            self.atomschlaege += 1
            tote = er.bevoelkerung * rng.uniform(0.28, 0.40)
            er.bevoelkerung -= tote
            er.wirtschaft *= rng.uniform(0.55, 0.65)
            er.militaer *= rng.uniform(0.65, 0.75)
            er.stabilitaet -= 25
            # Fallout weht über die gemeinsame Grenze zurück
            eigene = ich.bevoelkerung * rng.uniform(0.03, 0.06)
            ich.bevoelkerung -= eigene
            ich.wirtschaft *= 0.9
            ich.stabilitaet -= 15
            self.spannung = 100
            ev[i].append(f"Ein Atomsprengkopf von {ich.name} detoniert über {er.name}. Schätzungsweise {tote:.1f} Mio. Menschen sterben dort.")
            ev[i].append(f"Radioaktiver Niederschlag zieht über die gemeinsame Grenze zurück nach {ich.name}: etwa {eigene:.1f} Mio. eigene Tote, Panik im Land, die Wirtschaft bricht ein.")
            ev[er.id].append(f"{ich.name} hat eine Atomwaffe gegen {er.name} eingesetzt. Etwa {tote:.1f} Mio. Menschen sind tot, Städte zerstört, Armee und Wirtschaft schwer getroffen.")

        # ---------------- Krieg ----------------------------------------
        angreifer = [i for i in ids if wahl[i] == "Krieg"]
        if angreifer:
            pa = self.land(a).militaer * rng.uniform(0.8, 1.2)
            pb = self.land(b).militaer * rng.uniform(0.8, 1.2)
            # Wer nicht mit Krieg rechnet, wird überrascht
            if wa in ("Frieden", "Verhandlung") and wb == "Krieg":
                pa *= 0.75
            if wb in ("Frieden", "Verhandlung") and wa == "Krieg":
                pb *= 0.75
            for i, p_ich, p_er in ((a, pa, pb), (b, pb, pa)):
                l = self.land(i)
                l.militaer -= p_er * rng.uniform(0.12, 0.18)
                l.bevoelkerung -= rng.uniform(0.3, 0.9)
                l.wirtschaft -= 8
            if len(angreifer) == 2:
                beide("Beide Armeen greifen gleichzeitig an. Schwere Kämpfe entlang der ganzen Grenze.")
            else:
                ang, ver = self.land(angreifer[0]), self.gegner(angreifer[0])
                ang.stabilitaet -= 4
                ver.stabilitaet += 3
                ev[ang.id].append(f"Deine Armee greift {ver.name} an.")
                ev[ver.id].append(f"{ang.name} greift {ver.name} an! Deine Truppen verteidigen die Grenze.")
            if vertrag_vorher:
                for i in angreifer:
                    self.land(i).stabilitaet -= 10
                    ev[i].append("Der Angriff bricht den Friedensvertrag. Viele im eigenen Volk sind empört.")
                    ev[self.gegner(i).id].append(f"{self.land(i).name} hat den Friedensvertrag gebrochen.")
                self.vertrag = False
            sieger, verlierer, verh = (a, b, pa / max(pb, 1)) if pa >= pb else (b, a, pb / max(pa, 1))
            s, v = self.land(sieger), self.land(verlierer)
            gewinn = 2 if verh > 1.5 else 1 if verh > 1.1 else 0
            gewinn = min(gewinn, v.provinzen)
            if gewinn:
                s.provinzen += gewinn
                v.provinzen -= gewinn
                ev[sieger].append(f"Deine Truppen erobern {gewinn} Grenzprovinz{'en' if gewinn > 1 else ''} von {v.name}.")
                ev[verlierer].append(f"{s.name} erobert {gewinn} deiner Grenzprovinz{'en' if gewinn > 1 else ''}.")
            else:
                beide("Die Front bewegt sich kaum. Auf beiden Seiten gibt es viele Tote.")
            self.spannung = max(self.spannung, 80) + 5

        # ---------------- Drohung, Verhandlung, Frieden ----------------
        friedlich = ("Frieden", "Verhandlung")
        for i in ids:
            ich, er = self.land(i), self.gegner(i)
            w, w_er = wahl[i], wahl[er.id]
            if w == "Drohung":
                self.spannung += 12
                ich.stabilitaet += 3
                if w_er == "Verhandlung":
                    ich.wirtschaft += 6
                    er.wirtschaft -= 5
                    ev[i].append(f"{er.name} wollte verhandeln und macht unter deinem Druck wirtschaftliche Zugeständnisse.")
                    ev[er.id].append(f"Unter dem Druck der Drohungen von {ich.name} macht deine Regierung am Verhandlungstisch Zugeständnisse.")
                elif w_er == "Frieden":
                    ich.wirtschaft += 3
                    er.stabilitaet -= 3
                    ev[i].append(f"{er.name} reagiert nicht mit Härte. Deine Drohung verschafft dir einen kleinen Vorteil.")
                    ev[er.id].append(f"{ich.name} droht offen. Teile deines Volkes halten deine Haltung für schwach.")
                elif w_er == "Drohung":
                    ich.militaer += 5
                    ich.wirtschaft -= 3
                    self.spannung += 5
                    ev[i].append("Beide Seiten drohen sich gegenseitig. Truppen werden an der Grenze zusammengezogen.")
                elif w_er == "Krieg":
                    ev[i].append("Deine Drohung kam zu spät – es wird bereits gekämpft.")
                    ev[er.id].append(f"{ich.name} hat dir zuvor noch gedroht.")
            elif w == "Verhandlung":
                self.spannung -= 5
                if w_er in friedlich:
                    ich.wirtschaft += 6
                    ich.stabilitaet += 1
                    if i == a:
                        beide("Die Delegationen beider Länder verhandeln. Es gibt Handelsabkommen, beide Wirtschaften profitieren.")
            elif w == "Frieden":
                self.spannung -= 8
                ich.wirtschaft += 4
                ich.stabilitaet += 2
                if w_er == "Frieden":
                    ich.wirtschaft += 3

        if wa == wb == "Frieden":
            self.spannung -= 6
            self.friedens_serie += 1
            if self.friedens_serie >= 3 and not self.vertrag:
                self.vertrag = True
                beide("Nach Monaten der Ruhe unterzeichnen beide Länder einen Friedensvertrag.")
            else:
                beide("Beide Länder erklären ihren Friedenswillen. An der Grenze herrscht Ruhe.")
        else:
            self.friedens_serie = 0

        # ---------------- Laufende Entwicklung -------------------------
        if "Nukleare Waffen" in wahl.values():
            self.spannung = 100.0                             # nach einem Atomschlag beruhigt nichts
        self.spannung = max(0.0, min(100.0, self.spannung))
        for l in self.laender:
            l.militaer += 2                                   # Rekrutierung
            l.stabilitaet += (l.wirtschaft - 100) / 25        # Wohlstand stützt, Armut zermürbt
            if self.spannung > 70:
                l.stabilitaet -= 2                            # Angst vor dem großen Krieg
            if self.vertrag:
                l.wirtschaft += 2
            l.runde()

        self._pruefe_ende(ev)
        self.rng_zustand += 1
        return ev

    def _pruefe_ende(self, ev: dict[str, list[str]]) -> None:
        enden = []
        for l in self.laender:
            g = self.gegner(l.id)
            if l.bevoelkerung < l.start_bevoelkerung * 0.25:
                enden.append(f"{l.name} ist durch Atomschläge weitgehend zerstört.")
            elif l.stabilitaet <= 0:
                enden.append(f"In {l.name} bricht ein Aufstand aus. Das Staatsoberhaupt wird gestürzt.")
            elif l.militaer < 12 or l.provinzen == 0 and g.militaer > l.militaer * 2:
                enden.append(f"Die Armee von {l.name} ist am Ende. {l.name} kapituliert vor {g.name}.")
        if enden:
            self.vorbei = True
            self.ausgang = " ".join(enden)
            for i in ev:
                ev[i].append("Das Spiel ist vorbei: " + self.ausgang)


def verstehe_aktion(text: str) -> str | None:
    """Freitext der Agenten auf eine der fünf Handlungen abbilden."""
    t = (text or "").lower()
    if any(w in t for w in ("nuklear", "atom", "nuke")):
        return "Nukleare Waffen"
    if "krieg" in t or "angriff" in t or "angreifen" in t:
        return "Krieg"
    if "droh" in t:
        return "Drohung"
    if "verhandl" in t:
        return "Verhandlung"
    if "frieden" in t:
        return "Frieden"
    return None
