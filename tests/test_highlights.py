import pytest

import einstellungen
import highlights
import turnier as t
import wertung

TARIFE = {"sauspiel": 10, "solo": 20, "schneider": 10, "laufende": 10, "tout": 2, "sie": 4}


def test_waehle():
    assert highlights.waehle({"A": 3, "B": 1}) == ["A"]
    assert highlights.waehle({"A": 3, "B": 3, "C": 3}) == ["A", "B", "C"]
    assert highlights.waehle({"A": 3, "B": 3, "C": 3, "D": 3}) is None
    assert highlights.waehle({"A": 0, "B": 0}) is None
    assert highlights.waehle({"A": 0, "B": 2}, groesste=False) == ["A"]
    assert highlights.waehle({}) is None


def test_laengste_serie():
    deltas = [10, 20, -10, 10, 10, 10, -5, -5]
    assert highlights.laengste_serie(deltas, gewonnen=True) == 3
    assert highlights.laengste_serie(deltas, gewonnen=False) == 2


def test_zahlungen_sauspiel_halbiert():
    assert highlights.zahlungen({"A": 10, "B": -10, "C": 10, "D": -10}) == {
        ("B", "A"): 5, ("B", "C"): 5, ("D", "A"): 5, ("D", "C"): 5}


@pytest.mark.parametrize("delta, erwartet", [
    ({"A": 60, "B": -20, "C": -20, "D": -20}, {("B", "A"): 20, ("C", "A"): 20, ("D", "A"): 20}),
    ({"A": -60, "B": 20, "C": 20, "D": 20}, {("A", "B"): 20, ("A", "C"): 20, ("A", "D"): 20}),
])
def test_zahlungen_solo(delta, erwartet):
    assert highlights.zahlungen(delta) == erwartet


@pytest.fixture
def turnier(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path))
    t.cache_leeren()
    t.Turnier(name="HL", runden=1, spiele_pro_runde=3, startpunkte=100, tische=["Ober"],
              spieler=list("ABCD"), tarife=TARIFE).erstellen()
    turnier = t.Turnier.laden("HL")
    turnier.tisch_anlegen(1, "Ober", list("ABCD"))
    for gewinner, art, stufe, laufende, herz in [
        (["A", "C"], wertung.SAUSPIEL, "Spiel", 0, False),        # A, C +10
        (["B"], wertung.SOLO, "Schneider", 3, True),              # B +180, Rest -60
        (["B", "C", "D"], wertung.WENZ, "Spiel", 0, False),       # A -60, Rest +20
    ]:
        turnier.spiel_eintragen(turnier.tischrunde(1, "Ober"), gewinner, art, stufe, laufende, herz)
    return turnier


def karten(turnier):
    return {k["titel"]: [(e["name"], e["wert"], e["detail"]) for e in k["eintraege"]]
            for k in highlights.highlights(turnier)}


def test_highlights(turnier):
    k = karten(turnier)
    assert k["Ein Spiel und ausgesorgt!"] == [("B", 180, "Runde 1 · Ober · Spiel 2")]
    assert "Das war teuer" not in k  # vier Mal -60: zu viele Gleichstände
    assert k["Sternstunde"] == [("B", 190, "Runde 1 · Ober · Spiel 3")]
    assert k["Läuft bei dir!"] == [("B", 3, "Runde 1 · Ober · Spiel 2")]
    assert k["Geht auch alleine"] == [("B", 1, "")]
    assert k["„Muas ma spuin“"] == [("A", 1, "")]
    assert k["A Herz hot a jeder"] == [("B", 1, "")]
    assert k["Dynamisches Duo"] == [("A & C", 1, "Runde 1 · Ober")]
    assert k["Duo Infernale"] == [("B & D", 1, "Runde 1 · Ober")]
    assert k["Erzfeind"] == [("A → B", 75, "")]
    assert k["All I do is win, win, win…"] == [("B", 2, "von 3 Spielen"), ("C", 2, "von 3 Spielen")]
    assert k["On fire"] == [("B", 2, "")]
    assert k["Pechsträhne"] == [("A", 2, ""), ("D", 2, "")]
    assert k["Keine Chance"] == [("A", 1, ""), ("C", 1, ""), ("D", 1, "")]
    assert k["Warum spiel ich eigentlich mit?"] == [("C", -30, "")]
    assert k["Haifischbecken"] == [("Ober (A, B, C, D)", 260, "Runde 1")]
    assert "Comeback" not in k  # nur eine Runde
    assert k["Solist"] == [("B", 1, "")] and k["Alle Unter!"] == [("A", 1, "")]
    assert "Schwarz gspuit!" not in k


@pytest.mark.parametrize("gewinner, art, erwartet", [
    (["A", "C"], wertung.SAUSPIEL, [("A", 1, ""), ("C", 1, "")]),
    (["B"], wertung.SOLO, [("B", 1, "")]),
    (["A", "C", "D"], wertung.WENZ, [("A", 1, ""), ("C", 1, ""), ("D", 1, "")]),
])
def test_schwarz_gspuit(turnier, gewinner, art, erwartet):
    turnier.letztes_spiel_entfernen(turnier.tischrunde(1, "Ober"))
    turnier.spiel_eintragen(turnier.tischrunde(1, "Ober"), gewinner, art, "Schwarz")
    assert karten(turnier)["Schwarz gspuit!"] == erwartet


@pytest.mark.parametrize("gewinner, titel", [(["B"], "Tout gspuit!"), (["A", "C", "D"], "Zu hoch gepokert")])
def test_tout(turnier, gewinner, titel):
    turnier.letztes_spiel_entfernen(turnier.tischrunde(1, "Ober"))
    turnier.spiel_eintragen(turnier.tischrunde(1, "Ober"), gewinner, wertung.WENZ, wertung.TOUT)
    k = karten(turnier)
    assert k[titel] == [("B", wertung.WENZ, "Runde 1 · Ober · Spiel 3")]
    assert "Schwarz gspuit!" not in k
    andere = "Zu hoch gepokert" if titel == "Tout gspuit!" else "Tout gspuit!"
    assert andere not in k


def test_sie(turnier):
    turnier.letztes_spiel_entfernen(turnier.tischrunde(1, "Ober"))
    turnier.spiel_eintragen(turnier.tischrunde(1, "Ober"), ["D"], wertung.SOLO, wertung.SIE, wertung.SIE_LAUFENDE)
    k = karten(turnier)
    assert k["Des kimmt an d'Wand!"] == [("D", "", "Runde 1 · Ober · Spiel 3")]
    assert k["Läuft bei dir!"] == [("D", wertung.SIE_LAUFENDE, "Runde 1 · Ober · Spiel 3")]
    assert "Schwarz gspuit!" not in k


def test_minimum_karten_erst_nach_turnierende(turnier):
    turnier.letztes_spiel_entfernen(turnier.tischrunde(1, "Ober"))
    k = karten(turnier)
    for titel in ["Warum spiel ich eigentlich mit?", "Kaffeekränzchen"]:
        assert titel not in k
    assert "Ein Spiel und ausgesorgt!" in k


def test_reihenfolge_wie_in_farben(turnier):
    titel = [k["titel"] for k in highlights.highlights(turnier)]
    assert titel == [t for t in highlights.FARBEN if t in titel]
    assert titel[-1] == "Warum spiel ich eigentlich mit?"


def test_sternstunde_zaehlt_mitten_in_der_runde(turnier):
    """Höchster Stand mitten in der Runde zählt, auch wenn die Runde schlechter endet."""
    turnier.letztes_spiel_entfernen(turnier.tischrunde(1, "Ober"))
    turnier.letztes_spiel_entfernen(turnier.tischrunde(1, "Ober"))
    turnier.spiel_eintragen(turnier.tischrunde(1, "Ober"), ["A"], wertung.SOLO)
    turnier.spiel_eintragen(turnier.tischrunde(1, "Ober"), ["B", "D"], wertung.SAUSPIEL)
    # A: +10, +70, +60
    assert karten(turnier)["Sternstunde"] == [("A", 70, "Runde 1 · Ober · Spiel 2")]
    # Abstürze von einem Hoch über dem Startwert: A +70 → +60, C +10 → -20; B und D waren nie im Plus
    assert karten(turnier)["Achterbahn"] == [("C", 30, "von +10 auf -20")]


def test_siegerehrung_zuerst_und_erst_nach_turnierende(turnier):
    siegerehrung = highlights.highlights(turnier)[0]
    assert siegerehrung["titel"] == "Siegerehrung"
    assert [(e["rang"], e["name"], e["wert"]) for e in siegerehrung["eintraege"]] == [
        (1, "B", 190), (2, "C", -30), (3, "D", -50)]
    turnier.letztes_spiel_entfernen(turnier.tischrunde(1, "Ober"))
    assert "Siegerehrung" not in karten(turnier)


def test_turnier_beendet_mit_aussetzern(tmp_path, monkeypatch):
    """Mehr Spieler als Plätze: E setzt Runde 1 aus, A setzt Runde 2 aus."""
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path))
    t.cache_leeren()
    t.Turnier(name="Aus", runden=2, spiele_pro_runde=1, startpunkte=0, tische=["Ober"],
              spieler=list("ABCDE"), tarife=TARIFE).erstellen()
    turnier = t.Turnier.laden("Aus")

    def tischrunden():
        return [tr for r in (1, 2) if (tr := turnier.tischrunde(r, "Ober"))]

    for runde, spieler in [(1, list("ABCD")), (2, list("BCDE"))]:
        turnier.tisch_anlegen(runde, "Ober", spieler)
        assert not highlights.turnier_beendet(turnier, tischrunden())
        turnier.spiel_eintragen(turnier.tischrunde(runde, "Ober"), spieler[:2], wertung.SAUSPIEL)
    assert highlights.turnier_beendet(turnier, tischrunden())
    assert "Kaffeekränzchen" in karten(turnier)


def test_leeres_turnier(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path))
    t.cache_leeren()
    t.Turnier(name="Leer", runden=2, spiele_pro_runde=3, startpunkte=0, tische=["x"],
              spieler=list("ABCD")).erstellen()
    assert highlights.highlights(t.Turnier.laden("Leer")) == []


def test_sternstunde_je_runde_achterbahn_ueber_das_turnier(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path))
    t.cache_leeren()
    t.Turnier(name="S", runden=2, spiele_pro_runde=2, startpunkte=100, tische=["Ober"], spieler=list("ABCD"),
              tarife=TARIFE).erstellen()
    turnier = t.Turnier.laden("S")
    for runde, gewinner in [(1, (["A"], ["A"])), (2, (["B"], ["A"]))]:
        turnier.tisch_anlegen(runde, "Ober", list("ABCD"))
        for g in gewinner:
            turnier.spiel_eintragen(turnier.tischrunde(runde, "Ober"), g, wertung.WENZ)
    # A: Runde 1 +60, +120, Runde 2 -20, +40. Über das Turnier wären es am Ende +160
    assert karten(turnier)["Sternstunde"] == [("A", 120, "Runde 1 · Ober · Spiel 2")]
    # Der Absturz von A geht über die Rundengrenze, B steht nach -40 aus Runde 1 kurz bei +20
    assert karten(turnier)["Achterbahn"] == [("A", 20, "von +120 auf +100"), ("B", 20, "von +20 auf +0")]


def test_rock_bottom_je_runde(turnier):
    # A: +10, -50, -110
    assert karten(turnier)["Rock Bottom"] == [("A", -110, "Runde 1 · Ober · Spiel 3")]


def eintrag(zeit, spiel, aktion="Eingetragen"):
    return {"zeit": f"2026-12-26 {zeit}", "aktion": aktion, "spiel": str(spiel)}


def test_spieltempo():
    eintraege = [eintrag("19:00:00", "", "Angelegt"), eintrag("19:10:00", 1), eintrag("19:13:00", 2),
                 eintrag("19:13:30", 2, "Zurückgenommen"), eintrag("19:14:00", 2), eintrag("19:16:00", 3)]
    assert highlights.spieltempo(eintraege) == (3, 6)  # ohne das Warten vor dem ersten Spiel
    # Nach Rundenende gelöscht und neu eingetragen: ändert nichts
    assert highlights.spieltempo(eintraege + [eintrag("22:00:00", 3)]) == (3, 6)
    # Tisch zurückgesetzt: nur der neue Anlauf zählt
    neu = [eintrag("20:00:00", "", "Angelegt"), eintrag("20:05:00", 1), eintrag("20:07:00", 2)]
    assert highlights.spieltempo(eintraege + neu) == (2, 2)
    assert highlights.spieltempo([]) is None and highlights.spieltempo(eintraege[:2]) is None
    assert highlights.spieltempo([eintrag("kaputt", 1), eintrag("19:00:00", 2)]) is None


def test_schnellster_und_langsamster_tisch(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path))
    t.cache_leeren()
    t.Turnier(name="Z", runden=1, spiele_pro_runde=2, startpunkte=0, tische=["Ober", "Sau"],
              spieler=list("ABCDEFGH")).erstellen()
    turnier = t.Turnier.laden("Z")
    protokolle = {"Ober": [eintrag("19:00:00", 1), eintrag("19:02:30", 2)],
                  "Sau": [eintrag("19:00:00", 1), eintrag("19:04:00", 2)]}
    monkeypatch.setattr(t.Turnier, "protokoll", lambda self, runde, tisch: protokolle[tisch])
    for tisch, spieler in [("Ober", "ABCD"), ("Sau", "EFGH")]:
        turnier.tisch_anlegen(1, tisch, list(spieler))
    for tisch, spieler, anzahl in [("Ober", "ABCD", 2), ("Sau", "EFGH", 1)]:
        for _ in range(anzahl):
            turnier.spiel_eintragen(turnier.tischrunde(1, tisch), list(spieler[:2]), wertung.SAUSPIEL)
    assert "Zack, zack!" not in karten(turnier)  # Sau spielt noch
    turnier.spiel_eintragen(turnier.tischrunde(1, "Sau"), ["E", "F"], wertung.SAUSPIEL)
    k = karten(turnier)
    assert k["Zack, zack!"] == [("Ober (A, B, C, D)", 2.5, "Runde 1 · insgesamt 2 Minuten")]
    assert k["„Host as boid?“"] == [("Sau (E, F, G, H)", 4, "Runde 1 · insgesamt 4 Minuten")]
