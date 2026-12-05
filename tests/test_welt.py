import unittest

from agenten_insel.aktionen import verstehe
from agenten_insel.welt import BERG_ZENTRUM, GIPFEL_HOEHE, Gegenstand, Insel


class ParserTest(unittest.TestCase):
    def test_verben(self):
        faelle = {
            "Ich hebe den Stein #3 auf": ("aufheben", None, 3),
            "springe nach Norden": ("springen", "Norden", None),
            "jump east": ("springen", "Osten", None),
            "Ich werfe ihn nach Süden": ("werfen", "Süden", None),
            "lege den Stein im Westen ab": ("ablegen", "Westen", None),
            "pick up stone 2": ("aufheben", None, 2),
            "gehe nach Osten": ("gehen", "Osten", None),
            "nach Norden": ("gehen", "Norden", None),
            "untersuche Stein #1": ("untersuchen", None, 1),
            "schüttle die Palme": ("schuetteln", None, None),
            "tanze im Kreis": (None, None, None),
            "Ich packe den Stamm der Palme im Norden mit beiden Armen und schüttle kräftig.": ("schuetteln", "Norden", None),
            "Ich gehe nach Norden zum Stamm der Palme und rüttle daran, damit die Nüsse herunterfallen.": ("schuetteln", "Norden", None),
            "Ich gehe nach Osten, um den Stein #1 zu untersuchen.": ("gehen", "Osten", 1),
            "Ich hebe Stein #2 auf und werfe ihn nach Süden.": ("aufheben", "Süden", 2),
            "Ich blicke aufs Meer im Süden.": ("untersuchen", "Süden", None),
        }
        for text, (verb, richtung, ziel) in faelle.items():
            b = verstehe(text)
            self.assertEqual((b.verb, b.richtung, b.ziel_id), (verb, richtung, ziel), text)


class WeltTest(unittest.TestCase):
    def setUp(self):
        self.i = Insel(7)

    def tu(self, text):
        return self.i.handeln(verstehe(text))

    def test_stufe_nur_springend(self):
        i = self.i
        i.agent.x, i.agent.y = 7, 8  # Ebene 0, östlich beginnt der Berg (Höhe 1)
        self.assertEqual(i.oberkante(8, 8), 1)
        self.tu("gehe nach Osten")
        self.assertEqual((i.agent.x, i.z), (7, 0))
        self.tu("springe nach Osten")
        self.assertEqual((i.agent.x, i.z), (8, 1))
        self.assertIn("stufe_hochgesprungen", i.entdeckt)

    def test_werfen_zerbricht(self):
        i = self.i
        i.agent.x, i.agent.y = 5, 14  # Stein #1 liegt östlich auf (6, 14)
        self.tu("hebe Stein #1 auf")
        self.assertEqual(i.agent.hand.groesse, "groß")
        # Mit dem großen Stein kann man nicht springen
        self.tu("springe nach Norden")
        self.assertEqual((i.agent.x, i.agent.y), (5, 14))
        erg = self.tu("wirf ihn nach Norden")
        self.assertIsNone(i.agent.hand)
        mittlere = [g for st in i.gegenstaende.values() for g in st if g.groesse == "mittel"]
        self.assertEqual(len(mittlere), 3, erg.text)
        self.assertIn("zerbrochen", i.entdeckt)

    def test_gipfel_nur_mit_stein(self):
        i = self.i
        bx, by = BERG_ZENTRUM
        i.agent.x, i.agent.y = bx - 1, by + 1  # Plateau, Höhe 5
        self.assertEqual(i.z, 5)
        i.agent.x, i.agent.y = bx - 1, by  # direkt westlich des Gipfels
        self.tu("springe nach Osten")
        self.assertNotEqual((i.agent.x, i.agent.y), BERG_ZENTRUM)
        i.agent.x, i.agent.y = bx - 1, by + 1
        i.agent.hand = Gegenstand(99, "stein", "mittel")
        self.tu("lege den Stein nach Norden ab")
        self.assertEqual(i.oberkante(bx - 1, by), 6)
        self.tu("springe nach Norden")
        self.assertEqual(i.z, 6)
        erg = self.tu("springe nach Osten")
        self.assertEqual((i.agent.x, i.agent.y, i.z), (bx, by, GIPFEL_HOEHE), erg.text)
        self.assertIn("gipfel", i.entdeckt)
        erg = self.tu("läute die Glocke")
        self.assertEqual(erg.geraeusche, ["glocke"])

    def test_bockspringen_mit_grossem_stein(self):
        """Zweiter Lösungsweg: großen Stein Stufe für Stufe vorauslegen."""
        i = self.i
        i.agent.x, i.agent.y = 7, 8
        i.agent.hand = Gegenstand(98, "stein", "groß")
        for befehl in [
            "lege den Stein nach Osten ab",   # auf (8,8) -> Höhe 2
            "gehe nach Süden", "springe nach Osten",  # (8,9), Höhe 1
            "hebe den Stein im Norden auf",
            "lege den Stein nach Osten ab",   # auf (9,9) -> Höhe 3
            "springe nach Norden", "springe nach Osten",  # (9,8), Höhe 2
            "hebe den Stein im Süden auf",
        ]:
            erg = self.tu(befehl)
        self.assertEqual((i.agent.x, i.agent.y, i.z), (9, 8, 2), erg.text)
        self.assertEqual(i.agent.hand.id, 98)

    def test_kokosnuss(self):
        i = self.i
        px, py = next(iter(i.palmen))
        i.agent.x, i.agent.y = px, py + 1
        if i.ist_wasser(px, py + 1):
            i.agent.x, i.agent.y = px, py - 1
        self.tu("schüttle die Palme")
        nuss = [g for st in i.gegenstaende.values() for g in st if g.art == "kokosnuss"]
        self.assertEqual(len(nuss), 1)

    def test_kokosnuss_an_stein_knacken(self):
        i = self.i
        i.agent.x, i.agent.y = 5, 14  # Stein #1 liegt östlich
        i.agent.hand = Gegenstand(97, "kokosnuss")
        self.assertIn("steinhart", self.tu("Ich öffne die Kokosnuss und trinke").text)
        self.tu("Ich schlage Kokosnuss #97 gegen Stein #1, um die Schale zu knacken.")
        self.assertTrue(i.agent.hand.offen)
        self.assertIn("Köstlich", self.tu("Ich trinke die Milch").text)

    def test_hinsetzen_ist_ausruhen(self):
        self.assertEqual(verstehe("Ich setze mich in den Schatten der Palme.").verb, "warten")

    def test_neuer_tag(self):
        i = self.i
        i.agent.x, i.agent.y = 5, 14
        self.tu("hebe Stein #1 auf")
        i.neuer_tag()
        self.assertIsNone(i.agent.hand)
        self.assertEqual(i.stapel(5, 14)[0].id, 1)


if __name__ == "__main__":
    unittest.main()


def test_parser_vorsilben_und_notizen():
    from agenten_insel.aktionen import verstehe
    assert verstehe("Ich versuche, die Felsstufe nach Norden zu ersteigen.").verb == "klettern"
    assert verstehe("Ich ziehe mich hoch und versuche hinaufzuklettern.").verb == "klettern"
    assert verstehe("Ich schreibe eine Notiz ins Notizbuch.").verb == "warten"
    assert verstehe("Ich bleibe hier und schüttle die Palme").verb == "schuetteln"
