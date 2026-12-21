# OGH · Firmenbuch & Gesellschaftsrecht

Web-App, die firmenbuch- und gesellschaftsrechtliche Entscheidungen und Rechtssätze des OGH aus dem RIS anzeigt
und neue bzw. ergänzte Einträge markiert. Aktualisierung täglich per GitHub Actions.

## Datenauswahl (`config.json`)

* **Rechtssätze** (RIS-Normfeld): FBG; UGB/HGB §§ 1–58 und 277–285; GmbHG, AktG, GenG, PSG, FlexKapGG, SpaltG, UmwG, EU-UmgrG, GesAusG, SEG.
  „neu“ = erste Entscheidung ab Startdatum, „ergänzt“ = älterer Rechtssatz mit neuer Entscheidung ab Startdatum.
* **Entscheidungstexte** (haben im RIS kein Normfeld): Volltextsuche nach Firmenbuchsache, FBG, Firmenbuchgericht,
  GmbHG, AktG, GenG, PSG, FlexKapGG, SpaltG, UmwG sowie RIS-Fachgebiet „Unternehmens-, Gesellschafts- und Wertpapierrecht“;
  nur Zivilsachen (Geschäftszahl mit „Ob“).
* Kategorie **Firmenbuch** = FBG / UGB-Firmenbuchnormen / Firmenbuch-Suchworte; **Gesellschaftsrecht** = Rest.

Änderungen an `config.json` wirken beim nächsten Lauf.

## Betrieb

* `.github/workflows/update.yml` läuft täglich 05:23 UTC und manuell über *Actions → Run workflow*.
* Daten: `docs/data/entries.json`. App: `docs/index.html` (GitHub Pages, Quelle „GitHub Actions“).
* Lokal: `python3 scripts/update.py` (nur Standardbibliothek).
* Gelesen-Status liegt im `localStorage` des jeweiligen Browsers/Geräts.
