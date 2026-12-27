"""Hauptseite für den Bildschirm: Rangliste, Punkteverlauf und Tischübersicht, aktualisiert sich selbst."""

import glob
import os
from datetime import datetime
from html import escape as html_text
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


VERLAUF_VH = 75  # Höhe der Grafik in Prozent des Fensters
SCHMAL_PX = 600  # darunter gilt die Handyansicht
# Acht Farben, die auf dem Kartenhintergrund genug Kontrast haben und nebeneinander auch bei Rot-Grün-Schwäche
# unterscheidbar sind. Bei mehr Spielern wiederholen sie sich mit anderer Strichart statt mit ähnlichen Farben.
LINIEN_FARBEN = ["#257de0", "#e0601c", "#009a7c", "#b98000", "#e0508c", "#00761a", "#6a4ce2", "#d9363a"]
STRICHARTEN = ["solid", "7px,3px", "2px,3px", "10px,3px,2px,3px"]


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
            dcc.Graph(id="turnier-verlauf", style={"height": f"{VERLAUF_VH}vh"}, config={"displayModeBar": False}),
            spieler_auswahl(turnier),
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
        dcc.Store(id="turnier-fenster"),
        dcc.Interval(id="turnier-intervall", interval=AKTUALISIERUNG_MS),
        html.Div(id="turnier-warnung"),
        reiter,
        html.Div([html.Div(inhalte[tab], className="turnier-tab", **{"data-tab": tab}) for tab, _ in TABS]),
    ], fluid=True)


def warnung(turnier: Turnier):
    """Hinweis auf Dateien, die sich nicht lesen lassen. Die Seite zeigt dann den letzten lesbaren Stand oder,
    wenn es seit dem Start der App keinen gab, den Tisch gar nicht."""
    fehler = turnier.dateifehler()
    if not fehler:
        return None
    return dbc.Alert(["Punkte und Rangliste sind gerade nicht vollständig oder nicht aktuell:"] +
                     [html.Div(f, className="small") for f in fehler], color="danger", className="py-2")


def gew_verl(eintrag: dict, schluessel: str):
    gewonnen, verloren = eintrag[schluessel + "_gewonnen"], eintrag[schluessel + "_verloren"]
    return [html.Span(gewonnen, className="positiv" if gewonnen else ""), " / ",
            html.Span(verloren, className="negativ" if verloren else "")]


def turnier_datum(turnier: Turnier) -> str | None:
    """Tag des ersten eingetragenen Spiels, für den Ausdruck der Rangliste. Das erste, weil ein Turnier über
    Mitternacht gehen kann. Ohne Protokoll (ältere Turniere) das Datum der ältesten Spieldatei, das beim Kopieren
    allerdings verloren gehen kann."""
    zeiten = [zeit for runde in range(1, turnier.runden + 1) for tisch in turnier.tische
              if turnier.tischrunde(runde, tisch)
              for zeit in highlights.spielzeiten(turnier.protokoll(runde, tisch)).values()]
    if not zeiten:
        dateien = glob.glob(os.path.join(glob.escape(turnier.pfad), "runde*_spiele.tsv"))
        zeiten = [datetime.fromtimestamp(os.path.getmtime(d)) for d in dateien]
    return min(zeiten).strftime("%d.%m.%Y") if zeiten else None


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
        [html.Th([deko.farb_icon("herz"), " Herzsoli"]), html.Th("Alle Spiele"), html.Th("Sauspiele"),
         html.Th("Farbsolo eigen"), html.Th("Wenz eigen"), html.Th("Farbsolo fremd"), html.Th("Wenz fremd")]
    ))
    zeilen = [html.Tr(
        [html.Td([e["rang"], pokal(e["rang"]) if beendet else None]), html.Td(e["name"]),
         html.Td(html.Strong(deko.wert(e["gesamt"])))] +
        [html.Td(deko.wert(e["runden"][r]) if r in e["runden"] else "") for r in runden] +
        [html.Td(e["herzsoli"]),
         html.Td(gew_verl(e, "alle")), html.Td(gew_verl(e, "sauspiel")), html.Td(gew_verl(e, "solo_eigen")), html.Td(gew_verl(e, "wenz_eigen")),
         html.Td(gew_verl(e, "solo_fremd")), html.Td(gew_verl(e, "wenz_fremd"))]
    ) for e in eintraege]
    datum = turnier_datum(turnier)
    return html.Div([
        html.P(f"Turnier vom {datum}" if datum else None, className="druck-datum"),  # nur im Ausdruck sichtbar
        dbc.Table([kopf, html.Tbody(zeilen)], striped=True, hover=True, size="sm",
                  className="text-nowrap rangliste"),
        html.Small("Spiele: gewonnen / verloren. Eigen: selbst gespielt, fremd: als Gegenspieler. "
                   "Bei Punktgleichstand entscheiden die Herzsoli.", className="text-muted"),
    ], className="table-responsive")


def namen_entzerren(enden: list[tuple[str, float]], abstand: float, unten: float, oben: float) -> dict[str, float]:
    """Höhen für die Namen an den Linienenden, mindestens `abstand` auseinander und möglichst nah am eigenen Ende.
    `enden` sind (name, y). Was sich drängt, verteilt sich gleichmäßig nach oben und unten; alles bleibt zwischen
    `unten` und `oben`."""
    # Bei gleichem Stand steht der alphabetisch erste Name oben
    sortiert = sorted(sorted(enden, reverse=True), key=lambda e: e[1])
    if len(sortiert) > 1:
        abstand = min(abstand, (oben - unten) / (len(sortiert) - 1))
    # Zieht man von jedem Namen seinen Platz in der Reihe ab, heißt "genug Abstand" nur noch "nicht kleiner als der
    # Vorgänger". Wer dagegen verstößt, kommt mit seinen Nachbarn auf den gemeinsamen Mittelwert.
    gruppen: list[list[float]] = []  # [Mittelwert, Anzahl]
    for i, (_, y) in enumerate(sortiert):
        gruppen.append([y - i * abstand, 1])
        while len(gruppen) > 1 and gruppen[-2][0] > gruppen[-1][0]:
            wert, anzahl = gruppen.pop()
            vorher = gruppen[-1]
            vorher[0] = (vorher[0] * vorher[1] + wert * anzahl) / (vorher[1] + anzahl)
            vorher[1] += anzahl
    werte = [wert for wert, anzahl in gruppen for _ in range(anzahl)]
    hoechster = oben - (len(sortiert) - 1) * abstand
    return {name: min(max(werte[i], unten), hoechster) + i * abstand for i, (name, _) in enumerate(sortiert)}


def runden_trennung(fig, turnier: Turnier) -> None:
    """Bei allen Runden: durchgezogene Grenzen, Rundenname oben."""
    n = turnier.spiele_pro_runde
    for r in range(1, turnier.runden + 1):
        von = (r - 1) * n
        if r > 1:
            fig.add_vline(x=von, line=dict(color="#8a7a5c", width=2), layer="below")
        fig.add_annotation(x=von + n / 2, y=1, yref="paper", yanchor="bottom", showarrow=False,
                           text=f"Runde {r}", font=dict(family="Grenze Gotisch, serif", size=20, color="#2b2118"))


TITEL_SCHRIFT = dict(family="Grenze Gotisch, serif", size=18, color="#2b2118")


def startwert_markieren(fig, startpunkte: int) -> None:
    """Linie beim Startwert: darüber im Plus, darunter im Minus."""
    fig.add_hline(y=startpunkte, line=dict(color="#a8987a", width=1.5), layer="below")


def linien_stil(turnier: Turnier, namen: list[str]) -> dict[str, dict]:
    """Farbe und Strichart je Spieler. Sie hängen am Platz in der Spielerliste des Turniers, nicht am Punktestand,
    und sind deshalb in jeder Runde gleich."""
    alle = list(dict.fromkeys(turnier.spieler + sorted(namen)))
    n = len(LINIEN_FARBEN)
    return {name: dict(color=LINIEN_FARBEN[i % n], dash=STRICHARTEN[i // n % len(STRICHARTEN)])
            for i, name in enumerate(alle)}


def linien_muster(stil: dict) -> str:
    """Ein Stück der Linie als Bild, für die Auswahl unter der Grafik."""
    muster = "" if stil["dash"] == "solid" else f' stroke-dasharray="{stil["dash"].replace("px", "")}"'
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="28" height="10"><path d="M0 5H28" stroke="{stil["color"]}" '
           f'stroke-width="3"{muster}/></svg>')
    return "data:image/svg+xml," + quote(svg)


def spieler_auswahl(turnier: Turnier):
    """Welche Linien der Verlauf zeigt. Steht fest im Layout, damit die Auswahl beim Aktualisieren und beim Wechsel
    der Runde bleibt. Alphabetisch, damit beim Tippen nichts verrutscht."""
    namen = sorted(turnier.spieler)
    stile = linien_stil(turnier, namen)
    return html.Div([
        html.Div([
            html.Span("Angezeigte Spieler", className="me-2"),
            dbc.Button("Alle", id="turnier-verlauf_alle", color="secondary", outline=True, size="sm", className="me-1"),
            dbc.Button("Keine", id="turnier-verlauf_keine", color="secondary", outline=True, size="sm"),
        ], className="mb-2"),
        dbc.Checklist(id="turnier-verlauf_spieler", value=namen, className="spieler-auswahl", options=[
            {"label": [html.Img(src=linien_muster(stile[name]), alt="", className="me-1"), name], "value": name}
            for name in namen]),
    ], className="mt-2 mb-4")


def verlauf_grafik(turnier: Turnier, runde: int, fenster: tuple[int, int] = (1280, 720), ausgeblendet=frozenset()):
    """`fenster` ist die Fenstergröße des Betrachters in Pixeln, danach richten sich Schriftgröße und Ränder."""
    alle = runde == auswertung.ALLE_RUNDEN
    linien = sorted((name, punkte) for name, punkte in auswertung.verlauf(turnier, runde).items()
                    if name not in ausgeblendet)
    n = turnier.spiele_pro_runde
    x_ende = n * (turnier.runden if alle else 1)
    schmal = fenster[0] < SCHMAL_PX
    links, oben, unten = 34 if schmal else 56, 40 if alle else 20, 44
    hoehe = max(fenster[1] * VERLAUF_VH / 100 - oben - unten, 150)
    fig = go.Figure()

    stile = linien_stil(turnier, [name for name, _ in linien])
    for name, punkte in linien:
        # Fehlen Spiele (Runde nicht fertig gespielt), wird die Linie unterbrochen statt quer verbunden
        x, y, daten = [], [], []
        for px, py, r, spiel in punkte:
            if x and px > x[-1] + 1:
                x.append(None), y.append(None), daten.append(None)
            x.append(px), y.append(py), daten.append((r, spiel))
        # Punkt nur am Linienende, von dort führt ein dünner Strich zum Namen
        fig.add_trace(go.Scatter(x=x, y=y, mode="lines+markers", name=name,
                                 line=dict(width=2, shape="spline", smoothing=0.3, **stile[name]),
                                 marker=dict(size=[0] * (len(x) - 1) + [8]), customdata=daten,
                                 hovertemplate=f"{name} · Runde %{{customdata[0]}}, Spiel %{{customdata[1]}}"
                                               f" · %{{y}} Punkte<extra></extra>"))

    rechts, luecke = 20, 0
    if linien:
        werte = [p[1] for _, punkte in linien for p in punkte] + [turnier.startpunkte]
        rand = max(max(werte) - min(werte), 10) * 0.05
        y_von, y_bis = min(werte) - rand, max(werte) + rand
        schrift = min(max(hoehe / len(linien) / 1.25, 9), 12 if schmal else 18)
        beschriftung = {name: (name if len(name) <= 16 else name[:15] + "…", punkte[-1][1] - turnier.startpunkte)
                        for name, punkte in linien}
        rechts = round(max(len(name) + len(f" {diff:+d}") for name, diff in beschriftung.values()) * schrift * 0.5) + 8
        # Platz für die Verbindungsstriche: die x-Achse geht um so viel über das letzte Spiel hinaus
        striche_px = 18 if schmal else 36
        luecke = striche_px * x_ende / max(fenster[0] - 24 - links - rechts - striche_px, 100)
        fig.update_yaxes(range=[y_von, y_bis])
        startwert_markieren(fig, turnier.startpunkte)

        abstand = schrift * 1.25 * (y_bis - y_von) / hoehe
        hoehen = namen_entzerren([(name, punkte[-1][1]) for name, punkte in linien], abstand,
                                 y_von + abstand / 2, y_bis - abstand / 2)
        # Alle Namen in einer Spalte hinter der längsten Linie. Tische, die noch zurückliegen, überdecken so nichts
        x_letztes = max(punkte[-1][0] for _, punkte in linien)
        spalte = x_letztes + luecke * 0.9
        for name, punkte in linien:
            x, y = punkte[-1][:2]
            fig.add_shape(type="path", path=f"M {x},{y} L {x_letztes},{y} L {spalte},{hoehen[name]}", layer="below",
                          line=dict(color=stile[name]["color"], width=1), opacity=0.7)
            text, diff = beschriftung[name]
            farbe = "#287000" if diff > 0 else "#cb2714" if diff < 0 else "#6f604c"
            fig.add_annotation(x=spalte, y=hoehen[name], showarrow=False, xanchor="left", yanchor="middle", xshift=2,
                               borderpad=0, text=f"{html_text(text)} <span style='color:{farbe}'>"
                                                 f"{f'{diff:+d}' if diff else '±0'}</span>",
                               font=dict(size=schrift, color="#2b2118"))

    teile = 6 if schmal else 16  # so viele Zahlen passen an die x-Achse
    schritt = max(1, x_ende // teile)
    if alle:
        runden_trennung(fig, turnier)
        # Spielnummer zählt in jeder Runde neu, an der Grenze steht das Rundenende
        ticks = [x for x in range(0, x_ende + 1) if x % n == 0 or ((x % n) % schritt == 0 and n - x % n > schritt / 2)]
    else:
        ticks = list(range(0, x_ende + 1, schritt))
    fig.update_xaxes(tickmode="array", tickvals=ticks,
                     ticktext=[str(n if x and x % n == 0 else x % n) for x in ticks])

    fig.update_layout(
        xaxis_title="Spiel", yaxis_title=None if schmal else "Punkte" + (" gesamt" if alle else ""),
        xaxis_range=[0, x_ende + luecke],
        margin=dict(l=links, r=rechts, t=oben, b=unten), showlegend=False, template="plotly_white",
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="#fffaf0",
        font=dict(family="Vollkorn, Georgia, serif", color="#2b2118", size=12 if schmal else 14),
        hoverlabel=dict(bgcolor="#fffaf0", font=dict(family="Vollkorn, Georgia, serif", size=14, color="#2b2118")),
        dragmode=False if schmal else "zoom",  # am Handy soll Wischen die Seite bewegen
        uirevision=runde,  # Zoom bleibt bei Aktualisierung erhalten
    )
    # Senkrecht an jeder Zahl der x-Achse eine gestrichelte Linie, um Spiele leichter zuzuordnen. Nicht als Raster von
    # Plotly, das läge an den Rundengrenzen über der durchgezogenen Linie
    for x in ticks:
        if x % n or x == x_ende:
            fig.add_vline(x=x, line=dict(color="#ddd0b3", width=1, dash="4px,4px"), layer="below")
    fig.update_xaxes(showgrid=False, zeroline=False, title_font=TITEL_SCHRIFT, linecolor="#d8cbb0")
    fig.update_yaxes(gridcolor="#efe6d2", zeroline=False, title_font=TITEL_SCHRIFT, automargin=False)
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
    return [html.H5(f"{tisch} · Runde {runde}", className="karten-titel"), html.Img(src=src, className="tisch-qr",
                     title="Antippen zum Vergrößern")]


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
    Output("turnier-warnung", "children"),
    Output("turnier-stand", "data"),
    Input("turnier-intervall", "n_intervals"),
    Input("turnier-verlauf_runde", "value"),
    Input("turnier-tab", "data"),
    Input("turnier-fenster", "data"),
    Input("turnier-verlauf_spieler", "value"),
    State("turnier-name", "data"),
    State("turnier-stand", "data"),
)
def aktualisieren(_, runde, tab, fenster, gezeigt, name, staende):
    """Baut nur den sichtbaren Tab neu, und nur, wenn er noch nie oder mit einem älteren Datenstand gezeichnet
    wurde. Ein Tabwechsel auf einen aktuellen Tab ist so ein reines Umschalten im Browser. Alle Tabs bei jedem
    Intervall neu zu bauen, hielt den Browser bei großen Turnieren dauerhaft beschäftigt."""
    turnier = Turnier.laden(name)
    if not turnier:
        raise PreventUpdate
    stand = turnier.datenstand()
    staende = staende or {}
    if ctx.triggered_id in ("turnier-verlauf_runde", "turnier-verlauf_spieler"):
        tab = "verlauf"
    if not tab or not fenster:
        raise PreventUpdate  # Der Browser hat den gemerkten Tab noch nicht gemeldet
    if tab == "verlauf":
        # Runde, Spieler und Fenstergröße gehören dazu: Geht der Klick auf eine Runde unter, z.B. weil gleich danach der Tab
        # gewechselt wird, zeichnet die nächste Aktualisierung die Grafik neu
        ausgeblendet = set(turnier.spieler) - set(gezeigt or [])
        stand = f"{stand}|{runde}|{fenster}|{sorted(ausgeblendet)}"
    if staende.get(tab) == stand:
        raise PreventUpdate
    return (
        rangliste_tabelle(turnier) if tab == "rangliste" else no_update,
        verlauf_grafik(turnier, runde, tuple(fenster), ausgeblendet) if tab == "verlauf" else no_update,
        tisch_uebersicht(turnier) if tab == "tische" else no_update,
        highlights_karten(turnier) if tab == "highlights" else no_update,
        warnung(turnier),
        {**staende, tab: stand},
    )


clientside_callback(
    """function(alle, keine, optionen) {
        return dash_clientside.callback_context.triggered_id === "turnier-verlauf_alle" ? optionen.map(o => o.value) : [];
    }""",
    Output("turnier-verlauf_spieler", "value"),
    Input("turnier-verlauf_alle", "n_clicks"),
    Input("turnier-verlauf_keine", "n_clicks"),
    State("turnier-verlauf_spieler", "options"),
    prevent_initial_call=True,
)


# Beim Laden der Seite den zuletzt gewählten Tab (merkt sich assets/turnierseite.js im Browser) und die
# Fenstergröße melden.
clientside_callback(
    """function(_) { return [window.turnierseite.tabSetzen(), window.turnierseite.fenster()]; }""",
    Output("turnier-tab", "data"),
    Output("turnier-fenster", "data"),
    Input("turnier-name", "data"),
)
