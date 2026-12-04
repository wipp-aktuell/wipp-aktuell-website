        Einzelunternehmen<br>
        Neusser Str. 478<br>
        50733 Köln<br>
        Deutschland
      </p>

      <h2>Kontakt</h2>
      <p style="line-height:1.4; margin:0 0 12px 0;">
        E-Mail:
        <a href="mailto:info@wipp-aktuell.de">
          info@wipp-aktuell.de
        </a>
      </p>
            <p>
        Sie können uns auch über unser
        <a href="/kontakt/">Kontaktformular</a>
        eine Nachricht senden.
      </p>
      <h2>Geltungsbereich des Impressums</h2>
      <p>
        Dieses Impressum gilt für die Webseite
        <a href="https://wipp-aktuell.de/">wipp-aktuell.de</a>
        sowie für den zugehörigen Instagram-Auftritt
        <a href="https://www.instagram.com/wipp_aktuell/" target="_blank" rel="noopener noreferrer">Wipperfürth aktuell (@wipp_aktuell)</a>.
      </p>
      <p>
        Für beide Angebote gelten die hier aufgeführten
        Angaben zum Diensteanbieter und zur
        redaktionellen Verantwortlichkeit.
      </p>
      <p>
        Informationen zur Verarbeitung personenbezogener
        Daten auf unserer Webseite und unserem
        Instagram-Auftritt finden Sie in unserer
        <a href="/datenschutz/#instagram">Datenschutzerklärung,
        insbesondere im Abschnitt zu Instagram</a>.
      </p>
      <h2>Redaktionell verantwortlich gemäß § 18 Abs. 2 MStV</h2>
      <p style="line-height:1.4; margin:0 0 12px 0;">
        Christian Andres<br>
        Neusser Str. 478<br>
        50733 Köln<br>
        Deutschland
      </p>

      <h2>Verbraucherstreitbeilegung</h2>
      <p style="line-height:1.4; margin:0 0 12px 0;">
        Wir sind weder verpflichtet noch bereit,
        an Streitbeilegungsverfahren vor einer
        Verbraucherschlichtungsstelle teilzunehmen.
      </p>
    </main>
    '''

    write(
        pathlib.Path('impressum') / 'index.html',
        base(
            'Impressum',
            'Impressum von Wipperfürth aktuell',
            impressum_html,
            canonical='/impressum/'
        )
    )

    
    datenschutz_html = (ROOT / 'datenschutz.html').read_text(encoding='utf-8')
    write(
        pathlib.Path('datenschutz') / 'index.html',
        base(
            'Datenschutz',
            'Datenschutzerklärung von Wipperfürth aktuell',
            datenschutz_html,
            canonical='/datenschutz/'
        )
    )

    write(
        pathlib.Path('robots.txt'),
        'User-agent: *\n'
        'Allow: /\n'
        'Sitemap: https://wipp-aktuell.de/sitemap.xml\n'
        'Sitemap: https://wipp-aktuell.de/news-sitemap.xml\n'
    )
    links = (
        ['/', '/ueber-uns/', '/kontakt/', '/impressum/', '/datenschutz/', '/unternehmen/', '/werbung/']
        + [f'/rubrik/{slug(c)}/' for c in CATEGORIES]
        + [f'/artikel/{a["slug"]}/' for a in articles]
        + [f'/unternehmen/{c["slug"]}/' for c in companies]
    )

    article_lastmod = {
        f'/artikel/{a["slug"]}/': a['_modified']
        for a in articles
        if a.get('_modified')
    }

    sitemap_entries = []

    for p in links:
        lastmod = article_lastmod.get(p, '')

        sitemap_entries.append(
            '<url>'
            '<loc>https://wipp-aktuell.de' + esc(p) + '</loc>'
            + (
                '<lastmod>' + esc(lastmod) + '</lastmod>'
                if lastmod else ''
            )
            + '</url>'
        )

    write(
        pathlib.Path('sitemap.xml'),
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + ''.join(sitemap_entries)
        + '</urlset>'
    )

    print(
        'Artikel mit ermitteltem Aenderungsdatum:',
        len(article_lastmod)
    )

    write(pathlib.Path('news-sitemap.xml'), create_news_sitemap(articles))
    print(f'Built {len(articles)} posts, {len(links)} URLs in {DIST}')
if __name__=='__main__':main()
