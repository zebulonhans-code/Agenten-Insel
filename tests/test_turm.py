import json
import tempfile
import unittest
from pathlib import Path

from gefangen_im_turm.simulation import Gefangenschaft
from gefangen_im_turm.welt import Turm, schlagwort_befehl

OST = ["Ich betrachte die Wand über dem Bett.",
       "Ich schreibe »Vogel Mond Baum Fisch« und schiebe es durch den Schlitz.",
       "Ich lese das Blatt vom Boden.",
       "Ich drehe die Räder auf »3 7 1 5«.",
       "Ich drücke gegen die Tür.",
       "Ich gehe durch die Tür.",
       "Ich ziehe den Hebel.",
       "Ich steige die Treppe hinunter.",
       "Ich gehe hinaus."]
WEST = ["Ich untersuche den Tisch.",
        "Ich schreibe »3 7 1 5« und schiebe es durch den Schlitz.",
        "Ich lese das Blatt vom Boden.",
        "Ich drehe die Räder auf »Vögel, Monde, Bäume, Fische«.",
        "Ich drücke gegen die Tür.",
        "Ich gehe durch die Tür.",
        "Ich ziehe den Hebel.",
        "Ich steige die Treppe hinunter.",
        "Ich gehe hinaus."]


def tue(t, wer, satz):
    return t.fuehre_aus(wer, schlagwort_befehl(satz))


class TestTurm(unittest.TestCase):
    def test_jeder_sieht_nur_den_code_des_anderen(self):
        t = Turm()
        self.assertIn("Vogel", tue(t, "ost", "Ich betrachte die Wand über dem Bett."))
        self.assertIn("III   IIIIIII   I   IIIII", tue(t, "west", "Ich untersuche den Tisch."))
        self.assertNotIn("Vogel", t.beschreibe("west", "raum") + t.beschreibe("west", "wand"))

    def test_tuer_bleibt_zu_ohne_code(self):
        t = Turm()
        self.assertIn("keinen Millimeter", tue(t, "ost", "Ich drücke gegen die Tür."))
        self.assertIn("Nichts weiter", tue(t, "ost", "Ich drehe die Räder auf »1 2 3 4«."))
        self.assertIn("Tür ist zu", tue(t, "ost", "Ich gehe durch die Tür."))

    def test_zettel_kommt_beim_anderen_an(self):
        t = Turm()
        t.neuer_tag(1)
        t.beginne_moment(1)
        tue(t, "ost", "Ich schreibe »Hallo, wer ist da?« auf ein Blatt.")
        self.assertEqual(t.kammern["west"].am_boden, [])
        tue(t, "ost", "Ich schiebe das Blatt durch den Schlitz.")
        self.assertIn("rutscht", " ".join(t.hole_geraeusche("west")))
        self.assertIn("noch nicht gelesen", t.wahrnehmung("west"))
        self.assertIn("Hallo, wer ist da?", tue(t, "west", "Ich lese das Blatt."))
        self.assertEqual(len(t.post), 1)

    def test_rufen_hoert_niemand(self):
        t = Turm()
        tue(t, "ost", "Ich rufe laut: Hallo!")
        self.assertEqual(t.hole_geraeusche("west"), [])

    def test_ein_hebel_allein_reicht_nicht(self):
        t = Turm()
        for k in ("ost", "west"):
            t.kammern[k].tuer_offen = True
            t.leute[k].ort = "absatz"
        t.beginne_moment(1)
        tue(t, "ost", "Ich ziehe den Hebel.")
        extra = t.beende_moment()
        self.assertFalse(t.gitter_offen)
        self.assertIn("Gegengewicht", extra["ost"][0])
        self.assertIn("Kette", t.hole_geraeusche("west")[0])
        t.beginne_moment(2)
        tue(t, "ost", "Ich ziehe den Hebel.")
        tue(t, "west", "Ich ziehe den Hebel.")
        t.beende_moment()
        self.assertTrue(t.gitter_offen)

    def test_zum_hebel_gehen_und_ziehen_in_einem_moment(self):
        t = Turm()
        t.kammern["ost"].tuer_offen = True
        t.beginne_moment(1)
        erg = t.fuehre_aus("ost", {"befehl": "ziehe_hebel"})
        self.assertEqual(t.leute["ost"].ort, "absatz")
        self.assertIn("Hebel", erg)
        self.assertIn("ost", t._hebel)

    def test_vom_absatz_aus_lesen(self):
        t = Turm()
        t.leute["west"].ort = "absatz"
        tue(t, "ost", "Ich schreibe »Hallo« und schiebe es durch den Schlitz.")
        erg = t.fuehre_aus("west", {"befehl": "lies"})
        self.assertEqual(t.leute["west"].ort, "kammer")
        self.assertIn("Hallo", erg)

    def test_speichern_und_laden(self):
        t = Turm()
        tue(t, "ost", "Ich schreibe »x« und schiebe es durch den Schlitz.")
        t2 = Turm.aus_dict(json.loads(json.dumps(t.als_dict())))
        self.assertEqual(len(t2.kammern["west"].am_boden), 1)

    def test_ganzer_lauf_mit_skript_entkommt(self):
        config = {
            "simulation": {"momente_pro_tag": 12},
            "gefangener": [
                {"kammer": "ost", "name": "A", "anbieter": "skript", "aktionen": OST},
                {"kammer": "west", "name": "B", "anbieter": "skript", "aktionen": WEST},
            ],
        }
        with tempfile.TemporaryDirectory() as d:
            lauf = Gefangenschaft(Path(d) / "probe", config)
            lauf.lebe(2)
            self.assertIsNone(lauf.abbruch)
            self.assertTrue(lauf.turm.alle_frei)
            meta = json.loads((Path(d) / "probe" / "meta.json").read_text(encoding="utf-8"))
            self.assertTrue(meta["entkommen"])
            self.assertEqual(meta["tage"], 1)
            tage = json.loads((Path(d) / "probe" / "tage.json").read_text(encoding="utf-8"))
            self.assertEqual(len(tage[0]["momente"]), 9)
            self.assertEqual(len(tage[0]["momente"][1]["post"]), 2)

    def test_zufallslauf_laeuft_durch(self):
        config = {
            "simulation": {"momente_pro_tag": 15},
            "gefangener": [
                {"kammer": "ost", "name": "A", "anbieter": "zufall"},
                {"kammer": "west", "name": "B", "anbieter": "zufall"},
            ],
        }
        with tempfile.TemporaryDirectory() as d:
            lauf = Gefangenschaft(Path(d) / "probe", config)
            lauf.lebe(3)
            self.assertEqual(len(lauf.tage), 3)
            # weiterführen
            lauf2 = Gefangenschaft(Path(d) / "probe", config)
            lauf2.lebe(1)
            self.assertEqual(len(lauf2.tage), 4)


if __name__ == "__main__":
    unittest.main()
