import pytest

import einstellungen
import turnier as t
from seiten import protokoll

SPALTEN = "\t".join(t.PROTOKOLL_SPALTEN)


@pytest.fixture
def turnier(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path))
    t.cache_leeren()
    t.Turnier(name="P", runden=2, spiele_pro_runde=4, startpunkte=0, tische=["Ober", "Sau"],
              spieler=list("ABCD")).erstellen()
    return t.Turnier.laden("P")


def schreiben(turnier, runde, tisch, *zeilen):
    with open(turnier.tisch_datei(runde, tisch, "protokoll"), "w", encoding="utf-8") as f:
        f.write("\n".join([SPALTEN] + [f"2026-12-24 {zeit}\t{aktion}\t1\t\t{text}\t" for zeit, aktion, text in zeilen]))


@pytest.fixture
def gefuellt(turnier):
    schreiben(turnier, 1, "Ober", ("10:00:00", "Eingetragen", "o1"), ("10:05:00", "Geändert", "o2"),
              ("10:05:00", "Gelöscht", "o3"))
    schreiben(turnier, 1, "Sau", ("10:01:00", "Eingetragen", "s1"), ("10:06:00", "Eingefügt", "s2"))
    schreiben(turnier, 2, "Ober", ("11:00:00", "Zurückgenommen", "o4"))
    return turnier


def reihenfolge(turnier, ansicht, nur_korrekturen):
    text = str(protokoll.inhalt(turnier, ansicht, nur_korrekturen))
    return sorted((n for n in ("o1", "o2", "o3", "o4", "s1", "s2") if f"'{n}'" in text),
                  key=lambda n: text.index(f"'{n}'"))


@pytest.mark.parametrize("ansicht, nur_korrekturen, erwartet", [
    (protokoll.CHRONOLOGISCH, False, ["o4", "s2", "o3", "o2", "s1", "o1"]),
    (protokoll.CHRONOLOGISCH, True, ["o4", "s2", "o3", "o2"]),
    (protokoll.NACH_TISCH, False, ["o1", "o2", "o3", "o4", "s1", "s2"]),
    (protokoll.NACH_TISCH, True, ["o2", "o3", "o4", "s2"]),
])
def test_reihenfolge_und_filter(gefuellt, ansicht, nur_korrekturen, erwartet):
    assert reihenfolge(gefuellt, ansicht, nur_korrekturen) == erwartet


def test_leer(turnier):
    assert "Noch keine Einträge" in str(protokoll.inhalt(turnier, protokoll.CHRONOLOGISCH, True))
    schreiben(turnier, 1, "Ober", ("10:00:00", "Eingetragen", "o1"))
    assert "Bisher keine Korrekturen" in str(protokoll.inhalt(turnier, protokoll.CHRONOLOGISCH, True))


def test_html_ist_maskiert_und_vollstaendig(turnier):
    schreiben(turnier, 1, "Ober", *[("10:00:00", "Eingetragen", f"<b>{i}</b> & \"x\"") for i in range(300)])
    html = protokoll.als_html(protokoll.inhalt(turnier, protokoll.CHRONOLOGISCH, False))
    assert html.count("<tr>") == 300 and "<b>" not in html
    assert "&lt;b&gt;299&lt;/b&gt; &amp; &quot;x&quot;" in html and 'href="/admin/P/Ober/1"' in html
