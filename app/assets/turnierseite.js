// Turnierseite: Tabs umschalten und Tischkarten umdrehen, beides rein im Browser.
//
// Dash rendert die Inhalte alle paar Sekunden neu und hängt sie dabei teils neu ein. Zustand, der als Klasse an
// einem Element hängt, ginge dabei verloren, und Zustand als Dash-Property lässt React bei jeder Änderung den
// ganzen Inhalt neu durchgehen (träge bei großen Turnieren). Deshalb steht beides außerhalb von Dash:
// der aktive Tab als data-turnier-tab am <html>, umgedrehte Karten als eigenes <style> im <head>.
(() => {
    const TAB_SPEICHER = "turnierseite-tab";
    const wurzel = document.documentElement;

    function gemerkterTab() {
        try {
            return localStorage.getItem(TAB_SPEICHER) || "anleitung";
        } catch (e) {
            return "anleitung";
        }
    }

    // Wird auch vom clientside_callback beim Laden der Seite aufgerufen, damit der Server den Tab kennt.
    function tabSetzen(tab = gemerkterTab()) {
        wurzel.dataset.turnierTab = tab;
        try {
            localStorage.setItem(TAB_SPEICHER, tab);
        } catch (e) { /* ohne Speicher eben nicht gemerkt */ }
        return tab;
    }

    // Der Server richtet Schrift und Ränder des Verlaufs nach der Fenstergröße
    let gemeldet = null;
    function fenster() {
        gemeldet = [window.innerWidth, window.innerHeight];
        return gemeldet;
    }
    let warten = null;
    window.addEventListener("resize", () => {
        clearTimeout(warten);
        warten = setTimeout(() => {
            if (!gemeldet || !document.getElementById("turnier-verlauf")) return;
            // Am Handy ändert die ein- und ausfahrende Adressleiste ständig die Höhe, das zählt nicht
            const nurAdressleiste = window.innerWidth === gemeldet[0] && Math.abs(window.innerHeight - gemeldet[1]) < 120
                && window.innerWidth < 1000;
            if (!nurAdressleiste) window.dash_clientside.set_props("turnier-fenster", {data: fenster()});
        }, 300);
    });

    window.turnierseite = {tabSetzen, fenster};
    tabSetzen();

    document.addEventListener("click", (e) => {
        const reiter = e.target.closest(".turnier-reiter .nav-link");
        if (!reiter) return;
        e.preventDefault();
        const tab = tabSetzen(reiter.dataset.tab);
        window.dash_clientside.set_props("turnier-tab", {data: tab});
    });

    // --- Tischkarten: vorne Punktestand, hinten QR-Code ---
    const umgedreht = new Set();
    const stil = document.createElement("style");
    document.head.appendChild(stil);

    function kartenAnwenden() {
        stil.textContent = [...umgedreht].map((k) =>
            `.tisch-karte[data-karte="${CSS.escape(k)}"] .tisch-karte-innen { transform: rotateY(180deg); }`
        ).join("\n");
    }

    document.addEventListener("click", (e) => {
        const karte = e.target.closest(".tisch-karte");
        if (!karte || e.target.closest("a")) return;  // Der Tischname ist ein Link zur Tischseite
        const code = e.target.closest(".tisch-qr");
        if (code) return qrOeffnen(code);
        const k = karte.dataset.karte;
        umgedreht.has(k) ? umgedreht.delete(k) : umgedreht.add(k);
        kartenAnwenden();
    });

    document.addEventListener("change", (e) => {
        if (e.target.id !== "turnier-qr_anzeigen") return;
        umgedreht.clear();
        if (e.target.checked) document.querySelectorAll(".tisch-karte").forEach((k) => umgedreht.add(k.dataset.karte));
        kartenAnwenden();
    });

    // --- QR-Code bildschirmfüllend, damit er auch von weiter hinten zu scannen ist ---
    // Hängt wie das Overlay der Highlights direkt an <body> und nutzt dessen Aussehen. Blättert durch die Tische
    // derselben Runde.
    const qr = {codes: [], index: 0};
    const qrOverlay = document.createElement("div");
    qrOverlay.className = "hl-overlay qr-overlay";
    qrOverlay.hidden = true;
    qrOverlay.innerHTML = `
        <button type="button" class="hl-knopf hl-schliessen" aria-label="Schließen">✕</button>
        <button type="button" class="hl-knopf hl-pfeil hl-zurueck" aria-label="Vorheriger Tisch">‹</button>
        <div class="qr-gross"><h2 class="karten-titel"></h2><img alt="QR-Code"></div>
        <button type="button" class="hl-knopf hl-pfeil hl-vor" aria-label="Nächster Tisch">›</button>
        <div class="hl-leiste"><span></span></div>`;
    if (document.body) document.body.appendChild(qrOverlay);
    else document.addEventListener("DOMContentLoaded", () => document.body.appendChild(qrOverlay));

    function qrZeigen(index) {
        qr.index = (index + qr.codes.length) % qr.codes.length;
        const code = qr.codes[qr.index];
        qrOverlay.querySelector("h2").textContent = code.titel;
        qrOverlay.querySelector("img").src = code.src;
        qrOverlay.querySelector(".hl-leiste span").textContent = `${qr.index + 1} / ${qr.codes.length}`;
    }

    function qrOeffnen(bild) {
        const bilder = [...bild.closest(".row").querySelectorAll(".tisch-qr")];
        qr.codes = bilder.map((b) => ({src: b.src, titel: b.parentElement.querySelector(".karten-titel").textContent}));
        qrZeigen(bilder.indexOf(bild));
        qrOverlay.hidden = false;
        document.documentElement.classList.add("hl-offen");
    }

    function qrSchliessen() {
        qrOverlay.hidden = true;
        document.documentElement.classList.remove("hl-offen");
    }

    qrOverlay.addEventListener("click", (e) => {
        if (e.target.closest(".hl-vor")) qrZeigen(qr.index + 1);
        else if (e.target.closest(".hl-zurueck")) qrZeigen(qr.index - 1);
        else qrSchliessen();
    });

    document.addEventListener("keydown", (e) => {
        if (qrOverlay.hidden) return;
        if (e.key === "ArrowRight") qrZeigen(qr.index + 1);
        else if (e.key === "ArrowLeft") qrZeigen(qr.index - 1);
        else if (e.key === "Escape") qrSchliessen();
        else return;
        e.preventDefault();
    });

    // --- Highlights groß ansehen und durchblättern ---
    // Das Overlay hängt direkt an <body>, außerhalb von Dash. Es zeigt eine Kopie der Karte und findet sie nach
    // jedem Neuzeichnen des Highlights-Tabs über data-titel wieder.
    const AUTO_MS = 8000;
    const hl = {offen: false, titel: null, index: 0, auto: false, timer: null, beobachter: null};

    const overlay = document.createElement("div");
    overlay.className = "hl-overlay";
    overlay.hidden = true;
    overlay.innerHTML = `
        <button type="button" class="hl-knopf hl-schliessen" aria-label="Schließen">✕</button>
        <button type="button" class="hl-knopf hl-pfeil hl-zurueck" aria-label="Vorheriges Highlight">‹</button>
        <div class="hl-buehne"></div>
        <button type="button" class="hl-knopf hl-pfeil hl-vor" aria-label="Nächstes Highlight">›</button>
        <div class="hl-leiste">
            <button type="button" class="hl-knopf hl-play" aria-label="Automatisch weiterschalten">▶</button>
            <span class="hl-zaehler"></span>
        </div>
        <div class="hl-fortschritt"><div></div></div>`;
    const buehne = overlay.querySelector(".hl-buehne");
    const zaehler = overlay.querySelector(".hl-zaehler");
    const playKnopf = overlay.querySelector(".hl-play");
    const fortschritt = overlay.querySelector(".hl-fortschritt > div");
    if (document.body) document.body.appendChild(overlay);
    else document.addEventListener("DOMContentLoaded", () => document.body.appendChild(overlay));

    function hlKarten() {
        return [...document.querySelectorAll("#turnier-highlights .highlight")];
    }

    // Zeigt die Karte an Position `index` (wird umgebrochen). richtung: 1 vor, -1 zurück, 0 ohne Animation.
    // timerNeu: false beim stillen Auffrischen, damit ein laufender Auto-Timer weiterläuft.
    function hlZeigen(index, richtung, timerNeu = true) {
        const karten = hlKarten();
        if (!karten.length) return hlSchliessen();
        hl.index = ((index % karten.length) + karten.length) % karten.length;
        const original = karten[hl.index];
        hl.titel = original.dataset.titel;

        const huelle = document.createElement("div");
        huelle.className = "hl-karte" + (richtung > 0 ? " hl-von-rechts" : richtung < 0 ? " hl-von-links" : "");
        huelle.appendChild(original.cloneNode(true));
        buehne.replaceChildren(huelle);
        // So weit vergrößern, wie der Bildschirm hergibt. zoom statt transform, damit die Schrift scharf bleibt.
        const breite = huelle.offsetWidth, hoehe = huelle.offsetHeight;
        huelle.style.zoom = Math.min(0.95 * buehne.clientWidth / breite, 0.95 * buehne.clientHeight / hoehe, 3);
        zaehler.textContent = `${hl.index + 1} / ${karten.length}`;
        if (timerNeu) hlTimerStarten();
    }

    function hlTimerStarten() {
        clearTimeout(hl.timer);
        // Animation des Fortschrittsbalkens neu starten
        fortschritt.classList.remove("laeuft");
        void fortschritt.offsetWidth;
        if (!hl.auto) return;
        fortschritt.style.animationDuration = `${AUTO_MS}ms`;
        fortschritt.classList.add("laeuft");
        hl.timer = setTimeout(() => hlZeigen(hl.index + 1, 1), AUTO_MS);
    }

    function hlAutoUmschalten() {
        hl.auto = !hl.auto;
        playKnopf.textContent = hl.auto ? "⏸" : "▶";
        hlTimerStarten();
    }

    function hlOeffnen(index) {
        hl.offen = true;
        overlay.hidden = false;
        document.documentElement.classList.add("hl-offen");
        hlZeigen(index, 0);
        // Wird der Tab neu gezeichnet, dieselbe Karte frisch anzeigen (oder die an gleicher Stelle, falls sie fehlt)
        hl.beobachter = new MutationObserver(() => {
            const karten = hlKarten();
            const neu = karten.findIndex((k) => k.dataset.titel === hl.titel);
            hlZeigen(neu >= 0 ? neu : Math.min(hl.index, karten.length - 1), 0, false);
        });
        hl.beobachter.observe(document.getElementById("turnier-highlights"), {childList: true});
    }

    function hlSchliessen() {
        hl.offen = false;
        hl.auto = false;
        playKnopf.textContent = "▶";
        clearTimeout(hl.timer);
        hl.beobachter && hl.beobachter.disconnect();
        overlay.hidden = true;
        buehne.replaceChildren();
        document.documentElement.classList.remove("hl-offen");
    }

    document.addEventListener("click", (e) => {
        if (!hl.offen) {
            const karte = e.target.closest("#turnier-highlights .highlight");
            if (karte) hlOeffnen(hlKarten().indexOf(karte));
            return;
        }
        if (e.target.closest(".hl-vor")) hlZeigen(hl.index + 1, 1);
        else if (e.target.closest(".hl-zurueck")) hlZeigen(hl.index - 1, -1);
        else if (e.target.closest(".hl-play")) hlAutoUmschalten();
        else if (e.target.closest(".hl-schliessen") || !e.target.closest(".hl-karte, .hl-leiste")) hlSchliessen();
    });

    document.addEventListener("keydown", (e) => {
        if (!hl.offen) return;
        if (e.key === "ArrowRight") hlZeigen(hl.index + 1, 1);
        else if (e.key === "ArrowLeft") hlZeigen(hl.index - 1, -1);
        else if (e.key === "Escape") hlSchliessen();
        else if (e.key === " ") hlAutoUmschalten();
        else return;
        e.preventDefault();
    });

    // Wischen auf dem Handy
    let wischStart = null;
    overlay.addEventListener("touchstart", (e) => { wischStart = e.changedTouches[0].clientX; }, {passive: true});
    overlay.addEventListener("touchend", (e) => {
        if (wischStart === null) return;
        const dx = e.changedTouches[0].clientX - wischStart;
        wischStart = null;
        if (Math.abs(dx) > 50) hlZeigen(hl.index + (dx < 0 ? 1 : -1), dx < 0 ? 1 : -1);
    });

    window.addEventListener("resize", () => { if (hl.offen) hlZeigen(hl.index, 0, false); });
})();
