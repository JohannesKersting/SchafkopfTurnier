import einstellungen
import turnier as t
from seiten import anleitung


def texte(komponente) -> str:
    """Aller Text einer Dash-Komponente, rekursiv."""
    if isinstance(komponente, (str, int)):
        return str(komponente)
    kinder = getattr(komponente, "children", None)
    if kinder is None:
        return ""
    return " ".join(texte(k) for k in (kinder if isinstance(kinder, list) else [kinder]) if k is not None)


def test_regeln_aus_dem_turnier(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path))
    t.cache_leeren()
    t.Turnier(name="Regeln", runden=3, spiele_pro_runde=6, startpunkte=50, tische=["Ober"], spieler=list("ABCD"),
              tarife={"sauspiel": 10, "solo": 20, "schneider": 10, "laufende": 10, "tout": 2, "sie": 4},
              zusammenwerfen_erlaubt=True).erstellen()
    text = " ".join(" ".join(texte(f) for f in anleitung.regeln(t.Turnier.laden("Regeln"))).split())
    assert "3 Runden mit je 6 Spielen" in text and "50 Punkten" in text
    assert "Sauspiel 10" in text and "Farbsolo und Wenz 20" in text and "Tout ×2" in text and "Sie ×4" in text
    assert "wird zusammengeworfen" in text and "Eichel-Ober" not in text


def test_muss_spiel_ohne_zusammenwerfen(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path))
    t.cache_leeren()
    t.Turnier(name="Muss", runden=1, spiele_pro_runde=1, startpunkte=0, tische=["Ober"],
              spieler=list("ABCD")).erstellen()
    text = " ".join(texte(f) for f in anleitung.regeln(t.Turnier.laden("Muss")))
    assert "Eichel-Ober" in text and "Renonce" in text and "zusammengeworfen" not in text


def test_wlan_qr_inhalt_maskiert_sonderzeichen():
    import wlan
    assert wlan.qr_inhalt('Haus;1', 'a:b"c') == 'WIFI:T:WPA;S:Haus\;1;P:a\\:b\\"c;;'
    assert wlan.qr_inhalt("Offen", "") == "WIFI:T:nopass;S:Offen;;"


def test_wlan_code_nur_mit_freigabe(tmp_path, monkeypatch):
    import wlan
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(wlan, "aktuelles_wlan", lambda: ("Turnier-WLAN", "geheim123"))
    t.cache_leeren()
    t.Turnier(name="W", runden=1, spiele_pro_runde=1, startpunkte=0, tische=["Ober"],
              spieler=list("ABCD")).erstellen()
    turnier = t.Turnier.laden("W")
    assert "geheim123" not in texte(anleitung.konzept(turnier))
    turnier.wlan_qr_zeigen = True
    assert "geheim123" in texte(anleitung.konzept(turnier))
    assert "data:image/png;base64," in str(anleitung.konzept(turnier))
