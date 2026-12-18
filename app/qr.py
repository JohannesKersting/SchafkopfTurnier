"""QR-Codes für die Tische, zum Ausdrucken und Aufkleben."""

import base64
import html
import os
import re
import socket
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
    """URL dieses Rechners im lokalen Netz. Der UDP-Socket sendet nichts, er ermittelt nur
    die Netzwerkschnittstelle, über die das Internet erreichbar wäre."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
    except OSError:
        ip = socket.gethostbyname(socket.gethostname())
    return f"http://{ip}:{einstellungen.PORT}"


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


def qr_codes_erzeugen(turnier: Turnier) -> str:
    """Schreibt ein PNG pro Tisch und Runde und eine Druckseite alle.html in <turnier>/qr/.
    Auf der Druckseite hat jeder Tisch einen eigenen Zettel mit den Codes aller Runden."""
    ordner = os.path.join(turnier.pfad, QR_ORDNER)
    os.makedirs(ordner, exist_ok=True)
    erzeugt = set()
    zettel = []
    # Die vier Farben des bayerischen Blatts in den Ecken jedes Zettels
    ecken = "".join(f'<img class="ecke {ecke}" src="{_data_url(f"icons/{farbe}.svg", "image/svg+xml")}">'
                    for ecke, farbe in [("lo", "eichel"), ("ro", "gras"), ("lu", "herz"), ("ru", "schellen")])
    for tisch in turnier.tische:
        codes = []
        for runde in range(1, turnier.runden + 1):
            datei = qr_dateiname(tisch, runde)
            _qr_bild(tisch_url(turnier.basis_url, turnier.name, tisch, runde)).save(os.path.join(ordner, datei))
            erzeugt.add(datei)
            codes.append(f'<figure><figcaption>Runde {runde}</figcaption><img src="{quote(datei)}"></figure>')
        zettel.append(f'<section>{ecken}<h1>Tisch {html.escape(tisch)}</h1><div class="codes">{"".join(codes)}</div>'
                      f'<p class="hinweis">Scannen und Punkte eintragen</p>'
                      f'<p class="turnier">{html.escape(turnier.name)}</p></section>')
    # Codes von gelöschten Tischen oder Runden (und alte Codes ohne Runde) aufräumen
    for datei in os.listdir(ordner):
        if datei.endswith(".png") and datei not in erzeugt:
            os.remove(os.path.join(ordner, datei))
    with open(os.path.join(ordner, "alle.html"), "w", encoding="utf-8") as f:
        f.write(f"""<!doctype html><meta charset="utf-8"><title>QR-Codes {html.escape(turnier.name)}</title>
<style>
{_schriften_css()}
  body {{ font-family: 'Vollkorn', Georgia, serif; color: #2b2118; margin: 0; }}
  section {{ position: relative; break-inside: avoid; background: #f6f0e1; border: 3px double #1e4d0f;
            outline: 1px solid #1e4d0f; outline-offset: 4px; border-radius: 14px; padding: 0.7cm 1cm 0.5cm;
            margin: 5px 5px 1cm; text-align: center;
            -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  h1 {{ font-family: 'Grenze Gotisch', serif; font-weight: 600; font-size: 2.4rem; color: #143808; margin: 0 0 0.3cm; }}
  .codes {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 1cm; }}
  figure {{ margin: 0; width: 5.5cm; }}
  figcaption {{ font-family: 'Grenze Gotisch', serif; font-weight: 600; font-size: 1.6rem; color: #cb2714;
               margin-bottom: 0.1cm; }}
  figure img {{ display: block; width: 100%; border-radius: 8px; }}
  .hinweis {{ margin: 0.35cm 0 0; font-size: 1.1rem; }}
  .turnier {{ margin: 0.1cm 0 0; color: #6f604c; font-style: italic; }}
  .ecke {{ position: absolute; height: 1.3cm; }}
  .lo {{ top: 0.4cm; left: 0.5cm; }} .ro {{ top: 0.4cm; right: 0.5cm; }}
  .lu {{ bottom: 0.4cm; left: 0.5cm; }} .ru {{ bottom: 0.4cm; right: 0.5cm; }}
</style>
{''.join(zettel)}
""")
    return ordner
