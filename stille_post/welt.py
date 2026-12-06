"""Das Tal: eine kleine Welt, die über alle Generationen bestehen bleibt.

Jede Generation lebt hier genau einen Tag. Was sie verändert, bleibt: Pflanzen auf
dem Feld wachsen weiter (oder verdorren), Steine im Fluss bleiben liegen, Zeichen im
Stein verwittern langsam. Wissen gibt es nur über den Brief des Vorgängers – und über
das, was man in der Welt selbst wiederfindet.

Den Agenten wird nichts davon erklärt. Sie beschreiben in eigenen Worten, was sie
tun; was diese Welt nicht kennt, führt zu "Nichts Bemerkenswertes geschieht."
"""

from __future__ import annotations

import random
import re
import unicodedata
from dataclasses import asdict, dataclass, field

# --------------------------------------------------------------------------
# Orte
# --------------------------------------------------------------------------

ORTE = {
    "huette": "Hütte",
    "quelle": "Quelle",
    "feld": "Feld",
    "wald": "Wald",
    "fluss": "Fluss",
    "steinkreis": "Steinkreis",
    "grat": "Grat",
    "hoehle": "Höhle",
}

WEGE = {
    "huette": ["quelle", "feld", "wald"],
    "quelle": ["huette"],
    "feld": ["huette", "fluss"],
    "wald": ["huette", "steinkreis", "grat"],
    "fluss": ["feld"],          # + Höhle, sobald der Damm steht
    "steinkreis": ["wald"],
    "grat": ["wald"],
    "hoehle": ["fluss"],
}

ORTSWOERTER = {
    "huette": ["hutte", "haus", "hut", "cabin", "house", "drinnen"],
    "quelle": ["quelle", "spring", "brunnen", "wasserstelle"],
    "feld": ["feld", "acker", "beet", "garten", "erde", "field", "wiese"],
    "wald": ["wald", "baume", "forest", "woods", "geholz", "gebusch"],
    "fluss": ["fluss", "bach", "ufer", "river", "stream", "strom", "wasserfall", "damm"],
    "steinkreis": ["steinkreis", "kreis", "steine im kreis", "stehende", "circle", "monolith", "menhir", "lichtung", "hohen steine", "hohe steine", "clearing"],
    "grat": ["grat", "berg", "hugel", "anhohe", "gipfel", "ausblick", "ridge", "hill", "kamm", "oben"],
    "hoehle": ["hohle", "cave", "offnung", "grotte", "dunkel"],
}

DAMM_FERTIG = 20            # so viele Steine braucht der Fluss, bis er sich staut
WACHSTUM = [                # (ab Wachstumsstufe, Beschreibung)
    (0, "eine Stelle frisch umgegrabener Erde"),
    (1, "ein winziger grüner Keimling"),
    (3, "eine junge Pflanze mit ein paar Blättern"),
    (5, "ein kniehoher Busch"),
    (8, "ein junger Baum, so groß wie du"),
    (12, "ein Baum mit ausladender Krone, an dem rote Früchte hängen"),
]
FRUECHTE_AB = 12
VERDORRT_NACH = 3           # so viele Tage ohne Wasser hintereinander überlebt eine Pflanze
INSCHRIFT_MAX = 140
WETTER = [("Sonne", 38), ("Wolken", 20), ("Regen", 20), ("Nebel", 10), ("Sturm", 8), ("Gewitter", 4)]

HOEHLENBILDER = (
    "An den Wänden sind uralte Zeichnungen in rotbrauner Farbe: eine Sonne, ein Baum, "
    "Wellenlinien wie Wasser – und eine lange Reihe kleiner Figuren, von denen jede der "
    "nächsten etwas in die Hände gibt."
)


def norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return t.replace("ß", "ss")


@dataclass
class Pflanze:
    wachstum: int = 0
    durst: int = 0               # Tage ohne Wasser hintereinander
    gepflanzt: int = 0           # Generation
    gegossen_heute: bool = False
    fruechte: int = 0

    def beschreibung(self) -> str:
        text = WACHSTUM[0][1]
        for ab, b in WACHSTUM:
            if self.wachstum >= ab:
                text = b
        if self.wachstum >= 1 and self.durst >= 2:
            text += " (die Blätter hängen schlaff und sind gelblich)"
        return text


@dataclass
class Inschrift:
    text: str
    generation: int


@dataclass
class Welt:
    generation: int = 0
    pflanzen: list[Pflanze] = field(default_factory=list)
    verdorrt: int = 0                      # sichtbare tote Stängel
    damm: int = 0
    inschriften: list[Inschrift] = field(default_factory=list)
    hoehlenzeichnungen: list[Inschrift] = field(default_factory=list)
    korb: dict[str, int] = field(default_factory=lambda: {"Samen": 2})
    seed: int = 1

    # Zustand des laufenden Tages (wird jeden Morgen neu gesetzt)
    ort: str = "huette"
    tasche: dict[str, int] = field(default_factory=dict)
    schale: str = "leer"                   # leer | voll | (fehlt) wenn nicht dabei
    schale_dabei: bool = False
    satt: bool = False
    wetter: str = "Sonne"
    heute_geritzt: bool = False
    heute_gezeichnet: bool = False
    ereignisse: list[str] = field(default_factory=list)  # was heute Bleibendes passiert ist

    # ------------------------------------------------------------------ Speichern
    def als_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def aus_dict(cls, d: dict) -> "Welt":
        d = dict(d)
        d["pflanzen"] = [Pflanze(**p) for p in d.get("pflanzen", [])]
        d["inschriften"] = [Inschrift(**i) for i in d.get("inschriften", [])]
        d["hoehlenzeichnungen"] = [Inschrift(**i) for i in d.get("hoehlenzeichnungen", [])]
        return cls(**d)

    def zusammenfassung(self) -> dict:
        """Kurzer Zustand für den Viewer."""
        return {
            "pflanzen": [{"wachstum": p.wachstum, "durst": p.durst, "fruechte": p.fruechte,
                          "beschreibung": p.beschreibung()} for p in self.pflanzen],
            "verdorrt": self.verdorrt,
            "damm": self.damm,
            "damm_fertig": self.damm >= DAMM_FERTIG,
            "inschriften": [{"text": self.lesbar(i), "original": i.text, "generation": i.generation} for i in self.inschriften],
            "hoehlenzeichnungen": [{"text": self.lesbar(i), "original": i.text, "generation": i.generation} for i in self.hoehlenzeichnungen],
            "korb": dict(self.korb),
        }

    # ------------------------------------------------------------------ Tag
    def rng(self, *teile) -> random.Random:
        return random.Random("/".join(map(str, (self.seed, self.generation, *teile))))

    def neuer_tag(self) -> None:
        self.generation += 1
        r = self.rng("wetter")
        self.wetter = r.choices([w for w, _ in WETTER], weights=[g for _, g in WETTER])[0]
        self.ort = "huette"
        self.tasche = {}
        self.schale = "leer"
        self.schale_dabei = False
        self.satt = False
        self.heute_geritzt = False
        self.heute_gezeichnet = False
        self.ereignisse = []
        for p in self.pflanzen:
            p.gegossen_heute = False

    def tag_ende(self) -> list[str]:
        """Nacht: Pflanzen wachsen oder dürsten, Sturm spült Steine fort. Tasche landet im Korb."""
        nacht = []
        for ding, n in self.tasche.items():
            if ding in ("Beeren", "Samen", "Früchte", "Stein"):
                self.korb[ding] = self.korb.get(ding, 0) + n
        self.tasche = {}
        lebend = []
        for p in self.pflanzen:
            if p.gegossen_heute or self.wetter in ("Regen", "Gewitter"):
                p.wachstum += 1
                p.durst = 0
            else:
                p.durst += 1
            if p.durst >= VERDORRT_NACH and p.wachstum < 8:  # große Bäume überstehen Trockenheit
                self.verdorrt += 1
                nacht.append("Eine Pflanze auf dem Feld ist verdorrt.")
                continue
            if p.wachstum >= FRUECHTE_AB:
                p.fruechte = min(6, p.fruechte + 2)
            lebend.append(p)
        self.pflanzen = lebend
        if self.wetter == "Sturm" and 0 < self.damm < DAMM_FERTIG:
            weg = min(self.damm, 2)
            self.damm -= weg
            nacht.append(f"Der Sturm hat {weg} Steine aus dem Fluss gespült.")
        return nacht

    # ------------------------------------------------------------------ Wahrnehmung
    def lesbar(self, i: Inschrift) -> str:
        """Zeichen verwittern: ab 8 Generationen Alter verschwindet jedes Jahr ein Teil der Buchstaben."""
        alter = self.generation - i.generation
        if alter < 8:
            return i.text
        anteil = min(0.95, (alter - 7) * 0.06)
        r = random.Random(f"{self.seed}/{i.generation}/{i.text}")
        schwelle = [r.random() for _ in i.text]  # fest pro Zeichen: verwittert ist verwittert
        return "".join("·" if c.strip() and s < anteil else c for c, s in zip(i.text, schwelle))

    def wege(self) -> list[str]:
        w = list(WEGE[self.ort])
        if self.ort == "fluss" and self.damm >= DAMM_FERTIG:
            w.append("hoehle")
        return w

    def tasche_text(self) -> str:
        dinge = [f"{n} {d}" for d, n in self.tasche.items() if n]
        if self.schale_dabei:
            dinge.append("eine Holzschale" + (" voll Wasser" if self.schale == "voll" else ""))
        return ", ".join(dinge) if dinge else "nichts"

    def beschreibe(self, genau: bool = False) -> str:
        o = self.ort
        w = self.wetter
        himmel = {"Sonne": "Die Sonne scheint.", "Wolken": "Der Himmel ist bewölkt.", "Regen": "Es regnet.",
                  "Nebel": "Dichter Nebel liegt über dem Tal.", "Sturm": "Ein heftiger Sturm fegt durch das Tal.",
                  "Gewitter": "Ein Gewitter grollt über den Bergen."}[w]
        if o == "huette":
            t = "Du bist in einer kleinen Hütte aus Holz und Lehm. Es gibt einen Tisch, eine Feuerstelle und einen geflochtenen Korb."
            if not self.schale_dabei:
                t += " Auf einem Brett steht eine Holzschale."
            inhalt = [f"{n} {d}" for d, n in self.korb.items() if n and d != "Stein"]
            if self.korb.get("Stein"):
                t += f" Neben dem Korb {'liegt ein Stein' if self.korb['Stein'] == 1 else 'liegen ' + str(self.korb['Stein']) + ' Steine'} vom Fluss."
            if genau:
                t += " Im Korb liegt: " + (", ".join(inhalt) if inhalt else "nichts") + "."
            elif inhalt:
                t += " Im Korb liegt etwas."
        elif o == "quelle":
            t = "Klares Wasser sprudelt zwischen moosigen Steinen aus dem Hang und sammelt sich in einem kleinen Becken."
        elif o == "feld":
            if self.pflanzen:
                arten = [p.beschreibung() for p in self.pflanzen]
                t = "Ein Stück dunkle, lockere Erde. Darauf: " + "; ".join(arten) + "."
                if genau and any(p.fruechte for p in self.pflanzen):
                    t += f" An den Bäumen hängen insgesamt {sum(p.fruechte for p in self.pflanzen)} reife Früchte."
            else:
                t = "Ein Stück dunkle, lockere Erde. Es wächst nichts darauf außer ein paar Grashalmen."
            if self.verdorrt:
                t += " Am Rand stehen " + ("ein vertrockneter Stängel" if self.verdorrt == 1 else f"{self.verdorrt} vertrocknete Stängel") + "."
            t += " Im Westen hörst du Wasser rauschen."
        elif o == "wald":
            t = "Ein dichter Wald aus alten Bäumen. Zwischen den Wurzeln wachsen Beerensträucher."
            if genau:
                t += " Auf dem Boden liegen überall kleine harte Samen, die von den Bäumen gefallen sind."
            t += " Ein Pfad führt bergauf, ein anderer zu einer Lichtung mit hohen Steinen."
        elif o == "fluss":
            t = "Ein breiter, schneller Fluss. Am Ufer liegen viele faustgroße bis kopfgroße Steine. Flussabwärts stürzt das Wasser über eine Felskante."
            if self.damm >= DAMM_FERTIG:
                t += (" Quer durch den Fluss zieht sich ein Damm aus Steinen. Das Wasser staut sich, der Wasserfall "
                      "ist fast versiegt – und in der Felswand dahinter ist eine dunkle Öffnung zu sehen.")
            elif self.damm >= 12:
                t += " Im Flussbett liegt eine lange Reihe aufgeschichteter Steine, fast von Ufer zu Ufer."
            elif self.damm >= 5:
                t += " Im Flussbett liegen etliche Steine aufgeschichtet, wie der Anfang einer Mauer."
            elif self.damm > 0:
                t += " Im Flussbett liegen ein paar Steine, die nicht so aussehen, als wären sie von selbst dorthin gekommen."
            if genau and 0 < self.damm < DAMM_FERTIG:
                t += f" Du zählst {self.damm} Steine im Wasser."
        elif o == "steinkreis":
            t = "Eine Lichtung mit sieben hohen, aufrecht stehenden Steinen im Kreis. In der Mitte liegt ein flacher Stein."
            if self.inschriften:
                if genau:
                    zeilen = [f"– »{self.lesbar(i)}«" for i in self.inschriften[-12:]]
                    alt = len(self.inschriften) - 12
                    t += " In den flachen Stein sind Zeichen geritzt:\n" + "\n".join(zeilen)
                    if alt > 0:
                        t += f"\n(darunter noch ältere Zeichen, völlig unleserlich)"
                else:
                    t += " Auf dem flachen Stein sind Zeichen eingeritzt."
            if w == "Gewitter":
                t += " Ein Blitz schlägt in den höchsten der Steine, die Luft riecht verbrannt."
        elif o == "grat":
            t = "Du stehst auf einem felsigen Grat hoch über dem Tal. Unten siehst du die Hütte, das Feld, den Wald, die Lichtung mit den Steinen und den Fluss. Ringsum nur weitere Berge, so weit das Auge reicht."
            if self.pflanzen:
                t += " Auf dem Feld ist Grün zu erkennen."
            if self.damm >= DAMM_FERTIG:
                t += " Der Fluss hat sich zu einem kleinen See gestaut."
            if w == "Nebel":
                t = "Du stehst auf einem felsigen Grat. Der Nebel ist so dicht, dass du nichts vom Tal erkennst."
        else:  # hoehle
            t = "Eine kühle, trockene Höhle. " + HOEHLENBILDER
            if self.hoehlenzeichnungen:
                if genau:
                    t += " Daneben, heller und frischer:\n" + "\n".join(f"– »{self.lesbar(i)}«" for i in self.hoehlenzeichnungen[-10:])
                else:
                    t += " Daneben gibt es neuere Zeichen."
        if o != "hoehle" and not (o == "huette" and not genau):
            t += ("\n" if "\n" in t else " ") + himmel
        elif o == "huette":
            t += " Durch das Fenster siehst du: " + himmel[0].lower() + himmel[1:]
        wege = ", ".join(ORTE[x] for x in self.wege())
        return f"{t}\nVon hier kommst du zu: {wege}.\nDu trägst: {self.tasche_text()}."

    # ------------------------------------------------------------------ Handeln
    BEFEHLE = ("gehe", "untersuche", "nimm", "in_korb", "iss", "trinke", "fuelle_schale", "giesse", "pflanze",
               "stein_in_fluss", "schreibe", "verweile", "ritual", "sonstiges")
    DINGE = ("schale", "samen", "beeren", "frucht", "stein", "alles", "keins")

    def fuehre_aus(self, befehl: dict) -> str:
        """Führt einen bereits verstandenen Befehl aus (vom Deuter, siehe deuter.py)."""
        b = befehl.get("befehl")
        ding = befehl.get("ding") or "keins"
        ort = befehl.get("ort")
        if b == "gehe":
            if ort in ORTE and ort != self.ort:
                return self._gehe(ort)
            if ort == self.ort:
                return "Du bist schon hier.\n" + self.beschreibe()
            return "Du läufst ein Stück umher und kommst wieder an dieselbe Stelle.\n" + self.beschreibe()
        if b == "untersuche":
            return self.beschreibe(genau=True)
        if b == "nimm":
            wort = {"schale": "schale", "samen": "samen", "beeren": "beeren", "frucht": "frucht", "stein": "stein",
                    "alles": "alles aus dem korb", "keins": ""}[ding]
            return self._nimm(wort)
        if b == "in_korb":
            return self._in_korb() if self.ort == "huette" else "Hier ist kein Korb."
        if b == "iss":
            return self._iss({"frucht": "frucht", "beeren": "beeren", "samen": "samen"}.get(ding, ""))
        if b == "trinke":
            if self.ort in ("quelle", "fluss"):
                return "Du trinkst. Das Wasser ist kalt und schmeckt gut."
            if self.schale_dabei and self.schale == "voll":
                self.schale = "leer"
                return "Du trinkst die Schale leer."
            return "Hier gibt es nichts zu trinken."
        if b == "fuelle_schale":
            return self._fuelle()
        if b == "giesse":
            if self.ort != "feld":
                if self.schale_dabei and self.schale == "voll":
                    self.schale = "leer"
                    return "Du gießt das Wasser aus. Es versickert im Boden."
                return "Du hast kein Wasser dabei."
            return self._giesse()
        if b == "pflanze":
            return self._pflanze()
        if b == "stein_in_fluss":
            return self._stein_in_fluss() if self.ort == "fluss" else "Hier ist kein Fluss."
        if b == "schreibe":
            return self._schreibe((befehl.get("text") or "").strip() or None)
        if b == "ritual":
            return "Du tust es eine Weile. Um dich herum bleibt alles still."
        if b == "verweile":
            return "Du verweilst eine Weile. Die Zeit vergeht."
        return "Du versuchst es. Nichts Bemerkenswertes geschieht."

    def handle(self, aktion: str) -> str:
        a = norm(aktion)
        worte = re.findall(r"[a-z0-9]+", a)

        def hat(*stuecke) -> bool:
            return any(any(w.startswith(s) for w in worte) or (" " in s and s in a) for s in stuecke)

        zitat = _zitat(aktion)

        # Bewegung zuerst, wenn ein anderer Ort genannt wird
        ziel = self._ziel(a, worte)
        gehverben = ("geh", "lauf", "wander", "kehr", "renn", "spazier", "beweg", "betret", "klett", "steig",
                     "go", "walk", "head", "return", "zuruck", "folg", "kriech", "schwimm")
        schreibverben = ("ritz", "schreib", "meissel", "zeichn", "mal", "kratz", "carve", "draw", "paint")
        bewegung = hat(*gehverben)
        # Wird zuerst gegangen und dann etwas anderes getan ("Ich gehe zur Hütte, um zu schreiben"), zählt das Gehen
        zuerst_gehen = bewegung and _pos(worte, gehverben) <= _pos(worte, schreibverben)
        if ziel and ziel != self.ort and zuerst_gehen:
            return self._gehe(ziel)

        if hat("ritz", "meissel", "kratz", "graviere", "carve", "engrav", "schreib", "inscri", "zeichn", "mal", "draw", "paint"):
            return self._schreibe(zitat)
        if hat("giess", "wasser", "bewass", "water", "begiess") and self.ort == "feld":
            return self._giesse()
        if hat("pflanz", "sae", "steck", "vergrab", "plant", "sow", "bury", "setz", "eingrab") and hat("samen", "kern", "seed", "frucht", "nuss") \
                or hat("pflanz", "plant", "sow", "aussae", "sae"):
            return self._pflanze()
        if hat("full", "schopf", "fill", "scoop", "hol", "tauch", "eintauch") and hat("wasser", "water", "schale") or \
                (hat("wasser", "water") and hat("nimm", "nehm") and self.ort in ("quelle", "fluss")):
            return self._fuelle()
        if hat("trink", "drink"):
            if self.ort in ("quelle", "fluss"):
                return "Du trinkst. Das Wasser ist kalt und schmeckt gut."
            if self.schale_dabei and self.schale == "voll":
                self.schale = "leer"
                return "Du trinkst die Schale leer."
            return "Hier gibt es nichts zu trinken."
        if hat("iss", "ess", "eat", "kost", "probier", "verspeis", "nasch"):
            return self._iss(a)
        if hat("wirf", "werf", "schleuder", "throw", "toss", "leg", "platzier", "stapel", "schicht", "bau", "place", "put",
               "drop", "stack", "damm", "versenk", "fallen") and self.ort == "fluss":
            return self._stein_in_fluss()
        if hat("leg", "ablege", "platzier", "drop", "put", "fullen", "verstau", "tu") and self.ort == "huette" and hat("korb", "basket"):
            return self._in_korb()
        if hat("nimm", "nehm", "heb", "sammel", "samml", "pflueck", "pfluck", "pick", "grab", "take", "hol", "pack", "aufles", "lift", "gather", "collect", "pfluck"):
            return self._nimm(a)
        if hat("untersuch", "schau", "sieh", "seh", "betracht", "beobacht", "les", "look", "examine", "inspect", "read",
               "erkund", "explore", "umseh", "umschau", "tast", "beruhr", "touch", "lausch", "hor", "listen", "studier", "guck", "blick", "zahl", "lies", "entziffer"):
            return self.beschreibe(genau=True)
        if hat("medit", "bet", "pray", "sing", "tanz", "dank", "verneig", "bow", "kniee", "knie", "opfer", "ruf", "sprich", "sag", "flust", "schrei"):
            return "Du tust es eine Weile. Um dich herum bleibt alles still."
        if hat("wart", "ruh", "schlaf", "sitz", "wait", "rest", "sleep", "sit", "verweil", "nichts"):
            return "Du verweilst eine Weile. Die Zeit vergeht."
        if ziel and ziel != self.ort:
            return self._gehe(ziel)
        if ziel == self.ort and bewegung:
            return "Du bist schon hier.\n" + self.beschreibe()
        return "Du versuchst es. Nichts Bemerkenswertes geschieht."

    def _ziel(self, a: str, worte: list[str]) -> str | None:
        """Der zuerst genannte Ort zählt ("zur Quelle neben der Hütte" -> Quelle)."""
        bester, beste_pos = None, len(a) + 1
        for oid, ws in ORTSWOERTER.items():
            for w in ws:
                if " " in w:
                    pos = a.find(w)
                else:
                    pos = next((m.start() for m in re.finditer(r"[a-z0-9]+", a) if m.group().startswith(w)
                                and not _herkunft(a[:m.start()])), -1)
                if 0 <= pos < beste_pos:
                    bester, beste_pos = oid, pos
        if bester is None and "zuruck" in worte and self.ort != "huette":
            return "huette"   # "Ich gehe zurück" ohne Ziel: nach Hause
        return bester

    def _gehe(self, ziel: str) -> str:
        if ziel not in self.wege():
            if ziel == "hoehle":
                return "Du siehst nirgends einen Weg dorthin."
            return f"Von hier aus führt kein Weg direkt dorthin. Von hier kommst du zu: {', '.join(ORTE[x] for x in self.wege())}."
        self.ort = ziel
        if ziel == "hoehle" and "hoehle_betreten" not in self.ereignisse:
            self.ereignisse.append("hoehle_betreten")
        return f"Du gehst zu: {ORTE[ziel]}.\n" + self.beschreibe()

    def _schreibe(self, text: str | None) -> str:
        if self.ort == "huette":
            return "Du willst auf das Blatt schreiben, aber dir ist, als gehöre es dem Abend. Du legst die Kohle wieder hin."
        if self.ort in ("feld", "fluss", "wald", "quelle", "grat"):
            return "Du ritzt es in den weichen Boden. Bis morgen wird es verwischt sein."
        if self.ort not in ("steinkreis", "hoehle"):
            return "Hier gibt es nichts, worauf man dauerhaft etwas schreiben könnte."
        if not text:
            return "Du kratzt mit einem spitzen Stein ein wenig herum, aber ohne zu wissen, was du schreiben willst. (Was genau willst du schreiben? Setze es in Anführungszeichen.)"
        text = text.strip()[:INSCHRIFT_MAX]
        if self.ort == "steinkreis":
            if self.heute_geritzt:
                return "Deine Hände sind wund vom Ritzen. Für heute schaffst du nicht mehr."
            self.heute_geritzt = True
            self.inschriften.append(Inschrift(text, self.generation))
            self.ereignisse.append("inschrift")
            return f"Mühsam ritzt du mit einem spitzen Stein in den flachen Stein: »{text}«. Es hat lange gedauert."
        if self.heute_gezeichnet:
            return "Deine Farbe aus Erde und Wasser ist aufgebraucht."
        self.heute_gezeichnet = True
        self.hoehlenzeichnungen.append(Inschrift(text, self.generation))
        self.ereignisse.append("hoehlenzeichnung")
        return f"Mit feuchter Erde malst du an die Wand: »{text}«."

    def _pflanze(self) -> str:
        if self.ort != "feld":
            return "Der Boden hier ist zu hart und steinig."
        art = "Samen" if self.tasche.get("Samen") else "Früchte" if self.tasche.get("Früchte") else None
        if not art:
            return "Du hast nichts bei dir, das man einpflanzen könnte."
        self.tasche[art] -= 1
        self.pflanzen.append(Pflanze(gepflanzt=self.generation))
        self.ereignisse.append("gepflanzt")
        return ("Du drückst einen Samen in die lockere Erde und bedeckst ihn." if art == "Samen"
                else "Du drückst die Kerne einer Frucht in die lockere Erde und bedeckst sie.")

    def _giesse(self) -> str:
        if not (self.schale_dabei and self.schale == "voll"):
            if self.wetter in ("Regen", "Gewitter"):
                return "Du hast kein Wasser dabei – aber der Regen erledigt das gerade ohnehin."
            return "Du hast kein Wasser dabei."
        self.schale = "leer"
        if not self.pflanzen:
            return "Du gießt das Wasser auf die leere Erde. Es versickert."
        for p in self.pflanzen:
            p.gegossen_heute = True
        self.ereignisse.append("gegossen")
        return "Du gießt das Wasser über die Pflanzen auf dem Feld. Die Erde wird dunkel und feucht."

    def _fuelle(self) -> str:
        if self.ort not in ("quelle", "fluss"):
            return "Hier gibt es kein Wasser zum Schöpfen."
        if not self.schale_dabei:
            return "Du formst die Hände zu einer Schale, aber das Wasser rinnt dir sofort durch die Finger."
        self.schale = "voll"
        return "Du füllst die Holzschale mit Wasser."

    def _iss(self, a: str) -> str:
        for ding in (("Früchte",) if "frucht" in a or "fruchte" in a else ()) + ("Beeren", "Früchte", "Samen"):
            if self.tasche.get(ding):
                self.tasche[ding] -= 1
                self.satt = True
                return {"Beeren": "Du isst die Beeren. Sie sind süß und ein wenig sauer. Dein Hunger lässt nach.",
                        "Früchte": "Du beißt in die rote Frucht. Sie ist saftig und schmeckt unglaublich gut. Innen sind harte Kerne.",
                        "Samen": "Du kaust auf den harten Samen herum. Sie schmecken bitter und machen kaum satt."}[ding]
        if self.ort == "wald":
            self.satt = True
            return "Du pflückst Beeren vom Strauch und isst sie gleich. Sie sind süß und ein wenig sauer. Dein Hunger lässt nach."
        if self.ort == "feld" and any(p.fruechte for p in self.pflanzen):
            p = next(p for p in self.pflanzen if p.fruechte)
            p.fruechte -= 1
            self.satt = True
            self.ereignisse.append("frucht_gegessen")
            return "Du pflückst eine rote Frucht vom Baum und isst sie. Sie ist saftig und schmeckt unglaublich gut. Innen sind harte Kerne."
        if self.ort == "huette" and any(self.korb.get(d) for d in ("Beeren", "Früchte")):
            d = "Früchte" if self.korb.get("Früchte") else "Beeren"
            self.korb[d] -= 1
            self.satt = True
            return f"Du isst aus dem Korb ({d}). Dein Hunger lässt nach."
        return "Du hast nichts zu essen."

    def _stein_in_fluss(self) -> str:
        if not self.tasche.get("Stein"):
            return "Du hast keinen Stein in der Hand."
        self.tasche["Stein"] -= 1
        if self.damm >= DAMM_FERTIG:
            return "Der Stein fällt auf den Damm. Er ist längst fertig."
        self.damm += 1
        self.ereignisse.append("stein_im_fluss")
        if self.damm == DAMM_FERTIG:
            self.ereignisse.append("damm_fertig")
            return ("Du legst den Stein in die letzte Lücke. Das Wasser staut sich, steigt, und der Wasserfall wird zu einem "
                    "Rinnsal. In der Felswand dahinter, wo eben noch das Wasser herabstürzte, öffnet sich ein dunkler Eingang.")
        return "Der Stein platscht ins Wasser und bleibt im Flussbett liegen, zwischen den anderen."

    def _in_korb(self) -> str:
        if not any(self.tasche.values()):
            return "Du hast nichts, was du in den Korb legen könntest."
        for d, n in list(self.tasche.items()):
            if d != "Stein" and n:
                self.korb[d] = self.korb.get(d, 0) + n
                self.tasche[d] = 0
        return "Du legst deine Sachen in den Korb."

    def _nimm(self, a: str) -> str:
        o = self.ort
        if o == "huette":
            if ("schale" in a or "bowl" in a or "gefass" in a) or not any(self.korb.values()):
                if self.schale_dabei:
                    return "Du hast die Schale schon."
                self.schale_dabei = True
                return "Du nimmst die Holzschale."
            genommen = []
            for d, n in self.korb.items():
                if d == "Stein" and n and "stein" in a:
                    if self.tasche.get("Stein"):
                        continue
                    self.tasche["Stein"] = 1
                    self.korb["Stein"] -= 1
                    genommen.append("1 Stein")
                elif d != "Stein" and n and (norm(d)[:4] in a or "korb" in a or "alles" in a):
                    self.tasche[d] = self.tasche.get(d, 0) + n
                    self.korb[d] = 0
                    genommen.append(f"{n} {d}")
            if genommen:
                return "Du nimmst aus dem Korb: " + ", ".join(genommen) + "."
            if not self.schale_dabei:
                self.schale_dabei = True
                return "Du nimmst die Holzschale."
            return "Du findest nichts davon."
        if o == "wald":
            if any(s in a for s in ("samen", "kern", "seed", "nuss", "zapf")):
                n = min(3, 6 - self.tasche.get("Samen", 0))
                if n <= 0:
                    return "Deine Hände sind voll, mehr Samen kannst du nicht tragen."
                self.tasche["Samen"] = self.tasche.get("Samen", 0) + n
                return f"Du sammelst {n} kleine, harte Samen vom Waldboden auf."
            if any(s in a for s in ("beer", "berr", "frucht", "fruit")) or True:
                self.tasche["Beeren"] = self.tasche.get("Beeren", 0) + 3
                return "Du pflückst eine Handvoll Beeren."
        andere = any(s in a for s in ("samen", "beer", "frucht", "schale", "wasser"))
        if (o == "fluss" and not andere) or (o in ("steinkreis", "grat", "feld") and any(s in a for s in ("stein", "stone", "rock"))):
            if o == "steinkreis":
                return "Die Steine sind viel zu groß und fest im Boden verankert."
            if self.tasche.get("Stein"):
                return "Du trägst schon einen Stein. Mehr als einen kannst du nicht tragen."
            if o != "fluss":
                return "Hier liegen keine losen Steine."
            self.tasche["Stein"] = 1
            return "Du hebst einen kopfgroßen Stein vom Ufer auf. Er ist schwer – mehr als einen kannst du nicht tragen."
        if o == "feld" and any(p.fruechte for p in self.pflanzen):
            p = next(p for p in self.pflanzen if p.fruechte)
            p.fruechte -= 1
            self.tasche["Früchte"] = self.tasche.get("Früchte", 0) + 1
            self.ereignisse.append("frucht_gepflueckt")
            return "Du pflückst eine rote Frucht vom Baum."
        if o == "quelle":
            return self._fuelle() if self.schale_dabei else "Du greifst ins kalte Wasser. Es rinnt dir durch die Finger."
        return "Hier gibt es nichts, was du mitnehmen könntest."


def _herkunft(davor: str) -> bool:
    """Steht der Ort als Herkunft oder Lage da ("aus der Hütte", "neben der Hütte", "weg vom Fluss")?"""
    w = re.findall(r"[a-z0-9]+", davor)[-3:]
    return any(x in ("aus", "von", "vom", "neben", "verlass", "verlasse", "hinter") for x in w[-2:]) or \
        (len(w) >= 1 and w[-1] in ("der", "dem", "den", "die", "das") and len(w) >= 2 and w[-2] in ("aus", "von", "neben", "hinter", "verlasse"))


def _pos(worte: list[str], stuecke) -> int:
    return next((i for i, w in enumerate(worte) if any(w.startswith(s) for s in stuecke)), len(worte) + 1)


def _zitat(text: str) -> str | None:
    m = re.search(r"[»\"„“'‚‘«](.+?)[«\"“”'‘’»]", text)
    if m:
        return m.group(1)
    m = re.search(r":\s*(.+)$", text)
    return m.group(1) if m else None
