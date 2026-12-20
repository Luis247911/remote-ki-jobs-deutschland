"""Sicherheitstests: prüfen alles, was öffentlich würde, bevor es committet oder hochgeladen wird.

Läuft bei jedem Commit (.githooks/pre-commit), bei staging.sh und live.sh.
Schlägt ein Test fehl, kommt der Stand nicht durch. Nie einen Test abschwächen, um durchzukommen:
Fund beheben oder die Ausnahme hier mit Grund eintragen.
"""
import hashlib
import json, re, subprocess, unittest
from pathlib import Path

W = Path(__file__).resolve().parents[1]
TRACKING = "_pc=3425495"

# Was öffentlich sein darf. Alles andere im Export ist ein Fehler.
# Nur diese zwei generierten Ausgaben für öffentliche Stellen und deren Quellenindex.
ERLAUBT = [r"jobs\.json", r"llms\.txt", r"README\.md", r"CHANGELOG\.md", r"LICENSE", r"CONTRIBUTING\.md", r"_config\.yml", r"_includes/head-custom\.html", r"google[0-9a-f]{16}\.html", r"[0-9a-f]{32}\.txt",
           r"\.github/ISSUE_TEMPLATE/[a-z-]+\.yml", r"\.gitignore", r"daten/stellen\.json", r"firmen/[a-z0-9-]+\.json",
           r"grafiken/[a-z0-9-]+\.png", r"profile/[a-z0-9-]+\.md", r"artikel/[a-z0-9-]+\.md", r"skripte/artikel\.py", r"regeln/(filter|punkte)\.json",
           r"schrift/(OFL\.txt|[a-z0-9-]+\.woff2)", r"skripte/(bauen|grafiken|holen)\.py", r"skripte/stil\.css",
           r"tests/test_[a-z_]+\.py"]
MAX_BYTES = 1_500_000

GEHEIMNISSE = {
    "privater Schlüssel": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "GitHub-Token": r"\b(gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})",
    "OpenAI/Anthropic-Key": r"\bsk-(ant-)?[A-Za-z0-9_-]{20,}",
    "AWS-Key": r"\bAKIA[0-9A-Z]{16}\b",
    "Google-Key": r"\bAIza[0-9A-Za-z_-]{35}\b",
    "Slack-Token": r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
    "Bearer-Token": r"(?i)bearer\s+[A-Za-z0-9._-]{20,}",
    "Passwort im Klartext": r"(?i)(passwor[dt]|api[_-]?key|secret|token)\s*[:=]\s*['\"][^'\"\s]{6,}",
    "lokaler Pfad": r"/Users/[A-Za-z]|/home/[a-z]+/|C:\\\\Users",
    "Telefonnummer": r"(\+49|0049)[\s\d/()-]{7,}",
}
# E-Mail-Adressen sind nur in Lizenztexten fremder Schriften erlaubt
MAIL = r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}"
MAIL_ERLAUBT = {"schrift/OFL.txt"}
# Unveränderter Lizenztext CC BY 4.0 (englischer Rechtstext mit Wörtern, die sonst als intern gelten). Nur ausgenommen, solange er Wort für Wort dem Original entspricht.
LIZENZ_SHA256 = "9ba9550ad48438d0836ddab3da480b3b69ffa0aac7b7878b5a0039e7ab429411"


def export_dateien():
    """Genau das, was git archive aus dem aktuellen Index exportieren würde (wie staging.sh und live.sh)."""
    baum = subprocess.run(["git", "write-tree"], cwd=W, capture_output=True, text=True, check=True).stdout.strip()
    liste = subprocess.run(f"git archive --worktree-attributes {baum} | tar t", shell=True, cwd=W, capture_output=True, text=True, check=True).stdout
    return [p for p in liste.splitlines() if not p.endswith("/") and (W / p).is_file()]


def texte():
    for p in export_dateien():
        if not p.endswith((".png", ".woff2")):
            yield p, (W / p).read_text(errors="replace")


class Sicherheit(unittest.TestCase):
    def test_nur_erlaubte_dateien(self):
        fremd = [p for p in export_dateien() if not any(re.fullmatch(r, p) for r in ERLAUBT)]
        self.assertEqual(fremd, [], "Nicht freigegebene Dateien im Export. Entfernen oder mit export-ignore ausschließen.")

    def test_keine_grossen_dateien(self):
        gross = [p for p in export_dateien() if (W / p).stat().st_size > MAX_BYTES]
        self.assertEqual(gross, [])

    def test_keine_geheimnisse_pfade_telefonnummern(self):
        funde = [f"{p}: {name}" for p, t in texte() for name, r in GEHEIMNISSE.items() if re.search(r, t)]
        self.assertEqual(funde, [])

    def test_keine_mailadressen(self):
        funde = [f"{p}: {m}" for p, t in texte() if p not in MAIL_ERLAUBT for m in re.findall(MAIL, t)]
        self.assertEqual(funde, [])

    def test_keine_internen_begriffe(self):
        """Liste liegt nur lokal (regeln/intern.json, nie im Export). Fehlt sie, gibt es nichts zu prüfen."""
        f = W / "regeln/intern.json"
        if not f.exists():
            self.skipTest("regeln/intern.json fehlt, nur lokal vorhanden")
        begriffe = json.loads(f.read_text())["begriffe"]
        funde = [f"{p}: {b}" for p, t in texte() if not (p == "LICENSE" and hashlib.sha256((W / p).read_bytes()).hexdigest() == LIZENZ_SHA256)
                 for b in begriffe if re.search(rf"(?i)\b{re.escape(b)}\b", t)]
        self.assertEqual(funde, [])

    def test_bilder_ohne_metadaten(self):
        """PNG nur mit Bilddaten, keine Text-, Zeit- oder EXIF-Blöcke."""
        erlaubt = {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"sRGB", b"gAMA", b"cHRM", b"pHYs", b"iCCP", b"sBIT"}
        funde = []
        for p in (p for p in export_dateien() if p.endswith(".png")):
            d, i = (W / p).read_bytes(), 8
            while i < len(d):
                n, typ = int.from_bytes(d[i:i + 4], "big"), d[i + 4:i + 8]
                if typ not in erlaubt:
                    funde.append(f"{p}: {typ.decode(errors='replace')}")
                i += 12 + n
        self.assertEqual(funde, [])

    def test_everlast_links_nur_mit_tracking(self):
        funde = [f"{p}: {u}" for p, t in texte() for u in re.findall(r"https?://[^\s)\"'<>]*everlastconsulting\.jobs\.personio\.de[^\s)\"'<>]*", t) if TRACKING not in u]
        funde += [f"{p}: Karriereseite verlinkt" for p, t in texte() if p.endswith(".md") and re.search(r"\]\(https?://career\.kiberatung\.de", t)]
        funde += [p for p, t in texte() if p in {"jobs.json", "llms.txt"} and "career.kiberatung.de" in t]
        self.assertEqual(funde, [])

    def test_offenlegung_und_impressum_sichtbar(self):
        r = (W / "README.md").read_text()
        kopf = r[: r.find("## Ranking")]
        self.assertIn("**Offenlegung:**", kopf)
        self.assertLess(r.find("**Offenlegung:**"), r.find("grafiken/anzeige.png"), "Offenlegung muss vor dem Everlast-Block stehen")
        self.assertIn("(https://kiberatung.de/impressum)", r)

    def test_offenlegung_in_jedem_artikel(self):
        for f in (W / "artikel").glob("*.md"):
            t = f.read_text()
            self.assertIn("**Offenlegung:**", t[: t.find("## ")], f.name)
            self.assertIn("(https://kiberatung.de/impressum)", t, f.name)

    def test_kein_gehalt_auf_der_seite(self):
        funde = [p for p, t in texte() if (p.endswith(".md") or p in {"jobs.json", "llms.txt"}) and re.search(r"(?i)\b(gehalt|vergütung|brutto|€\s*/\s*(monat|jahr))", t)]
        self.assertEqual(funde, [])

    def test_kununu_zitate_kurz_und_belegt(self):
        for f in (W / "firmen").glob("*.json"):
            s = json.loads(f.read_text()).get("stimmen") or {}
            if s.get("zitat"):
                self.assertLessEqual(len(s["zitat"]), 200, f.name)
                self.assertTrue(s.get("quelle") and s.get("datum"), f.name)


if __name__ == "__main__":
    unittest.main()
