"""Korrekturseite der Turnierleitung für einen Tisch in einer Runde: Spiele ändern, einfügen und löschen, dazu das
Protokoll. Nur auf dem Rechner der App erreichbar (siehe zugriff.py), dafür müssen alle IDs hier mit "korrektur-"
beginnen.

Wie auf der Tischseite landen alle Buttons in einem Callback. Der Zustand des Dialogs steht im dcc.Store."""

import threading
import uuid
from urllib.parse import quote

import dash_bootstrap_components as dbc
from dash import html, dcc, Input, Output, State, ALL, callback, ctx, no_update
from dash.exceptions import PreventUpdate

import wertung
from seiten import deko, tisch as tischseite
from turnier import Turnier, TurnierFehler

KORREKTUREN = {"Geändert": "warning", "Eingefügt": "warning", "Gelöscht": "danger", "Zurückgenommen": "danger"}

_speicher_lock = threading.Lock()
_gespeichert: dict[str, str] = {}  # Kennung eines Dialogs -> Meldung, wenn er schon gespeichert hat


def layout(turnier: Turnier, tisch: str, runde: int):
    return dbc.Container([
        deko.titel(f"Korrektur Tisch {tisch}", f"{turnier.name} · Runde {runde}"),
        navigation(turnier, tisch, runde),
        dcc.Store(id="korrektur-ui", data={"turnier": turnier.name, "tisch": tisch, "runde": runde}),
        dcc.Store(id="korrektur-stand", data=turnier.tisch_stand(runde, tisch)),
        dcc.Interval(id="korrektur-takt", interval=3000),
        html.Div(id="korrektur-meldung"),
        html.Div(id="korrektur-inhalt", children=inhalt(turnier, tisch, runde)),
        # Nur über die Knöpfe zu schließen, damit eine halbe Eingabe nicht aus Versehen verschwindet
        dbc.Modal(id="korrektur-dialog", is_open=False, backdrop="static", keyboard=False, size="lg"),
    ], className="korrektur-seite pb-5")


def navigation(turnier: Turnier, tisch: str, runde: int):
    def link(text, t, r):
        aktiv = (t, r) == (tisch, runde)
        return html.Strong(text, className="me-1") if aktiv else dcc.Link(
            text, href=f"/admin/{quote(turnier.name)}/{quote(t)}/{r}", className="me-1")

    return html.Div([dcc.Link("← Admin", href="/admin", className="me-4")] + [
        html.Span([f"{t}: "] + [link(str(r), t, r) for r in range(1, turnier.runden + 1)], className="me-3 text-nowrap")
        for t in turnier.tische] + [
        dcc.Link("Protokoll aller Tische", href=f"/admin/{quote(turnier.name)}/protokoll", className="text-nowrap")],
        className="small mb-3")


def btn(label, aktion, wert="", **kwargs):
    return dbc.Button(label, id={"type": "korrektur-btn", "aktion": aktion, "wert": wert}, **kwargs)


# --- Tabelle und Protokoll ---

def inhalt(turnier: Turnier, tisch: str, runde: int):
    tr = turnier.tischrunde(runde, tisch)
    if fehler := turnier.tisch_fehler(runde, tisch):
        teile = [dbc.Alert([fehler, html.Div("Der Tisch ist gesperrt, bis die Datei wieder stimmt. Frühere Stände "
                                             "liegen im Ordner backup.", className="small mt-2")], color="danger")]
    elif not tr:
        teile = [html.P("Der Tisch ist in dieser Runde noch nicht angelegt.", className="text-muted")]
    else:
        voll = turnier.runde_beendet(tr)
        teile = [
            html.Div([
                html.Span(f"{len(tr.spiele)} von {turnier.spiele_pro_runde} Spielen"),
                btn("+ Spiel einfügen", "einfuegen", color="primary", size="sm", disabled=voll),
            ], className="d-flex justify-content-between align-items-center mb-2"),
            html.P("Die Runde ist voll. Zum Einfügen erst ein Spiel löschen.",
                   className="small text-muted text-end") if voll else None,
            spiele_tabelle(turnier, tr),
        ]
    return teile + protokoll(turnier.protokoll(runde, tisch))


def spiele_tabelle(turnier: Turnier, tr):
    start = turnier.startpunkte
    zeilen = [html.Tr([html.Td(), html.Td("Start")] + [html.Td(start, className="text-end") for _ in tr.spieler] +
                      [html.Td()])]
    for spiel, stand in zip(tr.spiele, tr.punkte_verlauf(start)[1:]):
        nr = spiel["spiel"]
        zeilen.append(html.Tr(
            [html.Td(nr, className="text-muted"), html.Td(tischseite.spiel_beschreibung(spiel))] +
            [html.Td([html.Strong(stand[s]), html.Div(deko.wert(spiel["punkte"][s]), className="small")],
                     className="text-end") for s in tr.spieler] +
            [html.Td([btn("Ändern", "aendern", nr, color="secondary", outline=True, size="sm", className="me-1"),
                      btn("Löschen", "loeschen", nr, color="secondary", outline=True, size="sm")],
                     className="text-end text-nowrap")]))
    kopf = html.Thead(html.Tr([html.Th("Nr."), html.Th("Spiel")] +
                              [html.Th(s, className="text-end") for s in tr.spieler] + [html.Th()]))
    return dbc.Table([kopf, html.Tbody(zeilen)], size="sm", striped=True, className="align-middle")


def protokoll_zeile(e: dict, ort=None):
    """Eine Zeile des Protokolls, mit `ort` zusätzlich eine Spalte für den Tisch (siehe seiten/protokoll.py)."""
    text = [html.Div(["Vorher: ", e["vorher"]]) if e["vorher"] and e["nachher"] else None,
            html.Div(["Nachher: " if e["vorher"] else "", e["nachher"]]) if e["nachher"] else e["vorher"],
            html.Div(["Grund: ", e["grund"]], className="fst-italic") if e["grund"] else None]
    farbe = KORREKTUREN.get(e["aktion"])
    return html.Tr([html.Td(e["zeit"], className="text-nowrap text-muted"),
                    html.Td(ort, className="text-nowrap") if ort else None,
                    html.Td(e["aktion"]),
                    html.Td(f"Spiel {e['spiel']}" if e["spiel"] else "", className="text-nowrap"), html.Td(text)],
                   className=f"protokoll-{farbe}" if farbe else "")


def protokoll(eintraege: list[dict]):
    if not eintraege:
        return []
    return [
        html.H2("Protokoll", className="mt-4"),
        html.P("Das Neueste steht oben. Die Nummern gelten zum jeweiligen Zeitpunkt.", className="small text-muted"),
        dbc.Table(html.Tbody([protokoll_zeile(e) for e in reversed(eintraege)]), size="sm", className="small"),
    ]


# --- Dialog ---

def formular(turnier: Turnier, tr, ui: dict) -> dict:
    """Was im Dialog gerade gilt. `ui` merkt sich alles Gewählte, auch wenn es zur momentanen Zahl der Gewinner nicht
    passt: Beim Tausch eines Gewinners sind es kurz drei oder einer, Stufe und Laufende sollen das überstehen."""
    gewinner = [s for s in tr.spieler if s in ui["auswahl"]]
    arten = wertung.moegliche_spielarten(len(gewinner))
    if ui["zusammengeworfen"]:
        gewinner, arten, spielart = [], [], wertung.ZUSAMMENGEWORFEN
    elif len(arten) == 1:
        spielart = arten[0]
    else:
        spielart = ui["soloart"] if ui["soloart"] in arten else None

    form = {"gewinner": gewinner, "arten": arten, "spielart": spielart, "stufen": [], "laufende_optionen": [],
            "stufe": wertung.STUFEN[0], "laufende": 0, "herzsolo": False, "spiel": None, "fehler": None}
    if spielart is None:
        form["fehler"] = "Bitte Farbsolo oder Wenz wählen." if arten else "Bitte einen, zwei oder drei Gewinner wählen."
        return form
    if arten:
        form["stufen"] = [s for s in wertung.stufen(spielart) if s != wertung.SIE or len(gewinner) == 1]
        form["laufende_optionen"] = wertung.laufende_optionen(spielart)
        if ui["stufe"] in form["stufen"]:
            form["stufe"] = ui["stufe"]
        if ui["laufende"] in form["laufende_optionen"]:
            form["laufende"] = ui["laufende"]
        form["herzsolo"] = ui["herzsolo"] and spielart == wertung.SOLO and form["stufe"] != wertung.SIE
    try:
        form["spiel"] = turnier.spiel_bauen(tr.spieler, gewinner, spielart, form["stufe"], form["laufende"],
                                            form["herzsolo"])
    except (ValueError, TurnierFehler) as e:
        form["fehler"] = str(e)
    return form


def dialog_oeffnen(turnier: Turnier, tr, ui: dict, art: str, nr: int) -> dict:
    """Neuer Zustand mit den Werten des Spiels `nr`, beim Einfügen leer."""
    ui = {k: ui[k] for k in ("turnier", "tisch", "runde")}
    ui.update(dialog=art, dialog_id=uuid.uuid4().hex, nr=nr, kennungen=tr.kennungen(), grund="", auswahl=[], soloart=None, stufe=wertung.STUFEN[0],
              laufende=0, herzsolo=False, zusammengeworfen=False)
    if art == "einfuegen":
        ui["nr"] = len(tr.spiele)  # hinter welchem Spiel
    elif art == "aendern":
        spiel = tr.spiele[nr - 1]
        ui.update(auswahl=[s for s in tr.spieler if spiel["punkte"][s] > 0],
                  soloart=spiel["spielart"] if spiel["spielart"] in (wertung.SOLO, wertung.WENZ) else None,
                  stufe=spiel["stufe"] or wertung.STUFEN[0], laufende=spiel["laufende"],
                  herzsolo=bool(spiel["herzsolo"]),
                  zusammengeworfen=spiel["spielart"] == wertung.ZUSAMMENGEWORFEN)
    return ui


def dialog(turnier: Turnier, tr, ui: dict):
    art, nr = ui["dialog"], ui["nr"]
    alt = tr.spiele[nr - 1] if art != "einfuegen" else None
    grund = html.Div([
        dbc.Label("Grund (optional, steht im Protokoll)", className="small text-muted mb-1"),
        dbc.Input(id={"type": "korrektur-feld", "feld": "grund"}, value=ui["grund"], maxLength=200, autoComplete="off"),
    ], className="mt-3")

    if art == "loeschen":
        titel, knopf, moeglich = f"Spiel {nr} löschen?", btn("Löschen", "speichern", color="danger"), True
        teile = [html.Div(tischseite.spiel_beschreibung(alt), className="fw-bold mb-2"), vorschau(turnier, tr, alt, None)]
        if nr < len(tr.spiele):
            teile.append(html.P("Alle späteren Spiele rücken eine Nummer nach vorne, auch der Geber verschiebt sich.",
                                className="small text-muted"))
        if turnier.runde_beendet(tr):
            teile.append(dbc.Alert(
                "Die Runde ist schon beendet. Nach dem Löschen fehlt ein Spiel, und der Tisch ist wieder offen: "
                "Am Handy (Seite neu laden) kann dann ein Spiel eingetragen und das letzte zurückgenommen werden.",
                color="warning"))
    else:
        form = formular(turnier, tr, ui)
        titel = f"Spiel {nr} ändern" if art == "aendern" else "Spiel einfügen"
        unveraendert = alt and form["spiel"] and all(alt[k] == v for k, v in form["spiel"].items())
        moeglich = bool(form["spiel"]) and not unveraendert
        knopf = btn("Speichern", "speichern", color="success", disabled=not moeglich)
        teile = [position(tr, nr) if art == "einfuegen" else None] + eingabe(turnier, tr, form)
        teile.append(html.P(form["fehler"], className="text-danger mt-3 mb-0") if form["fehler"]
                     else vorschau(turnier, tr, alt, form["spiel"]))
    return [
        dbc.ModalHeader(dbc.ModalTitle(titel), close_button=False),
        dbc.ModalBody(teile + [grund]),
        dbc.ModalFooter([btn("Abbrechen", "abbrechen", color="secondary", outline=True), knopf]),
    ]


def position(tr, nach: int):
    optionen = [{"label": "ganz am Anfang", "value": 0}] + [
        {"label": f"nach Spiel {i}" + (" (am Ende)" if i == len(tr.spiele) else ""), "value": i}
        for i in range(1, len(tr.spiele) + 1)]
    return html.Div([
        dbc.Label("Position", className="small text-muted mb-1"),
        dbc.Select(id={"type": "korrektur-feld", "feld": "nr"}, options=optionen, value=nach),
        html.Div("Spätere Spiele rücken eine Nummer nach hinten, auch der Geber verschiebt sich.",
                 className="small text-muted"),
    ], className="mb-2")


def eingabe(turnier: Turnier, tr, form: dict):
    def gruppe(titel, optionen, aktiv, aktion):
        return html.Div([
            html.Div(titel, className="small text-muted"),
            html.Div([btn(label, aktion, wert, color="primary", outline=wert not in aktiv, className="py-1 px-2")
                      for label, wert in optionen], className="d-flex flex-wrap gap-1"),
        ], className="mb-2") if optionen else None

    arten = [(a, a) for a in form["arten"]]
    if turnier.zusammenwerfen_erlaubt:
        arten.append((wertung.ZUSAMMENGEWORFEN, wertung.ZUSAMMENGEWORFEN))
    return [
        gruppe("Gewinner", [(s, s) for s in tr.spieler], form["gewinner"], "gewinner"),
        gruppe("Spielart", arten, [form["spielart"]], "spielart"),
        gruppe("Stufe", [(s, s) for s in form["stufen"]], [form["stufe"]], "stufe"),
        gruppe("Laufende", [(str(n) if n else "Keine", n) for n in form["laufende_optionen"]], [form["laufende"]],
               "laufende"),
        btn([deko.farb_icon("herz"), "Herzsolo"], "herzsolo", color="herzsolo",
            className="py-1" + (" aktiv" if form["herzsolo"] else ""))
        if form["spielart"] == wertung.SOLO and form["stufe"] != wertung.SIE else None,
    ]


def vorschau(turnier: Turnier, tr, alt: dict | None, neu: dict | None):
    """Punkte des Spiels und Endstand des Tisches vorher und nachher."""
    ende = tr.punkte_verlauf(turnier.startpunkte)[-1]
    punkte_alt = alt["punkte"] if alt else dict.fromkeys(tr.spieler, 0)
    punkte_neu = neu["punkte"] if neu else dict.fromkeys(tr.spieler, 0)

    def zeile(titel, zellen):
        return html.Tr([html.Td(titel, className="text-muted")] + [html.Td(z, className="text-end") for z in zellen])

    return dbc.Table([
        html.Thead(html.Tr([html.Th()] + [html.Th(s, className="text-end") for s in tr.spieler])),
        html.Tbody([
            zeile("Bisher", [deko.wert(punkte_alt[s]) for s in tr.spieler]) if alt else None,
            zeile("Neu", [deko.wert(punkte_neu[s]) for s in tr.spieler]) if neu else None,
            zeile("Endstand", [[f"{ende[s]} → ", html.Strong(ende[s] - punkte_alt[s] + punkte_neu[s])]
                               for s in tr.spieler]),
        ]),
    ], size="sm", className="mt-3")


# --- Aktionen ---

def auswahl_aendern(turnier: Turnier, tr, ui: dict, aktion: str, wert) -> None:
    """Ein Tipp auf einen der Eingabeknöpfe im Dialog."""
    form = formular(turnier, tr, ui)
    if aktion == "gewinner":
        auswahl = form["gewinner"]
        ui.update(zusammengeworfen=False,
                  auswahl=[s for s in auswahl if s != wert] if wert in auswahl else auswahl + [wert])
    elif aktion == "spielart":
        ui["zusammengeworfen"] = wert == wertung.ZUSAMMENGEWORFEN
        if ui["zusammengeworfen"]:
            ui["auswahl"] = []
        elif wert != wertung.SAUSPIEL:
            ui["soloart"] = wert
    elif aktion == "herzsolo":
        ui["herzsolo"] = not form["herzsolo"]
    else:  # stufe, laufende: von dem ausgehen, was zu sehen ist
        ui.update(stufe=form["stufe"], laufende=form["laufende"], spielart=form["spielart"])
        ui[aktion] = wert
        tischseite.sie_gekoppelt(ui, aktion)


def speichern(turnier: Turnier, tr, ui: dict) -> str:
    art, nr = ui["dialog"], ui["nr"]
    if art == "loeschen":
        turnier.spiel_loeschen(tr, nr, ui["grund"])
        return f"Spiel {nr} gelöscht."
    form = formular(turnier, tr, ui)
    if not form["spiel"]:
        raise TurnierFehler(form["fehler"])
    if art == "aendern":
        turnier.spiel_aendern(tr, nr, form["spiel"], ui["grund"])
        return f"Spiel {nr} geändert."
    turnier.spiel_einfuegen(tr, nr, form["spiel"], ui["grund"])
    return f"Spiel {nr + 1} eingefügt."


def einmal_speichern(turnier: Turnier, ui: dict) -> str:
    """Jeder Dialog speichert höchstens einmal. Bei einem Doppelklick bekommt der zweite Klick die Meldung des ersten."""
    with _speicher_lock:
        if ui["dialog_id"] not in _gespeichert:
            _gespeichert[ui["dialog_id"]] = speichern(turnier, stand_pruefen(turnier, ui), ui)
        return _gespeichert[ui["dialog_id"]]


def stand_pruefen(turnier: Turnier, ui: dict):
    """Bricht ab, wenn sich das Spiel im Dialog oder eines davor seit dem Öffnen geändert hat."""
    tr = turnier.tischrunde(ui["runde"], ui["tisch"])
    kennungen = tr.kennungen() if tr else []
    if ui["nr"] >= len(kennungen) or kennungen[ui["nr"]] != ui["kennungen"][ui["nr"]]:
        raise TurnierFehler("Der Tisch wurde inzwischen verändert, nichts wurde gespeichert. Bitte noch einmal versuchen.")
    return tr


@callback(
    Output("korrektur-inhalt", "children"),
    Output("korrektur-meldung", "children"),
    Output("korrektur-dialog", "children"),
    Output("korrektur-dialog", "is_open"),
    Output("korrektur-ui", "data"),
    Input({"type": "korrektur-btn", "aktion": ALL, "wert": ALL}, "n_clicks"),
    State({"type": "korrektur-feld", "feld": ALL}, "value"),
    State("korrektur-ui", "data"),
    prevent_initial_call=True,
)
def aktion(_, __, ui):
    # Der Callback feuert auch, wenn neue Buttons gerendert werden; dann ist nichts geklickt.
    if not any(t["value"] for t in ctx.triggered):
        raise PreventUpdate
    aktion, wert = ctx.triggered_id["aktion"], ctx.triggered_id["wert"]
    turnier = Turnier.laden(ui["turnier"])
    if aktion == "abbrechen":
        return no_update, None, no_update, False, no_update

    try:
        if aktion in ("aendern", "loeschen", "einfuegen"):
            tr = turnier.tischrunde(ui["runde"], ui["tisch"])
            if not tr or (aktion != "einfuegen" and wert > len(tr.spiele)):
                raise TurnierFehler("Der Tisch wurde inzwischen verändert. Die Ansicht ist jetzt aktualisiert.")
            ui = dialog_oeffnen(turnier, tr, ui, aktion, wert)
        else:
            felder = {f["id"]["feld"]: f.get("value") for f in ctx.states_list[0]}
            ui["grund"] = felder.get("grund") or ""
            if "nr" in felder:
                ui["nr"] = int(felder["nr"])  # dbc.Select liefert Text
            if aktion == "speichern":
                meldung = einmal_speichern(turnier, ui)
                return (inhalt(turnier, ui["tisch"], ui["runde"]),
                        dbc.Alert(meldung, color="success", duration=4000, className="meldung py-2"),
                        no_update, False, no_update)
            tr = stand_pruefen(turnier, ui)
            auswahl_aendern(turnier, tr, ui, aktion, wert)
    except TurnierFehler as e:
        return (inhalt(turnier, ui["tisch"], ui["runde"]),
                dbc.Alert(str(e), color="danger", dismissable=True, className="meldung py-2"), no_update, False, no_update)
    return no_update, None, dialog(turnier, tr, ui), True, ui


@callback(
    Output("korrektur-inhalt", "children", allow_duplicate=True),
    Output("korrektur-stand", "data"),
    Input("korrektur-takt", "n_intervals"),
    State("korrektur-stand", "data"),
    State("korrektur-ui", "data"),
    prevent_initial_call=True,
)
def aktualisieren(_, stand, ui):
    """Zeigt neue Spiele vom Tisch von selbst an."""
    turnier = Turnier.laden(ui["turnier"])
    if not turnier or (neu := turnier.tisch_stand(ui["runde"], ui["tisch"])) == stand:
        raise PreventUpdate
    return inhalt(turnier, ui["tisch"], ui["runde"]), neu
