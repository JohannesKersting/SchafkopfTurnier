"""Druckansicht eines Turniers fürs Archiv: Rangliste, Verlauf über alle Runden und Highlights, jeweils auf eigenen
Seiten im A4-Querformat. Zeigt den Stand beim Öffnen und aktualisiert sich nicht."""

import dash_bootstrap_components as dbc
from dash import html, dcc, Input, Output, clientside_callback

import auswertung
from seiten import deko, turnier_seite
from turnier import Turnier

# A4 quer ohne die Ränder aus theme.css (@page) sind rund 1060 x 730 Pixel, abzüglich der Überschrift
VERLAUF_BREITE, VERLAUF_HOEHE = 1050, 650


def verlauf(turnier: Turnier):
    # Mit fester Größe, damit der Ausdruck nicht vom Bildschirm abhängt
    fenster = (VERLAUF_BREITE + 24, VERLAUF_HOEHE * 100 / turnier_seite.VERLAUF_VH)
    fig = turnier_seite.verlauf_grafik(turnier, auswertung.ALLE_RUNDEN, fenster)
    fig.update_layout(width=VERLAUF_BREITE, height=VERLAUF_HOEHE, autosize=False,
                      paper_bgcolor="#fff", plot_bgcolor="#fff")
    return dcc.Graph(id="druck-verlauf", figure=fig, responsive=False, config={"staticPlot": True},
                     style={"width": f"{VERLAUF_BREITE}px", "height": f"{VERLAUF_HOEHE}px"})


def layout(turnier: Turnier):
    return dbc.Container([
        html.Div([
            dcc.Link("← Admin", href="/admin", className="small me-3"),
            dbc.Button("Drucken", id="druck-knopf", size="sm", className="me-3"),
            html.Small("A4 quer, in Farbe. Einzelne Teile lassen sich im Druckdialog über die Seiten auswählen.",
                       className="text-muted"),
        ], className="druck-leiste my-3"),
        turnier_seite.warnung(turnier),
        deko.titel(turnier.name),
        turnier_seite.rangliste_tabelle(turnier),
        html.Section([html.H2("Verlauf"), verlauf(turnier)], className="druck-teil"),
        html.Section([html.H2("Highlights"), turnier_seite.highlights_karten(turnier)], className="druck-teil"),
    ], fluid=True, className="druckseite")


clientside_callback("(n) => { if (n) window.print(); return window.dash_clientside.no_update; }",
                    Output("druck-knopf", "title"), Input("druck-knopf", "n_clicks"), prevent_initial_call=True)
