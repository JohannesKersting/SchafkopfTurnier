// Anleitung (seiten/anleitung.py): eine Folie zur Zeit, blättern mit Knöpfen, Pfeiltasten, Presenter
// (Bild auf/ab) oder Wischen. Die aktuelle Folie steht als data-folie an der .anleitung, außerhalb von Dash.
(() => {
    function zeigen(anleitung, index, richtung = 0) {
        const folien = [...anleitung.querySelectorAll(".folie")];
        if (!folien.length) return;
        const i = Math.max(0, Math.min(index, folien.length - 1));
        const vorher = Number(anleitung.dataset.folie || 0);
        anleitung.dataset.folie = i;
        folien.forEach((f, j) => {
            f.classList.toggle("aktiv", j === i);
            f.classList.remove("hl-von-rechts", "hl-von-links");
        });
        if (richtung && i !== vorher) folien[i].classList.add(richtung > 0 ? "hl-von-rechts" : "hl-von-links");
        anleitung.querySelector(".anleitung-zaehler").textContent = `${i + 1} / ${folien.length}`;
        anleitung.querySelector(".anleitung-zurueck").disabled = i === 0;
        anleitung.querySelector(".anleitung-vor").disabled = i === folien.length - 1;
    }

    function blaettern(anleitung, schritt) {
        zeigen(anleitung, Number(anleitung.dataset.folie || 0) + schritt, schritt);
    }

    document.addEventListener("click", (e) => {
        const anleitung = e.target.closest(".anleitung");
        if (!anleitung) return;
        if (e.target.closest(".anleitung-vor")) blaettern(anleitung, 1);
        else if (e.target.closest(".anleitung-zurueck")) blaettern(anleitung, -1);
    });

    document.addEventListener("keydown", (e) => {
        if (document.documentElement.classList.contains("hl-offen") || e.target.closest("input, textarea")) return;
        // Nur die gerade sichtbare Anleitung (auf der Turnierseite ist sie ein Tab unter mehreren)
        const anleitung = [...document.querySelectorAll(".anleitung")].find((a) => a.offsetParent !== null);
        if (!anleitung) return;
        if (["ArrowRight", "PageDown"].includes(e.key)) blaettern(anleitung, 1);
        else if (["ArrowLeft", "PageUp"].includes(e.key)) blaettern(anleitung, -1);
        else return;
        e.preventDefault();
    });

    let wischStart = null;
    document.addEventListener("touchstart", (e) => {
        wischStart = e.target.closest(".anleitung .folien") ? e.changedTouches[0] : null;
    }, {passive: true});
    document.addEventListener("touchend", (e) => {
        if (!wischStart) return;
        const dx = e.changedTouches[0].clientX - wischStart.clientX;
        const dy = e.changedTouches[0].clientY - wischStart.clientY;
        const anleitung = e.target.closest(".anleitung");
        wischStart = null;
        if (anleitung && Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy)) blaettern(anleitung, dx < 0 ? 1 : -1);
    });
})();
