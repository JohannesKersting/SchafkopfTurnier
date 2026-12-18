import pytest

import einstellungen
import turnier as t
import wertung
from seiten import tisch

SIE, SPIEL = wertung.SIE, wertung.STUFEN[0]


@pytest.mark.parametrize("vorher, geaendert, wert, nachher", [
    ((SPIEL, 3), "stufe", SIE, (SIE, 8)),
    ((SPIEL, 3), "laufende", 8, (SIE, 8)),
    ((SIE, 8), "stufe", "Tout", ("Tout", 0)),
    ((SIE, 8), "laufende", 5, (SPIEL, 5)),
    ((SPIEL, 3), "laufende", 4, (SPIEL, 4)),
])
def test_sie_gekoppelt(vorher, geaendert, wert, nachher):
    ui = {"spielart": wertung.SOLO, "auswahl": ["A"], "stufe": vorher[0], "laufende": vorher[1], "herzsolo": True}
    ui[geaendert] = wert
    tisch.sie_gekoppelt(ui, geaendert)
    assert (ui["stufe"], ui["laufende"]) == nachher
    assert ui["herzsolo"] == (nachher[0] != SIE)


def test_verlorenes_solo_nicht_gekoppelt():
    ui = {"spielart": wertung.SOLO, "auswahl": ["A", "B", "C"], "stufe": SPIEL, "laufende": 8}
    tisch.sie_gekoppelt(ui, "laufende")
    assert ui["stufe"] == SPIEL


@pytest.fixture
def turnier(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path))
    t.cache_leeren()
    t.Turnier(name="T", runden=2, spiele_pro_runde=1, startpunkte=0, tische=["Ober"],
              spieler=list("ABCDE")).erstellen()
    return t.Turnier.laden("T")


def texte(komponente) -> str:
    """Aller Text einer Dash-Komponente, für einfache Prüfungen."""
    if isinstance(komponente, (list, tuple)):
        return " ".join(texte(k) for k in komponente)
    if isinstance(komponente, (str, int)):
        return str(komponente)
    return texte(getattr(komponente, "children", None) or [])


def test_runde_kommt_aus_der_url(turnier):
    """Runde 2 lässt sich anlegen, ohne dass Runde 1 existiert, und Runde 1 bleibt davon unberührt."""
    ui = {"turnier": "T", "tisch": "Ober", "runde": 2}
    assert "Runde 2: Wer sitzt am Tisch?" in texte(tisch.ansicht(turnier, ui))
    turnier.tisch_anlegen(2, "Ober", list("BCDE"))
    assert "Gewinner antippen" in texte(tisch.ansicht(turnier, ui))
    assert "Runde 1: Wer sitzt am Tisch?" in texte(tisch.ansicht(turnier, {"turnier": "T", "tisch": "Ober",
                                                                            "runde": 1}))


def test_dank_erst_nach_letzter_runde(turnier):
    for runde, spieler in [(1, list("ABCD")), (2, list("BCDE"))]:
        tr = turnier.tisch_anlegen(runde, "Ober", spieler)
        turnier.spiel_eintragen(tr, spieler[:2], wertung.SAUSPIEL)
    ende = {r: texte(tisch.ansicht(turnier, {"turnier": "T", "tisch": "Ober", "runde": r})) for r in (1, 2)}
    assert "Runde 1 beendet" in ende[1] and "Danke fürs Spielen" not in ende[1]
    assert "Danke fürs Spielen" in ende[2]


def test_veralteter_stand(turnier):
    turnier.tisch_anlegen(1, "Ober", list("ABCD"))
    ui = {"turnier": "T", "tisch": "Ober", "runde": 1}
    tisch.ansicht(turnier, ui)
    assert tisch.aktuellen_stand_pruefen(turnier, ui).runde == 1
    ui["gesehen"] = 5
    with pytest.raises(t.TurnierFehler, match="inzwischen verändert"):
        tisch.aktuellen_stand_pruefen(turnier, ui)


def test_nach_rundenende_nichts_mehr_zuruecknehmen(turnier):
    tr = turnier.tisch_anlegen(1, "Ober", list("ABCD"))
    turnier.spiel_eintragen(tr, ["A", "B"], wertung.SAUSPIEL)
    ende = texte(tisch.ansicht(turnier, {"turnier": "T", "tisch": "Ober", "runde": 1}))
    assert "rückgängig" not in ende and "Turnierleitung" in ende
    # Auch eine alte Ansicht, auf der der Knopf noch zu sehen war, kann nichts mehr löschen
    with pytest.raises(t.TurnierFehler, match="Turnierleitung"):
        tisch.spiel_zuruecknehmen(turnier, turnier.tischrunde(1, "Ober"))
    assert len(turnier.tischrunde(1, "Ober").spiele) == 1


def test_waehrend_der_runde_zuruecknehmen(turnier, monkeypatch):
    monkeypatch.setattr(turnier, "spiele_pro_runde", 2)
    tr = turnier.tisch_anlegen(1, "Ober", list("ABCD"))
    turnier.spiel_eintragen(tr, ["A", "B"], wertung.SAUSPIEL)
    assert tisch.spiel_zuruecknehmen(turnier, turnier.tischrunde(1, "Ober")) == "Spiel 1 gelöscht."
    assert turnier.tischrunde(1, "Ober").spiele == []
