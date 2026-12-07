import json
import tempfile
import unittest
from pathlib import Path

from agenten_insel.modelle import Gespraech
from turm_frage import simulation as sim


class Fest(Gespraech):
    """Antwortet der Reihe nach mit festen JSON-Objekten."""
    antworten: list = []

    def __init__(self, system, cfg):
        super().__init__(system)
        self.texte = []

    def sende(self, text):
        Fest.gesehen.append(text)
        return json.dumps(Fest.antworten.pop(0), ensure_ascii=False)


class TestFrage(unittest.TestCase):
    def setUp(self):
        self.alt = sim.gespraech
        sim.gespraech = lambda s, c: Fest(s, c)
        Fest.gesehen = []

    def tearDown(self):
        sim.gespraech = self.alt

    def config(self):
        return {"frage": {"text": "Wie?"}, "agent": [{"name": "A", "anbieter": "x"}, {"name": "B", "anbieter": "y"}]}

    def test_fertig_wenn_beide_einverstanden(self):
        Fest.antworten = [
            {"notiz": "n1", "zettel": "Mein Entwurf", "manuskript": "Axiome: ...", "einverstanden": False},
            {"notiz": "n2", "zettel": "Ergänzt", "manuskript": "Axiome: ... und mehr", "einverstanden": True},
            {"notiz": "n3", "zettel": "Gut so", "manuskript": None, "einverstanden": True},
            {"notiz": "nie", "zettel": "", "manuskript": None, "einverstanden": True},
        ]
        with tempfile.TemporaryDirectory() as d:
            r = sim.Gespraechsrunde(Path(d) / "p", self.config())
            r.lebe(10)
            self.assertTrue(r.meta["fertig"])
            self.assertEqual(len(r.zuege), 3)
            self.assertEqual(r.manuskript, "Axiome: ... und mehr")
            # A sieht im dritten Zug sein Notizbuch, B's Zettel und das Einverständnis
            self.assertIn("n1", Fest.gesehen[2])
            self.assertNotIn("n2", Fest.gesehen[2])
            self.assertIn("»Ergänzt«", Fest.gesehen[2])
            self.assertIn("einverstanden", Fest.gesehen[2])

    def test_aenderung_nach_einverstaendnis_beendet_nicht(self):
        Fest.antworten = [
            {"notiz": "", "zettel": "x", "manuskript": "eins", "einverstanden": True},
            {"notiz": "", "zettel": "y", "manuskript": "zwei", "einverstanden": True},
        ]
        with tempfile.TemporaryDirectory() as d:
            r = sim.Gespraechsrunde(Path(d) / "p", self.config())
            r.lebe(2)
            self.assertFalse(r.meta["fertig"])
            r2 = sim.Gespraechsrunde(Path(d) / "p", self.config())
            self.assertEqual(r2.manuskript, "zwei")

    def test_zufall_laeuft(self):
        sim.gespraech = self.alt
        cfg = {"frage": {"text": "Wie?"}, "agent": [{"name": "A", "anbieter": "zufall"}, {"name": "B", "anbieter": "zufall"}]}
        with tempfile.TemporaryDirectory() as d:
            r = sim.Gespraechsrunde(Path(d) / "p", cfg)
            r.lebe(6)
            self.assertGreaterEqual(len(r.zuege), 1)


if __name__ == "__main__":
    unittest.main()
