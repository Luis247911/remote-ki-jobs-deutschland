"""Prüft die Firmenprofile, rechnet die Punkte nach regeln/punkte.json und schreibt README.md und die Grafiken. Mit --ohne-bilder nur README.md."""
import json
import sys
from html import escape
from pathlib import Path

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
    return "Quelle: Everlast-Karriereseite KI-Manager" if "kiberatung.de" in a["quelle"] else f"[Quelle]({a['quelle']})"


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


def seite(profile, daten, regeln):
    liste, gesamt = rangliste(profile, regeln), len(regeln["kriterien"])
    rang = [x for x in liste if x[0]]
    firmen = len({s["firma"] for s in daten["stellen"]})
    stand = f"Alle {firmen} Firmen sind geprüft." if len(liste) >= firmen else f"{len(liste)} von {firmen} Firmen sind bisher geprüft, nur sie stehen im Vergleich."
    z = ["<!-- Erzeugt mit skripte/bauen.py, nicht von Hand ändern. -->", "",
         bild("kopf", f"Remote-KI-Jobs Deutschland. {len(daten['stellen'])} Remote-Stellen bei {firmen} Firmen für AI Engineers und Softwareentwickler. Stand {grafiken.datum(daten['stand']) if daten['stand'][:1].isdigit() else daten['stand']}."), "",
         "[Ranking](#ranking) | [So werten wir](#so-werten-wir) | [Fehler melden](../../issues)", ""]
    for p in (p for p in profile if p.get("anzeige")):
        z += [f"**Offenlegung:** Herausgeber ist Luis Hornburg, Recruiter bei der {p['name']}. Die Liste wirbt auch für Stellen dort. Die Firma wird nach denselben Regeln gewertet wie alle anderen.", ""]
        n, summe = next((n, s) for n, s, _, q in liste if q is p)
        z += [bild("anzeige", f"Eigenwerbung des Herausgebers. Platz {n} mit {summe} von 100 Punkten: {p['werbung']['titel']}, {p['werbung']['art']}. {p['werbung']['aufgabe']} " + " ".join(f"{h}: {t}" for h, t, _ in p["werbung"]["fakten"]) + " Zur Stelle.", p["link"]["url"]), "",
              f"[Zur Stelle und Bewerbung]({p['link']['url']}) (der Link zählt Bewerbungen dem Herausgeber zu)", ""]
        z += klappe(f"Alle Angaben zur {p['name']}", [f"- **{h}:** {t} ([Quelle]({q}))" for h, t, q in p["werbung"]["fakten"]] + [f"- {x}" for x in p["werbung"].get("belege", [])] + angaben(p, regeln))
    zeilen = []
    for n, s, _, p in rang:
        r, note = grafiken.stelle(p, daten["stellen"]), grafiken.note(p)
        alt = f"Platz {n}: {p['name']}" + (f", {r}" if r else "") + (f". {note}" if note else "") + f". {s} von 100 Punkten."
        zeilen.append(bild(f"platz-{p['slug']}", alt, f"profile/{p['slug']}.md"))
    z += ["## Ranking", "", stand, "", "<p>", bild("rangkopf", "Firmenvergleich, Punkte von 100. Jede Zeile öffnet das Firmenprofil."), *zeilen[:5], "</p>", ""]
    if zeilen[5:]:
        z += klappe(f"<b>Weitere {len(zeilen) - 5} Firmen</b>", ["<p>", *zeilen[5:], "</p>"])
    z += klappe("Ranking als Tabelle", ["| Platz | Firma | Punkte | Bekannte Kriterien |", "|---|---|---|---|"] + [f"| {n} | [{p['name']}](profile/{p['slug']}.md) | {s} | {b} von {gesamt} |" for n, s, b, p in rang])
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
    z += ["Stellendaten: [ats-scrapers](https://github.com/kalil0321/ats-scrapers) (CC0). Nicht jede Firma in Deutschland ist erfasst. Die Everlast-Stelle steht nicht im Datensatz und ist von Hand aufgenommen. Fehler gefunden? Bitte als Issue melden, ohne persönliche Daten.", "", "[Änderungen](CHANGELOG.md) | [Impressum](https://kiberatung.de/impressum)", ""]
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
    (W / "README.md").write_text(seite(profile, daten, regeln))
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
