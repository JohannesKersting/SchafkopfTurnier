"""Lasttest: ein Turnier in voller Größe, gespielt über die echte Oberfläche.

Legt ein Turnier in einem temporären Ordner an und startet die App dazu. Pro Tisch klickt ein simulierter
Schreiber im Browser (Handyansicht) alle Spiele ein, alle Tische gleichzeitig. Nebenher sind die Turnierseite
auf dem Beamer und mehrere Zuschauer-Handys offen, die zwischen den Tabs wechseln. Ab und zu wird ein Spiel
rückgängig gemacht und neu eingetragen.

Am Ende wird geprüft, dass in den Dateien genau die eingetragenen Spiele stehen und die Rangliste stimmt,
und es werden die Antwortzeiten ausgegeben.

    python tools/lasttest.py                       # 6 Tische, 32 Spiele, 2 Runden
    python tools/lasttest.py --tische 2 --spiele 4 --runden 1 --zuschauer 2    # kurzer Probelauf
    python tools/lasttest.py --behalten            # gespieltes Turnier danach nach data/Lasttest kopieren

Die Pause zwischen zwei Spielen ist viel kürzer als am echten Tisch, die Last also deutlich höher.
Nutzt das installierte Google Chrome (kein Browser-Download nötig).
"""

import argparse
import asyncio
import os
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

from playwright.async_api import async_playwright

PROJEKT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(PROJEKT, "app")
PORT = 8098
BASIS = f"http://localhost:{PORT}"
HANDY = {"viewport": {"width": 390, "height": 760}, "device_scale_factor": 2, "is_mobile": True, "has_touch": True}
TURNIER = "Lasttest"
TISCHNAMEN = ["Eichel", "Gras", "Herz", "Schellen", "Ober", "Unter", "Sau", "König", "Zehn", "Neun"]
WARTEN_MS = 30_000

sys.path.insert(0, APP)

import auswertung  # noqa: E402
import einstellungen  # noqa: E402
import qr  # noqa: E402
import turnier as t  # noqa: E402
import wertung  # noqa: E402


def zufallsspiel(zufall: random.Random, spieler: list[str]) -> dict:
    """Ein Spiel mit grob realistischer Verteilung, wie der Schreiber es einträgt."""
    wurf = zufall.random()
    if wurf < 0.7:
        gewinner = zufall.sample(spieler, 2)
        art = wertung.SAUSPIEL
        stufe = zufall.choices(wertung.STUFEN, [75, 20, 5])[0]
    else:
        solist = zufall.choice(spieler)
        gewinner = [solist] if wurf < 0.9 else [s for s in spieler if s != solist]
        art = zufall.choice([wertung.SOLO, wertung.WENZ])
        stufe = zufall.choices(wertung.STUFEN + [wertung.TOUT], [70, 20, 5, 5])[0]
    # Keine Laufenden am häufigsten, dann seltener, je mehr es sind (beim Wenz gibt es nur 2 bis 4)
    optionen = wertung.laufende_optionen(art)
    laufende = zufall.choices(optionen, [70] + [30 / 2 ** i for i in range(1, len(optionen))])[0]
    herzsolo = art == wertung.SOLO and zufall.random() < 0.25
    if art == wertung.SOLO and len(gewinner) == 1 and laufende == wertung.SIE_LAUFENDE:
        stufe, herzsolo = wertung.SIE, False  # Gewonnenes Solo mit allen Laufenden ist ein Sie, die App wählt es mit
    return {"gewinner": gewinner, "art": art, "stufe": stufe, "laufende": laufende, "herzsolo": herzsolo}


async def text_abwarten(seite, text: str) -> None:
    await seite.wait_for_function("t => document.body.innerText.includes(t)", arg=text, timeout=WARTEN_MS)


class Schreiber:
    """Ein Handy an einem Tisch: legt den Tisch an und trägt alle Spiele der Runde ein."""

    def __init__(self, browser, tisch: str, runde: int, spieler: list[str], anzahl: int, pause: float, seed: int):
        self.browser, self.tisch, self.runde, self.spieler = browser, tisch, runde, spieler
        self.anzahl, self.pause = anzahl, pause
        self.zufall = random.Random(seed)
        self.eingetragen: list[dict] = []
        self.zeiten: list[float] = []
        self.rueckgaengig = 0

    async def los(self) -> None:
        kontext = await self.browser.new_context(**HANDY)
        seite = await kontext.new_page()
        await seite.goto(qr.tisch_url(BASIS, TURNIER, self.tisch, self.runde))
        await self.anlegen(seite)
        while len(self.eingetragen) < self.anzahl:
            await self.eintragen(seite, zufallsspiel(self.zufall, self.spieler))
            # Ab und zu fällt ein Fehler auf: letztes Spiel zurücknehmen und gleich neu eintragen
            if self.zufall.random() < 0.05 and len(self.eingetragen) < self.anzahl:
                await self.zuruecknehmen(seite)
                await self.eintragen(seite, zufallsspiel(self.zufall, self.spieler))
        await text_abwarten(seite, f"Runde {self.runde} beendet")
        await kontext.close()

    async def anlegen(self, seite) -> None:
        await text_abwarten(seite, "Wer sitzt am Tisch?")
        for platz, name in enumerate(self.spieler, start=1):
            kachel = seite.locator(".kachel", has_text=f"Platz {platz}")
            await kachel.locator("button.dash-dropdown:not([disabled])").click(timeout=WARTEN_MS)
            await seite.locator(".dash-dropdown-content [role=option]", has_text=name).click()
            if await seite.locator(".dash-dropdown-content").count():
                await seite.keyboard.press("Escape")
        await seite.get_by_role("button", name="Tisch starten").click()
        await text_abwarten(seite, "Spiel 1 von")

    async def eintragen(self, seite, spiel: dict) -> None:
        await asyncio.sleep(self.pause * self.zufall.uniform(0.5, 1.5))
        nummer = len(self.eingetragen) + 1
        for name in spiel["gewinner"]:
            await seite.locator("button.kachel", has_text=name).click()
        await text_abwarten(seite, f"{len(spiel['gewinner'])} Gewinner gewählt")
        await seite.get_by_role("button", name="Punkte eintragen").click()
        if spiel["art"] != wertung.SAUSPIEL:
            await seite.get_by_role("button", name=spiel["art"], exact=True).click(timeout=WARTEN_MS)
        await text_abwarten(seite, "Laufende")
        if spiel["stufe"] not in (wertung.STUFEN[0], wertung.SIE):
            await seite.locator("button", has_text=spiel["stufe"]).first.click()
        if spiel["laufende"]:
            await seite.locator("button", has_text=f"{spiel['laufende']} (").first.click()
        if spiel["herzsolo"]:
            await seite.locator("button", has_text="Herzsolo").click()
        await asyncio.sleep(0.3)  # Auswahl kommt per Callback zurück, wie beim echten Antippen
        start = time.monotonic()
        await seite.get_by_role("button", name="Bestätigen").click()
        fertig = (f"Runde {self.runde} beendet" if nummer == self.anzahl else f"Spiel {nummer + 1} von")
        await text_abwarten(seite, fertig)
        self.zeiten.append(time.monotonic() - start)
        self.eingetragen.append(spiel)

    async def zuruecknehmen(self, seite) -> None:
        await seite.get_by_role("button", name="Letztes Spiel rückgängig").click()
        await seite.get_by_role("button", name="Ja").click()
        await text_abwarten(seite, f"Spiel {len(self.eingetragen)} von")
        self.eingetragen.pop()
        self.rueckgaengig += 1


async def zuschauen(browser, ansicht: dict, fertig: asyncio.Event, fehler: list, seed: int) -> None:
    """Turnierseite offen lassen und ab und zu den Tab wechseln, wie Beamer oder neugierige Spieler."""
    zufall = random.Random(seed)
    kontext = await browser.new_context(**ansicht)
    seite = await kontext.new_page()
    seite.on("pageerror", lambda e: fehler.append(f"Zuschauer: {e}"))
    await seite.goto(f"{BASIS}/{TURNIER}")
    while not fertig.is_set():
        tab = zufall.choice(["tische", "verlauf", "rangliste", "highlights"])
        await seite.locator(f".turnier-reiter .nav-link[data-tab={tab}]").click()
        await asyncio.sleep(zufall.uniform(3, 8))
    await kontext.close()


def sitzordnung(spieler: list[str], tische: list[str], runde: int) -> dict[str, list[str]]:
    gemischt = spieler[:]
    random.Random(1000 + runde).shuffle(gemischt)
    return {tisch: gemischt[4 * i:4 * i + 4] for i, tisch in enumerate(tische)}


def pruefen(turnier: t.Turnier, schreiber: list[Schreiber]) -> list[str]:
    """Stimmen die Dateien mit dem überein, was eingetragen wurde, und die Rangliste mit selbst gerechneten Punkten?"""
    fehler = []
    erwartet = dict.fromkeys(turnier.spieler, 0)
    for s in schreiber:
        tr = t.Turnier.laden(TURNIER).tischrunde(s.runde, s.tisch)
        if tr is None:
            fehler.append(f"Runde {s.runde}, {s.tisch}: Datei fehlt")
            continue
        if tr.spieler != s.spieler:
            fehler.append(f"Runde {s.runde}, {s.tisch}: Sitzordnung {tr.spieler} statt {s.spieler}")
        if [g["spiel"] for g in tr.spiele] != list(range(1, len(s.eingetragen) + 1)):
            fehler.append(f"Runde {s.runde}, {s.tisch}: {len(tr.spiele)} Spiele in der Datei, "
                          f"{len(s.eingetragen)} eingetragen")
        for nr, (datei, spiel) in enumerate(zip(tr.spiele, s.eingetragen), start=1):
            punkte = wertung.punkte_aenderungen(turnier.tarife, s.spieler, spiel["gewinner"], spiel["art"],
                                                spiel["stufe"], spiel["laufende"])
            gleich = (datei["spielart"] == spiel["art"] and datei["stufe"] == spiel["stufe"]
                      and datei["laufende"] == spiel["laufende"] and bool(datei["herzsolo"]) == spiel["herzsolo"]
                      and datei["punkte"] == punkte)
            if not gleich:
                fehler.append(f"Runde {s.runde}, {s.tisch}, Spiel {nr}: Datei {datei} statt {spiel}")
            for name, p in punkte.items():
                erwartet[name] += p
    for eintrag in auswertung.rangliste(t.Turnier.laden(TURNIER)):
        if eintrag["gesamt"] != erwartet[eintrag["name"]]:
            fehler.append(f"Rangliste: {eintrag['name']} hat {eintrag['gesamt']}, erwartet {erwartet[eintrag['name']]}")
    return fehler


async def turnier_spielen(args, turnier: t.Turnier) -> tuple[list[Schreiber], list[str]]:
    fehler: list[str] = []
    alle_schreiber = []
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome")
        fertig = asyncio.Event()
        zuschauer = [asyncio.create_task(zuschauen(browser, {"viewport": {"width": 1920, "height": 1080}},
                                                   fertig, fehler, 0))]
        zuschauer += [asyncio.create_task(zuschauen(browser, HANDY, fertig, fehler, i + 1))
                      for i in range(args.zuschauer)]
        for runde in range(1, args.runden + 1):
            start = time.monotonic()
            schreiber = [Schreiber(browser, tisch, runde, spieler, args.spiele, args.pause, seed=100 * runde + i)
                         for i, (tisch, spieler) in enumerate(sitzordnung(turnier.spieler, turnier.tische,
                                                                          runde).items())]
            ergebnisse = await asyncio.gather(*(s.los() for s in schreiber), return_exceptions=True)
            for s, e in zip(schreiber, ergebnisse):
                if isinstance(e, Exception):
                    fehler.append(f"Runde {runde}, {s.tisch}: abgebrochen nach {len(s.eingetragen)} Spielen: "
                                  f"{type(e).__name__}: {' | '.join(str(e).splitlines()[:6])}")
            alle_schreiber += schreiber
            print(f"Runde {runde}: {sum(len(s.eingetragen) for s in schreiber)} Spiele in "
                  f"{time.monotonic() - start:.0f} s")
        fertig.set()
        await asyncio.gather(*zuschauer, return_exceptions=True)
        await browser.close()
    return alle_schreiber, fehler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tische", type=int, default=6)
    parser.add_argument("--spiele", type=int, default=32, help="Spiele pro Runde")
    parser.add_argument("--runden", type=int, default=2)
    parser.add_argument("--zuschauer", type=int, default=6, help="Handys mit offener Turnierseite (plus Beamer)")
    parser.add_argument("--pause", type=float, default=1.0, help="Sekunden zwischen zwei Spielen an einem Tisch")
    parser.add_argument("--behalten", action="store_true",
                        help=f"das gespielte Turnier danach nach data/{TURNIER} kopieren, zum Anschauen in der App")
    args = parser.parse_args()
    ziel = os.path.join(einstellungen.DATA_DIR, TURNIER)
    if args.behalten and os.path.exists(ziel):
        sys.exit(f"{ziel} gibt es schon, bitte erst löschen oder umbenennen.")

    with tempfile.TemporaryDirectory() as data_dir:
        einstellungen.DATA_DIR = data_dir
        spieler = [f"Sp{n:02d}" for n in range(1, 4 * args.tische + 1)]
        t.Turnier(name=TURNIER, runden=args.runden, spiele_pro_runde=args.spiele, startpunkte=0,
                  tische=TISCHNAMEN[:args.tische], spieler=spieler, basis_url=BASIS).erstellen()
        turnier = t.Turnier.laden(TURNIER)
        log_pfad = os.path.join(data_dir, "app.log")
        with open(log_pfad, "w") as log:
            app = subprocess.Popen([sys.executable, "app.py"], cwd=APP, stdout=log, stderr=subprocess.STDOUT,
                                   env={**os.environ, "DATA_DIR": data_dir, "PORT": str(PORT)})
            try:
                import anleitung_bilder
                anleitung_bilder.PORT = PORT
                anleitung_bilder.warten_auf_port()
                print(f"{args.tische} Tische, {args.spiele} Spiele pro Runde, {args.runden} Runden, "
                      f"{args.zuschauer} Zuschauer und Beamer")
                schreiber, fehler = asyncio.run(turnier_spielen(args, turnier))
            finally:
                app.terminate()
                app.wait()
        with open(log_pfad) as log:
            server_fehler = log.read().count("Traceback")
        fehler += pruefen(turnier, schreiber)
        if args.behalten:
            shutil.copytree(os.path.join(data_dir, TURNIER), ziel, ignore=shutil.ignore_patterns(t.BACKUP_ORDNER))
            print(f"Turnier kopiert nach {ziel}. Die QR-Codes zeigen auf {BASIS}, im Admin neu erzeugen.")

    zeiten = sorted(z for s in schreiber for z in s.zeiten)
    if zeiten:
        print(f"Bestätigen bis zur Anzeige des nächsten Spiels ({len(zeiten)} Spiele): "
              f"Median {statistics.median(zeiten):.2f} s, 95 % unter {zeiten[int(0.95 * (len(zeiten) - 1))]:.2f} s, "
              f"langsamstes {zeiten[-1]:.2f} s")
    print(f"Rückgängig gemacht und neu eingetragen: {sum(s.rueckgaengig for s in schreiber)}")
    print(f"Fehler im Server-Log: {server_fehler}")
    if fehler:
        print(f"{len(fehler)} Fehler:")
        for f in fehler:
            print("  " + f)
        sys.exit(1)
    print("Alles stimmt: jedes Spiel steht genau einmal und richtig in den Dateien, die Rangliste passt.")


if __name__ == "__main__":
    main()
