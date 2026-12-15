// Tischkarten auf der Turnierseite umdrehen: vorne Punktestand, hinten QR-Code.
// Ein Klick dreht eine Karte, der Schalter "Alle QR-Codes anzeigen" alle.
//
// Der Zustand steht in einem eigenen <style> im <head> statt als Klasse an der Karte: Dash rendert die
// Tischübersicht alle paar Sekunden neu und hängt sie bei Eingaben im Tab neu ein, eine Klasse ginge dabei
// verloren. So erscheinen neu gerenderte Karten gleich richtig herum, ohne erneute Animation.
(() => {
    const umgedreht = new Set();
    const stil = document.createElement("style");
    document.head.appendChild(stil);

    function anwenden() {
        stil.textContent = [...umgedreht].map((k) =>
            `.tisch-karte[data-karte="${CSS.escape(k)}"] .tisch-karte-innen { transform: rotateY(180deg); }`
        ).join("\n");
    }

    document.addEventListener("click", (e) => {
        const karte = e.target.closest(".tisch-karte");
        if (!karte || e.target.closest("a")) return;  // Der Tischname ist ein Link zur Tischseite
        const k = karte.dataset.karte;
        umgedreht.has(k) ? umgedreht.delete(k) : umgedreht.add(k);
        anwenden();
    });

    document.addEventListener("change", (e) => {
        if (e.target.id !== "turnier-qr_anzeigen") return;
        umgedreht.clear();
        if (e.target.checked) document.querySelectorAll(".tisch-karte").forEach((k) => umgedreht.add(k.dataset.karte));
        anwenden();
    });
})();
