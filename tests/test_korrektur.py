import csv

import pytest

import einstellungen
import turnier as t
import wertung
from seiten import korrektur

SAU, SOLO, WENZ = wertung.SAUSPIEL, wertung.SOLO, wertung.WENZ


@pytest.fixture
def turnier(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(einstellungen, "BACKUP_DIR", "")
    t.cache_leeren()
    t.Turnier(name="K", runden=1, spiele_pro_runde=4, startpunkte=100, tische=["Ober"], spieler=list("ABCD")).erstellen()
    turnier = t.Turnier.laden("K")
    turnier.tisch_anlegen(1, "Ober", list("ABCD"))
    for gewinner, art in [(["A", "B"], SAU), (["C"], SOLO), (["A", "D"], SAU)]:
        turnier.spiel_eintragen(stand(turnier), gewinner, art)
    return turnier


def stand(turnier):
    return turnier.tischrunde(1, "Ober")


def bauen(turnier, *args, **kwargs):
    return turnier.spiel_bauen(list("ABCD"), *args, **kwargs)


def punkte_datei(turnier):
    with open(turnier.tisch_datei(1, "Ober", "punkte"), encoding="utf-8") as f:
        return [[int(z) for z in zeile] for zeile in list(csv.reader(f, delimiter="\t"))[1:]]


def folge(turnier):
    return [(s["spiel"], s["geber"], s["spielart"]) for s in stand(turnier).spiele]


def test_loeschen_ohne_luecke(turnier):
    turnier.spiel_loeschen(stand(turnier), 2, "doppelt")
    assert folge(turnier) == [(1, "A", SAU), (2, "B", SAU)]
    assert punkte_datei(turnier) == [[0, 100, 100, 100, 100], [1, 101, 101, 99, 99], [2, 102, 100, 98, 100]]


def test_einfuegen_in_der_mitte_und_am_anfang(turnier):
    turnier.spiel_einfuegen(stand(turnier), 1, bauen(turnier, ["B"], WENZ))
    assert folge(turnier) == [(1, "A", SAU), (2, "B", WENZ), (3, "C", SOLO), (4, "D", SAU)]
    assert [z[0] for z in punkte_datei(turnier)] == [0, 1, 2, 3, 4]
    with pytest.raises(t.TurnierFehler, match="voll"):
        turnier.spiel_einfuegen(stand(turnier), 0, bauen(turnier, ["B"], WENZ))
    turnier.spiel_loeschen(stand(turnier), 4)
    turnier.spiel_einfuegen(stand(turnier), 0, bauen(turnier, ["B"], WENZ))
    assert folge(turnier)[0] == (1, "A", WENZ)


def test_aendern(turnier):
    turnier.spiel_aendern(stand(turnier), 1, bauen(turnier, ["A", "C"], SAU, "Schneider", 3))
    spiel = stand(turnier).spiele[0]
    assert spiel["punkte"] == {"A": 5, "B": -5, "C": 5, "D": -5} and spiel["spiel"] == 1
    with pytest.raises(t.TurnierFehler, match="nichts geändert"):
        turnier.spiel_aendern(stand(turnier), 1, bauen(turnier, ["A", "C"], SAU, "Schneider", 3))


def test_dahinter_darf_weitergespielt_werden(turnier):
    gesehen = stand(turnier)
    turnier.spiel_eintragen(stand(turnier), ["A", "B"], SAU)
    turnier.spiel_loeschen(gesehen, 1)
    assert len(stand(turnier).spiele) == 3
    with pytest.raises(t.TurnierFehler, match="inzwischen verändert"):
        turnier.spiel_loeschen(gesehen, 1)


def test_nummern_von_hand_sind_egal(turnier):
    """Nach dem Löschen einer Zeile von Hand zählt die App trotzdem durch."""
    pfad = turnier.tisch_datei(1, "Ober", "spiele")
    with open(pfad, encoding="utf-8") as f:
        zeilen = f.readlines()
    with open(pfad, "w", encoding="utf-8") as f:
        f.writelines(zeilen[:2] + zeilen[3:])
    assert folge(turnier) == [(1, "A", SAU), (2, "B", SAU)]


def test_protokoll(turnier):
    turnier.spiel_aendern(stand(turnier), 2, bauen(turnier, ["C"], SOLO, laufende=3, herzsolo=True), "ver-\ttippt\n")
    turnier.spiel_loeschen(stand(turnier), 1)
    turnier.spiel_einfuegen(stand(turnier), 0, bauen(turnier, ["A", "B"], SAU))
    turnier.letztes_spiel_entfernen(stand(turnier))
    eintraege = turnier.protokoll(1, "Ober")
    assert [(e["aktion"], e["spiel"]) for e in eintraege] == [
        ("Angelegt", ""), ("Eingetragen", "1"), ("Eingetragen", "2"), ("Eingetragen", "3"),
        ("Geändert", "2"), ("Gelöscht", "1"), ("Eingefügt", "1"), ("Zurückgenommen", "3")]
    assert eintraege[4]["vorher"] == "Farbsolo von C: A -2, B -2, C +6, D -2"
    assert eintraege[4]["nachher"] == "Farbsolo von C mit 3 Laufenden (Herzsolo): A -5, B -5, C +15, D -5"
    assert eintraege[4]["grund"] == "ver- tippt"


# --- Dialog ---

def geoeffnet(turnier, art, nr=0):
    return korrektur.dialog_oeffnen(turnier, stand(turnier), {"turnier": "K", "tisch": "Ober", "runde": 1}, art, nr)


def test_dialog_startet_mit_dem_spiel(turnier):
    for nr in (1, 2, 3):
        spiel = korrektur.formular(turnier, stand(turnier), geoeffnet(turnier, "aendern", nr))["spiel"]
        assert spiel.items() <= stand(turnier).spiele[nr - 1].items()


def test_gewinner_tauschen_behaelt_stufe_und_laufende(turnier):
    turnier.spiel_aendern(stand(turnier), 2, bauen(turnier, ["C"], WENZ, "Schneider", 2))
    ui, tr = geoeffnet(turnier, "aendern", 2), stand(turnier)
    korrektur.auswahl_aendern(turnier, tr, ui, "gewinner", "D")  # kurz zwei Gewinner, also ein Sauspiel
    assert korrektur.formular(turnier, tr, ui)["spielart"] == SAU
    korrektur.auswahl_aendern(turnier, tr, ui, "gewinner", "C")
    assert korrektur.formular(turnier, tr, ui)["spiel"] == bauen(turnier, ["D"], WENZ, "Schneider", 2)


def test_leerer_dialog_ist_unvollstaendig(turnier):
    ui, tr = geoeffnet(turnier, "einfuegen"), stand(turnier)
    assert ui["nr"] == 3 and korrektur.formular(turnier, tr, ui)["spiel"] is None
    korrektur.auswahl_aendern(turnier, tr, ui, "gewinner", "A")
    assert "Farbsolo oder Wenz" in korrektur.formular(turnier, tr, ui)["fehler"]
    korrektur.auswahl_aendern(turnier, tr, ui, "spielart", SOLO)
    korrektur.auswahl_aendern(turnier, tr, ui, "laufende", 8)  # wählt das Sie mit
    assert korrektur.formular(turnier, tr, ui)["spiel"]["stufe"] == wertung.SIE


def test_stand_pruefen(turnier):
    ui = geoeffnet(turnier, "aendern", 2)
    turnier.spiel_eintragen(stand(turnier), ["A", "B"], SAU)
    korrektur.stand_pruefen(turnier, ui)  # ein neues Spiel dahinter stört nicht
    turnier.spiel_loeschen(stand(turnier), 1)
    with pytest.raises(t.TurnierFehler, match="inzwischen verändert"):
        korrektur.stand_pruefen(turnier, ui)


def test_alle_dialoge_lassen_sich_bauen(turnier):
    turnier.spiel_eintragen(stand(turnier), ["A", "B"], SAU)
    for art in ("aendern", "loeschen", "einfuegen"):
        text = str(korrektur.dialog(turnier, stand(turnier), geoeffnet(turnier, art, 2)))
        assert ("wieder offen" in text) == (art == "loeschen")


@pytest.mark.parametrize("art, nr, anzahl", [("einfuegen", 0, 4), ("loeschen", 1, 2)])
def test_doppelklick_speichert_einmal(turnier, art, nr, anzahl):
    """Auch Löschen: Spiel 2 ist hier gleich wie Spiel 1, der zweite Klick sähe also denselben Stand."""
    turnier.spiel_aendern(stand(turnier), 2, bauen(turnier, ["A", "B"], SAU))
    ui = {"turnier": "K", "tisch": "Ober", "runde": 1}
    ui = korrektur.dialog_oeffnen(turnier, stand(turnier), ui, art, nr)
    ui["auswahl"] = ["A", "B"]
    meldungen = {korrektur.einmal_speichern(turnier, dict(ui)) for _ in range(2)}
    assert len(meldungen) == 1 and len(stand(turnier).spiele) == anzahl
