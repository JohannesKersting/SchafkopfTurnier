# Schafkopf Turnier

Kleine Dash-App, um bei einem Schafkopfturnier die Punkte pro Tisch per Handy einzutragen.
Alle Daten liegen als Dateien in `data/`, eine Datenbank gibt es nicht.

## Starten

```bash
conda env create -f environment.yaml
conda activate SchafkopfTunier
python app/app.py
```

Die App läuft auf Port 8050 und ist im lokalen Netz erreichbar. Mit `PORT`, `DATA_DIR` und `DEBUG=True` lässt
sich das anpassen.

## Seiten

| URL | Inhalt |
| --- | --- |
| `/admin` | Turniere anlegen, QR-Codes neu erzeugen und drucken, Cache leeren |
| `/<Turnier>` | Bildschirmansicht: Rangliste, Punkteverlauf, Tische (Karte antippen zeigt ihren QR-Code) |
| `/<Turnier>/<Tisch>/<Runde>` | Handyansicht für einen Tisch in einer Runde, erreichbar über den QR-Code |

Jeder Tisch hat pro Runde einen eigenen QR-Code. Die Druckseite (`qr/alle.html`) hat einen Zettel pro Tisch
mit den Codes aller Runden, zum Aufkleben auf den Tisch.

## Wertung

Ein Spiel kostet jeden Gegenspieler Grundtarif (Sauspiel oder Solo/Wenz) plus je Schneider-Stufe und
Laufendem den eingestellten Tarif. Beim Solo bekommt bzw. zahlt der Solist das Dreifache.

- **Tout** (Solo, Wenz): `Tout-Faktor × (Grundtarif + Laufende)`, Schneider und Schwarz zählen nicht extra.
- **Sie** (nur Solo, immer gewonnen): `Sie-Faktor × (Grundtarif + 8 Laufende)`.

Die Faktoren (Standard 2 und 4) werden beim Erstellen des Turniers festgelegt. Ein gewonnenes Solo mit allen
8 Laufenden ist immer ein Sie, die Eingabe am Tisch wählt das eine automatisch mit dem anderen aus.

## Dateien

```
data/<Turnier>/
  turnier.yaml                 # Konfiguration, darf von Hand bearbeitet werden
  qr/<Tisch>_runde<N>.png      # QR-Code je Tisch und Runde
  qr/alle.html                 # Druckseite, ein Zettel pro Tisch
  runde1_<Tisch>_spiele.tsv    # ein Spiel pro Zeile, Punkteänderung je Spieler
  runde1_<Tisch>_punkte.tsv    # laufender Punktestand, wird aus der Spiele-Datei erzeugt
```

**Korrekturen:** In `runde<N>_<Tisch>_spiele.tsv` die betroffene Zeile ändern oder löschen. Die Rangliste
übernimmt das sofort. Die Punkte-Datei wird erst beim nächsten Eintrag an diesem Tisch neu erzeugt.

Einen Tisch in einer Runde zurücksetzen heißt, seine beiden Dateien dieser Runde zu löschen. Danach zeigt
sein QR-Code wieder die Sitzplatz-Auswahl.

## Tests

```bash
pytest -p no:dash tests
```

## Gestaltung

Alles liegt in `app/assets/`, damit die App auch ohne Internet läuft.

- Bootstrap 5.3.6, Farben überschrieben in `theme.css`
- Schriften: [Grenze Gotisch](https://fonts.google.com/specimen/Grenze+Gotisch) und
  [Vollkorn](https://fonts.google.com/specimen/Vollkorn), beide SIL Open Font License
- Farbsymbole: `Bay eichel.svg`, `Bay gras.svg`, `Bay herz.svg` und `Bay schellen.svg` von
  [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Bay_herz.svg), gemeinfrei
