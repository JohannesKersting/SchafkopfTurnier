"""QR-Codes für die Tische, zum Ausdrucken und Aufkleben."""

import html
import os
import socket
from urllib.parse import quote

import qrcode
from PIL import Image, ImageDraw, ImageFont

import einstellungen
from turnier import Turnier

QR_ORDNER = "qr"
# Pillows eingebaute Schrift kann keine Umlaute, daher wenn möglich eine Systemschrift.
SCHRIFTEN = ["DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "arialbd.ttf",
             "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]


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


def _schrift(groesse: int):
    for schrift in SCHRIFTEN:
        try:
            return ImageFont.truetype(schrift, groesse)
        except OSError:
            pass
    return ImageFont.load_default(size=groesse)


def _qr_bild(url: str, beschriftung: str) -> Image.Image:
    code = qrcode.make(url, border=2, box_size=12).convert("RGB")
    font = _schrift(48)
    hoehe_text = 90
    bild = Image.new("RGB", (code.width, code.height + hoehe_text), "white")
    bild.paste(code, (0, 0))
    ImageDraw.Draw(bild).text((code.width / 2, code.height + hoehe_text / 2), beschriftung,
                              fill="black", font=font, anchor="mm")
    return bild


def qr_codes_erzeugen(turnier: Turnier) -> str:
    """Schreibt ein PNG pro Tisch und Runde und eine Druckseite alle.html in <turnier>/qr/.
    Auf der Druckseite hat jeder Tisch einen eigenen Zettel mit den Codes aller Runden."""
    ordner = os.path.join(turnier.pfad, QR_ORDNER)
    os.makedirs(ordner, exist_ok=True)
    erzeugt = set()
    zettel = []
    for tisch in turnier.tische:
        codes = []
        for runde in range(1, turnier.runden + 1):
            datei = qr_dateiname(tisch, runde)
            _qr_bild(tisch_url(turnier.basis_url, turnier.name, tisch, runde), f"{tisch} · Runde {runde}").save(
                os.path.join(ordner, datei))
            erzeugt.add(datei)
            codes.append(f'<figure><img src="{quote(datei)}"></figure>')
        zettel.append(f'<section><h1>Tisch {html.escape(tisch)}</h1><div class="codes">{"".join(codes)}</div>'
                      f'<p>{html.escape(turnier.name)}</p></section>')
    # Codes von gelöschten Tischen oder Runden (und alte Codes ohne Runde) aufräumen
    for datei in os.listdir(ordner):
        if datei.endswith(".png") and datei not in erzeugt:
            os.remove(os.path.join(ordner, datei))
    with open(os.path.join(ordner, "alle.html"), "w", encoding="utf-8") as f:
        f.write(f"""<!doctype html><meta charset="utf-8"><title>QR-Codes {html.escape(turnier.name)}</title>
<style>
  body {{ font-family: sans-serif; margin: 0; }}
  section {{ break-inside: avoid; border: 1px dashed #999; padding: 0.5cm; margin: 0 0 1cm; text-align: center; }}
  h1 {{ margin: 0 0 0.3cm; font-size: 1.6rem; }}
  p {{ margin: 0.3cm 0 0; color: #555; }}
  .codes {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 0.5cm; }}
  figure {{ margin: 0; width: 5.5cm; }}
  img {{ width: 100%; }}
</style>
{''.join(zettel)}
""")
    return ordner
