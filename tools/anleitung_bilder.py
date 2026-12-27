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
SAU = ["Toni", "Maria", "Girgl", "Anni"]  # sitzen in Runde 1 noch nirgends


def demo_turnier(data_dir: str) -> None:
    einstellungen.DATA_DIR = data_dir
    turnier = t.Turnier(name=TURNIER, runden=2, spiele_pro_runde=8, startpunkte=100, tische=["Ober", "Unter", "Sau"],
                        spieler=OBER + UNTER + SAU, basis_url=BASIS)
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

    # Unter, Runde 2: frisch angelegt, noch kein Spiel
    turnier.tisch_anlegen(2, "Unter", ["Resi", "Hans", "Vroni", "Kathi"])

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


def ausschnitt(seite, name: str) -> None:
    """Nur die Kacheln und den Knopf darunter, ohne den gleichbleibenden Kopf der Seite."""
    seite.wait_for_timeout(400)
    oben = seite.locator("button.kachel").first.bounding_box()
    unten = seite.get_by_role("button", name="Punkte eintragen").bounding_box()
    rand = 12
    seite.screenshot(path=os.path.join(ZIEL, f"{name}.png"), clip={
        "x": 0, "y": oben["y"] - rand,
        "width": HANDY["viewport"]["width"], "height": unten["y"] + unten["height"] + rand - (oben["y"] - rand)})
    print("  ", name)


# Nummerierte Marken neben Elementen, Gegenstück zu seiten/anleitung.marke. Jede Marke: (JS-Ausdruck fürs Element,
# Nummer, Seite). Bei "links" und "rechts" zählt der Text im Element, nicht seine volle Breite,
# "ecke" setzt die Marke auf die Ecke oben rechts des Elements, dort steht bei Knöpfen und Listen kein Text.
# Marken eines früheren Bildes auf derselben Seite werden vorher entfernt.
MARKEN_JS = """marken => {
    document.querySelectorAll(".anleitung-marke").forEach(m => m.remove());
    for (const [finden, nummer, seite] of marken) {
        const el = eval(finden);
        const bereich = document.createRange();
        bereich.selectNodeContents(el);
        const r = seite === "ecke" ? el.getBoundingClientRect() : bereich.getBoundingClientRect();
        const oben = seite === "ecke" ? r.top - 34 : r.top + r.height / 2 - 20;
        const links = seite === "ecke" ? r.right - 44 : seite === "rechts" ? r.right + 8 : r.left - 48;
        const m = document.createElement("div");
        m.textContent = nummer;
        m.className = "anleitung-marke";
        Object.assign(m.style, {
            position: "absolute", zIndex: 9999, width: "40px", height: "40px", borderRadius: "50%",
            background: "#143808", color: "#fffaf0", font: "700 24px Vollkorn, serif", fontVariantNumeric: "lining-nums",
            display: "flex", alignItems: "center", justifyContent: "center",
            boxShadow: "0 0 0 3px #fffaf0, 0 1px 4px rgba(0,0,0,.4)",
            top: `${oben + window.scrollY}px`,
            left: `${Math.max(2, links)}px`,
        });
        document.body.appendChild(m);
    }
}"""


def markieren(seite, marken) -> None:
    seite.evaluate(MARKEN_JS, marken)


def bilder_machen() -> None:
    os.makedirs(ZIEL, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")

        handy = browser.new_context(**HANDY)
        seite = handy.new_page()

        # Tisch anlegen: Der Tisch Sau ist in Runde 1 noch leer. Nur zwei Plätze, damit man sieht,
        # dass als Nächstes Platz 3 (unten rechts) dran ist
        seite.goto(tisch_url("Sau", 1))
        seite.get_by_text("Wer sitzt am Tisch?").wait_for()
        for i, name in enumerate(SAU[:2]):
            seite.locator(".kachel").nth(i).locator("button.dash-dropdown").click()
            seite.locator(".dash-dropdown-content [role=option]", has_text=name).click()
            if seite.locator(".dash-dropdown-content").count():
                seite.keyboard.press("Escape")
        bild(seite, "tisch_anlegen")

        # Der Tisch auf einen Blick: frischer Tisch, mit Nummern zu den Erklärungen auf der Folie
        seite.goto(tisch_url("Unter", 2))
        seite.get_by_role("button", name="Punkte eintragen").wait_for()
        seite.wait_for_timeout(400)
        markieren(seite, [
            ("[...document.querySelectorAll('#tisch-inhalt p')].find(p => p.textContent.includes('Spiel 1'))", 1,
             "links"),
            ("document.querySelector('.kachel-punkte')", 2, "rechts"),
            ("document.querySelector('.badge-geber:not(.invisible)')", 3, "links"),
        ])
        bild(seite, "spielstand")

        # Spielergebnisse eintragen: derselbe frische Tisch, je Szenario die Gewinner gewählt
        for name, gewinner in [("gewinner_sauspiel", ["Resi", "Vroni"]), ("gewinner_solo", ["Hans"]),
                               ("gewinner_verloren", ["Resi", "Kathi", "Vroni"])]:
            seite.goto(tisch_url("Unter", 2))
            seite.get_by_role("button", name="Punkte eintragen").wait_for()
            for spieler in gewinner:
                seite.locator("button.kachel", has_text=spieler).click()
            seite.get_by_text(f"{len(gewinner)} Gewinner gewählt").wait_for()
            ausschnitt(seite, name)

        # Sauspiel eintragen: frischer Tisch, Schritte 1 bis 4 markiert
        laufende = ("[...document.querySelectorAll('.small.text-muted')].find(e => e.textContent === 'Laufende')",)
        punkte = ("document.querySelector('.d-flex.justify-content-between.py-1').parentElement",)
        bestaetigen = ("[...document.querySelectorAll('button')].find(b => b.textContent === 'Bestätigen')",)
        seite.goto(tisch_url("Unter", 2))
        knopf = seite.get_by_role("button", name="Punkte eintragen")
        knopf.wait_for()
        seite.locator("button.kachel", has_text="Resi").click()
        seite.locator("button.kachel", has_text="Vroni").click()
        knopf.click()
        seite.get_by_text("Laufende").wait_for()
        seite.get_by_role("button", name="Schneider").click()
        seite.get_by_role("button", name="3 (").click()
        seite.wait_for_timeout(400)
        markieren(seite, [
            ("document.querySelector('.auswahl-raster')", 1, "ecke"),
            (*laufende, 2, "rechts"),
            (*punkte, 3, "ecke"),
            (*bestaetigen, 4, "links"),
        ])
        bild(seite, "sauspiel")

        # Farbsolo und Wenz eintragen: Schritte 1 bis 6, verteilt auf zwei Bilder
        seite.goto(tisch_url("Unter", 2))
        knopf.wait_for()
        seite.locator("button.kachel", has_text="Hans").click()
        seite.get_by_text("1 Gewinner gewählt").wait_for()
        knopf.click()
        seite.get_by_text("Farbsolo oder Wenz?").wait_for()
        seite.wait_for_timeout(400)
        markieren(seite, [("[...document.querySelectorAll('p')].find(p => p.textContent === 'Farbsolo oder Wenz?')",
                           1, "links")])
        bild(seite, "solo_oder_wenz")
        seite.get_by_role("button", name="Farbsolo", exact=True).click()
        seite.get_by_text("Laufende").wait_for()
        seite.get_by_role("button", name="3 (").click()
        seite.wait_for_timeout(400)
        markieren(seite, [
            ("document.querySelector('.auswahl-raster')", 2, "ecke"),
            (*laufende, 3, "rechts"),
            ("[...document.querySelectorAll('button')].find(b => b.textContent.includes('Herzsolo'))", 4, "rechts"),
            (*punkte, 5, "ecke"),
            (*bestaetigen, 6, "links"),
        ])
        bild(seite, "solo")

        # Verlauf und Korrektur: Ober in Runde 1 hat schon Spiele. Erst die Knöpfe, dann der Verlauf selbst
        knopf_js = "[...document.querySelectorAll('button')].find(b => b.textContent === '{}')"
        seite.goto(tisch_url("Ober", 1))
        knopf.wait_for()
        seite.wait_for_timeout(400)
        markieren(seite, [(knopf_js.format("Spielverlauf"), 1, "links"),
                          (knopf_js.format("Letztes Spiel rückgängig"), 3, "rechts")])
        bild(seite, "korrektur")
        seite.get_by_role("button", name="Spielverlauf").click()
        seite.get_by_text("Runde 1 · Spielverlauf").wait_for()
        seite.wait_for_timeout(400)
        markieren(seite, [("[...document.querySelectorAll('p')].find(p => p.textContent.endsWith('Spielverlauf'))", 2,
                           "links")])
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
            bilder_machen()
        finally:
            app.terminate()
            app.wait()


if __name__ == "__main__":
    main()
