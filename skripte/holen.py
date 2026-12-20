"""Filtert den offenen Datensatz von ats-scrapers auf passende Stellen in Deutschland. Ohne KI."""
import csv, datetime as dt, hashlib, json, re, subprocess, sys, tempfile, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

W = Path(__file__).resolve().parent.parent
csv.field_size_limit(10**9)


def remote_beleg(x, f):
    """Manche Quellen (Personio, Softgarden) füllen das Remote-Feld nicht. Dann zählt nur ein klarer Satz im Text."""
    art = (x.get("workplace_type") or "").lower()
    if (x.get("is_remote") or "").lower() == "true" or art == "remote":
        return "feld"
    if art in ("onsite", "hybrid"):
        return None
    text = " ".join(x.get(k) or "" for k in ("title", "location", "description"))
    return "text" if re.search(f["remote_im_text"], text, re.I) else None


def widerspruch(text, f):
    """Grund, warum eine als remote markierte Stelle laut Anzeigentext doch nicht passt, sonst None."""
    if re.search(f["vermittler_im_text"], text, re.I):
        return "Vermittler"
    if not re.search(f["remote_bestaetigt"], text, re.I):
        return "Remote im Text nicht bestätigt"
    if re.search(f["hybrid_im_text"], text, re.I) and not re.search(f["voll_remote_im_text"], text, re.I):
        return "hybrid"
    return None


def passt(x, f, heute):
    """Gibt 'ki', 'entwicklung' oder None zurück."""
    ort = (x.get("location") or "") + (x.get("locations") or "")
    if (x.get("country_iso") or "").upper() not in ("DE", "DEU") and not re.search("germany|deutschland", ort, re.I):
        return None
    if not remote_beleg(x, f):
        return None
    t = x.get("title") or ""
    if re.search(f["titel_ausschliessen"], t, re.I) or re.search(f["firma_ausschliessen"], x.get("company") or "", re.I):
        return None
    d = (x.get("posted_at") or "")[:10]
    if d and d < (heute - dt.timedelta(days=f["max_alter_tage"])).isoformat():
        return None
    if widerspruch(" ".join(x.get(k) or "" for k in ("title", "location", "description")), f):
        return None
    if re.search(f["ki_im_titel"], t, re.I) and re.search(f["technik_im_titel"], t, re.I):
        return "ki"
    if re.search(f["entwicklung_im_titel"], t, re.I) and re.search(f["ki_werkzeug_im_text"], x.get("description") or "", re.I):
        return "entwicklung"
    return None


def laden(url, pruefsumme, ziel):
    """Lädt mit curl und setzt nach Verbindungsabbruch an derselben Stelle fort."""
    for _ in range(15):
        if subprocess.run(["curl", "-sSfL", "-C", "-", "--connect-timeout", "30", "--speed-limit", "1000", "--speed-time", "60",
                           "-o", str(ziel), url], stderr=subprocess.DEVNULL).returncode == 0:
            break
        time.sleep(3)
    h = hashlib.sha256()
    with open(ziel, "rb") as d:
        for block in iter(lambda: d.read(1 << 20), b""):
            h.update(block)
    if h.hexdigest() != pruefsumme:
        raise RuntimeError(f"Prüfsumme falsch: {url}")


def lesen(quelle, info, f, heute):
    with tempfile.TemporaryDirectory() as tmp:
        ziel = Path(tmp) / "jobs.csv"
        laden(info["csv"], info["sha256"], ziel)
        n, treffer = 0, []
        with open(ziel, encoding="utf-8", errors="replace", newline="") as d:
            for x in csv.DictReader(d):
                n += 1
                art = passt(x, f, heute)
                if art:
                    treffer.append((art, x))
    return quelle, n, treffer


def main():
    f, heute = json.loads((W / "regeln/filter.json").read_text()), dt.date.today()
    with urllib.request.urlopen(urllib.request.Request(f["manifest"], headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
        m = json.load(r)
    ziel = W / "daten/stellen.json"
    alt = {s["id"]: s for s in json.loads(ziel.read_text())["stellen"]} if ziel.exists() else {}
    stellen, gesehen, start = [], set(), time.time()
    with ThreadPoolExecutor(3) as p:
        # Bricht eine Quelle ab, wirft map hier: lieber kein neuer Stand als ein halber.
        for q, n, treffer in p.map(lambda q: lesen(q, m["by_ats"][q], f, heute), f["quellen"]):
            print(f"{q}: {n} gelesen, {len(treffer)} passend", flush=True)
            for art, x in treffer:
                key = (x["company"].lower(), x["title"].lower())
                if key in gesehen:
                    continue
                gesehen.add(key)
                i = hashlib.sha1(x["url"].encode()).hexdigest()[:12]
                text = x.get("description") or ""
                h = hashlib.sha1((x["title"] + text).encode()).hexdigest()[:12]
                v = alt.get(i, {})
                stellen.append({"id": i, "firma": x["company"], "titel": x["title"], "art": art, "ort": x["location"], "remote_beleg": remote_beleg(x, f),
                                "veroeffentlicht": (x.get("posted_at") or "")[:10] or None,
                                "url": x["url"], "quelle": q, "erstmals": v.get("erstmals", heute.isoformat()),
                                "pruefsumme": h, "neu": v.get("pruefsumme") != h})
                (W / "daten/roh").mkdir(parents=True, exist_ok=True)
                (W / f"daten/roh/{i}.txt").write_text(f"{x['company']}\n{x['title']}\n{x['url']}\n\n{text}")
    stellen.sort(key=lambda s: (s["firma"].lower(), s["titel"]))
    ziel.write_text(json.dumps({"stand": m["generated_at"][:10], "stellen": stellen}, ensure_ascii=False, indent=1) + "\n")
    print(f"{len(stellen)} Stellen, {len({s['firma'] for s in stellen})} Firmen, {sum(s['neu'] for s in stellen)} neu, {time.time()-start:.0f} s")


if __name__ == "__main__":
    sys.exit(main())
