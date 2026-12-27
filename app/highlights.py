"""Highlights für die Hauptseite: besondere Spiele, Spieler und Tische. Kein Dash, kein Datei-IO.

Jede Karte ist ein Dict {titel, erklaerung, farbe, eintraege, vorzeichen, einheit}, jeder Eintrag
{name, wert, detail}, bei der Siegerehrung zusätzlich rang. Teilen sich mehr als MAX_EINTRAEGE den Bestwert, entfällt die Karte."""

from collections import Counter, defaultdict
from datetime import datetime

import auswertung
import wertung
from turnier import Turnier

MAX_EINTRAEGE = 3
SAUSPIEL_PROFI_MINDESTENS = 8
SOLI = (wertung.SOLO, wertung.WENZ)
SCHNEIDER_ODER_SCHWARZ = ("Schneider", "Schwarz")

# Reihenfolge der Karten: Großes und Seltenes zuerst, Lustiges zum Schluss. Dazu das Farbsymbol je Karte,
# fest statt reihum, damit gleiche Symbole nicht untereinander stehen und eine Karte ihr Symbol behält,
# wenn andere Karten auftauchen oder verschwinden.
FARBEN = {
    "Siegerehrung": "herz",
    "Des kimmt an d'Wand!": "eichel", "Tout gspuit!": "gras", "Schwarz gspuit!": "schellen",
    "All I do is win, win, win…": "gras", "Ein Spiel und ausgesorgt!": "herz", "Sternstunde": "eichel", "Geht auch alleine": "gras",
    "Solist": "herz", "Alle Unter!": "eichel", "On fire": "schellen", "Comeback": "eichel", "A Herz hot a jeder": "herz", "Läuft bei dir!": "gras",
    "Sauspiel-Profi": "schellen", "Dynamisches Duo": "herz", "„Spui ruhig dei Solo!“": "eichel",
    "Haifischbecken": "gras", "Zack, zack!": "schellen",
    "Erzfeind": "eichel", "Das war teuer": "herz", "Zu hoch gepokert": "gras", "„Muas ma spuin“": "schellen",
    "Rock Bottom": "herz",
    "Pechsträhne": "eichel", "Achterbahn": "schellen", "Duo Infernale": "herz", "Keine Chance": "gras",
    "Nächstes Mal ein Bier weniger…": "schellen", "Kaffeekränzchen": "eichel", "„Host as boid?“": "gras",
    "Warum spiel ich eigentlich mit?": "herz",
}


def waehle(werte: dict, groesste: bool = True) -> list | None:
    """Schlüssel mit dem besten Wert. Beim Maximum zählen nur Werte > 0.
    Keine Kandidaten oder mehr als MAX_EINTRAEGE Gleichstände -> None."""
    if groesste:
        werte = {k: w for k, w in werte.items() if w > 0}
    if not werte:
        return None
    bester = (max if groesste else min)(werte.values())
    sieger = [k for k, w in werte.items() if w == bester]
    return sieger if len(sieger) <= MAX_EINTRAEGE else None


def laengste_serie(deltas: list[int], gewonnen: bool) -> int:
    laengste = aktuell = 0
    for d in deltas:
        aktuell = aktuell + 1 if (d > 0) == gewonnen else 0
        laengste = max(laengste, aktuell)
    return laengste


def zahlungen(delta: dict[str, int]) -> dict[tuple[str, str], float]:
    """Wer zahlt wem wie viel in einem Spiel. Jeder Verlierer verteilt seinen Verlust anteilig auf die
    Gewinner: beim Sauspiel je die Hälfte, beim Solo zahlt bzw. bekommt der Solist von jedem den Spielwert."""
    gewinn = {s: d for s, d in delta.items() if d > 0}
    summe = sum(gewinn.values())
    return {(verlierer, gewinner): -d * g / summe
            for verlierer, d in delta.items() if d < 0 for gewinner, g in gewinn.items()}


def _spiel_detail(spiel: dict) -> str:
    return f"Runde {spiel['runde']} · {spiel['tisch']} · Spiel {spiel['nr']}"


def _karte(titel: str, erklaerung: str, sieger: list | None, eintrag, vorzeichen: bool = False,
           einheit: str = "") -> dict | None:
    if not sieger:
        return None
    return {"titel": titel, "erklaerung": erklaerung, "farbe": FARBEN.get(titel, "eichel"), "eintraege": [eintrag(k) for k in sieger],
            "vorzeichen": vorzeichen, "einheit": einheit}


def spielzeiten(eintraege: list[dict]) -> dict[int, datetime]:
    """Wann welches Spiel eingetragen wurde, aus dem Protokoll eines Tisches."""
    zeiten: dict[int, datetime] = {}
    for e in eintraege:
        if e["aktion"] == "Angelegt":
            zeiten = {}  # Tisch wurde zurückgesetzt und neu begonnen
        elif e["aktion"] == "Eingetragen":
            try:
                # Der erste Eintrag zählt: Eine Korrektur nach Rundenende macht den Tisch nicht langsamer
                zeiten.setdefault(int(e["spiel"]), datetime.fromisoformat(e["zeit"]))
            except ValueError:
                continue  # von Hand bearbeitete Zeile
    return zeiten


def spieltempo(eintraege: list[dict]) -> tuple[float, float] | None:
    """(Minuten pro Spiel, Minuten insgesamt) aus dem Protokoll eines Tisches, vom ersten bis zum letzten
    eingetragenen Spiel. Die Zeit vor dem ersten Eintrag zählt nicht, da warten oft noch alle auf den Beginn.
    None, wenn das Protokoll fehlt oder zu wenig hergibt."""
    zeiten = spielzeiten(eintraege)
    if len(zeiten) < 2:
        return None
    erstes, letztes = min(zeiten), max(zeiten)
    minuten = (zeiten[letztes] - zeiten[erstes]).total_seconds() / 60
    return (minuten / (letztes - erstes), minuten) if minuten > 0 else None


def turnier_beendet(turnier: Turnier, tischrunden: list) -> bool:
    """Jede Runde hat mindestens einen Tisch und alle angelegten Tische sind fertig. Spieler dürfen
    Runden aussetzen, wenn mehr Spieler als Plätze da sind."""
    gespielte_runden = {tr.runde for tr in tischrunden}
    return (gespielte_runden == set(range(1, turnier.runden + 1))
            and all(turnier.runde_beendet(tr) for tr in tischrunden))


def highlights(turnier: Turnier) -> list[dict]:
    tischrunden = [tr for runde in range(1, turnier.runden + 1) for tisch in turnier.tische
                   if (tr := turnier.tischrunde(runde, tisch))]
    namen = list(dict.fromkeys(name for tr in tischrunden for name in tr.spieler))
    beendet = turnier_beendet(turnier, tischrunden)

    # Alle echten Spiele chronologisch (Runde, dann Spielnummer), Zusammengeworfene zählen nirgends
    spiele = [{"runde": tr.runde, "tisch": tr.tisch, "nr": s["spiel"], "art": s["spielart"], "stufe": s["stufe"],
               "laufende": s["laufende"], "solist": s["spieler"], "herzsolo": s["herzsolo"], "delta": s["punkte"]}
              for tr in sorted(tischrunden, key=lambda tr: tr.runde) for s in tr.spiele
              if s["spielart"] != wertung.ZUSAMMENGEWORFEN]

    def zaehle(bedingung) -> dict[str, int]:
        """Anzahl Spiele je Spieler, für die bedingung(spiel, name, delta) gilt. Alle Spieler mit 0 vorbelegt."""
        zaehler = dict.fromkeys(namen, 0)
        for s in spiele:
            for name, d in s["delta"].items():
                if bedingung(s, name, d):
                    zaehler[name] += 1
        return zaehler

    def spieler_eintrag(werte):
        return lambda name: {"name": name, "wert": werte[name], "detail": ""}

    karten = []

    # --- Einzelne Spiele ---
    einzel = {(name, i): d for i, s in enumerate(spiele) for name, d in s["delta"].items()}

    def einzel_eintrag(schluessel):
        name, i = schluessel
        return {"name": name, "wert": einzel[schluessel], "detail": _spiel_detail(spiele[i])}

    karten.append(_karte("Ein Spiel und ausgesorgt!", "Meiste Punkte in einem einzelnen Spiel gewonnen",
                         waehle(einzel), einzel_eintrag, vorzeichen=True))
    # Zwischenstände. Sternstunde und Rock Bottom: höchster und tiefster Stand innerhalb einer Runde, jede
    # beginnt bei 0, je Spieler das erste Mal, dass er erreicht wurde. Achterbahn: tiefster Fall von einem Zwischenhoch über dem Startwert, über das
    # ganze Turnier.
    runden_stand, sternstunde, tiefpunkt = defaultdict(int), {}, {}
    stand, hoch, absturz = dict.fromkeys(namen, 0), dict.fromkeys(namen, 0), {}
    for i, s in enumerate(spiele):
        for name, d in s["delta"].items():
            runden_stand[(name, s["runde"])] += d
            in_runde = runden_stand[(name, s["runde"])]
            if name not in sternstunde or in_runde > sternstunde[name][0]:
                sternstunde[name] = (in_runde, i)
            if name not in tiefpunkt or in_runde < tiefpunkt[name][0]:
                tiefpunkt[name] = (in_runde, i)
            stand[name] += d
            hoch[name] = max(hoch[name], stand[name])
            if hoch[name] > 0 and hoch[name] - stand[name] > absturz.get(name, (0,))[0]:
                absturz[name] = (hoch[name] - stand[name], hoch[name], stand[name])

    def stand_eintrag(staende):
        return lambda n: {"name": n, "wert": staende[n][0], "detail": _spiel_detail(spiele[staende[n][1]])}

    karten.append(_karte("Sternstunde", "Höchster Zwischenstand in einer Runde",
                         waehle({n: w for n, (w, _) in sternstunde.items()}), stand_eintrag(sternstunde),
                         vorzeichen=True))
    karten.append(_karte("Rock Bottom", "Tiefster Zwischenstand in einer Runde",
                         waehle({n: w for n, (w, _) in tiefpunkt.items() if w < 0}, groesste=False),
                         stand_eintrag(tiefpunkt), vorzeichen=True))

    karten.append(_karte("Das war teuer", "Meiste Punkte in einem einzelnen Spiel verloren",
                         waehle({k: d for k, d in einzel.items() if d < 0}, groesste=False), einzel_eintrag,
                         vorzeichen=True))

    # --- Soli ---
    def eigenes(*arten):
        return lambda s, name, d: s["art"] in arten and s["solist"] == name

    for titel, erklaerung, werte in [
        ("Solist", "Meiste Farbsoli gespielt", zaehle(eigenes(wertung.SOLO))),
        ("Alle Unter!", "Meiste Wenzen gespielt", zaehle(eigenes(wertung.WENZ))),
        ("Geht auch alleine", "Meiste Farbsoli und Wenzen gewonnen",
         zaehle(lambda s, name, d: eigenes(*SOLI)(s, name, d) and d > 0)),
        ("„Muas ma spuin“", "Meiste Farbsoli und Wenzen verloren",
         zaehle(lambda s, name, d: eigenes(*SOLI)(s, name, d) and d < 0)),
        ("„Spui ruhig dei Solo!“", "Meiste Farbsoli und Wenzen als Gegenspieler vereitelt",
         zaehle(lambda s, name, d: s["art"] in SOLI and s["solist"] != name and d > 0)),
    ]:
        karten.append(_karte(titel, erklaerung, waehle(werte), spieler_eintrag(werte)))

    # Wer die Laufenden hatte, steht nicht im Spiel, daher werden die Gewinner genannt
    laufende = {i: s["laufende"] for i, s in enumerate(spiele)}
    karten.append(_karte("Läuft bei dir!", "Meiste Laufende in einem Spiel", waehle(laufende),
                         lambda i: {"name": " & ".join(n for n, d in spiele[i]["delta"].items() if d > 0),
                                    "wert": laufende[i], "detail": _spiel_detail(spiele[i])},
                         einheit=" Laufende"))

    # --- Rundenvergleich: nur Runden, die für den Spieler beendet sind ---
    ergebnisse = defaultdict(dict)
    for tr in tischrunden:
        if turnier.runde_beendet(tr):
            endstand = tr.punkte_verlauf(turnier.startpunkte)[-1]
            for name in tr.spieler:
                ergebnisse[name][tr.runde] = endstand[name] - turnier.startpunkte
    sprung = {(name, r): runden[r + 1] - runden[r]
              for name, runden in ergebnisse.items() for r in runden if r + 1 in runden}

    def sprung_eintrag(schluessel):
        name, r = schluessel
        return {"name": name, "wert": sprung[schluessel], "detail": f"Runde {r} → {r + 1}"}

    karten.append(_karte("Comeback", "Größte Verbesserung von einer Runde zur nächsten",
                         waehle(sprung), sprung_eintrag, vorzeichen=True))
    karten.append(_karte("Nächstes Mal ein Bier weniger…", "Größte Verschlechterung von einer Runde zur nächsten",
                         waehle({k: w for k, w in sprung.items() if w < 0}, groesste=False), sprung_eintrag,
                         vorzeichen=True))

    herzsoli = zaehle(lambda s, name, d: s["herzsolo"] == name)
    karten.append(_karte("A Herz hot a jeder", "Meiste Herzsoli gespielt", waehle(herzsoli),
                         spieler_eintrag(herzsoli)))

    gespielt, siege = zaehle(lambda s, name, d: True), zaehle(lambda s, name, d: d > 0)
    karten.append(_karte("All I do is win, win, win…", "Meiste Spiele insgesamt gewonnen", waehle(siege),
                         lambda n: {"name": n, "wert": siege[n], "detail": f"von {gespielt[n]} Spielen"}))

    # --- Serien, über Rundengrenzen hinweg ---
    deltas = {name: [s["delta"][name] for s in spiele if name in s["delta"]] for name in namen}
    for titel, erklaerung, gewonnen in [("On fire", "Längste Serie gewonnener Spiele", True),
                                        ("Pechsträhne", "Längste Serie verlorener Spiele", False)]:
        serien = {name: laengste_serie(d, gewonnen) for name, d in deltas.items()}
        karten.append(_karte(titel, erklaerung, waehle(serien), spieler_eintrag(serien)))

    # --- Paare ---
    # Je Runde und Tisch: sonst hätten Paare, die zufällig zweimal zusammensitzen, doppelt so viele Chancen
    for titel, erklaerung, gewonnen in [
        ("Dynamisches Duo", "Meiste gemeinsam gewonnene Sauspiele in einer Runde", True),
        ("Duo Infernale", "Meiste gemeinsam verlorene Sauspiele in einer Runde", False),
    ]:
        duos = Counter()
        for s in spiele:
            if s["art"] == wertung.SAUSPIEL:
                paar = tuple(sorted(n for n, d in s["delta"].items() if (d > 0) == gewonnen))
                duos[(s["runde"], s["tisch"], paar)] += 1
        karten.append(_karte(titel, erklaerung, waehle(duos),
                             lambda k, duos=duos: {"name": " & ".join(k[2]), "wert": duos[k],
                                                   "detail": f"Runde {k[0]} · {k[1]}"}))

    bezahlt = defaultdict(float)
    for s in spiele:
        for paar, betrag in zahlungen(s["delta"]).items():
            bezahlt[paar] += betrag
    netto = {(a, b): betrag - bezahlt.get((b, a), 0) for (a, b), betrag in bezahlt.items()}
    karten.append(_karte("Erzfeind", "Meiste Punkte unterm Strich an einen einzelnen Spieler verloren",
                         waehle(netto),
                         lambda paar: {"name": f"{paar[0]} → {paar[1]}", "wert": netto[paar], "detail": ""}))

    # --- Schneider ---
    def tout_gewonnen(s):
        return s["stufe"] == wertung.TOUT and s["delta"][s["solist"]] > 0

    geschneidert = zaehle(lambda s, name, d: d < 0 and (s["stufe"] in SCHNEIDER_ODER_SCHWARZ or tout_gewonnen(s)))
    karten.append(_karte("Keine Chance", "Am häufigsten Schneider oder Schwarz gespielt worden",
                         waehle(geschneidert), spieler_eintrag(geschneidert)))

    if beendet:
        gesamt = {name: sum(r.values()) for name, r in ergebnisse.items()}
        karten.append(_karte("Warum spiel ich eigentlich mit?", "Endergebnis am nächsten am Startwert",
                             waehle({n: abs(g) for n, g in gesamt.items()}, groesste=False),
                             spieler_eintrag(gesamt), vorzeichen=True))

    # --- Weitere ---
    karten.append(_karte("Achterbahn", "Tiefster Absturz von einem Zwischenhoch", waehle({n: a[0] for n, a in absturz.items()}),
                         lambda n: {"name": n, "wert": absturz[n][0],
                                    "detail": f"von {absturz[n][1]:+} auf {absturz[n][2]:+}"}))

    schwarz = zaehle(lambda s, name, d: d > 0 and s["stufe"] == "Schwarz")
    karten.append(_karte("Schwarz gspuit!", "Meiste Spiele schwarz gewonnen", waehle(schwarz),
                         spieler_eintrag(schwarz)))

    # Ehrenlisten ohne Gleichstands-Grenze: jedes Spiel ist ein eigener Eintrag
    def solist_eintrag(s):
        return {"name": s["solist"], "wert": s["art"], "detail": _spiel_detail(s)}

    touts = [s for s in spiele if s["stufe"] == wertung.TOUT]
    karten.append(_karte("Tout gspuit!", "Ein Tout gewonnen", [s for s in touts if tout_gewonnen(s)],
                         solist_eintrag))
    karten.append(_karte("Zu hoch gepokert", "Ein Tout verloren", [s for s in touts if not tout_gewonnen(s)],
                         solist_eintrag))
    karten.append(_karte("Des kimmt an d'Wand!", "Alle Ober und Unter auf der Hand",
                         [s for s in spiele if s["stufe"] == wertung.SIE],
                         lambda s: {"name": s["solist"], "wert": "", "detail": _spiel_detail(s)}))

    sauspiele = zaehle(lambda s, name, d: s["art"] == wertung.SAUSPIEL)
    sauspiel_siege = zaehle(lambda s, name, d: s["art"] == wertung.SAUSPIEL and d > 0)
    quoten = {n: sauspiel_siege[n] / sauspiele[n] for n in namen if sauspiele[n] >= SAUSPIEL_PROFI_MINDESTENS}
    karten.append(_karte("Sauspiel-Profi",
                         f"Höchste Siegquote im Sauspiel, ab {SAUSPIEL_PROFI_MINDESTENS} Sauspielen",
                         waehle(quoten),
                         lambda n: {"name": n, "wert": round(100 * quoten[n]),
                                    "detail": f"{sauspiel_siege[n]} von {sauspiele[n]} gewonnen"},
                         einheit=" %"))

    # --- Tische ---
    sitzordnung = {(tr.runde, tr.tisch): tr.spieler for tr in tischrunden}

    def tisch_eintrag(werte):
        return lambda k: {"name": f"{k[1]} ({', '.join(sitzordnung[k])})", "wert": werte[k],
                          "detail": f"Runde {k[0]}"}

    umsatz = {(tr.runde, tr.tisch): sum(d for s in tr.spiele for d in s["punkte"].values() if d > 0)
              for tr in tischrunden}
    karten.append(_karte("Haifischbecken", "Tisch, an dem in einer Runde die meisten Punkte den Besitzer wechselten",
                         waehle(umsatz), tisch_eintrag(umsatz)))
    if beendet:
        karten.append(_karte("Kaffeekränzchen",
                             "Tisch, an dem in einer Runde die wenigsten Punkte den Besitzer wechselten",
                             waehle(umsatz, groesste=False), tisch_eintrag(umsatz)))

    # Nur Runden, in denen alle fertig sind, sonst wäre der langsamste Tisch der, der noch gar nicht dabei ist
    laufend = {tr.runde for tr in tischrunden if not turnier.runde_beendet(tr)}
    tempo = {(tr.runde, tr.tisch): wert for tr in tischrunden if tr.runde not in laufend
             if (wert := spieltempo(turnier.protokoll(tr.runde, tr.tisch)))}

    def tempo_eintrag(k):
        return {"name": f"{k[1]} ({', '.join(sitzordnung[k])})", "wert": tempo[k][0],
                "detail": f"Runde {k[0]} · insgesamt {round(tempo[k][1])} Minuten"}

    if len(tempo) > 1:
        pro_spiel = {k: w for k, (w, _) in tempo.items()}
        karten.append(_karte("Zack, zack!", "Schnellster Tisch in einer Runde, Zeit pro Spiel",
                             waehle(pro_spiel, groesste=False), tempo_eintrag, einheit=" Min"))
        karten.append(_karte("„Host as boid?“", "Langsamster Tisch in einer Runde, Zeit pro Spiel",
                             waehle(pro_spiel), tempo_eintrag, einheit=" Min"))

    if beendet:
        # Siegerehrung: die ersten drei Ränge, bei Gleichstand auch mehr Spieler
        sieger = [e for e in auswertung.rangliste(turnier) if e["rang"] <= 3]
        karten.append({"titel": "Siegerehrung", "erklaerung": "Die Besten des Turniers", "farbe": FARBEN["Siegerehrung"],
                          "eintraege": [{"name": e["name"], "wert": e["gesamt"], "detail": None, "rang": e["rang"]}
                                        for e in sieger],
                          "vorzeichen": True, "einheit": ""})

    reihenfolge = list(FARBEN)
    return sorted((k for k in karten if k), key=lambda k: reihenfolge.index(k["titel"]))
