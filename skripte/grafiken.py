"""Zeichnet die Grafiken der Seite aus den Daten (HTML, dann Bildschirmfoto mit Chrome) nach grafiken/."""
import datetime as dt
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

W = Path(__file__).resolve().parent.parent
BREIT, MOBIL = 862, 500
KURZ = {"entwicklung": "Entwicklung", "zukunft": "Zukunft", "stimmen": "Bewertungen", "ki_arbeit": "KI im Alltag", "remote": "Remote", "ablauf": "Ablauf"}
MONATE = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()
e = html.escape


def datum(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d.day}. {MONATE[d.month - 1]} {d.year}"


# Eigene Piktogramme für Anzeige, Wertung und Bewerbungsweg
MOTIVE = {
    "entwicklung": '<path d="M1 35Q20 29 30 10L23 11 38 1 39 19 34 13Q25 32 1 35M2 28Q15 20 19 10Q19 27 2 28M14 39Q32 33 43 21Q39 36 14 39"/>',
    "zukunft": '<path d="M31 1Q31 14 45 15Q31 17 30 30Q29 18 16 16Q29 14 31 1M9 5L11 10 16 12 11 13 9 18 8 13 3 12 8 10Z"/><path d="M19 19Q-10 38 20 29Q48 18 42 13 M2 37Q22 34 44 21" stroke="currentColor" fill="none" stroke-width="2.4"/>',
    "stimmen": '<path d="M1 17C1 0 34 -2 34 14Q34 26 15 26L6 32 8 24Q1 23 1 17M16 30Q38 28 38 12Q47 15 46 24Q45 30 39 32L41 40 30 34Q22 35 16 30"/><path fill="var(--fond)" d="M8 13H12V17H8ZM16 13H20V17H16ZM24 13H28V17H24Z"/>',
    "ki_arbeit": '<path d="M21 0Q22 16 39 18Q22 20 21 38Q19 20 2 18Q19 16 21 0M38 1L40 7 46 9 40 11 38 17 36 11 30 9 36 7Z"/>',
    "remote": '<path d="M2 19L25 2 46 17 43 21 25 9 5 23ZM9 23L24 13 40 24V37H9Z"/><path d="M17 25H32V32H17Z" fill="var(--fond)"/>',
    "ablauf": '<path d="M4 35V3H8V35ZM11 5Q17 0 27 5T46 5L42 22Q36 26 26 22T11 22Z"/><path d="M0 36H19" stroke="currentColor" fill="none" stroke-width="3"/>',
    "video": '<path d="M17 2L47 20 17 38V26L28 20 17 14Z M13 5V15L3 10ZM13 18V22H0V18ZM13 25V35L3 30Z"/>',
    "robotik": '<path d="M2 37L6 31H24L27 37ZM7 29L12 12 20 14 18 29ZM19 8L32 14 30 20 17 16Z"/><path d="M36 8L44 9 47 16M30 22L37 29 44 26M30 21L36 8" stroke="currentColor" fill="none" stroke-width="3"/><circle cx="15" cy="11" r="8"/><circle cx="15" cy="11" r="3" fill="var(--fond)"/><circle cx="32" cy="17" r="4"/>',
    "code": '<path d="M2 21L20 6 23 11 11 20 20 25 17 31ZM46 19L29 34 26 29 38 20 29 15 32 9ZM16 39L28 1 32 1 20 39Z"/>',
    "suche": '<path d="M28 25L43 38" stroke="currentColor" fill="none" stroke-width="6"/><circle cx="19" cy="16" r="13" fill="none" stroke="currentColor" stroke-width="4"/><path d="M10 19Q9 9 21 8Z"/>',
    "team": '<circle cx="24" cy="9" r="7"/><circle cx="7" cy="15" r="5"/><circle cx="41" cy="15" r="5"/><path d="M12 37Q12 20 24 20Q36 20 36 37ZM1 34Q0 21 13 23L9 34ZM39 34L35 23Q48 21 47 34Z"/>',
}


def motiv(name):
    return f'<svg aria-hidden="true" class="motiv" viewBox="0 0 48 40" fill="currentColor">{MOTIVE[name]}</svg>'


def schritt(titel):
    for muster, name in [(r"team", "team"), (r"kennen|gespräch|call", "stimmen"),
                         (r"aufgabe|coding|code", "code"), (r"vertief|review", "suche"),
                         (r"angebot|abschluss", "ablauf")]:
        if re.search(muster, titel, re.I):
            return motiv(name)
    return motiv("ki_arbeit")


def wirbel(stellen, geprueft):
    """Pro Stelle eine Sichel. Die Farbe zeigt wie bisher die erfassten Firmen."""
    blaetter = []
    for i, stelle in enumerate(stellen):
        r = 30 + 91 * ((i + .5) / len(stellen)) ** .66
        winkel = i * 137.508
        farbe = "an" if stelle["firma"].lower() in geprueft else ""
        blaetter.append(f'<path class="{farbe}" transform="rotate({winkel:.2f}) translate({r:.2f} 0)" '
                        f'd="M-8 9Q-10 -5 9 -10Q0 -3 -8 9Z"/>')
    return ('<svg class="wirbel" aria-hidden="true" viewBox="-140 -140 280 280">'
            + "".join(blaetter)
            + '<path class="an" d="M0 -21Q2 -2 20 0Q2 2 0 21Q-2 2 -20 0Q-2 -2 0 -21Z"/></svg>')


def kopf(profile, daten):
    geprueft = {p.get("datenname", p["name"]).lower() for p in profile}
    stellen = sorted(daten["stellen"], key=lambda s: s["firma"].lower())
    return f"""<div class="kopf"><div class="stand">Stand {datum(daten['stand'])}</div><h1>Remote-KI-Jobs<br>Deutschland<span>.</span></h1>
<p><b>{len(stellen)} Remote-Stellen</b> bei <b>{len({s['firma'] for s in stellen})} Firmen</b></p><p class="fuer">Für AI Engineers und Softwareentwickler</p>
{wirbel(stellen, geprueft)}</div>"""


def rolle(titel):
    """Stellentitel ohne Zusätze wie (m/w/d), Ort oder Team, höchstens 40 Zeichen."""
    t = re.sub(r"\((Senior)\)", r"\1", titel)
    t = re.sub(r"\([^)]*\)|\*|\b[mwfdx]/[mwfdx]/[mwfdx]\b", "", t)
    t = re.split(r"\s+[|–—-]\s+|\s*\||,\s|\s+mit\s", t)[0]
    t = re.sub(r"\s+", " ", t.replace("Machine Learning", "ML")).strip()
    t = " ".join(w.capitalize() if w.isalpha() and w.isupper() and len(w) > 3 else w for w in t.split())
    while len(t) > 40 or t.split()[-1] in ("/", "&", "für", "for", "und", "and", "oder", "or"):
        t = t.rsplit(" ", 1)[0]
    return t


def stelle(p, stellen):
    """Rolle für die Rangzeile: erste KI-Stelle der Firma, sonst die erste, dazu die Zahl der Stellen."""
    eigene = [s for s in stellen if s["firma"].lower() == p.get("datenname", p["name"]).lower()]
    if not eigene:
        return ""
    r = rolle(next((s for s in eigene if s.get("art") == "ki"), eigene[0])["titel"])
    return f"{r} · {len(eigene)}\u00a0Stellen" if len(eigene) > 1 else r


def pfeil():
    return '<i class="pfeil"></i>'


def rangkopf():
    return '<div class="rangkopf"><h2>Firmenvergleich</h2><span>Punkte von 100</span></div>'


def schritte(a):
    if not a or not a.get("schritte"):
        return '<p class="offen">Die einzelnen Schritte hat die Firma nicht veröffentlicht.</p>' if a else '<p class="offen">Ablauf nicht bekannt.</p>'
    li = "".join(f"<li><b>{e(t)}</b><span>{e(d).replace(' Min.', '&nbsp;Min.')}</span></li>" for t, d in a["schritte"])
    return f'<ol style="--n:{len(a["schritte"])}">{li}</ol>'


def ablauf(a):
    dauer = f'<span>{e(a["dauer"])}</span>' if a and a.get("dauer") else ""
    return f'<div class="ablauf"><div class="zeile"><h3>So läuft die Bewerbung</h3>{dauer}</div>{schritte(a)}</div>'


def medien(p):
    m = p["werbung"]["medien"]
    summe = sum(k[2] for k in m["kanaele"])
    zeilen = "".join(f'<li><span class="kn">{e(n)}</span><span class="kb">{e(b)}</span><b>{zahl(a)}</b></li>' for n, _, a, b in m["kanaele"])
    return f"""<div class="medien"><div class="flag"><b>Eigenwerbung</b> Everlast vorgestellt <time>{datum(m['datum'])}</time></div>
<div class="mkopf"><h2>{len(m['kanaele'])} YouTube-Kanäle</h2><p><strong>{zahl(summe)}</strong> Abos zusammen</p></div>
<ol class="kanaele">{zeilen}</ol>
<div class="netz"><div><h3>{motiv('team')}Im Gespräch</h3><p>{e(', '.join(m['gaeste']))} und viele mehr</p></div>
<div><h3>{motiv('robotik')}Vor Ort</h3><p>{e(', '.join(m['orte']))}</p></div></div></div>"""


def zahl(n):
    return f"{n:,}".replace(",", ".")


def anzeige(p, platz, summe, geteilt=False):
    w = p["werbung"]
    zeichen = [("kununu", "stimmen"), ("End-to-End", "entwicklung"), ("Robotik", "robotik"), ("YouTube", "video"), ("Netzwerk", "team"), ("China", "zukunft")]
    f = "".join(f"<div><h3>{motiv(next((m for k, m in zeichen if k in h), 'ki_arbeit'))}{e(h)}</h3>"
                f"<span>{e(t)}</span></div>" for h, t, _ in w["fakten"])
    return f"""<div class="spot"><div class="flag"><b>Eigenwerbung</b> Herausgeber arbeitet hier · Platz {platz}{" (geteilt)" if geteilt else ""} mit {summe} Punkten <time>{datum(w['datum'])}</time></div>
<h2>{e(w['titel'])}</h2><p class="task"><b>{e(w['art'])}</b> {e(w['aufgabe'])}</p><div class="facts">{f}</div><div class="button">Zur Stelle <i></i></div></div>"""


def note(p):
    s = p.get("stimmen")
    return f"{s['portal']} {str(s['note']).replace('.', ',')}" if s else ""


def rang(p, platz, summe, rolle_):
    return (f'<div class="platz"><em>{platz:02d}</em><div><b>{e(p["name"])}</b><p>{e(rolle_)}</p></div><span>{note(p)}</span>'
            f'<strong style="--p:{summe}%">{summe}</strong>{pfeil()}</div>')


def lauf(a, fuss=""):
    dauer, kopfzeile = (a or {}).get("dauer") or "", "So läuft die Bewerbung"
    if re.match(r"(etwa|rund) \d", dauer):
        kopfzeile, dauer = f"Bewerbung in {dauer}", ""
    if not a:
        liste = '<p class="offen">Ablauf nicht bekannt.</p>'
    elif not a.get("schritte"):
        liste = '<p class="offen">Die einzelnen Schritte hat die Firma nicht veröffentlicht.</p>'
    else:
        li = "".join(f"<li>{schritt(t)}{e(t)}" + (f"<span>{e(d).replace(' Min.', '&nbsp;Min.')}</span>" if d else "") + "</li>" for t, d in a["schritte"])
        liste = f'<ol style="--n:{len(a["schritte"])}">{li}</ol>'
    rechts = f"<span>{e(dauer)}</span>" if dauer else ""
    return f'<div class="lauf"><div class="kz"><h3>{e(kopfzeile)}</h3>{rechts}</div>{liste}{fuss}</div>'


def firma(p, regeln, platz, summe, stelle_=""):
    """Firmenkarte. Mit stelle_ kommt die Fußzeile mit Link-Hinweis dazu (nur in der README)."""
    werte = ""
    for k, x in regeln["kriterien"].items():
        a = p["kriterien"].get(k)
        n = x["stufen"][a["stufe"]] if a else 0
        werte += f'<div>{motiv(k)}{KURZ[k]}<b{"" if a else " class=null"}>{n} / {x["max"]}</b></div>'
    lang = ' class="lang"' if max(map(len, p["name"].split())) > 13 or len(p["name"]) > 20 else ""
    fuss = f'<div class="fuss"><b>{e(stelle_)}</b><div>Profil und Stelle ansehen{pfeil()}</div></div>' if stelle_ else ""
    return f"""<div class="karte"><div class="oben"><div><div class="etikett">{f'Platz {platz}' if platz else 'Ohne Platz'}<span>Firmenprofil</span></div>
<h2{lang}>{e(p['name'])}</h2></div><div class="summe"><b>{summe}</b>/ 100</div><p>{e(p['kurz'])}</p><div class="werte">{werte}</div></div>{lauf(p['kriterien'].get('ablauf'), fuss)}</div>"""


def wertung(regeln):
    t = "".join(f'<div style="--w:{r["max"]}"><strong>{r["max"]}</strong>{motiv(k)}<b>{KURZ[k]}</b></div>' for k, r in regeln["kriterien"].items())
    return f'<div class="wertung"><h2>100 Punkte, sechs Fragen</h2><div class="teile">{t}</div></div>'


def alle(profile, daten, regeln, plaetze):
    """Name -> (HTML, auch als schmale Fassung). Alle Bilder gibt es breit und schmal."""
    b = {"kopf": (kopf(profile, daten), True), "wertung": (wertung(regeln), True), "rangkopf": (rangkopf(), True)}
    oben = sorted((x for x in plaetze.values() if x[0]), key=lambda x: x[0])[:5]
    for p in profile:
        platz, summe = plaetze[p["slug"]]
        if p.get("anzeige"):
            b["anzeige"] = (anzeige(p, platz, summe, sum(x == (platz, summe) for x in plaetze.values()) > 1), True)
            if p["werbung"].get("medien"):
                b["medien"] = (medien(p), True)
        b[f"firma-{p['slug']}"] = (firma(p, regeln, platz, summe), True)
        if platz:
            b[f"platz-{p['slug']}"] = (rang(p, platz, summe, stelle(p, daten["stellen"])), True)
        if platz and (platz, summe) in oben:
            b[f"karte-{p['slug']}"] = (firma(p, regeln, platz, summe, stelle(p, daten["stellen"]) or "Offene Stellen"), True)
    return b


def chrome():
    for c in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "google-chrome", "chromium", "chromium-browser"):
        if shutil.which(c):
            return shutil.which(c)
    raise SystemExit("Chrome fehlt, Grafiken nicht gezeichnet")


def zeichnen(bloecke):
    ziel, programm = W / "grafiken", chrome()
    ziel.mkdir(exist_ok=True)
    seite = '<!doctype html><html lang="de"><meta charset="utf-8"><base href="{}/"><link rel="stylesheet" href="stil.css"><body class="{}">{}</body></html>'
    with tempfile.TemporaryDirectory() as tmp:
        def lauf(name, *arg):
            befehl = [programm, "--headless=new", f"--user-data-dir={tmp}/{name}", "--no-first-run", "--hide-scrollbars", "--force-color-profile=srgb",
                      "--allow-file-access-from-files", "--virtual-time-budget=4000", *arg]
            for versuch in (1, 2):  # bei voller Maschine hängt Chrome manchmal, ein zweiter Versuch reicht
                try:
                    return subprocess.run(befehl, capture_output=True, text=True, timeout=90).stdout
                except subprocess.TimeoutExpired:
                    if versuch == 2:
                        raise

        def eins(auftrag):
            name, inhalt, breite = auftrag
            f = Path(tmp) / f"{name}.html"
            js = '<script>document.fonts.ready.then(()=>{let k=document.body.firstElementChild;document.title="H"+Math.floor(k.getBoundingClientRect().height)+"B"+Math.max(...[...document.querySelectorAll("*")].map(x=>Math.ceil(x.getBoundingClientRect().right)))})</script>'
            f.write_text(seite.format((W / "skripte").as_uri(), "schmal" if breite == MOBIL else "breit", inhalt + js))
            h, b = map(int, re.search(r"<title>H(\d+)B(\d+)", lauf(name, f"--window-size={breite},2000", "--dump-dom", f.as_uri())).groups())
            if b > breite:
                print(f"Achtung, {name}: Inhalt {b - breite} px zu breit")
            lauf(name, f"--window-size={breite},{h}", "--force-device-scale-factor=2", f"--screenshot={ziel / name}.png", f.as_uri())
            return f"{name}.png"

        auftraege = [(n, h, BREIT) for n, (h, _) in bloecke.items()] + [(f"{n}-schmal", h, MOBIL) for n, (h, s) in bloecke.items() if s]
        with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as ex:
            fertig = set(ex.map(eins, auftraege))
    for alt in ziel.glob("*.png"):
        if alt.name not in fertig:
            alt.unlink()
    print(f"{len(fertig)} Grafiken gezeichnet")
