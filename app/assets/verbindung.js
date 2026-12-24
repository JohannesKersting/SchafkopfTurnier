/* Zeigt auf jeder Seite, wenn der Laptop nicht antwortet. Dash meldet das sonst nur in der Browser-Konsole, am Handy
   passiert nach einem Tipp dann einfach nichts. Ein erneuter Tipp ist ungefährlich: Kam der erste doch an, meldet
   die Tischseite, dass das Spiel schon eingetragen ist (seiten/tisch.py). */
(function () {
    const LANGSAM_MS = 5000, PRUEFEN_MS = 2000;
    const WEG = "Keine Verbindung zum Laptop. Bitte WLAN prüfen.";
    const WIEDER_DA = "Verbindung wieder da. Falls der letzte Tipp nicht ankam, bitte wiederholen.";
    const SERVERFEHLER = "Das hat nicht geklappt, bitte noch einmal versuchen.";
    const original = window.fetch.bind(window);
    let balken = null, ausblenden = null, pruefer = null;

    function zeigen(text, farbe, dauer) {
        if (!balken) {
            balken = document.createElement("div");
            balken.setAttribute("role", "status");
            document.body.appendChild(balken);
        }
        balken.className = `verbindung alert alert-${farbe}`;
        balken.textContent = text;
        balken.hidden = false;
        clearTimeout(ausblenden);
        if (dauer) ausblenden = setTimeout(() => { balken.hidden = true; }, dauer);
    }

    // Solange der Laptop nicht antwortet, regelmäßig nachfragen, damit der Balken von selbst verschwindet
    async function pruefen() {
        const abbruch = new AbortController();
        const frist = setTimeout(() => abbruch.abort(), LANGSAM_MS);
        try {
            await original("/assets/icons/herz.svg", {cache: "no-store", signal: abbruch.signal});
            da();
        } catch (e) {
            pruefer = setTimeout(pruefen, PRUEFEN_MS);
        } finally {
            clearTimeout(frist);
        }
    }

    function weg() {
        if (pruefer) return;
        zeigen(WEG, "danger");
        pruefer = setTimeout(pruefen, PRUEFEN_MS);
    }

    function da() {
        if (!pruefer) return;
        clearTimeout(pruefer);
        pruefer = null;
        zeigen(WIEDER_DA, "success", 5000);
    }

    window.fetch = async function (ziel, ...rest) {
        if (!String(ziel && ziel.url || ziel).includes("_dash-update-component")) return original(ziel, ...rest);
        const langsam = setTimeout(weg, LANGSAM_MS);
        try {
            const antwort = await original(ziel, ...rest);
            da();
            if (antwort.status >= 500) zeigen(SERVERFEHLER, "danger", 8000);
            return antwort;
        } catch (e) {
            // Beim Verlassen der Seite bricht der Browser offene Anfragen ab, das ist kein Verbindungsfehler
            if (!verlassen && !(e && e.name === "AbortError")) weg();
            throw e;
        } finally {
            clearTimeout(langsam);
        }
    };

    let verlassen = false;
    window.addEventListener("pagehide", () => { verlassen = true; });
    window.addEventListener("pageshow", () => { verlassen = false; });
    window.addEventListener("offline", weg);
})();
