const search = document.querySelector('#search');
if(search){search.addEventListener('input',()=>{const val=search.value.toLocaleLowerCase('de').trim();let visible=0;document.querySelectorAll('[data-search]').forEach(item=>{const match=item.dataset.search.includes(val);item.hidden=!match;if(match)visible++});document.querySelector('#no-results').hidden=visible!==0;});}



/* Wetteranzeige Wipperfürth aktuell */

function wetterSymbol(icon) {
  const symbol = icon.trim().replace(/\uFE0F/g, "");

  const wolke = '<path d="M6 17h12a4 4 0 0 0 0-8 6 6 0 0 0-11-2 5 5 0 0 0-1 10Z"/>';

  const sonne = '<circle cx="12" cy="12" r="4"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2"/>';

  const teilweise = '<circle cx="8" cy="8" r="4"/><path d="M8 1v2M1 8h2M3 3l2 2M13 3l-2 2"/><path d="M8 19h11a4 4 0 0 0 0-8 6 6 0 0 0-10-1 4.5 4.5 0 0 0-1 9Z" fill="white"/>';

  const regenschauer = '<path d="M8 19l-1 3m6-3-1 3m6-3-1 3"/>';

  const schnee = '<circle cx="7" cy="21" r=".7"/><circle cx="12" cy="20" r=".7"/><circle cx="17" cy="21" r=".7"/>';

  const symbole = {
    "☀": ["Sonnig", sonne],
    "🌞": ["Sonnig", sonne],
    "🌤": ["Leicht bewölkt", teilweise],
    "⛅": ["Teilweise bewölkt", teilweise],
    "🌥": ["Stark bewölkt", teilweise],
    "☁": ["Bewölkt", wolke],
    "🌧": ["Regen", wolke + regenschauer],
    "🌦": ["Regenschauer", wolke + regenschauer],
    "🌨": ["Schnee", wolke + schnee],
    "❄": ["Schnee", wolke + schnee],
    "⛈": ["Gewitter", wolke + '<path d="m13 16-4 4h4l-2 4"/>'],
    "🌩": ["Gewitter", wolke + '<path d="m13 16-4 4h4l-2 4"/>'],
    "🌫": ["Nebel", '<path d="M3 7h18M5 12h14M3 17h18"/>'],
    "🌬": ["Windig", '<path d="M3 9h12a3 3 0 1 0-3-3M3 14h16a2.5 2.5 0 1 1-2.5 2.5M5 19h7"/>'],
    "🌙": ["Klare Nacht", '<path d="M20 15a9 9 0 0 1-11-11A9 9 0 1 0 20 15Z"/>']
  };

  const span = document.createElement("span");
  span.className = "weather-day-icon";
  const grafik = symbole[symbol];

  if (!grafik) {
    span.textContent = icon;
    return span.outerHTML;
  }

  span.setAttribute("role", "img");
  span.setAttribute("aria-label", grafik[0]);
  span.title = grafik[0];

  span.innerHTML =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
    'stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" ' +
    'aria-hidden="true">' + grafik[1] + '</svg>';

  return span.outerHTML;
}

async function ladeWipperWetter() {
  const anzeige = document.getElementById("wipp-wetter");
  if (!anzeige) return;

  try {
    const antwort = await fetch("/api/wetter");
    if (!antwort.ok) throw new Error("Wetterdaten nicht erreichbar");

    const wetter = await antwort.json();

    if (
      !Number.isFinite(wetter.temperature) ||
      typeof wetter.icon !== "string"
    ) {
      throw new Error("Ungültige Wetterdaten");
    }

    const teile = [];

    teile.push(
      '<span class="weather-current">' +
      '<span class="weather-day-label">Aktuell</span>' +
      wetterSymbol(wetter.icon) +
      '<span class="weather-current-temp">' +
      wetter.temperature + ' °C</span></span>'
    );

    if (Array.isArray(wetter.forecast)) {
      const formatter = new Intl.DateTimeFormat("de-DE", {
        weekday: "short",
        timeZone: "Europe/Berlin"
      });

      for (const tag of wetter.forecast.slice(0, 3)) {
        if (
          typeof tag.date !== "string" ||
          !Number.isFinite(tag.min) ||
          !Number.isFinite(tag.max) ||
          typeof tag.icon !== "string"
        ) continue;

        const datum = new Date(tag.date + "T12:00:00Z");
        if (Number.isNaN(datum.getTime())) continue;

        teile.push(
          '<span class="weather-day">' +
          '<span class="weather-day-label">' +
          formatter.format(datum) + '</span>' +
          wetterSymbol(tag.icon) +
          '<span class="weather-day-temp">' +
          '<span class="weather-high" title="Höchsttemperatur">' +
          tag.max + '°</span>' +
          '<span class="weather-low" title="Tiefsttemperatur">' +
          tag.min + '°</span></span></span>'
        );
      }
    }

    anzeige.innerHTML =
      '<span class="weather-heading">Wetter in Wipperfürth</span>' +
      '<span class="weather-row">' + teile.join("") + '</span>';

    anzeige.title =
      "Wetter in Wipperfürth – Daten: DWD / Bright Sky";

    anzeige.hidden = false;
  } catch (fehler) {
    anzeige.hidden = true;
    console.warn("Wetteranzeige:", fehler.message);
  }
}

ladeWipperWetter();
setInterval(ladeWipperWetter, 30 * 60 * 1000);

/* Beitragsanzeige: jeweils 10 Artikel */

document.querySelectorAll(".cards").forEach(function (container) {
  const beitraege = Array.from(
    container.querySelectorAll(":scope > .story")
  );

  const schrittweite = 10;

  if (beitraege.length <= schrittweite) {
    return;
  }

  let sichtbar = schrittweite;

  beitraege.forEach(function (beitrag, index) {
    if (index >= sichtbar) {
      beitrag.style.display = "none";
    }
  });

  const bereich = document.createElement("div");
  bereich.style.textAlign = "center";
  bereich.style.marginTop = "30px";

  const button = document.createElement("button");
  button.type = "button";
  button.className = "button";
  button.textContent = "Weitere Beiträge anzeigen";

  button.addEventListener("click", function () {
    const ende = Math.min(
      sichtbar + schrittweite,
      beitraege.length
    );

    for (let i = sichtbar; i < ende; i++) {
      beitraege[i].style.removeProperty("display");
    }

    sichtbar = ende;

    if (sichtbar >= beitraege.length) {
      bereich.remove();
    }
  });

  bereich.appendChild(button);
  container.insertAdjacentElement("afterend", bereich);
});
/* Laufleisten: konstante Geschwindigkeit in Pixel pro Sekunde */
(function () {
  const PIXEL_PRO_SEKUNDE = 70;

  function tickerAktualisieren() {
    requestAnimationFrame(function () {
      document.querySelectorAll('.breaking-news-track').forEach(function (track) {

        // Die Animation bewegt das Element um seine gesamte Breite.
        const strecke = track.getBoundingClientRect().width;

        if (strecke <= 0) return;

        const dauer = strecke / PIXEL_PRO_SEKUNDE;

        // Überschreibt auch ältere feste CSS-Zeitangaben.
        track.style.setProperty(
          'animation-duration',
          dauer.toFixed(3) + 's',
          'important'
        );
      });
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', tickerAktualisieren);
  } else {
    tickerAktualisieren();
  }

  // Nach dem vollständigen Laden erneut messen.
  window.addEventListener('load', tickerAktualisieren);

  // Schriftarten können die Textbreite verändern.
  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(tickerAktualisieren);
  }

  // Bei einer Änderung der Fensterbreite neu berechnen.
  window.addEventListener('resize', tickerAktualisieren);
})();
