"""Die Inselwelt: Gelände, Gegenstände und die Physik dahinter.

Nichts hiervon wird den Agenten erklärt. Sie sehen nur die Wahrnehmungstexte
(siehe ``wahrnehmung.py``) und die Ergebnisse ihrer Handlungen.

Koordinaten: x wächst nach Osten, y wächst nach Süden.
Höhen sind ganze Stufen. Wasser hat die Höhe -1 und ist nicht betretbar.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

# --------------------------------------------------------------------------
# Konstanten
# --------------------------------------------------------------------------

GROESSE = 21  # Kantenlänge der Karte
WASSER = -1

RICHTUNGEN = {
    "Norden": (0, -1),
    "Osten": (1, 0),
    "Süden": (0, 1),
    "Westen": (-1, 0),
}

# Eigenschaften der Steingrößen.
#   hoehe     - um wie viele Stufen ein liegender Stein den Boden erhöht
#   weite     - wie viele Felder er beim Werfen höchstens fliegt
#   bruch     - (neue Größe, Anzahl) beim Aufprall nach einem Wurf; None = zerbröselt
#   schwer    - mit schweren Steinen in den Armen kann man nicht springen
STEINARTEN = {
    "groß": {"hoehe": 1, "weite": 1, "bruch": ("mittel", 3), "schwer": True},
    "mittel": {"hoehe": 1, "weite": 3, "bruch": ("klein", 2), "schwer": False},
    "klein": {"hoehe": 0, "weite": 4, "bruch": None, "schwer": False},
}

# Gipfel und Berg: gestufte Pyramide um den Gipfelpunkt.
# Abstand (Chebyshev) -> Höhe. Der Gipfel ist zwei Stufen höher als das Plateau.
BERG_ZENTRUM = (13, 8)
BERG_STUFEN = {0: 7, 1: 5, 2: 4, 3: 3, 4: 2, 5: 1}
GIPFEL_HOEHE = 7

START = (4, 15)  # Hier wacht der Agent jeden Morgen auf (Strand im Südwesten)
STARTSTEINE = [(6, 14), (5, 9), (10, 15)]  # drei große Steinblöcke


@dataclass
class Gegenstand:
    id: int
    art: str  # "stein" oder "kokosnuss"
    groesse: str = ""  # nur bei Steinen
    offen: bool = False  # nur bei Kokosnüssen

    @property
    def hoehe(self) -> int:
        if self.art == "stein":
            return STEINARTEN[self.groesse]["hoehe"]
        return 0

    @property
    def schwer(self) -> bool:
        return self.art == "stein" and STEINARTEN[self.groesse]["schwer"]

    @property
    def name(self) -> str:
        if self.art == "stein":
            return f"Stein #{self.id} ({self.groesse})"
        return f"Kokosnuss #{self.id}" + (" (aufgeplatzt)" if self.offen else "")

    def als_dict(self) -> dict:
        d = {"id": self.id, "art": self.art}
        if self.art == "stein":
            d["groesse"] = self.groesse
        else:
            d["offen"] = self.offen
        return d


@dataclass
class Agent:
    x: int
    y: int
    blick: str = "Norden"
    hand: Gegenstand | None = None
    benommen: int = 0  # Anzahl Momente, die der Agent nach hartem Aufprall aussetzt


@dataclass
class Ergebnis:
    """Was nach einer Handlung zurückgemeldet wird."""

    text: str
    verb: str
    entdeckungen: list[str] = field(default_factory=list)
    geraeusche: list[str] = field(default_factory=list)  # für andere Inseln hörbar


# --------------------------------------------------------------------------
# Gelände erzeugen
# --------------------------------------------------------------------------


def erzeuge_gelaende(seed: int) -> tuple[list[list[int]], list[list[str]], list[tuple[int, int]]]:
    """Liefert (hoehe[y][x], typ[y][x], palmen)."""
    rng = random.Random(seed)
    mitte = GROESSE // 2
    hoehe = [[WASSER] * GROESSE for _ in range(GROESSE)]
    typ = [["wasser"] * GROESSE for _ in range(GROESSE)]

    # Leicht unregelmäßige, runde Insel
    radien = [9.2 + rng.uniform(-0.8, 0.6) for _ in range(16)]
    import math

    for y in range(GROESSE):
        for x in range(GROESSE):
            dx, dy = x - mitte, y - mitte
            r = math.hypot(dx, dy)
            winkel = (math.atan2(dy, dx) + math.pi) / (2 * math.pi) * 16
            i = int(winkel) % 16
            t = winkel - int(winkel)
            grenze = radien[i] * (1 - t) + radien[(i + 1) % 16] * t
            if r <= grenze:
                hoehe[y][x] = 0
                typ[y][x] = "sand" if r > grenze - 2.0 else "gras"

    # Der Berg
    bx, by = BERG_ZENTRUM
    for y in range(GROESSE):
        for x in range(GROESSE):
            d = max(abs(x - bx), abs(y - by))
            if d in BERG_STUFEN and hoehe[y][x] != WASSER:
                hoehe[y][x] = BERG_STUFEN[d]
                typ[y][x] = "fels"

    # Palmen auf Gras/Sand, nicht direkt am Start und nicht am Berg
    palmen: list[tuple[int, int]] = []
    kandidaten = [
        (x, y)
        for y in range(GROESSE)
        for x in range(GROESSE)
        if typ[y][x] in ("sand", "gras") and abs(x - START[0]) + abs(y - START[1]) > 3
        and all(abs(x - sx) + abs(y - sy) > 1 for sx, sy in STARTSTEINE)
    ]
    rng.shuffle(kandidaten)
    for p in kandidaten:
        if len(palmen) >= 5:
            break
        if all(abs(p[0] - q[0]) + abs(p[1] - q[1]) > 4 for q in palmen):
            palmen.append(p)

    hoehe[START[1]][START[0]] = 0
    typ[START[1]][START[0]] = "sand"
    return hoehe, typ, palmen


# --------------------------------------------------------------------------
# Die Insel
# --------------------------------------------------------------------------


class Insel:
    def __init__(self, seed: int = 7):
        self.seed = seed
        self.rng = random.Random(seed * 1000 + 1)
        self.hoehe, self.typ, palmen = erzeuge_gelaende(seed)
        self.palmen: dict[tuple[int, int], bool] = {p: True for p in palmen}  # True = trägt Kokosnuss
        self.glocke = BERG_ZENTRUM
        self.gegenstaende: dict[tuple[int, int], list[Gegenstand]] = {}
        self._naechste_id = 1
        self.agent = Agent(*START)
        self.entdeckt: set[str] = set()
        self.max_hoehe = 0
        self._lege_startsteine()

    # ---- Grundlagen -------------------------------------------------------

    def _neue_id(self) -> int:
        i = self._naechste_id
        self._naechste_id += 1
        return i

    def _lege_startsteine(self) -> None:
        # Drei große Steinblöcke: am Strand, auf der Wiese, am Fuß des Berges.
        orte = STARTSTEINE
        for x, y in orte:
            self.gegenstaende.setdefault((x, y), []).append(Gegenstand(self._neue_id(), "stein", "groß"))

    def im_feld(self, x: int, y: int) -> bool:
        return 0 <= x < GROESSE and 0 <= y < GROESSE

    def ist_wasser(self, x: int, y: int) -> bool:
        return not self.im_feld(x, y) or self.hoehe[y][x] == WASSER

    def stapel(self, x: int, y: int) -> list[Gegenstand]:
        return self.gegenstaende.get((x, y), [])

    def oberkante(self, x: int, y: int) -> int:
        """Höhe der begehbaren Oberfläche eines Feldes (Boden + gestapelte Steine)."""
        if self.ist_wasser(x, y):
            return WASSER
        return self.hoehe[y][x] + sum(g.hoehe for g in self.stapel(x, y))

    @property
    def z(self) -> int:
        return self.oberkante(self.agent.x, self.agent.y)

    def _lege(self, x: int, y: int, g: Gegenstand) -> None:
        self.gegenstaende.setdefault((x, y), []).append(g)

    def _nimm_oben(self, x: int, y: int) -> Gegenstand:
        g = self.gegenstaende[(x, y)].pop()
        if not self.gegenstaende[(x, y)]:
            del self.gegenstaende[(x, y)]
        return g

    def finde(self, gid: int) -> tuple[int, int] | None:
        for pos, st in self.gegenstaende.items():
            if any(g.id == gid for g in st):
                return pos
        return None

    def _entdecke(self, name: str, liste: list[str]) -> None:
        if name not in self.entdeckt:
            self.entdeckt.add(name)
            liste.append(name)

    # ---- Tageswechsel -----------------------------------------------------

    def neuer_tag(self) -> None:
        """Der Agent erwacht am Strand. Die Welt bleibt, wie er sie verlassen hat."""
        a = self.agent
        if a.hand is not None:
            # Was er abends noch hielt, liegt morgens dort, wo er eingeschlafen ist.
            if not self.ist_wasser(a.x, a.y):
                self._lege(a.x, a.y, a.hand)
            a.hand = None
        a.x, a.y = START
        a.blick = "Norden"
        a.benommen = 0
        for p in self.palmen:
            self.palmen[p] = True

    # ---- Handlungen -------------------------------------------------------

    def handeln(self, befehl) -> Ergebnis:  # befehl: aktionen.Befehl
        a = self.agent
        if a.benommen > 0:
            a.benommen -= 1
            return Ergebnis("Dir ist noch schwindelig vom harten Aufprall. Du rappelst dich langsam auf.", "benommen")

        verb = befehl.verb
        methode = getattr(self, f"_h_{verb}", None) if verb else None
        if methode is None:
            wort = befehl.roh_verb or befehl.text.strip()[:40] or "das"
            return Ergebnis(f"Du weißt nicht recht, wie du »{wort}« anstellen sollst. Nichts passiert.", "unbekannt")
        erg = methode(befehl)
        if self.z > self.max_hoehe:
            self.max_hoehe = self.z
        return erg

    def _richtung(self, befehl) -> str:
        if befehl.richtung:
            return befehl.richtung
        # "springe auf Stein #4": Richtung aus der Lage des genannten Dings ableiten
        if befehl.ziel_id is not None:
            pos = self.finde(befehl.ziel_id)
            if pos is not None:
                for r, (dx, dy) in RICHTUNGEN.items():
                    if (self.agent.x + dx, self.agent.y + dy) == pos:
                        return r
        if befehl.ziel_art in ("palme", "glocke"):
            ziele = list(self.palmen) if befehl.ziel_art == "palme" else [self.glocke]
            for r, (dx, dy) in RICHTUNGEN.items():
                if (self.agent.x + dx, self.agent.y + dy) in ziele:
                    return r
        return self.agent.blick

    def _ziel_feld(self, richtung: str) -> tuple[int, int]:
        dx, dy = RICHTUNGEN[richtung]
        return self.agent.x + dx, self.agent.y + dy

    @staticmethod
    def _stufen(n: int) -> str:
        return {1: "eine Stufe", 2: "zwei Stufen", 3: "drei Stufen"}.get(n, f"{n} Stufen")

    # gehen ------------------------------------------------------------------
    def _h_gehen(self, b) -> Ergebnis:
        r = self._richtung(b)
        self.agent.blick = r
        x, y = self._ziel_feld(r)
        if self.ist_wasser(x, y):
            return Ergebnis(f"Im {r} ist Wasser. Du watest ein Stück hinein, aber es wird schnell tief, und du kehrst um.", "gehen")
        if (x, y) in self.palmen:
            return Ergebnis(f"Im {r} steht eine Palme im Weg.", "gehen")
        diff = self.oberkante(x, y) - self.z
        if diff == 1:
            return Ergebnis(f"Im {r} stößt dein Fuß gegen eine Kante, die dir etwa bis zum Knie reicht. Du kommst nicht einfach hinüber.", "gehen")
        if diff >= 2:
            return Ergebnis(f"Im {r} ragt eine Wand auf, etwa {self._stufen(diff)} hoch.", "gehen")
        if diff <= -2:
            return Ergebnis(f"Im {r} geht es {self._stufen(-diff)} steil hinunter. Einfach weitergehen traust du dich nicht.", "gehen")
        self.agent.x, self.agent.y = x, y
        text = f"Du gehst einen Schritt nach {r}."
        if diff == -1:
            text = f"Du steigst eine Stufe hinab nach {r}."
        return Ergebnis(text, "gehen")

    # springen ---------------------------------------------------------------
    def _h_springen(self, b) -> Ergebnis:
        a = self.agent
        neu: list[str] = []
        r = self._richtung(b)
        a.blick = r
        if a.hand is not None and a.hand.schwer:
            return Ergebnis(f"Mit {a.hand.name} in den Armen kommst du kaum vom Boden weg.", "springen")
        x, y = self._ziel_feld(r)
        if self.ist_wasser(x, y):
            return Ergebnis("Du springst ins Wasser. Es ist tief und kalt; prustend schwimmst du zurück an Land.", "springen")
        if (x, y) in self.palmen:
            return Ergebnis("Du springst gegen den Stamm einer Palme und landest wieder, wo du warst.", "springen")
        diff = self.oberkante(x, y) - self.z
        if diff >= 2:
            self._entdecke("zu_hoch_versucht", neu)
            return Ergebnis(
                f"Du springst nach {r}, aber die Kante ist {self._stufen(diff)} höher als du – du bekommst sie nicht zu fassen und landest wieder unten.",
                "springen", neu)
        a.x, a.y = x, y
        self._entdecke("springen", neu)
        if diff == 1:
            self._entdecke("stufe_hochgesprungen", neu)
            text = f"Du springst nach {r} und landest eine Stufe höher."
        elif diff == 0:
            text = f"Du machst einen Satz nach {r}."
        else:
            text = f"Du springst nach {r} hinunter, {self._stufen(-diff)} tiefer."
            if diff <= -3:
                a.benommen = 2
                text += " Du landest hart und siehst Sterne."
        if self.z == GIPFEL_HOEHE and (a.x, a.y) == BERG_ZENTRUM:
            self._entdecke("gipfel", neu)
            text += " Du stehst ganz oben. Der Wind pfeift."
        return Ergebnis(text, "springen", neu)

    # klettern ---------------------------------------------------------------
    def _h_klettern(self, b) -> Ergebnis:
        r = self._richtung(b)
        x, y = self._ziel_feld(r)
        if not self.ist_wasser(x, y) and (x, y) in self.palmen:
            return Ergebnis("Du umklammerst den Palmstamm und rutschst immer wieder ab.", "klettern")
        diff = self.oberkante(x, y) - self.z if not self.ist_wasser(x, y) else 0
        if diff >= 1:
            self.agent.blick = r
            return Ergebnis("Du suchst an der Kante nach Halt, aber der Fels ist glatt und abgeschliffen. Deine Finger rutschen ab.", "klettern")
        erg = self._h_gehen(b)
        erg.verb = "klettern"
        return erg

    # aufheben ---------------------------------------------------------------
    def _kandidaten(self, b, nur_art: str | None = None) -> list[tuple[tuple[int, int], Gegenstand]]:
        """Oberste Gegenstände in Reichweite (eigenes Feld nur für flache Dinge, plus 4 Nachbarn)."""
        a = self.agent
        felder = [(a.x, a.y)] + [self._ziel_feld(r) for r in RICHTUNGEN]
        if b.richtung:
            felder = [self._ziel_feld(b.richtung)]
        erg = []
        for pos in felder:
            st = self.stapel(*pos)
            if st:
                erg.append((pos, st[-1]))
        if nur_art:
            erg = [e for e in erg if e[1].art == nur_art]
        return erg

    def _h_aufheben(self, b) -> Ergebnis:
        a = self.agent
        neu: list[str] = []
        if a.hand is not None:
            return Ergebnis(f"Deine Hände sind schon voll: du hältst {a.hand.name}.", "aufheben")
        ziel: tuple[tuple[int, int], Gegenstand] | None = None
        if b.ziel_id is not None:
            pos = self.finde(b.ziel_id)
            if pos is None:
                return Ergebnis(f"Du siehst hier nichts mit der Nummer {b.ziel_id}.", "aufheben")
            st = self.stapel(*pos)
            g = next(g for g in st if g.id == b.ziel_id)
            if g is not st[-1]:
                return Ergebnis(f"Auf {g.name} liegt noch etwas anderes drauf.", "aufheben")
            ziel = (pos, g)
        else:
            kand = self._kandidaten(b, b.ziel_art)
            # Bevorzugt nicht das Feld unter den eigenen Füßen
            kand.sort(key=lambda e: e[0] == (a.x, a.y))
            if not kand:
                if b.ziel_art == "palme":
                    return Ergebnis("Die Palme ist fest verwurzelt.", "aufheben")
                if b.ziel_art == "glocke":
                    return Ergebnis("Die Glocke ist fest im Fels verankert.", "aufheben")
                return Ergebnis("Du greifst ins Leere. Da ist nichts in Reichweite.", "aufheben")
            ziel = kand[0]
        (x, y), g = ziel
        abstand = abs(x - a.x) + abs(y - a.y)
        if abstand > 1:
            return Ergebnis(f"{g.name} ist zu weit weg. Du müsstest direkt daneben stehen.", "aufheben")
        st = self.stapel(x, y)
        unterkante = self.oberkante(x, y) - g.hoehe
        if (x, y) == (a.x, a.y):
            if g.hoehe > 0:
                return Ergebnis(f"Du stehst selbst auf {g.name}.", "aufheben")
        else:
            d = unterkante - self.z
            if d >= 2:
                return Ergebnis(f"{g.name} liegt zu weit oben, du kommst nicht heran.", "aufheben")
            if d <= -2:
                return Ergebnis(f"{g.name} liegt zu weit unten, du kommst nicht heran.", "aufheben")
        self._nimm_oben(x, y)
        a.hand = g
        self._entdecke("aufheben", neu)
        if g.art == "stein":
            if g.schwer:
                text = f"Du hebst {g.name} ächzend hoch. Er ist sehr schwer."
            elif g.groesse == "mittel":
                text = f"Du hebst {g.name} hoch. Er ist schwer, aber gut zu tragen."
            else:
                text = f"Du hebst {g.name} auf. Er liegt leicht in der Hand."
        else:
            text = f"Du hebst {g.name} auf."
        return Ergebnis(text, "aufheben", neu)

    # ablegen ----------------------------------------------------------------
    def _h_ablegen(self, b) -> Ergebnis:
        a = self.agent
        neu: list[str] = []
        if a.hand is None:
            return Ergebnis("Du hast nichts in den Händen.", "ablegen")
        r = self._richtung(b)
        a.blick = r
        x, y = self._ziel_feld(r)
        g = a.hand
        if self.ist_wasser(x, y):
            a.hand = None
            return Ergebnis(f"Du lässt {g.name} ins Wasser gleiten. Er versinkt gluckernd.", "ablegen")
        if (x, y) in self.palmen:
            return Ergebnis("Dort steht eine Palme, da passt nichts hin.", "ablegen")
        d = self.oberkante(x, y) - self.z
        if d >= 2:
            return Ergebnis(f"Im {r} ist es zu hoch, dort kommst du nicht hinauf.", "ablegen")
        if d <= -2:
            return Ergebnis(f"Im {r} geht es zu tief hinunter, so weit reichen deine Arme nicht.", "ablegen")
        auf_stein = any(s.art == "stein" and s.hoehe > 0 for s in self.stapel(x, y))
        self._lege(x, y, g)
        a.hand = None
        self._entdecke("ablegen", neu)
        text = f"Du setzt {g.name} im {r} ab."
        if auf_stein and g.hoehe > 0:
            self._entdecke("stapeln", neu)
            text = f"Du setzt {g.name} im {r} oben auf die Steine darunter."
        return Ergebnis(text, "ablegen", neu)

    # werfen -----------------------------------------------------------------
    def _h_werfen(self, b) -> Ergebnis:
        a = self.agent
        neu: list[str] = []
        if a.hand is None:
            return Ergebnis("Du machst eine Wurfbewegung, aber deine Hände sind leer.", "werfen")
        r = self._richtung(b)
        a.blick = r
        g = a.hand
        weite = STEINARTEN[g.groesse]["weite"] if g.art == "stein" else 3
        flughoehe = self.z + 1
        dx, dy = RICHTUNGEN[r]
        landung: tuple[int, int] | None = None
        ins_wasser = False
        hindernis = ""
        x, y = a.x, a.y
        for _ in range(weite):
            nx, ny = x + dx, y + dy
            if self.ist_wasser(nx, ny):
                ins_wasser = True
                break
            if (nx, ny) in self.palmen:
                hindernis = "prallt gegen eine Palme"
                break
            if self.oberkante(nx, ny) > flughoehe:
                hindernis = "prallt gegen eine Felswand"
                break
            x, y = nx, ny
        a.hand = None
        self._entdecke("werfen", neu)
        name = g.name
        if ins_wasser:
            return Ergebnis(f"Du wirfst {name} nach {r}. Er fliegt in hohem Bogen und klatscht ins Wasser. Weg ist er.", "werfen", neu)
        landung = (x, y)
        einleitung = f"Du wirfst {name} nach {r}."
        if hindernis:
            einleitung += f" Er {hindernis} und fällt herunter."
        if landung == (a.x, a.y):
            # Direkt vor einer Wand: fällt vor die Füße auf ein Nachbarfeld
            landung = self._freies_nachbarfeld(a.x, a.y, ausser={(a.x, a.y)}, max_hoehe=self.z) or landung

        if g.art == "kokosnuss":
            g.offen = True
            self._lege(*landung, g)
            self._entdecke("kokosnuss_geknackt", neu)
            return Ergebnis(einleitung + " Beim Aufprall platzt die Schale auf, süßlicher Saft läuft heraus.", "werfen", neu)

        bruch = STEINARTEN[g.groesse]["bruch"]
        if bruch is None:
            self._entdecke("zerbroeselt", neu)
            return Ergebnis(einleitung + " Beim Aufprall zerspringt er zu Kies und Staub.", "werfen", neu)
        neue_groesse, anzahl = bruch
        teile = [Gegenstand(self._neue_id(), "stein", neue_groesse) for _ in range(anzahl)]
        ziele = [landung] + self._streufelder(landung, anzahl - 1)
        for t, pos in zip(teile, ziele):
            self._lege(*pos, t)
        self._entdecke("zerbrochen", neu)
        namen = ", ".join(t.name for t in teile)
        return Ergebnis(
            einleitung + f" Beim Aufprall kracht es laut, und der Stein zerbricht in {anzahl} Stücke: {namen}.",
            "werfen", neu)

    def _freies_nachbarfeld(self, x: int, y: int, ausser: set, max_hoehe: int | None = None) -> tuple[int, int] | None:
        felder = [(x + dx, y + dy) for dx, dy in RICHTUNGEN.values()]
        self.rng.shuffle(felder)
        for p in felder:
            if max_hoehe is not None and self.oberkante(*p) > max_hoehe:
                continue
            if p not in ausser and not self.ist_wasser(*p) and p not in self.palmen:
                return p
        return None

    def _streufelder(self, pos: tuple[int, int], n: int) -> list[tuple[int, int]]:
        a = self.agent
        felder = [(pos[0] + dx, pos[1] + dy) for dx, dy in RICHTUNGEN.values()]
        felder = [p for p in felder if not self.ist_wasser(*p) and p not in self.palmen and p != (a.x, a.y)]
        # Splitter fliegen eher bergab als bergauf
        felder = [p for p in felder if self.oberkante(*p) <= self.oberkante(*pos) + 1]
        self.rng.shuffle(felder)
        erg = []
        for i in range(n):
            erg.append(felder[i % len(felder)] if felder else pos)
        return erg

    # untersuchen ------------------------------------------------------------
    def _h_untersuchen(self, b) -> Ergebnis:
        from .wahrnehmung import beschreibe_gegenstand, beschreibe_feld

        a = self.agent
        if b.ziel_id is not None:
            if a.hand is not None and a.hand.id == b.ziel_id:
                return Ergebnis(beschreibe_gegenstand(a.hand, in_hand=True), "untersuchen")
            pos = self.finde(b.ziel_id)
            if pos is None:
                return Ergebnis(f"Du siehst nichts mit der Nummer {b.ziel_id}.", "untersuchen")
            g = next(g for g in self.stapel(*pos) if g.id == b.ziel_id)
            if abs(pos[0] - a.x) + abs(pos[1] - a.y) > 2:
                return Ergebnis(f"{g.name} ist zu weit weg, um Einzelheiten zu erkennen.", "untersuchen")
            return Ergebnis(beschreibe_gegenstand(g), "untersuchen")
        if b.ziel_art == "palme":
            nahe = [p for p in self.palmen if abs(p[0] - a.x) + abs(p[1] - a.y) <= 2]
            if nahe:
                traegt = self.palmen[nahe[0]]
                return Ergebnis(
                    "Eine schlanke Palme mit rauem Stamm. Oben in der Krone "
                    + ("hängen dicke, braune Nüsse." if traegt else "rascheln nur die Wedel im Wind."),
                    "untersuchen")
        if b.ziel_art == "glocke":
            if abs(self.glocke[0] - a.x) + abs(self.glocke[1] - a.y) <= 1:
                return Ergebnis("Eine alte, grünlich angelaufene Bronzeglocke hängt an einem Gestell aus Treibholz, fest im Fels verankert.", "untersuchen")
        if a.hand is not None and (b.ziel_art in (None, a.hand.art) or b.ziel_art == "hand"):
            if b.ziel_art is not None:
                return Ergebnis(beschreibe_gegenstand(a.hand, in_hand=True), "untersuchen")
        if b.richtung:
            return Ergebnis(beschreibe_feld(self, *self._ziel_feld(b.richtung), b.richtung), "untersuchen")
        if b.ziel_art in ("stein", "kokosnuss"):
            kand = self._kandidaten(b, b.ziel_art)
            if kand:
                return Ergebnis(beschreibe_gegenstand(kand[0][1]), "untersuchen")
        return Ergebnis("Du siehst dich in Ruhe um. " + beschreibe_feld(self, a.x, a.y, None), "untersuchen")

    # schütteln --------------------------------------------------------------
    def _h_schuetteln(self, b) -> Ergebnis:
        a = self.agent
        neu: list[str] = []
        nahe = [p for p in self.palmen if abs(p[0] - a.x) + abs(p[1] - a.y) == 1]
        if b.richtung:
            nahe = [p for p in nahe if p == self._ziel_feld(b.richtung)]
        if not nahe:
            if a.hand is not None:
                return Ergebnis(f"Du schüttelst {a.hand.name}. Nichts passiert.", "schuetteln")
            return Ergebnis("Du schüttelst dich. Nichts passiert.", "schuetteln")
        p = nahe[0]
        if not self.palmen[p]:
            return Ergebnis("Du rüttelst am Stamm. Die Wedel rascheln, sonst nichts.", "schuetteln")
        self.palmen[p] = False
        ziel = self._freies_nachbarfeld(*p, ausser={(a.x, a.y)}) or (a.x, a.y)
        nuss = Gegenstand(self._neue_id(), "kokosnuss")
        self._lege(*ziel, nuss)
        self._entdecke("palme_geschuettelt", neu)
        return Ergebnis(f"Du rüttelst am Stamm. Mit einem dumpfen Plumps fällt {nuss.name} herunter.", "schuetteln", neu)

    # essen ------------------------------------------------------------------
    def _h_essen(self, b) -> Ergebnis:
        a = self.agent
        neu: list[str] = []
        g = a.hand
        if g is None:
            return Ergebnis("Du hast nichts in den Händen, das du in den Mund nehmen könntest.", "essen")
        if g.art == "stein":
            return Ergebnis("Du beißt auf Stein. Autsch.", "essen")
        if not g.offen:
            return Ergebnis("Die Schale ist steinhart. Du bekommst sie mit den Zähnen nicht auf.", "essen")
        a.hand = None
        self._entdecke("kokosnuss_gegessen", neu)
        return Ergebnis("Du trinkst den süßen Saft und kratzt das weiße Fruchtfleisch heraus. Köstlich!", "essen", neu)

    # läuten -----------------------------------------------------------------
    def _h_laeuten(self, b) -> Ergebnis:
        a = self.agent
        neu: list[str] = []
        if (a.x, a.y) != self.glocke and abs(self.glocke[0] - a.x) + abs(self.glocke[1] - a.y) > 0:
            harter_untergrund = any(self.stapel(*self._ziel_feld(r)) and self.stapel(*self._ziel_feld(r))[-1].art == "stein"
                                    for r in RICHTUNGEN) or any(
                self.typ[y][x] == "fels" for x, y in (self._ziel_feld(r) for r in RICHTUNGEN) if not self.ist_wasser(x, y))
            if a.hand is not None and a.hand.art == "kokosnuss":
                if a.hand.offen:
                    return Ergebnis(f"{a.hand.name} ist schon offen.", "laeuten")
                if harter_untergrund:
                    a.hand.offen = True
                    self._entdecke("kokosnuss_geknackt", neu)
                    return Ergebnis(f"Du schlägst {a.hand.name} kräftig gegen den harten Stein. Knack! Die Schale platzt auf, süßlicher Saft tropft heraus.",
                                    "laeuten", neu)
                return Ergebnis(f"Du schlägst {a.hand.name} gegen den Boden, aber der ist zu weich. Die Schale hält.", "laeuten")
            if a.hand is not None and a.hand.art == "stein":
                return Ergebnis("Du schlägst Stein auf Stein. Es klackt.", "laeuten")
            return Ergebnis("Du klatschst in die Hände. Das Geräusch verliert sich im Wind.", "laeuten")
        self._entdecke("glocke_gelaeutet", neu)
        return Ergebnis(
            "Du schlägst gegen die Glocke. Ein tiefer, voller Ton rollt über die Insel und weit hinaus aufs Meer.",
            "laeuten", neu, geraeusche=["glocke"])

    # warten -----------------------------------------------------------------
    def _h_warten(self, b) -> Ergebnis:
        return Ergebnis("Du verweilst einen Moment. Die Wellen rauschen, ein Vogel kreischt.", "warten")

    # ---- Zustand für Log/Viewer -------------------------------------------

    def zustand(self) -> dict:
        a = self.agent
        return {
            "agent": {
                "x": a.x, "y": a.y, "z": self.z, "blick": a.blick,
                "hand": a.hand.als_dict() if a.hand else None,
                "benommen": a.benommen,
            },
            "gegenstaende": [[x, y, [g.als_dict() for g in st]] for (x, y), st in sorted(self.gegenstaende.items())],
            "palmen": [[x, y, traegt] for (x, y), traegt in sorted(self.palmen.items())],
            "max_hoehe": self.max_hoehe,
            "entdeckt": sorted(self.entdeckt),
        }

    def gelaende(self) -> dict:
        return {
            "groesse": GROESSE,
            "hoehe": self.hoehe,
            "typ": self.typ,
            "glocke": list(self.glocke),
            "start": list(START),
            "gipfel_hoehe": GIPFEL_HOEHE,
        }
