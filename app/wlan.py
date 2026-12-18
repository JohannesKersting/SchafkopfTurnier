"""WLAN dieses Rechners als QR-Code für die Anleitung, damit sich die Schreiber per Kamera verbinden können.

Name und Passwort liest NetworkManager (nmcli, Linux) bei jedem Aufruf neu aus. Sie und der QR-Code bleiben im
Speicher und landen in keiner Datei, also auch nicht im Git."""

import base64
import html
import io
import re
import shutil
import subprocess

import qrcode

import qr

TIMEOUT_S = 3


def _nmcli(*argumente: str) -> str:
    return subprocess.run(["nmcli", *argumente], capture_output=True, text=True, check=True,
                          timeout=TIMEOUT_S).stdout


def _entschluesseln(wert: str) -> str:
    """nmcli maskiert im knappen Format ':' und '\\' mit einem Backslash."""
    return re.sub(r"\\(.)", r"\1", wert)


def aktuelles_wlan() -> tuple[str, str] | None:
    """(Name, Passwort) des aktiven WLANs, das Passwort ist bei offenen Netzen leer.
    None, wenn es kein nmcli oder kein aktives WLAN gibt."""
    if not shutil.which("nmcli"):
        return None
    try:
        aktiv = _nmcli("-t", "-f", "NAME,TYPE", "connection", "show", "--active")
        verbindung = next((z.removesuffix(":802-11-wireless") for z in aktiv.splitlines()
                           if z.endswith(":802-11-wireless")), None)
        if verbindung is None:
            return None
        werte = _nmcli("-s", "-g", "802-11-wireless.ssid,802-11-wireless-security.psk", "connection", "show",
                       _entschluesseln(verbindung)).split("\n")
    except (OSError, subprocess.SubprocessError):
        return None
    name = _entschluesseln(werte[0]) if werte else ""
    passwort = _entschluesseln(werte[1]) if len(werte) > 1 else ""
    return (name, passwort) if name else None


def _maskieren(text: str) -> str:
    """Sonderzeichen im WIFI:-Format mit Backslash maskieren."""
    return re.sub(r'([\\;,:"])', r"\\\1", text)


def qr_inhalt(name: str, passwort: str) -> str:
    """Standardformat, das die Kamera-Apps von iPhone und Android als WLAN erkennen."""
    if not passwort:
        return f"WIFI:T:nopass;S:{_maskieren(name)};;"
    return f"WIFI:T:WPA;S:{_maskieren(name)};P:{_maskieren(passwort)};;"


def qr_bild_url(name: str, passwort: str) -> str:
    """QR-Code als data:-URL, direkt in die Seite eingebettet statt als Datei gespeichert."""
    code = qrcode.QRCode(border=2, box_size=10)
    code.add_data(qr_inhalt(name, passwort))
    puffer = io.BytesIO()
    code.make_image(fill_color=qr.QR_FARBE, back_color=qr.QR_HINTERGRUND).save(puffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(puffer.getvalue()).decode()


def tischzettel_seite(turnier) -> str:
    """Druckseite der Tischzettel, mit WLAN-Code, wenn freigegeben und erkannt. Wird bei jedem Aufruf neu
    erzeugt und nicht gespeichert."""
    netz = aktuelles_wlan() if turnier.wlan_qr_zeigen else None
    if not netz:
        return qr.tischzettel_seite(turnier)
    name, passwort = netz
    zugang = f"WLAN <strong>{html.escape(name)}</strong>" + (
        f" · Passwort <strong>{html.escape(passwort)}</strong>" if passwort else "")
    return qr.tischzettel_seite(turnier, qr_bild_url(name, passwort), zugang)
