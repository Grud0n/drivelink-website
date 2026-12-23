# DriveLink – App für Autotreffen und gemeinsame Ausfahrten

Quellcode der Website [drivelink-app.de](https://drivelink-app.de/). DriveLink ist eine kostenlose iPhone-App: Autotreffen in der Nähe finden, Routen planen, in der Gruppe abstimmen und als Kolonne mit Live-Karte fahren.

- **App laden:** [DriveLink im App Store](https://apps.apple.com/de/app/drivelink-carmeets-spots/id6761045574)
- **Termine:** [Autotreffen 2027](https://drivelink-app.de/autotreffen-termine.html) · [Autotreffen in Sachsen](https://drivelink-app.de/autotreffen-sachsen.html)
- **Mehr:** [Autotreffen finden](https://drivelink-app.de/autotreffen-finden.html) · [Gemeinsame Ausfahrten](https://drivelink-app.de/gemeinsame-ausfahrten.html) · [Apps im Vergleich](https://drivelink-app.de/autotreffen-app-vergleich.html) · [FAQ](https://drivelink-app.de/faq.html)
- **Instagram:** [@drivelink.app](https://www.instagram.com/drivelink.app/)

*DriveLink is a free iPhone app for car meets and group drives, made in Dresden, Germany. [English version](https://drivelink-app.de/en/)*

## Entwicklung

Statische Seiten ohne Framework, gehostet über GitHub Pages (Branch `main`, Ordner `/`). Lokal ansehen: `python3 -m http.server 8000`.

Die Terminseiten werden erzeugt, nicht von Hand bearbeitet:

1. Treffen in `_tools/termine.json` eintragen, nur mit Bestätigung des Veranstalters
2. `python3 _tools/build.py` baut Kalender, Sachsen-Seite, Einzelseiten, App-Vergleich und Sitemap
3. Nach dem Veröffentlichen: `python3 _tools/indexnow.py` meldet geänderte Seiten an Bing
