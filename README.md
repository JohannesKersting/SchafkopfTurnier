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
sich das anpassen, mit `BACKUP_DIR` ein zusätzlicher Backup-Ort wie ein USB-Stick (siehe Backup).

## Seiten

| URL | Inhalt |
| --- | --- |
| `/admin` | Turniere anlegen, QR-Codes neu erzeugen und drucken, Cache leeren |
| `/<Turnier>` | Bildschirmansicht: Anleitung, Tische (Karte antippen zeigt ihren QR-Code), Punkteverlauf, Rangliste, Highlights |
| `/<Turnier>/<Tisch>/<Runde>` | Handyansicht für einen Tisch in einer Runde, erreichbar über den QR-Code |

Jeder Tisch hat pro Runde einen eigenen QR-Code. Die Druckseite (`qr/alle.html`) hat einen Zettel pro Tisch
mit den Codes aller Runden, zum Aufkleben auf den Tisch.

## Am Turniertag

**Vorher, zu Hause:** Turnier mit Spielern und Tischen anlegen, die Anleitung einmal auf dem Beamer
durchklicken.

**Vor Ort, vor dem Turnier:**

- Laptop ans Ladegerät, USB-Stick einstecken. Die App so starten, dass der Laptop nicht in den Ruhezustand
  geht, auch nicht beim Zuklappen, und alles zusätzlich auf den Stick sichert:
  `BACKUP_DIR=/media/<Benutzer>/<Stick>/schafkopf systemd-inhibit --what=sleep:idle:handle-lid-switch --why=Schafkopfturnier python app/app.py`
- Ins Turnier-WLAN, im Admin die Basis-URL prüfen und „QR-Codes neu erzeugen“. Die Codes enthalten die IP des
  Laptops in diesem Netz.
- Druckseite öffnen und als PDF speichern, solange der Laptop noch im Turnier-WLAN ist (der WLAN-Code wird
  beim Öffnen aus der aktuellen Verbindung gelesen). Das PDF enthält das WLAN-Passwort, also nicht im
  Projektordner ablegen. Dann zum Drucker wechseln und drucken.
- Mit einem Handy einen Tisch-Code scannen und prüfen, dass die Tischseite aufgeht.

**Während des Turniers:** Ab und zu in die Konsole schauen. Steht dort „Backup nach … fehlgeschlagen“, ist
der Stick weg oder voll; das Eintragen läuft trotzdem weiter.

**Wenn etwas schiefgeht:**

| Problem | Was tun |
| --- | --- |
| Falsches Spiel bemerkt, aber nicht das letzte | Turnierleitung korrigiert die Spiele-Datei (siehe Dateien) |
| Spiele-Datei kaputt oder falsch überschrieben | Passende Kopie aus `backup/` darüberkopieren (siehe Backup) |
| App abgestürzt oder Laptop neu gestartet | App neu starten, die Daten liegen in den Dateien |
| IP des Laptops hat sich geändert | Im Admin „QR-Codes neu erzeugen“, dann auf dem Beamer im Tab Tische „Alle QR-Codes anzeigen“, die Schreiber scannen dort neu |
| Laptop fällt aus | Auf einem anderen Rechner den Turnierordner vom USB-Stick nach `data/` kopieren, die App starten, QR-Codes neu erzeugen und wie bei geänderter IP über den Beamer scannen |

## Anleitung

Tab auf der Turnierseite mit Folien zum Durchblättern (Pfeiltasten, Presenter oder Wischen): erst die Regeln mit den Werten des Turniers
und ausgerechneten Beispielen, dann die Bedienung am Tisch mit Handy-Screenshots. Die Screenshots in
`app/assets/anleitung/` erzeugt ein Skript mit Playwright und dem installierten Google Chrome. Nach Änderungen
an der Tischseite neu ausführen:

```bash
python tools/anleitung_bilder.py
```

**WLAN-Code:** Mit dem Schalter „WLAN-Code dieses Rechners …“ im Admin zeigen die erste Folie der Bedienung
und die Tischzettel einen QR-Code, mit dem sich Handys ins WLAN dieses Rechners einwählen, dazu Name und Passwort.
Beides liest die App unter Linux per `nmcli` bei jedem Aufruf neu aus und speichert es nirgends: Der Link
„QR-Codes drucken“ erzeugt die Druckseite dafür jedes Mal frisch, die Datei `qr/alle.html` bleibt ohne WLAN.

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
  backup/                      # Kopie jedes gespeicherten Stands, siehe Backup
```

**Korrekturen:** In `runde<N>_<Tisch>_spiele.tsv` die betroffene Zeile ändern oder löschen. Die Rangliste
übernimmt das sofort. Die Punkte-Datei wird erst beim nächsten Eintrag an diesem Tisch neu erzeugt.

Einen Tisch in einer Runde zurücksetzen heißt, seine beiden Dateien dieser Runde zu löschen. Danach zeigt
sein QR-Code wieder die Sitzplatz-Auswahl.

## Backup

Jedes Mal, wenn die App eine Spiele-Datei oder `turnier.yaml` schreibt, legt sie eine Kopie mit Zeitstempel in
`data/<Turnier>/backup/` ab, z. B. `2026-12-18_20-31-05-123456_runde1_Ober_spiele.tsv`. So bleibt jeder frühere
Stand erhalten. Der Ordner steht in `.gitignore`. Die Punkte-Dateien werden nicht gesichert, sie werden aus der
Spiele-Datei erzeugt und von der App nicht gelesen.

**Wiederherstellen:** Die passende Kopie unter dem ursprünglichen Namen über die Datei im Turnierordner
kopieren. Die App übernimmt das sofort. Ein offenes Handy an diesem Tisch meldet beim nächsten Eintragen, dass
sich der Tisch geändert hat, und zeigt dann den neuen Stand.

**Zweiter Ort:** Mit `BACKUP_DIR=<Ordner>` spiegelt die App jede geschriebene Datei samt Kopie zusätzlich nach
`<Ordner>/<Turnier>/`, gedacht für einen USB-Stick. Das läuft im Hintergrund: Ein langsamer oder abgezogener
Stick bremst das Eintragen nicht, Fehler stehen nur in der Konsole. Beim Start spiegelt die App einmal den
aktuellen Stand aller Turniere, damit auch schon Vorhandenes auf dem Stick liegt. Fällt der Laptop aus, ist
`<Ordner>/<Turnier>` ein vollständiger Turnierordner, der auf einem anderen Rechner nach `data/` kopiert
werden kann.

## Tests

```bash
pytest -p no:dash tests
```

**Lasttest:** Spielt ein Turnier in voller Größe über die echte Oberfläche durch, alle Tische gleichzeitig,
dazu Beamer und Zuschauer-Handys. Prüft danach, dass jedes Spiel genau einmal und richtig in den Dateien steht
und die Rangliste stimmt, und gibt die Antwortzeiten aus. Optionen mit `--help`.

```bash
python tools/lasttest.py    # 6 Tische, 32 Spiele pro Runde, 2 Runden
```

## Gestaltung

Alles liegt in `app/assets/`, damit die App auch ohne Internet läuft.

- Bootstrap 5.3.6, Farben überschrieben in `theme.css`
- Schriften: [Grenze Gotisch](https://fonts.google.com/specimen/Grenze+Gotisch) und
  [Vollkorn](https://fonts.google.com/specimen/Vollkorn), beide SIL Open Font License
- Farbsymbole: `Bay eichel.svg`, `Bay gras.svg`, `Bay herz.svg` und `Bay schellen.svg` von
  [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Bay_herz.svg), gemeinfrei
