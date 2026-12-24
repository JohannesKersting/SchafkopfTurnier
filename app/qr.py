"""QR-Codes für die Tische, zum Ausdrucken und Aufkleben."""

import base64
import html
import os
import re
import socket
import subprocess
from urllib.parse import quote

import qrcode

import einstellungen
from turnier import Turnier

QR_ORDNER = "qr"
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
# Farben aus assets/theme.css: dunkles Tannengrün auf Kartenpapier, kontrastreich genug zum Scannen
QR_FARBE = "#143808"
QR_HINTERGRUND = "#fffaf0"


def lokale_basis_url() -> str:
    """URL dieses Rechners im lokalen Netz, leer ohne Netz. Der UDP-Socket sendet nichts, er ermittelt nur
    die Netzwerkschnittstelle, über die das Internet erreichbar wäre."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
    except OSError:  # z.B. ein WLAN ohne Internet
        ip = _ip_der_netzwerkkarten()
    return f"http://{ip}:{einstellungen.PORT}" if ip else ""


def _ip_der_netzwerkkarten() -> str | None:
    """Adresse aus `ip addr` (Linux), WLAN vor Kabel. Virtuelle Netze zählen nicht, dort sind keine Handys."""
    try:
        ausgabe = subprocess.run(["ip", "-4", "-o", "addr", "show", "up", "scope", "global"],
                                 capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    karten = re.findall(r"^\d+:\s+(\S+)\s+inet ([\d.]+)", ausgabe, re.MULTILINE)
    echte = [(not name.startswith("wl"), ip) for name, ip in karten
             if not name.startswith(("docker", "br-", "veth", "virbr", "tun", "tap", "wg"))]
    return min(echte, key=lambda e: e[0])[1] if echte else None


def tisch_url(basis_url: str, turnier: str, tisch: str, runde: int) -> str:
    return f"{basis_url.rstrip('/')}/{quote(turnier)}/{quote(tisch)}/{runde}"


def qr_dateiname(tisch: str, runde: int) -> str:
    return f"{tisch}_runde{runde}.png"


def _qr_bild(url: str):
    code = qrcode.QRCode(border=2, box_size=12)
    code.add_data(url)
    return code.make_image(fill_color=QR_FARBE, back_color=QR_HINTERGRUND)


def _data_url(datei: str, mime: str) -> str:
    with open(os.path.join(ASSETS, datei), "rb") as f:
        return f"data:{mime};base64,{base64.b64encode(f.read()).decode()}"


def _schriften_css() -> str:
    """Die Schriften der App aus assets/01_fonts.css, eingebettet, damit die Druckseite auch als Datei
    geöffnet funktioniert."""
    with open(os.path.join(ASSETS, "01_fonts.css"), encoding="utf-8") as f:
        css = f.read()
    return re.sub(r"url\((fonts/[^)]+)\)", lambda m: f"url({_data_url(m.group(1), 'font/woff2')})", css)


def ecken_html() -> str:
    """Die vier Farben des bayerischen Blatts in den Ecken eines Zettels."""
    return "".join(f'<img class="ecke {ecke}" src="{_data_url(f"icons/{farbe}.svg", "image/svg+xml")}">'
                   for ecke, farbe in [("lo", "eichel"), ("ro", "gras"), ("lu", "herz"), ("ru", "schellen")])


def druckseite(titel: str, zettel: list[str]) -> str:
    """Druckseite mit Zetteln im Stil der App (<section> je Zettel), Schriften und Symbole eingebettet."""
    return f"""<!doctype html><meta charset="utf-8"><title>{html.escape(titel)}</title>
<style>
{_schriften_css()}
  body {{ font-family: 'Vollkorn', Georgia, serif; color: #2b2118; margin: 0; }}
  /* Abstand als padding der Hülle: Ränder (margin) kürzt der Browser am Seitenanfang weg, und mit
     ihnen die äußere Linie (outline) des Zettels */
  .zettel {{ break-inside: avoid; padding: 6px; margin-bottom: 1cm; }}
  section {{ position: relative; background: #f6f0e1; border: 3px double #1e4d0f;
            outline: 1px solid #1e4d0f; outline-offset: 4px; border-radius: 14px; padding: 0.7cm 1cm 0.5cm;
            text-align: center;
            -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  h1 {{ font-family: 'Grenze Gotisch', serif; font-weight: 600; font-size: 2.4rem; color: #143808; margin: 0 0 0.3cm; }}
  /* Alle Codes eines Zettels in einer Zeile, bei mehr Codes werden sie kleiner statt umzubrechen */
  .codes {{ display: flex; justify-content: center; align-items: flex-end; gap: 0.8cm; }}
  figure {{ margin: 0; flex: 0 1 5.5cm; min-width: 0; }}
  figcaption {{ font-family: 'Grenze Gotisch', serif; font-weight: 600; font-size: 1.6rem; color: #cb2714;
               margin-bottom: 0.1cm; }}
  figure img {{ display: block; width: 100%; border-radius: 8px; }}
  .hinweis {{ margin: 0.35cm 0 0; font-size: 1.1rem; }}
  .turnier {{ margin: 0.1cm 0 0; color: #6f604c; font-style: italic; }}
  .ecke {{ position: absolute; height: 1.3cm; }}
  .lo {{ top: 0.4cm; left: 0.5cm; }} .ro {{ top: 0.4cm; right: 0.5cm; }}
  .lu {{ bottom: 0.4cm; left: 0.5cm; }} .ru {{ bottom: 0.4cm; right: 0.5cm; }}
</style>
{''.join(f'<div class="zettel">{z}</div>' for z in zettel)}
"""


def qr_codes_erzeugen(turnier: Turnier) -> str:
    """Schreibt ein PNG pro Tisch und Runde und eine Druckseite alle.html in <turnier>/qr/.
    Auf der Druckseite hat jeder Tisch einen eigenen Zettel mit den Codes aller Runden."""
    ordner = os.path.join(turnier.pfad, QR_ORDNER)
    os.makedirs(ordner, exist_ok=True)
    erzeugt = set()
    for tisch in turnier.tische:
        for runde in range(1, turnier.runden + 1):
            datei = qr_dateiname(tisch, runde)
            _qr_bild(tisch_url(turnier.basis_url, turnier.name, tisch, runde)).save(os.path.join(ordner, datei))
            erzeugt.add(datei)
    # Codes von gelöschten Tischen oder Runden (und alte Codes ohne Runde) aufräumen
    for datei in os.listdir(ordner):
        if datei.endswith(".png") and datei not in erzeugt:
            os.remove(os.path.join(ordner, datei))
    # Ohne WLAN: die Datei liegt im Turnierordner und damit im Git
    with open(os.path.join(ordner, "alle.html"), "w", encoding="utf-8") as f:
        f.write(tischzettel_seite(turnier))
    return ordner


def tischzettel_seite(turnier: Turnier, wlan_code: str | None = None, wlan_zugang: str = "") -> str:
    """Druckseite mit einem Zettel pro Tisch und den Codes aller Runden. Mit wlan_code (Bild-URL) steht der
    WLAN-Code als erster Code auf jedem Zettel, wlan_zugang (HTML) darunter. Die Bilder der Tischcodes sind
    relativ verlinkt, die Seite muss also aus dem qr-Ordner kommen."""
    ecken = ecken_html()
    zettel = []
    for tisch in turnier.tische:
        codes = [f'<figure><figcaption style="color: {QR_FARBE}; font-family: Vollkorn, serif; font-weight: 700; '
                                f'letter-spacing: 0.08em; font-size: 1.4rem">WLAN</figcaption>'
                                f'<img src="{wlan_code}"></figure>'] if wlan_code else []
        codes += [f'<figure><figcaption>Runde {runde}</figcaption><img src="{quote(qr_dateiname(tisch, runde))}">'
                  f'</figure>' for runde in range(1, turnier.runden + 1)]
        hinweis = ("Erst ins WLAN, dann den Code eurer Runde scannen und Punkte eintragen" if wlan_code
                   else "Scannen und Punkte eintragen")
        zettel.append(f'<section>{ecken}<h1>Tisch {html.escape(tisch)}</h1><div class="codes">{"".join(codes)}</div>'
                      f'<p class="hinweis">{hinweis}</p>'
                      + (f'<p class="hinweis">{wlan_zugang}</p>' if wlan_zugang else "")
                      + f'<p class="turnier">{html.escape(turnier.name)}</p></section>')
    return druckseite(f"QR-Codes {turnier.name}", zettel)
