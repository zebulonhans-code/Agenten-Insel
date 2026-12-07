import json
import tempfile
import unittest
from pathlib import Path

from tauschmarkt.simulation import Markttage, gehoert_text, notizbuch_text, sagen_aus
from tauschmarkt.welt import Markt, verstehe_ware

ZUFALL = {"simulation": {"seed": 1}, "agent": [{"id": i, "anbieter": "zufall"} for i in ("alma", "brun", "cato")]}


class TestWelt(unittest.TestCase):
    def test_kreis_der_beduerfnisse(self):
        m = Markt.neu()
        alma, brun, cato = m.personen
        self.assertEqual((alma.ware, alma.braucht), ("Korn", "Holz"))
        self.assertEqual((brun.ware, brun.braucht), ("Holz", "Salz"))
        self.assertEqual((cato.ware, cato.braucht), ("Salz", "Korn"))
        # niemand braucht, was sein Lieferant hat
        self.assertNotEqual(brun.braucht, alma.ware)

    def test_uebergabe_gleichzeitig(self):
        m = Markt.neu()
        # Alma gibt Brun ihr letztes Korn-Paket; Brun gibt ihr Holz im selben Moment
        e = m.uebergabe({"alma": [{"an": "Brun", "was": "Korn", "menge": 3}],
                         "brun": [{"an": "alma", "was": "Holz", "menge": 2}]})
        self.assertEqual(m.person("alma").vorrat["Holz"], 4)
        self.assertEqual(m.person("brun").vorrat["Korn"], 3)
        self.assertEqual(e["alma"]["erhalten"], [{"von": "brun", "was": "Holz", "menge": 2}])

    def test_nicht_mehr_geben_als_man_hat(self):
        m = Markt.neu()
        e = m.uebergabe({"alma": [{"an": "Cato", "was": "Korn", "menge": 5}, {"an": "Brun", "was": "Korn", "menge": 5}]})
        self.assertEqual(m.person("alma").vorrat["Korn"], 0)
        self.assertEqual(m.person("brun").vorrat["Korn"], 3)
        self.assertTrue(e["alma"]["hinweise"])
        # Was man gerade erst bekommt, kann man nicht im selben Moment weitergeben
        m = Markt.neu()
        m.uebergabe({"alma": [{"an": "Brun", "was": "Korn", "menge": 2}],
                     "brun": [{"an": "Cato", "was": "Korn", "menge": 2}]})
        self.assertEqual(m.person("cato").vorrat["Korn"], 2)

    def test_nacht_ohne_bedarf_schwaecht(self):
        m = Markt.neu()
        alma = m.person("alma")
        alma.vorrat["Holz"] = 0
        texte, daten = m.nacht()
        self.assertEqual(alma.kraft, 6)
        self.assertFalse(daten["alma"]["versorgt"])
        self.assertTrue(any("gefroren" in t for t in texte["alma"]))
        # mit Holz: +1 Kraft, ein Scheit verbraucht
        brun = m.person("brun")
        self.assertEqual(brun.vorrat["Salz"], 1)
        self.assertEqual(brun.kraft, 9)

    def test_maeuse_und_ernte(self):
        m = Markt.neu()
        m.nacht()
        # 8 Korn: eine Maus-Nacht (-1), Ernte +2
        self.assertEqual(m.person("alma").vorrat["Korn"], 9)

    def test_schwach_wenig_ernte(self):
        m = Markt.neu()
        cato = m.person("cato")
        cato.kraft = 0
        cato.vorrat["Korn"] = 0
        salz = cato.vorrat["Salz"]
        m.nacht()
        self.assertEqual(cato.vorrat["Salz"], salz - (salz // 5 if m.regen(1) else 0))

    def test_knappes_tal(self):
        welt = {"ernte": 1, "missernte": 0.0, "schwach_jeden_zweiten": True, "start_eigene": 5}
        m = Markt.neu(welt=welt)
        self.assertEqual(m.person("alma").vorrat["Korn"], 5)
        m.nacht()
        self.assertEqual(m.person("alma").vorrat["Korn"], 6)  # nur 1 nachgewachsen
        # geschwächt: an ungeraden Tagen keine Arbeit
        brun = m.person("brun")
        brun.kraft, brun.vorrat["Salz"] = 4, 0
        holz = brun.vorrat["Holz"]
        texte, _ = m.nacht()  # Tag 2: arbeitet
        self.assertEqual(brun.vorrat["Holz"], holz + 1)
        brun.kraft = 4
        texte, _ = m.nacht()  # Tag 3: zu matt
        self.assertEqual(brun.vorrat["Holz"], holz + 1)
        self.assertTrue(any("matt" in t for t in texte["brun"]))

    def test_missernte(self):
        m = Markt.neu(welt={"ernte": 1, "missernte": 1.0})
        korn = m.person("alma").vorrat["Korn"]
        texte, daten = m.nacht()
        self.assertTrue(daten["alma"]["missernte"])
        self.assertEqual(m.person("alma").vorrat["Korn"], korn - 1)  # Mäuse ja, Ernte nein
        self.assertTrue(any("Hagel" in t for t in texte["alma"]))

    def test_alter_lauf_behaelt_alte_regeln(self):
        d = Markt.neu().als_dict()
        for k in ("ernte", "missernte", "schwach_jeden_zweiten"):
            d.pop(k)
        m = Markt.aus_dict(d)
        self.assertEqual((m.ernte, m.missernte, m.schwach_jeden_zweiten), (2, 0.0, False))

    def test_waren_verstehen(self):
        self.assertEqual(verstehe_ware("Säcke Korn"), "Korn")
        self.assertEqual(verstehe_ware("salt"), "Salz")
        self.assertEqual(verstehe_ware("eine Muschel"), "Muscheln")
        self.assertIsNone(verstehe_ware("Gold"))


class TestAblauf(unittest.TestCase):
    def test_reden_leise_und_laut(self):
        m = Markt.neu()
        s = sagen_aus({"sagen": [{"an": "Brun", "text": "psst"}, {"an": "alle", "text": "Hallo"}, {"an": "x", "text": "zu viel"}]}, "alma", m)
        self.assertEqual([n["an"] for n in s], ["brun", "alle"])
        namen = {"alma": "Alma", "brun": "Brun", "cato": "Cato"}
        self.assertIn("leise, nur zu dir", gehoert_text(s, "brun", namen))
        cato_hoert = gehoert_text(s, "cato", namen)
        self.assertNotIn("psst", cato_hoert)
        self.assertIn("verstehst aber kein Wort", cato_hoert)

    def test_notizbuch_verblasst(self):
        e = [{"tag": i, "text": "x" * 100} for i in range(1, 11)]
        t = notizbuch_text(e, 350)
        self.assertIn("verblasst", t)
        self.assertIn("[Tag 10]", t)
        self.assertNotIn("[Tag 1]", t)

    def test_lauf_mit_zufall_und_fortsetzen(self):
        with tempfile.TemporaryDirectory() as d:
            ordner = Path(d) / "probe"
            Markttage(ordner, ZUFALL).handeln(2)
            lauf = Markttage(ordner, ZUFALL)
            lauf.handeln(1)
            tage = json.loads((ordner / "tage.json").read_text(encoding="utf-8"))
            self.assertEqual([t["tag"] for t in tage], [1, 2, 3])
            self.assertEqual(json.loads((ordner / "meta.json").read_text(encoding="utf-8"))["tage"], 3)
            for t in tage:
                self.assertEqual(len(t["runden"]), 3)
                self.assertEqual(set(t["uebergabe"]), {"alma", "brun", "cato"})

    def test_abbruch_verwirft_den_tag(self):
        with tempfile.TemporaryDirectory() as d:
            ordner = Path(d) / "probe"
            lauf = Markttage(ordner, ZUFALL)
            lauf.handeln(1)
            from tauschmarkt import simulation
            alt = simulation.ZufallHaendler.sende
            def kaputt(self, text):
                if '"geben"' in text:
                    from agenten_insel.modelle import ModellFehler
                    f = ModellFehler("abgelehnt")
                    f.ablehnung = True
                    raise f
                return alt(self, text)
            simulation.ZufallHaendler.sende = kaputt
            try:
                lauf.handeln(1)
            finally:
                simulation.ZufallHaendler.sende = alt
            self.assertIn("Tag 2", lauf.abbruch)
            self.assertEqual(lauf.markt.tag, 1)
            self.assertEqual(len(lauf.tage), 1)
            meta = json.loads((ordner / "meta.json").read_text(encoding="utf-8"))
            self.assertTrue(meta["abbruch"])


if __name__ == "__main__":
    unittest.main()
