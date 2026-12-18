"""Erzeugt die Handy-Screenshots für die Anleitung (app/assets/anleitung/).

Legt ein Demo-Turnier in einem temporären Ordner an, startet die App dazu und klickt sich mit Playwright
durch die Tischseite. Nach Änderungen an der Oberfläche einfach neu ausführen:

    python tools/anleitung_bilder.py

Nutzt das installierte Google Chrome (kein Browser-Download nötig).
"""

import os
import socket
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

PROJEKT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(PROJEKT, "app")
ZIEL = os.path.join(APP, "assets", "anleitung")
PORT = 8099
BASIS = f"http://localhost:{PORT}"
HANDY = {"viewport": {"width": 390, "height": 760}, "device_scale_factor": 2, "is_mobile": True, "has_touch": True}

sys.path.insert(0, APP)

import einstellungen  # noqa: E402
import qr  # noqa: E402
import turnier as t  # noqa: E402
import wertung  # noqa: E402

TURNIER = "Schafkopfrennen"
OBER = ["Sepp", "Resi", "Hans", "Vroni"]
UNTER = ["Michl", "Kathi", "Franz", "Liesl"]


def demo_turnier(data_dir: str) -> None:
    einstellungen.DATA_DIR = data_dir
    turnier = t.Turnier(name=TURNIER, runden=2, spiele_pro_runde=8, startpunkte=100, tische=["Ober", "Unter"],
                        spieler=OBER + UNTER, basis_url=BASIS)
    turnier.erstellen()
    turnier = t.Turnier.laden(TURNIER)

    # Ober, Runde 1: mitten in der Runde
    turnier.tisch_anlegen(1, "Ober", OBER)
    for gewinner, art, stufe, laufende in [
        (["Sepp", "Hans"], wertung.SAUSPIEL, "Spiel", 0),
        (["Resi"], wertung.SOLO, "Schneider", 3),
        (["Resi", "Hans", "Vroni"], wertung.WENZ, "Spiel", 0),
    ]:
        turnier.spiel_eintragen(turnier.tischrunde(1, "Ober"), gewinner, art, stufe, laufende)

    # Unter, Runde 1: fertig gespielt
    turnier.tisch_anlegen(1, "Unter", UNTER)
    for i in range(turnier.spiele_pro_runde):
        gewinner = [UNTER[i % 4], UNTER[(i + 2) % 4]] if i % 3 else [UNTER[i % 4]]
        art = wertung.SAUSPIEL if len(gewinner) == 2 else wertung.SOLO
        turnier.spiel_eintragen(turnier.tischrunde(1, "Unter"), gewinner, art)

    qr.qr_codes_erzeugen(turnier)


def warten_auf_port() -> None:
    for _ in range(100):
        try:
            socket.create_connection(("localhost", PORT), timeout=0.2).close()
            return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError("App startet nicht")


def tisch_url(tisch: str, runde: int) -> str:
    return qr.tisch_url(BASIS, TURNIER, tisch, runde)


def bild(seite, name: str) -> None:
    seite.wait_for_timeout(400)  # Dash zeichnet nach
    seite.screenshot(path=os.path.join(ZIEL, f"{name}.png"))
    print("  ", name)


def bilder_machen(data_dir: str) -> None:
    os.makedirs(ZIEL, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")

        # Tischzettel mit QR-Codes, wie er auf dem Tisch liegt
        seite = browser.new_page(viewport={"width": 800, "height": 600}, device_scale_factor=2)
        seite.goto("file://" + os.path.join(data_dir, TURNIER, qr.QR_ORDNER, "alle.html"))
        seite.locator("section").first.screenshot(path=os.path.join(ZIEL, "qr_zettel.png"))
        print("   qr_zettel")
        seite.close()

        handy = browser.new_context(**HANDY)
        seite = handy.new_page()

        # Tisch anlegen: Runde 2 am Tisch Ober ist noch leer
        seite.goto(tisch_url("Ober", 2))
        seite.get_by_text("Wer sitzt am Tisch?").wait_for()
        for i, name in enumerate(["Sepp", "Michl", "Resi", "Kathi"]):
            seite.locator(".kachel").nth(i).locator("button.dash-dropdown").click()
            seite.locator(".dash-dropdown-content [role=option]", has_text=name).click()
            if seite.locator(".dash-dropdown-content").count():
                seite.keyboard.press("Escape")
        bild(seite, "tisch_anlegen")

        # Gewinner antippen
        seite.goto(tisch_url("Ober", 1))
        knopf = seite.get_by_role("button", name="Punkte eintragen")
        knopf.wait_for()
        bild(seite, "spielstand")
        seite.locator("button.kachel", has_text="Sepp").click()
        seite.locator("button.kachel", has_text="Vroni").click()
        bild(seite, "gewinner")

        # Sauspiel eintragen
        knopf.click()
        seite.get_by_text("Laufende").wait_for()
        seite.get_by_role("button", name="Schneider").click()
        bild(seite, "sauspiel")
        seite.get_by_role("button", name="Abbrechen").click()

        # Solo: Abbrechen lässt Sepp und Vroni gewählt, also beide abwählen und nur Hans wählen
        seite.locator("button.kachel", has_text="Sepp").click()
        seite.locator("button.kachel", has_text="Vroni").click()
        seite.locator("button.kachel", has_text="Hans").click()
        seite.get_by_text("1 Gewinner gewählt").wait_for()
        knopf.click()
        seite.get_by_text("Solo oder Wenz?").wait_for()
        bild(seite, "solo_oder_wenz")
        seite.get_by_role("button", name="Solo", exact=True).click()
        seite.get_by_text("Laufende").wait_for()
        seite.get_by_role("button", name="3 (").click()
        bild(seite, "solo")
        seite.get_by_role("button", name="Abbrechen").click()

        # Verlauf
        seite.get_by_role("button", name="Verlauf").click()
        seite.wait_for_timeout(300)
        bild(seite, "verlauf")

        # Rundenende
        seite.goto(tisch_url("Unter", 1))
        seite.get_by_text("Runde 1 beendet").wait_for()
        bild(seite, "rundenende")

        browser.close()


def main() -> None:
    with tempfile.TemporaryDirectory() as data_dir:
        demo_turnier(data_dir)
        app = subprocess.Popen([sys.executable, "app.py"], cwd=APP,
                               env={**os.environ, "DATA_DIR": data_dir, "PORT": str(PORT)},
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            warten_auf_port()
            print(f"Bilder nach {ZIEL}:")
            bilder_machen(data_dir)
        finally:
            app.terminate()
            app.wait()


if __name__ == "__main__":
    main()
