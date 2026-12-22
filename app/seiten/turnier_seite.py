"""Hauptseite für den Bildschirm: Rangliste, Punkteverlauf und Tischübersicht, aktualisiert sich selbst."""

import glob
import os
from datetime import datetime
from urllib.parse import quote

import dash_bootstrap_components as dbc
import plotly.graph_objects as go
from dash import html, dcc, Input, Output, State, callback, clientside_callback, ctx, no_update
from dash.exceptions import PreventUpdate

import auswertung
import highlights
import qr
from seiten import anleitung, deko
from turnier import Turnier

AKTUALISIERUNG_MS = 5000
# In der Reihenfolge eines Turniers: erst erklären, dann spielen, dann auswerten
TABS = [("anleitung", "Anleitung"), ("tische", "Tische"), ("verlauf", "Verlauf"), ("rangliste", "Rangliste"),
        ("highlights", "Highlights")]


def layout(turnier: Turnier):
    # Eigene Reiter statt dbc.Tabs: Dort ist der aktive Tab eine Dash-Property, und jeder Wechsel ließ React den
    # Inhalt aller Tabs neu durchgehen. Hier schaltet assets/turnierseite.js per CSS um (data-turnier-tab am
    # <html>) und meldet den Tab nur an den Store "turnier-tab", damit der Server weiß, was er zeichnen soll.
    reiter = html.Ul([html.Li(html.A(label, href="#", className="nav-link", **{"data-tab": tab}), className="nav-item")
                      for tab, label in TABS], className="nav nav-tabs turnier-reiter")
    inhalte = {
        "rangliste": html.Div(id="turnier-rangliste", className="mt-3"),
        "verlauf": html.Div([
            dbc.RadioItems(id="turnier-verlauf_runde", inline=True, value=1, className="mt-3",
                           options=[{"label": f"Runde {r}", "value": r} for r in range(1, turnier.runden + 1)] +
                                   ([{"label": "Alle Runden", "value": auswertung.ALLE_RUNDEN}]
                                    if turnier.runden > 1 else [])),
            dcc.Graph(id="turnier-verlauf", style={"height": "75vh"}),
        ]),
        "highlights": html.Div(id="turnier-highlights", className="mt-3"),
        "tische": html.Div([
            dbc.Switch(id="turnier-qr_anzeigen", label="Alle QR-Codes anzeigen", value=False, className="my-3"),
            html.Div(id="turnier-tische"),
        ]),
        # Ändert sich nur mit der Konfiguration, daher direkt im Layout statt im Aktualisierungs-Callback
        "anleitung": html.Div(anleitung.blaetterer(turnier), className="mt-3"),
    }
    return dbc.Container([
        deko.titel(turnier.name),
        dcc.Store(id="turnier-name", data=turnier.name),
        dcc.Store(id="turnier-stand"),
        dcc.Store(id="turnier-tab"),
        dcc.Interval(id="turnier-intervall", interval=AKTUALISIERUNG_MS),
        reiter,
        html.Div([html.Div(inhalte[tab], className="turnier-tab", **{"data-tab": tab}) for tab, _ in TABS]),
    ], fluid=True)


def gew_verl(eintrag: dict, schluessel: str):
    gewonnen, verloren = eintrag[schluessel + "_gewonnen"], eintrag[schluessel + "_verloren"]
    return [html.Span(gewonnen, className="positiv" if gewonnen else ""), " / ",
            html.Span(verloren, className="negativ" if verloren else "")]


def letztes_spiel_datum(turnier: Turnier) -> str | None:
    """Datum der zuletzt geänderten Spieldatei, für den Ausdruck der Rangliste."""
    zeiten = [os.path.getmtime(d) for d in glob.glob(os.path.join(glob.escape(turnier.pfad), "runde*_spiele.tsv"))]
    return datetime.fromtimestamp(max(zeiten)).strftime("%d.%m.%Y") if zeiten else None


def pokal(rang: int):
    """Gold, Silber oder Bronze für die ersten drei, gefärbt in theme.css."""
    if rang > 3:
        return None
    return html.Span(className=f"pokal pokal-{rang}", title=f"{rang}. Platz")


def rangliste_tabelle(turnier: Turnier):
    eintraege = auswertung.rangliste(turnier)
    if not eintraege:
        return html.P("Noch keine Tische angelegt.", className="text-muted")
    runden = range(1, turnier.runden + 1)
    tischrunden = [tr for r in runden for tisch in turnier.tische if (tr := turnier.tischrunde(r, tisch))]
    beendet = highlights.turnier_beendet(turnier, tischrunden)
    kopf = html.Thead(html.Tr(
        [html.Th("Rang"), html.Th("Name"), html.Th("Gesamt")] + [html.Th(f"Runde {r}") for r in runden] +
        [html.Th([deko.farb_icon("herz"), " Herzsoli"]), html.Th("Sauspiele"),
         html.Th("Solo eigen"), html.Th("Solo fremd"), html.Th("Wenz eigen"), html.Th("Wenz fremd")]
    ))
    zeilen = [html.Tr(
        [html.Td([e["rang"], pokal(e["rang"]) if beendet else None]), html.Td(e["name"]),
         html.Td(html.Strong(deko.wert(e["gesamt"])))] +
        [html.Td(deko.wert(e["runden"][r]) if r in e["runden"] else "") for r in runden] +
        [html.Td(e["herzsoli"]),
         html.Td(gew_verl(e, "sauspiel")), html.Td(gew_verl(e, "solo_eigen")), html.Td(gew_verl(e, "solo_fremd")),
         html.Td(gew_verl(e, "wenz_eigen")), html.Td(gew_verl(e, "wenz_fremd"))]
    ) for e in eintraege]
    datum = letztes_spiel_datum(turnier)
    return html.Div([
        html.P(f"Stand vom {datum}" if datum else None, className="druck-datum"),  # nur im Ausdruck sichtbar
        dbc.Table([kopf, html.Tbody(zeilen)], striped=True, hover=True, size="sm",
                  className="text-nowrap rangliste"),
        html.Small("Spiele: gewonnen / verloren. Eigen: selbst gespielt, fremd: als Gegenspieler. "
                   "Bei Punktgleichstand entscheiden die Herzsoli.", className="text-muted"),
    ], className="table-responsive")


def namen_entzerren(enden: list[tuple[str, int, int]], abstand: float) -> dict[str, float]:
    """Verschiebt die Namen an den Linienenden so, dass sie sich nicht überlappen.
    `enden` sind (name, x, y) des letzten Punkts, nur Namen mit gleichem x können kollidieren."""
    positionen = {}
    for x in {x for _, x, _ in enden}:
        gruppe = sorted((y, name) for name, gx, y in enden if gx == x)
        vorher = None
        for y, name in gruppe:
            y = y if vorher is None else max(y, vorher + abstand)
            positionen[name] = vorher = y
    return positionen


def runden_trennung(fig, turnier: Turnier) -> None:
    """Bei allen Runden: gestrichelte Grenzen, Rundenname oben."""
    n = turnier.spiele_pro_runde
    for r in range(1, turnier.runden + 1):
        von = (r - 1) * n
        if r > 1:
            fig.add_vline(x=von, line=dict(color="#a8987a", width=1.5, dash="dash"), layer="below")
        fig.add_annotation(x=von + n / 2, y=1, yref="paper", yanchor="bottom", showarrow=False,
                           text=f"Runde {r}", font=dict(family="Grenze Gotisch, serif", size=20, color="#2b2118"))


# Aufgehellte Farben des Blatts (Herz, Gras, Schellen, Eichel braun und blau, vgl. theme.css), dazu Rosa und Türkis.
# Die Reihenfolge wechselt bei jedem Schritt die Familie, damit benachbarte Spieler gut unterscheidbar sind.
# Reichen sie nicht, bekommen die weiteren Spieler dieselben Farben gestrichelt.
LINIEN_FARBEN = ["#e0392a", "#3f9a1a", "#e8b000", "#a86b3c", "#3a6fd8",
                 "#f07a5f", "#7cbf3a", "#f2922e", "#c99560", "#6f9be8",
                 "#e8608c", "#2a9d8f"]
LINIEN_STILE = ["solid", "dash", "dot"]
TITEL_SCHRIFT = dict(family="Grenze Gotisch, serif", size=18, color="#2b2118")


def startwert_markieren(fig, startpunkte: int, unten: float, oben: float) -> None:
    """Linie beim Startwert, darüber leicht grün (im Plus), darunter leicht rot (im Minus)."""
    fig.add_hrect(y0=startpunkte, y1=oben, fillcolor="#e3edd5", opacity=0.45, line_width=0, layer="below")
    fig.add_hrect(y0=unten, y1=startpunkte, fillcolor="#f6dcd6", opacity=0.45, line_width=0, layer="below")
    fig.add_hline(y=startpunkte, line=dict(color="#a8987a", width=1.5), layer="below")


def verlauf_grafik(turnier: Turnier, runde: int):
    alle = runde == auswertung.ALLE_RUNDEN
    linien = sorted(auswertung.verlauf(turnier, runde).items())
    n = turnier.spiele_pro_runde
    fig = go.Figure()
    # Legende nach aktuellem Stand; die Farben bleiben alphabetisch vergeben, damit sie beim Überholen nicht wechseln
    reihenfolge = sorted(linien, key=lambda linie: (-linie[1][-1][1], linie[0]))
    rang = {name: i for i, (name, _) in enumerate(reihenfolge)}
    for i, (name, punkte) in enumerate(linien):
        farbe = LINIEN_FARBEN[i % len(LINIEN_FARBEN)]
        stil = LINIEN_STILE[i // len(LINIEN_FARBEN) % len(LINIEN_STILE)]
        # Fehlen Spiele (Runde nicht fertig gespielt), wird die Linie unterbrochen statt quer verbunden
        x, y, daten = [], [], []
        for px, py, r, spiel in punkte:
            if x and px > x[-1] + 1:
                x.append(None), y.append(None), daten.append(None)
            x.append(px), y.append(py), daten.append((r, spiel))
        # Punkt nur am Linienende, er verbindet die Linie mit ihrem Namen
        fig.add_trace(go.Scatter(x=x, y=y, mode="lines+markers", name=name, legendrank=rang[name], line=dict(width=2, color=farbe, dash=stil, shape="spline", smoothing=0.3),
                                 hoverlabel=dict(bordercolor=farbe),
                                 marker=dict(size=[0] * (len(x) - 1) + [8]), customdata=daten,
                                 hovertemplate=f"{name} · Runde %{{customdata[0]}}, Spiel %{{customdata[1]}}"
                                               f" · %{{y}} Punkte<extra></extra>"))

    if linien:
        alle_punkte = [p[1] for _, punkte in linien for p in punkte]
        abstand = max(max(alle_punkte) - min(alle_punkte), 10) * 0.045
        # Feste y-Achse, damit die Plus/Minus-Flächen bis an den Rand reichen, ohne sie aufzublähen
        unten = min(alle_punkte + [turnier.startpunkte]) - 2 * abstand
        oben = max(alle_punkte + [turnier.startpunkte]) + 2 * abstand
        startwert_markieren(fig, turnier.startpunkte, unten, oben)
        fig.update_yaxes(range=[unten, oben])
        enden = [(name, punkte[-1][0], punkte[-1][1]) for name, punkte in linien]
        positionen = namen_entzerren(enden, abstand)
        for name, x, y in enden:
            diff = y - turnier.startpunkte
            farbe = "#287000" if diff > 0 else "#cb2714" if diff < 0 else "#6f604c"
            fig.add_annotation(x=x, y=positionen[name], showarrow=False, xanchor="left", xshift=8,
                               text=f"{name} <span style='color:{farbe}'>{f'{diff:+d}' if diff else '±0'}</span>",
                               font=dict(size=13, color="#2b2118"))

    schritt = max(1, n // 16)
    if alle:
        runden_trennung(fig, turnier)
        # Spielnummer zählt in jeder Runde neu, an der Grenze steht das Rundenende
        schritt = max(1, n * turnier.runden // 16)
        ticks = [x for x in range(0, n * turnier.runden + 1) if (x % n) % schritt == 0 or x % n == 0]
        fig.update_xaxes(tickmode="array", tickvals=ticks,
                         ticktext=[str(n if x and x % n == 0 else x % n) for x in ticks])

    fig.update_layout(
        xaxis_title="Spiel", yaxis_title="Punkte" + (" gesamt" if alle else ""),
        xaxis_range=[0, n * (turnier.runden if alle else 1)], xaxis_dtick=schritt,
        margin=dict(l=40, r=260, t=40 if alle else 20, b=40),
        # Legende an den rechten Rand der ganzen Grafik, dazwischen bleibt Platz für die Namen an den Linienenden
        legend=dict(xref="container", x=1, xanchor="right", yref="paper", y=1, yanchor="top"), template="plotly_white",
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="#fffaf0",
        font=dict(family="Vollkorn, Georgia, serif", color="#2b2118", size=14),
        hoverlabel=dict(bgcolor="#fffaf0", font=dict(family="Vollkorn, Georgia, serif", size=14, color="#2b2118")),
        uirevision=runde,  # Zoom und ausgeblendete Linien bleiben bei Aktualisierung erhalten
    )
    # Nur waagerechte Rasterlinien, senkrecht gliedern schon die Runden
    fig.update_xaxes(showgrid=False, zeroline=False, title_font=TITEL_SCHRIFT, linecolor="#d8cbb0")
    fig.update_yaxes(gridcolor="#efe6d2", zeroline=False, title_font=TITEL_SCHRIFT)
    return fig


def karten_spalte(karte):
    return dbc.Col(karte, xs=12, sm=6, lg=4, xl=3, className="mb-3")


def qr_rueckseite(turnier: Turnier, tisch: str, runde: int):
    pfad = os.path.join(turnier.pfad, qr.QR_ORDNER, qr.qr_dateiname(tisch, runde))
    if not os.path.exists(pfad):
        return [html.H5(tisch, className="karten-titel"),
                html.P("QR-Code fehlt, bitte im Admin erzeugen.", className="text-muted mt-2")]
    # Änderungszeit als Parameter, damit neu erzeugte Codes nicht aus dem Browser-Cache kommen
    src = f"/_qr/{quote(turnier.name)}/{quote(qr.qr_dateiname(tisch, runde))}?v={os.stat(pfad).st_mtime_ns}"
    return [html.H5(f"{tisch} · Runde {runde}", className="karten-titel"), html.Img(src=src, className="tisch-qr")]


def tisch_uebersicht(turnier: Turnier):
    """Eine Karte pro Tisch und Runde, vorne der Punktestand, hinten der QR-Code dieser Runde.
    Umgedreht werden die Karten im Browser (assets/turnierseite.js) anhand von data-karte."""
    abschnitte = []
    for runde in range(1, turnier.runden + 1):
        karten = []
        for i, tisch in enumerate(turnier.tische):
            tr = turnier.tischrunde(runde, tisch)
            if tr:
                stand = tr.punkte_verlauf(turnier.startpunkte)[-1]
                fortschritt = ("beendet" if turnier.runde_beendet(tr)
                               else f"Spiel {tr.naechstes_spiel} / {turnier.spiele_pro_runde}")
                zeilen = [html.Li([html.Span(n), html.Strong(deko.wert(stand[n], vorzeichen=False,
                                                                        bezug=turnier.startpunkte))],
                                  className="d-flex justify-content-between") for n in tr.spieler]
            else:
                fortschritt = "nicht angelegt"
                # Leere Zeilen halten die Karte so hoch wie die anderen, damit der QR-Code hinten groß bleibt.
                # Geschütztes Leerzeichen, ein normales lässt der Browser auf Höhe 0 zusammenfallen
                zeilen = [html.Li("\u00a0") for _ in range(4)]
            vorne = deko.spielkarte(deko.farbe(i), [
                html.H5(html.A(tisch, href=f"/{quote(turnier.name)}/{quote(tisch)}/{runde}",
                               className="text-reset text-decoration-none"), className="karten-titel"),
                html.Small(fortschritt, className="text-muted"),
                html.Ul(zeilen, className="list-unstyled mb-0 mt-2"),
            ], className="vorderseite")
            hinten = deko.spielkarte(deko.farbe(i), qr_rueckseite(turnier, tisch, runde), className="rueckseite")
            # Tisch- und Turniernamen enthalten kein '/', der Schlüssel ist also eindeutig
            karten.append(karten_spalte(html.Div(
                html.Div([vorne, hinten], className="tisch-karte-innen"),
                className="tisch-karte", **{"data-karte": f"{turnier.name}/{runde}/{tisch}"},
            )))
        abschnitte += [html.H3(f"Runde {runde}", className="h4"), dbc.Row(karten)]
    return abschnitte


def highlight_wert(wert, vorzeichen: bool, einheit: str):
    if isinstance(wert, float) and not wert.is_integer():
        return f"{wert:.1f}".replace(".", ",") + einheit
    if isinstance(wert, (int, float)):
        return [deko.wert(int(wert)) if vorzeichen else str(int(wert)), einheit]
    return wert


def highlights_karten(turnier: Turnier):
    karten = highlights.highlights(turnier)
    if not karten:
        return html.P("Noch keine Highlights, erst einmal spielen.", className="text-muted")
    # Spaltenlayout statt Bootstrap-Raster: schmale Karten, die sich je nach Höhe versetzt anordnen.
    # Ein Klick zeigt die Karte groß (assets/turnierseite.js), data-titel findet sie nach dem Neuzeichnen wieder.
    return html.Div([deko.spielkarte(k["farbe"], [
        html.H5(k["titel"], className="karten-titel"),
        html.Small(k["erklaerung"], className="text-muted d-block"),
        html.Ul([html.Li([
            html.Div([html.Span([f'{e["rang"]}. ', e["name"], pokal(e["rang"])] if "rang" in e else e["name"]),
                      html.Small(e["detail"], className="text-muted d-block") if e["detail"] else None]),
            html.Strong(highlight_wert(e["wert"], k["vorzeichen"], k["einheit"]), className="ms-2 text-nowrap"),
        ], className="d-flex justify-content-between align-items-start") for e in k["eintraege"]],
            className="list-unstyled mb-0 mt-2"),
    ], className="highlight", **{"data-titel": k["titel"]}) for k in karten], className="highlight-raster")


@callback(
    Output("turnier-rangliste", "children"),
    Output("turnier-verlauf", "figure"),
    Output("turnier-tische", "children"),
    Output("turnier-highlights", "children"),
    Output("turnier-stand", "data"),
    Input("turnier-intervall", "n_intervals"),
    Input("turnier-verlauf_runde", "value"),
    Input("turnier-tab", "data"),
    State("turnier-name", "data"),
    State("turnier-stand", "data"),
)
def aktualisieren(_, runde, tab, name, staende):
    """Baut nur den sichtbaren Tab neu, und nur, wenn er noch nie oder mit einem älteren Datenstand gezeichnet
    wurde. Ein Tabwechsel auf einen aktuellen Tab ist so ein reines Umschalten im Browser. Alle Tabs bei jedem
    Intervall neu zu bauen, hielt den Browser bei großen Turnieren dauerhaft beschäftigt."""
    turnier = Turnier.laden(name)
    stand = turnier.datenstand()
    staende = staende or {}
    if not tab:
        raise PreventUpdate  # Der Browser hat den gemerkten Tab noch nicht gemeldet
    if ctx.triggered_id == "turnier-verlauf_runde":
        tab = "verlauf"  # Andere Runde gewählt: Grafik muss neu, auch wenn sich keine Datei geändert hat
    elif staende.get(tab) == stand:
        raise PreventUpdate
    return (
        rangliste_tabelle(turnier) if tab == "rangliste" else no_update,
        verlauf_grafik(turnier, runde) if tab == "verlauf" else no_update,
        tisch_uebersicht(turnier) if tab == "tische" else no_update,
        highlights_karten(turnier) if tab == "highlights" else no_update,
        {**staende, tab: stand},
    )


# Beim Laden der Seite den zuletzt gewählten Tab melden (merkt sich assets/turnierseite.js im Browser).
clientside_callback(
    """function(_) { return window.turnierseite.tabSetzen(); }""",
    Output("turnier-tab", "data"),
    Input("turnier-name", "data"),
)
