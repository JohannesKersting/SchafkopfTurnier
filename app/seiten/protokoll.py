"""Protokoll aller Tische eines Turniers, chronologisch oder nach Tischen. Nur auf dem Rechner der App erreichbar
(siehe zugriff.py), dafür müssen alle IDs hier mit "protokoll-" beginnen."""

from urllib.parse import quote

import dash_bootstrap_components as dbc
from dash import html, dcc, Input, Output, State, callback, ctx
from dash.exceptions import PreventUpdate

from seiten import deko
from seiten.korrektur import KORREKTUREN, protokoll_zeile
from turnier import Turnier

CHRONOLOGISCH, NACH_TISCH = "chronologisch", "tisch"


def layout(turnier: Turnier):
    return dbc.Container([
        deko.titel("Protokoll", turnier.name),
        html.Div(dcc.Link("← Admin", href="/admin"), className="small mb-3"),
        dcc.Store(id="protokoll-turnier", data=turnier.name),
        dcc.Store(id="protokoll-stand", data=turnier.datenstand()),
        dcc.Interval(id="protokoll-takt", interval=3000),
        html.Div([
            dbc.RadioItems(id="protokoll-ansicht", value=CHRONOLOGISCH, inline=True, options=[
                {"label": "Chronologisch", "value": CHRONOLOGISCH}, {"label": "Nach Tisch", "value": NACH_TISCH}]),
            dbc.Switch(id="protokoll-filter", value=True, label="Nur Korrekturen", className="mb-0"),
        ], className="d-flex flex-wrap justify-content-between mb-2"),
        html.Div(id="protokoll-inhalt", children=inhalt(turnier, CHRONOLOGISCH, True)),
    ], className="korrektur-seite pb-5")


def eintraege(turnier: Turnier) -> list[dict]:
    """Einträge aller Tische mit "tisch" und "runde", nach Tisch, Runde und Zeit geordnet."""
    return [{**e, "tisch": tisch, "runde": runde} for tisch in turnier.tische
            for runde in range(1, turnier.runden + 1) for e in turnier.protokoll(runde, tisch)]


def inhalt(turnier: Turnier, ansicht: str, nur_korrekturen: bool):
    alle = eintraege(turnier)
    gezeigt = [e for e in alle if e["aktion"] in KORREKTUREN] if nur_korrekturen else alle
    if not gezeigt:
        return html.P("Bisher keine Korrekturen." if alle else "Noch keine Einträge.", className="text-muted")

    def link(e, text):
        return dcc.Link(text, href=f"/admin/{quote(turnier.name)}/{quote(e['tisch'])}/{e['runde']}")

    def tabelle(zeilen):
        return dbc.Table(html.Tbody(zeilen), size="sm", className="small")

    anzahl = f"{len(gezeigt)} von {len(alle)} Einträgen"
    if ansicht == CHRONOLOGISCH:
        # Umgedreht vor dem stabilen Sortieren, damit auch innerhalb derselben Sekunde das Neueste oben steht
        neueste = sorted(reversed(gezeigt), key=lambda e: e["zeit"], reverse=True)
        return [html.P(f"{anzahl}, das Neueste steht oben.", className="small text-muted"),
                tabelle([protokoll_zeile(e, link(e, f"{e['tisch']} · R{e['runde']}")) for e in neueste])]

    teile = [html.P(f"{anzahl}, je Runde steht das Älteste oben.", className="small text-muted")]
    for tisch in turnier.tische:
        am_tisch = [e for e in gezeigt if e["tisch"] == tisch]
        if am_tisch:
            teile.append(html.H2(f"Tisch {tisch}", className="mt-4"))
        for runde in range(1, turnier.runden + 1):
            if zeilen := [e for e in am_tisch if e["runde"] == runde]:
                teile += [html.Div(link(zeilen[0], f"Runde {runde}"), className="mb-1"),
                          tabelle([protokoll_zeile(e) for e in zeilen])]
    return teile


@callback(
    Output("protokoll-inhalt", "children"),
    Output("protokoll-stand", "data"),
    Input("protokoll-ansicht", "value"),
    Input("protokoll-filter", "value"),
    Input("protokoll-takt", "n_intervals"),
    State("protokoll-stand", "data"),
    State("protokoll-turnier", "data"),
    prevent_initial_call=True,
)
def aktualisieren(ansicht, nur_korrekturen, _, stand, name):
    turnier = Turnier.laden(name)
    if not turnier:
        raise PreventUpdate
    neu = turnier.datenstand()
    if ctx.triggered_id == "protokoll-takt" and neu == stand:
        raise PreventUpdate
    return inhalt(turnier, ansicht, nur_korrekturen), neu
