#!/usr/bin/env python3
"""Holt firmen- und gesellschaftsrechtliche OGH-Judikatur aus der RIS-OGD-Schnittstelle
und pflegt docs/data/entries.json. Nur Python-Standardbibliothek."""

import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
DATA_FILE = ROOT / "docs" / "data" / "entries.json"

API = "https://data.bka.gv.at/ris/api/v2.6/Judikatur"
PUBLIC_DOC = "https://www.ris.bka.gv.at/Dokument.wxe?Abfrage=Justiz&Dokumentnummer="
START = CONFIG["startdatum"]


def as_list(v):
    if v is None:
        return []
    if isinstance(v, dict) and "item" in v:
        v = v["item"]
    return v if isinstance(v, list) else [v]


def query(params):
    """Alle Seiten einer Abfrage holen."""
    base = {
        "Applikation": "Justiz",
        "Gericht": "OGH",
        "EntscheidungsdatumVon": START,
        "DokumenteProSeite": "OneHundred",
    }
    base.update(params)
    out, page = [], 1
    while True:
        base["Seitennummer"] = str(page)
        url = API + "?" + urllib.parse.urlencode(base)
        for attempt in range(4):
            try:
                with urllib.request.urlopen(url, timeout=90) as r:
                    data = json.load(r)
                break
            except Exception as e:  # Netzwerkfehler: mit Pause erneut versuchen
                if attempt == 3:
                    raise
                print(f"  Wiederhole ({e})", file=sys.stderr)
                time.sleep(5 * (attempt + 1))
        res = data["OgdSearchResult"]
        if "OgdDocumentResults" not in res:
            raise RuntimeError(f"RIS-Fehler bei {url}: {json.dumps(res, ensure_ascii=False)[:500]}")
        docs = as_list(res["OgdDocumentResults"].get("OgdDocumentReference"))
        out += docs
        if len(docs) < 100:
            return out
        page += 1
        time.sleep(0.5)


def norm_matches(norm, rule):
    """Prüft, ob eine RIS-Normangabe (z.B. 'UGB idF ... §283 Abs2') zur Regel passt."""
    parts = norm.split()
    if not parts or parts[0].lower() != rule["gesetz"].lower():
        return False
    bereiche = rule.get("paragraphen")
    if not bereiche:
        return True
    m = re.search(r"§\s*(\d+)", norm) or re.search(r"\s(\d+)", norm)
    if not m:
        return False
    nr = int(m.group(1))
    return any(lo <= nr <= hi for lo, hi in bereiche)


def collect():
    entries = {}

    # --- Rechtssätze über Normen ---
    for rule in CONFIG["normen"]:
        print(f"Rechtssätze Norm {rule['gesetz']}", file=sys.stderr)
        docs = query({
            "Norm": rule["gesetz"],
            "Dokumenttyp.SucheInRechtssaetzen": "True",
            "Dokumenttyp.SucheInEntscheidungstexten": "False",
        })
        for d in docs:
            m = d["Data"]["Metadaten"]
            j = m["Judikatur"]
            if j.get("Dokumenttyp") != "Rechtssatz":
                continue
            normen = [str(n) for n in as_list(j.get("Normen"))]
            treffer = [n for n in normen if norm_matches(n, rule)]
            if not treffer:
                continue
            doc_id = m["Technisch"]["ID"]
            e = entries.get(doc_id)
            if e is None:
                texte = as_list(j.get("Justiz", {}).get("Entscheidungstexte"))
                alle = [t for t in texte if isinstance(t, dict)]
                seit = [
                    {
                        "gz": t.get("Geschaeftszahl", ""),
                        "datum": t.get("Entscheidungsdatum", ""),
                        "art": t.get("Entscheidungsart", ""),
                        "anmerkung": re.sub(r"<br\s*/?>", " · ", t.get("Anmerkung", "") or ""),
                        "url": PUBLIC_DOC + t["DokumentUrl"].split("Dokumentnummer=")[-1] if t.get("DokumentUrl") else "",
                    }
                    for t in alle
                    if (t.get("Entscheidungsdatum") or "") >= START
                ]
                erste = min((t.get("Entscheidungsdatum") or "9999") for t in alle) if alle else ""
                e = entries[doc_id] = {
                    "id": doc_id,
                    "typ": "Rechtssatz",
                    "rsnr": ", ".join(as_list(j.get("Justiz", {}).get("Rechtssatznummern"))),
                    "gz": [t["gz"] for t in seit],
                    "datum": j.get("Entscheidungsdatum", ""),
                    "normen": normen,
                    "schlagworte": j.get("Schlagworte") or "",
                    "fachgebiete": [str(f) for f in as_list(j.get("Justiz", {}).get("Fachgebiete"))],
                    "rs_status": "neu" if erste >= START else "ergänzt",
                    "neue_entscheidungen": seit,
                    "kategorien": [],
                    "treffer": [],
                    "url": PUBLIC_DOC + doc_id,
                }
            if rule["kategorie"] not in e["kategorien"]:
                e["kategorien"].append(rule["kategorie"])
            for t in treffer:
                if t not in e["treffer"]:
                    e["treffer"].append(t)

    # --- Entscheidungstexte über Volltext und Fachgebiet ---
    text_queries = [({"Suchworte": s["wort"]}, s["kategorie"], f"Volltext: {s['wort']}") for s in CONFIG["suchworte"]]
    text_queries += [({"Fachgebiet": f["fachgebiet"]}, f["kategorie"], f"Fachgebiet: {f['fachgebiet']}") for f in CONFIG["fachgebiete"]]
    for params, kat, label in text_queries:
        print(f"Entscheidungen {label}", file=sys.stderr)
        params.update({
            "Dokumenttyp.SucheInRechtssaetzen": "False",
            "Dokumenttyp.SucheInEntscheidungstexten": "True",
        })
        for d in query(params):
            m = d["Data"]["Metadaten"]
            j = m["Judikatur"]
            if j.get("Dokumenttyp") != "Text":
                continue
            gz = "; ".join(as_list(j.get("Geschaeftszahl")))
            if "Ob" not in gz:  # nur Zivilsachen (keine Straf-/Disziplinarsachen)
                continue
            doc_id = m["Technisch"]["ID"]
            e = entries.get(doc_id)
            if e is None:
                e = entries[doc_id] = {
                    "id": doc_id,
                    "typ": "Entscheidung",
                    "gz": [format_gz(g) for g in as_list(j.get("Geschaeftszahl"))],
                    "datum": j.get("Entscheidungsdatum", ""),
                    "normen": [],
                    "schlagworte": j.get("Schlagworte") or "",
                    "fachgebiete": [str(f) for f in as_list(j.get("Justiz", {}).get("Fachgebiete"))],
                    "kategorien": [],
                    "treffer": [],
                    "url": PUBLIC_DOC + doc_id,
                }
            if kat not in e["kategorien"]:
                e["kategorien"].append(kat)
            if label not in e["treffer"]:
                e["treffer"].append(label)
    return entries


def format_gz(gz):
    """'6Ob131/26x' -> '6 Ob 131/26x'"""
    m = re.match(r"^(\d+)\s*([A-Za-z]+)\s*(\d+/\d+[a-z]?)$", gz.strip())
    return f"{m.group(1)} {m.group(2)} {m.group(3)}" if m else gz


def signatur(e):
    if e["typ"] == "Rechtssatz":
        return sorted(t["gz"] for t in e["neue_entscheidungen"])
    return e["id"]


def main():
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    old = {}
    if DATA_FILE.exists():
        old = {e["id"]: e for e in json.loads(DATA_FILE.read_text(encoding="utf-8"))["eintraege"]}

    fresh = collect()
    neu = geaendert = 0
    for doc_id, e in fresh.items():
        prev = old.get(doc_id)
        if prev is None:
            e["erstmals"] = e["aktualisiert"] = now
            neu += 1
        else:
            e["erstmals"] = prev["erstmals"]
            if signatur(prev) != signatur(e):
                e["aktualisiert"] = now
                geaendert += 1
            else:
                e["aktualisiert"] = prev["aktualisiert"]
    # Einträge, die im RIS nicht mehr gefunden werden, bleiben erhalten
    for doc_id, prev in old.items():
        fresh.setdefault(doc_id, prev)

    eintraege = sorted(fresh.values(), key=lambda e: (e["aktualisiert"], e["datum"]), reverse=True)
    changed = neu or geaendert or not DATA_FILE.exists()
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    meta_prev = json.loads(DATA_FILE.read_text(encoding="utf-8")) if DATA_FILE.exists() else {}
    out = {
        "stand": now,
        "letzte_aenderung": now if changed else meta_prev.get("letzte_aenderung", now),
        "startdatum": START,
        "anzahl": len(eintraege),
        "eintraege": eintraege,
    }
    DATA_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    widget = {
        "stand": out["stand"],
        "eintraege": [
            {
                "id": e["id"],
                "typ": e["typ"],
                "titel": e.get("rsnr") if e["typ"] == "Rechtssatz" else ", ".join(e["gz"]),
                "status": e.get("rs_status", ""),
                "datum": e["datum"],
                "kat": e["kategorien"],
                "text": (e["schlagworte"] or "; ".join(e["treffer"]))[:160],
                "url": e["url"],
                "akt": e["aktualisiert"],
            }
            for e in eintraege
        ],
    }
    (DATA_FILE.parent / "widget.json").write_text(json.dumps(widget, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Fertig: {len(eintraege)} Einträge, {neu} neu, {geaendert} ergänzt.")


if __name__ == "__main__":
    main()
