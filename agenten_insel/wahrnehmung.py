"""Was ein Agent von der Welt mitbekommt – als Text.

Die Beschreibungen sind bewusst rein sinnlich: Wie sieht etwas aus, wie hoch
ist es, wo liegt es. Nie wird erwähnt, was man damit tun kann.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .welt import GIPFEL_HOEHE, GROESSE, RICHTUNGEN, BERG_ZENTRUM, Gegenstand

if TYPE_CHECKING:
    from .welt import Insel

BODEN = {"sand": "Sand", "gras": "Gras", "fels": "Fels", "wasser": "Wasser"}

STEIN_AUSSEHEN = {
    "groß": "ein großer, kantiger Steinblock aus grauem Granit, etwa kniehoch und breit wie eine Truhe",
    "mittel": "ein kantiger Steinblock aus grauem Granit, etwa so groß wie ein Hocker",
    "klein": "ein faustgroßer, scharfkantiger Granitbrocken",
}


def beschreibe_gegenstand(g: Gegenstand, in_hand: bool = False) -> str:
    if g.art == "stein":
        text = f"{g.name}: {STEIN_AUSSEHEN[g.groesse]}."
        if g.groesse in ("groß", "mittel"):
            text += " Die Oberseite ist flach."
        if g.groesse == "mittel":
            text += " An den Kanten sieht man frische Bruchstellen."
    else:
        if g.offen:
            text = f"{g.name}: eine aufgeplatzte Kokosnuss. Innen schimmert weißes Fruchtfleisch, es riecht süß."
        else:
            text = f"{g.name}: eine dicke, haarige braune Nuss mit harter Schale. Innen gluckert etwas."
    if in_hand:
        text = "In deinen Händen: " + text
    return text


def _hoehe_relativ(d: int) -> str:
    if d == 0:
        return "gleiche Höhe wie du"
    n = abs(d)
    stufen = "eine Stufe" if n == 1 else f"{n} Stufen"
    return f"{stufen} {'höher' if d > 0 else 'tiefer'} als du"


def beschreibe_feld(insel: "Insel", x: int, y: int, richtung: str | None) -> str:
    wo = f"Im {richtung}" if richtung else "Hier"
    if insel.ist_wasser(x, y):
        return f"{wo}: Wasser."
    teile = [f"{wo}: {BODEN[insel.typ[y][x]]}"]
    if (x, y) in insel.palmen:
        teile.append("eine Palme steht dort" + (", in ihrer Krone hängen Nüsse" if insel.palmen[(x, y)] else ""))
    if richtung:
        teile.append(_hoehe_relativ(insel.oberkante(x, y) - insel.z))
    st = insel.stapel(x, y)
    if st:
        if richtung is None:
            teile.append("unter deinen Füßen: " + ", ".join(g.name for g in st))
        elif len(st) == 1:
            teile.append(f"dort liegt {st[0].name}")
        else:
            teile.append("dort liegen übereinander (unten→oben): " + ", ".join(g.name for g in st))
    if (x, y) == insel.glocke:
        teile.append("dort hängt eine alte Bronzeglocke an einem Gestell aus Treibholz")
    return ", ".join(teile) + "."


def sichtweite(insel: "Insel") -> int:
    return 4 + max(0, insel.z)


def karte(insel: "Insel") -> str:
    """Kleine Karte des sichtbaren Umkreises. Jede Zelle: Höhe + Zeichen."""
    a = insel.agent
    r = sichtweite(insel)
    x0, x1 = max(0, a.x - r), min(GROESSE - 1, a.x + r)
    y0, y1 = max(0, a.y - r), min(GROESSE - 1, a.y + r)
    zeilen = ["     " + "".join(f"{x:>2} " for x in range(x0, x1 + 1))]
    for y in range(y0, y1 + 1):
        z = f"{y:>3}  "
        for x in range(x0, x1 + 1):
            if abs(x - a.x) + abs(y - a.y) > r + 1:
                z += " ? "
                continue
            if insel.ist_wasser(x, y):
                z += " ~ "
                continue
            h = insel.oberkante(x, y)
            zeichen = " "
            st = insel.stapel(x, y)
            if (x, y) == (a.x, a.y):
                zeichen = "@"
            elif (x, y) in insel.palmen:
                zeichen = "P"
            elif (x, y) == insel.glocke:
                zeichen = "B"
            elif st:
                zeichen = "N" if st[-1].art == "kokosnuss" else {"groß": "G", "mittel": "M", "klein": "K"}[st[-1].groesse]
            z += f"{h:>2}{zeichen}"
        zeilen.append(z)
    return "\n".join(zeilen)


TAGESZEITEN = ["früher Morgen", "Vormittag", "Mittag", "Nachmittag", "Abend"]


def tageszeit(schritt: int, gesamt: int) -> str:
    i = min(len(TAGESZEITEN) - 1, int(schritt / max(1, gesamt) * len(TAGESZEITEN)))
    return TAGESZEITEN[i]


def wahrnehmung(insel: "Insel", tag: int, schritt: int, gesamt: int, geraeusche: list[str] | None = None) -> str:
    a = insel.agent
    z = insel.z
    zeilen = [f"Tag {tag}, {tageszeit(schritt, gesamt)}. Noch {gesamt - schritt} Momente bis Sonnenuntergang."]
    unter = insel.hoehe[a.y][a.x]
    lage = f"Du stehst bei ({a.x}, {a.y}) auf {BODEN[insel.typ[a.y][a.x]]}, Höhe {z}."
    if z > unter:
        lage += " Unter deinen Füßen liegen Steine."
    zeilen.append(lage)
    zeilen.append(f"Du blickst nach {a.blick}.")
    zeilen.append("In deinen Händen: " + (a.hand.name if a.hand else "nichts") + ".")
    zeilen.append("")
    zeilen.append("Direkt um dich herum:")
    for r, (dx, dy) in RICHTUNGEN.items():
        zeilen.append("- " + beschreibe_feld(insel, a.x + dx, a.y + dy, r))
    hier = insel.stapel(a.x, a.y)
    if hier and any(g.hoehe == 0 for g in hier):
        zeilen.append("- Zu deinen Füßen: " + ", ".join(g.name for g in hier if g.hoehe == 0) + ".")

    # Weiter entfernte Dinge
    rw = sichtweite(insel)
    ferne = []
    for (x, y), st in sorted(insel.gegenstaende.items()):
        d = abs(x - a.x) + abs(y - a.y)
        if 1 < d <= rw:
            namen = ", ".join(g.name for g in st)
            ferne.append(f"- bei ({x}, {y}), Oberkante Höhe {insel.oberkante(x, y)}: {namen}")
    for (x, y), traegt in sorted(insel.palmen.items()):
        d = abs(x - a.x) + abs(y - a.y)
        if 1 < d <= rw:
            ferne.append(f"- bei ({x}, {y}): eine Palme")
    if ferne:
        zeilen.append("")
        zeilen.append(f"In der Umgebung siehst du (Sichtweite {rw}):")
        zeilen.extend(ferne)

    bx, by = BERG_ZENTRUM
    zeilen.append("")
    if (a.x, a.y) == (bx, by):
        zeilen.append(
            "Du stehst auf der höchsten Spitze der Insel. Neben dir hängt eine alte Bronzeglocke an einem Gestell aus Treibholz. "
            "Du überblickst die ganze Insel. Weit draußen auf dem Meer erkennst du am Horizont drei weitere Inseln, "
            "jede mit einem gestuften Berg wie diesem.")
    else:
        zeilen.append(f"Über der Insel ragt ein gestufter Felsberg auf. Seine Spitze liegt bei ({bx}, {by}), Höhe {GIPFEL_HOEHE}."
                      + (" Oben glänzt etwas Metallisches." if z >= 3 else ""))

    zeilen.append("")
    zeilen.append("Karte deiner Umgebung (Zahl = Höhe der Oberfläche; @ du, ~ Wasser, P Palme, B Glänzendes, "
                  "G/M/K Stein groß/mittel/klein, N Nuss, ? nicht zu sehen; x nach Osten, y nach Süden):")
    zeilen.append(karte(insel))

    for g in geraeusche or []:
        if g == "glocke":
            zeilen.append("")
            zeilen.append("Aus weiter Ferne, irgendwo über dem Meer, hörst du einen tiefen Glockenschlag.")
    return "\n".join(zeilen)
