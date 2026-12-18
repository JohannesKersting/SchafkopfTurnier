"""Anleitung zum Durchblättern als Tab auf der Turnierseite: Regeln des Turniers und Bedienung der Tischseite.

Die Werte in den Regeln kommen aus der Konfiguration des Turniers.
Die Handy-Screenshots erzeugt tools/anleitung_bilder.py. Umgeschaltet wird im Browser (assets/anleitung.js).
"""

from dash import html

import wlan
from seiten import deko
from turnier import Turnier

BILDER = "/assets/anleitung/"


def handy(*bilder: str):
    return html.Div([html.Img(src=f"{BILDER}{b}.png", className="handy") for b in bilder], className="handy-bilder")


def folie(titel: str, farbe: str, text: list, bilder=(), teil: str = "", rechts=None):
    """Text links, rechts Handy-Screenshots (bilder) oder etwas anderes (rechts)."""
    inhalt = html.Div([
        html.Div(teil, className="folie-teil") if teil else None,
        html.H2(titel, className="karten-titel"),
        html.Div(text, className="folie-text"),
    ], className="folie-inhalt")
    rechts = handy(*bilder) if bilder else rechts
    return deko.spielkarte(farbe, [html.Div([inhalt, rechts],
                                            className="folie-raster" + (" nur-text" if rechts is None else ""))],
                           className="folie")


def konzept(turnier: Turnier):
    """Überblick über das digitale System, mit dem WLAN-Code, wenn im Admin freigegeben."""
    netz = wlan.aktuelles_wlan() if turnier.wlan_qr_zeigen else None
    if netz:
        name, passwort = netz
        schritt_wlan = ["Ins Turnier-WLAN: diesen Code mit der Handykamera scannen."]
        zugang = html.P(["WLAN ", html.Strong(name)] + ([" · Passwort ", html.Strong(passwort)] if passwort else []),
                        className="text-muted")
        rechts = html.Img(src=wlan.qr_bild_url(name, passwort), className="wlan-qr", alt=f"WLAN {name}")
    else:
        schritt_wlan, zugang, rechts = ["Mit dem Handy ins Turnier-WLAN."], None, None
    return folie("So funktioniert's", "eichel", [
        html.P([html.Strong("Ein Schreiber pro Tisch"), " trägt die Punkte am Handy ein. Eine App braucht er nicht."]),
        html.Ol([
            html.Li(schritt_wlan),
            html.Li("Den QR-Code auf eurem Tisch für die aktuelle Runde scannen."),
        ]),
        zugang,
    ], teil="Am Tisch", rechts=rechts)


def tarif_zeile(name: str, wert: str, erklaerung: str = ""):
    return html.Tr([html.Td(name), html.Td(wert), html.Td(erklaerung, className="text-muted")])


def regeln(turnier: Turnier) -> list:
    """Nur das Turnier selbst, noch nichts zur App. Die Spieler kennen Schafkopf, daher keine Grundregeln."""
    tarife = turnier.tarife
    teil = "Regeln"
    if turnier.zusammenwerfen_erlaubt:
        keiner_spielt = [html.P("Will keiner spielen, wird zusammengeworfen. Das Spiel zählt 0 Punkte.")]
    else:
        keiner_spielt = [
            html.P(["Will keiner spielen, muss der Spieler mit dem ", html.Strong("Eichel-Ober"), " spielen."]),
            html.P(["Ist er gesperrt, darf er auf eine Sau spielen, deren Farbe er nicht hat (",
                    html.Strong("Renonce"), "). Hat er alle Sauen selbst, spielt er auf einen ",
                    html.Strong("Zehner"), "."]),
            html.P("Renonce und Zehner müssen vor dem ersten Ausspielen angesagt werden."),
        ]
    return [
        folie("Das Turnier", "eichel", [
            html.P([html.Strong(f"{turnier.runden} Runden"), " mit je ",
                    html.Strong(f"{turnier.spiele_pro_runde} Spielen"), "."]),
            html.P(["Jeder startet mit ", html.Strong(f"{turnier.startpunkte} Punkten"),
                    ". Gewinne und Verluste aller Runden werden zusammengezählt."]),
            html.P(["Bei Punktgleichstand entscheiden die ", deko.farb_icon("herz"), " Herzsoli."]),
        ], teil=teil),
        folie("Spiele und Tarife", "herz", [
            html.Table(html.Tbody([
                tarif_zeile("Sauspiel", tarife["sauspiel"]),
                tarif_zeile("Farbsolo und Wenz", tarife["solo"]),
                tarif_zeile("Schneider / Schwarz", f"+{tarife['schneider']} / +{2 * tarife['schneider']}"),
                tarif_zeile("Laufende", f"je +{tarife['laufende']}", "Sauspiel und Farbsolo ab 3, Wenz ab 2"),
                tarif_zeile("Tout", f"×{tarife['tout']}",
                            f"Solo oder Wenz mit allen Stichen angesagt. Grundtarif und Laufende zählen "
                            f"{tarife['tout']}-fach, Schneider und Schwarz nicht extra."),
                tarif_zeile("Sie", f"×{tarife['sie']}",
                            "Alle Ober und Unter auf einer Hand, zählt als Solo. "
                            f"Grundtarif und 8 Laufende zählen {tarife['sie']}-fach."),
            ]), className="tarif-tabelle"),
            html.P("Aufstellen, Stoß und Re macht jeder Tisch selbst aus. Sie zählen nicht in die Turnierwertung.",
                   className="text-muted"),
        ], teil=teil),
        folie("Wenn keiner spielt", "schellen", keiner_spielt, teil=teil),
    ]


def bedienung(turnier: Turnier) -> list:
    teil = "Am Tisch"
    return [
        konzept(turnier),
        folie("QR-Code scannen", "gras", [
            html.P("Auf jedem Tisch liegt ein Zettel mit einem QR-Code pro Runde."),
            html.P(["Scannt den Code ", html.Strong("eurer aktuellen Runde"),
                    " mit der Handykamera. Eine App braucht ihr nicht."]),
            html.P("Das Handy muss dafür im WLAN des Turniers sein.", className="text-muted"),
        ], ["qr_zettel"], teil),
        folie("Tisch anlegen", "herz", [
            html.P("Wer zuerst scannt, trägt ein, wer wo sitzt."),
            html.P([html.Strong("Platz 1 oben links"), ", dann im Uhrzeigersinn. Platz 1 gibt das erste Spiel."]),
            html.P("Dann „Tisch starten“."),
        ], ["tisch_anlegen"], teil),
        folie("Der Spielstand", "schellen", [
            html.P("Jeder Spieler hat eine Kachel mit seinem Punktestand. Der Geber ist markiert."),
            html.P("Oben steht, welches Spiel als Nächstes eingetragen wird."),
        ], ["spielstand"], teil),
        folie("Gewinner antippen", "eichel", [
            html.P("Nach jedem Spiel die Gewinner antippen:"),
            html.Ul([
                html.Li([html.Strong("2 Gewinner: "), "Sauspiel"]),
                html.Li([html.Strong("1 Gewinner: "), "gewonnenes Solo oder Wenz"]),
                html.Li([html.Strong("3 Gewinner: "), "verlorenes Solo oder Wenz"]),
            ]),
            html.P("Dann „Punkte eintragen“."),
        ], ["gewinner"], teil),
        folie("Sauspiel eintragen", "gras", [
            html.P("Schneider oder Schwarz wählen und die Laufenden angeben."),
            html.P("Unten seht ihr sofort, wie sich die Punkte ändern. Passt alles: „Bestätigen“."),
        ], ["sauspiel"], teil),
        folie("Solo und Wenz eintragen", "herz", [
            html.P("Erst Solo oder Wenz wählen, dann wie beim Sauspiel Schneider, Schwarz, Tout oder Sie "
                   "und die Laufenden."),
            html.P(["War es ein Herzsolo, den Knopf ", deko.farb_icon("herz"), " Herzsolo antippen."]),
        ], ["solo_oder_wenz", "solo"], teil),
        folie("Verlauf und Korrektur", "schellen", [
            html.P("Im Spielverlauf stehen alle Spiele der Runde mit den Punkten."),
            html.P(["Falsch eingetragen? ", html.Strong("„Letztes Spiel rückgängig“"),
                    " löscht das letzte Spiel, dann einfach neu eintragen."]),
        ], ["verlauf"], teil),
        folie("Ende der Runde", "eichel", [
            html.P("Nach dem letzten Spiel ist die Runde beendet."),
            html.P("Dann zum Tisch der nächsten Runde und dort den Code der nächsten Runde scannen."),
        ], ["rundenende"], teil),
    ]


def blaetterer(turnier: Turnier):
    """Alle Folien, von denen immer eine zu sehen ist, mit Knöpfen zum Blättern."""
    folien = regeln(turnier) + bedienung(turnier)
    return html.Div([
        html.Div(folien, className="folien"),
        html.Div([
            html.Button("‹", className="btn btn-outline-secondary anleitung-zurueck", disabled=True,
                        **{"aria-label": "Zurück"}),
            html.Span(f"1 / {len(folien)}", className="anleitung-zaehler"),
            html.Button("›", className="btn btn-outline-secondary anleitung-vor", **{"aria-label": "Weiter"}),
        ], className="anleitung-leiste"),
    ], className="anleitung")
