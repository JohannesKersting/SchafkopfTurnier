import os
from datetime import datetime

import einstellungen
import turnier as t
import wertung
from seiten import turnier_seite


def test_datum_des_ersten_spiels(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path))
    t.cache_leeren()
    t.Turnier(name="D", runden=1, spiele_pro_runde=3, startpunkte=0, tische=["Ober"], spieler=list("ABCD")).erstellen()
    turnier = t.Turnier.laden("D")
    assert turnier_seite.turnier_datum(turnier) is None
    tr = turnier.tisch_anlegen(1, "Ober", list("ABCD"))
    turnier.spiel_eintragen(tr, ["A", "B"], wertung.SAUSPIEL)

    # Über Mitternacht gespielt, und die Dateien später kopiert: Es zählt der Tag des ersten Spiels
    protokoll = turnier.tisch_datei(1, "Ober", "protokoll")
    with open(protokoll, "w", encoding="utf-8") as f:
        f.write("\n".join(["\t".join(t.PROTOKOLL_SPALTEN), "2026-12-24 18:00:00\tAngelegt\t\t\t\t",
                           "2026-12-26 23:50:00\tEingetragen\t1\t\t\t", "2026-12-27 00:10:00\tEingetragen\t2\t\t\t"]))
    spiele = turnier.tisch_datei(1, "Ober", "spiele")
    kopiert = datetime(2027, 1, 5, 12).timestamp()
    os.utime(spiele, (kopiert, kopiert))
    assert turnier_seite.turnier_datum(turnier) == "26.12.2026"

    os.remove(protokoll)  # älteres Turnier ohne Protokoll
    assert turnier_seite.turnier_datum(turnier) == "05.01.2027"
