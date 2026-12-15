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
            return localStorage.getItem(TAB_SPEICHER) || "rangliste";
        } catch (e) {
            return "rangliste";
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

    window.turnierseite = {tabSetzen};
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
})();
