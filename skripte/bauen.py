"""Prüft die Firmenprofile, rechnet die Punkte nach regeln/punkte.json und schreibt README.md und die Grafiken. Mit --ohne-bilder nur Textdateien."""
import json
import sys
from html import escape
from pathlib import Path

import artikel
import grafiken

W = Path(__file__).resolve().parent.parent


def pruefen(p, regeln):
    fehler = []
    for k, r in regeln["kriterien"].items():
        a = p["kriterien"].get(k)
        if a is None:
            continue
        if a.get("stufe") not in r["stufen"]:
            fehler.append(f"{k}: unbekannte Stufe {a.get('stufe')}")
        for feld in ("text", "quelle", "datum"):
            if not a.get(feld):
                fehler.append(f"{k}: {feld} fehlt")
    return fehler


def zahl(n):
    return f"{n:,}".replace(",", ".")


def stimmen(p, regeln):
    """Kriterium Mitarbeiterstimmen aus Note und Anzahl. Unter der Mindestzahl wird die Note gezeigt, aber nicht gewertet."""
    s, r = p.get("stimmen"), regeln["kriterien"]["stimmen"]
    if not s or s["anzahl"] < r["mindestens_bewertungen"]:
        return None
    stufe = list(r["stufen"])[sum(s["note"] < grenze for grenze in (4.5, 4.0, 3.5, 3.0))]
    zitat = f". Zitat: „{s['zitat']}“" if s.get("zitat") else ""
    return {"stufe": stufe, "text": notentext(s) + zitat, "quelle": s["quelle"], "datum": s["datum"]}


def notentext(s):
    return f"{s['portal']} {str(s['note']).replace('.', ',')} von 5 bei {zahl(s['anzahl'])} Bewertungen"


def punkte(p, regeln):
    """Summe und Zahl bekannter Kriterien. Unbekanntes gibt 0 Punkte und wird offen angezeigt."""
    bekannt = {k: a for k, a in p["kriterien"].items() if a}
    return sum(regeln["kriterien"][k]["stufen"][a["stufe"]] for k, a in bekannt.items()), len(bekannt)


def bild(name, alt, link=None, schmal=True, pfad=""):
    q = f'<source media="(max-width: 700px)" srcset="{pfad}grafiken/{name}-schmal.png">' if schmal else ""
    i = f'<img src="{pfad}grafiken/{name}.png" width="100%" alt="{escape(alt)}">'
    i = f"<picture>{q}{i}</picture>" if schmal else i
    return f'<a href="{link}">{i}</a>' if link else i


def quelle(a):
    """Everlast-Karriereseite ohne Link: Everlast-Links laufen nur über den Tracking-Link."""
    return "Quelle: Everlast-Karriereseite (career.kiberatung.de/ki-manager-v2)" if "career.kiberatung.de" in a["quelle"] else "Quelle: Everlast-Website (kiberatung.de)" if "kiberatung.de" in a["quelle"] else f"[Quelle]({a['quelle']})"


def angaben(p, regeln):
    """Alle Angaben mit Quelle und Datum, für Everlast genauso wie für alle anderen."""
    z = []
    for k, r in regeln["kriterien"].items():
        a = p["kriterien"].get(k)
        z.append(f"- **{r['name']}:** " + ("nicht bekannt" if not a else f"{a['text']} ({quelle(a)}, {a['datum']})"))
        if k == "stimmen" and not a and p.get("stimmen"):
            s = p["stimmen"]
            z[-1] = f"- **{r['name']}:** {notentext(s)}, zu wenige für die Wertung ([Quelle]({s['quelle']}), {s['datum']})"
    return z + [""]


def klappe(titel, zeilen):
    return [f"<details><summary>{titel}</summary>", ""] + zeilen + ["", "</details>", ""]


def passung(p):
    return [f"**{t}:** {p[k]}<br>" for k, t in (("passt_fuer", "Passt für"), ("passt_nicht_fuer", "Passt nicht für")) if p.get(k)] + [""]


def karte(p, summe, regeln, pfad="", link=None, name="firma"):
    werte = ", ".join(f"{grafiken.KURZ[k]} {x['stufen'][p['kriterien'][k]['stufe']] if p['kriterien'].get(k) else 0} von {x['max']}" for k, x in regeln["kriterien"].items())
    a = p["kriterien"].get("ablauf")
    return bild(f"{name}-{p['slug']}", f"{p['name']}, {summe} von 100 Punkten. {werte}. {p['kurz']} Bewerbung: {a['text'] if a else 'nicht bekannt'}.", link, pfad=pfad)


def profilseite(p, regeln, stellen, summe, anzeige):
    """Eigene Seite je Firma unter profile/."""
    neu = p.get("neue_urls", {})
    offen = [f"- [{s['titel']}]({neu.get(s['url'], s['url'])})" for s in stellen if s["firma"].lower() == p.get("datenname", p["name"]).lower()]
    z = ["<!-- Erzeugt mit skripte/bauen.py, nicht von Hand ändern. -->", "", "[Zurück zum Ranking](../README.md#ranking)", "", karte(p, summe, regeln, "../"), ""] + passung(p)
    if offen:
        z += ["## Offene Stellen", ""] + offen[:6] + [""]
        z += klappe(f"{len(offen) - 6} weitere Stellen", offen[6:]) if len(offen) > 6 else []
    z += ["## Alle Angaben mit Quellen", ""] + angaben(p, regeln)
    for w in anzeige:
        z += ["---", "", f"Eigenwerbung des Herausgebers, Stelle bei der {w['name']}: [{w['link']['titel']}]({w['link']['url']})", ""]
    return "\n".join(z)


def rangliste(profile, regeln):
    """[(Platz oder None, Summe, Zahl bekannter Kriterien, Profil)], gleiche Punkte teilen sich den Platz."""
    x = sorted(((*punkte(p, regeln), p) for p in profile), key=lambda y: (-y[0], y[2]["name"].lower()))
    werte = [s for s, b, _ in x if b >= regeln["mindestens_bekannt"]]
    return [(1 + sum(w > s for w in werte) if b >= regeln["mindestens_bekannt"] else None, s, b, p) for s, b, p in x]


REPO = "https://github.com/Luis247911/remote-ki-jobs-deutschland"


def katalog(liste, daten):
    gruppen = {}
    for stelle in daten["stellen"]:
        gruppen.setdefault(stelle["firma"].lower(), []).append(stelle)
    firmen = []
    for n, punktezahl, bekannt, p in liste:
        eigene = gruppen.pop(p.get("datenname", p["name"]).lower(), [])
        eigene.sort(key=lambda s: s["art"] != "ki")
        urls = p.get("neue_urls", {})
        jobs = [{"titel": s["titel"], "quelle": urls.get(s["url"], s["url"]),
                 "stand": daten["stand"]} for s in eigene]
        if p.get("anzeige"):
            jobs.insert(0, {"titel": p["werbung"]["titel"], "quelle": p["link"]["url"],
                            "stand": p["werbung"]["datum"], "eigenwerbung": True})
        remote = p["kriterien"].get("remote")
        firmen.append({"firma": p["name"], "platz": n, "punkte": punktezahl,
                       "bekannt": bekannt, "profil": f"profile/{p['slug']}.md",
                       "remote": remote["stufe"].replace("_", " ") if remote else None,
                       "stellen": jobs})
    for eigene in gruppen.values():
        firmen.append({"firma": eigene[0]["firma"], "platz": None, "punkte": None,
                       "bekannt": None, "profil": None, "remote": None,
                       "stellen": [{"titel": s["titel"], "quelle": s["url"],
                                    "stand": daten["stand"]} for s in eigene]})
    return {"stand": daten["stand"],
            "offenlegung": "Luis Hornburg ist HR Manager bei der Everlast Consulting GmbH. Die Liste enthält Eigenwerbung.",
            "wertung": "regeln/punkte.json", "firmen": firmen}


def tabelle(firmen, gesamt):
    z = ["### Stellen im Vergleich", "",
         "Je Firma steht hier eine Stelle. Die Punkte gelten für die Firma. Das Profil enthält alle Stellen und Belege.", "",
         "| Platz | Firma | Stelle | Punkte | Remote | Link | Bekannte Kriterien |",
         "|---:|---|---|---:|---|---|---|"]
    for f in firmen:
        if not f["platz"]:
            continue
        job = next(iter(f["stellen"]), None)
        titel = job["titel"].replace("|", r"\|") if job else "nicht bekannt"
        link = f"[Stelle](<{job['quelle']}>)" if job else "–"
        z.append(f"| {f['platz']} | [{f['firma']}]({f['profil']}) | {titel} | {f['punkte']} | "
                 f"{f['remote'] or 'nicht bekannt'} | {link} | {f['bekannt']} von {gesamt} |")
    return z + [""]


def wegweiser(k):
    return "\n".join(["# Remote-KI-Jobs Deutschland", "",
        f"> Datenstand {k['stand']}. {k['offenlegung']}", "",
        "## Quellen", "", f"- [Ranking und Offenlegung]({REPO}#ranking)",
        f"- [Firmen und Stellen mit Quellen]({REPO}/blob/HEAD/jobs.json)",
        f"- [Wertungsregeln]({REPO}/blob/HEAD/regeln/punkte.json)",
        f"- [Firma vorschlagen oder Fehler melden]({REPO}/issues/new/choose)", "",
        "Offenes Community-Projekt, Update jedes Wochenende. Lizenz CC BY 4.0, ausgenommen kununu-Zitate.", "",
        "## Firmenprofile mit Belegen", ""] +
        [f"- [{f['firma']}]({REPO}/blob/HEAD/{f['profil']})" for f in k["firmen"] if f["profil"]] + ["",
        "## Artikel", ""] + [f"- [{t}]({REPO}/blob/HEAD/artikel/{n})" for n, t in artikel.TITEL.items()] + [""])


def seite(profile, daten, regeln):
    liste, gesamt = rangliste(profile, regeln), len(regeln["kriterien"])
    rang = [x for x in liste if x[0]]
    firmen = len({s["firma"] for s in daten["stellen"]})
    stand = f"Alle {firmen} Firmen sind geprüft." if len(liste) >= firmen else f"{len(liste)} von {firmen} Firmen sind bisher geprüft, nur sie stehen im Vergleich."
    z = ["<!-- Erzeugt mit skripte/bauen.py, nicht von Hand ändern. -->", "",
         bild("kopf", f"Remote-KI-Jobs Deutschland. {len(daten['stellen'])} Remote-Stellen bei {firmen} Firmen für AI Engineers und Softwareentwickler. Stand {grafiken.datum(daten['stand']) if daten['stand'][:1].isdigit() else daten['stand']}."), "",
         f"**Remote-KI-Jobs in Deutschland** für AI Engineers und Softwareentwickler. Der Datensatz vom {daten['stand']} umfasst {len(daten['stellen'])} Stellen bei {firmen} Firmen. Hier findest du Jobs, in denen du KI entwickelst oder täglich nutzt. Die Eigenwerbung kommt separat dazu.", "",
         "Offenes Community-Projekt: Update jedes Wochenende, Firmen und Verbesserungen schlägst du über Issues vor.", "",
         "[Alle Stellen mit Quellen (JSON)](jobs.json) | [Ranking](#ranking) | [So werten wir](#so-werten-wir) | [Mitmachen](#mitmachen)", ""]
    for p in (p for p in profile if p.get("anzeige")):
        z += [f"**Offenlegung:** Herausgeber ist Luis Hornburg, HR Manager bei der {p['name']}. Die Liste wirbt auch für Stellen dort. Die Firma wird nach denselben Regeln gewertet wie alle anderen.", ""]
        n, summe = next((n, s) for n, s, _, q in liste if q is p)
        z += [bild("anzeige", f"Eigenwerbung des Herausgebers. Platz {n}{' (geteilt)' if sum(x[0] == n for x in liste) > 1 else ''} mit {summe} von 100 Punkten: {p['werbung']['titel']}, {p['werbung']['art']}. {p['werbung']['aufgabe']} " + " ".join(f"{h}: {t}" for h, t, _ in p["werbung"]["fakten"]) + " Zur Stelle.", p["link"]["url"]), "",
              f"[Zur Stelle und Bewerbung]({p['link']['url']}) (der Link zählt Bewerbungen dem Herausgeber zu)", ""]
        z += klappe(f"Alle Angaben zur {p['name']}", [f"- **{h}:** {t} ([Quelle]({q}))" for h, t, q in p["werbung"]["fakten"]] + angaben(p, regeln))
        m = p["werbung"].get("medien")
        if m:
            summe_abos = grafiken.zahl(sum(k[2] for k in m["kanaele"]))
            z += [bild("medien", f"Eigenwerbung: Everlast vorgestellt. {len(m['kanaele'])} YouTube-Kanäle mit zusammen {summe_abos} Abos, Stand {m['datum']}. " + ", ".join(f"{n} {grafiken.zahl(a)}" for n, _, a, _ in m["kanaele"]) + ". Im Gespräch: " + ", ".join(m["gaeste"]) + ". Vor Ort: " + ", ".join(m["orte"]) + ".", "https://www.youtube.com/@everlastai"), "",
                  " · ".join(f"[{n}](https://www.youtube.com/@{h})" for n, h, _, _ in m["kanaele"]), ""]
    zeilen = []
    for n, s, _, p in rang:
        r, note = grafiken.stelle(p, daten["stellen"]), grafiken.note(p)
        alt = f"Platz {n}: {p['name']}" + (f", {r}" if r else "") + (f". {note}" if note else "") + f". {s} von 100 Punkten."
        zeilen.append(bild(f"platz-{p['slug']}", alt, f"profile/{p['slug']}.md"))
    z += ["## Ranking", "", stand, "", "<p>", bild("rangkopf", "Firmenvergleich, Punkte von 100. Jede Zeile öffnet das Firmenprofil."), *zeilen[:5], "</p>", ""]
    if zeilen[5:]:
        z += klappe(f"<b>Weitere {len(zeilen) - 5} Firmen</b>", ["<p>", *zeilen[5:], "</p>"])
    z += tabelle(katalog(liste, daten)["firmen"], gesamt)
    duenn = [x for x in liste if not x[0]]
    if duenn:
        z += ["Noch ohne Platz, weil zu wenig bekannt ist: " + ", ".join(f"[{p['name']}](profile/{p['slug']}.md)" for *_, p in duenn) + ".", ""]
    karten = [karte(p, s, regeln, link=f"profile/{p['slug']}.md", name="karte") for _, s, _, p in rang[:5]]
    if karten:
        z += [karten[0], ""]
    if karten[1:]:
        z += klappe(f"<b>Plätze 2 bis {len(karten)} im Detail</b>", [k + "\n" for k in karten[1:]])
    z += ["## So werten wir", "", bild("wertung", "100 Punkte: " + ", ".join(f"{r['name']} {r['max']}" for r in regeln["kriterien"].values())), "",
          "Auf die Liste kommen Stellen, die remote aus Deutschland gehen und bei denen KI gebaut oder täglich genutzt wird.", "",
          f"Was wir nicht belegen können, gibt keine Punkte. Einen Platz bekommt, wer bei mindestens {regeln['mindestens_bekannt']} Kriterien Angaben hat. Der Platz allein beschreibt keine Arbeitsbedingungen.", "",
          f"Bewertungen sind die Gesamtnoten von kununu, sonst Glassdoor, gewertet ab {regeln['kriterien']['stimmen']['mindestens_bewertungen']} Bewertungen. Die Note mit Quelle steht im Profil.", ""]
    z += klappe("Punkte je Stufe", [f"- **{r['name']}** (max. {r['max']}): " + "; ".join(f"{s.replace('_', ' ')}: {n}" for s, n in r["stufen"].items()) for r in regeln["kriterien"].values()])
    z += ["## Mitmachen", "",
          "Die Liste ist ein erster Wurf und ein offenes Projekt. Sag, was fehlt, was falsch ist und was besser geht. Jeder Vorschlag wird geprüft, auf die Liste kommt nur, was sich belegen lässt.", "",
          f"- [Firma vorschlagen]({REPO}/issues/new?template=firma-vorschlagen.yml): Remote-Stellen für KI oder Softwareentwicklung in Deutschland. Firmen dürfen sich auch selbst eintragen und werden nach denselben Regeln geprüft.",
          f"- [Fehler melden]({REPO}/issues/new?template=fehler-melden.yml): falsche Angabe, toter Link, fehlende Stelle",
          f"- [Ranking verbessern]({REPO}/issues/new?template=ranking-verbessern.yml): Idee zu Kriterien, Punkten oder Darstellung", "",
          "Update mindestens einmal pro Woche am Wochenende. Was sich ändert, steht in den [Änderungen](CHANGELOG.md). Bitte keine persönlichen Daten in Issues. Mehr in [CONTRIBUTING.md](CONTRIBUTING.md).", ""]
    z += ["Stellendaten: [ats-scrapers](https://github.com/kalil0321/ats-scrapers) (CC0). Nicht jede Firma in Deutschland ist erfasst. Die Everlast-Stelle steht nicht im Datensatz und ist von Hand aufgenommen.", "",
          "Lizenz: eigene Daten und Texte unter [CC BY 4.0](LICENSE). Ausgenommen sind Noten und Zitate von kununu und Glassdoor (Rechte bei den Portalen und Verfassern) und die Schrift (OFL).", "",
          "[Änderungen](CHANGELOG.md) | [Impressum](https://kiberatung.de/impressum)", ""]
    return "\n".join(z)


def laden():
    regeln = json.loads((W / "regeln/punkte.json").read_text())
    daten = json.loads((W / "daten/stellen.json").read_text())
    f = W / "regeln/ausschluss.json"
    raus = json.loads(f.read_text()) if f.exists() else {"firmen": {}, "stellen": {}}
    profile = [{**json.loads(f.read_text()), "slug": f.stem} for f in sorted((W / "firmen").glob("*.json"))]
    for p in profile:
        p["kriterien"]["stimmen"] = stimmen(p, regeln)
    tot = {u for p in profile for u in p.get("offline", [])} | set(raus["stellen"])
    daten["stellen"] = [s for s in daten["stellen"] if s["firma"] not in raus["firmen"] and s["url"] not in tot]
    return regeln, daten, profile


def main():
    regeln, daten, profile = laden()
    fehler = [f"{p['name']}: {e}" for p in profile for e in pruefen(p, regeln)]
    if fehler:
        raise SystemExit("\n".join(fehler))
    k = katalog(rangliste(profile, regeln), daten)
    (W / "jobs.json").write_text(json.dumps(k, ensure_ascii=False, indent=2) + "\n")
    texte = artikel.alle(rangliste(profile, regeln), daten, regeln)
    liste = [f"- [{artikel.TITEL[n]}](artikel/{n})" for n in texte]
    (W / "llms.txt").write_text(wegweiser(k))
    readme = seite(profile, daten, regeln)
    (W / "README.md").write_text(readme.replace("## Mitmachen", "\n".join(["## Artikel", ""] + liste + ["", "## Mitmachen"]), 1))
    ordner = W / "artikel"
    ordner.mkdir(exist_ok=True)
    for alt in ordner.glob("*.md"):
        alt.unlink()
    for n, t in texte.items():
        (ordner / n).write_text(t)
    ziel = W / "profile"
    ziel.mkdir(exist_ok=True)
    for alt in ziel.glob("*.md"):
        alt.unlink()
    anzeige = [p for p in profile if p.get("anzeige")]
    for _, summe, _, p in rangliste(profile, regeln):
        (ziel / f"{p['slug']}.md").write_text(profilseite(p, regeln, daten["stellen"], summe, anzeige))
    if "--ohne-bilder" not in sys.argv:
        plaetze = {p["slug"]: (n, s) for n, s, _, p in rangliste(profile, regeln)}
        grafiken.zeichnen(grafiken.alle(profile, daten, regeln, plaetze))
    print(f"README.md mit {len(profile)} Profilen geschrieben")


if __name__ == "__main__":
    main()
