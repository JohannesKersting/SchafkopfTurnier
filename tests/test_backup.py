import os
import shutil

import pytest

import einstellungen
import turnier as t
import wertung


@pytest.fixture
def turnier(tmp_path, monkeypatch):
    monkeypatch.setattr(einstellungen, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(einstellungen, "BACKUP_DIR", "")
    t.cache_leeren()
    t.Turnier(name="B", runden=1, spiele_pro_runde=4, startpunkte=0, tische=["Ober"],
              spieler=list("ABCD")).erstellen()
    turnier = t.Turnier.laden("B")
    turnier.tisch_anlegen(1, "Ober", list("ABCD"))
    return turnier


def sicherungen(ordner) -> list[str]:
    return sorted(os.listdir(os.path.join(ordner, t.BACKUP_ORDNER)))


def test_jeder_stand_der_spiele_datei_wird_gesichert(turnier):
    for _ in range(2):
        turnier.spiel_eintragen(turnier.tischrunde(1, "Ober"), ["A", "B"], wertung.SAUSPIEL)
    kopien = sicherungen(turnier.pfad)
    # turnier.yaml beim Erstellen, Spiele-Datei beim Anlegen und nach jedem Spiel; die Punkte-Datei nicht
    assert [k.split("_", 2)[2] for k in kopien] == ["turnier.yaml"] + ["runde1_Ober_spiele.tsv"] * 3


def test_wiederherstellen_durch_kopieren(turnier):
    turnier.spiel_eintragen(turnier.tischrunde(1, "Ober"), ["A", "B"], wertung.SAUSPIEL)
    nach_spiel_1 = sicherungen(turnier.pfad)[-1]
    turnier.spiel_eintragen(turnier.tischrunde(1, "Ober"), ["A", "C"], wertung.SAUSPIEL)

    shutil.copyfile(os.path.join(turnier.pfad, t.BACKUP_ORDNER, nach_spiel_1),
                    turnier.tisch_datei(1, "Ober", "spiele"))
    assert len(turnier.tischrunde(1, "Ober").spiele) == 1


def test_spiegel_nach_backup_dir(turnier, tmp_path, monkeypatch):
    stick = tmp_path / "stick"
    monkeypatch.setattr(einstellungen, "BACKUP_DIR", str(stick))
    turnier.spiel_eintragen(turnier.tischrunde(1, "Ober"), ["A", "B"], wertung.SAUSPIEL)
    t.spiegel_abwarten()
    spiegel = stick / "B"
    with open(spiegel / "runde1_Ober_spiele.tsv") as f, open(turnier.tisch_datei(1, "Ober", "spiele")) as g:
        assert f.read() == g.read()
    assert sicherungen(spiegel) == [k for k in sicherungen(turnier.pfad) if k.endswith("spiele.tsv")][-1:]


def test_fehlender_stick_bremst_nicht(turnier, tmp_path, monkeypatch, capsys):
    datei = tmp_path / "keinordner"
    datei.write_text("")  # eine Datei statt eines Ordners: Spiegeln schlägt fehl
    monkeypatch.setattr(einstellungen, "BACKUP_DIR", str(datei))
    turnier.spiel_eintragen(turnier.tischrunde(1, "Ober"), ["A", "B"], wertung.SAUSPIEL)
    t.spiegel_abwarten()
    assert len(turnier.tischrunde(1, "Ober").spiele) == 1
    assert "Backup nach" in capsys.readouterr().out


def test_beim_start_alles_spiegeln(turnier, tmp_path, monkeypatch):
    turnier.spiel_eintragen(turnier.tischrunde(1, "Ober"), ["A", "B"], wertung.SAUSPIEL)
    stick = tmp_path / "stick"
    monkeypatch.setattr(einstellungen, "BACKUP_DIR", str(stick))
    t.alles_spiegeln()
    t.spiegel_abwarten()
    assert sorted(os.listdir(stick / "B")) == ["backup", "runde1_Ober_protokoll.tsv", "runde1_Ober_spiele.tsv",
                                              "turnier.yaml"]
