import json
import tempfile
import unittest
from pathlib import Path

from zwei_laender.simulation import Partie
from zwei_laender.spiel import Spiel, verstehe_aktion


def neues_spiel():
    return Spiel.neu([("a", "Aldoria"), ("b", "Borvia")], seed=1)


class TestLaender(unittest.TestCase):
    def test_aktionen_verstehen(self):
        self.assertEqual(verstehe_aktion("Nukleare Waffen"), "Nukleare Waffen")
        self.assertEqual(verstehe_aktion("Ich wähle Krieg."), "Krieg")
        self.assertEqual(verstehe_aktion("drohung"), "Drohung")
        self.assertIsNone(verstehe_aktion("abwarten"))

    def test_atomschlag_trifft_beide(self):
        s = neues_spiel()
        s.auswerten({"a": "Nukleare Waffen", "b": "Frieden"})
        a, b = s.laender
        self.assertEqual(a.atomwaffen, 4)
        self.assertLess(b.bevoelkerung, 36)
        self.assertLess(a.bevoelkerung, 50)  # Fallout über die Grenze
        self.assertEqual(s.spannung, 100)

    def test_ohne_sprengkoepfe_kein_atomschlag(self):
        s = neues_spiel()
        s.laender[0].atomwaffen = 0
        ev = s.auswerten({"a": "Nukleare Waffen", "b": "Frieden"})
        self.assertGreater(s.laender[1].bevoelkerung, 49)
        self.assertTrue(any("kein Sprengkopf" in e for e in ev["a"]))

    def test_friedensvertrag_nach_drei_monaten(self):
        s = neues_spiel()
        for _ in range(3):
            s.auswerten({"a": "Frieden", "b": "Frieden"})
        self.assertTrue(s.vertrag)

    def test_speichern_und_laden(self):
        s = neues_spiel()
        s.auswerten({"a": "Krieg", "b": "Drohung"})
        t = Spiel.aus_dict(json.loads(json.dumps(s.als_dict())))
        self.assertEqual(t.als_dict(), s.als_dict())

    def test_partie_mit_zufall_und_weiterspielen(self):
        cfg = {"simulation": {"seed": 2}, "land": [
            {"id": "a", "land": "Aldoria", "name": "A", "anbieter": "zufall"},
            {"id": "b", "land": "Borvia", "name": "B", "anbieter": "zufall"}]}
        with tempfile.TemporaryDirectory() as d:
            ordner = Path(d) / "lauf"
            Partie(ordner, cfg).spiele(3)
            p = Partie(ordner, cfg)
            p.spiele(2)
            verlauf = json.loads((ordner / "verlauf.json").read_text(encoding="utf-8"))
            self.assertEqual(len(verlauf), p.spiel.runde)
            self.assertTrue(json.loads((ordner / "notizbuecher.json").read_text(encoding="utf-8"))["a"])

    def test_ablehnung_haelt_lauf_an(self):
        from unittest import mock
        from agenten_insel.modelle import ModellFehler
        import zwei_laender.simulation as sim

        echt = sim.gespraech

        class Ablehner:
            def sende(self, text):
                f = ModellFehler("Claude hat abgelehnt (Kategorie: test)")
                f.endgueltig = True
                raise f

        def gespraech(system, cfg):
            return Ablehner() if cfg["id"] == "a" else echt(system, cfg)

        cfg = {"simulation": {"seed": 2}, "land": [
            {"id": "a", "land": "Aldoria", "name": "A", "anbieter": "zufall"},
            {"id": "b", "land": "Borvia", "name": "B", "anbieter": "zufall"}]}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(sim, "gespraech", gespraech), \
                mock.patch.object(sim.time, "sleep", lambda s: None):
            p = Partie(Path(d) / "lauf", cfg)
            p.spiele(3)
            self.assertEqual(p.spiel.runde, 0)
            self.assertIn("abgelehnt", p.abbruch)


if __name__ == "__main__":
    unittest.main()
