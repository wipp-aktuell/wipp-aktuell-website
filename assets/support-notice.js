(function () {
  if (!document.querySelector('.local-placement, .advertisement')) return;

  const bait = document.createElement('div');
  bait.className = 'ad-banner adsbox adsbygoogle';
  bait.setAttribute('aria-hidden', 'true');

  bait.style.cssText =
    'position:absolute;left:-10000px;top:0;width:12px;' +
    'height:12px;opacity:0;pointer-events:none;';

  document.body.appendChild(bait);

  window.setTimeout(function () {
    const style = window.getComputedStyle(bait);

    const blocked =
      !bait.isConnected ||
      bait.offsetWidth === 0 ||
      bait.offsetHeight === 0 ||
      style.display === 'none' ||
      style.visibility === 'hidden';

    bait.remove();

    if (!blocked || document.getElementById('support-notice')) return;

    const notice = document.createElement('section');

    notice.id = 'support-notice';
    notice.className = 'support-notice';
    notice.setAttribute('aria-labelledby', 'support-notice-title');

    notice.innerHTML = `
      <strong id="support-notice-title">
        Unterstütze unseren Lokaljournalismus
      </strong>

      <p>
        Ein Werbefilter könnte aktiv sein.
        Wipperfürth aktuell finanziert sich unter anderem
        durch Werbung regionaler Unternehmen.
        Bitte erlaube Anzeigen auf unserer Webseite.
      </p>

      <p>
        Wir verzichten auf personalisierte Werbung
        und externe Werbenetzwerke.
      </p>

      <div class="support-notice-actions">
        <button type="button" class="support-notice-dismiss">
          Weiterlesen
        </button>

        <button type="button" class="support-notice-reload">
          Seite neu laden
        </button>
      </div>
    `;

    notice.querySelector('.support-notice-dismiss')
      .addEventListener('click', function () {
        notice.remove();
      });

    notice.querySelector('.support-notice-reload')
      .addEventListener('click', function () {
        window.location.reload();
      });

    document.body.appendChild(notice);

  }, 1000);
})();
