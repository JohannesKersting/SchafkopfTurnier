"""Eine kaputte Datei darf nur den eigenen Tisch betreffen, nicht das ganze Turnier."""

import pytest

import auswertung
import einstellungen
import highlights
import turnier as t
import wertung
from seiten import admin, korrektur, turnier_seite


@pytest.fixture
def turnier(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(einstellungen, "BACKUP_DIR", "")
    t.cache_leeren()
    t.Turnier(name="D", runden=1, spiele_pro_runde=4, startpunkte=0, tische=["Ober", "Sau", "Zehn"],
              spieler=list("ABCDEFGHIJKL")).erstellen()
    turnier = t.Turnier.laden("D")
    for tisch, spieler in [("Ober", list("ABCD")), ("Sau", list("EFGH"))]:
        tr = turnier.tisch_anlegen(1, tisch, spieler)
        turnier.spiel_eintragen(tr, spieler[:2], wertung.SAUSPIEL, laufende=3)
    assert len(auswertung.rangliste(turnier)) == 8  # liest alle Dateien einmal
    return turnier


def ersetzen(turnier, alt, neu):
    pfad = turnier.tisch_datei(1, "Ober", "spiele")
    with open(pfad, encoding="utf-8") as f:
        inhalt = f.read()
    assert alt in inhalt
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(inhalt.replace(alt, neu))


KAPUTT = [("\tSauspiel\t", "\tSauspeil\t"), ("\t-4\t-4", "\t-4"), ("\t-4\t-4", "\t-4\tx"), ("\tA\tB", "\tA\tA"),
          ("\t", ";")]


@pytest.mark.parametrize("alt, neu", KAPUTT)
def test_gemeinsame_seiten_laufen_weiter(turnier, alt, neu):
    ersetzen(turnier, alt, neu)
    assert len(auswertung.rangliste(turnier)) == 8  # letzter lesbarer Stand
    assert "Tisch Ober, Runde 1" in str(turnier_seite.warnung(turnier))
    t.cache_leeren()  # wie nach einem Neustart: Der Tisch fehlt, der Rest läuft
    assert {e["name"] for e in auswertung.rangliste(turnier)} == set("EFGH")
    highlights.highlights(turnier)
    turnier_seite.verlauf_grafik(turnier, 1)
    turnier_seite.tisch_uebersicht(turnier)
    turnier.tisch_anlegen(1, "Zehn", list("IJKL"))
    assert "Ober" in str(turnier_seite.warnung(turnier))
    assert "gesperrt" in str(korrektur.inhalt(turnier, "Ober", 1))


def test_kaputte_datei_wird_nicht_ueberschrieben(turnier):
    gesehen = turnier.tischrunde(1, "Ober")
    ersetzen(turnier, "Sauspiel", "Sauspeil")
    for aktion in (lambda: turnier.spiel_eintragen(gesehen, ["A", "B"], wertung.SAUSPIEL),
                   lambda: turnier.spiel_loeschen(gesehen, 1),
                   lambda: turnier.tisch_anlegen(1, "Ober", list("ABCD"))):
        with pytest.raises(t.TurnierFehler):
            aktion()
    with open(turnier.tisch_datei(1, "Ober", "spiele"), encoding="utf-8") as f:
        assert "Sauspeil" in f.read()


def test_reparierte_datei_gilt_sofort(turnier):
    ersetzen(turnier, "Sauspiel", "Sauspeil")
    assert turnier.dateifehler()
    ersetzen(turnier, "Sauspeil", "Sauspiel")
    assert not turnier.dateifehler() and turnier_seite.warnung(turnier) is None


def test_schreibweisen_von_tabellenprogrammen(turnier):
    ersetzen(turnier, "\t3\t", "\t3.0\t")
    ersetzen(turnier, "\n", "\t\t\n")
    assert not turnier.dateifehler()
    assert turnier.tischrunde(1, "Ober").spiele[0]["laufende"] == 3


def test_kaputte_konfiguration(turnier):
    with open(f"{turnier.pfad}/turnier.yaml", "w", encoding="utf-8") as f:
        f.write("name: [")
    assert t.Turnier.laden("D").runden == 1  # letzter lesbarer Stand
    assert "turnier.yaml" in str(turnier_seite.warnung(turnier))
    t.cache_leeren()
    assert t.Turnier.laden("D") is None
    assert "turnier.yaml lässt sich nicht lesen" in str(admin.turnier_eintraege())
