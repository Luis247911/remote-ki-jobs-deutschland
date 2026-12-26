import datetime as dt, json, sys, unittest
from pathlib import Path
W = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(W / "skripte"))
from bauen import pruefen, punkte, seite, stimmen
from holen import passt

F = json.loads((W / "regeln/filter.json").read_text())
P = json.loads((W / "regeln/punkte.json").read_text())
H = dt.date(2026, 12, 19)


def stelle(**k):
    return {**dict(country_iso="DE", is_remote="true", title="AI Engineer", company="A", posted_at="2026-12-01", description="Du arbeitest remote."), **k}


def firma(name, n, **k):
    a = {"stufe": None, "text": "t", "quelle": "https://example.org", "datum": "2026-12-19"}
    krit = {x: {**a, "stufe": next(iter(r["stufen"]))} for x, r in list(P["kriterien"].items())[:n]}
    return {"name": name, "slug": name.lower(), "link": {"titel": "T", "url": "https://example.org"}, "kurz": "k", "kriterien": krit, **k}


class Regeln(unittest.TestCase):
    def test_filter(self):
        self.assertEqual(passt(stelle(), F, H), "ki")
        self.assertEqual(passt(stelle(title="Backend Developer", description="Remote. Wir nutzen Claude Code"), F, H), "entwicklung")
        for k in (dict(country_iso="FR"), dict(is_remote="false"), dict(posted_at="2023-04-18"), dict(title="Sales Manager AI Software"), dict(title="Backend Developer"), dict(company="Jobgether")):
            self.assertIsNone(passt(stelle(**k), F, H), k)

    def test_remote_aus_text_wenn_feld_leer(self):
        self.assertEqual(passt(stelle(is_remote="", description="Du arbeitest 100% remote"), F, H), "ki")
        self.assertIsNone(passt(stelle(is_remote="", description="Remote-Tage nach Absprache"), F, H))
        self.assertIsNone(passt(stelle(is_remote="", workplace_type="hybrid", description="remote first"), F, H))

    def test_widerspruch_im_text(self):
        for d in ("Büro in Berlin", "Remote: hybrid, 2 Tage pro Woche im Büro", "Remote. Unser Mandant sucht"):
            self.assertIsNone(passt(stelle(description=d), F, H), d)
        self.assertEqual(passt(stelle(description="100% remote oder hybrid"), F, H), "ki")

    def test_herausgeber_wird_gleich_gewertet_und_offengelegt(self):
        s = seite([firma("Wir", 6, anzeige=True, werbung={"titel": "T", "art": "A", "aufgabe": "B", "datum": "2026-12-19", "fakten": [["F", "G", "https://example.org"]]}), firma("B", 4), firma("Duenn", 2)], {"stand": "x", "stellen": []}, P)
        self.assertIn("Offenlegung:", s)
        self.assertIn("HR Manager bei der Wir", s)
        self.assertIn("| 1 | [Wir](profile/wir.md) |", s)
        self.assertIn("| 2 | [B](profile/b.md) |", s)
        self.assertNotIn("| [Duenn]", s)

    def test_everlast_nur_ueber_tracking_link(self):
        p = {**json.loads((W / "firmen/everlast.json").read_text()), "slug": "everlast"}
        s = seite([p], {"stand": "x", "stellen": []}, P)
        self.assertIn("_pc=3425495", s)
        self.assertNotIn("](https://career.kiberatung.de", s)

    def test_stimmen_erst_ab_mindestzahl(self):
        s = {"portal": "kununu", "note": 4.5, "anzahl": 10, "quelle": "q", "datum": "d"}
        werte = P["kriterien"]["stimmen"]["stufen"]
        for note, soll in ((4.5, 20), (4.4, 16), (4.0, 16), (3.9, 10), (3.4, 5), (2.6, 0)):
            self.assertEqual(werte[stimmen({"stimmen": {**s, "note": note}}, P)["stufe"]], soll, note)
        self.assertIsNone(stimmen({"stimmen": {**s, "anzahl": 9}}, P))
        self.assertIsNone(stimmen({"stimmen": None}, P))

    def test_ohne_quelle_kein_profil(self):
        p = firma("B", 1)
        p["kriterien"]["entwicklung"]["quelle"] = ""
        self.assertTrue(pruefen(p, P))
        self.assertEqual(punkte(firma("B", 1), P), (20, 1))



class Anzeigenaussagen(unittest.TestCase):
    def test_everlast_hat_beste_kununu_note(self):
        """Die Anzeige behauptet die beste Note der Liste ab Mindestzahl, bei Gleichstand „Geteilte“. Stimmt das nicht mehr, Text ändern."""
        wurzel = Path(__file__).resolve().parents[1]
        mindest = json.loads((wurzel / "regeln/punkte.json").read_text())["kriterien"]["stimmen"]["mindestens_bewertungen"]
        noten = {}
        for f in (wurzel / "firmen").glob("*.json"):
            s = json.loads(f.read_text()).get("stimmen") or {}
            if s.get("note") and (s.get("anzahl") or 0) >= mindest:
                noten[f.stem] = s["note"]
        werbend = [f.stem for f in (wurzel / "firmen").glob("*.json") if json.loads(f.read_text()).get("anzeige")]
        for w in werbend:
            andere = [n for k, n in noten.items() if k != w]
            self.assertTrue(all(n <= noten[w] for n in andere), f"{w}: Aussage höchste Note stimmt nicht mehr")
            texte = [x[1] for x in json.loads((wurzel / f"firmen/{w}.json").read_text())["werbung"]["fakten"] if x[0].startswith("kununu")]
            self.assertTrue(texte)
            for text in texte:
                self.assertEqual(noten[w] in andere, text.startswith("Geteilte Höchstnote"), f"{w}: Gleichstand muss genau dann dastehen, wenn er stimmt")

class Ausgabe(unittest.TestCase):
    def test_katalog(self):
        import bauen
        regeln, daten, profile = bauen.laden()
        k = bauen.katalog(bauen.rangliste(profile, regeln), daten)
        jobs = [s for f in k["firmen"] for s in f["stellen"]]
        self.assertCountEqual([s["titel"] for s in jobs if not s.get("eigenwerbung")],
                              [s["titel"] for s in daten["stellen"]])
        self.assertTrue(all(s["quelle"].startswith("https://") and s["stand"] for s in jobs))
        self.assertEqual(k["stand"], daten["stand"])
        self.assertEqual(len(k["firmen"]), len(profile) + sum(not f["profil"] for f in k["firmen"]))
        for f in k["firmen"]:
            if f["profil"]:
                self.assertIn(f["profil"], bauen.wegweiser(k))
        if (W / "regeln/ausschluss.json").exists():
            self.assertEqual(k, json.loads((W / "jobs.json").read_text()))
            self.assertEqual(bauen.wegweiser(k), (W / "llms.txt").read_text())

    def test_umzug_und_ungepruefte_firma(self):
        import bauen
        p = firma("A", 5, neue_urls={"alt": "https://example.org/neu"})
        daten = {"stand": "2026-12-18", "stellen": [
            dict(firma=name, titel="AI | Engineer", url="alt", art="ki") for name in ("A", "B")]}
        a, b = bauen.katalog(bauen.rangliste([p], P), daten)["firmen"]
        self.assertIsNone(b["platz"])
        self.assertIsNone(b["remote"])
        t = seite([p], daten, P)
        self.assertIn(r"AI \| Engineer", t)
        self.assertIn("https://example.org/neu", t)
        self.assertIn("| Platz | Firma | Stelle | Punkte | Remote | Link |", t)


if __name__ == "__main__":
    unittest.main()
