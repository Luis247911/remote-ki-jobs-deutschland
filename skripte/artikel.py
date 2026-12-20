"""Schreibt die Artikel unter artikel/ aus denselben Daten wie die README. Zahlen kommen nur aus den Profilen, nie von Hand."""
import re
from collections import Counter

REPO = "https://github.com/Luis247911/remote-ki-jobs-deutschland"
SEITE = "https://luis247911.github.io/remote-ki-jobs-deutschland/"
OFFENLEGUNG = ("**Offenlegung:** Herausgeber ist Luis Hornburg, HR Manager bei der Everlast Consulting GmbH. "
               "Everlast steht in dieser Liste und wird nach denselben Regeln gewertet wie alle anderen.")
TITEL = {
    "remote-ai-engineer-jobs-deutschland.md": "Remote-Jobs als AI Engineer in Deutschland: Firmen im Vergleich",
    "bewerbung-ai-engineer-ablauf.md": "Bewerbung als AI Engineer: So laufen die Bewerbungsprozesse ab",
    "ki-im-alltag-entwickler.md": "KI im Alltag: Wo Entwickler remote mit KI arbeiten",
}
AUFGABE = re.compile(r"(?i)aufgabe|case|fallstudie|challenge|probearbeit|take.?home|testprojekt|coding")
OHNE = re.compile(r"(?i)ohne (haus|praxis|test)?aufgaben?|kein(e)? (haus|praxis|test)?aufgabe")


def kopf(titel, beschreibung, stand):
    return ["---", f'title: "{titel}"', f'description: "{beschreibung}"', "---", "",
            "<!-- Erzeugt mit skripte/artikel.py, nicht von Hand ändern. -->", "",
            f"# {titel}", "", OFFENLEGUNG, "", f"Stellen Stand {stand}. Jede Angabe hat eine Quelle mit Datum im Firmenprofil.", ""]


def fuss():
    return ["## Mitmachen", "",
            "Die Liste ist ein offenes Projekt unter CC BY 4.0 für eigene Daten und Texte (ausgenommen Noten und Zitate von kununu und Glassdoor) und wird mindestens einmal pro Woche am Wochenende aktualisiert. "
            f"Fehler, fehlende Firmen und bessere Regeln für das Ranking meldest du über die [Issue-Vorlagen]({REPO}/issues/new/choose).", "",
            "[Zum Ranking](../README.md#ranking) | [Alle Stellen als JSON](../jobs.json) | [Impressum](https://kiberatung.de/impressum)", ""]


def quelle(a):
    """Everlast-Karriereseite ohne Link, wie in der README: Everlast-Links laufen nur über den Tracking-Link."""
    return "Everlast-Karriereseite (career.kiberatung.de/ki-manager-v2)" if "career.kiberatung.de" in a["quelle"] else "Everlast-Website (kiberatung.de)" if "kiberatung.de" in a["quelle"] else f"[Quelle]({a['quelle']})"


def zelle(t):
    return t.replace("|", r"\|").replace("\n", " ")


def ueberblick(rang, daten, regeln, stand):
    firmen = len({s["firma"] for s in daten["stellen"]})
    eigen = sum(1 for _, _, _, p in rang if p.get("anzeige"))
    voll = sum(1 for _, _, _, p in rang if (p["kriterien"].get("remote") or {}).get("stufe") == "voll")
    titel = TITEL["remote-ai-engineer-jobs-deutschland.md"]
    z = kopf(titel, f"{len(daten['stellen'])} Remote-Stellen für AI Engineers und Softwareentwickler bei {firmen} Firmen in Deutschland, gewertet nach sechs Kriterien, jede Angabe mit Quelle.", stand)
    z += ["## Die Zahlen", "",
          f"- **{len(daten['stellen'])} Remote-Stellen bei {firmen} Firmen**, bei denen KI gebaut oder täglich genutzt wird. Remote muss in der Anzeige stehen.",
          f"- **{len(rang)} Firmen haben einen Platz**" + (f" ({len(rang) - eigen} aus dem Datensatz, dazu Everlast als Eigenwerbung)" if eigen else "") + f", weil zu mindestens {regeln['mindestens_bekannt']} von {len(regeln['kriterien'])} Kriterien Belege vorliegen.",
          f"- **{voll} davon schreiben Remote ohne feste Präsenztage aus.** Die übrigen verlangen Reisen oder Präsenztage.", "",
          "## Die ersten zehn Plätze", "",
          "| Platz | Firma | Punkte | Kurz |", "|---:|---|---:|---|"]
    for n, s, _, p in rang[:10]:
        z.append(f"| {n} | [{zelle(p['name'])}](../profile/{p['slug']}.md) | {s} | {zelle(p.get('kurz', ''))} |")
    z += ["", "Alle Plätze mit Stellen und Belegen stehen im [Ranking](../README.md#ranking).", "",
          "## So wird gewertet", "",
          "Sechs Kriterien, zusammen 100 Punkte. Was sich nicht belegen lässt, gibt keine Punkte.", ""]
    z += [f"- **{r['name']}:** bis {r['max']} Punkte" for r in regeln["kriterien"].values()]
    z += ["", "Die genauen Stufen stehen in [regeln/punkte.json](../regeln/punkte.json).", ""]
    return "\n".join(z + fuss())


def bewerbung(rang, stand):
    mit = [(p, p["kriterien"]["ablauf"]) for _, _, _, p in rang if p["kriterien"].get("ablauf")]
    schritte = [len(a["schritte"]) for _, a in mit if a.get("schritte")]
    aufgabe = [p for p, a in mit if AUFGABE.search(OHNE.sub("", a["text"]))]
    dauer = [(p, a) for p, a in mit if a.get("dauer")]
    zaehl = Counter(schritte)
    haeufig = " oder ".join(str(n) for n in sorted(n for n, c in zaehl.items() if c == max(zaehl.values()))) if schritte else None
    titel = TITEL["bewerbung-ai-engineer-ablauf.md"]
    z = kopf(titel, f"Bewerbungsschritte, Aufgaben und Dauer bei {len(mit)} Firmen, die AI Engineers und Entwickler remote in Deutschland einstellen. Jede Angabe mit Quelle.", stand)
    z += ["## Die Zahlen", "",
          f"- **{len(mit)} von {len(rang)} Firmen** beschreiben ihren Bewerbungsablauf öffentlich.",
          f"- **{len(aufgabe)} davon** nennen eine praktische Aufgabe, einen Fall oder eine Coding-Runde.",
          f"- **Meist sind es {haeufig} Schritte**, die Spanne reicht von {min(schritte)} bis {max(schritte)}." if schritte else "",
          f"- **{len(dauer)} Firmen** nennen eine Dauer oder eine Antwortzeit.", "",
          "## Ablauf je Firma", "",
          "| Firma | Ablauf | Dauer | Beleg |", "|---|---|---|---|"]
    for p, a in mit:
        ablauf = " → ".join(s for s, _ in a["schritte"]) if a.get("schritte") else a["text"]
        z.append(f"| [{zelle(p['name'])}](../profile/{p['slug']}.md) | {zelle(ablauf)} | {zelle(a.get('dauer') or 'nicht bekannt')} | {quelle(a)} |")
    z += ["", "Firmen ohne öffentlich beschriebenen Ablauf fehlen hier. Das heißt nicht, dass es keinen klaren Ablauf gibt.", ""]
    return "\n".join([x for x in z if x is not None] + fuss())


def ki_alltag(rang, regeln, stand):
    stufen = regeln["kriterien"]["ki_arbeit"]["stufen"]
    namen = {"Kern_der_Stelle_und_tägliches_Werkzeug": "KI ist Kern der Stelle und tägliches Werkzeug",
             "Kern_der_Stelle": "KI ist Kern der Stelle", "tägliches_Werkzeug": "KI ist tägliches Werkzeug"}
    titel = TITEL["ki-im-alltag-entwickler.md"]
    mit = [p for _, _, _, p in rang if p["kriterien"].get("ki_arbeit")]
    z = kopf(titel, f"{len(mit)} Firmen in Deutschland, bei denen Entwickler remote KI bauen oder täglich mit KI-Werkzeugen arbeiten. Jede Angabe mit Quelle.", stand)
    z += ["Die Liste unterscheidet drei Stufen: KI ist das, was du baust, KI ist dein tägliches Werkzeug, oder beides.", ""]
    for stufe in stufen:
        gruppe = [p for p in mit if p["kriterien"]["ki_arbeit"]["stufe"] == stufe]
        if not gruppe:
            continue
        z += [f"## {namen.get(stufe, stufe.replace('_', ' '))} ({len(gruppe)} Firmen)", ""]
        z += [f"- **[{p['name']}](../profile/{p['slug']}.md):** {p['kriterien']['ki_arbeit']['text']} ({quelle(p['kriterien']['ki_arbeit'])})" for p in gruppe]
        z.append("")
    return "\n".join(z + fuss())


def alle(rangliste, daten, regeln):
    """{dateiname: inhalt} für artikel/."""
    rang = [x for x in rangliste if x[0]]
    stand = daten["stand"]
    return {
        "remote-ai-engineer-jobs-deutschland.md": ueberblick(rang, daten, regeln, stand),
        "bewerbung-ai-engineer-ablauf.md": bewerbung(rang, stand),
        "ki-im-alltag-entwickler.md": ki_alltag(rang, regeln, stand),
    }
