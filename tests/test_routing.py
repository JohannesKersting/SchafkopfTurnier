import importlib.util
import os

import pytest

import einstellungen
import turnier as t

# app/app.py heißt wie das Paket app/, daher direkt über den Pfad laden
_spec = importlib.util.spec_from_file_location(
    "app_haupt", os.path.join(os.path.dirname(os.path.dirname(__file__)), "app", "app.py"))
app_haupt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(app_haupt)


@pytest.fixture(autouse=True)
def turnier(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path))
    t.cache_leeren()
    t.Turnier(name="Grüß Gott", runden=2, spiele_pro_runde=1, startpunkte=0, tische=["Ober", "10"],
              spieler=list("ABCD")).erstellen()


def titel(seite) -> str:
    return str(seite.children[0].children[1].children)


def fehler(seite) -> str:
    return seite.children.children


@pytest.mark.parametrize("pfad, untertitel", [
    ("/Gr%C3%BC%C3%9F%20Gott/Ober/1", "Grüß Gott · Runde 1"),
    ("/Gr%C3%BC%C3%9F%20Gott/10/2", "Grüß Gott · Runde 2"),
])
def test_tischseite_mit_runde(pfad, untertitel):
    assert titel(app_haupt.seite_anzeigen(pfad)) == untertitel


@pytest.mark.parametrize("pfad, meldung", [
    ("/Gr%C3%BC%C3%9F%20Gott/Ober", "Seite nicht gefunden."),  # alte URL ohne Runde
    ("/Gr%C3%BC%C3%9F%20Gott/Ober/3", "Runde '3' gibt es in Grüß Gott nicht."),
    ("/Gr%C3%BC%C3%9F%20Gott/Ober/0", "Runde '0' gibt es in Grüß Gott nicht."),
    ("/Gr%C3%BC%C3%9F%20Gott/Ober/x", "Runde 'x' gibt es in Grüß Gott nicht."),
    ("/Gr%C3%BC%C3%9F%20Gott/Sau/1", "Tisch 'Sau' gibt es in Grüß Gott nicht."),
])
def test_ungueltige_tisch_urls(pfad, meldung):
    assert fehler(app_haupt.seite_anzeigen(pfad)) == meldung
