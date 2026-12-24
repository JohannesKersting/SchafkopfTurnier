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
    ui["gesehen"] = "alt"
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


# --- Ganze Eingaben, wie sie vom Handy kommen ---

ANNA_BERT = [("kachel", "A"), ("kachel", "B"), ("eintragen", "")]


@pytest.fixture
def offen(turnier, monkeypatch):
    """Ein angelegter Tisch, an dem mehrere Spiele möglich sind."""
    monkeypatch.setattr(turnier, "spiele_pro_runde", 5)
    turnier.tisch_anlegen(1, "Ober", list("ABCD"))
    return turnier


def handy(turnier):
    ui = {"turnier": "T", "tisch": "Ober", "runde": 1}
    tisch.ansicht(turnier, ui)
    return ui


def tippen(ui, *tipps):
    for aktion, wert in tipps:
        ansicht, ui = tisch.ausfuehren(aktion, wert, [], dict(ui))
    return texte(ansicht), ui


def spiele(turnier):
    return turnier.tischrunde(1, "Ober").spiele


def test_zwei_handys_tragen_dasselbe_spiel_ein(offen):
    """Das zweite Handy tippt nach dem Eintrag des ersten noch weiter, das darf seinen Stand nicht auffrischen."""
    _, eins = tippen(handy(offen), *ANNA_BERT)
    _, zwei = tippen(handy(offen), ANNA_BERT[0])
    tippen(eins, ("bestaetigen", ""))
    text, zwei = tippen(zwei, ANNA_BERT[1])
    assert "Spiel 1 ist schon eingetragen: Sauspiel: A +1" in text and "auswahl" not in zwei
    assert len(spiele(offen)) == 1
    tippen(zwei, *ANNA_BERT, ("bestaetigen", ""))  # das nächste Spiel geht danach ganz normal
    assert len(spiele(offen)) == 2


def test_antwort_verloren_und_nochmal_bestaetigt(offen):
    _, ui = tippen(handy(offen), *ANNA_BERT)
    tippen(ui, ("bestaetigen", ""))
    text, _ = tippen(ui, ("bestaetigen", ""))
    assert "Spiel 1 ist schon eingetragen" in text and len(spiele(offen)) == 1


def test_mehrere_verpasste_spiele(offen):
    alt = handy(offen)
    for _ in range(3):
        tippen(handy(offen), *ANNA_BERT, ("bestaetigen", ""))
    assert "Die Spiele 1 bis 3 sind schon eingetragen" in tippen(alt, ANNA_BERT[0])[0]


def test_rueckgaengig_nur_mit_aktuellem_stand(offen):
    tippen(handy(offen), *ANNA_BERT, ("bestaetigen", ""))
    _, alt = tippen(handy(offen), ("frage", "rueckgaengig"))
    tippen(handy(offen), *ANNA_BERT, ("bestaetigen", ""))
    tippen(alt, ("rueckgaengig", ""))
    assert len(spiele(offen)) == 2


def test_namen_von_hand_geaendert(offen):
    _, ui = tippen(handy(offen), *ANNA_BERT)
    pfad = offen.tisch_datei(1, "Ober", "spiele")
    with open(pfad, encoding="utf-8") as f:
        inhalt = f.read()
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(inhalt.replace("\tA\t", "\tE\t"))
    text, _ = tippen(ui, ("bestaetigen", ""))
    assert "inzwischen verändert" in text and spiele(offen) == []


def test_unvollstaendige_sitzwahl_bleibt_stehen(turnier):
    ansicht, ui = tisch.ausfuehren("anlegen", "", ["A", "B", None, None], handy(turnier))
    assert "alle vier Plätze" in texte(ansicht) and turnier.tischrunde(1, "Ober") is None
    raster = next(k for k in ansicht if getattr(k, "className", "") == "kachel-raster")
    felder = {k.children[-1].id["index"]: k.children[-1] for k in raster.children}
    assert [felder[i].value for i in range(4)] == ["A", "B", None, None]
    assert [felder[i].disabled for i in range(4)] == [False, False, False, True]
    assert felder[2].options == ["C", "D", "E"]


def test_unerwarteter_fehler_zeigt_meldung(offen, monkeypatch):
    ui = handy(offen)
    assert "nicht geklappt" in texte(tisch.fehler_ansicht(ui))
    monkeypatch.setattr(tisch, "ansicht", lambda *_: 1 / 0)
    assert "Seite neu laden" in texte(tisch.fehler_ansicht(ui))


def test_kaputte_datei_sperrt_den_tisch(offen):
    _, ui = tippen(handy(offen), *ANNA_BERT)
    pfad = offen.tisch_datei(1, "Ober", "spiele")
    with open(pfad, encoding="utf-8") as f:
        heil = f.read()
    open(pfad, "w").close()
    text, ui = tippen(ui, ("bestaetigen", ""))
    assert "gesperrt" in text and "Die Datei ist leer" in text
    assert open(pfad).read() == ""
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(heil)
    assert "Gewinner antippen" in tippen(ui, ("neu", ""))[0]


def test_rueckgaengig_zeigt_das_spiel(offen):
    tippen(handy(offen), *ANNA_BERT, ("bestaetigen", ""))
    text, _ = tippen(handy(offen), ("frage", "rueckgaengig"))
    assert "Spiel 1 wirklich löschen?" in text and "Sauspiel: A +1, B +1, C -1, D -1" in text


def test_warnung_beim_code_der_falschen_runde(turnier):
    def sitzwahl(runde):
        return texte(tisch.ansicht(turnier, {"turnier": "T", "tisch": "Ober", "runde": runde}))

    assert "richtigen Code" not in sitzwahl(1)
    assert "Runde 1 ist an diesem Tisch noch nicht gespielt" in sitzwahl(2)
    tr = turnier.tisch_anlegen(1, "Ober", list("ABCD"))
    assert "Runde 1 ist an diesem Tisch noch nicht beendet" in sitzwahl(2)
    turnier.spiel_eintragen(tr, ["A", "B"], wertung.SAUSPIEL)
    assert "richtigen Code" not in sitzwahl(2)
