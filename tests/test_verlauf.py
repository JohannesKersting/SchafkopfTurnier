import pytest

import einstellungen
import turnier as t
import wertung
from seiten import turnier_seite as ts


def abstaende(hoehen):
    werte = sorted(hoehen.values())
    return [b - a for a, b in zip(werte, werte[1:])]


def test_namen_mit_platz_bleiben_am_linienende():
    assert ts.namen_entzerren([("A", 10), ("B", 50)], 5, 0, 100) == {"A": 10, "B": 50}


def test_gedraengte_namen_verteilen_sich_nach_oben_und_unten():
    assert ts.namen_entzerren([("A", 50), ("B", 50), ("C", 50)], 10, 0, 100) == {"A": 60, "B": 50, "C": 40}


def test_namen_bleiben_im_bild_und_in_der_reihenfolge():
    enden = [(f"S{i:02}", 95 + i % 5) for i in range(24)]
    hoehen = ts.namen_entzerren(enden, 3, 0, 100)
    assert min(abstaende(hoehen)) == pytest.approx(3) and max(hoehen.values()) == pytest.approx(100)
    stand = dict(enden)
    von_unten = [stand[name] for name in sorted(hoehen, key=hoehen.get)]
    assert von_unten == sorted(von_unten)
    # Auch wenn der Platz nicht reicht, liegt nichts übereinander oder außerhalb
    eng = ts.namen_entzerren(enden, 30, 0, 100)
    assert min(abstaende(eng)) > 0 and 0 <= min(eng.values()) and max(eng.values()) <= 100.0001


def test_farben_eindeutig_und_in_jeder_runde_gleich(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path))
    t.cache_leeren()
    namen = [f"S{i:02}" for i in range(32)]
    t.Turnier(name="V", runden=2, spiele_pro_runde=4, startpunkte=0, tische=["Ober", "Sau"], spieler=namen).erstellen()
    turnier = t.Turnier.laden("V")
    stile = ts.linien_stil(turnier, namen)
    assert len({(s["color"], s["dash"]) for s in stile.values()}) == 32
    turnier.tisch_anlegen(1, "Ober", namen[:4])
    turnier.tisch_anlegen(2, "Ober", namen[3:7])
    turnier.spiel_eintragen(turnier.tischrunde(2, "Ober"), namen[3:5], wertung.SAUSPIEL)
    for fenster in [(390, 760), (1920, 1080)]:
        farbe = [next(s.line.color for s in ts.verlauf_grafik(turnier, runde, fenster).data if s.name == "S03")
                 for runde in (1, 2, 0)]
        assert len(set(farbe)) == 1


def test_ausgeblendete_spieler_fehlen_ganz(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path))
    t.cache_leeren()
    t.Turnier(name="V", runden=1, spiele_pro_runde=4, startpunkte=0, tische=["Ober"], spieler=list("ABCD")).erstellen()
    turnier = t.Turnier.laden("V")
    turnier.tisch_anlegen(1, "Ober", list("ABCD"))
    fig = ts.verlauf_grafik(turnier, 1, ausgeblendet={"A", "C"})
    assert [linie.name for linie in fig.data] == ["B", "D"]
    assert [a.text[0] for a in fig.layout.annotations] == ["B", "D"]
    assert not ts.verlauf_grafik(turnier, 1, ausgeblendet=set("ABCD")).data


def test_senkrechte_linien_und_rundengrenze(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path))
    t.cache_leeren()
    t.Turnier(name="V", runden=2, spiele_pro_runde=4, startpunkte=0, tische=["Ober"], spieler=list("ABCD")).erstellen()
    turnier = t.Turnier.laden("V")
    turnier.tisch_anlegen(1, "Ober", list("ABCD"))
    senkrecht = {s.x0: s.line.dash for s in ts.verlauf_grafik(turnier, 0).layout.shapes if s.type == "line" and s.x0 == s.x1}
    assert senkrecht.pop(4) is None  # die Grenze ist durchgezogen
    assert sorted(senkrecht) == [1, 2, 3, 5, 6, 7, 8] and set(senkrecht.values()) == {"4px,4px"}
