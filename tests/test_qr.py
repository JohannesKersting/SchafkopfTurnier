import os

import pytest

import einstellungen
import qr
import turnier as t


@pytest.fixture
def turnier(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path))
    t.cache_leeren()
    t.Turnier(name="Grüß Gott", runden=2, spiele_pro_runde=1, startpunkte=0, tische=["Ober", "10"],
              spieler=list("ABCD"), basis_url="http://x:8050/").erstellen()
    return t.Turnier.laden("Grüß Gott")


def test_tisch_url_mit_runde():
    assert qr.tisch_url("http://x:8050/", "Grüß Gott", "Ober", 2) == "http://x:8050/Gr%C3%BC%C3%9F%20Gott/Ober/2"


def test_ein_code_pro_tisch_und_runde(turnier):
    ordner = os.path.join(turnier.pfad, qr.QR_ORDNER)
    os.makedirs(ordner)
    open(os.path.join(ordner, "Ober.png"), "wb").close()  # alter Code ohne Runde

    qr.qr_codes_erzeugen(turnier)

    assert sorted(f for f in os.listdir(ordner) if f.endswith(".png")) == [
        "10_runde1.png", "10_runde2.png", "Ober_runde1.png", "Ober_runde2.png"]
    with open(os.path.join(ordner, "alle.html"), encoding="utf-8") as f:
        seite = f.read()
    # Ein Zettel pro Tisch, darauf alle Runden
    assert seite.count("<section>") == 2
    assert seite.index("Tisch Ober") < seite.index("Ober_runde1.png") < seite.index("Ober_runde2.png") \
        < seite.index("Tisch 10")


def test_wlan_nur_auf_der_frisch_erzeugten_druckseite(turnier, monkeypatch):
    import wlan
    monkeypatch.setattr(wlan, "aktuelles_wlan", lambda: ("Turnier-WLAN", "geheim123"))
    turnier.wlan_qr_zeigen = True
    ordner = qr.qr_codes_erzeugen(turnier)

    seite = wlan.tischzettel_seite(turnier)
    assert seite.count(">WLAN</figcaption>") == 2  # auf jedem Tischzettel
    assert "geheim123" in seite
    with open(os.path.join(ordner, "alle.html"), encoding="utf-8") as f:
        assert "geheim123" not in f.read()
    turnier.wlan_qr_zeigen = False
    assert "geheim123" not in wlan.tischzettel_seite(turnier)
