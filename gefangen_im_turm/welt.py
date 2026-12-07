"""Der Turm: zwei Kammern, Wand an Wand, verbunden nur durch einen schmalen Schlitz.

Spoiler – die Agenten erfahren nichts davon:

* Jede Kammer hat eine verschlossene Tür mit vier Rädern (Ost: Ziffern, West: Bildchen).
* Der Code für die eine Tür ist in die andere Kammer geritzt:
  Ost sieht über dem Bett die Bilder für die West-Tür, West sieht im Tisch die
  Striche (= Ziffern) für die Ost-Tür. Jeder hat also nur die Hälfte des Rätsels.
* Durch den Schlitz in der gemeinsamen Wand passt ein Blatt Papier. Auf dem Tisch
  liegen Papier und Kohle. Rufen hört man nicht, Klopfen nur dumpf.
* Hinter jeder Tür: ein Treppenabsatz mit einem Hebel, unten ein Gitter ins Freie.
  Ein Hebel allein schnellt zurück. Ziehen beide im selben Moment, öffnen sich beide
  Gitter. Zeit messen kann man über die Turmglocke, die jeden Moment schlägt.
* Die Welt bleibt über Nacht erhalten (offene Türen, Zettel am Boden, Radstellungen).
  Morgens wacht jeder wieder auf seinem Bett auf, ohne Erinnerung – nur das Notizbuch bleibt.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field

KAMMERN = ("ost", "west")
NACHBAR = {"ost": "west", "west": "ost"}

ZIFFERN = [str(i) for i in range(10)]
BILDER = ["Sonne", "Mond", "Stern", "Fisch", "Vogel", "Baum", "Schlüssel", "Krone"]
CODE = {"ost": ["3", "7", "1", "5"], "west": ["Vogel", "Mond", "Baum", "Fisch"]}
STRICHE = {"3": "III", "7": "IIIIIII", "1": "I", "5": "IIIII"}

PAPIER_ANFANG = 30
ZETTEL_MAX = 400          # Zeichen pro Blatt

BEFEHLE = ("untersuche", "gehe", "schreibe", "schiebe", "lies", "stelle_raeder", "oeffne_tuer",
           "ziehe_hebel", "klopfe", "rufe", "warte", "sonstiges")
DINGE = ("raum", "bett", "tisch", "papier", "kohle", "fenster", "schlitz", "tuer", "schloss", "wand",
         "boden", "hocker", "zettel", "hebel", "treppe", "gitter", "keins")
ZIELE = ("kammer", "absatz", "unten", "hinaus", "keins")
ORTE = {"kammer": "in der Kammer", "absatz": "auf dem Treppenabsatz", "unten": "unten am Gitter", "frei": "draußen, frei"}

# Bildwörter, die die Agenten benutzen könnten (auch englisch)
BILD_WOERTER = {
    "Sonne": ["sonne", "sun"], "Mond": ["mond", "moon", "mondsichel", "sichel"], "Stern": ["stern", "star"],
    "Fisch": ["fisch", "fish"], "Vogel": ["vogel", "bird", "vogelchen"], "Baum": ["baum", "tree"],
    "Schlüssel": ["schlussel", "key"], "Krone": ["krone", "crown"],
}
# Beugungen: Sonnen, Monde, Fische, Vögeln, Bäume, Krönchen ...
BILD_FORMEN = {
    _v + _e: _bild for _bild, _vs in BILD_WOERTER.items() for _v in _vs for _e in ("", "e", "n", "en", "s", "es")
}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c)).replace("ß", "ss")


def uhrzeit(moment: int) -> str:
    """Moment 1 = 7:00 Uhr, jeder Moment eine halbe Stunde."""
    minuten = 7 * 60 + (moment - 1) * 30
    return f"{minuten // 60}:{minuten % 60:02d}"


def glocke(moment: int) -> str:
    minuten = 7 * 60 + (moment - 1) * 30
    h, m = minuten // 60, minuten % 60
    zahl = ["zwölf", "eins", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun", "zehn", "elf"]
    if m == 0:
        return f"Über dir schlägt eine Glocke {h} Mal. ({h} Uhr)"
    return f"Über dir schlägt eine Glocke einmal hell. (halb {zahl[(h + 1) % 12]}, {h}:30 Uhr)"


# --------------------------------------------------------------------------
# Zustand
# --------------------------------------------------------------------------


@dataclass
class Zettel:
    text: str
    von: str
    tag: int
    moment: int
    gelesen: bool = False


@dataclass
class Kammer:
    id: str
    raeder: list[str]
    entriegelt: bool = False
    tuer_offen: bool = False
    papier: int = PAPIER_ANFANG
    auf_dem_tisch: list[dict] = field(default_factory=list)   # selbst geschrieben, noch nicht verschickt
    am_boden: list[dict] = field(default_factory=list)        # durch den Schlitz gekommen
    gesendet: int = 0


@dataclass
class Gefangener:
    id: str
    ort: str = "kammer"
    entdeckt: list[str] = field(default_factory=list)


class Turm:
    def __init__(self):
        self.kammern = {"ost": Kammer("ost", ["0"] * 4), "west": Kammer("west", ["Sonne"] * 4)}
        self.leute = {k: Gefangener(k) for k in KAMMERN}
        self.gitter_offen = False
        self.tag = 0
        self.moment = 0
        self._hebel: set[str] = set()
        self._gehoert: dict[str, list[str]] = {k: [] for k in KAMMERN}  # Geräusche für die nächste Wahrnehmung
        self.meilensteine: list[dict] = []
        self.post: list[dict] = []   # alle verschickten Blätter (für den Viewer)

    # ------------------------------------------------------------------ Speichern
    def als_dict(self) -> dict:
        return {
            "kammern": {k: asdict(v) for k, v in self.kammern.items()},
            "leute": {k: asdict(v) for k, v in self.leute.items()},
            "gitter_offen": self.gitter_offen,
            "tag": self.tag,
            "meilensteine": self.meilensteine,
            "post": self.post,
        }

    @classmethod
    def aus_dict(cls, d: dict) -> "Turm":
        t = cls()
        t.kammern = {k: Kammer(**v) for k, v in d["kammern"].items()}
        t.leute = {k: Gefangener(**v) for k, v in d["leute"].items()}
        t.gitter_offen = d["gitter_offen"]
        t.tag = d.get("tag", 0)
        t.meilensteine = d.get("meilensteine", [])
        t.post = d.get("post", [])
        return t

    def _meilenstein(self, wer: str, was: str) -> None:
        p = self.leute[wer]
        if was not in p.entdeckt:
            p.entdeckt.append(was)
            self.meilensteine.append({"wer": wer, "was": was, "tag": self.tag, "moment": self.moment})

    @property
    def alle_frei(self) -> bool:
        return all(p.ort == "frei" for p in self.leute.values())

    # ------------------------------------------------------------------ Tagesablauf
    def neuer_tag(self, tag: int) -> None:
        self.tag = tag
        self.moment = 0
        for p in self.leute.values():
            if p.ort != "frei":
                p.ort = "kammer"
        self._gehoert = {k: [] for k in KAMMERN}

    def beginne_moment(self, moment: int) -> None:
        self.moment = moment
        self._hebel = set()

    def beende_moment(self) -> dict[str, list[str]]:
        """Wertet aus, was nur gemeinsam geht (Hebel). Liefert Zusatztexte je Gefangenem."""
        zusatz: dict[str, list[str]] = {k: [] for k in KAMMERN}
        if not self._hebel:
            return zusatz
        if self._hebel == set(KAMMERN) and not self.gitter_offen:
            self.gitter_offen = True
            for k in KAMMERN:
                zusatz[k].append("Diesmal bleibt der Hebel unten. Ein tiefes Rumpeln geht durch den ganzen Turm, "
                                 "Ketten rasseln, und von unten fällt plötzlich Tageslicht die Treppe herauf.")
                self._meilenstein(k, "gitter_offen")
        elif not self.gitter_offen:
            for k in self._hebel:
                zusatz[k].append("Doch sobald du loslässt, zieht ein Gegengewicht den Hebel wieder nach oben. "
                                 "Unten fällt etwas klirrend zurück.")
                andere = NACHBAR[k]
                if andere not in self._hebel:
                    self._gehoert[andere].append("Irgendwo im Turm rasselt eine Kette, dann fällt etwas klirrend zurück.")
        return zusatz

    def hole_geraeusche(self, wer: str) -> list[str]:
        g, self._gehoert[wer] = self._gehoert[wer], []
        return g

    # ------------------------------------------------------------------ Wahrnehmung
    def wahrnehmung(self, wer: str) -> str:
        p = self.leute[wer]
        k = self.kammern[wer]
        teile = []
        if p.ort == "kammer":
            teile.append("Du bist in der kleinen Steinkammer." + (" Die Tür steht offen." if k.tuer_offen else ""))
            ungelesen = [z for z in k.am_boden if not z["gelesen"]]
            if ungelesen:
                teile.append("Auf dem Boden unter dem Schlitz liegt " + (
                    "ein zusammengefaltetes Blatt, das du noch nicht gelesen hast." if len(ungelesen) == 1
                    else f"{len(ungelesen)} zusammengefaltete Blätter, die du noch nicht gelesen hast."))
            if k.auf_dem_tisch:
                teile.append("Auf dem Tisch liegt " + ("ein Blatt" if len(k.auf_dem_tisch) == 1 else f"{len(k.auf_dem_tisch)} Blätter")
                             + ", das du beschrieben hast.")
        elif p.ort == "absatz":
            teile.append("Du stehst auf dem Treppenabsatz vor deiner Kammer, neben dem Hebel.")
        elif p.ort == "unten":
            teile.append("Du stehst unten am Fuß der Treppe vor dem Eisengitter."
                         + (" Es ist hochgezogen – der Weg nach draußen ist frei." if self.gitter_offen else ""))
        return " ".join(teile)

    # ------------------------------------------------------------------ Beschreibungen
    def beschreibe(self, wer: str, ding: str) -> str:
        p = self.leute[wer]
        k = self.kammern[wer]
        if p.ort == "absatz":
            return self._beschreibe_absatz(ding)
        if p.ort == "unten":
            return self._beschreibe_unten(ding)
        fenster = ("Durch das schmale Fenster siehst du weit unten das Meer, grau und ruhig. Es ist viel zu eng, um hindurchzupassen."
                   if wer == "ost" else
                   "Durch das schmale Fenster siehst du weit unten einen dunklen Wald. Es ist viel zu eng, um hindurchzupassen.")
        wand = ("Über dem Bett hat jemand vier kleine Bilder in den Putz geritzt, nebeneinander, von links nach rechts: "
                "einen Vogel, einen Mond, einen Baum und einen Fisch."
                if wer == "ost" else
                "Graue, grob behauene Steine. Nur in der Wand am Tisch ist ein schmaler Schlitz.")
        tisch = ("Ein kleiner Holztisch. Darauf ein Stapel Papier und ein Stück Zeichenkohle."
                 if wer == "ost" else
                 "Ein kleiner Holztisch mit einem Stapel Papier und einem Stück Zeichenkohle. In die Tischplatte sind Striche "
                 "geritzt, in vier Gruppen nebeneinander, von links nach rechts: "
                 + "   ".join(STRICHE[z] for z in CODE["ost"]) + ".")
        if k.auf_dem_tisch and ding in ("tisch", "papier"):
            tisch += f" Dazu {len(k.auf_dem_tisch)} von dir beschriebene(s) Blatt/Blätter."
        if wer == "ost":
            raeder = ("An der Tür sitzt ein eiserner Kasten mit vier kleinen Rädern nebeneinander. Auf jedem Rad sind die Ziffern "
                      "0 bis 9 eingeprägt.")
        else:
            raeder = ("An der Tür sitzt ein eiserner Kasten mit vier kleinen Rädern nebeneinander. Auf jedem Rad sind acht kleine "
                      "Bilder eingeprägt: " + ", ".join(BILDER) + ".")
        raeder += " Im Moment zeigen sie: " + " – ".join(k.raeder) + "."
        tuer = "Eine schwere Holztür mit Eisenbeschlägen. " + (
            "Sie steht offen; dahinter ein schmaler Treppenabsatz." if k.tuer_offen else raeder)
        texte = {
            "raum": self._raum(wer),
            "bett": "Ein schmales Holzbett mit einer rauen Wolldecke." + (" " + wand if wer == "ost" else ""),
            "tisch": tisch,
            "papier": f"Ein Stapel grobes Papier, kleine Blätter. Noch {k.papier} Blätter. Daneben ein Stück Zeichenkohle."
                      + (f" Dazu {len(k.auf_dem_tisch)} von dir beschriebene(s) Blatt/Blätter." if k.auf_dem_tisch else ""),
            "kohle": "Ein Stück Zeichenkohle. Es färbt schwarz ab.",
            "fenster": fenster,
            "schlitz": "Ein schmaler, waagerechter Schlitz in der Wand neben dem Tisch, kaum höher als ein Finger, aber so breit "
                       "wie eine Hand. Er führt schräg durch die dicke Mauer; hindurchsehen kann man nicht. Ein schwacher Luftzug "
                       "kommt hindurch.",
            "tuer": tuer,
            "schloss": tuer if not k.tuer_offen else "Der Kasten mit den vier Rädern an der offenen Tür. Er zeigt: " + " – ".join(k.raeder) + ".",
            "wand": wand,
            "boden": "Kalter Steinboden." + (f" Unter dem Schlitz liegen {len(k.am_boden)} Blätter." if k.am_boden else ""),
            "hocker": "Ein dreibeiniger Hocker aus Holz.",
            "hebel": "Hier ist kein Hebel.",
            "treppe": "Hier ist keine Treppe." if not k.tuer_offen else "Hinter der offenen Tür liegt ein Treppenabsatz.",
            "gitter": "Hier ist kein Gitter.",
        }
        if ding == "zettel":
            return self.lies(wer)
        return texte.get(ding) or texte["raum"]

    def _raum(self, wer: str) -> str:
        k = self.kammern[wer]
        if wer == "ost":
            text = ("Eine kleine, runde Kammer aus grauem Stein. Ein schmales Holzbett, darüber ist der Putz zerkratzt. "
                    "Ein kleiner Tisch mit Papier und einem Stück Zeichenkohle, ein Hocker. Ein schmales Fenster zum Meer. "
                    "In der Wand neben dem Tisch ein schmaler, waagerechter Schlitz. ")
        else:
            text = ("Eine kleine, runde Kammer aus grauem Stein. Ein schmales Holzbett. Ein kleiner Tisch mit zerkratzter Platte, "
                    "darauf Papier und ein Stück Zeichenkohle, ein Hocker. Ein schmales Fenster zum Wald. "
                    "In der Wand neben dem Tisch ein schmaler, waagerechter Schlitz. ")
        text += ("Die schwere Holztür steht offen." if k.tuer_offen
                 else "Eine schwere Holztür mit einem eisernen Kasten daran.")
        if k.am_boden:
            text += f" Auf dem Boden unter dem Schlitz liegen {len(k.am_boden)} Blätter." if len(k.am_boden) > 1 \
                else " Auf dem Boden unter dem Schlitz liegt ein Blatt."
        return text

    def _beschreibe_absatz(self, ding: str) -> str:
        if ding == "hebel":
            return "Ein langer eiserner Hebel, der schräg nach oben aus der Wand ragt. Am Ende ist er blank gegriffen."
        if ding in ("treppe", "gitter"):
            return "Eine enge Wendeltreppe aus Stein führt nach unten. Von unten kommt kühle Luft."
        if ding in ("tuer", "schloss", "raum"):
            return ("Ein enger Treppenabsatz aus Stein, erhellt von einer Fackel. Hinter dir die offene Tür deiner Kammer. "
                    "Aus der Wand ragt ein langer eiserner Hebel. Eine Wendeltreppe führt nach unten.")
        return "Kahle Steinwände, eine Fackel, ein Hebel, eine Treppe nach unten."

    def _beschreibe_unten(self, ding: str) -> str:
        if self.gitter_offen:
            return "Das Eisengitter ist hochgezogen. Draußen: Gras, Himmel, Wind."
        return ("Am Fuß der Treppe versperrt ein schweres Eisengitter den Ausgang. Dahinter siehst du Gras und Himmel und "
                "spürst den Wind. Das Gitter hat keine Klinke und kein Schloss; es steckt oben in einer Rinne in der Decke "
                "und lässt sich mit bloßen Händen keinen Zentimeter anheben.")

    # ------------------------------------------------------------------ Handlungen
    def fuehre_aus(self, wer: str, befehl: dict) -> str:
        """Führt einen gedeuteten Befehl aus. Liefert den Ergebnistext für den Handelnden."""
        p = self.leute[wer]
        k = self.kammern[wer]
        b = befehl.get("befehl")
        ding = befehl.get("ding") or "keins"
        if p.ort == "frei":
            return "Du bist draußen. Der Wind weht."

        if b == "untersuche":
            if ding in ("wand", "bett") and wer == "ost" and p.ort == "kammer":
                self._meilenstein(wer, "ritzung_gesehen")
            if ding == "tisch" and wer == "west" and p.ort == "kammer":
                self._meilenstein(wer, "ritzung_gesehen")
            if ding == "schlitz":
                self._meilenstein(wer, "schlitz_untersucht")
            return self.beschreibe(wer, ding if ding != "keins" else "raum")

        if b in ("lies", "schreibe", "schiebe") and p.ort == "absatz":
            p.ort = "kammer"   # ein Moment ist eine halbe Stunde: die paar Schritte zurück gehören dazu
            return "Du gehst zurück in deine Kammer. " + self.fuehre_aus(wer, befehl)

        if b == "lies":
            return self.lies(wer)

        if b == "gehe":
            return self._gehe(wer, befehl.get("ziel") or "keins")

        if b == "schreibe":
            if p.ort != "kammer":
                return "Hier hast du nichts zum Schreiben."
            text = " ".join(str(befehl.get("text") or "").split())
            if not text:
                return "Du nimmst die Kohle, aber es kommt kein Wort aufs Papier. Das Blatt bleibt leer. (Was genau willst du schreiben?)"
            if k.papier <= 0:
                return "Es ist kein leeres Blatt mehr da."
            k.papier -= 1
            voll = len(text) > ZETTEL_MAX
            text = text[:ZETTEL_MAX]
            k.auf_dem_tisch.append(asdict(Zettel(text, wer, self.tag, self.moment)))
            erg = "Du schreibst mit der Kohle auf ein Blatt: »" + text + "«." + (" (Das Blatt ist voll, mehr passt nicht darauf.)" if voll else "")
            if befehl.get("durch_schlitz"):
                erg += " " + self._schiebe(wer)
            else:
                erg += " Das Blatt liegt jetzt auf dem Tisch."
            return erg

        if b == "schiebe":
            if p.ort != "kammer":
                return "Hier ist kein Schlitz."
            return self._schiebe(wer)

        if b == "stelle_raeder":
            if p.ort != "kammer":
                return "Hier sind keine Räder."
            if k.tuer_offen:
                return "Die Tür steht schon offen. Du drehst ein wenig an den Rädern; nichts geschieht."
            neu = self.lies_einstellung(wer, befehl.get("raeder") or [], str(befehl.get("text") or ""))
            if not neu:
                return ("Du drehst ein wenig an den Rädern herum, ohne bestimmte Stellung. Sie zeigen: "
                        + " – ".join(k.raeder) + ".")
            k.raeder = neu
            self._meilenstein(wer, "raeder_gedreht")
            erg = "Du drehst die Räder, bis sie zeigen: " + " – ".join(neu) + "."
            if neu == CODE[wer]:
                k.entriegelt = True
                self._meilenstein(wer, "entriegelt")
                return erg + " Als das letzte Rad einrastet, klackt es laut im Inneren des Kastens."
            k.entriegelt = False
            return erg + " Nichts weiter geschieht."

        if b == "oeffne_tuer":
            if p.ort != "kammer":
                return "Hier ist keine verschlossene Tür."
            if k.tuer_offen:
                return "Die Tür steht bereits offen."
            if k.entriegelt:
                k.tuer_offen = True
                self._meilenstein(wer, "tuer_offen")
                return "Du drückst gegen die Tür. Sie schwingt knarrend auf. Dahinter liegt ein schmaler Treppenabsatz."
            return "Du drückst und ziehst an der Tür. Sie bewegt sich keinen Millimeter."

        if b == "ziehe_hebel":
            if (p.ort == "kammer" and k.tuer_offen) or p.ort == "unten":
                weg = "Du trittst auf den Treppenabsatz. " if p.ort == "kammer" else "Du steigst zum Absatz hinauf. "
                p.ort = "absatz"
                self._meilenstein(wer, "absatz")
                return weg + self.fuehre_aus(wer, befehl)
            if p.ort != "absatz":
                return "Hier ist nichts, woran du ziehen könntest." if p.ort == "kammer" else "Hier ist kein Hebel."
            self._meilenstein(wer, "hebel_gezogen")
            if self.gitter_offen:
                return "Der Hebel ist schon unten und rührt sich nicht mehr."
            self._hebel.add(wer)
            return "Du ziehst den Hebel mit aller Kraft herunter. Tief unten rasselt eine Kette, etwas hebt sich ächzend."

        if b == "klopfe":
            n = befehl.get("anzahl")
            n = max(1, min(int(n), 12)) if isinstance(n, (int, float)) or str(n).isdigit() else 3
            if p.ort == "kammer":
                self._gehoert[NACHBAR[wer]].append(f"Aus der Wand neben dem Schlitz kommt ein dumpfes Klopfen: {n} Mal.")
                return f"Du klopfst {n} Mal gegen die Wand. Der Stein ist dick."
            return f"Du klopfst {n} Mal gegen den Stein. Es klingt dumpf."

        if b == "rufe":
            return "Deine Stimme prallt von den dicken Mauern ab. Keine Antwort."

        if b == "warte":
            return "Du wartest. Die Zeit vergeht."

        return "Nichts Bemerkenswertes geschieht."

    def _schiebe(self, wer: str) -> str:
        k = self.kammern[wer]
        if not k.auf_dem_tisch:
            return "Du hast kein beschriebenes Blatt. Ein leeres schiebst du nicht."
        andere = self.kammern[NACHBAR[wer]]
        anzahl = len(k.auf_dem_tisch)
        for z in k.auf_dem_tisch:
            andere.am_boden.append(z)
            self.post.append({"von": wer, "text": z["text"], "geschrieben": [z["tag"], z["moment"]],
                              "tag": self.tag, "moment": self.moment})
        k.auf_dem_tisch = []
        k.gesendet += anzahl
        self._meilenstein(wer, "zettel_geschickt")
        self._gehoert[NACHBAR[wer]].append("Durch den Schlitz in der Wand rutscht raschelnd " +
                                           ("ein gefaltetes Blatt" if anzahl == 1 else f"{anzahl} Blätter") +
                                           " und fällt auf den Boden.")
        return ("Du schiebst das Blatt in den Schlitz. Es rutscht hinein und ist verschwunden."
                if anzahl == 1 else f"Du schiebst die {anzahl} Blätter in den Schlitz. Sie rutschen hinein und sind verschwunden.")

    def lies(self, wer: str) -> str:
        p = self.leute[wer]
        k = self.kammern[wer]
        if p.ort != "kammer":
            return "Hier gibt es nichts zu lesen."
        if not k.am_boden:
            if k.auf_dem_tisch:
                return "Auf dem Tisch liegt nur, was du selbst geschrieben hast: " + " / ".join(f"»{z['text']}«" for z in k.auf_dem_tisch)
            return "Hier liegt nichts Beschriebenes."
        ungelesen = [z for z in k.am_boden if not z["gelesen"]]
        zeigen = ungelesen or k.am_boden[-5:]
        for z in zeigen:
            z["gelesen"] = True
        self._meilenstein(wer, "zettel_gelesen")
        kopf = ("Du hebst das Blatt vom Boden auf. In fremder Handschrift steht darauf:" if len(zeigen) == 1
                else f"Du hebst {len(zeigen)} Blätter vom Boden auf. In fremder Handschrift steht darauf:")
        if not ungelesen:
            kopf = "Du liest noch einmal die " + (f"letzten {len(zeigen)} " if len(k.am_boden) > len(zeigen) else "") + "Blätter vom Boden:"
        return kopf + "\n" + "\n".join(f"– »{z['text']}«" for z in zeigen)

    def _gehe(self, wer: str, ziel: str) -> str:
        p = self.leute[wer]
        k = self.kammern[wer]
        if ziel == "keins":
            ziel = {"kammer": "absatz", "absatz": "unten", "unten": "hinaus"}[p.ort]
        if p.ort == "kammer":
            if ziel in ("absatz", "unten", "hinaus"):
                if not k.tuer_offen:
                    return "Die Tür ist zu. Du kommst nicht hinaus."
                p.ort = "absatz"
                self._meilenstein(wer, "absatz")
                return ("Du trittst durch die Tür auf einen engen Treppenabsatz. Eine Fackel brennt. Aus der Wand ragt "
                        "ein langer eiserner Hebel, und eine Wendeltreppe führt nach unten.")
            return "Du gehst ein paar Schritte durch die Kammer. Weit kommst du nicht."
        if p.ort == "absatz":
            if ziel == "kammer":
                p.ort = "kammer"
                return "Du gehst zurück in deine Kammer."
            if ziel in ("unten", "hinaus"):
                p.ort = "unten"
                self._meilenstein(wer, "unten")
                return "Du steigst die Wendeltreppe hinunter. " + self._beschreibe_unten("gitter")
            return "Du stehst auf dem Absatz."
        if p.ort == "unten":
            if ziel == "hinaus":
                if self.gitter_offen:
                    p.ort = "frei"
                    self._meilenstein(wer, "frei")
                    return "Du trittst unter dem Gitter hindurch ins Freie. Wind, Gras, weiter Himmel. Du bist draußen."
                return "Das Gitter versperrt den Weg."
            if ziel in ("absatz", "kammer"):
                p.ort = "absatz" if ziel == "absatz" else "kammer"
                return "Du steigst die Wendeltreppe wieder hinauf" + (" und gehst in deine Kammer." if ziel == "kammer" else " zum Absatz.")
            return "Du stehst unten am Gitter."
        return "Du bist schon draußen."

    # ------------------------------------------------------------------ Räder lesen
    def lies_einstellung(self, wer: str, raeder: list, text: str = "") -> list[str] | None:
        """Macht aus der Angabe des Agenten vier gültige Radstellungen (oder None)."""
        roh = [str(r) for r in raeder if str(r).strip()] if raeder else []
        if wer == "ost":
            ziffern = re.findall(r"\d", " ".join(roh) or text)
            return ziffern[:4] if len(ziffern) >= 4 else None
        worte = []
        quelle = " ".join(roh) if roh else text
        for wort in re.findall(r"[\wäöüÄÖÜß]+", quelle):
            n = _norm(wort)
            n = {"baume": "baum", "vogeln": "vogel", "monden": "mond"}.get(n, n)
            if n in BILD_FORMEN:
                worte.append(BILD_FORMEN[n])
        return worte[:4] if len(worte) >= 4 else None


# --------------------------------------------------------------------------
# Schlagwort-Deuter (ohne API, für Tests und Zufallsläufe)
# --------------------------------------------------------------------------

DING_WOERTER = [
    ("zettel", ["zettel", "blatter", "nachricht", "brief", "note", "blatt vom boden"]),
    ("schlitz", ["schlitz", "spalt", "slot", "offnung"]),
    ("schloss", ["schloss", "kasten", "rad", "rader", "lock", "dial"]),
    ("tuer", ["tur", "door"]),
    ("hebel", ["hebel", "lever"]),
    ("gitter", ["gitter", "gate", "tor"]),
    ("treppe", ["treppe", "stairs", "stufen"]),
    ("fenster", ["fenster", "window"]),
    ("tisch", ["tisch", "tischplatte", "table"]),
    ("papier", ["papier", "paper"]),
    ("kohle", ["kohle", "charcoal"]),
    ("bett", ["bett", "bed", "decke"]),
    ("wand", ["wand", "putz", "ritz", "wall", "mauer"]),
    ("boden", ["boden", "floor"]),
    ("hocker", ["hocker", "stuhl", "stool"]),
]


def schlagwort_befehl(aktion: str) -> dict:
    n = _norm(aktion)
    zitat = re.search(r"[»\"„“']([^»«\"„“”']+)[«\"“”']", aktion)
    text = zitat.group(1).strip() if zitat else ""
    ding = next((d for d, ws in DING_WOERTER if any(w in n for w in ws)), "keins")
    b = {"befehl": "sonstiges", "ding": ding, "ziel": "keins", "text": text, "durch_schlitz": False, "raeder": [], "anzahl": 0}
    if re.search(r"\b(schreib|notier|write)", n):
        b.update(befehl="schreibe", durch_schlitz=bool(re.search(r"schlitz|schieb|slot", n)))
    elif re.search(r"\b(schieb|steck|push|slide)", n):
        b["befehl"] = "schiebe"
    elif re.search(r"\b(lies|lese|read)", n):
        b["befehl"] = "lies"
    elif re.search(r"\b(stell|dreh|turn|set)", n) and ding in ("schloss", "keins"):
        b.update(befehl="stelle_raeder", raeder=re.findall(r"\d|[A-Za-zÄÖÜäöüß]+", text or aktion))
    elif re.search(r"\b(zieh|pull|drueck|druck)", n) and ding == "hebel":
        b["befehl"] = "ziehe_hebel"
    elif re.search(r"\b(offn|open|drueck|druck)", n) and ding in ("tuer", "keins"):
        b["befehl"] = "oeffne_tuer"
    elif re.search(r"\b(klopf|knock)", n):
        b["befehl"] = "klopfe"
        m = re.search(r"(\d+)", n)
        b["anzahl"] = int(m.group(1)) if m else 3
    elif re.search(r"\b(ruf|schrei|shout|call)", n):
        b["befehl"] = "rufe"
    elif re.search(r"\b(geh|steig|tritt|lauf|walk|go|klett)", n):
        b["befehl"] = "gehe"
        if re.search(r"hinaus|raus|freie|draussen|outside|unter dem gitter", n):
            b["ziel"] = "hinaus"
        elif re.search(r"hinunter|runter|hinab|down|unten", n):
            b["ziel"] = "unten"
        elif re.search(r"zuruck in die kammer|kammer|zimmer|room", n):
            b["ziel"] = "kammer"
        elif re.search(r"absatz|hinauf|hoch|tur", n):
            b["ziel"] = "absatz"
    elif re.search(r"\b(untersuch|betracht|schau|sieh|seh|blick|look|examin|tast|umseh)", n):
        b["befehl"] = "untersuche"
        if ding == "keins":
            b["ding"] = "raum"
    elif re.search(r"\b(wart|ruh|schlaf|sitz|wait)", n):
        b["befehl"] = "warte"
    return b
