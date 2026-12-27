import importlib.util
import os

import pytest

import einstellungen
import turnier as t
import zugriff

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


# --- Admin nur auf dem eigenen Rechner ---

FREMD = "203.0.113.7"  # reservierte Beispieladresse, gehört nie diesem Rechner


def seite(pfad, adresse):
    with app_haupt.server.test_request_context(environ_base={"REMOTE_ADDR": adresse}):
        return app_haupt.seite_anzeigen(pfad)


@pytest.mark.parametrize("pfad", ["/admin", "/admin/Gr%C3%BC%C3%9F%20Gott/Ober/1",
                                  "/admin/Gr%C3%BC%C3%9F%20Gott/protokoll",
                                  "/admin/Gr%C3%BC%C3%9F%20Gott/druck"])
def test_admin_nur_lokal(pfad):
    assert fehler(seite(pfad, FREMD)) == zugriff.MELDUNG
    assert zugriff.MELDUNG not in str(seite(pfad, "127.0.0.1"))


def test_admin_link_nur_lokal():
    assert "/admin" in str(seite("/", "127.0.0.1")) and "/admin" not in str(seite("/", FREMD))


def test_fremde_koennen_keine_admin_callbacks_ausloesen():
    with app_haupt.server.test_client() as client:
        client.get("/_dash-dependencies", environ_base={"REMOTE_ADDR": "127.0.0.1"})  # registriert alle Callbacks
        ausgaben = list(app_haupt.app.callback_map)
        geschuetzt = [a for a in ausgaben if "admin-" in a or "korrektur-" in a or "protokoll-" in a]
        assert len(geschuetzt) >= 9 and len(ausgaben) > len(geschuetzt)
        for ausgabe in geschuetzt:
            antwort = client.post("/_dash-update-component", json={"output": ausgabe},
                                  environ_base={"REMOTE_ADDR": FREMD})
            assert antwort.status_code == 403, ausgabe
        # Der eigene Rechner und die Tischseite kommen durch
        for ausgabe, adresse in [("seite.children", FREMD), ("korrektur-stand.data", "127.0.0.1")]:
            anfrage = {"json": {"output": ausgabe}, "environ_base": {"REMOTE_ADDR": adresse}}
            with app_haupt.server.test_request_context("/_dash-update-component", method="POST", **anfrage):
                assert app_haupt.server.preprocess_request() is None


@pytest.mark.parametrize("adresse, eigene", [
    ("127.0.0.1", True), ("::1", True), (FREMD, False), ("0.0.0.0", False), ("", False), (None, False),
])
def test_eigene_adresse(adresse, eigene):
    assert zugriff.ist_eigene_adresse(adresse) == eigene


def test_anfragen_fremder_webseiten():
    """Ohne Erlaubnis können fremde Webseiten nur solche Formate schicken, kein JSON."""
    with app_haupt.server.test_client() as client:
        for art in ("text/plain", "application/x-www-form-urlencoded", None):
            antwort = client.post("/_dash-update-component", data='{"output": "korrektur-stand.data"}',
                                  content_type=art, environ_base={"REMOTE_ADDR": "127.0.0.1"})
            assert antwort.status_code == 415
