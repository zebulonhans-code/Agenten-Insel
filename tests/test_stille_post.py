import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agenten_insel.modelle import Gespraech, ModellFehler
from stille_post import simulation
from stille_post.simulation import Kette
from stille_post.welt import DAMM_FERTIG, VERDORRT_NACH, Welt

CFG = {"simulation": {"momente_pro_tag": 6, "seed": 3},
       "agent": [{"name": "A", "anbieter": "zufall"}, {"name": "B", "anbieter": "zufall"}]}


def tue(w, *aktionen):
    return [w.handle(a) for a in aktionen]


class TestWelt(unittest.TestCase):
    def setUp(self):
        self.w = Welt(seed=1)
        self.w.neuer_tag()
        self.w.wetter = "Sonne"

    def test_pflanzen_und_giessen(self):
        tue(self.w, "nimm die Schale", "nimm die Samen aus dem Korb", "gehe zum Feld", "pflanze einen Samen",
            "gehe zum Fluss", "fülle die Schale mit Wasser", "gehe zum Feld", "gieße die Pflanzen")
        self.assertEqual(len(self.w.pflanzen), 1)
        self.assertTrue(self.w.pflanzen[0].gegossen_heute)
        self.w.tag_ende()
        self.assertEqual(self.w.pflanzen[0].wachstum, 1)

    def test_pflanze_verdorrt_ohne_wasser(self):
        tue(self.w, "nimm die Samen aus dem Korb", "gehe zum Feld", "säe einen Samen")
        for _ in range(VERDORRT_NACH):
            self.w.tag_ende()
            self.w.neuer_tag()
            self.w.wetter = "Sonne"
        self.assertEqual(self.w.pflanzen, [])
        self.assertEqual(self.w.verdorrt, 1)

    def test_damm_oeffnet_hoehle(self):
        self.w.ort = "fluss"
        self.w.damm = DAMM_FERTIG - 1
        tue(self.w, "hebe einen Stein auf", "lege den Stein in den Fluss")
        self.assertEqual(self.w.damm, DAMM_FERTIG)
        self.assertIn("hoehle", self.w.wege())
        self.assertIn("Höhle", self.w.handle("gehe in die Höhle"))
        self.assertEqual(self.w.ort, "hoehle")

    def test_inschrift_und_verwitterung(self):
        self.w.ort = "steinkreis"
        self.w.handle('ritze "Gießt den Baum" in den Stein')
        self.assertEqual(self.w.inschriften[0].text, "Gießt den Baum")
        self.assertIn("Gießt den Baum", self.w.handle("lies die Zeichen"))
        self.w.generation += 30
        self.assertIn("·", self.w.lesbar(self.w.inschriften[0]))

    def test_kein_weg_ohne_verbindung(self):
        self.assertIn("kein Weg", self.w.handle("gehe zum Steinkreis"))
        self.assertEqual(self.w.ort, "huette")

    def test_zuerst_genannter_ort_zaehlt(self):
        # Aus dem ersten echten Lauf: "Quelle neben der Hütte" landete fälschlich in der Hütte
        self.assertIn("Klares Wasser", self.w.handle("Ich gehe zur Quelle neben der Hütte."))
        self.assertEqual(self.w.ort, "quelle")

    def test_lichtung_ist_der_steinkreis(self):
        self.w.ort = "wald"
        self.w.handle("Ich folge dem Pfad zur Lichtung mit den hohen Steinen.")
        self.assertEqual(self.w.ort, "steinkreis")

    def test_gehen_um_zu_schreiben_ist_gehen(self):
        self.w.ort = "wald"
        self.w.handle("Ich gehe in die Hütte zurück, um noch einen Satz auf das Blatt zu schreiben.")
        self.assertEqual(self.w.ort, "huette")

    def test_stein_bleibt_ueber_nacht_in_der_huette(self):
        self.w.ort = "fluss"
        self.w.handle("hebe einen Stein auf")
        self.w.tag_ende()
        self.w.neuer_tag()
        self.assertIn("Neben dem Korb liegt ein Stein", self.w.beschreibe())
        self.w.handle("nimm den Stein")
        self.assertEqual(self.w.tasche.get("Stein"), 1)

    def test_speichern_und_laden(self):
        tue(self.w, "nimm die Samen aus dem Korb", "gehe zum Feld", "säe einen Samen")
        w2 = Welt.aus_dict(json.loads(json.dumps(self.w.als_dict())))
        self.assertEqual(w2.als_dict(), self.w.als_dict())


class TestBefehle(unittest.TestCase):
    def setUp(self):
        self.w = Welt(seed=1)
        self.w.neuer_tag()
        self.w.wetter = "Sonne"

    def befehl(self, befehl, ort="keiner", ding="keins", text=""):
        return self.w.fuehre_aus({"befehl": befehl, "ort": ort, "ding": ding, "text": text})

    def test_ganzer_kreislauf(self):
        self.befehl("nimm", ding="schale")
        self.befehl("nimm", ding="alles")
        self.befehl("gehe", "quelle")
        self.befehl("fuelle_schale")
        self.befehl("gehe", "huette")
        self.befehl("gehe", "feld")
        self.befehl("pflanze")
        self.assertIn("gießt", self.befehl("giesse"))
        self.assertTrue(self.w.pflanzen[0].gegossen_heute)

    def test_kein_weg_bleibt_kein_weg(self):
        self.assertIn("kein Weg", self.befehl("gehe", "steinkreis"))
        self.assertEqual(self.w.ort, "huette")

    def test_schreiben_im_steinkreis(self):
        self.w.ort = "steinkreis"
        self.befehl("schreibe", text="Gießt die Bäume")
        self.assertEqual(self.w.inschriften[0].text, "Gießt die Bäume")


class FalscherDeuter:
    def __init__(self, antworten):
        self.antworten = list(antworten)

    def deute(self, welt, aktion):
        a = self.antworten.pop(0) if self.antworten else {"befehl": "verweile", "ort": "keiner", "ding": "keins", "text": ""}
        if isinstance(a, Exception):
            raise a
        return a


class TestKette(unittest.TestCase):
    def test_deuter_wird_benutzt_und_protokolliert(self):
        with tempfile.TemporaryDirectory() as d:
            k = Kette(Path(d) / "lauf", CFG)
            k._deuter = FalscherDeuter([{"befehl": "gehe", "ort": "wald", "ding": "keins", "text": ""}])
            k.lebe(1)
            s = k.generationen[0]["schritte"][0]
            self.assertEqual(s["befehl"]["ort"], "wald")
            self.assertTrue(s["ergebnis"].startswith("Du gehst zu: Wald"))

    def test_ablehnung_des_deuters_haelt_an(self):
        f = ModellFehler("Deuter hat abgelehnt")
        f.ablehnung = True
        with tempfile.TemporaryDirectory() as d:
            k = Kette(Path(d) / "lauf", CFG)
            k._deuter = FalscherDeuter([f])
            k.lebe(2)
            self.assertIn("Ablehnung des Deuters", k.abbruch)
            self.assertEqual(k.generationen, [])

    def test_briefe_werden_weitergegeben_und_kette_geht_weiter(self):
        with tempfile.TemporaryDirectory() as d:
            ordner = Path(d) / "lauf"
            Kette(ordner, CFG).lebe(3)
            k = Kette(ordner, CFG)
            k.lebe(2)
            gens = json.loads((ordner / "generationen.json").read_text(encoding="utf-8"))
            self.assertEqual([g["generation"] for g in gens], [1, 2, 3, 4, 5])
            self.assertEqual([g["agent"] for g in gens], ["A", "B", "A", "B", "A"])
            self.assertIsNone(gens[0]["brief_erhalten"])
            for vorher, nachher in zip(gens, gens[1:]):
                self.assertEqual(nachher["brief_erhalten"], vorher["brief"])
            self.assertEqual(len(gens[0]["schritte"]), 6)

    def test_ablehnung_haelt_an_und_wird_protokolliert(self):
        class Verweigerer(Gespraech):
            def sende(self, text):
                f = ModellFehler("Claude hat abgelehnt (Kategorie: test)")
                f.ablehnung = True
                raise f

        echt = simulation.gespraech

        def gemischt(system, cfg):
            return Verweigerer(system) if cfg["name"] == "B" else echt(system, cfg)

        with tempfile.TemporaryDirectory() as d, mock.patch.object(simulation, "gespraech", gemischt):
            ordner = Path(d) / "lauf"
            k = Kette(ordner, CFG)
            k.lebe(3)
            self.assertIn("Ablehnung", k.abbruch)
            meta = json.loads((ordner / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["generationen"], 1)
            self.assertEqual(meta["abbruch"]["generation"], 2)
            self.assertEqual(len(meta["ablehnungen"]), 1)
            welt = json.loads((ordner / "welt.json").read_text(encoding="utf-8"))
            self.assertEqual(welt["generation"], 1)  # abgebrochener Tag zählt nicht


if __name__ == "__main__":
    unittest.main()
