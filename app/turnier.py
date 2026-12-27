"""Turnier-Konfiguration und Tisch-Dateien. Die Dateien sind die einzige Datenquelle,
gelesene Dateien werden anhand ihres Änderungszeitpunkts im Speicher gecacht."""

import csv
import hashlib
import io
import json
import os
import queue
import re
import shutil
import threading
import traceback
from dataclasses import dataclass, field, asdict
from datetime import datetime

import yaml

import einstellungen
import wertung

CONFIG_DATEI = "turnier.yaml"
BACKUP_ORDNER = "backup"
TRENNZEICHEN = "\t"
SPIELE_SPALTEN = ["spiel", "geber", "spielart", "stufe", "laufende", "spieler", "herzsolo"]
PROTOKOLL_SPALTEN = ["zeit", "aktion", "spiel", "vorher", "nachher", "grund"]
STANDARD_TARIFE = {"sauspiel": 1, "solo": 2, "schneider": 1, "laufende": 1, "tout": 2, "sie": 4}
RESERVIERTE_NAMEN = {"admin", "assets"}

_schreib_lock = threading.Lock()
_cache: dict[str, tuple[tuple[int, int, int], object]] = {}


class TurnierFehler(Exception):
    """Fehler, die dem Benutzer angezeigt werden."""


class DateiFehler(TurnierFehler):
    """Eine Datei lässt sich nicht lesen, z.B. nach einem Fehler beim Bearbeiten von Hand."""


def cache_leeren() -> None:
    _cache.clear()


def _gecacht(pfad: str, lader):
    """Liefert lader(pfad), liest die Datei aber nur neu, wenn sie sich geändert hat."""
    try:
        stat = os.stat(pfad)
    except FileNotFoundError:
        _cache.pop(pfad, None)
        return None
    version = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
    eintrag = _cache.get(pfad)
    if eintrag and eintrag[0] == version:
        return eintrag[1]
    wert = lader(pfad)
    _cache[pfad] = (version, wert)
    return wert


def _letzter_lesbarer(pfad: str, lader):
    """Wie _gecacht, aber ohne Fehler: Ist die Datei gerade kaputt, gilt der letzte lesbare Stand, sonst None.
    So reißt eine kaputte Datei nicht die Seiten mit, die alle Tische zeigen."""
    try:
        return _gecacht(pfad, lader)
    except DateiFehler:
        eintrag = _cache.get(pfad)
        return eintrag[1] if eintrag else None


def _lesefehler(pfad: str, lader) -> str | None:
    try:
        _gecacht(pfad, lader)
    except DateiFehler as e:
        return str(e)
    return None


def _versionen(pfade: list[str]) -> str:
    """Kennung für den Stand einiger Dateien, fehlende zählen mit."""
    versionen = []
    for pfad in pfade:
        try:
            stat = os.stat(pfad)
            versionen.append((stat.st_mtime_ns, stat.st_size, stat.st_ino))
        except OSError:
            versionen.append(None)
    return str(versionen)


def _atomar_schreiben(pfad: str, inhalt: str, sichern: bool = True) -> None:
    """Schreibt erst eine temporäre Datei und ersetzt dann die alte in einem Schritt, so ist die Datei nie halb
    geschrieben. fsync sorgt dafür, dass der Inhalt auch nach Stromausfall auf der Platte ist."""
    tmp = pfad + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(inhalt)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, pfad)
    if sichern:
        _sichern(pfad, inhalt)


def _sichern(pfad: str, inhalt: str) -> None:
    """Kopie mit Zeitstempel in <Turnier>/backup/, jeder frühere Stand bleibt so erhalten. Mit BACKUP_DIR
    zusätzlich im Hintergrund dorthin gespiegelt. Ein Fehler beim Sichern verhindert nie das Speichern."""
    ordner, datei = os.path.split(pfad)
    kopie = os.path.join(ordner, BACKUP_ORDNER, f"{datetime.now():%Y-%m-%d_%H-%M-%S-%f}_{datei}")
    try:
        os.makedirs(os.path.dirname(kopie), exist_ok=True)
        with open(kopie, "w", encoding="utf-8", newline="") as f:
            f.write(inhalt)
    except OSError:
        traceback.print_exc()
    if einstellungen.BACKUP_DIR:
        _spiegel_auftraege.put((einstellungen.BACKUP_DIR, pfad, kopie))
        _spiegel_starten()


_spiegel_auftraege: "queue.Queue[tuple[str, str, str]]" = queue.Queue()
_spiegel_thread: threading.Thread | None = None


_spiegel_lock = threading.Lock()


def _spiegel_starten() -> None:
    global _spiegel_thread
    with _spiegel_lock:
        if _spiegel_thread is None or not _spiegel_thread.is_alive():
            _spiegel_thread = threading.Thread(target=_spiegeln, daemon=True, name="backup-spiegel")
            _spiegel_thread.start()


def _spiegeln() -> None:
    """Arbeitet die Aufträge der Reihe nach ab: aktuelle Datei und Backup-Kopie nach BACKUP_DIR/<Turnier>/.
    Ein langsamer oder abgezogener Stick bremst so das Eintragen nicht."""
    while True:
        ziel_basis, pfad, kopie = _spiegel_auftraege.get()
        try:
            turnier_ordner = os.path.dirname(pfad)
            ziel = os.path.join(ziel_basis, os.path.basename(turnier_ordner))
            os.makedirs(os.path.join(ziel, BACKUP_ORDNER), exist_ok=True)
            shutil.copyfile(pfad, os.path.join(ziel, os.path.basename(pfad)))
            if os.path.exists(kopie):
                shutil.copyfile(kopie, os.path.join(ziel, BACKUP_ORDNER, os.path.basename(kopie)))
        except OSError as e:
            print(f"Backup nach {ziel_basis} fehlgeschlagen: {e}", flush=True)
        finally:
            _spiegel_auftraege.task_done()


def alles_spiegeln() -> None:
    """Beim Start: aktuellen Stand aller Turniere nach BACKUP_DIR, damit dort auch steht, was vorher geschrieben
    wurde (turnier.yaml, schon gespielte Runden)."""
    if not einstellungen.BACKUP_DIR:
        return
    for name in turnier_liste():
        ordner = os.path.join(einstellungen.DATA_DIR, name)
        for datei in sorted(os.listdir(ordner)):
            if datei == CONFIG_DATEI or datei.endswith(("_spiele.tsv", "_protokoll.tsv")):
                _spiegel_auftraege.put((einstellungen.BACKUP_DIR, os.path.join(ordner, datei), ""))
    _spiegel_starten()


def spiegel_abwarten() -> None:
    """Wartet, bis alle Kopien nach BACKUP_DIR geschrieben sind (für Tests)."""
    _spiegel_auftraege.join()


def name_fehler(name: str, art: str) -> str | None:
    """Prüft Turnier-, Tisch- oder Spielernamen. Gibt eine Fehlermeldung oder None zurück."""
    if not name:
        return f"{art} dürfen nicht leer sein."
    if re.search(r"[/\\]", name):
        return f"{art} dürfen keine '/' oder '\\' enthalten."
    if name.startswith((".", "_")):
        return f"{art} dürfen nicht mit '.' oder '_' beginnen."
    return None


def turnier_liste() -> list[str]:
    if not os.path.isdir(einstellungen.DATA_DIR):
        return []
    return sorted(n for n in os.listdir(einstellungen.DATA_DIR)
                  if os.path.isfile(os.path.join(einstellungen.DATA_DIR, n, CONFIG_DATEI)))


@dataclass
class Tischrunde:
    """Eine Runde an einem Tisch: Sitzordnung und alle bisher gespielten Spiele."""
    runde: int
    tisch: str
    spieler: list[str]
    spiele: list[dict] = field(default_factory=list)

    @property
    def naechstes_spiel(self) -> int:
        return len(self.spiele) + 1

    def nummerieren(self) -> None:
        """Nummer und Geber ergeben sich immer aus der Position, so gibt es nach Korrekturen keine Lücken."""
        for nr, spiel in enumerate(self.spiele, start=1):
            spiel["spiel"] = nr
            spiel["geber"] = wertung.geber(self.spieler, nr)

    def kennungen(self) -> list[str]:
        """Eintrag n steht für den Inhalt der ersten n Spiele (0 = nur die Sitzordnung). Damit lässt sich
        erkennen, ob sich ein Spiel oder eines davor geändert hat, während dahinter weitergespielt wird."""
        h = hashlib.sha256(json.dumps(self.spieler).encode())
        kennungen = [h.hexdigest()[:16]]
        for spiel in self.spiele:
            h.update(json.dumps(spiel, sort_keys=True).encode())
            kennungen.append(h.hexdigest()[:16])
        return kennungen

    def punkte_verlauf(self, startpunkte: int) -> list[dict[str, int]]:
        """Punktestand nach jedem Spiel, Index 0 = Startpunkte."""
        stand = {s: startpunkte for s in self.spieler}
        verlauf = [dict(stand)]
        for spiel in self.spiele:
            for s in self.spieler:
                stand[s] += spiel["punkte"][s]
            verlauf.append(dict(stand))
        return verlauf


@dataclass
class Turnier:
    name: str
    runden: int
    spiele_pro_runde: int
    startpunkte: int
    tische: list[str]
    spieler: list[str]
    tarife: dict = field(default_factory=lambda: dict(STANDARD_TARIFE))
    zusammenwerfen_erlaubt: bool = False
    basis_url: str = ""
    wlan_qr_zeigen: bool = False  # WLAN-Code in der Anleitung, siehe wlan.py

    # --- Konfiguration ---

    @property
    def pfad(self) -> str:
        return os.path.join(einstellungen.DATA_DIR, self.name)

    @classmethod
    def laden(cls, name: str) -> "Turnier | None":
        if name_fehler(name, "Turniere"):
            return None
        return _letzter_lesbarer(os.path.join(einstellungen.DATA_DIR, name, CONFIG_DATEI), cls._aus_datei)

    @classmethod
    def config_fehler(cls, name: str) -> str | None:
        """Meldung, wenn sich die turnier.yaml gerade nicht lesen lässt."""
        return _lesefehler(os.path.join(einstellungen.DATA_DIR, name, CONFIG_DATEI), cls._aus_datei)

    @classmethod
    def _aus_datei(cls, pfad: str) -> "Turnier":
        try:
            with open(pfad, encoding="utf-8") as f:
                daten = yaml.safe_load(f)
            daten["name"] = os.path.basename(os.path.dirname(pfad))
            daten["tische"] = [str(t) for t in daten["tische"]]
            daten["spieler"] = [str(s) for s in daten["spieler"]]
            daten["tarife"] = {**STANDARD_TARIFE, **(daten.get("tarife") or {})}
            return cls(**daten)
        except (OSError, yaml.YAMLError, ValueError, KeyError, TypeError) as e:
            raise DateiFehler(f"{CONFIG_DATEI} lässt sich nicht lesen: {e}") from e

    def speichern(self) -> None:
        inhalt = yaml.safe_dump(asdict(self), allow_unicode=True, sort_keys=False)
        _atomar_schreiben(os.path.join(self.pfad, CONFIG_DATEI), inhalt)

    def erstellen(self) -> None:
        if fehler := name_fehler(self.name, "Turniernamen"):
            raise TurnierFehler(fehler)
        if self.name.lower() in RESERVIERTE_NAMEN:
            raise TurnierFehler(f"Der Name '{self.name}' ist reserviert.")
        os.makedirs(einstellungen.DATA_DIR, exist_ok=True)
        try:
            os.mkdir(self.pfad)
        except FileExistsError:
            raise TurnierFehler("Dieser Name ist bereits vergeben.")
        self.speichern()

    def __str__(self):
        return (f"{self.name}: {self.runden} Runden mit {self.spiele_pro_runde} Spielen pro Runde "
                f"an {len(self.tische)} Tischen mit {len(self.spieler)} Spielern.")

    # --- Tisch-Dateien ---

    def tisch_datei(self, runde: int, tisch: str, art: str) -> str:
        return os.path.join(self.pfad, f"runde{runde}_{tisch}_{art}.tsv")

    def tischrunde(self, runde: int, tisch: str) -> Tischrunde | None:
        """None, wenn der Tisch nicht angelegt ist. Bei einer kaputten Datei der letzte lesbare Stand, falls es einen
        gibt (siehe tisch_fehler); Schreiben ist dann nicht möglich, weil dabei immer die Datei selbst gelesen wird."""
        return _letzter_lesbarer(self.tisch_datei(runde, tisch, "spiele"),
                                 lambda pfad: _spiele_lesen(pfad, runde, tisch))

    def tisch_fehler(self, runde: int, tisch: str) -> str | None:
        """Meldung, wenn sich die Spiele-Datei gerade nicht lesen lässt."""
        return _lesefehler(self.tisch_datei(runde, tisch, "spiele"), lambda pfad: _spiele_lesen(pfad, runde, tisch))

    def dateifehler(self) -> list[str]:
        """Meldungen zu allen Dateien des Turniers, die sich gerade nicht lesen lassen."""
        meldungen = [self.config_fehler(self.name)]
        meldungen += [self.tisch_fehler(runde, tisch) for runde in range(1, self.runden + 1) for tisch in self.tische]
        return [m for m in meldungen if m]

    def tisch_stand(self, runde: int, tisch: str) -> str:
        """Wie datenstand, aber nur für einen Tisch in einer Runde."""
        return _versionen([os.path.join(self.pfad, CONFIG_DATEI)] +
                          [self.tisch_datei(runde, tisch, art) for art in ("spiele", "protokoll")])

    def datenstand(self) -> str:
        """Kennung des aktuellen Stands aller Dateien des Turniers (auch QR-Codes). Ändert sich, sobald
        irgendeine Datei geschrieben, von Hand bearbeitet oder gelöscht wird."""
        eintraege = []
        for ordner in (self.pfad, os.path.join(self.pfad, "qr")):
            try:
                with os.scandir(ordner) as dateien:
                    eintraege += [(d.path, d.stat().st_mtime_ns, d.stat().st_size) for d in dateien if d.is_file()]
            except FileNotFoundError:
                pass
        return str(hash(tuple(sorted(eintraege))))

    def runde_beendet(self, tischrunde: Tischrunde) -> bool:
        return len(tischrunde.spiele) >= self.spiele_pro_runde

    def sitzende_spieler(self, runde: int) -> dict[str, str]:
        """Spieler, die in dieser Runde schon an einem Tisch sitzen -> Tischname."""
        belegt = {}
        for tisch in self.tische:
            tr = self.tischrunde(runde, tisch)
            if tr:
                belegt.update({s: tisch for s in tr.spieler})
        return belegt

    def tisch_anlegen(self, runde: int, tisch: str, spieler: list[str]) -> Tischrunde:
        if len(spieler) != 4 or not all(spieler):
            raise TurnierFehler("Es müssen alle vier Plätze besetzt sein.")
        if len(set(spieler)) != 4:
            raise TurnierFehler("Ein Spieler kann nicht auf zwei Plätzen sitzen.")
        with _schreib_lock:
            if os.path.exists(self.tisch_datei(runde, tisch, "spiele")):
                raise TurnierFehler("Der Tisch wurde in dieser Runde bereits angelegt.")
            belegt = self.sitzende_spieler(runde)
            doppelt = [f"{s} (Tisch {belegt[s]})" for s in spieler if s in belegt]
            if doppelt:
                raise TurnierFehler(f"Sitzen schon an einem anderen Tisch: {', '.join(doppelt)}")
            tr = Tischrunde(runde, tisch, spieler)
            self._dateien_schreiben(tr)
            self._protokollieren(tr, "Angelegt", nachher=", ".join(spieler))
        return tr

    def spiel_bauen(self, spieler: list[str], gewinner: list[str], spielart: str, stufe: str = wertung.STUFEN[0],
                    laufende: int = 0, herzsolo: bool = False) -> dict:
        """Ein Spiel mit berechneten Punkten, noch ohne Nummer und Geber (siehe Tischrunde.nummerieren)."""
        if spielart == wertung.ZUSAMMENGEWORFEN and not self.zusammenwerfen_erlaubt:
            raise TurnierFehler("Zusammenwerfen ist in diesem Turnier nicht erlaubt.")
        laufende = int(laufende)
        punkte = wertung.punkte_aenderungen(self.tarife, spieler, gewinner, spielart, stufe, laufende)
        solist = wertung.solospieler(spieler, gewinner) if spielart in (wertung.SOLO, wertung.WENZ) else ""
        return {
            "spielart": spielart,
            "stufe": stufe if spielart != wertung.ZUSAMMENGEWORFEN else "",
            "laufende": laufende,
            "spieler": solist,
            "herzsolo": solist if herzsolo and spielart == wertung.SOLO and stufe != wertung.SIE else "",
            "punkte": punkte,
        }

    def spiel_eintragen(self, tr: Tischrunde, gewinner: list[str], spielart: str,
                        stufe: str = wertung.STUFEN[0], laufende: int = 0, herzsolo: bool = False) -> None:
        """Hängt ein Spiel an. `tr` ist der Stand, den der Benutzer gesehen hat; hat sich die Datei
        inzwischen geändert (z.B. doppelt abgeschickt), wird abgebrochen."""
        spiel = self.spiel_bauen(tr.spieler, gewinner, spielart, stufe, laufende, herzsolo)
        with _schreib_lock:
            aktuell = self._aktuell_pruefen(tr)
            if self.runde_beendet(aktuell):
                raise TurnierFehler("Die Runde ist bereits beendet.")
            aktuell.spiele.append(spiel)
            self._dateien_schreiben(aktuell)
            self._protokollieren(aktuell, "Eingetragen", spiel["spiel"], nachher=spiel_text(spiel))

    def letztes_spiel_entfernen(self, tr: Tischrunde) -> None:
        with _schreib_lock:
            aktuell = self._aktuell_pruefen(tr)
            if not aktuell.spiele:
                raise TurnierFehler("Es gibt kein Spiel zum Entfernen.")
            spiel = aktuell.spiele.pop()
            self._dateien_schreiben(aktuell)
            self._protokollieren(aktuell, "Zurückgenommen", spiel["spiel"], vorher=spiel_text(spiel))

    # --- Korrekturen der Turnierleitung ---
    # `tr` ist der Stand, den die Turnierleitung gesehen hat. Verglichen wird nur bis zum betroffenen Spiel, damit
    # am Tisch dahinter weiter eingetragen werden kann.

    def spiel_aendern(self, tr: Tischrunde, nr: int, spiel: dict, grund: str = "") -> None:
        """Ersetzt Spiel `nr` durch `spiel` (aus spiel_bauen)."""
        with _schreib_lock:
            aktuell = self._aktuell_pruefen(tr, bis=nr)
            alt = aktuell.spiele[nr - 1]
            if all(alt[s] == wert for s, wert in spiel.items()):
                raise TurnierFehler("Es wurde nichts geändert.")
            aktuell.spiele[nr - 1] = dict(spiel)
            self._dateien_schreiben(aktuell)
            self._protokollieren(aktuell, "Geändert", nr, spiel_text(alt), spiel_text(spiel), grund)

    def spiel_einfuegen(self, tr: Tischrunde, nach: int, spiel: dict, grund: str = "") -> None:
        """Fügt `spiel` (aus spiel_bauen) hinter Spiel `nach` ein, 0 = ganz am Anfang."""
        with _schreib_lock:
            aktuell = self._aktuell_pruefen(tr, bis=nach)
            if self.runde_beendet(aktuell):
                raise TurnierFehler("Die Runde ist voll, es passt kein weiteres Spiel hinein.")
            aktuell.spiele.insert(nach, dict(spiel))
            self._dateien_schreiben(aktuell)
            self._protokollieren(aktuell, "Eingefügt", nach + 1, nachher=spiel_text(spiel), grund=grund)

    def spiel_loeschen(self, tr: Tischrunde, nr: int, grund: str = "") -> None:
        with _schreib_lock:
            aktuell = self._aktuell_pruefen(tr, bis=nr)
            spiel = aktuell.spiele.pop(nr - 1)
            self._dateien_schreiben(aktuell)
            self._protokollieren(aktuell, "Gelöscht", nr, vorher=spiel_text(spiel), grund=grund)

    def protokoll(self, runde: int, tisch: str) -> list[dict]:
        """Alle Einträge, der älteste zuerst."""
        return _gecacht(self.tisch_datei(runde, tisch, "protokoll"), _protokoll_lesen) or []

    def _protokollieren(self, tr: Tischrunde, aktion: str, nr: int | str = "", vorher: str = "", nachher: str = "",
                        grund: str = "") -> None:
        """Hängt eine Zeile an. Wie beim Sichern verhindert ein Fehler hier nie das Speichern."""
        pfad = self.tisch_datei(tr.runde, tr.tisch, "protokoll")
        zeile = [f"{datetime.now():%Y-%m-%d %H:%M:%S}", aktion, nr, vorher, nachher, " ".join(grund.split())]
        try:
            neu = not os.path.exists(pfad)
            with open(pfad, "a", encoding="utf-8", newline="") as f:
                f.write(_tsv(([PROTOKOLL_SPALTEN] if neu else []) + [zeile]))
                f.flush()
                os.fsync(f.fileno())
        except OSError:
            traceback.print_exc()
            return
        if einstellungen.BACKUP_DIR:
            _spiegel_auftraege.put((einstellungen.BACKUP_DIR, pfad, ""))
            _spiegel_starten()

    def _aktuell_pruefen(self, tr: Tischrunde, bis: int | None = None) -> Tischrunde:
        """Liest die Datei neu und vergleicht sie mit dem gesehenen Stand, mit `bis` nur die ersten Spiele."""
        aktuell = _spiele_lesen(self.tisch_datei(tr.runde, tr.tisch, "spiele"), tr.runde, tr.tisch)
        if aktuell.spieler != tr.spieler or aktuell.spiele[:bis] != tr.spiele[:bis]:
            raise TurnierFehler("Der Tisch wurde inzwischen verändert. Die Ansicht ist jetzt aktualisiert.")
        return aktuell

    def _dateien_schreiben(self, tr: Tischrunde) -> None:
        """Die Spiele-Datei ist die Quelle, die Punkte-Datei wird daraus erzeugt."""
        tr.nummerieren()
        _atomar_schreiben(self.tisch_datei(tr.runde, tr.tisch, "spiele"), _tsv(
            [SPIELE_SPALTEN + tr.spieler] +
            [[spiel[s] for s in SPIELE_SPALTEN] + [spiel["punkte"][s] for s in tr.spieler] for spiel in tr.spiele]
        ))
        _atomar_schreiben(self.tisch_datei(tr.runde, tr.tisch, "punkte"), sichern=False, inhalt=_tsv(
            [["spiel"] + tr.spieler] +
            [[i] + [stand[s] for s in tr.spieler] for i, stand in enumerate(tr.punkte_verlauf(self.startpunkte))]
        ))


def _tsv(zeilen: list[list]) -> str:
    puffer = io.StringIO()
    csv.writer(puffer, delimiter=TRENNZEICHEN, lineterminator="\n").writerows(zeilen)
    return puffer.getvalue()


def spiel_text(spiel: dict) -> str:
    """Ein Spiel als eine Zeile Text fürs Protokoll, mit den Punkten aller Spieler."""
    teile = [spiel["spielart"] if spiel["stufe"] in ("", wertung.STUFEN[0]) else f"{spiel['spielart']} {spiel['stufe']}"]
    if spiel["spieler"]:
        teile.append(f"von {spiel['spieler']}")
    if spiel["laufende"]:
        teile.append(f"mit {spiel['laufende']} Laufenden")
    if spiel["herzsolo"]:
        teile.append("(Herzsolo)")
    return " ".join(teile) + ": " + ", ".join(f"{s} {p:+d}" for s, p in spiel["punkte"].items())


def _protokoll_lesen(pfad: str) -> list[dict]:
    with open(pfad, encoding="utf-8-sig", errors="replace", newline="") as f:
        return [{s: zeile.get(s) or "" for s in PROTOKOLL_SPALTEN} for zeile in csv.DictReader(f, delimiter=TRENNZEICHEN)]


def _spiele_lesen(pfad: str, runde: int, tisch: str) -> Tischrunde:
    """Liest die Spiele-Datei. Spalten: SPIELE_SPALTEN, danach eine Spalte pro Spieler."""
    try:
        with open(pfad, encoding="utf-8-sig", newline="") as f:
            zeilen = [z for z in csv.reader(f, delimiter=TRENNZEICHEN) if any(zelle.strip() for zelle in z)]
        spieler, spiele = _spiele_pruefen(zeilen)
    except (OSError, csv.Error, ValueError) as e:
        raise DateiFehler(f"Tisch {tisch}, Runde {runde}: {os.path.basename(pfad)} lässt sich nicht lesen: {e}") from e
    tr = Tischrunde(runde, tisch, spieler, spiele)
    tr.nummerieren()
    return tr


def _spiele_pruefen(zeilen: list[list[str]]) -> tuple[list[str], list[dict]]:
    """Spieler und Spiele aus den Zeilen der Datei. ValueError, wenn etwas fehlt oder nicht passt."""
    n = len(SPIELE_SPALTEN)
    if not zeilen:
        raise ValueError("Die Datei ist leer.")
    spieler = _ohne_leere_am_ende(zeilen[0][n:])
    if zeilen[0][:n] != SPIELE_SPALTEN or len(spieler) != 4 or len(set(spieler)) != 4 or not all(spieler):
        raise ValueError("In der ersten Zeile müssen die Spaltennamen und vier verschiedene Spieler stehen.")
    spiele = []
    for nr, zeile in enumerate(zeilen[1:], start=1):
        punkte = _ohne_leere_am_ende(zeile[n:])
        spiel = dict(zip(SPIELE_SPALTEN, zeile[:n]))
        if len(punkte) != 4:
            raise ValueError(f"Bei Spiel {nr} fehlen Spalten oder es sind zu viele.")
        spiel["spielart"] = wertung.FRUEHERE_NAMEN.get(spiel["spielart"], spiel["spielart"])
        if spiel["spielart"] not in [*wertung.LAUFENDE, wertung.ZUSAMMENGEWORFEN]:
            raise ValueError(f"Bei Spiel {nr} gibt es die Spielart '{spiel['spielart']}' nicht.")
        try:
            spiel["laufende"] = _ganzzahl(spiel["laufende"] or "0")
            spiel["punkte"] = {s: _ganzzahl(p) for s, p in zip(spieler, punkte)}
        except (ValueError, OverflowError):
            raise ValueError(f"Bei Spiel {nr} steht keine ganze Zahl, wo eine stehen muss.") from None
        spiele.append(spiel)
    return spieler, spiele


def _ohne_leere_am_ende(zellen: list[str]) -> list[str]:
    """Tabellenprogramme hängen beim Speichern manchmal leere Spalten an."""
    ende = len(zellen)
    while ende and not zellen[ende - 1].strip():
        ende -= 1
    return zellen[:ende]


def _ganzzahl(text: str) -> int:
    """Auch "3.0" zählt, das machen manche Tabellenprogramme aus einer 3."""
    zahl = float(text)
    if zahl != int(zahl):
        raise ValueError(text)
    return int(zahl)
