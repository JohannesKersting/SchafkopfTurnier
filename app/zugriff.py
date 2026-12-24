"""Zugriffsschutz: Admin und Korrektur gibt es nur auf dem Rechner, auf dem die App läuft."""

import ipaddress
import socket

import flask

# Callbacks, deren Ausgaben mit einem dieser Präfixe beginnen, darf nur der eigene Rechner auslösen
GESCHUETZTE_IDS = ("admin-", "korrektur-", "protokoll-")
MELDUNG = "Diese Seite gibt es nur auf dem Rechner, auf dem die App läuft."


def ist_eigene_adresse(adresse: str | None) -> bool:
    """Auch die WLAN-IP dieses Rechners zählt, nicht nur localhost. An eine Adresse binden kann man sich nur,
    wenn sie diesem Rechner gehört."""
    try:
        ip = ipaddress.ip_address(adresse or "")
    except ValueError:
        return False
    if ip.is_loopback:
        return True
    familie = socket.AF_INET6 if ip.version == 6 else socket.AF_INET
    with socket.socket(familie, socket.SOCK_DGRAM) as s:
        try:
            s.bind((str(ip), 0))
        except OSError:
            return False
    return not ip.is_unspecified


def ist_host() -> bool:
    return ist_eigene_adresse(flask.request.remote_addr)


def callbacks_schuetzen(server: flask.Flask) -> None:
    """Die Seite nicht anzuzeigen reicht nicht: Dash schickt alle Aktionen an dieselbe Adresse, man könnte sie also
    auch ohne die Seite auslösen. Welcher Callback läuft, bestimmt allein das Feld "output"."""

    @server.before_request
    def pruefen():
        if not flask.request.path.endswith("/_dash-update-component"):
            return None
        # Eine fremde Webseite kann den Browser dieses Rechners Anfragen hierher schicken lassen, aber ohne
        # Erlaubnis der App nicht als JSON. Dash selbst schickt immer JSON.
        if not flask.request.is_json:
            flask.abort(415)
        daten = flask.request.get_json(silent=True)
        ausgabe = str(daten.get("output")) if isinstance(daten, dict) else ""
        if any(praefix in ausgabe for praefix in GESCHUETZTE_IDS) and not ist_host():
            flask.abort(403)
        return None
