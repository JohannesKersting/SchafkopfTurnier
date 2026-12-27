import auswertung
import einstellungen
import turnier as t
import wertung


def test_alle_spiele_ohne_zusammengeworfene(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path))
    t.cache_leeren()
    t.Turnier(name="R", runden=1, spiele_pro_runde=5, startpunkte=0, tische=["Ober"], spieler=list("ABCD"),
              zusammenwerfen_erlaubt=True).erstellen()
    turnier = t.Turnier.laden("R")
    tr = turnier.tisch_anlegen(1, "Ober", list("ABCD"))
    for gewinner, spielart in [("AB", wertung.SAUSPIEL), ("A", wertung.SOLO), ("BCD", wertung.WENZ),
                               ("", wertung.ZUSAMMENGEWORFEN)]:
        turnier.spiel_eintragen(tr, list(gewinner), spielart)
        tr = turnier.tischrunde(1, "Ober")
    alle = {e["name"]: (e["alle_gewonnen"], e["alle_verloren"]) for e in auswertung.rangliste(turnier)}
    assert alle == {"A": (2, 1), "B": (2, 1), "C": (1, 2), "D": (1, 2)}
